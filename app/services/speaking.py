"""services/speaking.py — F7: nộp bài nói (ghi âm hoặc tải file lên).

Tách rõ tự luyện (`assignment_id is None`, `source='self'`) và bài giao chính thức
(`assignment_id` truyền tường minh, hỗ trợ hạn riêng, số lượt riêng và hoàn lượt khi xoá audio).
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as OrmSession

from app.models import Assignment, Submission, User
from app.services import assignments as asg_svc
from app.services.learning import lesson_detail
from app.services.placement import active_class
from app.services.scoring import days_late
from app.services.storage import save_audio

DEFAULT_MAX_ATTEMPTS = 2


def _find_self_speaking(db: OrmSession, klass, lesson) -> Assignment | None:
    return db.execute(
        select(Assignment).where(
            Assignment.class_id == klass.id,
            Assignment.kind == "speaking",
            Assignment.lesson_id == lesson.id,
            Assignment.source == "self",
        ).order_by(Assignment.id.desc())
    ).scalars().first()


def ensure_speaking_assignment(db: OrmSession, klass, lesson) -> Assignment:
    """Tạo hoặc lấy bài tự luyện nói (`source='self'`), không phát sinh bài giao cho cả lớp."""
    assignment = _find_self_speaking(db, klass, lesson)
    if assignment is not None:
        return assignment
    assignment = Assignment(
        class_id=klass.id,
        teacher_id=klass.teacher_id,
        source="self",
        status="published",
        policy="best",
        kind="speaking",
        lesson_id=lesson.id,
        title=f"Tự luyện nói — {lesson.title}",
        max_attempts=DEFAULT_MAX_ATTEMPTS,
        weight_auto=0.0,
        weight_teacher=1.0,
    )
    db.add(assignment)
    db.commit()
    return assignment


def speaking_state(db: OrmSession, student: User, lesson_id: int,
                   assignment_id: int | None = None, *, allow_withdrawn: bool = False) -> dict | None:
    detail = lesson_detail(db, student, lesson_id)
    if detail is None:
        return None
    lesson = detail["lesson"]
    klass = active_class(db, student.id)
    if klass is None:
        return None

    if assignment_id is None:
        assignment = _find_self_speaking(db, klass, lesson)
        is_self = True
        eff_max = assignment.max_attempts if assignment is not None else DEFAULT_MAX_ATTEMPTS
        eff_deadline = None
    else:
        assignment = asg_svc.assignment_for_lesson(
            db, assignment_id, klass, lesson, "speaking", student_id=student.id, allow_withdrawn=allow_withdrawn,
        )
        if assignment is None:
            return None
        is_self = assignment.source == "self"
        eff_max = asg_svc.effective_max_attempts(db, assignment, student.id)
        eff_deadline = asg_svc.effective_deadline(db, assignment, student.id)

    all_subs = list(db.scalars(
        select(Submission)
        .where(Submission.assignment_id == assignment.id, Submission.student_id == student.id)
        .order_by(Submission.attempt_no.asc(), Submission.id.asc())
    )) if assignment is not None else []
    valid = asg_svc.valid_submissions(all_subs)
    used = len(valid)
    last = all_subs[-1] if all_subs else None

    custom_prompt = assignment.instructions.strip() if assignment is not None and assignment.instructions else ""
    prompt = custom_prompt or detail["content"].get("speaking_prompt") or (
        f"Nói 45–60 giây bằng tiếng Anh về chủ đề: {lesson.title}. "
        "Nêu 2–3 ý chính, nói rõ ràng và đủ to."
    )
    return {
        "lesson": lesson,
        "assignment": assignment,
        "is_self": is_self,
        "prompt": prompt,
        "max_attempts": eff_max,
        "deadline": eff_deadline,
        "policy": assignment.policy if assignment is not None else "best",
        "attempts_used": used,
        "attempts_left": max(0, eff_max - used),
        "last": last,
    }


def submit_speaking(
    db: OrmSession, student: User, lesson_id: int, filename: str, data: bytes,
    use_recorder: bool = True, assignment_id: int | None = None, *, request_id: str | None = None,
) -> tuple[Submission | None, str | None]:
    db.execute(update(User).where(User.id == student.id).values(id=student.id))
    state = speaking_state(db, student, lesson_id, assignment_id)
    if state is None:
        return None, "Không tìm thấy bài học."
    assignment = state["assignment"]
    if assignment is None:
        klass = active_class(db, student.id)
        assignment = ensure_speaking_assignment(db, klass, state["lesson"])
        state = {**state, "assignment": assignment}

    clean_req = (request_id or "").strip()[:64] or None
    if clean_req:
        existing = db.scalar(select(Submission).where(
            Submission.assignment_id == assignment.id,
            Submission.student_id == student.id,
            Submission.request_id == clean_req,
        ))
        if existing is not None:
            return existing, None

    if assignment.status != "published":
        return None, "Bài giao này đã được giáo viên thu hồi."
    if state["attempts_left"] <= 0:
        return None, "Bạn đã hết lượt nộp bài nói này."

    path, error = save_audio(student.id, lesson_id, filename, data)
    if error:
        return None, error

    return save_submission(db, student.id, state, path, request_id=clean_req), None


def save_submission(db: OrmSession, student_id: int, state: dict, path: str,
                    *, request_id: str | None = None) -> Submission:
    assignment = state["assignment"]
    if assignment is None:
        klass = active_class(db, student_id)
        assignment = ensure_speaking_assignment(db, klass, state["lesson"])
    eff_deadline = asg_svc.effective_deadline(db, assignment, student_id)
    late = days_late(datetime.utcnow(), eff_deadline)
    last_no = db.scalar(
        select(Submission.attempt_no)
        .where(Submission.assignment_id == assignment.id, Submission.student_id == student_id)
        .order_by(Submission.attempt_no.desc()).limit(1)
    ) or 0
    submission = Submission(
        assignment_id=assignment.id,
        student_id=student_id,
        attempt_no=last_no + 1,
        request_id=(request_id or "").strip()[:64] or None,
        status="awaiting_teacher",
        audio_path=path,
        text_content="",
        late_days=late,
    )
    db.add(submission)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if request_id:
            existing = db.scalar(select(Submission).where(
                Submission.assignment_id == assignment.id,
                Submission.student_id == student_id,
                Submission.request_id == request_id.strip()[:64],
            ))
            if existing is not None:
                return existing
        raise
    db.refresh(submission)
    return submission


def delete_student_audio(db: OrmSession, student: User, submission_id: int) -> tuple[bool, str | None]:
    """BR10: học sinh tự xoá bản ghi âm của mình trước hạn lưu trữ."""
    sub = db.get(Submission, submission_id)
    if sub is None:
        return False, "Không tìm thấy bài nộp."
    if sub.student_id != student.id:
        return False, "Bạn không có quyền xoá bản ghi âm này."
    from app.services.grading import lock_submission
    lock_submission(db, sub)
    if not sub.audio_path:
        return False, "Bài nộp không có file ghi âm."

    from app.services.storage import remove_audio
    if not remove_audio(db, sub):
        return False, "Không thể xoá file lúc này; hãy thử lại."
    from app.services import audit

    audit.log(db, student, "audio_delete", f"submission:{sub.id}", "student self-delete before expiry")
    db.commit()
    return True, None
