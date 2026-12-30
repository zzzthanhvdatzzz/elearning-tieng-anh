"""Teacher-class controls for F11 / BR7. Placement retakes use their own approval flow."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Assignment, Lesson, Question, User
from app.routers.api_teacher import teacher_only
from app.services.classes import add_student_by_email, owned_class

router = APIRouter(prefix="/api/teacher/classes", tags=["api-teacher"])


@router.get("/{class_id}/lessons/{lesson_id}/question-options")
def question_options(class_id: int, lesson_id: int, teacher: User = Depends(teacher_only),
                     db: Session = Depends(get_db)):
    from app.services.assignments import lesson_preview, practice_credit_candidates

    klass = owned_class(db, teacher, class_id)
    lesson = db.get(Lesson, lesson_id)
    if klass is None or lesson is None or lesson.review_status != "approved" or lesson.unit.grade != klass.grade:
        raise HTTPException(404, "Không tìm thấy bài học.")
    preview = lesson_preview(lesson)
    preview["credit_candidates"] = practice_credit_candidates(db, klass, lesson, preview)
    return preview


class RosterBatch(BaseModel):
    emails: list[str] = Field(min_length=1, max_length=200)


@router.post("/{class_id}/students/bulk")
def bulk_enroll(class_id: int, payload: RosterBatch, teacher: User = Depends(teacher_only),
                db: Session = Depends(get_db)):
    klass = owned_class(db, teacher, class_id)
    if klass is None:
        raise HTTPException(404, "Không tìm thấy lớp.")
    errors = []
    for row, email in enumerate(payload.emails, 1):
        _, error = add_student_by_email(db, klass, email, commit=False)
        if error:
            errors.append({"row": row, "message": error})
    db.commit()
    return {"added": len(payload.emails) - len(errors), "errors": errors}


class AttemptLimit(BaseModel):
    max_attempts: int = Field(strict=True, ge=1, le=100)


@router.put("/{class_id}/assignments/{assignment_id}/attempt-limit")
def extend_attempts(class_id: int, assignment_id: int, payload: AttemptLimit,
                    teacher: User = Depends(teacher_only), db: Session = Depends(get_db)):
    if owned_class(db, teacher, class_id) is None:
        raise HTTPException(404, "Không tìm thấy lớp.")
    match = (Assignment.id == assignment_id, Assignment.class_id == class_id,
             Assignment.kind.in_(Assignment.CLASSWORK_KINDS))
    if db.scalar(select(Assignment.id).where(*match)) is None:
        raise HTTPException(404, "Không tìm thấy bài giao.")
    requested = payload.max_attempts
    # Absolute, monotone ceiling: a retried or stale request cannot issue duplicate turns
    # or lower a ceiling concurrently granted by the teacher.
    changed = db.execute(update(Assignment).where(*match, Assignment.max_attempts <= requested)
                         .values(max_attempts=requested).returning(Assignment.id)).scalar_one_or_none()
    if changed is None:
        raise HTTPException(409, "Chỉ có thể tăng số lượt làm.")
    db.commit()
    return {"ok": True, "max_attempts": requested}
