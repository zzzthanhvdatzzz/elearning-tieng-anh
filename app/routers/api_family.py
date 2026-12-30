"""routers/api_family.py — API liên hệ gia đình, xác minh không cần đăng nhập và báo cáo tháng (V4)."""
from __future__ import annotations

import os
import re
from datetime import datetime

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session as OrmSession

from app.db import get_db
from app.models import Class, FamilyContact, Lesson, MonthlyReportDelivery, TeacherMonthlyNote, Unit, User
from app.routers.api import api_user
from app.routers.api_misc import role_only
from app.routers.api_teacher import teacher_only
from app.services import classes as cls_svc
from app.services import family_contacts as fc_svc
from app.services import monthly_report as mr_svc
from app.services.security import has_role

router = APIRouter(prefix="/api", tags=["api-family"])


def _report_month(month: str | None) -> str:
    if not month:
        return mr_svc.previous_month_key()
    try:
        if re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", month):
            mr_svc.month_bounds_utc(month)
            return month
    except (ValueError, OverflowError):
        pass
    raise HTTPException(422, "Kỳ tháng không hợp lệ. Hãy dùng định dạng YYYY-MM.")


def _owned_class(db: OrmSession, teacher: User, class_id: int) -> Class:
    klass = cls_svc.owned_class(db, teacher, class_id)
    if klass is None:
        raise HTTPException(404, "Không tìm thấy lớp.")
    return klass


# ------------------------------------------------------------------ giáo viên: liên hệ gia đình theo lớp


@router.get("/teacher/classes/{class_id}/family-contacts")
def teacher_family_contacts(
    class_id: int, month: str | None = None,
    user: User = Depends(teacher_only), db: OrmSession = Depends(get_db),
):
    klass = _owned_class(db, user, class_id)
    month_key = _report_month(month)
    roster = cls_svc.roster(db, klass)
    student_ids = [r["student"].id for r in roster]

    contacts_by_student: dict[int, FamilyContact] = {}
    if student_ids:
        for c in db.scalars(
            select(FamilyContact).where(FamilyContact.student_id.in_(student_ids)).order_by(FamilyContact.id.asc())
        ):
            contacts_by_student[c.student_id] = c

    deliveries_by_student: dict[int, MonthlyReportDelivery] = {}
    if student_ids:
        for d in db.scalars(
            select(MonthlyReportDelivery)
            .join(FamilyContact, FamilyContact.id == MonthlyReportDelivery.contact_id)
            .where(
                MonthlyReportDelivery.student_id.in_(student_ids),
                FamilyContact.class_id == klass.id,
                MonthlyReportDelivery.month_key == month_key,
            ).order_by(MonthlyReportDelivery.id)
        ):
            deliveries_by_student[d.student_id] = d

    notes_by_student = {
        n.student_id: n
        for n in db.scalars(
            select(TeacherMonthlyNote).where(
                TeacherMonthlyNote.class_id == klass.id, TeacherMonthlyNote.month_key == month_key,
            )
        )
    }

    items = []
    counts = {"total": len(roster), "verified": 0, "pending": 0, "missing": 0, "failed": 0, "stopped": 0}
    for r in roster:
        st = r["student"]
        c = contacts_by_student.get(st.id)
        deliv = deliveries_by_student.get(st.id)
        note = notes_by_student.get(st.id)
        status = c.status if c else "missing"
        if status == "verified":
            counts["verified"] += 1
        elif status == "missing":
            counts["missing"] += 1
        elif status in ("pending_student", "pending_teacher", "pending_parent"):
            counts["pending"] += 1
        else:
            counts["stopped"] += 1
        if deliv and deliv.status == "failed":
            counts["failed"] += 1

        items.append({
            "student_id": st.id,
            "student_name": st.full_name or st.email,
            "student_email": st.email,
            "contact_id": c.id if c else None,
            "parent_name": c.parent_name if c else "",
            "relation": c.relation if c else "Phụ huynh",
            "email": c.email if c else "",
            "masked_email": fc_svc.mask_email(c.email) if c else "",
            "status": status,
            "status_label": fc_svc.STATUS_LABELS.get(status, status),
            "paused_reason": c.paused_reason if c else None,
            "student_confirmed": bool(c and c.student_confirmed_at),
            "teacher_approved": bool(c and c.teacher_approved_at),
            "parent_confirmed": bool(c and c.parent_confirmed_at),
            "delivery_status": deliv.status if deliv else None,
            "delivery_month": deliv.month_key if deliv else None,
            "delivery_email": fc_svc.mask_email(deliv.recipient_email) if deliv else None,
            "delivery_error": deliv.last_error if deliv else None,
            "teacher_note": note.note if note else "",
            "teacher_action_tip": note.action_tip if note else "",
        })
    return {"month_key": month_key, "counts": counts, "items": items, "smtp_configured": bool(os.getenv("SMTP_HOST"))}


@router.post("/teacher/classes/{class_id}/family-contacts")
def teacher_propose_contact(
    class_id: int, payload: dict = Body(...),
    user: User = Depends(teacher_only), db: OrmSession = Depends(get_db),
):
    klass = _owned_class(db, user, class_id)
    try:
        student_id = int(payload.get("student_id", 0))
    except (TypeError, ValueError):
        raise HTTPException(422, "Thiếu mã học sinh.")
    contact, err = fc_svc.propose_by_teacher(
        db, user, klass, student_id,
        str(payload.get("email", "")),
        str(payload.get("parent_name", "")),
        str(payload.get("relation", "Phụ huynh")),
    )
    if err:
        raise HTTPException(422, err)
    return {"ok": True, "contact_id": contact.id, "status": contact.status}


@router.post("/teacher/classes/{class_id}/family-contacts/bulk")
def teacher_bulk_contacts(
    class_id: int, payload: dict = Body(...),
    user: User = Depends(teacher_only), db: OrmSession = Depends(get_db),
):
    """Nhập nhanh nhiều email phụ huynh theo lớp (mỗi dòng: email_hoc_sinh, email_phu_huynh, ten, quan_he)."""
    klass = _owned_class(db, user, class_id)
    raw_rows = payload.get("rows")
    if not isinstance(raw_rows, list) or not raw_rows or len(raw_rows) > 200:
        raise HTTPException(422, "Cần gửi từ 1 đến 200 dòng.")
    roster_map = {r["student"].email.strip().lower(): r["student"].id for r in cls_svc.roster(db, klass)}
    added, errors = 0, []
    for idx, item in enumerate(raw_rows, start=1):
        if not isinstance(item, dict):
            errors.append({"row": idx, "message": "Dữ liệu dòng không hợp lệ."})
            continue
        st_email = str(item.get("student_email", "")).strip().lower()
        sid = roster_map.get(st_email)
        if sid is None:
            errors.append({"row": idx, "message": f"Không thấy học sinh '{st_email}' trong lớp này."})
            continue
        _, err = fc_svc.propose_by_teacher(
            db, user, klass, sid,
            str(item.get("parent_email", "")),
            str(item.get("parent_name", "")),
            str(item.get("relation", "Phụ huynh")),
        )
        if err:
            errors.append({"row": idx, "message": err})
        else:
            added += 1
    return {"added": added, "errors": errors}


@router.post("/teacher/classes/{class_id}/family-contacts/{contact_id}/approve")
def teacher_approve_contact(
    class_id: int, contact_id: int,
    user: User = Depends(teacher_only), db: OrmSession = Depends(get_db),
):
    klass = _owned_class(db, user, class_id)
    res, err = fc_svc.teacher_approve(db, user, klass, contact_id)
    if err:
        raise HTTPException(422, err)
    out = {"ok": True, "status": res["contact"].status}
    if not os.getenv("SMTP_HOST"):
        out["confirm_url"] = f"{fc_svc.public_web_base()}/family/confirm?token={res['verify_token']}"
    return out


@router.post("/teacher/classes/{class_id}/family-contacts/{contact_id}/resend")
def teacher_resend_contact(
    class_id: int, contact_id: int,
    user: User = Depends(teacher_only), db: OrmSession = Depends(get_db),
):
    klass = _owned_class(db, user, class_id)
    res, err = fc_svc.resend_verification(db, user, klass, contact_id)
    if err:
        raise HTTPException(422, err)
    out = {"ok": True, "status": res["contact"].status}
    if not os.getenv("SMTP_HOST"):
        out["confirm_url"] = f"{fc_svc.public_web_base()}/family/confirm?token={res['verify_token']}"
    return out


@router.post("/teacher/classes/{class_id}/family-contacts/{contact_id}/pause")
def teacher_pause_contact(
    class_id: int, contact_id: int, payload: dict = Body(default={}),
    user: User = Depends(teacher_only), db: OrmSession = Depends(get_db),
):
    klass = _owned_class(db, user, class_id)
    contact = db.get(FamilyContact, contact_id)
    if (contact is None or contact.class_id != klass.id
            or not fc_svc._active_enrollment_in_class(db, klass, contact.student_id)):
        raise HTTPException(404, "Không tìm thấy liên hệ gia đình.")
    fc_svc.pause_contact(db, user, contact, str(payload.get("reason", "Giáo viên tạm dừng gửi")))
    return {"ok": True, "status": contact.status}


@router.put("/teacher/classes/{class_id}/monthly-notes/{student_id}")
def save_monthly_note(
    class_id: int, student_id: int, payload: dict = Body(...),
    user: User = Depends(teacher_only), db: OrmSession = Depends(get_db),
):
    klass = _owned_class(db, user, class_id)
    if not fc_svc._active_enrollment_in_class(db, klass, student_id):
        raise HTTPException(404, "Học sinh không thuộc lớp này.")
    month_key = _report_month(str(payload.get("month_key") or "").strip() or None)
    note_text = str(payload.get("note") or "").strip()[:1000]
    tip_text = str(payload.get("action_tip") or "").strip()[:500]
    row = db.scalar(select(TeacherMonthlyNote).where(
        TeacherMonthlyNote.class_id == klass.id,
        TeacherMonthlyNote.student_id == student_id,
        TeacherMonthlyNote.month_key == month_key,
    ))
    if row is None:
        row = TeacherMonthlyNote(
            class_id=klass.id, student_id=student_id, month_key=month_key,
            teacher_id=user.id, note=note_text, action_tip=tip_text,
        )
        db.add(row)
    else:
        row.teacher_id = user.id
        row.note = note_text
        row.action_tip = tip_text
    db.commit()
    return {"ok": True}


@router.get("/teacher/classes/{class_id}/monthly-preview")
def teacher_monthly_preview(
    class_id: int, month: str | None = None, student_id: int | None = None,
    user: User = Depends(teacher_only), db: OrmSession = Depends(get_db),
):
    """Giáo viên xem trước số người đủ điều kiện, chưa xác nhận và 1 thư mẫu của kỳ tháng."""
    klass = _owned_class(db, user, class_id)
    month_key = _report_month(month)
    roster = cls_svc.roster(db, klass)
    eligible = unverified = missing = 0
    sample_student = None
    sample_contact = None
    for r in roster:
        st = r["student"]
        c = fc_svc.current_contact_for_student(db, st.id)
        if c is None:
            missing += 1
        elif c.status == "verified" and fc_svc.is_contact_authorized(db, c)[0]:
            eligible += 1
            if sample_student is None or st.id == student_id:
                sample_student, sample_contact = st, c
        else:
            unverified += 1
        if student_id and st.id == student_id and sample_student is None:
            sample_student, sample_contact = st, c

    if sample_student is None and roster:
        sample_student = roster[0]["student"]
    sample = None
    if sample_student is not None:
        dummy = sample_contact or FamilyContact(
            student_id=sample_student.id, class_id=klass.id,
            parent_name="Quý phụ huynh", relation="Phụ huynh", email="phuhuynh@example.invalid",
        )
        subject, body, summary = mr_svc.render_monthly_email(db, dummy, sample_student, month_key)
        sample = {"student_name": sample_student.full_name or sample_student.email,
                  "subject": subject, "body": body, "summary": summary}
    return {
        "month_key": month_key,
        "eligible": eligible,
        "unverified": unverified,
        "missing": missing,
        "smtp_configured": bool(os.getenv("SMTP_HOST")),
        "sample": sample,
    }


# ------------------------------------------------------------------ học sinh: hồ sơ email phụ huynh


@router.get("/student/family-contact")
def student_family_contact(user: User = Depends(api_user), db: OrmSession = Depends(get_db)):
    if not has_role(user, "student"):
        raise HTTPException(403, "Chỉ dành cho học sinh.")
    c = fc_svc.current_contact_for_student(db, user.id)
    if c is None:
        return {"contact": None}
    return {
        "contact": {
            "id": c.id,
            "parent_name": c.parent_name,
            "relation": c.relation,
            "masked_email": fc_svc.mask_email(c.email),
            "status": c.status,
            "status_label": fc_svc.STATUS_LABELS.get(c.status, c.status),
            "proposed_by": c.proposed_by,
            "paused_reason": c.paused_reason,
            "can_confirm": c.status == "pending_student",
        }
    }


@router.post("/student/family-contact")
def student_propose_contact(payload: dict = Body(...), user: User = Depends(api_user),
                            db: OrmSession = Depends(get_db)):
    if not has_role(user, "student"):
        raise HTTPException(403, "Chỉ dành cho học sinh.")
    c, err = fc_svc.propose_by_student(
        db, user,
        str(payload.get("email", "")),
        str(payload.get("parent_name", "")),
        str(payload.get("relation", "Phụ huynh")),
    )
    if err:
        raise HTTPException(422, err)
    return {"ok": True, "status": c.status, "masked_email": fc_svc.mask_email(c.email)}


@router.post("/student/family-contact/confirm")
def student_confirm_contact(user: User = Depends(api_user), db: OrmSession = Depends(get_db)):
    if not has_role(user, "student"):
        raise HTTPException(403, "Chỉ dành cho học sinh.")
    res, err = fc_svc.student_confirm(db, user)
    if err:
        raise HTTPException(422, err)
    out = {"ok": True, "status": res["contact"].status}
    if res.get("verify_token") and not os.getenv("SMTP_HOST"):
        out["confirm_url"] = f"{fc_svc.public_web_base()}/family/confirm?token={res['verify_token']}"
    return out


# ------------------------------------------------------------------ công khai (không cần đăng nhập): phụ huynh xác nhận / báo nhầm / dừng nhận


@router.get("/family/public/verify")
def public_inspect_verify(token: str = "", db: OrmSession = Depends(get_db)):
    info, err = fc_svc.inspect_token(db, token, verify_only=True)
    if err:
        raise HTTPException(404, err)
    return info


@router.post("/family/public/confirm")
def public_confirm_parent(payload: dict = Body(...), db: OrmSession = Depends(get_db)):
    res, err = fc_svc.confirm_by_parent(db, str(payload.get("token", "")))
    if err:
        raise HTTPException(422, err)
    return {"ok": True, "student_name": res["student_name"], "class_name": res["class_name"]}


@router.get("/family/public/action")
def public_inspect_action(token: str = "", db: OrmSession = Depends(get_db)):
    info, err = fc_svc.inspect_token(db, token, verify_only=False)
    if err:
        raise HTTPException(404, err)
    return info


@router.post("/family/public/wrong-person")
def public_wrong_person(payload: dict = Body(...), db: OrmSession = Depends(get_db)):
    res, err = fc_svc.report_wrong_person(db, str(payload.get("token", "")))
    if err:
        raise HTTPException(422, err)
    return res


@router.post("/family/public/unsubscribe")
def public_unsubscribe(payload: dict = Body(...), db: OrmSession = Depends(get_db)):
    res, err = fc_svc.unsubscribe_contact(db, str(payload.get("token", "")))
    if err:
        raise HTTPException(422, err)
    return res


# ------------------------------------------------------------------ quản trị: giám sát gửi báo cáo tháng & sức khỏe học liệu


@router.get("/admin/family-reports")
def admin_family_reports(
    month: str | None = None, user: User = Depends(role_only("admin")), db: OrmSession = Depends(get_db),
):
    month_key = _report_month(month)
    contact_counts = dict(
        db.execute(select(FamilyContact.status, func.count()).group_by(FamilyContact.status)).all()
    )
    deliveries = list(db.scalars(
        select(MonthlyReportDelivery)
        .where(MonthlyReportDelivery.month_key == month_key)
        .order_by(MonthlyReportDelivery.created_at.desc(), MonthlyReportDelivery.id.desc())
        .limit(100)
    ))
    student_ids = {d.student_id for d in deliveries}
    students = {u.id: u for u in db.scalars(select(User).where(User.id.in_(student_ids)))} if student_ids else {}
    deliv_counts = dict(db.execute(
        select(MonthlyReportDelivery.status, func.count())
        .where(MonthlyReportDelivery.month_key == month_key)
        .group_by(MonthlyReportDelivery.status)
    ).all())
    active_contacts = db.execute(
        select(FamilyContact, User).join(User, User.id == FamilyContact.student_id)
        .where(FamilyContact.status.in_(fc_svc.PAUSABLE_CONTACT_STATUSES))
        .order_by(User.full_name, FamilyContact.id)
    ).all()

    approved_lessons = db.scalar(select(func.count(Lesson.id)).where(Lesson.review_status == "approved")) or 0
    draft_lessons = db.scalar(select(func.count(Lesson.id)).where(Lesson.review_status == "draft")) or 0
    units_count = db.scalar(select(func.count(Unit.id)).where(Unit.grade > 0)) or 0

    return {
        "month_key": month_key,
        "smtp_configured": bool(os.getenv("SMTP_HOST")),
        "contact_counts": contact_counts,
        "delivery_counts": deliv_counts,
        "content_health": {"units": units_count, "approved_lessons": approved_lessons, "draft_lessons": draft_lessons},
        "active_contacts": [
            {"id": c.id, "student_name": st.full_name or st.email, "email": c.email,
             "status_label": fc_svc.STATUS_LABELS[c.status]}
            for c, st in active_contacts
        ],
        "deliveries": [
            {
                "id": d.id,
                "month_key": d.month_key,
                "student_name": (students[d.student_id].full_name or students[d.student_id].email) if d.student_id in students else str(d.student_id),
                "recipient_email": d.recipient_email,
                "status": d.status,
                "attempts": d.attempts,
                "last_error": d.last_error,
                "sent_at": d.sent_at.strftime("%d/%m/%Y %H:%M") if d.sent_at else None,
            }
            for d in deliveries
        ],
    }


@router.post("/admin/family-reports/contacts/{contact_id}/pause")
def admin_pause_contact(
    contact_id: int, user: User = Depends(role_only("admin")), db: OrmSession = Depends(get_db),
):
    contact = db.get(FamilyContact, contact_id)
    if contact is None:
        raise HTTPException(404, "Không tìm thấy liên hệ gia đình.")
    fc_svc.pause_contact(db, user, contact, "Quản trị viên tạm dừng gửi")
    return {"ok": True, "status": contact.status}


@router.post("/admin/family-reports/run")
def admin_run_monthly(payload: dict = Body(default={}), user: User = Depends(role_only("admin"))):
    from app.jobs import monthly_email

    month_key = _report_month(str(payload.get("month_key") or "").strip() or None)
    send = bool(payload.get("send", True))
    return monthly_email.run_monthly(month_key=month_key, send=send)


@router.post("/admin/family-reports/deliveries/{delivery_id}/retry")
def admin_retry_delivery(delivery_id: int, user: User = Depends(role_only("admin")),
                         db: OrmSession = Depends(get_db)):
    from app.jobs import monthly_email

    deliv, err = monthly_email.retry_delivery(db, delivery_id)
    if err:
        raise HTTPException(422, err)
    return {"ok": True, "status": deliv.status if deliv else "unknown"}
