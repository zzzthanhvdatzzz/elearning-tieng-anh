"""jobs/monthly_email.py — V4: tác vụ chốt và gửi báo cáo tháng lúc 07:00 ngày 1 (giờ Việt Nam).

- Idempotent tuyệt đối theo cặp (contact_id, student_id, month_key).
- Kiểm tra lại quyền (`is_contact_authorized`) ngay trước MỖI lần gửi và MỖI lần gửi lại.
- Tách bạch trạng thái: not_configured | preview_created | accepted_by_smtp | failed | cancelled.
  Không bao giờ suy ra "đã đọc".
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

from filelock import FileLock, Timeout
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db import SessionLocal
from app.models import FamilyContact, MonthlyReportDelivery, User
from app.services import family_contacts as fc_svc
from app.services import monthly_report as mr_svc
from app.services.assignments import VIETNAM_TIME

BASE_DIR = Path(__file__).resolve().parent.parent.parent
OUT_DIR = Path(os.getenv("MONTHLY_EMAIL_OUT_DIR", BASE_DIR / "data" / "out" / "monthly"))


def _eml_path(delivery: MonthlyReportDelivery) -> Path:
    return OUT_DIR / f"monthly-{delivery.month_key}-contact{delivery.contact_id}-student{delivery.student_id}.eml"


def _write_eml(delivery: MonthlyReportDelivery) -> tuple[EmailMessage, str | None]:
    msg = EmailMessage()
    msg["Subject"] = delivery.subject
    msg["From"] = os.getenv("SMTP_FROM") or "no-reply@elearning.local"
    msg["To"] = delivery.recipient_email
    msg.set_content(delivery.body)
    preview_path = None
    if not os.getenv("VERCEL"):
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        target = _eml_path(delivery)
        tmp = target.with_suffix(".tmp")
        tmp.write_bytes(bytes(msg))
        tmp.replace(target)
        preview_path = str(target)
    return msg, preview_path


def _ensure_action_token(contact: FamilyContact) -> str:
    raw = secrets.token_urlsafe(32)
    contact.action_token_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return raw


def _run_monthly_inner(month_key: str, send: bool) -> dict:
    created = skipped = sent = cancelled = 0
    failed: list[dict] = []
    host = os.getenv("SMTP_HOST")
    excluded = {e.strip().casefold() for e in os.getenv("SMTP_EXCLUDE_RECIPIENTS", "").split(",") if e.strip()}

    from app.jobs.weekly_email import _send_report

    with SessionLocal() as db:
        contacts = list(db.scalars(
            select(FamilyContact).where(FamilyContact.status == "verified").order_by(FamilyContact.id)
        ))
        for contact in contacts:
            ok, reason = fc_svc.is_contact_authorized(db, contact)
            if not ok:
                contact.status = "paused"
                contact.paused_reason = reason
                fc_svc._cancel_pending_deliveries(db, contact.id)
                db.commit()
                cancelled += 1
                continue

            student = db.get(User, contact.student_id)
            if student is None:
                continue

            delivery = db.scalar(select(MonthlyReportDelivery).where(
                MonthlyReportDelivery.contact_id == contact.id,
                MonthlyReportDelivery.student_id == student.id,
                MonthlyReportDelivery.month_key == month_key,
            ))

            if delivery is None:
                action_token = _ensure_action_token(contact)
                subject, body, snapshot = mr_svc.render_monthly_email(
                    db, contact, student, month_key, action_token=action_token,
                )
                init_status = "preview_created" if not send else ("not_configured" if not host else "preview_created")
                delivery = MonthlyReportDelivery(
                    contact_id=contact.id,
                    student_id=student.id,
                    month_key=month_key,
                    recipient_email=contact.email,
                    status=init_status,
                    subject=subject[:200],
                    body=body,
                    snapshot_json=json.dumps(snapshot, ensure_ascii=False),
                )
                db.add(delivery)
                try:
                    db.flush()
                except IntegrityError:
                    db.rollback()
                    skipped += 1
                    continue
                _, preview_path = _write_eml(delivery)
                delivery.preview_path = preview_path
                db.commit()
                created += 1
            else:
                skipped += 1

            # Không gửi lại nếu đã gửi thành công hoặc đã hủy
            if delivery.status in ("accepted_by_smtp", "cancelled"):
                continue
            if not send or not host or contact.email.strip().casefold() in excluded:
                if not host and delivery.status == "preview_created" and send:
                    delivery.status = "not_configured"
                    db.commit()
                continue

            # Kiểm tra lại quyền ngay trước khi gửi qua SMTP
            db.refresh(contact)
            ok_now, reason_now = fc_svc.is_contact_authorized(db, contact)
            if not ok_now or contact.email != delivery.recipient_email:
                delivery.status = "cancelled"
                delivery.last_error = reason_now or "Địa chỉ email đã thay đổi trước khi gửi."
                db.commit()
                cancelled += 1
                continue

            msg, preview_path = _write_eml(delivery)
            delivery.preview_path = preview_path
            delivery.attempts += 1
            try:
                _send_report(msg, host)
            except (OSError, smtplib.SMTPException, ValueError) as exc:
                delivery.status = "failed"
                delivery.last_error = str(exc)[:500]
                db.commit()
                failed.append({"contact_id": contact.id, "email": contact.email, "error": str(exc)})
                continue

            delivery.status = "accepted_by_smtp"
            delivery.sent_at = datetime.utcnow()
            delivery.last_error = None
            db.commit()
            sent += 1

    return {
        "month": month_key,
        "created": created,
        "skipped": skipped,
        "sent": sent,
        "cancelled": cancelled,
        "failed": failed,
        "smtp": bool(host),
        "out_dir": str(OUT_DIR),
    }


def run_monthly(now: datetime | None = None, *, month_key: str | None = None, send: bool = True) -> dict:
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    target_month = month_key or mr_svc.previous_month_key(now)
    if os.getenv("VERCEL"):
        return _run_monthly_inner(target_month, send)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    try:
        with FileLock(OUT_DIR / ".monthly.lock", timeout=0):
            return _run_monthly_inner(target_month, send)
    except Timeout:
        return {"month": target_month, "busy": True, "created": 0, "skipped": 0, "sent": 0, "failed": []}


def retry_delivery(db, delivery_id: int) -> tuple[MonthlyReportDelivery | None, str | None]:
    """Quản trị thử gửi lại một thư báo cáo tháng lỗi sau khi kiểm tra lại quyền."""
    from app.jobs.weekly_email import _send_report

    delivery = db.get(MonthlyReportDelivery, delivery_id)
    if delivery is None:
        return None, "Không tìm thấy bản ghi gửi báo cáo tháng."
    if delivery.status == "accepted_by_smtp":
        return delivery, "Báo cáo này đã được máy chủ thư tiếp nhận trước đó."

    contact = db.get(FamilyContact, delivery.contact_id)
    if contact is None:
        delivery.status = "cancelled"
        delivery.last_error = "Liên hệ không còn tồn tại."
        db.commit()
        return None, "Liên hệ không còn tồn tại."

    ok, reason = fc_svc.is_contact_authorized(db, contact)
    if not ok or contact.email != delivery.recipient_email:
        delivery.status = "cancelled"
        delivery.last_error = reason or "Địa chỉ liên hệ đã thay đổi."
        db.commit()
        return None, delivery.last_error

    host = os.getenv("SMTP_HOST")
    msg, preview_path = _write_eml(delivery)
    delivery.preview_path = preview_path
    if not host:
        delivery.status = "not_configured"
        delivery.last_error = "Chưa cấu hình SMTP_HOST (đã tạo tệp .eml xem trước)."
        db.commit()
        return delivery, None

    delivery.attempts += 1
    try:
        _send_report(msg, host)
    except (OSError, smtplib.SMTPException, ValueError) as exc:
        delivery.status = "failed"
        delivery.last_error = str(exc)[:500]
        db.commit()
        return None, f"Gửi lại thất bại: {exc}"

    delivery.status = "accepted_by_smtp"
    delivery.sent_at = datetime.utcnow()
    delivery.last_error = None
    db.commit()
    return delivery, None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="EnglishHub monthly family email job")
    parser.add_argument("--month", default=None, help="Kỳ tháng YYYY-MM (mặc định: tháng vừa kết thúc)")
    parser.add_argument("--preview-only", action="store_true", help="Chỉ tạo bản xem trước, không gửi SMTP")
    args = parser.parse_args()
    print(run_monthly(month_key=args.month, send=not args.preview_only))
