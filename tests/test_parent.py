from tests.conftest import csrf_of


def test_registration_is_for_students_only(anon_client):
    assert anon_client.get("/auth/register-parent").status_code == 404
    assert anon_client.post("/auth/register-parent", data={"_csrf": csrf_of(anon_client)}).status_code == 404
    assert anon_client.post("/api/auth/register-parent", headers={"X-Requested-With": "fetch"}, json={}).status_code == 404
