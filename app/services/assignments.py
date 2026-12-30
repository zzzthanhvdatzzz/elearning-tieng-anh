"""services/assignments.py — F11: giao bài có deadline và số lần làm cho cả lớp."""
from __future__ import annotations

import hashlib
import json
from uuid import uuid4

from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as OrmSession

from app.models import (
    Assignment,
    AssignmentQuestion, AssignmentRecipient, RubricScore,
    Class,
    Enrollment,
    Lesson,
    Submission,
    User,
)


VIETNAM_TIME = timezone(timedelta(hours=7))


def parse_deadline(value: str | None) -> datetime | None:
    """Giờ không kèm múi giờ là giờ Việt Nam. CSDL lưu thời điểm theo UTC."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().replace(" ", "T")
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=VIETNAM_TIME)
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def deadline_iso(deadline: datetime | None) -> str | None:
    return deadline.replace(tzinfo=timezone.utc).isoformat() if deadline is not None else None


def deadline_label(deadline: datetime) -> str:
    return deadline.replace(tzinfo=timezone.utc).astimezone(VIETNAM_TIME).strftime("%d/%m/%Y %H:%M")


def validate_assignment_lesson(klass: Class, lesson: Lesson | None, kind: str) -> str | None:
    if kind not in ("practice", "writing", "speaking"):
        return "Loại bài giao không hợp lệ."
    if lesson is None or lesson.unit.grade != klass.grade:
        return "Hãy chọn bài học thuộc khối của lớp."
    if kind == "practice" and not lesson.questions:
        return "Bài học chưa có câu hỏi luyện tập."
    return None


def attach_assignment_questions(db: OrmSession, assignment: Assignment, lesson: Lesson,
                                question_ids: list[int] | None = None) -> None:
    ids = [q.id for q in lesson.questions] if question_ids is None else question_ids
    db.add_all(AssignmentQuestion(assignment_id=assignment.id, question_id=qid, order_no=i)
               for i, qid in enumerate(ids, start=1))


def lesson_preview(lesson):
    content = json.loads(lesson.content or "{}")
    data = {
        "reading": content.get("reading"), "audio_url": lesson.audio_url,
        "writing_prompt": content.get("writing_prompt") or f"Viết khoảng 80 từ bằng tiếng Anh về {lesson.title}.",
        "speaking_prompt": content.get("speaking_prompt") or f"Nói 45–60 giây bằng tiếng Anh về {lesson.title}.",
        "items": [dict(id=q.id, prompt=q.prompt, skill=q.skill, options=json.loads(q.options),
                       correct_key=q.correct_key, explanation=q.explanation or "") for q in lesson.questions],
    }
    data["revision"] = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    return data


def create_assignment(db, teacher, klass, lesson, title, deadline, max_attempts, kind="practice",
                      question_ids=None, *, student_ids=None, policy="best", instructions="",
                      hide_answers=False, request_id=None, lesson_revision=None,
                      authored=None, reading=None, audio_key=None):
    from app.services import audit, classwork_material, notify, placement, practice

    if teacher.id != klass.teacher_id:
        return None, "Bạn không phụ trách lớp này."
    key = f"class:{klass.id}:{request_id}" if request_id else None
    if key:
        previous = db.scalar(select(Assignment).where(Assignment.request_id == key))
        if previous:
            return previous, None
    if deadline is not None and deadline <= datetime.utcnow():
        return None, "Hạn nộp phải ở tương lai."
    if not 1 <= max_attempts <= 10:
        return None, "Số lần làm phải từ 1 đến 10."
    if not title.strip() or len(title.strip()) > 200 or policy not in ("best", "latest"):
        return None, "Kiểm tra tên bài (1–200 ký tự) và cách tính điểm."
    is_quiz = kind in Assignment.QUIZ_KINDS
    if authored is not None:
        if not is_quiz or question_ids is not None or not 1 <= len(authored) <= 20:
            return None, "Hãy soạn từ 1 đến 20 câu trắc nghiệm."
        if any(len(set(q.options)) != 4 for q in authored):
            return None, "Mỗi câu cần bốn phương án khác nhau."
        selected = [q.question(i) for i, q in enumerate(authored, 1)]
        if kind in ("listening", "reading"):
            for question in selected:
                question.skill = kind
        if kind == "listening":
            reading = None
        elif kind == "reading":
            audio_key = None
        if any(q.skill == "listening" for q in selected) and not audio_key:
            return None, "Hãy tải file nghe cho câu hỏi nghe."
        if any(q.skill == "reading" for q in selected) and not (reading or "").strip():
            return None, "Hãy nhập đoạn đọc cho câu hỏi đọc hiểu."
        preview = {"reading": (reading or "").strip() or None, "audio_url": None}
        lesson = None
    else:
        if error := validate_assignment_lesson(klass, lesson, kind):
            return None, error
        preview = lesson_preview(lesson)
        if lesson_revision and lesson_revision != preview["revision"]:
            return None, "Đề đã thay đổi. Hãy tải lại và xem trước khi giao."
        allowed = {q.id: q for q in lesson.questions}
        if question_ids is not None and (kind != "practice" or not question_ids
                or len(set(question_ids)) != len(question_ids) or not set(question_ids) <= allowed.keys()):
            return None, "Hãy chọn các câu hỏi khác nhau trong bài học đã chọn."
        selected = [allowed[q] for q in (question_ids or allowed)] if kind == "practice" else []
    active = set(db.scalars(select(Enrollment.student_id).where(
        Enrollment.class_id == klass.id, Enrollment.status == "active")))
    targets = active if student_ids is None else set(student_ids)
    if not targets or not targets <= active or (student_ids is not None and len(targets) != len(student_ids)):
        return None, "Hãy chọn ít nhất một học sinh đang học trong lớp, không trùng lặp."
    if len(selected) > 20:
        return None, "Mỗi bài tối đa 20 câu. Hãy chia thành các bài ngắn."
    prompt = instructions.strip() or preview.get(f"{kind}_prompt", "")
    assignment = Assignment(
        class_id=klass.id, teacher_id=teacher.id, kind=kind, lesson_id=lesson.id if lesson else None,
        title=title.strip(), deadline=deadline, max_attempts=max_attempts,
        weight_auto=float(is_quiz), weight_teacher=float(not is_quiz),
        source="teacher", term=placement.configured_term(), instructions=prompt, policy=policy,
        request_id=key, hide_answers=is_quiz and hide_answers,
        materials=json.dumps({k:preview[k] for k in ("reading","audio_url")}, ensure_ascii=False),
        question_snapshot=practice.question_snapshot(selected) if selected and authored is None else None)
    db.add(assignment)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        previous = db.scalar(select(Assignment).where(Assignment.request_id == key)) if key else None
        if previous:
            return previous, None
        raise
    if authored is not None:
        db.add_all(selected)
        db.flush()
        assignment.question_snapshot = practice.question_snapshot(selected)
        if audio_key:
            prefix = classwork_material.audio_prefix(teacher.id, klass.id)
            preview["audio_path"] = classwork_material.attach_audio(prefix, audio_key, assignment.id)
            preview["audio_url"] = f"/api/assignments/{assignment.id}/audio"
            assignment.materials = json.dumps(preview, ensure_ascii=False)
    elif selected:
        attach_assignment_questions(db, assignment, lesson, question_ids)
    db.add_all(AssignmentRecipient(assignment_id=assignment.id, student_id=sid) for sid in targets)
    due = deadline_label(deadline) if deadline else "không có hạn"
    notify.push_many(db, targets, f"Bài mới: {title.strip()[:120]}",
                     f"Hạn nộp: {due}. Số lần làm: {max_attempts}.", assignment_id=assignment.id)
    audit.log(db, teacher, "publish", f"assignment:{assignment.id}", f"{len(targets)} học sinh · {policy}")
    db.commit()
    return assignment, None


def lessons_for_class(db: OrmSession, klass: Class) -> list[Lesson]:
    from app.models import Unit

    return list(
        db.execute(
            select(Lesson).join(Unit, Unit.id == Lesson.unit_id)
            .where(Unit.grade == klass.grade)
            .order_by(Unit.order_no, Lesson.order_no)
        ).scalars()
    )


def recipient_of(db: OrmSession, assignment_id: int, student_id: int) -> AssignmentRecipient | None:
    return db.get(AssignmentRecipient, (assignment_id, student_id))


def effective_deadline(db: OrmSession, assignment: Assignment, student_id: int) -> datetime | None:
    if assignment.source == "teacher":
        rec = recipient_of(db, assignment.id, student_id)
        if rec is not None and rec.deadline is not None:
            return rec.deadline
    return assignment.deadline


def effective_max_attempts(db: OrmSession, assignment: Assignment, student_id: int) -> int:
    if assignment.source == "teacher":
        rec = recipient_of(db, assignment.id, student_id)
        if rec is not None and rec.max_attempts is not None:
            return rec.max_attempts
    return assignment.max_attempts


def is_recipient(db: OrmSession, assignment: Assignment, student_id: int, *, allow_exempt: bool = False) -> bool:
    if assignment.source == "teacher":
        rec = recipient_of(db, assignment.id, student_id)
        if rec is None:
            return False
        return allow_exempt or not rec.exempt
    return True


def assignment_for_lesson(
    db: OrmSession, assignment_id: int, klass: Class, lesson: Lesson, kind: str,
    student_id: int | None = None, *, allow_withdrawn: bool = False,
) -> Assignment | None:
    assignment = db.scalar(select(Assignment).where(
        Assignment.id == assignment_id, Assignment.class_id == klass.id,
        Assignment.lesson_id == lesson.id, Assignment.kind == kind,
    ))
    if assignment is None:
        return None
    if not allow_withdrawn and assignment.status != "published":
        return None
    if student_id is not None and not is_recipient(db, assignment, student_id):
        return None
    return assignment


def valid_submissions(subs: list[Submission]) -> list[Submission]:
    """Lọc các lượt nộp hợp lệ (bỏ lượt đã mở thi lại hoặc đã xoá audio trước khi chấm)."""
    return sorted(
        (s for s in subs if s.status not in ("reopened", "audio_removed")),
        key=lambda s: (s.attempt_no, s.id),
    )


def official_submission(assignment: Assignment, subs: list[Submission]) -> Submission | None:
    """Một điểm chính thức duy nhất cho mỗi bài giao theo quy tắc `policy` (best | latest)."""
    graded = [s for s in valid_submissions(subs) if s.status == "graded" and s.final_score is not None]
    if not graded:
        return None
    if assignment.policy == "latest":
        return graded[-1]
    return max(graded, key=lambda s: (s.final_score, s.attempt_no, s.id))


def official_score(assignment: Assignment, subs: list[Submission]) -> float | None:
    chosen = official_submission(assignment, subs)
    return chosen.final_score if chosen is not None else None


def student_assignment_status(
    assignment: Assignment, recipient: AssignmentRecipient | None,
    all_subs: list[Submission], now: datetime | None = None,
) -> dict:
    now = now or datetime.utcnow()
    eff_deadline = (recipient.deadline if recipient and recipient.deadline is not None else assignment.deadline)
    eff_max = (recipient.max_attempts if recipient and recipient.max_attempts is not None else assignment.max_attempts)
    subs = valid_submissions(all_subs)
    attempts_used = len(subs)
    attempts_left = max(0, eff_max - attempts_used)
    latest = subs[-1] if subs else (max(all_subs, key=lambda s: (s.attempt_no, s.id)) if all_subs else None)
    off_score = official_score(assignment, subs)
    latest_score = subs[-1].final_score if subs else None
    submitted = attempts_used > 0
    exempt = bool(recipient and recipient.exempt)
    awaiting_grade = any(s.status == "awaiting_teacher" for s in subs)
    needs_revision = bool(
        recipient and recipient.revision_after is not None
        and (not subs or subs[-1].attempt_no <= recipient.revision_after)
    )
    on_time = bool(submitted and (eff_deadline is None or subs[0].submitted_at <= eff_deadline))
    overdue = bool(
        eff_deadline is not None and eff_deadline < now
        and not submitted and not exempt and assignment.status == "published"
    )
    if exempt:
        state = "exempt"
    elif assignment.status != "published":
        state = "withdrawn"
    elif needs_revision:
        state = "needs_revision"
    elif awaiting_grade:
        state = "awaiting_grade"
    elif off_score is not None:
        state = "graded"
    elif overdue:
        state = "overdue"
    else:
        state = "todo"
    needs_action = (
        not exempt and assignment.status == "published" and attempts_left > 0
        and (not submitted or needs_revision)
    )
    return {
        "assignment": assignment,
        "recipient": recipient,
        "deadline": eff_deadline,
        "max_attempts": eff_max,
        "has_custom_deadline": bool(recipient and recipient.deadline is not None),
        "has_custom_attempts": bool(recipient and recipient.max_attempts is not None),
        "exempt": exempt,
        "revision_after": recipient.revision_after if recipient else None,
        "attempts_used": attempts_used,
        "attempts_left": attempts_left,
        "submitted": submitted,
        "on_time": on_time,
        "overdue": overdue,
        "awaiting_grade": awaiting_grade,
        "needs_revision": needs_revision,
        "needs_action": needs_action,
        "state": state,
        "policy": assignment.policy,
        "official_score": off_score,
        "best": off_score,
        "latest_score": latest_score,
        "last": latest,
    }


def latest_student_submission(db: OrmSession, student: User, assignment_id: int) -> tuple[Assignment, Submission] | None:
    assignment = db.get(Assignment, assignment_id)
    if assignment is None or assignment.kind not in Assignment.CLASSWORK_KINDS:
        return None
    enrolled = db.scalar(select(Enrollment.id).where(
        Enrollment.class_id == assignment.class_id,
        Enrollment.student_id == student.id,
        Enrollment.status == "active",
    ))
    if enrolled is None:
        return None
    subs = list(db.scalars(
        select(Submission)
        .where(Submission.assignment_id == assignment.id, Submission.student_id == student.id)
        .order_by(Submission.attempt_no.desc(), Submission.id.desc())
    ))
    if not subs:
        return None
    valid = [s for s in subs if s.status not in ("reopened", "audio_removed")]
    return assignment, (valid[0] if valid else subs[0])


def student_todo(db: OrmSession, student: User) -> list[dict]:
    """Bài được giao cho học sinh (tách hẳn khỏi tự luyện source='self')."""
    enrollment = db.execute(
        select(Enrollment).where(Enrollment.student_id == student.id,
                                 Enrollment.status == "active")
    ).scalars().first()
    if enrollment is None:
        return []

    assignments = list(
        db.execute(
            select(Assignment)
            .where(
                Assignment.class_id == enrollment.class_id,
                Assignment.kind != "placement",
                Assignment.source != "self",
            )
            .order_by(Assignment.deadline.is_(None), Assignment.deadline, Assignment.id.desc())
        ).scalars()
    )
    now = datetime.utcnow()
    out = []
    for a in assignments:
        rec = recipient_of(db, a.id, student.id) if a.source == "teacher" else None
        if a.source == "teacher" and rec is None:
            continue
        subs = list(db.scalars(
            select(Submission).where(Submission.assignment_id == a.id,
                                     Submission.student_id == student.id)
            .order_by(Submission.attempt_no.asc(), Submission.id.asc())
        ))
        if a.source == "teacher" and rec and rec.exempt and not subs:
            continue
        if a.status != "published" and not subs:
            continue
        out.append(student_assignment_status(a, rec, subs, now))
    out.sort(key=lambda item: (item["deadline"] is None, item["deadline"] or datetime.max, -item["assignment"].id))
    return out
