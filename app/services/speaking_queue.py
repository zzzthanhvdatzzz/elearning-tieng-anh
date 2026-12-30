"""services/speaking_queue.py — hàng đợi chấm bài nói cho giáo viên (nửa còn lại của F7)."""
from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from app.models import Assignment, AssignmentRecipient, Class, Enrollment, Lesson, Submission, User
from app.services import assignments as asg_svc
from app.services import grading, storage
from app.services.ownership import active_pair, owns_submission


def queue(db: OrmSession, teacher: User, only_pending: bool = True) -> list[dict]:
    stmt = (
        select(Submission, Assignment, User, Lesson, Class)
        .join(Assignment, Assignment.id == Submission.assignment_id)
        .join(User, User.id == Submission.student_id)
        .join(Class, Class.id == Assignment.class_id)
        .outerjoin(Lesson, Lesson.id == Assignment.lesson_id)
        .join(Enrollment, active_pair())
        .outerjoin(
            AssignmentRecipient,
            (AssignmentRecipient.assignment_id == Assignment.id)
            & (AssignmentRecipient.student_id == Submission.student_id),
        )
        .where(
            Assignment.kind == "speaking",
            Assignment.status == "published",
            Class.teacher_id == teacher.id,
            AssignmentRecipient.student_id.is_(None) | AssignmentRecipient.exempt.is_(False),
        )
    )
    if only_pending:
        stmt = stmt.where(Submission.status == "awaiting_teacher", Submission.audio_path.is_not(None))
        stmt = stmt.order_by(Submission.submitted_at.asc(), Submission.id.asc())
    else:
        stmt = stmt.where(Submission.status != "reopened").order_by(Submission.id.desc())

    rows = db.execute(stmt).all()
    out = []
    for sub, assignment, student, lesson, klass in rows:
        has_file = storage.has_audio(sub.audio_path)
        if only_pending and not has_file:
            continue
        vn_at = (sub.submitted_at + timedelta(hours=7)).strftime("%d/%m %H:%M") if sub.submitted_at else ""
        out.append({
            "id": sub.id,
            "student": student.full_name or student.email,
            "student_id": student.id,
            "klass": klass.name,
            "lesson": assignment.title if assignment.source == "teacher" else (lesson.title if lesson else assignment.title),
            "status": sub.status,
            "attempt_no": sub.attempt_no,
            "score": sub.final_score,
            "late_days": sub.late_days,
            "at": vn_at,
            "submitted_at": asg_svc.deadline_iso(sub.submitted_at),
            "wait_hours": grading.wait_hours(sub),
            "is_self": assignment.source == "self",
            "has_audio": has_file,
        })
    return out


def detail(db: OrmSession, teacher: User, submission_id: int) -> dict | None:
    sub = db.get(Submission, submission_id)
    if sub is None or not owns_submission(db, teacher, sub, ("speaking",)):
        return None
    assignment = db.get(Assignment, sub.assignment_id)
    if assignment is None or assignment.kind != "speaking":
        return None
    student = db.get(User, sub.student_id)
    lesson = db.get(Lesson, assignment.lesson_id) if assignment.lesson_id else None
    has_file = storage.has_audio(sub.audio_path)
    ctx = grading.grading_context(db, sub)
    return {
        "id": sub.id, "status": sub.status, "attempt_no": sub.attempt_no,
        "student": student.full_name or student.email if student else "",
        "lesson": assignment.title if assignment.source == "teacher" else (lesson.title if lesson else assignment.title),
        "audio": f"/api/submissions/{sub.id}/audio" if has_file else None,
        "audio_name": Path(sub.audio_path).name if has_file and sub.audio_path else None,
        "has_audio": has_file,
        "score": sub.final_score, "late_days": sub.late_days,
        **ctx,
    }
