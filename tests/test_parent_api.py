from fastapi.testclient import TestClient

from app.main import app
from app.models import ParentLink, User
from app.services.security import hash_password
from tests.conftest import PASSWORD


def test_contacts_replace_account_workflow(student_client, teacher_client):
    assert student_client.get("/api/student/family-contact").status_code == 200
    for path in ["/parent", "/api/parent/children", "/api/teacher/parent-requests", "/teacher/parents"]:
        assert teacher_client.get(path).status_code == 404
    for path in ["/api/student/parent-invitations", "/api/student/parent-invitations/revoke", "/api/parent/link"]:
        assert student_client.post(path, headers={"X-Requested-With": "fetch"}, json={}).status_code == 404


def test_legacy_parent_accounts_cannot_login_or_access_portal(db, student, teacher_and_class):
    relative = User(email="parent@test.vn", role="parent", password_hash=hash_password(PASSWORD))
    db.add(relative)
    db.flush()
    db.add(ParentLink(parent_id=relative.id, student_id=student.id, status="approved",
                      legacy_approved=True, approved_by=teacher_and_class.id))
    db.commit()

    client = TestClient(app)
    login = client.post("/api/auth/login", headers={"X-Requested-With": "fetch"},
                        json={"email": relative.email, "password": PASSWORD})
    assert login.status_code == 401
    assert client.get("/api/parent/children").status_code == 404
    assert client.get(f"/api/parent/report/{student.id}").status_code == 404
