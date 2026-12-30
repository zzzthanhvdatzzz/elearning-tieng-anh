import pytest


@pytest.mark.parametrize("path", ["/placement", "/api/placement", "/api/placement/result",
                                  "/teacher/placement", "/api/teacher/placement", "/api/teacher/placement/1"])
def test_no_placement_screens(student_client, teacher_client, path):
    for client in [student_client, teacher_client]:
        assert client.get(path).status_code == 404


@pytest.mark.parametrize("path", ["/api/placement/submit", "/api/teacher/placement/1/grade", "/api/teacher/placement/1/reopen"])
def test_no_placement_writes(student_client, teacher_client, path):
    for client in [student_client, teacher_client]:
        assert client.post(path, headers={"X-Requested-With": "fetch"}, json={}).status_code == 404
