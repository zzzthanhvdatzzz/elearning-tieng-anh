def test_contacts_replace_account_workflow(student_client, teacher_client):
    assert student_client.get("/api/student/family-contact").status_code == 200
    for path in ["/parent", "/api/parent/children", "/api/teacher/parent-requests", "/teacher/parents"]:
        assert teacher_client.get(path).status_code == 404
    for path in ["/api/student/parent-invitations", "/api/student/parent-invitations/revoke", "/api/parent/link"]:
        assert student_client.post(path, headers={"X-Requested-With": "fetch"}, json={}).status_code == 404
