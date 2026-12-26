from datetime import datetime, timedelta

from sqlalchemy import select

from app.jobs import weekly_email
from app.models import ParentInvitation, ParentLink, User
from tests.conftest import client_for, PASSWORD
from app.services.security import hash_password

H = {"X-Requested-With": "fetch"}


def test_invitation_lifecycle_without_historical_consent(db, student_client, teacher_client, student):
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
    assert student_client.post(endpoint+"/revoke", headers=H, json=payload).status_code == 200
    assert parent.get(deny).status_code == 403
    assert len(parent.get("/api/notifications").json()["items"]) < len(before)
    assert weekly_email.run_weekly(send=False)["created"] == 0
