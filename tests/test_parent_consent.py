from app.models import ParentLink, User
from app.services.security import create_session, get_session_user, hash_password
from tests.conftest import PASSWORD


def test_unverified_legacy_link_does_not_create_contact_or_grant_report(db, student, student_client):
    from app.services.parent import can_view

    old = User(email="old@example.invalid", role="parent", password_hash=hash_password(PASSWORD))
    db.add(old)
    db.flush()
    db.add(ParentLink(parent_id=old.id, student_id=student.id, status="approved"))
    db.commit()
    assert get_session_user(db, create_session(db, old)).id == old.id
    assert not can_view(db, old, student.id)
    assert student_client.get("/api/student/family-contact").json().get("contact") is None


def test_legacy_approved_parent_keeps_service_flag(student, db):
    from sqlalchemy import select
    from app.models import ParentLink, User
    from app.services.parent import can_view, visible_links

    teacher = db.scalar(select(User).where(User.role == "teacher"))
    parent = User(email="legacy-parent@example.invalid", full_name="Legacy parent",
                  role="parent", password_hash="fixture")
    db.add(parent)
    db.flush()
    link = ParentLink(student_id=student.id, parent_id=parent.id, status="approved",
                      approved_by=teacher.id, legacy_approved=True)
    db.add(link)
    db.commit()
    assert link.student_authorized_at is None
    assert can_view(db, parent, student.id)
    assert visible_links(db, parent) == [link]
    link.status = "pending"
    db.commit()
    assert not can_view(db, parent, student.id)
