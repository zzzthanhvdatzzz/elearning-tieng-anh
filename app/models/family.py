"""Liên hệ gia đình, xác minh email không cần tài khoản và lịch sử gửi báo cáo tháng (V4)."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class FamilyContact(Base):
    """Email liên hệ phụ huynh gắn theo từng học sinh — tách khỏi tài khoản đăng nhập.

    Một địa chỉ email có thể gắn độc lập với nhiều học sinh (hai con cùng một phụ huynh).
    Chỉ gửi báo cáo tháng khi `status == 'verified'` (đủ 3 bước: học sinh xác nhận,
    giáo viên đối chiếu duyệt, phụ huynh đồng ý qua liên kết một lần).
    """

    __tablename__ = "family_contacts"

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    class_id: Mapped[int | None] = mapped_column(ForeignKey("classes.id", ondelete="SET NULL"), index=True, default=None)
    parent_name: Mapped[str] = mapped_column(String(120), default="")
    relation: Mapped[str] = mapped_column(String(40), default="Phụ huynh")
    email: Mapped[str] = mapped_column(String(255), index=True)
    proposed_by: Mapped[str] = mapped_column(String(16), default="teacher")  # teacher|student|admin|legacy
    status: Mapped[str] = mapped_column(String(24), default="pending_student", index=True)
    # pending_student | pending_teacher | pending_parent | verified | unsubscribed | wrong_person | paused
    student_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    teacher_approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), default=None)
    teacher_approved_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    parent_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    verify_token_hash: Mapped[str | None] = mapped_column(String(64), unique=True, default=None)
    verify_expires_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    action_token_hash: Mapped[str | None] = mapped_column(String(64), unique=True, default=None)
    paused_reason: Mapped[str | None] = mapped_column(String(200), default=None)
    unsubscribed_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    wrong_person_reported_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    delivery_mode: Mapped[str] = mapped_column(String(16), default="monthly", server_default="monthly")
    legacy_parent_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class MonthlyReportDelivery(Base):
    """Một bản chốt báo cáo tháng duy nhất cho mỗi cặp (liên hệ, học sinh, tháng YYYY-MM)."""

    __tablename__ = "monthly_report_deliveries"
    __table_args__ = (UniqueConstraint("contact_id", "student_id", "month_key", name="uq_monthly_delivery"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    contact_id: Mapped[int] = mapped_column(ForeignKey("family_contacts.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    month_key: Mapped[str] = mapped_column(String(7), index=True)  # YYYY-MM
    recipient_email: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(24), default="preview_created", index=True)
    # not_configured | preview_created | accepted_by_smtp | failed | cancelled
    subject: Mapped[str] = mapped_column(String(200), default="")
    body: Mapped[str] = mapped_column(Text, default="")
    snapshot_json: Mapped[str] = mapped_column(Text, default="{}")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, default=None)
    preview_path: Mapped[str | None] = mapped_column(String(255), default=None)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class TeacherMonthlyNote(Base):
    """Nhận xét và gợi ý hỗ trợ của giáo viên theo từng học sinh và kỳ tháng (tuỳ chọn)."""

    __tablename__ = "teacher_monthly_notes"
    __table_args__ = (UniqueConstraint("class_id", "student_id", "month_key", name="uq_teacher_monthly_note"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    month_key: Mapped[str] = mapped_column(String(7), index=True)  # YYYY-MM
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    note: Mapped[str] = mapped_column(Text, default="")
    action_tip: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())
