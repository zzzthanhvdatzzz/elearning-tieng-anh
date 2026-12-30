from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models import Assignment, Class, Enrollment, Lesson, Submission, Unit, User
from app.seed import ensure_demo_unit
from app.services.assignments import VIETNAM_TIME, parse_deadline
from app.services.security import hash_password
from conftest import PASSWORD, client_for


HEADERS = {"X-Requested-With": "fetch"}


@pytest.fixture()
def teaching_context(db, teacher_and_class):
    ensure_demo_unit(db)
    klass = db.scalar(select(Class).where(Class.join_code == "TEST01"))
    lesson = db.scalar(select(Lesson).join(Unit).where(Unit.grade == 8, Lesson.code == "U1-L1"))
    return klass, lesson


@pytest.mark.parametrize("kind", ["practice", "writing"])
def test_selected_assignment_owns_submission(kind, teaching_context, teacher_client, student_client, db):
    klass, lesson = teaching_context
    create_url = f"/api/teacher/classes/{klass.id}/assignments"
    assignment_ids = []
    for title, max_attempts in (("First", 1), ("Second", 3)):
        response = teacher_client.post(create_url, headers=HEADERS, json={
            "title": title, "lesson_id": lesson.id, "kind": kind, "max_attempts": max_attempts,
        })
        assert response.status_code == 200, response.text
        assignment_ids.append(response.json()["id"])

    selected, other = assignment_ids
    route = f"/api/{kind}/{lesson.id}"
    query = f"?assignment_id={selected}"
    options = student_client.get(f"{route}{query}").json()
    assert options["assignment_id"] == selected
    assert options["attempts_left"] == 1
    form = student_client.get(f"/{kind}/{lesson.id}{query}")
    assert f'/{kind}/{lesson.id}/submit{query}"' in form.text
    payload = ({"answers": {str(q.id): q.correct_key for q in lesson.questions}}
               if kind == "practice" else {"text": " ".join(["word"] * 25)})
    assert student_client.post(f"{route}/submit{query}", headers=HEADERS, json=payload).status_code == 200
    assert student_client.post(f"{route}/submit{query}", headers=HEADERS, json=payload).status_code in (409, 422)
    assert db.scalar(select(Submission)).assignment_id == selected
    result = student_client.get(f"/api/assignments/{selected}/result")
    assert result.status_code == 200
    assert result.json()["attempt_no"] == 1
    assert student_client.get(f"/api/assignments/{other}/result").status_code == 404
    assert f'/{kind}/{lesson.id}/result{query}"' in student_client.get("/assignments").text
    assert student_client.get(f"{route}?assignment_id={other}").json()["attempts_left"] == 3
    if kind == "writing":
        assert result.json()["text"] == payload["text"] and result.json()["score"] is None
        assert student_client.get(f"{route}/result{query}").json()["submission"]["text"] == payload["text"]
        assert student_client.get(f"{route}/result?assignment_id={other}").json()["submission"] is None


def test_review_shows_latest_attempt_and_requires_submission_ownership(
    teaching_context, teacher_client, student_client, anon_client, db,
):
    klass, lesson = teaching_context
    created = teacher_client.post(f"/api/teacher/classes/{klass.id}/assignments", headers=HEADERS, json={
        "title": "Practice to review", "lesson_id": lesson.id, "kind": "practice", "max_attempts": 2,
    })
    assignment_id = created.json()["id"]
    result_url = f"/api/assignments/{assignment_id}/result"
    submit_url = f"/api/practice/{lesson.id}/submit?assignment_id={assignment_id}"
    assert student_client.get(result_url).status_code == 404
    assert anon_client.get(result_url).status_code == 401
    assert teacher_client.get(result_url).status_code == 403

    answers = {str(q.id): q.correct_key for q in lesson.questions}
    first = student_client.post(submit_url, headers=HEADERS, json={"answers": answers}).json()
    assert first["score"] == 10
    second_answers = {key: "B" if correct == "A" else "A" for key, correct in answers.items()}
    second = student_client.post(submit_url, headers=HEADERS, json={"answers": second_answers}).json()
    assert second["score"] == 0 and second["attempts_left"] == 0

    response = student_client.get(result_url)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-store"
    saved = response.json()
    assert saved["submission_id"] == second["submission_id"]
    assert saved["attempt_no"] == 2
    assert saved["policy"] == "best"
    assert saved["official_score"] == 10 and saved["score"] == 10 and saved["attempt_score"] == 0
    assert saved["review"] == second["review"]
    assert all(q["chosen"] == second_answers[str(q["question_id"])] for q in saved["review"])
    assert all(q["options"] and q["correct_key"] and q["explanation"] for q in saved["review"])
    assert student_client.get(f"/api/practice/{lesson.id}?assignment_id={assignment_id}").json()["attempts_left"] == 0

    other = User(email="other-student@example.invalid", password_hash=hash_password(PASSWORD),
                 full_name="Other student", role="student")
    db.add(other)
    db.flush()
    db.add(Enrollment(class_id=klass.id, student_id=other.id))
    db.commit()
    assert client_for(other.email).get(result_url).status_code == 404


@pytest.mark.parametrize("legacy_hide_answers", [False, True])
def test_submission_review_is_released_only_after_final_attempt(
    legacy_hide_answers, teaching_context, teacher_client, student_client,
):
    klass, lesson = teaching_context
    created = teacher_client.post(f"/api/teacher/classes/{klass.id}/assignments", headers=HEADERS, json={
        "title": "Hidden review", "lesson_id": lesson.id, "max_attempts": 2, "hide_answers": legacy_hide_answers,
    })
    assert created.status_code == 200
    assignment_id = created.json()["id"]
    query = f"?assignment_id={assignment_id}"
    submit = f"/api/practice/{lesson.id}/submit{query}"
    result = f"/api/assignments/{assignment_id}/result"
    html = f"/practice/{lesson.id}/result{query}"
    answers = {"answers": {str(q.id): q.correct_key for q in lesson.questions}}

    response = student_client.post(submit, headers=HEADERS, json=answers)
    assert response.status_code == 200
    for payload in (response.json(), student_client.get(result).json()):
        assert payload["answers_hidden"] is True
        assert payload["score"] == 10
        assert payload["review"] == []
    hidden_page = student_client.get(html).text
    assert "Em có thể xem lại bài đã nộp sau khi dùng hết lượt làm bài." in hidden_page
    assert "Xem lại từng câu" not in hidden_page
    assert "Bạn chọn:" not in hidden_page
    assert lesson.questions[0].prompt not in hidden_page
    assert "Đáp án đúng:" not in hidden_page
    assert "✓ đúng" not in hidden_page

    assert student_client.post(submit, headers=HEADERS, json=answers).status_code == 200
    visible = student_client.get(result).json()
    assert visible["answers_hidden"] is False
    assert len(visible["review"]) == len(lesson.questions)
    assert all(row["chosen"] == row["correct_key"] and row["is_correct"] and row["explanation"]
               for row in visible["review"])
    assert "Đáp án đúng:" in student_client.get(html).text


def test_deadline_uses_vietnam_time_and_serializes_utc(teaching_context, student, teacher_client, db):
    klass, lesson = teaching_context
    local = (datetime.now(VIETNAM_TIME) + timedelta(hours=1)).replace(second=0, microsecond=0)
    expected = local.astimezone(timezone.utc).replace(tzinfo=None)
    assert parse_deadline(local.isoformat()) == expected
    assert parse_deadline(local.astimezone(timezone.utc).isoformat()) == expected

    route = f"/api/teacher/classes/{klass.id}"
    response = teacher_client.post(f"{route}/assignments", headers=HEADERS, json={
        "title": "Time zone check", "lesson_id": lesson.id,
        "deadline": local.strftime("%Y-%m-%dT%H:%M"),
    })
    assert response.status_code == 200
    assert db.get(Assignment, response.json()["id"]).deadline == expected
    assert teacher_client.get(route).json()["assignments"][0]["deadline"] == expected.replace(tzinfo=timezone.utc).isoformat()

    past = (datetime.now(VIETNAM_TIME) - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M")
    response = teacher_client.post(f"{route}/assignments", headers=HEADERS, json={
        "title": "Past deadline", "lesson_id": lesson.id, "deadline": past,
    })
    assert response.status_code == 422


def test_teacher_can_repair_legacy_assignment_without_lesson(teaching_context, teacher_client, db):
    klass, lesson = teaching_context
    url = f"/api/teacher/classes/{klass.id}/assignments"
    assert teacher_client.post(url, headers=HEADERS, json={"title": "Missing lesson"}).status_code == 422
    legacy = Assignment(class_id=klass.id, teacher_id=klass.teacher_id, kind="practice",
                        title="Legacy assignment", max_attempts=1)
    db.add(legacy)
    db.commit()
    repair = f"{url}/{legacy.id}/lesson"
    assert teacher_client.put(repair, headers=HEADERS, json={"lesson_id": lesson.id}).status_code == 200
    assert teacher_client.put(repair, headers=HEADERS, json={"lesson_id": lesson.id}).status_code == 409
    db.refresh(legacy)
    assert legacy.lesson_id == lesson.id
