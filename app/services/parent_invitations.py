"""Student-authorized, parent-bound invitations; an invitation is not report access."""
import hashlib
import secrets
from datetime import datetime, timedelta
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.models import ParentInvitation, ParentLink, User
from app.services.security import has_role


def issue(db, student, parent_email: str) -> tuple[str | None, str | None]:
    parent = db.scalar(select(User).where(User.email == parent_email.strip().lower()))
    if not parent or parent.id == student.id or not parent.is_active or not has_role(parent, "parent"):
        return None, "Cần tài khoản phụ huynh đã đăng ký."
    from app.services.placement import active_class
    if not student.is_active or not has_role(student,"student") or not active_class(db,student.id):
        return None, "Cần học sinh đang được ghi danh."
    code = secrets.token_urlsafe(18)
    values = dict(student_id=student.id, parent_id=parent.id, code_hash=hashlib.sha256(code.encode()).hexdigest(),
                  expires_at=datetime.utcnow() + timedelta(hours=24))
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    db.execute(insert(ParentInvitation).values(**values).on_conflict_do_update(
        index_elements=["student_id", "parent_id"],
        set_={k: values[k] for k in ("code_hash", "expires_at")}))
    db.commit()
    return code, None


def redeem(db, parent, code: str):
    digest = hashlib.sha256(code.strip().encode()).hexdigest()
    student_id = db.scalar(delete(ParentInvitation).where(
        ParentInvitation.parent_id == parent.id, ParentInvitation.code_hash == digest,
        ParentInvitation.expires_at > datetime.utcnow()).returning(ParentInvitation.student_id))
    from app.services.placement import active_class
    student = db.get(User,student_id) if student_id is not None else None
    if not student or not student.is_active or not has_role(student,"student") or not active_class(db,student.id):
        db.rollback()
        return None, "Mã mời không hợp lệ hoặc đã hết hạn."
    from app.services.parent import valid_approval
    pair = (ParentLink.parent_id == parent.id, ParentLink.student_id == student_id)
    approved = db.scalar(select(ParentLink).where(*pair, valid_approval()).order_by(ParentLink.id).limit(1))
    rows = list(db.scalars(select(ParentLink).where(*pair).order_by(ParentLink.id)))
    link = approved or (rows[0] if rows else ParentLink(parent_id=parent.id, student_id=student_id))
    for other in rows:
        if other is not link:
            other.student_authorized_at = None
            other.legacy_approved = False
    if approved is None:
        link.status, link.approved_by = "pending", None
        link.legacy_approved = False
    elif link.approved_by is not None:
        link.legacy_approved = False
    link.student_authorized_at = datetime.utcnow()
    db.add(link)
    db.commit()
    return link, None


def revoke(db, student, parent_email: str):
    parent_id = db.scalar(select(User.id).where(User.email == parent_email.strip().lower()))
    if parent_id:
        db.execute(delete(ParentInvitation).where(ParentInvitation.student_id == student.id,
                                                 ParentInvitation.parent_id == parent_id))
        db.execute(delete(ParentLink).where(ParentLink.student_id == student.id, ParentLink.parent_id == parent_id))
    db.commit()
