"""Comprehensive tests for Milestone M1 (R1 Backend Gaps, Jobs, Badges, BR1, Admin CRUD, CI)."""
from __future__ import annotations

import json
import sqlite3
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select

from app.models import (
    Answer,
    Assignment,
    AssignmentQuestion,
    AuditLog,
    Badge,
    Class,
    Enrollment,
    Lesson,
    Notification,
    Progress,
    Question,
    RubricScore,
    Session as LoginSession,
    StudentBadge,
    Submission,
    Unit,
    User,
    VideoProgress,
)
from app.services import badges as badges_svc
from app.services import placement as placement_svc
from app.services import storage
from app.services.security import hash_password
from tests.conftest import PASSWORD, client_for, csrf_of

HDR = {"X-Requested-With": "fetch"}


@pytest.fixture()
def admin_user(db):
    a = User(
        email="admin.r1@test.vn",
        password_hash=hash_password(PASSWORD),
        full_name="Admin R1",
        role="admin",
    )
    db.add(a)
    db.commit()
    return a


@pytest.fixture()
def admin_client(admin_user):
    return client_for(admin_user.email)


def _api_login(client, email, password=PASSWORD):
    r = client.post("/api/auth/login", json={"email": email, "password": password}, headers=HDR)
    assert r.status_code == 200, r.text
    return r


# ------------------------------------------------------------------ A. Placement API + Reopen (BR4)


def test_placement_api_full_flow_regrade_and_retake(
    student, teacher_and_class, other_teacher, db, anon_client, student_client, teacher_client
):
    # Dead placeholder removed -> student gets real exam on /placement
    html_res = student_client.get("/placement")
    assert html_res.status_code == 200
    assert "Phần 1 — Ngữ pháp" in html_res.text

    # Student without active class gets 403 on /api/placement
    lonely = User(email="lonely@test.vn", password_hash=hash_password(PASSWORD), full_name="Lonely", role="student")
    db.add(lonely)
    db.commit()
    lonely_c = client_for(lonely.email)
    assert lonely_c.get("/api/placement").status_code == 403

    # Active student fetches /api/placement — no answer leak
    p_res = student_client.get("/api/placement")
    assert p_res.status_code == 200
    p_data = p_res.json()
    assert p_data["submitted"] is False
    assert p_data["total_questions"] == 25
    assert "correct_key" not in p_res.text
    assert "explanation" not in p_res.text
    assert [g["key"] for g in p_data["groups"]] == ["grammar", "reading", "listening"]

    # Empty submit -> 422
    bad_sub = student_client.post("/api/placement/submit", json={"answers": {}, "essay": "hello"}, headers=HDR)
    assert bad_sub.status_code == 422

    # Submit all correct answers
    qs = placement_svc.placement_questions(db)
    answers = {str(q.id): q.correct_key for q in qs}
    sub_res = student_client.post(
        "/api/placement/submit",
        json={"answers": answers, "essay": "My city is peaceful with parks and friendly neighbors."},
        headers=HDR,
    )
    assert sub_res.status_code == 200
    sub_id = sub_res.json()["submission_id"]
    assert sub_res.json()["result"]["submission"]["status"] == "awaiting_teacher"

    # BR4: duplicate submission rejected with 409
    dup = student_client.post("/api/placement/submit", json={"answers": answers, "essay": "again"}, headers=HDR)
    assert dup.status_code == 409

    # GET /api/placement now returns submitted: True + result
    after = student_client.get("/api/placement").json()
    assert after["submitted"] is True
    assert after["result"]["submission"]["id"] == sub_id

    # GET /api/placement/result works
    res_api = student_client.get("/api/placement/result").json()
    assert res_api["submission"]["id"] == sub_id
    assert set(res_api["parts"].keys()) == {"grammar", "reading", "listening"}

    # Teacher queue & detail
    q_list = teacher_client.get("/api/teacher/placement").json()["items"]
    assert len(q_list) == 1 and q_list[0]["id"] == sub_id

    other_c = client_for(other_teacher.email)
    assert other_c.get(f"/api/teacher/placement/{sub_id}").status_code == 403

    detail = teacher_client.get(f"/api/teacher/placement/{sub_id}").json()
    assert detail["id"] == sub_id and len(detail["questions"]) == 25

    # Low score without comment -> 422
    bad_grade = teacher_client.post(
        f"/api/teacher/placement/{sub_id}/grade",
        json={"task": 0.5, "grammar": 0.5, "vocab": 0.5, "coherence": 0.5, "level_override": 0, "comment": ""},
        headers=HDR,
    )
    assert bad_grade.status_code == 422

    # Valid grade
    ok_grade = teacher_client.post(
        f"/api/teacher/placement/{sub_id}/grade",
        json={
            "task": 2.5,
            "grammar": 2.0,
            "vocab": 2.0,
            "coherence": 2.0,
            "level_override": 0,
            "comment": "Bài viết mạch lạc, từ vựng phù hợp.",
        },
        headers=HDR,
    )
    assert ok_grade.status_code == 200
    assert ok_grade.json()["cefr"] == "B2"

    # Reopen with short reason (< 10 chars) -> 422
    short_reopen = teacher_client.post(
        f"/api/teacher/placement/{sub_id}/reopen",
        json={"reason": "ngắn", "mode": "regrade"},
        headers=HDR,
    )
    assert short_reopen.status_code == 422

    # Reopen mode=regrade -> status awaiting_teacher, re-grading succeeds without uq_rubric IntegrityError
    regrade_reopen = teacher_client.post(
        f"/api/teacher/placement/{sub_id}/reopen",
        json={"reason": "Cần chấm lại phần diễn đạt bài viết.", "mode": "regrade"},
        headers=HDR,
    )
    assert regrade_reopen.status_code == 200
    regraded = teacher_client.post(
        f"/api/teacher/placement/{sub_id}/grade",
        json={
            "task": 1.5,
            "grammar": 1.5,
            "vocab": 1.5,
            "coherence": 1.5,
            "level_override": -1,
            "comment": "Điều chỉnh lại điểm bài viết sau khi rà soát.",
        },
        headers=HDR,
    )
    assert regraded.status_code == 200
    assert len(db.execute(select(RubricScore).where(RubricScore.submission_id == sub_id)).scalars().all()) == 4

    # Reopen mode=retake -> resets CEFR, allows attempt_no == 2
    retake_reopen = teacher_client.post(
        f"/api/teacher/placement/{sub_id}/reopen",
        json={"reason": "Học sinh gặp sự cố âm thanh khi làm bài nghe.", "mode": "retake"},
        headers=HDR,
    )
    assert retake_reopen.status_code == 200
    db.expire_all()
    assert db.get(User, student.id).cefr_level is None

    # Queue with only_pending=false shows graded/reopened items
    all_items = teacher_client.get("/api/teacher/placement?only_pending=false").json()["items"]
    assert any(i["id"] == sub_id and i["status"] == "reopened" for i in all_items)

    # Student sees reopened_reason & can submit attempt 2
    re_exam = student_client.get("/api/placement").json()
    assert re_exam["submitted"] is False
    assert "sự cố âm thanh" in (re_exam["reopened_reason"] or "")

    sub2 = student_client.post(
        "/api/placement/submit",
        json={"answers": answers, "essay": "Second attempt essay with better structure."},
        headers=HDR,
    )
    assert sub2.status_code == 200
    assert sub2.json()["result"]["submission"]["attempt_no"] == 2


# ------------------------------------------------------------------ B. Admin Users, Audit Actor, BR1 Multi-Role


def test_admin_users_audit_reset_password_and_br1_roles(
    admin_user, admin_client, teacher_and_class, student, db, anon_client
):
    # Login student via API so last_login_at is populated
    _api_login(anon_client, student.email)

    listing = admin_client.get("/api/admin/users").json()
    stu_row = next(u for u in listing["items"] if u["id"] == student.id)
    assert stu_row["last_login_at"] is not None
    assert stu_row["extra_roles"] == []

    # Toggle passes actor=user to audit log
    tog = admin_client.post(f"/api/admin/users/{student.id}/toggle", headers=HDR)
    assert tog.status_code == 200 and tog.json()["active"] is False
    lock_log = db.execute(
        select(AuditLog).where(AuditLog.action == "user_lock", AuditLog.target == f"user:{student.id}")
    ).scalar_one()
    assert lock_log.actor_email == admin_user.email

    # Unlock again
    assert admin_client.post(f"/api/admin/users/{student.id}/toggle", headers=HDR).json()["active"] is True

    # Reset password revokes existing sessions & logs audit
    stu_c = client_for(student.email)
    assert stu_c.get("/api/me").status_code == 200
    rp = admin_client.post(
        f"/api/admin/users/{student.id}/reset-password",
        json={"new_password": "NewPassword999"},
        headers=HDR,
    )
    assert rp.status_code == 200
    assert stu_c.get("/api/me").status_code == 401
    rp_log = db.execute(
        select(AuditLog).where(AuditLog.action == "reset_password", AuditLog.target == f"user:{student.id}")
    ).scalar_one()
    assert rp_log.actor_email == admin_user.email

    # BR1: grant extra_roles=["admin"] to teacher
    bad_role = admin_client.post(
        f"/api/admin/users/{teacher_and_class.id}/roles",
        json={"extra_roles": ["teacher"]},  # same as primary -> 422
        headers=HDR,
    )
    assert bad_role.status_code == 422

    ok_role = admin_client.post(
        f"/api/admin/users/{teacher_and_class.id}/roles",
        json={"extra_roles": ["admin"]},
        headers=HDR,
    )
    assert ok_role.status_code == 200 and ok_role.json()["extra_roles"] == ["admin"]

    t_client = client_for(teacher_and_class.email)
    me = t_client.get("/api/me").json()
    assert me["role"] == "teacher" and me["extra_roles"] == ["admin"]
    # Teacher with extra_roles=["admin"] can access admin endpoint
    assert t_client.get("/api/admin/users").status_code == 200
    assert t_client.get("/api/admin/units").status_code == 200


# ------------------------------------------------------------------ C & E. Audio Retention, BR10 Self-Delete, Deadline Reminders


def test_audio_retention_and_br10_student_self_delete(
    student, other_teacher, db, student_client, tmp_path, monkeypatch
):
    from app.jobs import weekly_email
    from app.seed import ensure_demo_unit

    monkeypatch.setattr(storage, "UPLOAD_DIR", tmp_path / "speaking")
    monkeypatch.setattr(weekly_email, "OUT_DIR", tmp_path / "weekly")

    ensure_demo_unit(db)
    lesson = db.execute(select(Lesson).where(Lesson.code == "U1-L1")).scalar_one()

    # Upload speaking audio via API
    up = student_client.post(
        f"/api/speaking/{lesson.id}/upload",
        files={"file": ("voice.webm", b"fake-audio-bytes", "audio/webm")},
        headers=HDR,
    )
    assert up.status_code == 200
    sub_id = up.json()["submission_id"]

    state1 = student_client.get(f"/api/speaking/{lesson.id}").json()
    assert state1["last"]["has_audio"] is True

    # Other user cannot delete -> 403
    other_stu = User(email="stu2@test.vn", password_hash=hash_password(PASSWORD), full_name="Stu2", role="student")
    db.add(other_stu)
    db.commit()
    other_c = client_for(other_stu.email)
    assert other_c.delete(f"/api/speaking/submissions/{sub_id}/audio", headers=HDR).status_code == 403

    # Owner self-deletes (BR10)
    del_res = student_client.delete(f"/api/speaking/submissions/{sub_id}/audio", headers=HDR)
    assert del_res.status_code == 200
    state2 = student_client.get(f"/api/speaking/{lesson.id}").json()
    assert state2["last"]["has_audio"] is False

    del_log = db.execute(
        select(AuditLog).where(AuditLog.action == "audio_delete", AuditLog.target == f"submission:{sub_id}")
    ).scalar_one()
    assert del_log.actor_id == student.id

    # Second delete -> 422
    assert student_client.delete(f"/api/speaking/submissions/{sub_id}/audio", headers=HDR).status_code == 422

    # Upload a second attempt and backdate it > 150 days -> run_weekly() purges it
    up2 = student_client.post(
        f"/api/speaking/{lesson.id}/upload",
        files={"file": ("voice2.webm", b"old-audio", "audio/webm")},
        headers=HDR,
    )
    sub2_id = up2.json()["submission_id"]
    sub2 = db.get(Submission, sub2_id)
    sub2.submitted_at = datetime.utcnow() - timedelta(days=200)
    db.commit()

    weekly_res = weekly_email.run_weekly(send=False)
    assert weekly_res["purged_audio"] == 1
    assert {"week", "created", "skipped", "failed", "out_dir", "smtp"}.issubset(weekly_res.keys())
    db.expire_all()
    assert db.get(Submission, sub2_id).audio_path is None


def test_24h_deadline_reminders_idempotent(student, teacher_and_class, db):
    from app.jobs import weekly_email

    klass = db.execute(select(Class).where(Class.join_code == "TEST01")).scalar_one()
    now = datetime.utcnow()

    # Assignment due in 12h (should remind)
    due_soon = Assignment(
        class_id=klass.id,
        teacher_id=teacher_and_class.id,
        kind="practice",
        title="Bài tập sắp hết hạn",
        deadline=now + timedelta(hours=12),
    )
    # Assignment due in 72h (should NOT remind)
    due_later = Assignment(
        class_id=klass.id,
        teacher_id=teacher_and_class.id,
        kind="practice",
        title="Bài tập còn xa",
        deadline=now + timedelta(hours=72),
    )
    db.add_all([due_soon, due_later])
    db.commit()

    r1 = weekly_email.remind_deadlines(now=now)
    assert r1["checked"] == 1 and r1["reminded"] == 1

    # Idempotent second run
    r2 = weekly_email.remind_deadlines(now=now)
    assert r2["reminded"] == 0 and r2["skipped"] == 1

    notes = db.execute(select(Notification).where(Notification.user_id == student.id)).scalars().all()
    assert len(notes) == 1 and "Nhắc hạn nộp" in notes[0].title


# ------------------------------------------------------------------ D. F15 Admin Content CRUD + 409 FK Guards


def test_admin_content_crud_and_409_fk_guards(admin_client, student, teacher_and_class, db):
    # Create Unit
    u_res = admin_client.post(
        "/api/admin/units",
        json={"grade": 8, "code": "U9", "title": "Test Unit", "order_no": 9},
        headers=HDR,
    )
    assert u_res.status_code == 200
    unit_id = u_res.json()["unit"]["id"]

    # Update Unit
    assert admin_client.put(
        f"/api/admin/units/{unit_id}", json={"title": "Test Unit Updated"}, headers=HDR
    ).status_code == 200

    # Create Lesson
    ls_res = admin_client.post(
        "/api/admin/lessons",
        json={
            "unit_id": unit_id,
            "code": "U9-L1",
            "title": "Lesson One",
            "skill": "grammar",
            "content": {"summary": "Test summary"},
            "order_no": 1,
        },
        headers=HDR,
    )
    assert ls_res.status_code == 200
    lesson_id = ls_res.json()["lesson"]["id"]

    # PUT /admin/lessons/{lesson_id} (Table 3.9 contract)
    legacy_put = admin_client.put(
        f"/admin/lessons/{lesson_id}",
        json={"title": "Lesson One Via Admin PUT", "skill": "reading"},
        headers={"X-CSRF-Token": csrf_of(admin_client)},
    )
    assert legacy_put.status_code == 200
    assert legacy_put.json()["lesson"]["title"] == "Lesson One Via Admin PUT"

    # Question CRUD
    q1_res = admin_client.post(
        f"/api/admin/lessons/{lesson_id}/questions",
        json={
            "skill": "grammar",
            "prompt": "She ____ to school every day.",
            "options": ["go", "goes", "going", "gone"],
            "correct_key": "B",
            "explanation": "Hiện tại đơn ngôi thứ 3 số ít.",
        },
        headers=HDR,
    )
    assert q1_res.status_code == 200
    q1_id = q1_res.json()["question"]["id"]

    # Invalid options -> 422
    assert admin_client.post(
        f"/api/admin/lessons/{lesson_id}/questions",
        json={"skill": "grammar", "prompt": "Bad", "options": ["only two", ""], "correct_key": "A"},
        headers=HDR,
    ).status_code == 422

    # Update Question
    assert admin_client.put(
        f"/api/admin/questions/{q1_id}", json={"correct_key": "C"}, headers=HDR
    ).status_code == 200

    # 409 FK Guard: Question referenced by VideoProgress.checkpoint_question_id
    vp = VideoProgress(student_id=student.id, lesson_id=lesson_id, checkpoint_question_id=q1_id)
    db.add(vp)
    db.commit()
    assert admin_client.delete(f"/api/admin/questions/{q1_id}", headers=HDR).status_code == 409
    assert admin_client.delete(f"/api/admin/lessons/{lesson_id}", headers=HDR).status_code == 409
    assert admin_client.delete(f"/api/admin/units/{unit_id}", headers=HDR).status_code == 409
    db.delete(vp)
    db.commit()

    # 409 FK Guard: Assignment & Answer
    klass = db.execute(select(Class).where(Class.join_code == "TEST01")).scalar_one()
    asg = Assignment(class_id=klass.id, teacher_id=teacher_and_class.id, kind="practice", lesson_id=lesson_id, title="T")
    db.add(asg)
    db.flush()
    aq = AssignmentQuestion(assignment_id=asg.id, question_id=q1_id, order_no=1)
    sub = Submission(assignment_id=asg.id, student_id=student.id, attempt_no=1, status="graded", final_score=10.0)
    db.add_all([aq, sub])
    db.flush()
    ans = Answer(submission_id=sub.id, question_id=q1_id, choice="C", is_correct=True)
    db.add(ans)
    db.commit()

    assert admin_client.delete(f"/api/admin/questions/{q1_id}", headers=HDR).status_code == 409
    assert admin_client.delete(f"/api/admin/lessons/{lesson_id}", headers=HDR).status_code == 409

    # Remove FK refs -> clean delete succeeds
    db.delete(ans)
    db.delete(aq)
    db.delete(sub)
    db.delete(asg)
    db.commit()

    assert admin_client.delete(f"/api/admin/questions/{q1_id}", headers=HDR).status_code == 200
    assert admin_client.delete(f"/api/admin/lessons/{lesson_id}", headers=HDR).status_code == 200
    assert admin_client.delete(f"/api/admin/units/{unit_id}", headers=HDR).status_code == 200

    # Verify content audit logs
    actions = {
        r.action for r in db.execute(select(AuditLog)).scalars().all()
        if r.action.startswith("content_")
    }
    assert actions == {"content_create", "content_update", "content_delete"}


# ------------------------------------------------------------------ E. Badges & Dashboard/Report Integration


def test_badges_awarded_and_returned_in_dashboard_and_report(
    student, student_client, db
):
    from app.seed import ensure_demo_unit
    from app.services import learning as learning_svc

    ensure_demo_unit(db)
    unit = db.execute(select(Unit).where(Unit.grade == 8)).scalars().first()
    lessons = db.execute(select(Lesson).where(Lesson.unit_id == unit.id).order_by(Lesson.order_no)).scalars().all()

    # Complete 1st lesson -> first_lesson badge
    learning_svc.add_progress(db, student, lessons[0].id, seconds=120, completed=True)
    dash1 = student_client.get("/api/dashboard").json()
    earned1 = {b["code"] for b in dash1["badges"]["earned"]}
    assert "first_lesson" in earned1

    # Complete 5 lessons -> five_lessons badge
    for ls in lessons[1:5]:
        learning_svc.add_progress(db, student, ls.id, seconds=60, completed=True)

    # Submit practice with all correct answers -> high_score badge
    exam = student_client.get(f"/api/practice/{lessons[0].id}").json()
    qs = db.execute(select(Question).where(Question.lesson_id == lessons[0].id)).scalars().all()
    correct_map = {str(q.id): q.correct_key for q in qs}
    sub = student_client.post(
        f"/api/practice/{lessons[0].id}/submit", json={"answers": correct_map}, headers=HDR
    )
    assert sub.status_code == 200 and sub.json()["score"] == 10.0

    rep = student_client.get(f"/api/reports/student/{student.id}").json()
    earned_codes = {b["code"] for b in rep["badges"]["earned"]}
    assert {"first_lesson", "five_lessons", "high_score"}.issubset(earned_codes)

    # Idempotent: calling evaluate_badges again does not duplicate StudentBadge or Notification
    again = badges_svc.evaluate_badges(db, student)
    assert again == []


# ------------------------------------------------------------------ F. Schema / check_backend Route Parity


def test_openapi_covers_all_check_backend_required_routes():
    from app.main import app
    from scripts.check_backend import REQUIRED

    spec = app.openapi()
    have = {(m.upper(), path) for path, ops in spec.get("paths", {}).items() for m in ops}
    missing = [f"{m} {p}" for m, p in REQUIRED if (m, p) not in have]
    assert missing == [], f"Missing required routes in OpenAPI: {missing}"


def test_migrate_db_adds_users_extra_roles(tmp_path, monkeypatch):
    import scripts.migrate_db as mig

    db_file = tmp_path / "legacy.db"
    con = sqlite3.connect(db_file)
    con.execute(
        "CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR(255), password_hash VARCHAR(255), "
        "full_name VARCHAR(120), role VARCHAR(16), cefr_level VARCHAR(4), is_active BOOLEAN, "
        "created_at DATETIME, last_login_at DATETIME)"
    )
    con.execute("CREATE TABLE lessons (id INTEGER PRIMARY KEY, unit_id INTEGER, code VARCHAR(16), title VARCHAR(160), skill VARCHAR(16), content TEXT, audio_url VARCHAR(255), transcript TEXT, order_no INTEGER)")
    con.execute("CREATE TABLE video_progress (id INTEGER PRIMARY KEY, student_id INTEGER, lesson_id INTEGER, watched_seconds INTEGER, duration_seconds INTEGER, position INTEGER)")
    con.commit()
    con.close()

    test_engine = create_engine(f"sqlite:///{db_file}")
    monkeypatch.setattr(mig, "engine", test_engine)
    assert mig.main() == 0

    con = sqlite3.connect(db_file)
    cols = {r[1] for r in con.execute("PRAGMA table_info(users)").fetchall()}
    tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    con.close()
    assert "extra_roles" in cols
    assert tables == set(mig.Base.metadata.tables)


def test_admin_content_listing_and_validation_edges(admin_client, db):
    from app.seed import ensure_demo_unit

    ensure_demo_unit(db)
    tree = admin_client.get("/api/admin/units").json()
    assert tree["items"] and tree["items"][0]["lessons"]
    first_lesson = tree["items"][0]["lessons"][0]

    detail = admin_client.get(f"/api/admin/lessons/{first_lesson['id']}").json()
    assert detail["id"] == first_lesson["id"]
    assert admin_client.get("/api/admin/lessons/99999").status_code == 404

    qlist = admin_client.get(f"/api/admin/lessons/{first_lesson['id']}/questions").json()
    assert len(qlist["items"]) == first_lesson["question_count"]
    assert admin_client.get("/api/admin/lessons/99999/questions").status_code == 404

    # Unit validation & 404
    assert admin_client.post("/api/admin/units", json={"grade": 9, "code": "X", "title": "T"}, headers=HDR).status_code == 422
    assert admin_client.post("/api/admin/units", json={"grade": 8, "code": "", "title": ""}, headers=HDR).status_code == 422
    assert admin_client.put("/api/admin/units/99999", json={"title": "No"}, headers=HDR).status_code == 404
    assert admin_client.delete("/api/admin/units/99999", headers=HDR).status_code == 404

    # Lesson validation & 404
    uid = tree["items"][0]["id"]
    assert admin_client.post(
        "/api/admin/lessons",
        json={"unit_id": uid, "code": "L-BAD", "title": "Bad", "skill": "invalid"},
        headers=HDR,
    ).status_code == 422
    assert admin_client.post(
        "/api/admin/lessons",
        json={"unit_id": uid, "code": "L-JSON", "title": "Bad JSON", "skill": "vocab", "content": "{not-json"},
        headers=HDR,
    ).status_code == 422
    assert admin_client.put("/api/admin/lessons/99999", json={"title": "X"}, headers=HDR).status_code == 404
    assert admin_client.delete("/api/admin/lessons/99999", headers=HDR).status_code == 404

    # Question validation & 404
    assert admin_client.put("/api/admin/questions/99999", json={"prompt": "X"}, headers=HDR).status_code == 404
    assert admin_client.delete("/api/admin/questions/99999", headers=HDR).status_code == 404
    assert admin_client.post(
        f"/api/admin/lessons/{first_lesson['id']}/questions",
        json={"skill": "grammar", "prompt": "Q", "options": ["a", "b", "c", "d"], "correct_key": "Z"},
        headers=HDR,
    ).status_code == 422


def test_api_dashboard_all_roles_and_admin_misc_edges(
    admin_client, teacher_client, student, db, anon_client
):
    from app.models import ParentLink

    # Teacher & Admin dashboards
    t_dash = teacher_client.get("/api/dashboard").json()
    assert t_dash["role"] == "teacher" and "classes" in t_dash

    a_dash = admin_client.get("/api/dashboard").json()
    assert a_dash["role"] == "admin" and a_dash["users"] >= 1

    # Parent dashboard
    parent = User(email="ph.dash@test.vn", password_hash=hash_password(PASSWORD), full_name="PH Dash", role="parent")
    db.add(parent)
    db.flush()
    db.add(ParentLink(parent_id=parent.id, student_id=student.id, status="approved", approved_by=db.scalar(select(User.id).where(User.role == "teacher")), student_authorized_at=datetime.utcnow()))
    db.commit()
    p_c = client_for(parent.email)
    p_dash = p_c.get("/api/dashboard").json()
    assert p_dash["role"] == "parent" and len(p_dash["children"]) == 1

    # Admin misc endpoints
    assert admin_client.get("/api/admin/lessons").status_code == 200
    assert admin_client.post(
        "/api/admin/users",
        json={"email": "new.gv@test.vn", "full_name": "GV New", "role": "teacher", "password": PASSWORD},
        headers=HDR,
    ).status_code == 200
    assert admin_client.post(
        f"/api/admin/users/{student.id}/reset-password",
        json={"new_password": "123"},
        headers=HDR,
    ).status_code == 422
    assert admin_client.post(
        "/api/admin/users/99999/reset-password",
        json={"new_password": "ValidPass123"},
        headers=HDR,
    ).status_code == 404

    audit_all = admin_client.get("/api/admin/audit?action=reset_password").json()
    assert "items" in audit_all and "reset_password" in audit_all["actions"]


def test_api_auth_register_logout_and_learning_endpoints(teacher_and_class, anon_client, db):
    from app.seed import ensure_demo_unit

    ensure_demo_unit(db)
    assert anon_client.get("/api/version").json()["ok"] is True

    # Register student via JSON API
    reg = anon_client.post(
        "/api/auth/register",
        json={"email": "api.stu@test.vn", "password": PASSWORD, "password_confirmation": PASSWORD,
              "join_code": "TEST01", "full_name": "API Stu"},
        headers=HDR,
    )
    assert reg.status_code == 200 and reg.json()["role"] == "student"

    # Duplicate email -> 409 (BR1)
    dup = anon_client.post(
        "/api/auth/register",
        json={"email": "api.stu@test.vn", "password": PASSWORD, "password_confirmation": PASSWORD,
              "join_code": "TEST01", "full_name": "Dup"},
        headers=HDR,
    )
    assert dup.status_code == 409

    # Progress & assignments via API
    units = anon_client.get("/api/units").json()
    lesson_id = units["units"][0]["lessons"][0]["id"]
    prog = anon_client.post(
        f"/api/lessons/{lesson_id}/progress",
        json={"seconds": 45, "percent": 50},
        headers=HDR,
    )
    assert prog.status_code == 200 and prog.json()["percent"] == 50
    assert anon_client.get("/api/assignments").status_code == 200

    # Logout & parent register
    assert anon_client.post("/api/auth/logout", headers=HDR).status_code == 200
    assert anon_client.get("/api/me").status_code == 401

    reg_p = anon_client.post(
        "/api/auth/register-parent",
        json={"email": "api.par@test.vn", "password": PASSWORD, "password_confirmation": PASSWORD, "full_name": "API Par"},
        headers=HDR,
    )
    assert reg_p.status_code == 200 and reg_p.json()["role"] == "parent"


def test_gate2_regression_audio_403_before_404_and_br1_secondary_endpoints(
    student, teacher_and_class, other_teacher, admin_client, db, tmp_path, monkeypatch
):
    from app.seed import ensure_demo_unit

    monkeypatch.setattr(storage, "UPLOAD_DIR", tmp_path / "speaking")
    ensure_demo_unit(db)
    lesson = db.execute(select(Lesson).where(Lesson.code == "U1-L1")).scalar_one()

    stu_c = client_for(student.email)
    t_c = client_for(teacher_and_class.email)
    other_t_c = client_for(other_teacher.email)
    other_stu = User(email="other.g2@test.vn", password_hash=hash_password(PASSWORD), full_name="Other", role="student")
    db.add(other_stu)
    db.commit()
    other_stu_c = client_for(other_stu.email)

    up = stu_c.post(
        f"/api/speaking/{lesson.id}/upload",
        files={"file": ("voice.webm", b"fake-audio", "audio/webm")},
        headers=HDR,
    )
    assert up.status_code == 200
    sub_id = up.json()["submission_id"]

    # Student self-deletes audio
    assert stu_c.delete(f"/api/speaking/submissions/{sub_id}/audio", headers=HDR).status_code == 200

    # Unauthorized callers MUST STILL get 403 (never 404 existence leak) after self-delete
    for c in (admin_client, other_stu_c, other_t_c):
        assert c.get(f"/audio/{sub_id}", follow_redirects=False).status_code == 403
        assert c.get(f"/api/submissions/{sub_id}/audio").status_code == 403

    # Authorized callers get 404 after self-delete
    assert stu_c.get(f"/audio/{sub_id}", follow_redirects=False).status_code == 404
    assert t_c.get(f"/audio/{sub_id}", follow_redirects=False).status_code == 404
    assert stu_c.get(f"/api/submissions/{sub_id}/audio").status_code == 404
    assert t_c.get(f"/api/submissions/{sub_id}/audio").status_code == 404

    # BR1 extra_roles on /reports/student/{id}, /audio/{id}, and video can_view
    assert admin_client.post(
        f"/api/admin/users/{other_stu.id}/roles",
        json={"extra_roles": ["admin"]},
        headers=HDR,
    ).status_code == 200
    assert other_stu_c.get(f"/reports/student/{student.id}").status_code == 200
    assert other_stu_c.get(f"/api/lessons/{lesson.id}/video").status_code == 200

    # Extra teacher role on a student who owns a class grants /audio/{id} access
    # (for a class owned by teacher_and_class, grant extra_roles=["teacher"] doesn't own TEST01,
    #  while teacher_and_class with primary role changed to parent + extra_roles=["teacher"] still owns TEST01)
    teacher_and_class.role = "parent"
    teacher_and_class.extra_roles = "teacher"
    db.commit()
    assert t_c.get(f"/audio/{sub_id}", follow_redirects=False).status_code == 404
    assert t_c.get(f"/api/lessons/{lesson.id}/video").status_code == 200


def test_gate2_regression_reopened_placement_cannot_grade_and_non_int_order_no_422(
    student, teacher_and_class, admin_client, student_client, teacher_client, db
):
    qs = placement_svc.placement_questions(db)
    answers = {str(q.id): q.correct_key for q in qs}
    sub_id = student_client.post(
        "/api/placement/submit",
        json={"answers": answers, "essay": "My hometown is peaceful and green."},
        headers=HDR,
    ).json()["submission_id"]

    # Detail includes klass info
    detail = teacher_client.get(f"/api/teacher/placement/{sub_id}").json()
    assert detail["klass"]["name"] == "Lớp Test" and detail["klass"]["grade"] == 8

    # Reopen for retake -> status == "reopened"
    assert teacher_client.post(
        f"/api/teacher/placement/{sub_id}/reopen",
        json={"reason": "Học sinh mất kết nối khi đang làm bài.", "mode": "retake"},
        headers=HDR,
    ).status_code == 200

    # Attempting to grade a "reopened" submission must be rejected with 422
    bad_grade = teacher_client.post(
        f"/api/teacher/placement/{sub_id}/grade",
        json={"task": 2.0, "grammar": 2.0, "vocab": 2.0, "coherence": 2.0, "level_override": 0, "comment": "OK"},
        headers=HDR,
    )
    assert bad_grade.status_code == 422

    # Non-integer order_no in Admin Content CRUD -> 422 (never 500)
    u_id = admin_client.post(
        "/api/admin/units", json={"grade": 8, "code": "U88", "title": "Order Test", "order_no": 88}, headers=HDR
    ).json()["unit"]["id"]
    assert admin_client.put(
        f"/api/admin/units/{u_id}", json={"order_no": "abc"}, headers=HDR
    ).status_code == 422
    assert admin_client.post(
        "/api/admin/lessons",
        json={"unit_id": u_id, "code": "U88-L1", "title": "L1", "skill": "vocab", "order_no": "xyz"},
        headers=HDR,
    ).status_code == 422
    ls_id = admin_client.post(
        "/api/admin/lessons",
        json={"unit_id": u_id, "code": "U88-L1", "title": "L1", "skill": "vocab", "order_no": 1},
        headers=HDR,
    ).json()["lesson"]["id"]
    assert admin_client.put(
        f"/api/admin/lessons/{ls_id}", json={"order_no": ""}, headers=HDR
    ).status_code == 422
    assert admin_client.post(
        f"/api/admin/lessons/{ls_id}/questions",
        json={"skill": "vocab", "prompt": "Q?", "options": ["a", "b", "c", "d"], "correct_key": "A", "order_no": "bad"},
        headers=HDR,
    ).status_code == 422
    q_id = admin_client.post(
        f"/api/admin/lessons/{ls_id}/questions",
        json={"skill": "vocab", "prompt": "Q?", "options": ["a", "b", "c", "d"], "correct_key": "A"},
        headers=HDR,
    ).json()["question"]["id"]
    assert admin_client.put(
        f"/api/admin/questions/{q_id}", json={"order_no": "nope"}, headers=HDR
    ).status_code == 422
