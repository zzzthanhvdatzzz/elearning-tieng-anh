import io
import wave

import pytest
from sqlalchemy import select

from app.models import Class, Enrollment, Question, User
from app.seed import ensure_demo_unit
from app.services.security import hash_password
from conftest import PASSWORD, client_for

HEADERS = {"X-Requested-With": "fetch"}


@pytest.mark.parametrize("kind", ["practice", "listening"])
def test_teacher_authored_questions_audio_and_scoring(kind, student, db, teacher_client, student_client, anon_client, tmp_path, monkeypatch):
    from app.services import storage
    monkeypatch.setattr(storage, "BASE_DIR", tmp_path)
    ensure_demo_unit(db)
    klass = db.scalar(select(Class).where(Class.join_code == "TEST01"))
    endpoint = f"/api/teacher/classes/{klass.id}/assignments"
    other = User(email="outside-roster@example.invalid", password_hash=hash_password(PASSWORD),
                 full_name="Other learner", role="student")
    db.add(other)
    db.flush()
    db.add(Enrollment(class_id=klass.id, student_id=other.id))
    db.commit()
    audio = io.BytesIO()
    with wave.open(audio, "wb") as sample:
        sample.setparams((1, 2, 8000, 80, "NONE", "not compressed"))
        sample.writeframes(b"\0" * 160)
    uploaded = teacher_client.post(
        f"/api/teacher/classes/{klass.id}/assignment-audio", headers=HEADERS,
        files={"file": ("lesson.wav", audio.getvalue(), "audio/wav")},
    )
    assert uploaded.status_code == 200, uploaded.text

    question = {"prompt": "Which word did you hear?", "options": ["One", "Two", "Three", "Four"],
                "correct_key": "B", "skill": "listening" if kind == "practice" else "grammar",
                "explanation": "The speaker said two."}
    payload = {"title": "Teacher's quiz", "kind": kind, "authored_questions": [question], "max_attempts": 2, "request_id": "authored-request",
               "student_ids": [student.id]}
    assert teacher_client.post(endpoint, json=payload, headers=HEADERS).status_code == 422
    payload["audio_key"] = uploaded.json()["key"]
    before = db.scalar(select(Question.id).where(Question.lesson_id.is_(None)))
    assert before is None
    created = teacher_client.post(endpoint, json=payload, headers=HEADERS)
    assert created.status_code == 200, created.text
    assert teacher_client.post(endpoint, json=payload, headers=HEADERS).json() == created.json()

    assignment_id = created.json()["id"]
    item = next(row for row in student_client.get("/api/assignments").json()["items"] if row["id"] == assignment_id)
    assert item["kind"] == kind
    assert item["standalone_practice"] and item["lesson_id"] is None
    base = f"/api/assignments/{assignment_id}"
    response = student_client.get(f"{base}/practice")
    assert response.status_code == 200, response.text
    exam = response.json()
    assert [q["prompt"] for q in exam["questions"]] == [question["prompt"]]
    assert "correct_key" not in exam["questions"][0]
    assert exam["materials"]["audio_url"] == f"{base}/audio"
    assert exam["materials"]["listening_questions"] == [1]
    assert anon_client.get(f"{base}/audio").status_code == 401
    other_client = client_for(other.email)
    assert other_client.get(f"{base}/practice").status_code == 404
    assert other_client.get(f"{base}/audio").status_code == 403
    played = student_client.get(f"{base}/audio")
    assert played.headers["content-type"] == "audio/wav"
    assert played.content == audio.getvalue()
    web_exam = student_client.get(f"/assignments/{assignment_id}/practice")
    assert web_exam.status_code == 200
    assert f"/assignments/{assignment_id}/practice/submit" in web_exam.text

    answers = {"answers": {str(exam["questions"][0]["id"]): "B"}}
    first = student_client.post(f"{base}/practice/submit", headers=HEADERS, json=answers).json()
    assert first["answers_hidden"] and first["review"] == []
    assert student_client.get(f"{base}/result").json()["review"] == []
    hidden_html = student_client.get(f"/assignments/{assignment_id}/practice/result")
    assert hidden_html.status_code == 200
    assert question["prompt"] not in hidden_html.text and "Bạn chọn:" not in hidden_html.text
    completed = student_client.post(f"{base}/practice/submit", headers=HEADERS, json=answers)
    assert completed.status_code == 200, completed.text
    assert completed.json()["score"] == 10
    result = student_client.get(f"{base}/result").json()
    assert result["kind"] == kind
    assert not result["answers_hidden"]
    assert result["review"][0]["correct_key"] == result["review"][0]["chosen"] == "B"
    assert result["review"][0]["explanation"] == question["explanation"]
    lesson = student_client.get("/api/units").json()["units"][0]["lessons"][0]
    stock = student_client.get(f'/api/practice/{lesson["id"]}').json()
    assert question["prompt"] not in [q["prompt"] for q in stock["questions"]]


def test_reading_assignment_keeps_its_type_and_skill(student, db, teacher_client, student_client):
    from app.services.report import skill_rows

    klass = db.scalar(select(Class).where(Class.join_code == "TEST01"))
    endpoint = f"/api/teacher/classes/{klass.id}/assignments"
    payload = {
        "title": "Reading quiz",
        "kind": "reading",
        "authored_questions": [
            {"prompt": f"Question {i}", "options": ["One", "Two", "Three", "Four"], "correct_key": "A"}
            for i in range(1, 4)
        ],
    }
    assert teacher_client.post(endpoint, json=payload, headers=HEADERS).status_code == 422
    payload["reading"] = "This is the passage."
    created = teacher_client.post(endpoint, json=payload, headers=HEADERS)
    assert created.status_code == 200, created.text
    assignment_id = created.json()["id"]
    base = f"/api/assignments/{assignment_id}"
    exam = student_client.get(f"{base}/practice").json()
    assert exam["materials"]["reading"] == payload["reading"]
    assert exam["materials"]["reading_questions"] == [1, 2, 3]
    completed = student_client.post(f"{base}/practice/submit", headers=HEADERS,
                                    json={"answers": {str(q["id"]): "A" for q in exam["questions"]}})
    assert completed.status_code == 200, completed.text
    assert completed.json()["score"] == 10
    result = student_client.get(f"{base}/result").json()
    assert result["kind"] == "reading"
    assert [q["correct_key"] for q in result["review"]] == ["A"] * 3
    detail = teacher_client.get(f"{endpoint}/{assignment_id}").json()
    assert detail["assignment"]["kind"] == "reading"
    assert [q["skill"] for q in detail["item_analysis"]] == ["reading"] * 3
    assert any(row["skill"] == "reading" for row in skill_rows(db, student.id))
    assert teacher_client.put(f"{endpoint}/{assignment_id}/attempt-limit",
                              json={"max_attempts": 2}, headers=HEADERS).status_code == 200
    locked = student_client.get(f"{base}/result").json()
    assert locked["attempts_left"] == 1 and locked["answers_hidden"] and locked["review"] == []


def test_cloud_audio_is_attached_to_the_published_assignment(student, db, teacher_client, student_client, monkeypatch):
    from fastapi.responses import RedirectResponse
    from app.services import object_storage

    klass = db.scalar(select(Class).where(Class.join_code == "TEST01"))
    prefix = f"classwork/{klass.teacher_id}/{klass.id}"
    staged = f"pending/{prefix}/{'b' * 32}.mp3"
    copies = []

    def prepare(upload_prefix, filename, size, extensions, maximum):
        assert upload_prefix == prefix and filename == "teacher.mp3"
        assert 0 < size <= maximum and ".mp3" in extensions
        return {"key": staged, "url": "https://storage.example.invalid", "fields": {}}

    monkeypatch.setattr(object_storage, "enabled", lambda: True)
    monkeypatch.setattr(object_storage, "prepare", prepare)
    monkeypatch.setattr(object_storage, "promote", lambda source, target, maximum: copies.append((source, target)))
    monkeypatch.setattr(object_storage, "redirect", lambda key: RedirectResponse(f"https://storage.example.invalid/{key}"))

    path = f"/api/teacher/classes/{klass.id}"
    prepared = teacher_client.post(f"{path}/assignment-audio/prepare", headers=HEADERS,
                                   json={"filename": "teacher.mp3", "size": 1024})
    assert prepared.status_code == 200
    published = teacher_client.post(f"{path}/assignments", headers=HEADERS, json={
        "title": "Cloud listening", "audio_key": prepared.json()["key"],
        "authored_questions": [{
            "prompt": "What did you hear?", "options": ["Yes", "No", "Maybe", "Never"],
            "correct_key": "C", "skill": "listening",
        }],
    })
    assert published.status_code == 200, published.text
    assignment_id = published.json()["id"]
    destination = f"media/{prefix}/{assignment_id}/{'b' * 32}.mp3"
    assert copies == [(staged, destination)]
    play = student_client.get(f"/api/assignments/{assignment_id}/audio", follow_redirects=False)
    assert play.status_code == 307
    assert play.headers["location"] == f"https://storage.example.invalid/{destination}"
