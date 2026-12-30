"""routers/api_dashboard.py — một endpoint tổng quan cho trang chủ theo vai trò.

Mục đích: người dùng mở lên là thấy việc cần làm, không phải nhớ đường dẫn.
Mỗi vai trò trả về một cấu trúc khác nhau; frontend chỉ hiển thị.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session as OrmSession

from app.db import get_db
from app.models import (
    Assignment, Class, Enrollment, FamilyContact, Lesson, MonthlyReportDelivery, Submission, User,
)
from app.routers.api import api_user
from app.services import assignments as asg_svc
from app.services import learning as learning_svc
from app.services import video as video_svc
from app.services import placement as placement_svc

router = APIRouter(prefix="/api", tags=["api-dashboard"])


@router.get("/dashboard")
def dashboard(user: User = Depends(api_user), db: OrmSession = Depends(get_db)):
    klass = placement_svc.active_class(db, user.id) if user.role == "student" else None
    out: dict = {"role": user.role, "name": user.full_name or user.email}

    if user.role == "student":
        plan = learning_svc.units_for_student(db, user)
        path_total = sum(len(unit["lessons"]) for unit in plan)
        path_completed = sum(lesson["percent"] >= 100 for unit in plan for lesson in unit["lessons"])
        nxt = learning_svc.next_lesson(db, user, plan)
        todo = asg_svc.student_todo(db, user)
        pending_todo = [t for t in todo if t["needs_action"]]
        subs = db.execute(
            select(Submission, Assignment)
            .join(Assignment, Assignment.id == Submission.assignment_id)
            .where(Submission.student_id == user.id, Assignment.kind != "placement",
                   Submission.status.in_(("graded", "awaiting_teacher", "audio_removed")))
            .order_by(Submission.submitted_at.desc(), Submission.id.desc()).limit(5)
        ).all()
        out.update({
            "klass": {"name": klass.name, "grade": klass.grade} if klass else None,
            "next": ({"id": nxt["lesson"].id, "title": nxt["lesson"].title,
                      "unit": nxt["unit"].title} if nxt else None),
            "summary": learning_svc.progress_summary(db, user),
            "path_progress": {
                "completed": path_completed,
                "total": path_total,
                "percent": round(100 * path_completed / path_total) if path_total else 0,
            },
            "todo_count": len(pending_todo),
            "todo": [{"id": t["assignment"].id, "title": t["assignment"].title,
                      "kind": t["assignment"].kind, "lesson_id": t["assignment"].lesson_id,
                      "standalone_practice": t["assignment"].standalone_practice,
                      "state": t["state"], "policy": t["policy"],
                      "deadline": asg_svc.deadline_iso(t["deadline"]),
                      "attempts_left": t["attempts_left"],
                      "overdue": t["overdue"], "needs_revision": t["needs_revision"]}
                     for t in pending_todo[:5]],
            "recent": [{"id": s.id, "assignment_id": a.id, "title": a.title, "kind": a.kind,
                        "is_self": a.source == "self", "attempt_no": s.attempt_no,
                        "score": s.final_score, "late_days": s.late_days, "status": s.status,
                        "at": (s.submitted_at + timedelta(hours=7)).strftime("%d/%m %H:%M")} for s, a in subs],
            "units": [{"id": u["unit"].id, "title": u["unit"].title, "percent": u["percent"],
                       "lessons": len(u["lessons"])} for u in plan],
            "videos": video_svc.student_summary(db, user),
        })

    elif user.role == "teacher":
        classes = db.execute(select(Class).where(Class.teacher_id == user.id)).scalars().all()
        class_ids = [c.id for c in classes]
        students = db.execute(
            select(func.count()).select_from(Enrollment)
            .where(Enrollment.class_id.in_(class_ids), Enrollment.status == "active")
        ).scalar_one() if class_ids else 0
        from app.services import speaking_queue as speaking_q
        from app.services import writing as writing_svc
        pending_writing = len(writing_svc.teacher_queue(db, user)) if class_ids else 0
        pending_speaking = len(speaking_q.queue(db, user, only_pending=True)) if class_ids else 0
        pending = pending_writing + pending_speaking
        pending_family = db.execute(
            select(func.count()).select_from(FamilyContact)
            .where(FamilyContact.class_id.in_(class_ids) if class_ids else False,
                   FamilyContact.status == "pending_teacher")
        ).scalar_one() if class_ids else 0
        per_class = dict(db.execute(
            select(Enrollment.class_id, func.count())
            .where(Enrollment.class_id.in_(class_ids), Enrollment.status == "active")
            .group_by(Enrollment.class_id)
        ).all()) if class_ids else {}
        out.update({
            "classes": [{"id": c.id, "name": c.name, "grade": c.grade,
                         "join_code": c.join_code, "students": per_class.get(c.id, 0)} for c in classes],
            "students": students,
            "pending_grading": pending,
            "pending_writing": pending_writing,
            "pending_speaking": pending_speaking,
            "pending_family_contacts": pending_family,
        })

    elif user.role == "admin":
        out.update({
            "users": db.execute(select(func.count()).select_from(User).where(User.role != "parent")).scalar_one(),
            "students": db.execute(select(func.count()).select_from(User)
                                   .where(User.role == "student")).scalar_one(),
            "teachers": db.execute(select(func.count()).select_from(User)
                                   .where(User.role == "teacher")).scalar_one(),
            "classes": db.execute(select(func.count()).select_from(Class)).scalar_one(),
            "submissions": db.execute(select(func.count()).select_from(Submission)).scalar_one(),
            "verified_family_contacts": db.execute(
                select(func.count()).select_from(FamilyContact).where(FamilyContact.status == "verified")
            ).scalar_one(),
            "failed_monthly_deliveries": db.execute(
                select(func.count()).select_from(MonthlyReportDelivery).where(MonthlyReportDelivery.status == "failed")
            ).scalar_one(),
            "approved_lessons": db.execute(
                select(func.count()).select_from(Lesson).where(Lesson.review_status == "approved")
            ).scalar_one(),
            "draft_lessons": db.execute(
                select(func.count()).select_from(Lesson).where(Lesson.review_status == "draft")
            ).scalar_one(),
        })

    out["server_time"] = datetime.now().strftime("%d/%m/%Y %H:%M")
    return out
