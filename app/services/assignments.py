"""services/assignments.py — F11: giao bài có deadline và số lần làm cho cả lớp."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from app.models import (
    Assignment,
    AssignmentQuestion,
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


def assignment_for_lesson(db: OrmSession, assignment_id: int, klass: Class, lesson: Lesson,
                          kind: str) -> Assignment | None:
    return db.scalar(select(Assignment).where(
        Assignment.id == assignment_id, Assignment.class_id == klass.id,
        Assignment.lesson_id == lesson.id, Assignment.kind == kind,
    ))


def validate_assignment_lesson(klass: Class, lesson: Lesson | None, kind: str) -> str | None:
    if kind not in ("practice", "writing"):
        return "Loại bài giao không hợp lệ."
    if lesson is None or lesson.unit.grade != klass.grade:
        return "Hãy chọn bài học thuộc khối của lớp."
    if kind == "practice" and not lesson.questions:
        return "Bài học chưa có câu hỏi luyện tập."
    return None


def attach_assignment_questions(db: OrmSession, assignment: Assignment, lesson: Lesson) -> None:
    db.add_all(AssignmentQuestion(assignment_id=assignment.id, question_id=q.id, order_no=i)
               for i, q in enumerate(lesson.questions, start=1))


def create_assignment(
    db: OrmSession,
    teacher: User,
    klass: Class,
    lesson: Lesson | None,
    title: str,
    deadline: datetime | None,
    max_attempts: int,
    kind: str = "practice",
) -> tuple[Assignment | None, str | None]:
    if deadline is not None and deadline <= datetime.utcnow():
        return None, "Hạn nộp phải ở tương lai."
    if max_attempts < 1 or max_attempts > 10:
        return None, "Số lần làm phải từ 1 đến 10."
    if not title.strip():
        return None, "Cần đặt tên cho bài giao."
    if error := validate_assignment_lesson(klass, lesson, kind):
        return None, error

    assignment = Assignment(
        class_id=klass.id,
        teacher_id=teacher.id,
        kind=kind,
        lesson_id=lesson.id,
        title=title.strip()[:200],
        deadline=deadline,
        max_attempts=int(max_attempts),
        weight_auto=0.0 if kind == "writing" else 1.0,
        weight_teacher=1.0 if kind == "writing" else 0.0,
    )
    db.add(assignment)
    db.flush()

    attach_assignment_questions(db, assignment, lesson)

    # Thông báo cho học sinh trong lớp (F11: học sinh nhận thông báo)
    from app.services import notify

    student_ids = [
        row.student_id for row in db.execute(
            select(Enrollment).where(Enrollment.class_id == klass.id,
                                     Enrollment.status == "active")
        ).scalars()
    ]
    hạn = deadline_label(deadline) if deadline else "không có hạn"
    notify.push_many(db, student_ids, f"Bài mới: {title.strip()[:120]}",
                     f"Hạn nộp: {hạn}. Số lần làm: {max_attempts}.")
    db.commit()
    db.refresh(assignment)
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


def latest_student_submission(db: OrmSession, student: User, assignment_id: int) -> tuple[Assignment, Submission] | None:
    row = db.execute(
        select(Assignment, Submission)
        .join(Submission, Submission.assignment_id == Assignment.id)
        .join(Enrollment, Enrollment.class_id == Assignment.class_id)
        .where(
            Assignment.id == assignment_id,
            Assignment.kind.in_(("practice", "writing", "speaking")),
            Enrollment.student_id == student.id,
            Enrollment.status == "active",
            Submission.student_id == student.id,
        )
        .order_by(Submission.attempt_no.desc())
        .limit(1)
    ).first()
    return (row[0], row[1]) if row is not None else None


def student_todo(db: OrmSession, student: User) -> list[dict]:
    """Bài được giao cho lớp của học sinh, kèm trạng thái làm bài của chính em đó."""
    enrollment = db.execute(
        select(Enrollment).where(Enrollment.student_id == student.id,
                                 Enrollment.status == "active")
    ).scalars().first()
    if enrollment is None:
        return []

    assignments = list(
        db.execute(
            select(Assignment)
            .where(Assignment.class_id == enrollment.class_id,
                   Assignment.kind != "placement")   # placement có màn hình riêng
            .order_by(Assignment.deadline.is_(None), Assignment.deadline)
        ).scalars()
    )
    out = []
    for a in assignments:
        subs = list(
            db.execute(
                select(Submission).where(Submission.assignment_id == a.id,
                                         Submission.student_id == student.id)
                .order_by(Submission.attempt_no.desc())
            ).scalars()
        )
        best = max((s.final_score for s in subs if s.final_score is not None), default=None)
        out.append({
            "assignment": a,
            "attempts_used": len(subs),
            "attempts_left": max(0, a.max_attempts - len(subs)),
            "best": best,
            "last": subs[0] if subs else None,
            "overdue": bool(a.deadline and a.deadline < datetime.utcnow()),
        })
    return out
