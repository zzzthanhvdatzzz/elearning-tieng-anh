"""Test M3 — SGK Global Success content pack, audio integration, and idempotent upgrade."""
import json
import re
from collections import Counter

import pytest
from sqlalchemy import select

from app.content_pack import ensure_content, load_sgk_data
from app.models import Answer, Assignment, AssignmentQuestion, Class, Lesson, Question, Submission, Unit
from app.seed import ensure_demo_unit, ensure_placement_content
from app.services.placement import placement_questions


def test_content_pack_structure_and_balanced_keys(db):
    res = ensure_content(db)
    assert res == {"units": 4, "lessons": 24, "questions": 240}

    units = db.execute(select(Unit).where(Unit.grade > 0).order_by(Unit.grade, Unit.order_no)).scalars().all()
    assert [(u.grade, u.code, u.title) for u in units] == [
        (8, "U1", "Leisure Time"),
        (8, "U2", "Life in the Countryside"),
        (10, "10-U1", "Family Life"),
        (10, "10-U2", "Humans and the Environment"),
    ]

    lessons = db.execute(
        select(Lesson).join(Unit, Unit.id == Lesson.unit_id).where(Unit.grade > 0)
    ).scalars().all()
    assert len(lessons) == 24

    key_counts: Counter[str] = Counter()
    total_q = 0
    for lesson in lessons:
        qs = db.execute(
            select(Question).where(Question.lesson_id == lesson.id).order_by(Question.order_no)
        ).scalars().all()
        assert len(qs) == 10, f"{lesson.code} expected 10 questions, got {len(qs)}"
        for q in qs:
            opts = json.loads(q.options)
            assert len(opts) == 4
            assert len(set(opts)) == 4
            assert q.correct_key in ("A", "B", "C", "D")
            assert q.explanation.strip()
            assert "có nghĩa là gì" not in q.prompt
            key_counts[q.correct_key] += 1
            total_q += 1

    assert total_q == 240
    for k in ("A", "B", "C", "D"):
        assert 48 <= key_counts[k] <= 72, f"Unbalanced key distribution: {key_counts}"


def test_audio_files_served_http_200_and_transcripts_present(db, anon_client):
    ensure_content(db)
    ensure_placement_content(db)

    audio_lessons = db.execute(
        select(Lesson).where(Lesson.audio_url.is_not(None))
    ).scalars().all()
    assert len(audio_lessons) >= 17  # 16 SGK audio lessons + PL-25

    for lesson in audio_lessons:
        assert lesson.audio_url.startswith("/static/audio/")
        assert lesson.audio_url.endswith(".mp3")
        assert lesson.transcript and len(lesson.transcript.strip()) > 20
        r = anon_client.get(lesson.audio_url)
        assert r.status_code == 200, f"Failed to serve {lesson.audio_url}"
        assert len(r.content) > 10000


def test_idempotent_upgrade_preserves_video_and_question_fks(db, teacher_and_class, student):
    ensure_demo_unit(db)
    u1_l1 = db.execute(select(Lesson).where(Lesson.code == "U1-L1")).scalar_one()
    u1_l1.video_url = "https://example.com/teacher-video.mp4"
    u1_l1.video_title = "Video bài giảng Unit 1"
    u1_l1.video_by = teacher_and_class.id
    old_q1 = db.execute(
        select(Question).where(Question.lesson_id == u1_l1.id, Question.order_no == 1)
    ).scalar_one()

    klass = db.execute(select(Class).where(Class.teacher_id == teacher_and_class.id)).scalar_one()
    asg = Assignment(
        class_id=klass.id,
        teacher_id=teacher_and_class.id,
        kind="practice",
        lesson_id=u1_l1.id,
        title="Practice U1-L1",
    )
    db.add(asg)
    db.flush()
    db.add(AssignmentQuestion(assignment_id=asg.id, question_id=old_q1.id, order_no=1))
    sub = Submission(assignment_id=asg.id, student_id=student.id, attempt_no=1, status="graded", auto_score=10.0)
    db.add(sub)
    db.flush()
    db.add(Answer(submission_id=sub.id, question_id=old_q1.id, choice="A", is_correct=True))
    db.commit()

    first = ensure_content(db)
    assert first["units"] == 3  # U1 existed from ensure_demo_unit
    assert first["lessons"] == 18  # U1-L1..L6 existed
    assert first["questions"] == 230  # U1-L1 had 10 sample questions

    db.expire_all()
    upgraded_u1 = db.execute(select(Unit).where(Unit.code == "U1", Unit.grade == 8)).scalar_one()
    assert upgraded_u1.title == "Leisure Time"

    upgraded_l1 = db.execute(select(Lesson).where(Lesson.code == "U1-L1")).scalar_one()
    assert upgraded_l1.id == u1_l1.id
    assert upgraded_l1.video_url == "https://example.com/teacher-video.mp4"
    assert upgraded_l1.video_title == "Video bài giảng Unit 1"
    assert upgraded_l1.audio_url == "/static/audio/g8-u1-track01.mp3"

    kept_q1 = db.get(Question, old_q1.id)
    assert kept_q1 is not None
    assert "Trang" in kept_q1.prompt

    # Second run must be a strict no-op
    second = ensure_content(db)
    assert second == {"units": 0, "lessons": 0, "questions": 0}


def test_placement_listening_upgraded_and_api_returns_audio_url(db, student, anon_client):
    ensure_content(db)
    pl = db.execute(select(Lesson).where(Lesson.code == "PL-25")).scalar_one()
    assert pl.audio_url == "/static/audio/placement-listening.mp3"
    assert "Tom" in (pl.transcript or "") and "Mai" in (pl.transcript or "")

    qs = placement_questions(db)
    listening = [q for q in qs if q.skill == "listening"]
    assert len(listening) == 7
    assert all(q.prompt.startswith("[Audio] ") for q in listening)

    r_login = anon_client.post(
        "/api/auth/login",
        json={"email": student.email, "password": "matkhau123"},
        headers={"X-Requested-With": "fetch"},
    )
    assert r_login.status_code == 200
    r = anon_client.get("/api/placement")
    assert r.status_code == 200
    payload = r.json()
    assert payload["audio_url"] == "/static/audio/placement-listening.mp3"
    assert payload["reading"].startswith("Duong Lam is an ancient village")
    assert [len(group["questions"]) for group in payload["groups"]] == [10, 8, 7]
    assert payload["groups"][1]["questions"][0]["prompt"] == "What is the main topic of the passage?"
    for group in payload["groups"]:
        for question in group["questions"]:
            assert not VIETNAMESE.search(" ".join([question["prompt"], *question["options"]]))
    assert "transcript" not in payload


def test_sgk_json_matches_expected_grammar_topics():
    data = load_sgk_data()
    by_code = {u["code"]: u for u in data["units"]}
    g10_u1_l3 = next(l for l in by_code["10-U1"]["lessons"] if l["code"] == "10-U1-L3")
    assert "Present Simple vs. Present Continuous" in g10_u1_l3["title"]
    g10_u2_l3 = next(l for l in by_code["10-U2"]["lessons"] if l["code"] == "10-U2-L3")
    assert "Will" in g10_u2_l3["title"] and "Passive Voice" in g10_u2_l3["title"]


VIETNAMESE = re.compile(r"[À-ÃÈ-ÊÌÍÒ-ÕÙÚÝà-ãè-êìíò-õùúýĂăĐđĨĩŨũƠơƯưẠ-ỹ]|\bSG[KV]\b")


@pytest.mark.parametrize("grade", (8, 10))
def test_all_practice_questions_have_their_materials(db, student_client, grade):
    ensure_content(db)
    klass = db.scalar(select(Class).where(Class.join_code == "TEST01"))
    klass.grade = grade
    db.commit()
    lessons = {
        lesson["code"]: lesson["id"]
        for unit in student_client.get("/api/units").json()["units"]
        for lesson in unit["lessons"]
    }
    assert len(lessons) == 12

    for unit in load_sgk_data()["units"]:
        if unit["grade"] != grade:
            continue
        for lesson in unit["lessons"]:
            path = f'/api/practice/{lessons[lesson["code"]]}'
            response = student_client.get(path)
            assert response.status_code == 200, path
            quiz = response.json()
            materials = quiz["materials"]
            assert len(quiz["questions"]) == 10
            for question in quiz["questions"]:
                assert not VIETNAMESE.search(" ".join([question["prompt"], *question["options"]]))
                assert "correct_key" not in question
            assert "transcript" not in materials
            expected_listening = [
                i for i, question in enumerate(lesson["questions"], 1)
                if question["skill"] == "listening" or question["prompt"].startswith("[Audio]")
            ]
            expected_reading = [
                i for i, question in enumerate(lesson["questions"], 1) if question["skill"] == "reading"
            ]
            assert materials["listening_questions"] == expected_listening, path
            assert materials["reading_questions"] == expected_reading, path
            assert bool(materials["audio_url"]) == bool(expected_listening), path
            assert bool(materials["reading"]) == bool(expected_reading), path
            if expected_listening:
                audio = student_client.get(materials["audio_url"], headers={"Range": "bytes=0-31"})
                assert audio.status_code == 206, materials["audio_url"]
                assert audio.headers["content-type"] == "audio/mpeg"
