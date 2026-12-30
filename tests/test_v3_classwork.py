"""Kiểm thử hồi quy SAUAUDIT-V3 — xác nhận toàn bộ 10 ca nghiệp vụ (Ca 01–Ca 10)
và quy trình quản lý bài giao mới hoạt động đúng như mong đợi.
"""
import csv
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from app.jobs.weekly_email import build_body
from app.models import Assignment, Lesson, User
from app.seed import ensure_demo_unit
from app.services import admin_content, classes, learning, notify, placement, report, storage
from app.services.assignments import VIETNAM_TIME
from tests.conftest import client_for

H = {"X-Requested-With": "fetch"}


@pytest.fixture
def lesson(db):
    ensure_demo_unit(db)
    return db.scalar(select(Lesson).where(Lesson.code == "U1-L1"))


@pytest.fixture
def group(db, student):
    return placement.active_class(db, student.id)


def _publish(client, group, lesson, kind="practice", policy="best", max_attempts=2, **extra):
    payload = dict(title="Bài tuần 1", kind=kind, policy=policy, max_attempts=max_attempts,
                   lesson_id=lesson.id, **extra)
    if kind == "practice" and "question_ids" not in payload:
        payload["question_ids"] = [lesson.questions[0].id]
    r = client.post(f"/api/teacher/classes/{group.id}/assignments", headers=H, json=payload)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _answer(client, lesson, aid, choice, request_id=None):
    body = {"answers": {str(lesson.questions[0].id): choice}}
    if request_id:
        body["request_id"] = request_id
    r = client.post(f"/api/practice/{lesson.id}/submit?assignment_id={aid}", headers=H, json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_ca01_self_practice_never_creates_class_tasks(db, group, student, student_client, teacher_client, lesson):
    peer = User(email="peer-v3@example.invalid", password_hash=student.password_hash, role="student")
    db.add(peer)
    db.commit()
    assert classes.add_student_by_email(db, group, peer.email)[1] is None
    with client_for(peer.email) as second:
        assert second.get("/api/dashboard").json()["todo_count"] == 0
        for kind in ("practice", "writing", "speaking"):
            r = student_client.get(f"/api/{kind}/{lesson.id}")
            assert r.status_code == 200
            assert r.json()["is_self"] is True
        assert second.get("/api/dashboard").json()["todo_count"] == 0
        assert teacher_client.get(f"/api/teacher/classes/{group.id}").json()["assignments"] == []


def test_ca02_self_practice_never_consumes_official_attempt(group, student_client, teacher_client, lesson):
    aid = _publish(teacher_client, group, lesson)
    entry = student_client.get(f"/api/practice/{lesson.id}").json()
    assert entry["is_self"] is True
    assert entry["assignment_id"] != aid
    # Nộp tự luyện không làm mất lượt bài chính thức
    r = student_client.post(f"/api/practice/{lesson.id}/submit", headers=H,
                            json={"answers": {str(lesson.questions[0].id): lesson.questions[0].correct_key}})
    assert r.status_code == 200
    assert student_client.get("/api/assignments").json()["items"][0]["attempts_used"] == 0


def test_ca03_empty_class_blocked_and_late_enrollee_needs_explicit_catchup(
    db, student, teacher_and_class, student_client, teacher_client, lesson,
):
    empty = classes.create_class(db, teacher_and_class, "8C", 8)
    # Giao vào lớp trống phải bị từ chối (422)
    r = teacher_client.post(f"/api/teacher/classes/{empty.id}/assignments", headers=H,
                            json={"title": "Lớp trống", "lesson_id": lesson.id, "max_attempts": 2})
    assert r.status_code == 422

    # Tạo bài cho lớp có peer trước, đặt quá hạn, rồi thêm student vào sau -> student KHÔNG dính bài quá hạn cũ
    peer = User(email="early-v3@example.invalid", password_hash=student.password_hash, role="student")
    db.add(peer)
    db.commit()
    assert classes.add_student_by_email(db, empty, peer.email)[1] is None
    aid = _publish(teacher_client, empty, lesson)
    db.get(Assignment, aid).deadline = datetime.utcnow() - timedelta(days=5)
    db.commit()

    assert classes.remove_student(db, placement.active_class(db, student.id), student.id)
    assert classes.add_student_by_email(db, empty, student.email)[1] is None
    assert student_client.get("/api/assignments").json()["items"] == []

    # Giáo viên giao bù tường minh kèm hạn mới -> lúc này học sinh mới nhận bài và thông báo
    future = (datetime.now(VIETNAM_TIME) + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
    added = teacher_client.post(
        f"/api/teacher/classes/{empty.id}/assignments/{aid}/recipients", headers=H,
        json={"student_ids": [student.id], "deadline": future},
    )
    assert added.status_code == 200 and added.json()["added"] == 1
    items = student_client.get("/api/assignments").json()["items"]
    assert len(items) == 1 and items[0]["id"] == aid and items[0]["overdue"] is False
    assert any("giao bù" in n.title.lower() for n in notify.recent(db, student.id))


def test_ca04_frozen_snapshot_protects_published_exam_from_bank_edits(
    db, group, student_client, teacher_client, lesson,
):
    aid = _publish(teacher_client, group, lesson)
    q = lesson.questions[0]
    orig_key = q.correct_key
    exam = student_client.get(f"/api/practice/{lesson.id}?assignment_id={aid}").json()
    assert exam["questions"][0]["id"] == q.id
    # Quản trị đổi đáp án trong ngân hàng sau khi đề đã phát hành
    assert admin_content.update_question(db, q.id, {"correct_key": "B" if orig_key == "A" else "A"})[1] == 200
    # Học sinh nộp theo đúng đáp án của đề đã phát hành vẫn được 10/10
    res = _answer(student_client, lesson, aid, orig_key)
    assert res["score"] == 10.0 and res["official_score"] == 10.0


def test_ca05_awaiting_writing_not_due_and_not_marked_overdue(
    db, group, student_client, teacher_client, lesson,
):
    aid = _publish(teacher_client, group, lesson, kind="writing")
    r = student_client.post(f"/api/writing/{lesson.id}/submit?assignment_id={aid}", headers=H,
                            json={"text": "word " * 45, "request_id": "req-write-1"})
    assert r.status_code == 200 and r.json()["status"] == "awaiting_teacher"
    dash = student_client.get("/api/dashboard").json()
    assert dash["recent"][0]["status"] == "awaiting_teacher"
    assert dash["todo"] == [] and dash["todo_count"] == 0
    # Dù sau đó qua hạn nộp, bài đã nộp đúng giờ (trước deadline) vẫn KHÔNG bị gắn overdue
    from app.models import Submission
    sub = db.get(Submission, r.json()["submission_id"])
    sub.submitted_at = datetime.utcnow() - timedelta(hours=4)
    db.get(Assignment, aid).deadline = datetime.utcnow() - timedelta(hours=2)
    db.commit()
    item = student_client.get("/api/assignments").json()["items"][0]
    assert item["state"] == "awaiting_grade" and item["overdue"] is False and item["on_time"] is True


def test_ca06_unified_official_score_and_assignment_vs_attempt_counts(
    db, group, student, student_client, teacher_client, lesson,
):
    # Policy = best: lượt 1 = 10, lượt 2 = 0 -> mọi nơi đều báo 1 bài, 2 lượt, điểm chính thức = 10
    aid = _publish(teacher_client, group, lesson, policy="best", max_attempts=2)
    key = lesson.questions[0].correct_key
    wrong = "B" if key == "A" else "A"
    assert _answer(student_client, lesson, aid, key)["score"] == 10
    assert _answer(student_client, lesson, aid, wrong)["score"] == 0

    asg_item = student_client.get("/api/assignments").json()["items"][0]
    assert asg_item["official_score"] == 10 and asg_item["best"] == 10 and asg_item["latest_score"] == 0
    res_item = student_client.get(f"/api/assignments/{aid}/result").json()
    assert res_item["official_score"] == 10 and res_item["score"] == 10 and res_item["attempt_score"] == 0

    row = report.class_report(db, group)["rows"][0]
    assert (row["submitted_assignments"], row["attempts"], row["avg"]) == (1, 2, 10.0)
    csv_row = list(csv.DictReader(report.class_csv(db, group).splitlines()))[0]
    assert csv_row["Số bài đã nộp"] == "1" and csv_row["Số lượt nộp"] == "2" and csv_row["Điểm trung bình"] == "10.0"

    week = report.week_start(datetime.now(VIETNAM_TIME).date())
    _, body = build_body(db, User(full_name="PH"), student, week)
    assert "Số bài đã nộp: 1 (2 lượt)" in body

    # Policy = latest: lượt 1 = 10, lượt 2 = 0 -> điểm chính thức = 0
    aid2 = _publish(teacher_client, group, lesson, policy="latest", max_attempts=2)
    assert _answer(student_client, lesson, aid2, key)["score"] == 10
    assert _answer(student_client, lesson, aid2, wrong)["score"] == 0
    assert student_client.get(f"/api/assignments/{aid2}/result").json()["official_score"] == 0


def test_ca07_late_penalty_explained_and_mastery_uses_pre_penalty_score(
    db, group, student, student_client, teacher_client, lesson,
):
    aid = _publish(teacher_client, group, lesson)
    db.get(Assignment, aid).deadline = datetime.utcnow() - timedelta(hours=80)
    db.commit()
    res = _answer(student_client, lesson, aid, lesson.questions[0].correct_key)
    assert res["correct"] == res["total"] == 1
    assert res["raw_score"] == 10.0 and res["late_days"] == 4 and res["penalty_percent"] == 100 and res["score"] == 0.0
    rep = report.student_report(db, student)
    assert rep["weakest"] is None
    assert rep["skills"][0]["avg"] == 10.0 and rep["skills"][0]["weak"] is False


def test_ca08_overdue_missing_flagged_even_when_lesson_completed(
    db, group, student, teacher_client, lesson,
):
    aid = _publish(teacher_client, group, lesson)
    db.get(Assignment, aid).deadline = datetime.utcnow() - timedelta(days=2)
    db.commit()
    learning.add_progress(db, student, lesson.id, completed=True)
    data = report.class_report(db, group)
    assert next(x["percent"] for x in data["lesson_completion"] if x["lesson_id"] == lesson.id) == 100
    assert data["rows"][0]["submitted_assignments"] == 0
    assert data["rows"][0]["overdue_missing"] == 1
    assert len(data["needs_help"]) == 1 and len(data["missing_work"]) == 1
    assert any("Thiếu 1 bài quá hạn" in r for r in data["rows"][0]["reasons"])


def test_ca09_speaking_assignment_deleted_audio_blocks_grading_and_returns_attempt(
    db, group, student_client, teacher_client, lesson, monkeypatch, tmp_path,
):
    monkeypatch.delenv("AWS_ENDPOINT_URL_S3", raising=False)
    monkeypatch.setattr(storage, "BASE_DIR", tmp_path)
    monkeypatch.setattr(storage, "UPLOAD_DIR", tmp_path / "data/uploads/speaking")
    # Giáo viên giao được bài nói (speaking)
    aid = _publish(teacher_client, group, lesson, kind="speaking", max_attempts=1,
                   instructions="Speak 45 seconds about your hobby.")
    up = student_client.post(f"/api/speaking/{lesson.id}/upload?assignment_id={aid}", headers=H,
                             files={"file": ("demo.webm", b"fixture-audio", "audio/webm")})
    assert up.status_code == 200, up.text
    sid = up.json()["submission_id"]

    # Dashboard tách đúng hàng chờ nói vs viết
    dash = teacher_client.get("/api/dashboard").json()
    assert dash["pending_speaking"] == 1 and dash["pending_writing"] == 0 and dash["pending_grading"] == 1

    # Học sinh xoá bản ghi -> bài rời hàng chờ, giáo viên KHÔNG chấm được, học sinh được hoàn lượt!
    assert student_client.delete(f"/api/speaking/submissions/{sid}/audio", headers=H).status_code == 200
    assert teacher_client.get("/api/teacher/speaking").json()["items"] == []
    grade = teacher_client.post(f"/api/teacher/speaking/{sid}/grade", headers=H,
                                json=dict(task=2, pronunciation=2, fluency=2, vocab=2))
    assert grade.status_code == 422
    st = student_client.get(f"/api/speaking/{lesson.id}?assignment_id={aid}").json()
    assert st["attempts_left"] == 1 and st["last"]["status"] == "audio_removed"


def test_ca10_transfer_blocked_while_writing_pending_then_succeeds_after_resolve(
    db, group, student, teacher_and_class, teacher_client, lesson,
):
    from app.services import grading as grading_svc
    from app.services import writing as writing_svc

    aid = _publish(teacher_client, group, lesson, kind="writing")
    sub, err = writing_svc.submit_writing(
        db, student, lesson.id, "word " * 40, assignment_id=aid,
    )
    assert not err and sub is not None
    # Không cho xoá/chuyển lớp khi còn bài viết chờ chấm (trả 409 kèm danh sách bài chờ)
    r = teacher_client.delete(f"/api/teacher/classes/{group.id}/students/{student.id}", headers=H)
    assert r.status_code == 409 and "Cần xử lý bài chờ" in r.json()["detail"]

    # Sau khi giáo viên chấm xong -> chuyển lớp thành công
    _, g_err = grading_svc.grade_writing(
        db, sub, {"task": 2.0, "grammar": 2.0, "vocab": 2.0, "coherence": 2.0}, teacher_and_class, "Tốt",
    )
    assert g_err is None
    r2 = teacher_client.delete(f"/api/teacher/classes/{group.id}/students/{student.id}", headers=H)
    assert r2.status_code == 200


def test_classwork_exceptions_revision_withdraw_and_idempotency(
    db, group, student, student_client, teacher_client, lesson,
):
    # Idempotent publish với cùng request_id
    aid1 = _publish(teacher_client, group, lesson, request_id="pub-req-1", max_attempts=1)
    aid2 = _publish(teacher_client, group, lesson, request_id="pub-req-1", max_attempts=1)
    assert aid1 == aid2

    # Idempotent submit với cùng request_id không trừ 2 lượt
    r1 = _answer(student_client, lesson, aid1, lesson.questions[0].correct_key, request_id="sub-req-1")
    r2 = _answer(student_client, lesson, aid1, lesson.questions[0].correct_key, request_id="sub-req-1")
    assert r1["submission_id"] == r2["submission_id"]

    # Yêu cầu sửa -> tăng lượt riêng và đặt trạng thái needs_revision
    rev = teacher_client.put(
        f"/api/teacher/classes/{group.id}/assignments/{aid1}/recipients/{student.id}", headers=H,
        json={"request_revision": True, "reason": "Em đọc kỹ lại câu 1"},
    )
    assert rev.status_code == 200
    detail = teacher_client.get(f"/api/teacher/classes/{group.id}/assignments/{aid1}").json()
    assert detail["summary"]["needs_revision"] == 1
    assert detail["item_analysis"][0]["total"] == 1

    # Thu hồi bài đã có bài nộp: thiếu lý do -> 422; đủ lý do >= 10 ký tự -> 200
    assert teacher_client.post(f"/api/teacher/classes/{group.id}/assignments/{aid1}/withdraw",
                               headers=H, json={"reason": "ngắn"}).status_code == 422
    assert teacher_client.post(f"/api/teacher/classes/{group.id}/assignments/{aid1}/withdraw",
                               headers=H, json={"reason": "Giao nhầm đề, thay bài mới"}).status_code == 200
    assert student_client.post(f"/api/practice/{lesson.id}/submit?assignment_id={aid1}", headers=H,
                               json={"answers": {str(lesson.questions[0].id): "A"}}).status_code == 409
