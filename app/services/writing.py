"""services/writing.py — F8: luyện viết, nháp, nộp bài; giáo viên chấm theo 4 tiêu chí.

Tách rõ tự luyện (`assignment_id is None`, `source='self'`) và bài giao chính thức
(`assignment_id` truyền tường minh, dùng `instructions`, hạn và lượt hiệu lực).
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as OrmSession

from app.models import Assignment, Class, Enrollment, Submission, User
from app.services import assignments as asg_svc
from app.services.grading import grade_writing  # noqa: F401
from app.services.learning import lesson_detail
from app.services.placement import active_class
from app.services.scoring import days_late

MIN_WORDS = 40       # khuyến nghị 40 từ; có thể nộp từ 20 từ
HARD_MIN_WORDS = 20
DEFAULT_MAX_ATTEMPTS = 2


def _find_self_writing(db: OrmSession, klass, lesson) -> Assignment | None:
    return db.execute(
        select(Assignment).where(
            Assignment.class_id == klass.id,
            Assignment.kind == "writing",
            Assignment.lesson_id == lesson.id,
            Assignment.source == "self",
        ).order_by(Assignment.id.desc())
    ).scalars().first()


def ensure_writing_assignment(db: OrmSession, klass, lesson) -> Assignment:
    """Tạo hoặc lấy bài tự luyện viết (`source='self'`), không sinh nhiệm vụ lớp cho bạn khác."""
    assignment = _find_self_writing(db, klass, lesson)
    if assignment is not None:
        return assignment
    assignment = Assignment(
        class_id=klass.id,
        teacher_id=klass.teacher_id,
        source="self",
        status="published",
        policy="best",
        kind="writing",
        lesson_id=lesson.id,
        title=f"Tự luyện viết — {lesson.title}",
        max_attempts=DEFAULT_MAX_ATTEMPTS,
        weight_auto=0.0,
        weight_teacher=1.0,
    )
    db.add(assignment)
    db.commit()
    return assignment


def writing_state(db: OrmSession, student: User, lesson_id: int,
                  assignment_id: int | None = None, *, allow_withdrawn: bool = False) -> dict | None:
    detail = lesson_detail(db, student, lesson_id)
    if detail is None:
        return None
    lesson = detail["lesson"]
    klass = active_class(db, student.id)
    if klass is None:
        return None

    if assignment_id is None:
        assignment = _find_self_writing(db, klass, lesson)
        is_self = True
        eff_max = assignment.max_attempts if assignment is not None else DEFAULT_MAX_ATTEMPTS
        eff_deadline = None
    else:
        assignment = asg_svc.assignment_for_lesson(
            db, assignment_id, klass, lesson, "writing", student_id=student.id, allow_withdrawn=allow_withdrawn,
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
    last = valid[-1] if valid else (all_subs[-1] if all_subs else None)

    custom_prompt = assignment.instructions.strip() if assignment is not None and assignment.instructions else ""
    prompt = custom_prompt or detail["content"].get("writing_prompt") or (
        f"Viết một đoạn văn tiếng Anh khoảng 80 từ về chủ đề: {lesson.title}. "
        "Nêu 2–3 ý chính và kết bằng một câu cảm nhận của em."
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
        "min_words": MIN_WORDS,
        "hard_min_words": HARD_MIN_WORDS,
    }


def word_count(text: str) -> int:
    return len(text.split()) if text.strip() else 0


def submit_writing(
    db: OrmSession, student: User, lesson_id: int, text: str,
    assignment_id: int | None = None, *, request_id: str | None = None,
) -> tuple[Submission | None, str | None]:
    db.execute(update(User).where(User.id == student.id).values(id=student.id))
    state = writing_state(db, student, lesson_id, assignment_id)
    if state is None:
        return None, "Không tìm thấy bài học."
    assignment = state["assignment"]
    if assignment is None:
        klass = active_class(db, student.id)
        assignment = ensure_writing_assignment(db, klass, state["lesson"])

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
        return None, "Bạn đã hết lượt nộp bài viết này."

    words = word_count(text)
    if words < HARD_MIN_WORDS:
        return None, f"Bài viết quá ngắn ({words} từ). Hãy viết ít nhất {HARD_MIN_WORDS} từ trước khi nộp."

    eff_deadline = asg_svc.effective_deadline(db, assignment, student.id)
    late = days_late(datetime.utcnow(), eff_deadline)

    last_no = db.scalar(
        select(Submission.attempt_no)
        .where(Submission.assignment_id == assignment.id, Submission.student_id == student.id)
        .order_by(Submission.attempt_no.desc()).limit(1)
    ) or 0

    submission = Submission(
        assignment_id=assignment.id,
        student_id=student.id,
        attempt_no=last_no + 1,
        request_id=clean_req,
        status="awaiting_teacher",
        text_content=text.strip(),
        auto_score=None,
        late_days=late,
    )
    db.add(submission)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if clean_req:
            existing = db.scalar(select(Submission).where(
                Submission.assignment_id == assignment.id,
                Submission.student_id == student.id,
                Submission.request_id == clean_req,
            ))
            if existing is not None:
                return existing, None
        raise
    db.refresh(submission)
    return submission, None


def teacher_queue(db: OrmSession, teacher: User) -> list[Submission]:
    """Hàng đợi chấm bài viết của lớp mình phụ trách (bài chờ lâu nhất lên trước)."""
    from app.models import AssignmentRecipient
    from app.services.ownership import active_pair

    return list(
        db.execute(
            select(Submission)
            .join(Assignment, Assignment.id == Submission.assignment_id)
            .join(Class, Class.id == Assignment.class_id)
            .join(Enrollment, active_pair())
            .outerjoin(
                AssignmentRecipient,
                (AssignmentRecipient.assignment_id == Assignment.id)
                & (AssignmentRecipient.student_id == Submission.student_id),
            )
            .where(
                Class.teacher_id == teacher.id,
                Submission.status == "awaiting_teacher",
                Assignment.kind == "writing",
                Assignment.status == "published",
                AssignmentRecipient.student_id.is_(None) | AssignmentRecipient.exempt.is_(False),
            )
            .order_by(Submission.submitted_at.asc(), Submission.id.asc())
        ).scalars()
    )


def student_of(db: OrmSession, submission: Submission) -> User | None:
    return db.get(User, submission.student_id)
