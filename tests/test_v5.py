from sqlalchemy import select

from app.content_pack import ensure_content, load_sgk_data
from app.models import Class, Lesson, Progress, Submission
from app.services import assignments, practice


def test_prior_learning(db, teacher_and_class, student, student_client, teacher_client):
    ensure_content(db)
    lesson = db.scalar(select(Lesson).where(Lesson.code == "U1-L1"))
    klass = db.scalar(select(Class).where(Class.teacher_id == teacher_and_class.id))

    def publish(**kw):
        return assignments.create_assignment(db, teacher_and_class, klass, lesson, "Unit 1", None, 2, **kw)

    def submit(n):
        answers = {q.id: q.correct_key for q in practice.lesson_questions(db, lesson.id)[:n]}
        s, err = practice.submit_practice(db, student, lesson.id, answers)
        assert not err
        return s

    def count(a):
        return len(list(db.scalars(select(Submission).where(Submission.assignment_id == a.id))))

    submit(7)
    assert teacher_client.get(f"/api/teacher/classes/{klass.id}/lessons/{lesson.id}/question-options").json()["credit_candidates"] == []
    assert count(publish(accept_practice=True)[0]) == 0
    previous = submit(8)
    assert previous.final_score == 8
    assert teacher_client.get(f"/api/teacher/classes/{klass.id}/lessons/{lesson.id}/question-options").json()["credit_candidates"] == [student.id]
    assert count(publish()[0]) == 0
    assert publish(accept_practice=True, hide_answers=True)[1]
    assert publish(accept_practice=True, question_ids=[lesson.questions[0].id])[1]
    url = lesson.audio_url
    lesson.audio_url = "/static/changed.mp3"
    assert count(publish(accept_practice=True)[0]) == 0
    lesson.audio_url = url
    a, error = publish(accept_practice=True, request_id="publish-once")
    assert not error and count(a) == 1
    assert teacher_client.get(f"/api/teacher/classes/{klass.id}/lessons/{lesson.id}/question-options").json()["credit_candidates"] == []
    assert publish(accept_practice=True, request_id="publish-once")[0].id == a.id
    credited = db.scalar(select(Submission).where(Submission.assignment_id == a.id))
    assert credited.credited_from_id == previous.id and len(credited.answers) == len(previous.answers) == 8
    rows = student_client.get("/api/assignments").json()["items"]
    row = next(x for x in rows if x["id"] == a.id)
    assert row["credited"] and row["official_score"] == 8 and row["attempts_left"] == 1
    assert not row["needs_action"]
    assert count(publish(accept_practice=True)[0]) == 0

    # V6 + PR #15: credited attempt 1/2 still locks review until final attempt is used
    locked_res = student_client.get(f"/api/assignments/{a.id}/result")
    assert locked_res.status_code == 200
    assert locked_res.json()["answers_hidden"] is True
    assert locked_res.json()["review"] == []
    assert locked_res.json()["official_score"] == 8

    # Completing attempt 2/2 unlocks the review cleanly
    all_correct = {str(q.id): q.correct_key for q in practice.lesson_questions(db, lesson.id)}
    second = student_client.post(
        f"/api/practice/{lesson.id}/submit?assignment_id={a.id}",
        json={"answers": all_correct},
        headers={"X-Requested-With": "fetch"},
    )
    assert second.status_code == 200
    assert second.json()["answers_hidden"] is False
    assert len(second.json()["review"]) == len(all_correct)
    unlocked = student_client.get(f"/api/assignments/{a.id}/result").json()
    assert unlocked["answers_hidden"] is False
    assert unlocked["official_score"] == 10


def test_v6_authored_quiz_rejects_accept_practice_cleanly(db, teacher_and_class, student, teacher_client):
    klass = db.scalar(select(Class).where(Class.teacher_id == teacher_and_class.id))
    res = teacher_client.post(
        f"/api/teacher/classes/{klass.id}/assignments",
        headers={"X-Requested-With": "fetch"},
        json={
            "title": "Authored with invalid credit",
            "kind": "practice",
            "accept_practice": True,
            "authored_questions": [{
                "prompt": "Pick A",
                "options": ["One", "Two", "Three", "Four"],
                "correct_key": "A",
                "skill": "grammar",
            }],
        },
    )
    assert res.status_code == 422
    assert "Unit" in res.json()["detail"]


def test_vocabulary_and_routes(db, student_client):
    ensure_content(db)
    for unit in load_sgk_data()["units"]:
        for lesson in unit["lessons"]:
            assert all(v["ipa"] for v in lesson["content"].get("vocab", []))
    for u in student_client.get("/api/units").json()["units"]:
        words = student_client.get(f"/api/units/{u['id']}").json()["vocabulary"]
        assert len({w["word"].casefold() for w in words}) == len(words) >= 30
    from app.main import app
    assert not any("placement" in url for url in app.openapi()["paths"])
    assert "/api/parent/link" not in app.openapi()["paths"]
    assert "/api/parent/report/{student_id}" in app.openapi()["paths"]
    dashboard = student_client.get("/api/dashboard").json()
    assert "badges" not in dashboard and "cefr" not in dashboard


def test_dashboard_progress_counts_only_lessons_in_the_current_path(db, student, student_client):
    assert student_client.get("/api/dashboard").json()["path_progress"] == {
        "completed": 0, "total": 0, "percent": 0,
    }

    ensure_content(db)
    lessons = {lesson.code: lesson for lesson in db.scalars(select(Lesson))}
    lessons["U2-L8"].review_status = "draft"
    for code, percent in [("U1-L1", 100), ("U1-L2", 99), ("U2-L8", 100), ("10-U1-L1", 100)]:
        db.add(Progress(student_id=student.id, lesson_id=lessons[code].id, percent=percent))
    db.commit()

    assert student_client.get("/api/dashboard").json()["path_progress"] == {
        "completed": 1, "total": 15, "percent": 7,
    }


def test_draft_not_student_work(db, student, teacher_and_class):
    ensure_content(db)
    lesson = db.scalar(select(Lesson).where(Lesson.code == "U1-L1"))
    q = lesson.questions[0]
    q.review_status = "draft"
    db.commit()
    assert q not in practice.practice_state(db, student, lesson.id)["questions"]
    assert q.id not in [x["id"] for x in assignments.lesson_preview(lesson)["items"]]
    klass = db.scalar(select(Class).where(Class.teacher_id == teacher_and_class.id))
    assert assignments.create_assignment(db, teacher_and_class, klass, lesson, "Test", None, 1, question_ids=[q.id])[1]
