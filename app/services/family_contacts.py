"""services/family_contacts.py — V4: liên hệ gia đình xác minh 3 bước không cần tài khoản phụ huynh.

Quy tắc nghiệp vụ (DE_XUAT_PHU_HUYNH_VA_HOC_LIEU.md §1):
1. Giáo viên hoặc học sinh nhập email trước đều được; luôn cần ĐỦ 3 bước:
   học sinh xác nhận → giáo viên đối chiếu & duyệt → phụ huynh bấm đồng ý qua thư mời trung tính (48h).
2. Mở email hoặc GET URL không bao giờ tự xác nhận — chỉ xác nhận khi bấm nút (POST).
3. Giáo viên phụ trách hoặc quản trị viên có thể tạm dừng gửi. Khi đổi email, chuyển
   lớp, mất quyền phụ trách hoặc phụ huynh báo nhầm/dừng nhận:
   vô hiệu token cũ và hủy mọi bản ghi chờ gửi lại (`cancelled`).
4. Một email có thể nhận báo cáo độc lập cho nhiều học sinh (hai con cùng một địa chỉ).
"""
from __future__ import annotations

import hashlib
import os
import secrets
from datetime import datetime, timedelta
from email.message import EmailMessage
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.orm import Session as OrmSession

from app.models import Class, Enrollment, FamilyContact, MonthlyReportDelivery, User
from app.services import audit, notify
from app.services.placement import active_class
from app.services.security import has_role, valid_email

VERIFY_TOKEN_HOURS = 48
PAUSABLE_CONTACT_STATUSES = ("pending_student", "pending_teacher", "pending_parent", "verified")
RELATIONS = ("Bố", "Mẹ", "Người giám hộ", "Phụ huynh")
STATUS_LABELS = {
    "missing": "Chưa có email",
    "pending_student": "Chờ học sinh xác nhận",
    "pending_teacher": "Chờ giáo viên duyệt",
    "pending_parent": "Chờ phụ huynh xác nhận",
    "verified": "Đã xác nhận",
    "unsubscribed": "Đã dừng nhận",
    "wrong_person": "Báo nhầm người",
    "paused": "Tạm dừng gửi",
}
BASE_DIR = Path(__file__).resolve().parent.parent.parent
VERIFY_OUT_DIR = Path(os.getenv("FAMILY_VERIFY_OUT_DIR", BASE_DIR / "data" / "out" / "family"))


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def mask_email(email: str | None) -> str:
    if not email or "@" not in email:
        return ""
    local, domain = email.split("@", 1)
    if len(local) <= 2:
        masked = local[:1] + "***"
    else:
        masked = local[:2] + "***"
    return f"{masked}@{domain}"


def public_web_base() -> str:
    return (os.getenv("FRONTEND_ORIGIN") or "http://localhost:3000").strip().rstrip("/")


def _cancel_pending_deliveries(db: OrmSession, contact_id: int) -> None:
    db.execute(
        update(MonthlyReportDelivery)
        .where(
            MonthlyReportDelivery.contact_id == contact_id,
            MonthlyReportDelivery.status.in_(("failed", "preview_created", "not_configured")),
            MonthlyReportDelivery.sent_at.is_(None),
        )
        .values(status="cancelled", last_error="Liên hệ đã thay đổi hoặc dừng nhận trước khi gửi lại.")
    )


def _write_invite_preview(contact: FamilyContact, student: User, klass: Class | None, raw_token: str) -> str | None:
    """Ghi thư mời trung tính (KHÔNG chứa điểm số hay hồ sơ học tập) ra file .eml xem trước."""
    base = public_web_base()
    confirm_url = f"{base}/family/confirm?token={raw_token}"
    wrong_url = f"{base}/family/wrong-person?token={raw_token}"
    unsub_url = f"{base}/family/unsubscribe?token={raw_token}"

    student_name = student.full_name or student.email
    class_label = f"lớp {klass.name}" if klass else "EnglishHub"
    subject = f"[EnglishHub] Xác nhận nhận báo cáo học tập tháng cho em {student_name}"
    body = "\n".join([
        f"Kính gửi {contact.parent_name or contact.relation},",
        "",
        f"Giáo viên phụ trách {class_label} và em {student_name} đã đăng ký địa chỉ email này "
        "để nhận báo cáo tổng kết học tập định kỳ hàng tháng (gửi vào 07:00 ngày 1 tháng kế tiếp).",
        "",
        "Thư này không chứa điểm số hay kết quả học tập. Hệ thống chỉ gửi báo cáo sau khi "
        "Quý phụ huynh xác nhận đồng ý bằng nút xác nhận trên trang dưới đây (liên kết có hiệu lực trong 48 giờ):",
        f"- Xác nhận đồng ý nhận báo cáo: {confirm_url}",
        "",
        "Nếu email này gửi nhầm người hoặc Quý phụ huynh không muốn nhận báo cáo:",
        f"- Báo nhầm người: {wrong_url}",
        f"- Dừng nhận báo cáo cho học sinh này: {unsub_url}",
        "",
        "Trân trọng,",
        "EnglishHub — Hệ thống học tiếng Anh trực tuyến",
    ])
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = os.getenv("SMTP_FROM") or "no-reply@elearning.local"
    msg["To"] = contact.email
    msg.set_content(body)

    preview_path = None
    if not os.getenv("VERCEL"):
        VERIFY_OUT_DIR.mkdir(parents=True, exist_ok=True)
        target = VERIFY_OUT_DIR / f"verify-contact{contact.id}-student{contact.student_id}.eml"
        tmp = target.with_suffix(".tmp")
        tmp.write_bytes(bytes(msg))
        tmp.replace(target)
        preview_path = str(target)

    host = os.getenv("SMTP_HOST")
    if host:
        from app.jobs.weekly_email import _send_report

        try:
            _send_report(msg, host)
        except Exception:  # noqa: BLE001 — vẫn giữ token & bản .eml để giáo viên gửi lại
            pass
    return preview_path


def _issue_parent_invite(db: OrmSession, contact: FamilyContact, student: User, klass: Class | None) -> tuple[str, str | None]:
    raw_token = secrets.token_urlsafe(32)
    contact.status = "pending_parent"
    contact.verify_token_hash = _digest(raw_token)
    contact.verify_expires_at = datetime.utcnow() + timedelta(hours=VERIFY_TOKEN_HOURS)
    contact.parent_confirmed_at = None
    contact.paused_reason = None
    db.flush()
    preview_path = _write_invite_preview(contact, student, klass, raw_token)
    return raw_token, preview_path


def current_contact_for_student(db: OrmSession, student_id: int) -> FamilyContact | None:
    return db.scalars(
        select(FamilyContact)
        .where(FamilyContact.student_id == student_id)
        .order_by(FamilyContact.id.desc())
    ).first()


def _clean_relation(relation: str) -> str:
    clean = (relation or "").strip()[:40]
    return clean if clean else "Phụ huynh"


def _active_enrollment_in_class(db: OrmSession, klass: Class, student_id: int) -> bool:
    return db.scalar(
        select(Enrollment.id).where(
            Enrollment.class_id == klass.id,
            Enrollment.student_id == student_id,
            Enrollment.status == "active",
        )
    ) is not None


def propose_by_teacher(
    db: OrmSession, teacher: User, klass: Class, student_id: int,
    email: str, parent_name: str = "", relation: str = "Phụ huynh",
) -> tuple[FamilyContact | None, str | None]:
    clean_email = (email or "").strip().lower()
    if not valid_email(clean_email):
        return None, "Email phụ huynh không hợp lệ."
    if not _active_enrollment_in_class(db, klass, student_id):
        return None, "Học sinh không thuộc danh sách đang học của lớp này."
    student = db.scalar(select(User).where(User.id == student_id).with_for_update())
    if student is None:
        return None, "Không tìm thấy học sinh."
    if clean_email == student.email.strip().lower():
        return None, "Email phụ huynh không được trùng email tài khoản học sinh."

    now = datetime.utcnow()
    prev = current_contact_for_student(db, student_id)
    if prev is not None and prev.email == clean_email and prev.status == "verified" and prev.class_id == klass.id:
        prev.parent_name = (parent_name or "").strip()[:120] or prev.parent_name
        prev.relation = _clean_relation(relation)
        db.commit()
        return prev, None

    if prev is not None:
        _cancel_pending_deliveries(db, prev.id)
        prev.verify_token_hash = None
        prev.action_token_hash = None
        if prev.status not in ("unsubscribed", "wrong_person"):
            prev.status = "paused"
            prev.paused_reason = "Đã thay đổi địa chỉ email liên hệ mới"

    contact = FamilyContact(
        student_id=student_id,
        class_id=klass.id,
        parent_name=(parent_name or "").strip()[:120],
        relation=_clean_relation(relation),
        email=clean_email,
        proposed_by="teacher",
        status="pending_student",
        teacher_approved_by=teacher.id,
        teacher_approved_at=now,
        delivery_mode="monthly",
    )
    db.add(contact)
    db.flush()
    notify.push(
        db, student_id, "Xác nhận email phụ huynh nhận báo cáo tháng",
        f"Giáo viên lớp {klass.name} đã đề xuất email {mask_email(clean_email)} ({contact.relation}). "
        "Hãy mở Hồ sơ → Email phụ huynh để xác nhận trước khi hệ thống gửi thư mời.",
    )
    audit.log(db, teacher, "family_propose", f"student:{student_id}", f"class:{klass.id} · {mask_email(clean_email)}")
    db.commit()
    db.refresh(contact)
    return contact, None


def propose_by_student(
    db: OrmSession, student: User, email: str, parent_name: str = "", relation: str = "Phụ huynh",
) -> tuple[FamilyContact | None, str | None]:
    clean_email = (email or "").strip().lower()
    if not valid_email(clean_email):
        return None, "Email phụ huynh không hợp lệ."
    if clean_email == student.email.strip().lower():
        return None, "Email phụ huynh không được trùng email của em."

    db.execute(select(User.id).where(User.id == student.id).with_for_update())
    if current_contact_for_student(db, student.id) is not None:
        return None, "Hãy nhờ giáo viên phụ trách cập nhật email phụ huynh hiện có."

    klass = active_class(db, student.id)
    contact = FamilyContact(
        student_id=student.id,
        class_id=klass.id if klass else None,
        parent_name=(parent_name or "").strip()[:120],
        relation=_clean_relation(relation),
        email=clean_email,
        proposed_by="student",
        status="pending_teacher",
        student_confirmed_at=datetime.utcnow(),
        delivery_mode="monthly",
    )
    db.add(contact)
    db.flush()
    if klass is not None:
        notify.push(
            db, klass.teacher_id, f"Học sinh đề xuất email phụ huynh ({klass.name})",
            f"{student.full_name or student.email} đề xuất email {mask_email(clean_email)}. "
            "Hãy vào Lớp học → Học sinh → Liên hệ gia đình để đối chiếu và duyệt.",
        )
    audit.log(db, student, "family_propose", f"student:{student.id}", f"self · {mask_email(clean_email)}")
    db.commit()
    db.refresh(contact)
    return contact, None


def student_confirm(db: OrmSession, student: User) -> tuple[dict | None, str | None]:
    contact = current_contact_for_student(db, student.id)
    if contact is None or contact.status != "pending_student":
        return None, "Không có email phụ huynh nào đang chờ em xác nhận."
    klass = active_class(db, student.id)
    contact.student_confirmed_at = datetime.utcnow()
    token = None
    if klass and contact.class_id == klass.id and contact.teacher_approved_by == klass.teacher_id:
        token, _ = _issue_parent_invite(db, contact, student, klass)
    else:
        contact.status = "pending_teacher"
        contact.class_id = klass.id if klass else None
        contact.teacher_approved_by = None
        contact.teacher_approved_at = None
    audit.log(db, student, "family_student_confirm", f"contact:{contact.id}", f"status={contact.status}")
    db.commit()
    db.refresh(contact)
    return {"contact": contact, "verify_token": token}, None


def teacher_approve(
    db: OrmSession, teacher: User, klass: Class, contact_id: int,
) -> tuple[dict | None, str | None]:
    contact = db.get(FamilyContact, contact_id)
    if contact is None or not _active_enrollment_in_class(db, klass, contact.student_id):
        return None, "Không tìm thấy liên hệ gia đình thuộc lớp này."
    if contact.student_confirmed_at is None:
        return None, "Cần học sinh xác nhận thông tin trước khi gửi thư mời tới phụ huynh."
    if contact.status in ("unsubscribed", "wrong_person"):
        return None, "Liên hệ này đã dừng nhận hoặc báo nhầm người; hãy nhập địa chỉ mới nếu cần."

    student = db.get(User, contact.student_id)
    contact.class_id = klass.id
    contact.teacher_approved_by = teacher.id
    contact.teacher_approved_at = datetime.utcnow()
    token, preview_path = _issue_parent_invite(db, contact, student, klass)
    audit.log(db, teacher, "family_approve", f"contact:{contact.id}", f"student:{contact.student_id}")
    db.commit()
    db.refresh(contact)
    return {"contact": contact, "verify_token": token, "preview_path": preview_path}, None


def resend_verification(
    db: OrmSession, teacher: User, klass: Class, contact_id: int,
) -> tuple[dict | None, str | None]:
    contact = db.get(FamilyContact, contact_id)
    if contact is None or not _active_enrollment_in_class(db, klass, contact.student_id):
        return None, "Không tìm thấy liên hệ gia đình thuộc lớp này."
    if contact.status != "pending_parent":
        return None, "Chỉ gửi lại lời mời cho liên hệ đang chờ phụ huynh xác nhận."
    if contact.student_confirmed_at is None or contact.teacher_approved_by != teacher.id:
        return None, "Liên hệ chưa đủ xác nhận của học sinh và giáo viên phụ trách."

    student = db.get(User, contact.student_id)
    token, preview_path = _issue_parent_invite(db, contact, student, klass)
    audit.log(db, teacher, "family_resend", f"contact:{contact.id}", f"student:{contact.student_id}")
    db.commit()
    db.refresh(contact)
    return {"contact": contact, "verify_token": token, "preview_path": preview_path}, None


def pause_contact(db: OrmSession, actor: User, contact: FamilyContact, reason: str = "") -> FamilyContact:
    klass = db.get(Class, contact.class_id) if contact.class_id else None
    if not actor.is_active or not (has_role(actor, "admin") or (
        has_role(actor, "teacher") and klass is not None and klass.teacher_id == actor.id
        and _active_enrollment_in_class(db, klass, contact.student_id)
    )):
        raise PermissionError("Chỉ giáo viên phụ trách hoặc quản trị viên được tạm dừng gửi báo cáo.")
    if contact.status not in PAUSABLE_CONTACT_STATUSES:
        return contact
    _cancel_pending_deliveries(db, contact.id)
    contact.status = "paused"
    contact.verify_token_hash = None
    contact.verify_expires_at = None
    contact.action_token_hash = None
    contact.paused_reason = (reason or "Tạm dừng theo yêu cầu").strip()[:200]
    audit.log(db, actor, "family_pause", f"contact:{contact.id}", contact.paused_reason)
    db.commit()
    db.refresh(contact)
    return contact


def pause_for_class_transfer(db: OrmSession, student_id: int, reason: str = "Học sinh chuyển lớp") -> int:
    """Gọi từ classes.remove_student: tự động tạm dừng liên hệ & chặn mọi thư đang chờ gửi lại."""
    contacts = list(db.scalars(
        select(FamilyContact).where(
            FamilyContact.student_id == student_id,
            FamilyContact.status.in_(PAUSABLE_CONTACT_STATUSES),
        )
    ))
    for c in contacts:
        _cancel_pending_deliveries(db, c.id)
        c.status = "paused"
        c.verify_token_hash = None
        c.verify_expires_at = None
        c.action_token_hash = None
        c.paused_reason = reason[:200]
    return len(contacts)


def is_contact_authorized(db: OrmSession, contact: FamilyContact) -> tuple[bool, str | None]:
    """Kiểm tra lại quyền ngay trước MỖI lần gửi và mỗi lần thử lại."""
    if contact.status != "verified":
        return False, f"Trạng thái liên hệ không còn hợp lệ ({contact.status})."
    if not (contact.student_confirmed_at and contact.teacher_approved_by and contact.parent_confirmed_at):
        return False, "Thiếu một trong 3 bước xác nhận."
    if contact.class_id is None:
        return False, "Liên hệ chưa gắn lớp phụ trách."
    klass = db.get(Class, contact.class_id)
    if klass is None or klass.teacher_id != contact.teacher_approved_by:
        return False, "Giáo viên đã duyệt không còn phụ trách lớp này."
    if not _active_enrollment_in_class(db, klass, contact.student_id):
        return False, "Học sinh không còn theo học tại lớp đã xác minh."
    return True, None


def has_active_monthly_email(db: OrmSession, student_id: int, email: str) -> bool:
    """Đảm bảo mỗi liên hệ chỉ nhận MỘT chế độ báo cáo (không gửi trùng cả tuần lẫn tháng)."""
    clean = (email or "").strip().lower()
    if not clean:
        return False
    row = db.scalar(
        select(FamilyContact.id).where(
            FamilyContact.student_id == student_id,
            FamilyContact.email == clean,
            FamilyContact.status == "verified",
            FamilyContact.delivery_mode == "monthly",
        ).limit(1)
    )
    return row is not None


def _lookup_by_token(db: OrmSession, token: str, *, verify_only: bool = False) -> FamilyContact | None:
    clean = (token or "").strip()
    if len(clean) < 16:
        return None
    digest = _digest(clean)
    if verify_only:
        return db.scalar(select(FamilyContact).where(FamilyContact.verify_token_hash == digest))
    return db.scalar(
        select(FamilyContact).where(
            (FamilyContact.action_token_hash == digest) | (FamilyContact.verify_token_hash == digest)
        )
    )


def inspect_token(db: OrmSession, token: str, *, verify_only: bool = False) -> tuple[dict | None, str | None]:
    contact = _lookup_by_token(db, token, verify_only=verify_only)
    if contact is None:
        return None, "Liên kết không hợp lệ hoặc đã được sử dụng."
    if verify_only:
        if contact.status != "pending_parent":
            return None, "Lời mời này không còn hiệu lực."
        if contact.verify_expires_at and contact.verify_expires_at < datetime.utcnow():
            return None, "Liên kết xác nhận đã hết hạn sau 48 giờ. Hãy nhờ giáo viên gửi lại lời mời."
    student = db.get(User, contact.student_id)
    klass = db.get(Class, contact.class_id) if contact.class_id else None
    return {
        "contact_id": contact.id,
        "student_name": (student.full_name or student.email) if student else "",
        "class_name": klass.name if klass else "",
        "parent_name": contact.parent_name,
        "relation": contact.relation,
        "masked_email": mask_email(contact.email),
        "status": contact.status,
    }, None


def confirm_by_parent(db: OrmSession, token: str) -> tuple[dict | None, str | None]:
    """POST: phụ huynh bấm nút xác nhận đồng ý — tiêu hủy token dùng một lần và cấp action_token."""
    contact = _lookup_by_token(db, token, verify_only=True)
    if contact is None or contact.status != "pending_parent":
        return None, "Liên kết xác nhận không hợp lệ hoặc đã được dùng."
    if contact.verify_expires_at and contact.verify_expires_at < datetime.utcnow():
        return None, "Liên kết xác nhận đã hết hạn (quá 48 giờ)."
    klass = db.get(Class, contact.class_id) if contact.class_id else None
    if klass is None or klass.teacher_id != contact.teacher_approved_by or not _active_enrollment_in_class(db, klass, contact.student_id):
        contact.status = "paused"
        contact.verify_token_hash = None
        contact.paused_reason = "Thông tin lớp hoặc giáo viên phụ trách đã thay đổi trước khi xác nhận"
        db.commit()
        return None, "Thông tin lớp học đã thay đổi. Vui lòng liên hệ giáo viên gửi lời mời mới."

    action_token = secrets.token_urlsafe(32)
    contact.status = "verified"
    contact.parent_confirmed_at = datetime.utcnow()
    contact.verify_token_hash = None
    contact.verify_expires_at = None
    contact.action_token_hash = _digest(action_token)
    contact.paused_reason = None
    audit.log(db, None, "family_parent_confirm", f"contact:{contact.id}", f"student:{contact.student_id}")
    db.commit()
    student = db.get(User, contact.student_id)
    return {
        "ok": True,
        "student_name": (student.full_name or student.email) if student else "",
        "class_name": klass.name,
        "action_token": action_token,
    }, None


def report_wrong_person(db: OrmSession, token: str) -> tuple[dict | None, str | None]:
    contact = _lookup_by_token(db, token, verify_only=False)
    if contact is None:
        return None, "Liên kết không hợp lệ hoặc đã hết hiệu lực."
    _cancel_pending_deliveries(db, contact.id)
    contact.status = "wrong_person"
    contact.wrong_person_reported_at = datetime.utcnow()
    contact.verify_token_hash = None
    contact.verify_expires_at = None
    contact.action_token_hash = None
    contact.paused_reason = "Người nhận báo nhầm địa chỉ email"
    student = db.get(User, contact.student_id)
    klass = db.get(Class, contact.class_id) if contact.class_id else None
    if klass is not None:
        notify.push(
            db, klass.teacher_id, f"Cảnh báo nhầm email phụ huynh ({klass.name})",
            f"Địa chỉ {mask_email(contact.email)} gắn cho em {student.full_name if student else contact.student_id} "
            "đã báo nhầm người. Hệ thống đã chặn gửi báo cáo ngay lập tức.",
        )
    audit.log(db, None, "family_wrong_person", f"contact:{contact.id}", f"student:{contact.student_id}")
    db.commit()
    return {"ok": True, "student_name": (student.full_name or student.email) if student else ""}, None


def unsubscribe_contact(db: OrmSession, token: str) -> tuple[dict | None, str | None]:
    """Dừng nhận báo cáo CHỈ cho học sinh gắn với token này (không ảnh hưởng anh/chị em khác)."""
    contact = _lookup_by_token(db, token, verify_only=False)
    if contact is None:
        return None, "Liên kết không hợp lệ hoặc đã hết hiệu lực."
    _cancel_pending_deliveries(db, contact.id)
    contact.status = "unsubscribed"
    contact.unsubscribed_at = datetime.utcnow()
    contact.verify_token_hash = None
    contact.verify_expires_at = None
    contact.action_token_hash = None
    contact.paused_reason = "Phụ huynh yêu cầu dừng nhận báo cáo cho học sinh này"
    student = db.get(User, contact.student_id)
    audit.log(db, None, "family_unsubscribe", f"contact:{contact.id}", f"student:{contact.student_id}")
    db.commit()
    return {"ok": True, "student_name": (student.full_name or student.email) if student else ""}, None
