from datetime import datetime

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.models import Class, ParentLink, User
from app.services.security import hash_password
from tests.conftest import PASSWORD


def test_contacts_replace_account_workflow(student_client, teacher_client):
    assert student_client.get("/api/student/family-contact").status_code == 200
    assert teacher_client.get("/api/parent/children").status_code == 403
    for path in ["/api/teacher/parent-requests", "/teacher/parents"]:
        assert teacher_client.get(path).status_code == 404
    for path in ["/api/student/parent-invitations", "/api/student/parent-invitations/revoke", "/api/parent/link"]:
        assert student_client.post(path, headers={"X-Requested-With": "fetch"}, json={}).status_code == 404


def test_legacy_parent_login_and_report_only_for_current_approved_links(db, student, teacher_and_class):
    relative = User(email="parent@test.vn", role="parent", password_hash=hash_password(PASSWORD))
    unrelated = User(email="other-student@test.vn", role="student", password_hash="unused")
    db.add_all([relative, unrelated])
    db.flush()
    db.add_all([
        ParentLink(parent_id=relative.id, student_id=student.id, status="approved",
                   legacy_approved=True, approved_by=teacher_and_class.id),
        ParentLink(parent_id=relative.id, student_id=unrelated.id, status="pending",
                   student_authorized_at=datetime.utcnow()),
    ])
    db.commit()

    client = TestClient(app)
    login = client.post("/api/auth/login", headers={"X-Requested-With": "fetch"},
                        json={"email": relative.email, "password": PASSWORD})
    assert login.json()["home"] == "/parent"
    listed = client.get("/api/parent/children").json()["items"]
    assert [row["student_id"] for row in listed] == [student.id]
    result = client.get(f"/api/parent/report/{student.id}")
    assert result.status_code == 200 and result.json()["student"]["id"] == student.id
    assert client.get(f"/api/parent/report/{unrelated.id}").status_code == 403
    assert "users" not in client.get("/api/dashboard").json()

    successor = User(email="successor@test.vn", role="teacher", password_hash="unused")
    db.add(successor)
    db.flush()
    db.scalar(select(Class).where(Class.teacher_id == teacher_and_class.id)).teacher_id = successor.id
    db.commit()
    assert client.get(f"/api/parent/report/{student.id}").status_code == 403
