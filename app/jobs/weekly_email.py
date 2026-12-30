"""jobs/weekly_email.py — báo cáo tuần cho phụ huynh (F14, SC4).

Chạy trong CÙNG tiến trình bằng thread nền (quyết định ở mục 3.1). Hai nguyên tắc:
Mỗi cặp phụ huynh và học sinh nhận một báo cáo cho tuần ISO vừa kết thúc.
Trạng thái gửi được lưu trong CSDL để lần chạy sau gửi lại thư gặp lỗi SMTP.

Chưa cấu hình SMTP thì thư được ghi ra `data/out/weekly/*.eml` (mở được bằng Outlook).
Nói rõ: khi chưa có SMTP_HOST thì KHÔNG có email nào thực sự được gửi đi.
"""
from __future__ import annotations

import argparse
import os
import smtplib
import ssl
import threading
import time
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path

from filelock import FileLock, Timeout
from sqlalchemy import select

from app.db import SessionLocal
from app.models import Assignment, Enrollment, Notification, ParentLink, Submission, User, WeeklyReportDelivery
from app.services import report as report_svc
from app.services import storage
from app.services.assignments import VIETNAM_TIME, deadline_label

BASE_DIR = Path(__file__).resolve().parent.parent.parent
OUT_DIR = Path(os.getenv("EMAIL_OUT_DIR", BASE_DIR / "data" / "out" / "weekly"))
CHECK_EVERY_SECONDS = 600  # 10 phút


def _iso_week(now: date) -> str:
    year, week, _ = now.isocalendar()
    return f"{year}-W{week:02d}"


def build_body(db, parent: User, student: User, period: date) -> tuple[str, str]:
    """Trả (subject, body) — báo cáo đọc trong dưới một phút, tách rõ bài vs lượt và mốc thời gian."""
    report = report_svc.weekly_summary(db, student.id, period)

    weak = report["weakest"]["label"] if report["weakest"] else "chưa đủ dữ liệu"
    start_s = report["start"].strftime("%d/%m/%Y")
    end_s = report["end"].strftime("%d/%m/%Y")
    sub_line = (
        f"- Số bài đã nộp: {report['submitted_assignments']} ({report['attempts']} lượt)"
        if report["attempts"] != report["submitted_assignments"]
        else f"- Số bài đã nộp: {report['submitted_assignments']}"
    )
    lines = [
        f"Chào {parent.full_name or parent.email},",
        "",
        f"Báo cáo tuần của {student.full_name or student.email} ({start_s} – {end_s}):",
        f"- Thời gian học: {report['minutes']} phút",
        sub_line,
        f"- Số bài được chấm trong tuần: {report['graded_assignments']}",
        f"- Trình độ hiện tại: {student.cefr_level or 'chưa xếp'}",
        f"- Kỹ năng cần chú ý: {weak}",
        "",
    ]
    if report["missing_due"]:
        lines.append(f"Bài đến hạn trong tuần còn thiếu ({len(report['missing_due'])}):")
        for title in report["missing_due"][:5]:
            lines.append(f"  · {title}")
        lines.append("")
    if report["skills"]:
        lines.append("Điểm theo kỹ năng (trước phạt muộn):")
        for s in report["skills"]:
            note = " · chưa đủ bằng chứng" if s.get("low_evidence") else ""
            lines.append(f"  · {s['label']}: {s['avg']}/10 ({s['count']} bài{note})")
    else:
        lines.append("Trong tuần báo cáo, con chưa có bài nào được chấm.")
    lines += ["", "Trân trọng,", "Hệ thống học tiếng Anh trực tuyến — Nhóm 05"]

    subject = f"[Học tiếng Anh] Báo cáo tuần {_iso_week(period)} — {student.full_name or student.email}"
    return subject, "\n".join(lines)


def _report_path(delivery: WeeklyReportDelivery) -> Path:
    week = _iso_week(delivery.week_start)
    return OUT_DIR / f"report-{week}-parent{delivery.parent_id}-student{delivery.student_id}.eml"


def _report_message(notice: Notification, parent: User, delivery: WeeklyReportDelivery) -> EmailMessage:
    message = EmailMessage()
    message["Subject"] = notice.title
    message["From"] = os.getenv("SMTP_FROM") or "no-reply@elearning.local"
    message["To"] = parent.email
    message.set_content(notice.body)
    if not os.getenv("VERCEL"):
        target = _report_path(delivery)
        temporary = target.with_suffix(".tmp")
        temporary.write_bytes(bytes(message))
        temporary.replace(target)
    return message


def _send_report(message: EmailMessage, host: str) -> None:
    smtp = smtplib.SMTP(host, int(os.getenv("SMTP_PORT") or "587"), timeout=10)
    with smtp:
        smtp.starttls(context=ssl.create_default_context())
        if os.getenv("SMTP_USER"):
            smtp.login(os.environ["SMTP_USER"], os.getenv("SMTP_PASS", ""))
        smtp.send_message(message)


def _generate_report(db, parent: User, student: User, period: date) -> WeeklyReportDelivery:
    subject, body = build_body(db, parent, student, period)
    notice = Notification(user_id=parent.id, title=" ".join(subject.splitlines())[:160], body=body)
    db.add(notice)
    db.flush()
    delivery = WeeklyReportDelivery(parent_id=parent.id, student_id=student.id,
                                    week_start=period, notification_id=notice.id)
    db.add(delivery)
    db.commit()
    return delivery


def _run_weekly(period: date, send: bool) -> dict:
    created = skipped = sent = 0
    failed = []
    host = os.getenv("SMTP_HOST")
    excluded = {email.strip().casefold() for email in os.getenv("SMTP_EXCLUDE_RECIPIENTS", "").split(",")
                if email.strip()}
    from app.services.parent import valid_approval, can_view
    with SessionLocal() as db:
        pairs = db.execute(select(ParentLink.parent_id, ParentLink.student_id)
                           .where(valid_approval()).distinct()).all()
        for parent_id, student_id in pairs:
            parent = db.get(User, parent_id)
            student = db.get(User, student_id)
            if parent is None or student is None or not can_view(db,parent,student_id):
                continue
            from app.services import family_contacts as fc_svc

            if fc_svc.has_active_monthly_email(db, student_id, parent.email):
                skipped += 1
                continue
            delivery = db.get(WeeklyReportDelivery, (parent_id, student_id, period))
            if delivery is None:
                delivery = _generate_report(db, parent, student, period)
                created += 1
            else:
                skipped += 1

            if not os.getenv("VERCEL") and not _report_path(delivery).exists():
                _report_message(db.get(Notification, delivery.notification_id), parent, delivery)
            if not send or not host or parent.email.strip().casefold() in excluded:
                continue

            pending = db.scalars(select(WeeklyReportDelivery).where(
                WeeklyReportDelivery.parent_id == parent_id, WeeklyReportDelivery.student_id == student_id,
                WeeklyReportDelivery.sent_at.is_(None),
            ).order_by(WeeklyReportDelivery.week_start)).all()
            for report in pending:
                if not can_view(db,parent,student_id):
                    break
                try:
                    message = _report_message(db.get(Notification, report.notification_id), parent, report)
                    _send_report(message, host)
                except (OSError, smtplib.SMTPException, ValueError) as exc:
                    failed.append({"parent": parent.email, "error": str(exc)})
                    break
                report.sent_at = datetime.utcnow()
                db.commit()
                sent += 1
        from app.services.security import purge_login_history
        purge_login_history(db)
        retention_days = int(os.getenv("AUDIO_RETENTION_DAYS", "150"))
        purged = storage.purge_old_audio(db, days=retention_days)
    return {"created": created, "skipped": skipped, "sent": sent, "failed": failed,
            "out_dir": str(OUT_DIR), "smtp": bool(host), "purged_audio": purged["removed"], "audio_delete_failures": purged["failed"]}


def run_weekly(now: datetime | None = None, send: bool = True) -> dict:
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    local_now = now.astimezone(VIETNAM_TIME)
    # Báo cáo tuần mới có hiệu lực lúc 07:00 thứ Hai, theo giờ Việt Nam.
    period = report_svc.week_start((local_now - timedelta(hours=7)).date()) - timedelta(weeks=1)
    if os.getenv("VERCEL"):
        return {"week": _iso_week(period), **_run_weekly(period, send)}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    try:
        with FileLock(OUT_DIR / ".weekly.lock", timeout=0):
            return {"week": _iso_week(period), **_run_weekly(period, send)}
    except Timeout:
        return {"week": _iso_week(period), "busy": True, "created": 0, "sent": 0, "failed": []}


def remind_deadlines(now: datetime | None = None) -> dict:
    """Nhắc hạn nộp trước 24h cho học sinh chưa nộp bài (tôn trọng hạn riêng & miễn bài)."""
    from app.models import AssignmentRecipient

    now = now or datetime.utcnow()
    horizon = now + timedelta(hours=24)
    reminded, skipped = 0, 0
    db = SessionLocal()
    try:
        assignments = list(
            db.execute(
                select(Assignment).where(
                    Assignment.status == "published",
                    Assignment.source != "self",
                    Assignment.kind != "placement",
                )
            ).scalars()
        )
        checked = 0
        for a in assignments:
            if a.source == "teacher":
                recs = list(db.scalars(
                    select(AssignmentRecipient).where(
                        AssignmentRecipient.assignment_id == a.id,
                        AssignmentRecipient.exempt.is_(False),
                    )
                ))
                pairs = [(r.student_id, r.deadline if r.deadline is not None else a.deadline) for r in recs]
            else:
                enrolled = list(db.scalars(
                    select(Enrollment.student_id).where(
                        Enrollment.class_id == a.class_id, Enrollment.status == "active"
                    )
                ))
                pairs = [(sid, a.deadline) for sid in enrolled]

            due_pairs = [(sid, dl) for sid, dl in pairs if dl is not None and now < dl <= horizon]
            if not due_pairs:
                continue
            checked += 1
            submitted_ids = set(
                db.execute(
                    select(Submission.student_id).where(
                        Submission.assignment_id == a.id,
                        Submission.status.notin_(("reopened", "audio_removed")),
                    )
                ).scalars()
            )
            title = f"Nhắc hạn nộp (#{a.id}): {a.title[:100]}"[:160]
            for sid, eff_deadline in due_pairs:
                if sid in submitted_ids:
                    continue
                exists = db.execute(
                    select(Notification.id).where(
                        Notification.user_id == sid, Notification.title == title
                    )
                ).first()
                if exists is not None:
                    skipped += 1
                    continue
                body = (
                    f"Bài '{a.title}' sẽ hết hạn lúc {deadline_label(eff_deadline)}. "
                    "Hãy hoàn thành và nộp bài đúng hạn."
                )
                db.add(Notification(user_id=sid, assignment_id=a.id, title=title, body=body[:2000]))
                reminded += 1
        db.commit()
    finally:
        db.close()
    return {"checked": checked, "reminded": reminded, "skipped": skipped}


def maintenance():
    from app.services.security import purge_login_history
    with SessionLocal() as db:
        purge_login_history(db)
        return storage.purge_old_audio(db, days=int(os.getenv("AUDIO_RETENTION_DAYS", "150")))


def _loop() -> None:
    from app.jobs import monthly_email

    while True:
        try:
            monthly_email.run_monthly()
            maintenance()
        except Exception:  # noqa: BLE001
            pass
        try:
            remind_deadlines()
        except Exception:  # noqa: BLE001
            pass
        time.sleep(CHECK_EVERY_SECONDS)


def start() -> threading.Thread:
    t = threading.Thread(target=_loop, daemon=True, name="family-monthly")
    t.start()
    return t


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="EnglishHub scheduled jobs")
    parser.add_argument("--reminders", action="store_true", help="Chỉ chạy nhắc hạn nộp 24h")
    parser.add_argument("--all", action="store_true", help="Chạy báo cáo tháng, dọn audio và nhắc hạn")
    from app.jobs.monthly_email import run_monthly
    args = parser.parse_args()
    if args.reminders:
        print(remind_deadlines())
    elif args.all:
        print({"monthly": run_monthly(), "reminders": remind_deadlines(), "maintenance": maintenance()})
    else:
        print(run_monthly())
