"""routers/api_misc.py — JSON cho bài nói, phụ huynh và quản trị.

Tách file để api.py không vượt 500 dòng (NFR5).
"""
from __future__ import annotations

from fastapi import APIRouter, Body, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from app.db import get_db
from app.models import Lesson, Submission, User
from app.routers.api import api_user
from app.services import admin as admin_svc
from app.services import badges as badges_svc
from app.services import object_storage
from app.services import parent as parent_svc
from app.services import report as report_svc
from app.services import speaking as speaking_svc
from app.services.security import has_role, parse_extra_roles
from app.services.storage import ALLOWED_EXT, MAX_AUDIO_BYTES

router = APIRouter(prefix="/api", tags=["api-misc"])


def role_only(*roles: str):
    def _dep(user: User = Depends(api_user)) -> User:
        if not has_role(user, *roles):
            raise HTTPException(status_code=403, detail="Bạn không có quyền truy cập chức năng này")
        return user

    return _dep


# ------------------------------------------------------------------ bài nói


@router.get("/speaking/{lesson_id}")
def speaking_state(lesson_id: int, user: User = Depends(role_only("student")),
                   db: OrmSession = Depends(get_db), assignment_id: int | None = None):
    from app.services import assignments as asg_svc

    state = speaking_svc.speaking_state(db, user, lesson_id, assignment_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài nói")
    last = state["last"]
    a = state["assignment"]
    return {
        "lesson": {"id": state["lesson"].id, "title": state["lesson"].title},
        "assignment_id": a.id if a is not None else None,
        "is_self": state["is_self"],
        "title": a.title if a is not None else f"Tự luyện nói — {state['lesson'].title}",
        "policy": state["policy"],
        "deadline": asg_svc.deadline_iso(state["deadline"]),
        "prompt": state["prompt"], "attempts_left": state["attempts_left"],
        "max_attempts": state["max_attempts"],
        "last": ({"id": last.id, "status": last.status, "score": last.final_score,
                  "attempt_no": last.attempt_no, "late_days": last.late_days,
                  "submitted_at": asg_svc.deadline_iso(last.submitted_at),
                  "has_audio": bool(last.audio_path)}
                 if last else None),
    }


@router.post("/speaking/{lesson_id}/upload")
def speaking_upload(lesson_id: int, file: UploadFile | None = File(None),
                    user: User = Depends(role_only("student")),
                    db: OrmSession = Depends(get_db),
                    assignment_id: int | None = None, request_id: str | None = None):
    if object_storage.enabled():
        raise HTTPException(409, "Dùng luồng tải trực tiếp cho bản triển khai cloud")
    if file is None:
        raise HTTPException(status_code=422, detail="Chưa chọn file ghi âm")
    data = file.file.read(MAX_AUDIO_BYTES + 1)
    sub, error = speaking_svc.submit_speaking(
        db, user, lesson_id, file.filename or "bai-noi.webm", data,
        assignment_id=assignment_id, request_id=request_id,
    )
    if error:
        raise HTTPException(status_code=422, detail=error)
    return {"ok": True, "submission_id": sub.id, "assignment_id": sub.assignment_id,
            "attempt_no": sub.attempt_no, "late_days": sub.late_days}


class UploadDetails(BaseModel):
    filename: str
    size: int


class UploadedMedia(BaseModel):
    key: str
    title: str = ""
    request_id: str | None = None


def speaking_upload_state(db: OrmSession, user: User, lesson_id: int, assignment_id: int | None = None) -> dict:
    state = speaking_svc.speaking_state(db, user, lesson_id, assignment_id)
    if state is None:
        raise HTTPException(404, "Không tìm thấy bài nói")
    return state


@router.post("/speaking/{lesson_id}/upload/prepare")
def prepare_speaking_upload(lesson_id: int, details: UploadDetails,
                            user: User = Depends(role_only("student")),
                            db: OrmSession = Depends(get_db),
                            assignment_id: int | None = None):
    if not object_storage.enabled():
        raise HTTPException(404)
    state = speaking_upload_state(db, user, lesson_id, assignment_id)
    if state["attempts_left"] <= 0:
        raise HTTPException(422, "Bạn đã hết lượt nộp bài nói này.")
    return object_storage.prepare(f"speaking/{user.id}/{lesson_id}", details.filename,
                                  details.size, ALLOWED_EXT, MAX_AUDIO_BYTES)


@router.post("/speaking/{lesson_id}/upload/complete")
def complete_speaking_upload(lesson_id: int, upload: UploadedMedia,
                             user: User = Depends(role_only("student")),
                             db: OrmSession = Depends(get_db),
                             assignment_id: int | None = None):
    if not object_storage.enabled():
        raise HTTPException(404)
    db.get(User, user.id, with_for_update=True)
    state = speaking_upload_state(db, user, lesson_id, assignment_id)
    path = object_storage.final_key(f"speaking/{user.id}/{lesson_id}", upload.key, ALLOWED_EXT)
    if state["assignment"] is not None:
        existing = db.scalar(select(Submission).where(
            Submission.assignment_id == state["assignment"].id,
            Submission.student_id == user.id, Submission.audio_path == path,
        ))
        if existing is not None:
            return {"ok": True, "submission_id": existing.id, "assignment_id": existing.assignment_id}
    if state["attempts_left"] <= 0:
        raise HTTPException(422, "Bạn đã hết lượt nộp bài nói này.")
    object_storage.promote(upload.key, path, MAX_AUDIO_BYTES)
    submission = speaking_svc.save_submission(db, user.id, state, path, request_id=upload.request_id)
    return {"ok": True, "submission_id": submission.id, "assignment_id": submission.assignment_id}


@router.delete("/speaking/submissions/{submission_id}/audio")
def speaking_delete_audio(submission_id: int, user: User = Depends(role_only("student")),
                          db: OrmSession = Depends(get_db)):
    ok, error = speaking_svc.delete_student_audio(db, user, submission_id)
    if not ok:
        if error and "Không tìm thấy" in error:
            raise HTTPException(status_code=404, detail=error)
        if error and "quyền" in error:
            raise HTTPException(status_code=403, detail=error)
        raise HTTPException(status_code=422, detail=error)
    return {"ok": True}


# ------------------------------------------------------------------ phụ huynh


@router.get("/parent/children")
def parent_children(user: User = Depends(role_only("parent")), db: OrmSession = Depends(get_db)):
    links = parent_svc.visible_links(db, user)
    out = []
    for link in links:
        student = db.get(User, link.student_id)
        out.append({"student_id": link.student_id,
                    "name": (student.full_name or student.email) if student else "",
                    "status": link.status})
    return {"items": out}


@router.post("/parent/link")
def parent_link(payload: dict = Body(...), user: User = Depends(role_only("parent")),
                db: OrmSession = Depends(get_db)):
    _, error = parent_svc.request_link(db, user, str(payload.get("invite_code", "")))
    if error:
        raise HTTPException(status_code=409, detail=error)
    return {"ok": True, "status": "pending"}


@router.delete("/parent/link/{student_id}", dependencies=[Depends(role_only("parent"))])
def deny_parent_revocation(student_id: int):
    raise HTTPException(status_code=403, detail=parent_svc.REVOKE_STAFF_ONLY)


@router.get("/staff/parent-links")
def staff_parent_links(user: User = Depends(role_only("teacher", "admin")), db: OrmSession = Depends(get_db)):
    def row(r):
        parent = r["parent"]
        return {"id": r["link"].id, "student": r["student"].full_name or r["student"].email,
                "klass": r["klass"].name if r["klass"] else None,
                "parent": (parent.full_name or parent.email) if parent else "",
                "parent_email": parent.email if parent else ""}

    return {
        "items": [row(r) for r in parent_svc.approved_for_staff(db, user)],
        "requests": [row(r) for r in parent_svc.pending_for_teacher(db, user)] if has_role(user, "teacher") else None,
    }


@router.post("/staff/parent-links/{link_id}/revoke")
def staff_revoke_parent_link(
    link_id: int, user: User = Depends(role_only("teacher", "admin")), db: OrmSession = Depends(get_db),
):
    if not parent_svc.revoke(db, user, link_id):
        raise HTTPException(status_code=404, detail="Không tìm thấy liên kết phụ huynh.")
    return {"ok": True}


@router.get("/parent/report/{student_id}")
def parent_report(student_id: int, user: User = Depends(role_only("parent")),
                  db: OrmSession = Depends(get_db)):
    if not parent_svc.can_view(db, user, student_id):
        raise HTTPException(status_code=403, detail="Chưa được duyệt xem báo cáo của học sinh này")
    student = db.get(User, student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy học sinh")
    r = report_svc.student_report(db, student)
    return {
        "student": {"id": student.id, "name": student.full_name or student.email,
                    "cefr": student.cefr_level},
        "minutes": r["minutes"], "skills": r["skills"],
        "weakest": r["weakest"], "submitted": r["submitted_assignments"],
        "submitted_assignments": r["submitted_assignments"], "attempts": r["attempts"],
        "overdue_missing": r["overdue_missing"],
        "videos": r.get("videos"),
        "weekly": r["weekly"],
    }


@router.get("/reports/student/{student_id}")
def student_report(student_id: int, user: User = Depends(api_user),
                   db: OrmSession = Depends(get_db)):
    """Học sinh xem báo cáo của mình; giáo viên xem học sinh lớp mình; quản trị chỉ đọc."""
    allowed = user.id == student_id
    if not allowed and has_role(user, "teacher"):
        from app.models import Class, Enrollment

        allowed = db.query(Enrollment).join(Class, Class.id == Enrollment.class_id).filter(
            Enrollment.student_id == student_id, Class.teacher_id == user.id, Enrollment.status == "active"
        ).first() is not None
    if not allowed and has_role(user, "admin"):
        allowed = True
    if not allowed:
        raise HTTPException(status_code=403, detail="Bạn chỉ được xem dữ liệu của mình")

    student = db.get(User, student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy học sinh")
    scope=None
    if user.id!=student_id and not has_role(user,"admin"):
        from app.services.placement import active_class
        scope=active_class(db,student_id).id
    r = report_svc.student_report(db, student,class_id=scope)
    return {
        "student": {"id": student.id, "name": student.full_name or student.email,
                    "cefr": student.cefr_level},
        "minutes": r["minutes"], "skills": r["skills"], "weakest": r["weakest"],
        "submitted_assignments": r["submitted_assignments"], "attempts": r["attempts"],
        "overdue_missing": r["overdue_missing"],
        "videos": r.get("videos"),
        "weekly": r["weekly"],
        "badges": badges_svc.badges_for_student(db, student.id) if scope is None else [],
        "recent": [{"title": x["assignment"].title, "score": x["submission"].final_score,
                    "late_days": x["submission"].late_days, "attempt_no": x["submission"].attempt_no,
                    "is_self": x["assignment"].source == "self",
                    "status": x["submission"].status,
                    "at": x["submission"].submitted_at.strftime("%d/%m %H:%M")}
                   for x in r["submissions"]],
    }


# ------------------------------------------------------------------ quản trị


@router.get("/admin/audit")
def admin_audit(action: str = "", limit: int = 100, user: User = Depends(role_only("admin")),
                db: OrmSession = Depends(get_db)):
    from app.services import audit as audit_svc

    rows = audit_svc.recent(db, limit=max(1, min(500, limit)), action=action)
    return {"items": [{"id": r.id, "at": r.created_at.strftime("%d/%m/%Y %H:%M"),
                       "actor": r.actor_email, "action": r.action,
                       "action_label": audit_svc.ACTIONS.get(r.action, r.action),
                       "target": r.target, "detail": r.detail} for r in rows],
            "actions": audit_svc.ACTIONS}


@router.get("/admin/users")
def admin_users(role: str = "", q: str = "", page: int = 1, size: int = 20,
                user: User = Depends(role_only("admin")), db: OrmSession = Depends(get_db)):
    from app.services.security import recent_logins
    all_rows = admin_svc.list_users(db, role or None, q)
    size = max(5, min(100, size))
    total = len(all_rows)
    pages = max(1, (total + size - 1) // size)
    page = max(1, min(page, pages))
    start = (page - 1) * size
    return {
        "items": [
            {"id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role,
             "extra_roles": parse_extra_roles(getattr(u, "extra_roles", "")),
             "active": u.is_active,
             "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
             "login_history": [v.isoformat()+"Z" for v in recent_logins(db,u.id)]}
            for u in all_rows[start:start + size]
        ],
        "total": total, "page": page, "pages": pages, "size": size,
        "roles": list(admin_svc.ROLES),
    }


@router.post("/admin/users")
def admin_create_user(payload: dict = Body(...), user: User = Depends(role_only("admin")),
                      db: OrmSession = Depends(get_db)):
    _, error = admin_svc.create_user(db, str(payload.get("email", "")),
                                     str(payload.get("full_name", "")),
                                     str(payload.get("role", "teacher")),
                                     str(payload.get("password", "")))
    if error:
        raise HTTPException(status_code=422, detail=error)
    return {"ok": True}


@router.post("/admin/users/{user_id}/toggle")
def admin_toggle(user_id: int, user: User = Depends(role_only("admin")),
                 db: OrmSession = Depends(get_db)):
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản")
    if target.id == user.id:
        raise HTTPException(status_code=422, detail="Không tự khoá tài khoản của mình")
    new_active = not target.is_active
    admin_svc.set_active(db, user_id, new_active, actor=user)
    return {"ok": True, "active": new_active}


@router.post("/admin/users/{user_id}/reset-password")
def admin_reset_password(user_id: int, payload: dict = Body(...),
                         user: User = Depends(role_only("admin")),
                         db: OrmSession = Depends(get_db)):
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản")
    _, error = admin_svc.reset_password(db, user_id, str(payload.get("new_password", "")), actor=user)
    if error:
        raise HTTPException(status_code=422, detail=error)
    return {"ok": True}


@router.post("/admin/users/{user_id}/roles")
def admin_set_roles(user_id: int, payload: dict = Body(...),
                    user: User = Depends(role_only("admin")),
                    db: OrmSession = Depends(get_db)):
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản")
    raw_roles = payload.get("extra_roles", [])
    if not isinstance(raw_roles, list):
        raise HTTPException(status_code=422, detail="extra_roles phải là danh sách")
    updated, error = admin_svc.set_extra_roles(db, user_id, raw_roles, actor=user)
    if error:
        raise HTTPException(status_code=422, detail=error)
    return {"ok": True, "extra_roles": parse_extra_roles(updated.extra_roles)}


@router.get("/admin/lessons")
def admin_lessons(user: User = Depends(role_only("admin")), db: OrmSession = Depends(get_db)):
    rows = db.execute(select(Lesson).order_by(Lesson.code)).scalars().all()
    return {"items": [{"id": l.id, "code": l.code, "title": l.title} for l in rows]}


@router.post("/admin/import")
def admin_import(lesson_id: int = Body(...), user: User = Depends(role_only("admin")),
                 db: OrmSession = Depends(get_db)):
    raise HTTPException(status_code=415, detail="Dùng /import-upload (multipart) cho thao tác này")


@router.post("/admin/import-upload")
def admin_import_upload(lesson_id: int = 0, file: UploadFile | None = File(None),
                        user: User = Depends(role_only("admin")),
                        db: OrmSession = Depends(get_db)):
    lesson = db.get(Lesson, lesson_id) if lesson_id else None
    if lesson is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài học")
    if file is None:
        raise HTTPException(status_code=422, detail="Chưa chọn file Excel")
    data = file.file.read(5 * 1024 * 1024 + 1)
    if len(data)>5*1024*1024:
        raise HTTPException(413,"File Excel vượt quá 5 MB")
    if not (file.filename or "").lower().endswith((".xlsx", ".xlsm")):
        raise HTTPException(status_code=422, detail="Chỉ nhận file .xlsx")
    result = admin_svc.import_questions(db, lesson, data)
    return {"added": result["added"], "errors": result["errors"]}
