from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from app.jobs import weekly_email
from app.models import AuditLog, ParentInvitation, ParentLink, User
from tests.conftest import client_for, csrf_of, PASSWORD
from app.services.security import hash_password

H = {"X-Requested-With": "fetch"}


@pytest.mark.parametrize("revoker", ["teacher", "admin"])
def test_invitation_lifecycle_without_historical_consent(db, student_client, teacher_client, student, other_teacher, revoker):
    parents = [User(email=f"parent{i}@example.invalid", full_name="Synthetic", role="parent",
                    password_hash=hash_password(PASSWORD)) for i in (1, 2)]
    db.add_all(parents); db.flush()
    db.add(ParentLink(student_id=student.id, parent_id=parents[0].id, status="approved"))
    db.commit()
    parent, other = [client_for(p.email) for p in parents]
    deny = f"/api/parent/report/{student.id}"
    assert parent.get(deny).status_code == 403
    assert parent.get("/api/parent/children").json()["items"] == []
    assert weekly_email.run_weekly(send=False)["created"] == 0
    endpoint = "/api/student/parent-invitations"
    payload = {"parent_email": parents[0].email}
    issue = lambda: student_client.post(endpoint, headers=H, json=payload)
    use = lambda client, code: client.post("/api/parent/link", headers=H, json={"invite_code": code})
    assert use(parent, student.email).status_code == 409
    res = issue(); code1 = res.json()["code"]
    assert res.headers["cache-control"] == "no-store"
    stored = db.scalar(select(ParentInvitation))
    assert stored.code_hash != code1
    stored.expires_at = datetime.utcnow() - timedelta(minutes=1); db.commit()
    assert use(parent, code1).status_code == 409
    code2, code3 = issue().json()["code"], issue().json()["code"]
    assert use(parent, code2).status_code == 409
    assert use(other, code3).status_code == 409
    assert use(parent, code3).status_code == 200
    assert use(parent, code3).status_code == 409
    assert parent.get(deny).status_code == 403
    link_id = teacher_client.get("/api/teacher/parent-requests").json()["items"][0]["id"]
    assert teacher_client.post(f"/api/teacher/parent-requests/{link_id}", headers=H, json={"approve": True}).status_code == 200
    assert parent.get(deny).status_code == 200
    assert weekly_email.run_weekly(send=False)["created"] == 1
    before = parent.get("/api/notifications").json()["items"]
    outstanding = issue().json()["code"]
    assert student_client.post(endpoint+"/revoke", headers=H, json=payload).status_code == 403
    assert student_client.post("/parent/invitations", data={**payload, "action": "revoke",
                               "_csrf": csrf_of(student_client)}).status_code == 403
    assert parent.delete(f"/api/parent/link/{student.id}", headers=H).status_code == 403
    assert parent.post(f"/parent/unlink/{student.id}", data={"_csrf": csrf_of(parent)}).status_code == 403
    assert parent.get(deny).status_code == 200

    staff_links = "/api/staff/parent-links"
    revoke_url = f"{staff_links}/{link_id}/revoke"
    for unauthorized in (student_client, parent):
        assert unauthorized.get(staff_links).status_code == 403
        assert unauthorized.post(revoke_url, headers=H).status_code == 403
    outside = client_for(other_teacher.email)
    assert outside.get(staff_links).json()["items"] == []
    assert outside.post(revoke_url, headers=H).status_code == 404

    staff = teacher_client
    if revoker == "admin":
        admin = User(email="admin-revocations@example.invalid", role="admin", password_hash=hash_password(PASSWORD))
        db.add(admin)
        db.commit()
        staff = client_for(admin.email)
    assert staff.get(staff_links).json()["items"][0]["id"] == link_id
    assert staff.post(revoke_url).status_code == 403
    assert staff.post(revoke_url, headers=H).status_code == 200
    assert staff.get(staff_links).json()["items"] == []
    assert use(parent, outstanding).status_code == 409
    assert parent.get(deny).status_code == 403
    assert len(parent.get("/api/notifications").json()["items"]) < len(before)
    assert weekly_email.run_weekly(send=False)["created"] == 0
    audit = db.scalar(select(AuditLog).where(AuditLog.action == "parent_revoke"))
    assert audit and audit.target == f"parent_link:{link_id}"


def test_legacy_approved_parent_keeps_report_access(student, db):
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
    link.approved_by = None
    db.commit()
    assert can_view(db, parent, student.id)
    link.status = "pending"
    db.commit()
    assert not can_view(db, parent, student.id)
