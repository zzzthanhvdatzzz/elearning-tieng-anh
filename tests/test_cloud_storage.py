from unittest.mock import Mock

import pytest

from app.services import object_storage
from tests.conftest import client_for
from tests.test_speaking import _setup
from tests.test_video import _lesson_and_class

HEADERS = {"X-Requested-With": "fetch"}


@pytest.fixture
def bucket(monkeypatch):
    monkeypatch.setenv("AWS_ENDPOINT_URL_S3", "https://storage.example.test")
    storage = Mock()
    storage.generate_presigned_post.return_value = {"url": "https://storage.example.test", "fields": {}}
    storage.generate_presigned_url.return_value = "https://storage.example.test/temporary"
    monkeypatch.setattr(object_storage, "client", lambda: storage)
    return storage


def post(client, path, payload):
    return client.post(path, json=payload, headers=HEADERS)


def test_cloud_speaking_upload_and_access(bucket, db, student_client, teacher_client, other_teacher):
    lesson = _setup(db)
    base = f"/api/speaking/{lesson.id}/upload"
    intent = post(student_client, f"{base}/prepare", {"filename": "recording.m4a", "size": 100})
    assert intent.status_code == 200
    key = intent.json()["key"]
    assert bucket.generate_presigned_post.call_args.kwargs["Conditions"] == [
        {"Content-Type": "audio/mp4"}, ["content-length-range", 1, 10 * 1024 * 1024],
    ]

    bucket.head_object.return_value = {"ContentLength": 100, "ContentType": "audio/mp4", "ETag": "audio"}
    result = post(student_client, f"{base}/complete", {"key": key})
    assert result.status_code == 200
    submission = result.json()["submission_id"]
    assert post(student_client, f"{base}/complete", {"key": key}).json() == result.json()
    assert bucket.copy_object.call_count == 1

    audio = f"/api/submissions/{submission}/audio"
    assert teacher_client.get(audio, follow_redirects=False).status_code == 307
    assert client_for(other_teacher.email).get(audio, follow_redirects=False).status_code == 403
    assert bucket.generate_presigned_url.call_count == 1
    assert student_client.delete(f"/api/speaking/submissions/{submission}/audio", headers=HEADERS).status_code == 200
    assert bucket.delete_object.call_args.kwargs["Key"].startswith("media/speaking/")


def test_cloud_video_upload_checks_permissions_and_size(bucket, db, student_client, teacher_client):
    lesson, _ = _lesson_and_class(db)
    base = f"/api/teacher/lessons/{lesson.id}/video/upload"
    details = {"filename": "class.mp4", "size": 100}
    assert post(student_client, f"{base}/prepare", details).status_code == 403
    intent = post(teacher_client, f"{base}/prepare", details)
    assert intent.status_code == 200
    payload = {"key": intent.json()["key"], "title": "Bài giảng"}
    bucket.head_object.return_value = {
        "ContentLength": 201 * 1024 * 1024, "ContentType": "video/mp4", "ETag": "video",
    }
    assert post(teacher_client, f"{base}/complete", payload).status_code == 422
    bucket.copy_object.assert_not_called()

    bucket.head_object.return_value["ContentLength"] = 100
    result = post(teacher_client, f"{base}/complete", payload)
    assert result.status_code == 200
    assert result.json()["title"] == "Bài giảng"
    assert student_client.get(result.json()["stream"], follow_redirects=False).status_code == 307
