"""Kiểm thử V4/V6: 4 dạng bài tương tác (MCQ, T/F, Điền từ, Nối từ), Unit Overview, PR #15 khoá xem lại tới lượt cuối, Luyện lại câu sai, Excel dry-run & chống trùng."""
from __future__ import annotations

import io
import json
from datetime import datetime, timedelta

from openpyxl import Workbook
from sqlalchemy import select

from app.content_pack import ensure_content
from app.models import Class, Lesson, Question, Unit
from app.services import admin as admin_svc
from app.services import assignments as asg_svc


def test_interactive_unit_test_grading_snapshot_and_retry_wrong(db, teacher_and_class, student, student_client):
    ensure_content(db)
    klass = db.scalar(select(Class).where(Class.teacher_id == teacher_and_class.id))
    u1_l8 = db.scalar(select(Lesson).where(Lesson.code == "U1-L8"))
    assert u1_l8 is not None and u1_l8.is_unit_test is True

    # 1. Unit overview endpoint trả đủ 8 thành phần và tách riêng bài giáo viên giao
    unit = db.get(Unit, u1_l8.unit_id)
    r_unit = student_client.get(f"/api/units/{unit.id}")
    assert r_unit.status_code == 200
    u_data = r_unit.json()
    assert len(u_data["lessons"]) == 8
    assert u_data["continue_lesson"] is not None

    # 2. Giáo viên giao bài Kiểm tra cuối Unit (U1-L8) có đủ 4 dạng câu hỏi
    asg, err = asg_svc.create_assignment(
        db, teacher_and_class, klass, u1_l8, "Kiểm tra cuối Unit 1",
        datetime.utcnow() + timedelta(days=2), max_attempts=2, kind="practice",
    )
    assert err is None

    r_exam = student_client.get(f"/api/practice/{u1_l8.id}?assignment_id={asg.id}")
    assert r_exam.status_code == 200
    exam = r_exam.json()
    qtypes = {q["qtype"] for q in exam["questions"]}
    assert qtypes == {"mcq", "true_false", "fill_blank", "matching"}
    assert "correct_key" not in json.dumps(exam)
    assert "accepted" not in json.dumps(exam)

    # 3. Chuẩn bị bài làm đúng 10/12, cố tình sai 2 câu (1 MCQ + 1 fill_blank)
    db_qs = {q.id: q for q in db.scalars(select(Question).where(Question.lesson_id == u1_l8.id))}
    answers = {}
    wrong_targets = []
    for q in exam["questions"]:
        dq = db_qs[q["id"]]
        if q["qtype"] == "mcq":
            if len(wrong_targets) == 0:
                bad = next(k for k in ("A", "B", "C", "D") if k != dq.correct_key)
                answers[str(q["id"])] = bad
                wrong_targets.append(q["id"])
            else:
                answers[str(q["id"])] = dq.correct_key
        elif q["qtype"] == "true_false":
            answers[str(q["id"])] = dq.correct_key
        elif q["qtype"] == "fill_blank":
            payload = json.loads(dq.answer_payload)
            if len(wrong_targets) == 1:
                answers[str(q["id"])] = "wrong_word_xyz"
                wrong_targets.append(q["id"])
            else:
                answers[str(q["id"])] = f"  {payload['accepted'][0].upper()} . "
        elif q["qtype"] == "matching":
            payload = json.loads(dq.answer_payload)
            answers[str(q["id"])] = {p[0]: p[1] for p in payload["pairs"]}

    # Sửa đáp án trong ngân hàng đề sau khi giao -> snapshot phải giữ nguyên kết quả chấm!
    first_mcq = next(dq for dq in db_qs.values() if dq.qtype == "mcq" and dq.id not in wrong_targets)
    first_mcq.correct_key = next(k for k in ("A", "B", "C", "D") if k != first_mcq.correct_key)
    db.commit()

    # Lượt 1 (còn 1 lượt): PR #15 khoá chi tiết review & wrong_question_ids
    r_sub1 = student_client.post(
        f"/api/practice/{u1_l8.id}/submit?assignment_id={asg.id}",
        json={"answers": answers, "request_id": "v4-interactive-1"},
        headers={"X-Requested-With": "fetch"},
    )
    assert r_sub1.status_code == 200
    res1 = r_sub1.json()
    assert res1["total"] == 12
    assert res1["correct"] == 10
    assert res1["attempts_left"] == 1
    assert res1["answers_hidden"] is True
    assert res1["review"] == []
    assert res1["wrong_question_ids"] == []

    # Lượt 2 (lượt cuối, hết lượt): PR #15 mở khoá xem lại đầy đủ cả 4 dạng câu hỏi
    r_sub2 = student_client.post(
        f"/api/practice/{u1_l8.id}/submit?assignment_id={asg.id}",
        json={"answers": answers, "request_id": "v4-interactive-2"},
        headers={"X-Requested-With": "fetch"},
    )
    assert r_sub2.status_code == 200
    res2 = r_sub2.json()
    assert res2["attempts_left"] == 0
    assert res2["answers_hidden"] is False
    assert set(res2["wrong_question_ids"]) == set(wrong_targets)

    # 4. Mở lại kết quả phải thấy nguyên văn câu trả lời đã nhập (fill_blank + matching)
    r_res = student_client.get(f"/api/assignments/{asg.id}/result")
    assert r_res.status_code == 200
    assert r_res.json()["answers_hidden"] is False
    rev = {r["question_id"]: r for r in r_res.json()["review"]}
    assert rev[wrong_targets[1]]["chosen"] == "wrong_word_xyz"
    match_q = next(q for q in exam["questions"] if q["qtype"] == "matching")
    assert "→" in rev[match_q["id"]]["chosen"]

    # 5. Luyện lại 2 câu sai -> chấm nhanh, không lỗi và không trừ lượt bài giao
    retry_answers = {}
    for qid in wrong_targets:
        dq = db_qs[qid]
        if dq.qtype == "mcq":
            retry_answers[str(qid)] = dq.correct_key
        elif dq.qtype == "fill_blank":
            retry_answers[str(qid)] = json.loads(dq.answer_payload)["accepted"][0]
    r_retry = student_client.post(
        f"/api/practice/{u1_l8.id}/retry-check",
        json={"answers": retry_answers},
        headers={"X-Requested-With": "fetch"},
    )
    assert r_retry.status_code == 200
    retry_data = r_retry.json()
    assert retry_data["answers_hidden"] is False
    assert retry_data["correct"] == 2
    assert retry_data["wrong_question_ids"] == []


def test_hide_answers_blocks_self_practice_and_jinja_leak(db, teacher_and_class, student, student_client):
    ensure_content(db)
    klass = db.scalar(select(Class).where(Class.teacher_id == teacher_and_class.id))
    u1_l7 = db.scalar(select(Lesson).where(Lesson.code == "U1-L7"))
    asg, err = asg_svc.create_assignment(
        db, teacher_and_class, klass, u1_l7, "Kiểm tra phát âm khoá đáp án tới lượt cuối",
        datetime.utcnow() + timedelta(days=1), max_attempts=2, kind="practice",
    )
    assert err is None

    q1 = u1_l7.questions[0]
    # Nộp lượt 1 bài giao (còn 1 lượt) -> khoá hoàn toàn review & wrong_question_ids (PR #15)
    r1 = student_client.post(
        f"/api/practice/{u1_l7.id}/submit?assignment_id={asg.id}",
        json={"answers": {str(q1.id): "A"}},
        headers={"X-Requested-With": "fetch"},
    )
    assert r1.status_code == 200
    assert r1.json()["answers_hidden"] is True
    assert r1.json()["review"] == []
    assert r1.json()["wrong_question_ids"] == []

    # Tự luyện ở cùng bài học khi bài giao còn lượt -> cũng phải ẩn review để không lộ đáp án!
    r_self = student_client.post(
        f"/api/practice/{u1_l7.id}/submit",
        json={"answers": {str(q1.id): "A"}},
        headers={"X-Requested-With": "fetch"},
    )
    assert r_self.status_code == 200
    assert r_self.json()["answers_hidden"] is True
    assert r_self.json()["review"] == []

    # Retry-check cũng khoá review khi bài giao cùng bài học còn lượt
    r_retry = student_client.post(
        f"/api/practice/{u1_l7.id}/retry-check",
        json={"answers": {str(q1.id): "A"}},
        headers={"X-Requested-With": "fetch"},
    )
    assert r_retry.status_code == 200
    assert r_retry.json()["answers_hidden"] is True
    assert r_retry.json()["review"] == []
    assert r_retry.json()["wrong_question_ids"] == []


def test_excel_import_dry_run_duplicate_detection_and_draft_hiding(db, teacher_and_class):
    ensure_content(db)
    u1_l7 = db.scalar(select(Lesson).where(Lesson.code == "U1-L7"))
    klass = db.scalar(select(Class).where(Class.teacher_id == teacher_and_class.id))
    before_count = len(u1_l7.questions)

    wb = Workbook()
    ws = wb.active
    ws.append(["skill", "qtype", "prompt", "option_a", "option_b", "option_c", "option_d",
               "correct_key", "answer_payload", "explanation"])
    ws.append(["phonetics", "mcq", "Unique V4 phonetics question?", "a", "b", "c", "d", "B", "", "Giải thích 1"])
    ws.append(["phonetics", "mcq", "Unique V4 phonetics question?", "a", "b", "c", "d", "B", "", "Trùng trong file"])
    ws.append(["vocab", "fill_blank", "Fill blank V4 test: do ____.", "", "", "", "", "diy|DIY", "", "Giải thích 2"])
    ws.append(["vocab", "true_false", "True or False V4 check.", "", "", "", "", "T", "", "Giải thích 3"])
    ws.append(["badskill", "mcq", "Invalid skill row", "a", "b", "c", "d", "A", "", ""])
    buf = io.BytesIO()
    wb.save(buf)
    data = buf.getvalue()

    dry = admin_svc.import_questions(db, u1_l7, data, dry_run=True, review_status="draft")
    assert dry["dry_run"] is True
    assert dry["added"] == 0
    assert dry["valid_count"] == 3
    assert len(dry["duplicates"]) == 1
    assert len(dry["errors"]) == 1
    db.expire_all()
    assert len(db.get(Lesson, u1_l7.id).questions) == before_count

    real = admin_svc.import_questions(db, u1_l7, data, dry_run=False, review_status="draft")
    assert real["added"] == 3
    assert len(real["duplicates"]) == 1
    assert len(real["errors"]) == 1

    u1_l7.review_status = "draft"
    db.commit()
    approved_codes = [l.code for l in asg_svc.lessons_for_class(db, klass)]
    assert "U1-L7" not in approved_codes
