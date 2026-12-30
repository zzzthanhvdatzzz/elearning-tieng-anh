"""Black-box acceptance tests (E2E via TestClient & service boundaries) for R1/M1+M2."""
from __future__ import annotations

from datetime import datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.models import (
    Assignment,
    AuditLog,
    Class,
    Enrollment,
    Lesson,
    Notification,
    Question,
    RubricScore,
    Submission,
    User,
)
from app.services import storage
from app.services.security import hash_password
from tests.conftest import PASSWORD, client_for, csrf_of

HDR = {"X-Requested-With": "fetch"}


def _api_login(client: TestClient, email: str, password: str = PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password}, headers=HDR)


def _create_admin(db, email: str = "admin.e2e@test.vn") -> User:
    admin = User(
        email=email,
        password_hash=hash_password(PASSWORD),
        full_name="Admin E2E",
        role="admin",
    )
    db.add(admin)
    db.commit()
    return admin


# ------------------------------------------------------------------ 1. Placement S3 + BR4 Reopen


def test_acceptance_placement_s3_and_br4_reopen(teacher_and_class, teacher_client, db):
    stu_client = TestClient(app)
    reg = stu_client.post(
        "/api/auth/register",
        json={
            "email": "e2e.placement@test.vn",
            "password": PASSWORD,
            "password_confirmation": PASSWORD,
            "join_code": "TEST01",
            "full_name": "E2E Student",
        },
        headers=HDR,
    )
    assert reg.status_code == 200
    assert reg.json()["role"] == "student"

    get_p = stu_client.get("/api/placement")
    assert get_p.status_code == 200
    body = get_p.json()
    assert body["submitted"] is False
    assert body["total_questions"] == 25
    assert [g["key"] for g in body["groups"]] == ["grammar", "reading", "listening"]
    assert "correct_key" not in get_p.text
    assert "explanation" not in get_p.text

    q_ids = [q["id"] for g in body["groups"] for q in g["questions"]]
    assert len(q_ids) == 25
    answers = {str(qid): "A" for qid in q_ids}

    sub1 = stu_client.post(
        "/api/placement/submit",
        json={"answers": answers, "essay": "I enjoy learning English with my classmates every afternoon."},
        headers=HDR,
    )
    assert sub1.status_code == 200
    sub1_id = sub1.json()["submission_id"]
    assert sub1.json()["result"]["submission"]["attempt_no"] == 1
    assert sub1.json()["result"]["submission"]["status"] == "awaiting_teacher"

    dup = stu_client.post(
        "/api/placement/submit",
        json={"answers": answers, "essay": "Duplicate attempt"},
        headers=HDR,
    )
    assert dup.status_code == 409

    queue = teacher_client.get("/api/teacher/placement")
    assert queue.status_code == 200
    assert any(item["id"] == sub1_id for item in queue.json()["items"])

    grade1 = teacher_client.post(
        f"/api/teacher/placement/{sub1_id}/grade",
        json={
            "task": 2.0,
            "grammar": 2.0,
            "vocab": 1.5,
            "coherence": 2.0,
            "level_override": 0,
            "comment": "Bài viết rõ ý, đủ độ dài tối thiểu.",
        },
        headers=HDR,
    )
    assert grade1.status_code == 200
    assert grade1.json()["ok"] is True
    assert grade1.json()["cefr"] in {"A1", "A2", "B1", "B2"}

    bad_reopen = teacher_client.post(
        f"/api/teacher/placement/{sub1_id}/reopen",
        json={"reason": "too short", "mode": "retake"},
        headers=HDR,
    )
    assert bad_reopen.status_code == 422

    reason_text = "Âm thanh bị gián đoạn khi làm phần nghe."
    ok_reopen = teacher_client.post(
        f"/api/teacher/placement/{sub1_id}/reopen",
        json={"reason": reason_text, "mode": "retake"},
        headers=HDR,
    )
    assert ok_reopen.status_code == 200

    reopened_view = stu_client.get("/api/placement")
    assert reopened_view.status_code == 200
    re_json = reopened_view.json()
    assert re_json["submitted"] is False
    assert reason_text in (re_json["reopened_reason"] or "")

    sub2 = stu_client.post(
        "/api/placement/submit",
        json={"answers": answers, "essay": "Second attempt essay after audio issue was resolved."},
        headers=HDR,
    )
    assert sub2.status_code == 200
    sub2_id = sub2.json()["submission_id"]
    assert sub2.json()["result"]["submission"]["attempt_no"] == 2

    grade2 = teacher_client.post(
        f"/api/teacher/placement/{sub2_id}/grade",
        json={
            "task": 2.5,
            "grammar": 2.0,
            "vocab": 2.0,
            "coherence": 2.0,
            "level_override": 0,
            "comment": "Tiến bộ rõ rệt ở lần làm lại.",
        },
        headers=HDR,
    )
    assert grade2.status_code == 200

    reopen_regrade = teacher_client.post(
        f"/api/teacher/placement/{sub2_id}/reopen",
        json={"reason": "Rà soát lại điểm viết cho chuẩn xác.", "mode": "regrade"},
        headers=HDR,
    )
    assert reopen_regrade.status_code == 200

    regrade2 = teacher_client.post(
        f"/api/teacher/placement/{sub2_id}/grade",
        json={
            "task": 2.0,
            "grammar": 2.0,
            "vocab": 2.0,
            "coherence": 2.0,
            "level_override": 0,
            "comment": "Cập nhật điểm sau rà soát.",
        },
        headers=HDR,
    )
    assert regrade2.status_code == 200
    rubric_rows = db.execute(select(RubricScore).where(RubricScore.submission_id == sub2_id)).scalars().all()
    assert len(rubric_rows) == 4


# ------------------------------------------------------------------ 2. Admin Users & Audit Actor


def test_acceptance_admin_users_and_audit_actor(student, db):
    admin = _create_admin(db)
    admin_client = client_for(admin.email)

    stu_api = TestClient(app)
    assert _api_login(stu_api, student.email).status_code == 200
    assert stu_api.get("/api/me").status_code == 200

    users_res = admin_client.get("/api/admin/users")
    assert users_res.status_code == 200
    stu_item = next(u for u in users_res.json()["items"] if u["id"] == student.id)
    assert stu_item["last_login_at"] is not None
    assert stu_item["extra_roles"] == []

    tog = admin_client.post(f"/api/admin/users/{student.id}/toggle", headers=HDR)
    assert tog.status_code == 200
    assert tog.json()["active"] is False
    assert stu_api.get("/api/me").status_code == 401

    lock_log = db.execute(
        select(AuditLog)
        .where(AuditLog.action == "user_lock", AuditLog.target == f"user:{student.id}")
        .order_by(AuditLog.id.desc())
    ).scalars().first()
    assert lock_log is not None
    assert lock_log.actor_id == admin.id
    assert lock_log.actor_id != student.id

    unlock = admin_client.post(f"/api/admin/users/{student.id}/toggle", headers=HDR)
    assert unlock.status_code == 200
    assert unlock.json()["active"] is True

    new_pw = "BrandNewPass123"
    rp = admin_client.post(
        f"/api/admin/users/{student.id}/reset-password",
        json={"new_password": new_pw},
        headers=HDR,
    )
    assert rp.status_code == 200

    assert _api_login(TestClient(app), student.email, PASSWORD).status_code == 401
    assert _api_login(TestClient(app), student.email, new_pw).status_code == 200

    rp_log = db.execute(
        select(AuditLog)
        .where(AuditLog.action == "reset_password", AuditLog.target == f"user:{student.id}")
        .order_by(AuditLog.id.desc())
    ).scalars().first()
    assert rp_log is not None
    assert rp_log.actor_id == admin.id
    assert rp_log.actor_id != student.id


# ------------------------------------------------------------------ 3. BR1 Multi-Role


def test_acceptance_br1_multi_role_and_duplicate_email(student, teacher_and_class, db):
    admin = _create_admin(db, email="admin.br1@test.vn")
    admin_client = client_for(admin.email)

    res = admin_client.post(
        f"/api/admin/users/{student.id}/roles",
        json={"extra_roles": ["teacher"]},
        headers=HDR,
    )
    assert res.status_code == 200
    assert res.json()["extra_roles"] == ["teacher"]

    stu_client = TestClient(app)
    assert _api_login(stu_client, student.email).status_code == 200
    me = stu_client.get("/api/me").json()
    assert me["role"] == "student"
    assert me["extra_roles"] == ["teacher"]

    assert stu_client.get("/api/units").status_code == 200
    assert stu_client.get("/api/assignments").status_code == 200
    assert stu_client.get("/api/teacher/placement").status_code == 200
    create_cls = stu_client.post(
        "/api/teacher/classes",
        json={"name": "Lớp kiêm nhiệm", "grade": 8},
        headers=HDR,
    )
    assert create_cls.status_code == 200

    dup_reg = TestClient(app).post(
        "/api/auth/register",
        json={
            "email": student.email,
            "password": PASSWORD,
            "password_confirmation": PASSWORD,
            "join_code": "TEST01",
            "full_name": "Duplicate",
        },
        headers=HDR,
    )
    assert dup_reg.status_code == 409


# ------------------------------------------------------------------ 4. Speaking Upload & BR10 Self-Delete


def test_acceptance_speaking_upload_access_and_br10_self_delete(
    student, teacher_and_class, other_teacher, db, tmp_path, monkeypatch
):
    from app.seed import ensure_demo_unit

    monkeypatch.setattr(storage, "BASE_DIR", tmp_path)
    monkeypatch.setattr(storage, "UPLOAD_DIR", tmp_path / "data" / "uploads" / "speaking")

    ensure_demo_unit(db)
    lesson = db.execute(select(Lesson).where(Lesson.code == "U1-L4")).scalar_one()

    stu_client = client_for(student.email)
    t_client = client_for(teacher_and_class.email)
    other_t_client = client_for(other_teacher.email)

    admin = _create_admin(db, email="admin.spk@test.vn")
    admin_client = client_for(admin.email)

    other_student = User(
        email="other.spk@test.vn",
        password_hash=hash_password(PASSWORD),
        full_name="Other Student",
        role="student",
    )
    db.add(other_student)
    db.flush()
    klass = db.execute(select(Class).where(Class.join_code == "TEST01")).scalar_one()
    db.add(Enrollment(class_id=klass.id, student_id=other_student.id))
    db.commit()
    other_stu_client = client_for(other_student.email)

    oversized = b"a" * (10 * 1024 * 1024 + 1)
    r_big = stu_client.post(
        f"/api/speaking/{lesson.id}/upload",
        files={"file": ("big.webm", oversized, "audio/webm")},
        headers=HDR,
    )
    assert r_big.status_code == 422

    for bad_name in ("malware.exe", "notes.txt"):
        r_ext = stu_client.post(
            f"/api/speaking/{lesson.id}/upload",
            files={"file": (bad_name, b"fake-payload", "application/octet-stream")},
            headers=HDR,
        )
        assert r_ext.status_code == 422

    up_webm = stu_client.post(
        f"/api/speaking/{lesson.id}/upload",
        files={"file": ("take1.webm", b"\x1aE\xdf\xa3webm-audio", "audio/webm")},
        headers=HDR,
    )
    assert up_webm.status_code == 200
    sub_id = up_webm.json()["submission_id"]

    up_mp3 = stu_client.post(
        f"/api/speaking/{lesson.id}/upload",
        files={"file": ("take2.mp3", b"ID3mp3-audio", "audio/mpeg")},
        headers=HDR,
    )
    assert up_mp3.status_code == 200
    sub2_id = up_mp3.json()["submission_id"]

    up_wav = other_stu_client.post(
        f"/api/speaking/{lesson.id}/upload",
        files={"file": ("take1.wav", b"RIFFwav-audio", "audio/wav")},
        headers=HDR,
    )
    assert up_wav.status_code == 200

    assert stu_client.get(f"/audio/{sub_id}").status_code == 200
    assert t_client.get(f"/audio/{sub_id}").status_code == 200
    assert admin_client.get(f"/audio/{sub_id}").status_code == 403
    assert other_stu_client.get(f"/audio/{sub_id}").status_code == 403
    assert other_t_client.get(f"/audio/{sub_id}").status_code == 403

    stored_files = list((tmp_path / "data" / "uploads" / "speaking" / str(student.id)).glob("*"))
    assert len(stored_files) == 2

    del_res = stu_client.delete(f"/api/speaking/submissions/{sub2_id}/audio", headers=HDR)
    assert del_res.status_code == 200

    remaining_files = list((tmp_path / "data" / "uploads" / "speaking" / str(student.id)).glob("*"))
    assert len(remaining_files) == 1

    state = stu_client.get(f"/api/speaking/{lesson.id}").json()
    assert state["last"]["id"] == sub2_id
    assert state["last"]["has_audio"] is False

    assert stu_client.get(f"/audio/{sub2_id}").status_code == 404

    del_log = db.execute(
        select(AuditLog).where(AuditLog.action == "audio_delete", AuditLog.target == f"submission:{sub2_id}")
    ).scalar_one()
    assert del_log.actor_id == student.id


# ------------------------------------------------------------------ 5. F15 Admin Content CRUD & FK Guards


def test_acceptance_admin_content_crud_and_fk_guards(student, teacher_and_class, db):
    admin = _create_admin(db, email="admin.crud@test.vn")
    admin_client = client_for(admin.email)
    stu_client = client_for(student.email)

    u_res = admin_client.post(
        "/api/admin/units",
        json={"grade": 8, "code": "E2E-U1", "title": "Acceptance Unit", "order_no": 99},
        headers=HDR,
    )
    assert u_res.status_code == 200
    unit_id = u_res.json()["unit"]["id"]

    assert admin_client.put(
        f"/api/admin/units/{unit_id}",
        json={"title": "Acceptance Unit Updated"},
        headers=HDR,
    ).status_code == 200

    ls_res = admin_client.post(
        "/api/admin/lessons",
        json={
            "unit_id": unit_id,
            "code": "E2E-L1",
            "title": "Acceptance Lesson",
            "skill": "grammar",
            "content": {"summary": "Grammar practice"},
            "order_no": 1,
        },
        headers=HDR,
    )
    assert ls_res.status_code == 200
    lesson_id = ls_res.json()["lesson"]["id"]

    assert admin_client.put(
        f"/api/admin/lessons/{lesson_id}",
        json={"title": "Acceptance Lesson API"},
        headers=HDR,
    ).status_code == 200

    legacy_put = admin_client.put(
        f"/admin/lessons/{lesson_id}",
        json={"title": "Acceptance Lesson Legacy PUT", "skill": "grammar"},
        headers={"X-CSRF-Token": csrf_of(admin_client)},
    )
    assert legacy_put.status_code == 200
    assert legacy_put.json()["lesson"]["title"] == "Acceptance Lesson Legacy PUT"

    q_res = admin_client.post(
        f"/api/admin/lessons/{lesson_id}/questions",
        json={
            "skill": "grammar",
            "prompt": "They ____ English every morning.",
            "options": ["study", "studies", "studying", "studied"],
            "correct_key": "A",
            "explanation": "Chủ ngữ số nhiều dùng động từ nguyên mẫu.",
        },
        headers=HDR,
    )
    assert q_res.status_code == 200
    q_id = q_res.json()["question"]["id"]

    assert admin_client.put(
        f"/api/admin/questions/{q_id}",
        json={"explanation": "Chủ ngữ They đi với động từ nguyên mẫu."},
        headers=HDR,
    ).status_code == 200

    sub_res = stu_client.post(
        f"/api/practice/{lesson_id}/submit",
        json={"answers": {str(q_id): "A"}},
        headers=HDR,
    )
    assert sub_res.status_code == 200

    assert admin_client.delete(f"/api/admin/questions/{q_id}", headers=HDR).status_code == 409
    assert admin_client.delete(f"/api/admin/lessons/{lesson_id}", headers=HDR).status_code == 409
    assert admin_client.delete(f"/api/admin/units/{unit_id}", headers=HDR).status_code == 409

    u2_id = admin_client.post(
        "/api/admin/units",
        json={"grade": 8, "code": "E2E-U2", "title": "Clean Delete Unit", "order_no": 100},
        headers=HDR,
    ).json()["unit"]["id"]
    l2_id = admin_client.post(
        "/api/admin/lessons",
        json={"unit_id": u2_id, "code": "E2E-L2", "title": "Temp Lesson", "skill": "vocab", "order_no": 1},
        headers=HDR,
    ).json()["lesson"]["id"]
    q2_id = admin_client.post(
        f"/api/admin/lessons/{l2_id}/questions",
        json={
            "skill": "vocab",
            "prompt": "Pick A",
            "options": ["one", "two", "three", "four"],
            "correct_key": "A",
        },
        headers=HDR,
    ).json()["question"]["id"]

    assert admin_client.delete(f"/api/admin/questions/{q2_id}", headers=HDR).status_code == 200
    assert admin_client.delete(f"/api/admin/lessons/{l2_id}", headers=HDR).status_code == 200
    assert admin_client.delete(f"/api/admin/units/{u2_id}", headers=HDR).status_code == 200


# ------------------------------------------------------------------ 6. Badges & 24h Deadline Reminder


def test_acceptance_badges_and_24h_deadline_reminder(student, teacher_and_class, teacher_client, db):
    from app.jobs import weekly_email
    from app.seed import ensure_demo_unit

    ensure_demo_unit(db)
    stu_client = client_for(student.email)

    units = stu_client.get("/api/units").json()["units"]
    lessons = [ls for u in units for ls in u["lessons"]]
    assert len(lessons) >= 5

    assert stu_client.post(
        f"/api/lessons/{lessons[0]['id']}/progress",
        json={"seconds": 60, "completed": True},
        headers=HDR,
    ).status_code == 200

    dash1 = stu_client.get("/api/dashboard").json()
    assert "first_lesson" in {b["code"] for b in dash1["badges"]["earned"]}

    for ls in lessons[1:5]:
        assert stu_client.post(
            f"/api/lessons/{ls['id']}/progress",
            json={"seconds": 60, "completed": True},
            headers=HDR,
        ).status_code == 200

    qs = db.execute(select(Question).where(Question.lesson_id == lessons[0]["id"])).scalars().all()
    assert qs
    practice_sub = stu_client.post(
        f"/api/practice/{lessons[0]['id']}/submit",
        json={"answers": {str(q.id): q.correct_key for q in qs}},
        headers=HDR,
    )
    assert practice_sub.status_code == 200
    assert practice_sub.json()["score"] >= 8.0

    p_qs = stu_client.get("/api/placement").json()["groups"]
    p_answers = {str(q["id"]): "A" for g in p_qs for q in g["questions"]}
    p_sub_id = stu_client.post(
        "/api/placement/submit",
        json={"answers": p_answers, "essay": "Placement essay for badge check."},
        headers=HDR,
    ).json()["submission_id"]
    assert teacher_client.post(
        f"/api/teacher/placement/{p_sub_id}/grade",
        json={"task": 2.0, "grammar": 2.0, "vocab": 2.0, "coherence": 2.0, "level_override": 0, "comment": "Good"},
        headers=HDR,
    ).status_code == 200

    dash_final = stu_client.get("/api/dashboard").json()
    report_final = stu_client.get(f"/api/reports/student/{student.id}").json()
    expected_badges = {"first_lesson", "five_lessons", "high_score", "placement_done"}
    assert expected_badges.issubset({b["code"] for b in dash_final["badges"]["earned"]})
    assert expected_badges.issubset({b["code"] for b in report_final["badges"]["earned"]})

    klass = db.execute(select(Class).where(Class.join_code == "TEST01")).scalar_one()
    submitted_stu = User(
        email="submitted.rem@test.vn",
        password_hash=hash_password(PASSWORD),
        full_name="Already Submitted",
        role="student",
    )
    db.add(submitted_stu)
    db.flush()
    db.add(Enrollment(class_id=klass.id, student_id=submitted_stu.id, status="active"))

    now = datetime.utcnow()
    asg_soon = Assignment(
        class_id=klass.id,
        teacher_id=teacher_and_class.id,
        kind="practice",
        lesson_id=lessons[1]["id"],
        title="Deadline < 24h",
        deadline=now + timedelta(hours=6),
    )
    asg_far = Assignment(
        class_id=klass.id,
        teacher_id=teacher_and_class.id,
        kind="practice",
        lesson_id=lessons[2]["id"],
        title="Deadline > 24h",
        deadline=now + timedelta(hours=48),
    )
    db.add_all([asg_soon, asg_far])
    db.commit()

    db.add(Submission(assignment_id=asg_soon.id, student_id=submitted_stu.id, attempt_no=1, status="graded", final_score=9.0))
    db.commit()

    run1 = weekly_email.remind_deadlines(now=now)
    assert run1["checked"] == 1
    assert run1["reminded"] == 1

    run2 = weekly_email.remind_deadlines(now=now)
    assert run2["reminded"] == 0
    assert run2["skipped"] == 1

    stu_reminders = db.execute(
        select(Notification).where(Notification.user_id == student.id, Notification.title.like("Nhắc hạn nộp%"))
    ).scalars().all()
    sub_stu_reminders = db.execute(
        select(Notification).where(Notification.user_id == submitted_stu.id, Notification.title.like("Nhắc hạn nộp%"))
    ).scalars().all()
    assert len(stu_reminders) == 1
    assert len(sub_stu_reminders) == 0
