"""Kiểm thử V4: xác minh email phụ huynh 3 bước, báo cáo tháng VN, ca biên (2 con 1 email, đổi email,
báo nhầm, dừng nhận, chuyển lớp, idempotency, không gửi trùng tuần/tháng) và lớp đông 38 học sinh."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from app.content_pack import ensure_content
from app.jobs import monthly_email, weekly_email
from app.models import (
    Assignment,
    Class,
    DailyStudyTime,
    Enrollment,
    FamilyContact,
    Lesson,
    MonthlyReportDelivery,
    ParentLink,
    Submission,
    User,
)
from app.services import assignments as asg_svc
from app.services import classes as cls_svc
from app.services import classwork as cw_svc
from app.services import family_contacts as fc_svc
from app.services import grading as grading_svc
from app.services import monthly_report as mr_svc
from app.services import practice as practice_svc
from app.services import report as report_svc
from app.services import writing as writing_svc
from app.services.security import hash_password


def _make_student(db, klass: Class, email: str, name: str) -> User:
    u = User(email=email, password_hash=hash_password("matkhau123"), full_name=name, role="student")
    db.add(u)
    db.flush()
    db.add(Enrollment(class_id=klass.id, student_id=u.id, status="active"))
    db.commit()
    return u


def test_family_three_step_verification_public_actions_and_two_siblings(db, teacher_and_class, student, anon_client):
    klass = db.scalar(select(Class).where(Class.teacher_id == teacher_and_class.id))
    sibling = _make_student(db, klass, "em.trai@truong.edu.vn", "Nguyễn Minh Khang")
    shared_email = "phuhuynh.hai.con@gmail.com"

    # Luồng 1 (giáo viên nhập trước) cho student 1
    c1, err = fc_svc.propose_by_teacher(db, teacher_and_class, klass, student.id, shared_email, "Chị Hoa", "Mẹ")
    assert err is None and c1.status == "pending_student"

    # Học sinh xác nhận -> sinh thư mời trung tính 48h (pending_parent)
    res1, err = fc_svc.student_confirm(db, student)
    assert err is None and res1["contact"].status == "pending_parent"
    token1 = res1["verify_token"]

    # GET công khai chỉ xem thông tin, KHÔNG tự động xác nhận!
    r_get = anon_client.get(f"/api/family/public/verify?token={token1}")
    assert r_get.status_code == 200
    assert "an" not in r_get.json()["masked_email"] or "***" in r_get.json()["masked_email"]
    db.expire_all()
    assert db.get(FamilyContact, c1.id).status == "pending_parent"

    # POST xác nhận tường minh -> verified & tiêu hủy verify token một lần
    r_post = anon_client.post("/api/family/public/confirm", json={"token": token1}, headers={"X-Requested-With": "fetch"})
    assert r_post.status_code == 200
    db.expire_all()
    c1_db = db.get(FamilyContact, c1.id)
    assert c1_db.status == "verified"
    assert c1_db.verify_token_hash is None
    assert c1_db.action_token_hash is not None

    # Dùng lại token cũ phải bị từ chối
    r_reuse = anon_client.post("/api/family/public/confirm", json={"token": token1}, headers={"X-Requested-With": "fetch"})
    assert r_reuse.status_code == 422

    # Luồng 2 (học sinh đề xuất trước) cho em ruột (cùng email phụ huynh!)
    c2, err = fc_svc.propose_by_student(db, sibling, shared_email, "Chị Hoa", "Mẹ")
    assert err is None and c2.status == "pending_teacher"
    res2, err = fc_svc.teacher_approve(db, teacher_and_class, klass, c2.id)
    assert err is None and res2["contact"].status == "pending_parent"
    ok2, err = fc_svc.confirm_by_parent(db, res2["verify_token"])
    assert err is None
    action_token_2 = ok2["action_token"]

    # Hai con dùng cùng email hoạt động hoàn toàn độc lập
    assert fc_svc.is_contact_authorized(db, db.get(FamilyContact, c1.id))[0] is True
    assert fc_svc.is_contact_authorized(db, db.get(FamilyContact, c2.id))[0] is True

    # Phụ huynh dừng nhận CHỈ cho con thứ 2 -> con thứ 1 vẫn nhận bình thường!
    r_unsub = anon_client.post(
        "/api/family/public/unsubscribe",
        json={"token": action_token_2},
        headers={"X-Requested-With": "fetch"},
    )
    assert r_unsub.status_code == 200
    db.expire_all()
    assert db.get(FamilyContact, c2.id).status == "unsubscribed"
    assert db.get(FamilyContact, c1.id).status == "verified"


def test_wrong_person_email_change_transfer_and_monthly_idempotency(db, teacher_and_class, student, monkeypatch, tmp_path):
    monkeypatch.setattr(monthly_email, "OUT_DIR", tmp_path / "monthly")
    monkeypatch.setattr(fc_svc, "VERIFY_OUT_DIR", tmp_path / "family")
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.setattr(monthly_email, "SessionLocal", lambda: _NoCloseSession(db))

    klass = db.scalar(select(Class).where(Class.teacher_id == teacher_and_class.id))
    c, _ = fc_svc.propose_by_student(db, student, "bo.minh@gmail.com", "Anh Minh", "Bố")
    res, _ = fc_svc.teacher_approve(db, teacher_and_class, klass, c.id)
    ok, _ = fc_svc.confirm_by_parent(db, res["verify_token"])
    action_token = ok["action_token"]

    # 1. Chạy báo cáo tháng hai lần liên tiếp không tạo thư trùng; chưa có SMTP -> status = not_configured
    run1 = monthly_email.run_monthly(month_key="2026-10", send=True)
    run2 = monthly_email.run_monthly(month_key="2026-10", send=True)
    assert run1["created"] == 1 and run1["sent"] == 0
    assert run2["created"] == 0 and run2["skipped"] == 1
    deliv = db.scalar(select(MonthlyReportDelivery).where(MonthlyReportDelivery.contact_id == c.id))
    assert deliv.status == "not_configured"
    assert (tmp_path / "monthly").exists()

    # 2. Giả lập gửi SMTP lỗi -> retry thành công -> đổi email hủy mọi retry cũ
    deliv.status = "failed"
    deliv.last_error = "SMTP timeout"
    db.commit()

    # Học sinh không thể tạm dừng gián tiếp bằng cách đổi email.
    rejected, err = fc_svc.propose_by_student(db, student, "bo.minh.moi@gmail.com", "Anh Minh", "Bố")
    assert rejected is None and err
    assert db.get(FamilyContact, c.id).status == "verified"
    assert db.get(MonthlyReportDelivery, deliv.id).status == "failed"
    c_new, err = fc_svc.propose_by_teacher(
        db, teacher_and_class, klass, student.id, "bo.minh.moi@gmail.com", "Anh Minh", "Bố",
    )
    assert err is None and c_new.status == "pending_student"
    db.expire_all()
    assert db.get(MonthlyReportDelivery, deliv.id).status == "cancelled"

    # Duyệt & xác nhận email mới rồi kiểm tra chuyển lớp tự tạm dừng
    res_new, _ = fc_svc.student_confirm(db, student)
    ok_new, _ = fc_svc.confirm_by_parent(db, res_new["verify_token"])
    assert db.get(FamilyContact, c_new.id).status == "verified"

    assert cls_svc.remove_student(db, klass, student.id) is True
    db.expire_all()
    assert db.get(FamilyContact, c_new.id).status == "paused"
    assert fc_svc.is_contact_authorized(db, db.get(FamilyContact, c_new.id))[0] is False

    # 3. Kiểm tra báo nhầm người chặn gửi ngay lập tức
    student2 = _make_student(db, klass, "hs.nham@truong.edu.vn", "HS Nhầm")
    cn, _ = fc_svc.propose_by_student(db, student2, "nguoi.la@gmail.com", "Người Lạ", "Phụ huynh")
    rn, _ = fc_svc.teacher_approve(db, teacher_and_class, klass, cn.id)
    res_wp, err = fc_svc.report_wrong_person(db, rn["verify_token"])
    assert err is None and res_wp["ok"] is True
    assert db.get(FamilyContact, cn.id).status == "wrong_person"


def test_monthly_report_rules_boundaries_pending_and_new_feedback(db, teacher_and_class, student):
    ensure_content(db)
    klass = db.scalar(select(Class).where(Class.teacher_id == teacher_and_class.id))
    u1_l1 = db.scalar(select(Lesson).where(Lesson.code == "U1-L1"))
    u1_l6 = db.scalar(select(Lesson).where(Lesson.code == "U1-L6"))

    # Tháng báo cáo: 2026-10 (01/10/2026 00:00 VN → 31/10/2026 23:59 VN)
    start_utc, end_utc, _, _ = mr_svc.month_bounds_utc("2026-10")

    # (a) Bài 1: hạn 31/10 23:59 VN (16:59 UTC), nộp 2 lượt (1 đúng hạn, 1 muộn) -> chỉ đếm 1 bài!
    a1 = Assignment(
        class_id=klass.id, teacher_id=teacher_and_class.id, kind="practice", lesson_id=u1_l1.id,
        title="Unit 1 Practice", source="teacher", status="published", policy="best",
        deadline=end_utc - timedelta(minutes=1), max_attempts=3,
    )
    # (b) Bài 2: bài viết nộp đúng hạn trong tháng 10 nhưng đang CHỜ CHẤM -> không tính 0, không tính thiếu!
    a2 = Assignment(
        class_id=klass.id, teacher_id=teacher_and_class.id, kind="writing", lesson_id=u1_l6.id,
        title="Unit 1 Email", source="teacher", status="published", policy="best",
        deadline=start_utc + timedelta(days=10), max_attempts=2,
    )
    # (c) Bài 3: quá hạn tháng 9 nhưng được trả điểm trong tháng 10 -> vào mục "Phản hồi mới"
    a3 = Assignment(
        class_id=klass.id, teacher_id=teacher_and_class.id, kind="writing", lesson_id=u1_l6.id,
        title="Tháng 9 Writing", source="teacher", status="published", policy="best",
        deadline=start_utc - timedelta(days=5), max_attempts=2,
    )
    # (d) Bài 4: được miễn -> KHÔNG tính vào mẫu số
    a4 = Assignment(
        class_id=klass.id, teacher_id=teacher_and_class.id, kind="practice", lesson_id=u1_l1.id,
        title="Bài được miễn", source="teacher", status="published", policy="best",
        deadline=start_utc + timedelta(days=12), max_attempts=1,
    )
    # (e) Bài 5: gia hạn riêng sang tháng 11 -> KHÔNG tính vào mẫu số tháng 10
    a5 = Assignment(
        class_id=klass.id, teacher_id=teacher_and_class.id, kind="practice", lesson_id=u1_l1.id,
        title="Bài gia hạn tháng 11", source="teacher", status="published", policy="best",
        deadline=start_utc + timedelta(days=15), max_attempts=1,
    )
    db.add_all([a1, a2, a3, a4, a5])
    db.flush()

    from app.models import AssignmentRecipient

    db.add_all([
        AssignmentRecipient(assignment_id=a1.id, student_id=student.id),
        AssignmentRecipient(assignment_id=a2.id, student_id=student.id),
        AssignmentRecipient(assignment_id=a3.id, student_id=student.id),
        AssignmentRecipient(assignment_id=a4.id, student_id=student.id, exempt=True),
        AssignmentRecipient(assignment_id=a5.id, student_id=student.id, deadline=end_utc + timedelta(days=3)),
    ])
    db.add_all([
        Submission(assignment_id=a1.id, student_id=student.id, attempt_no=1, status="graded",
                   auto_score=8.0, final_score=8.0, submitted_at=end_utc - timedelta(minutes=2),
                   graded_at=end_utc - timedelta(minutes=2)),
        Submission(assignment_id=a1.id, student_id=student.id, attempt_no=2, status="graded",
                   auto_score=6.0, final_score=6.0, submitted_at=end_utc - timedelta(minutes=1),
                   graded_at=end_utc - timedelta(minutes=1)),
        Submission(assignment_id=a2.id, student_id=student.id, attempt_no=1, status="awaiting_teacher",
                   text_content="Dear friend " * 15, submitted_at=start_utc + timedelta(days=5)),
        Submission(assignment_id=a3.id, student_id=student.id, attempt_no=1, status="graded",
                   teacher_score=9.0, final_score=9.0, submitted_at=start_utc - timedelta(days=6),
                   graded_at=start_utc + timedelta(days=2)),
    ])
    db.add(DailyStudyTime(student_id=student.id, day=date(2026, 10, 15), seconds=1800))
    db.commit()

    summary = mr_svc.monthly_summary(db, student, "2026-10", class_id=klass.id)
    assert summary["due_total"] == 2  # chỉ a1 và a2 (loại miễn a4, gia hạn tháng 11 a5, kỳ trước a3)
    assert summary["submitted_due"] == 2
    assert summary["on_time_due"] == 2
    assert summary["awaiting_grade_due"] == 1
    assert summary["missing_due"] == 0
    assert summary["avg_score"] == 8.0  # bài chờ chấm không bị tính là 0!
    assert len(summary["new_feedback"]) == 1
    assert summary["new_feedback"][0]["title"] == "Tháng 9 Writing"
    assert summary["minutes"] == 30

    # Tháng trống (2026-08) -> không chấm 0%, nêu rõ không có bài đến hạn
    dummy_contact = FamilyContact(student_id=student.id, class_id=klass.id, parent_name="Mẹ", relation="Mẹ", email="me@gmail.com")
    _, empty_body, empty_sum = mr_svc.render_monthly_email(db, dummy_contact, student, "2026-08")
    assert empty_sum["due_total"] == 0
    assert "không có bài tập chính thức đến hạn" in empty_body

    # Chống gửi trùng tuần + tháng cho cùng email
    parent_u = User(email="ph.chuyendoi@gmail.com", password_hash=hash_password("matkhau123"), full_name="PH", role="parent")
    db.add(parent_u)
    db.flush()
    db.add(ParentLink(parent_id=parent_u.id, student_id=student.id, status="approved",
                      approved_by=teacher_and_class.id, student_authorized_at=datetime.utcnow()))
    c_mode, _ = fc_svc.propose_by_student(db, student, "ph.chuyendoi@gmail.com", "PH", "Mẹ")
    r_mode, _ = fc_svc.teacher_approve(db, teacher_and_class, klass, c_mode.id)
    fc_svc.confirm_by_parent(db, r_mode["verify_token"])
    assert fc_svc.has_active_monthly_email(db, student.id, "ph.chuyendoi@gmail.com") is True


def test_large_class_38_students_reconciliation_across_all_reports(db, teacher_and_class):
    """Kiểm thử thực tiễn lớp 38 học sinh (35–45 em): giao bài, làm lại, miễn, gia hạn, chấm & đối soát báo cáo."""
    ensure_content(db)
    klass = db.scalar(select(Class).where(Class.teacher_id == teacher_and_class.id))
    students = [_make_student(db, klass, f"hs{i:02d}@truong.edu.vn", f"Học sinh {i:02d}") for i in range(1, 39)]
    assert len(students) == 38

    u1_l1 = db.scalar(select(Lesson).where(Lesson.code == "U1-L1"))
    u1_l6 = db.scalar(select(Lesson).where(Lesson.code == "U1-L6"))

    asg_q, err = asg_svc.create_assignment(
        db, teacher_and_class, klass, u1_l1, "Lớp 38HS — Trắc nghiệm U1",
        datetime.utcnow() + timedelta(days=2), max_attempts=2, kind="practice",
    )
    assert err is None
    asg_w, err = asg_svc.create_assignment(
        db, teacher_and_class, klass, u1_l6, "Lớp 38HS — Viết email U1",
        datetime.utcnow() + timedelta(days=3), max_attempts=2, kind="writing",
    )
    assert err is None

    # Miễn cho em #38, gia hạn riêng cho em #37
    ok_ex, err = cw_svc.update_recipient(db, teacher_and_class, klass, asg_q.id, students[37].id, exempt=True, reason="Nghỉ ốm")
    assert ok_ex and err is None
    ok_dl, err = cw_svc.update_recipient(
        db, teacher_and_class, klass, asg_q.id, students[36].id,
        deadline=datetime.utcnow() + timedelta(days=6), reason="Gia hạn riêng",
    )
    assert ok_dl and err is None

    # 30 em nộp bài trắc nghiệm (em #1 nộp 2 lượt: lượt 1 được 10/10, lượt 2 được 0/10 -> chính thức vẫn 10/10!)
    correct_ans = {q.id: q.correct_key for q in u1_l1.questions}
    wrong_ans = {q.id: next(k for k in ("A", "B", "C", "D") if k != q.correct_key) for q in u1_l1.questions}
    for idx, st in enumerate(students[:30]):
        sub, err = practice_svc.submit_practice(db, st, u1_l1.id, correct_ans if idx < 20 else wrong_ans, asg_q.id)
        assert err is None and sub is not None
    sub_2, err = practice_svc.submit_practice(db, students[0], u1_l1.id, wrong_ans, asg_q.id)
    assert err is None and sub_2.final_score == 0.0

    # Em #1 nộp bài viết và được giáo viên chấm 8.5/10
    sub_w, err = writing_svc.submit_writing(
        db, students[0], u1_l6.id,
        "Dear Nam, I love doing origami every weekend because it helps me relax. Would you like to join me this Saturday morning at my house?",
        asg_w.id,
    )
    assert err is None
    graded_w, err = grading_svc.grade_writing(
        db, sub_w, {"task": 2.5, "grammar": 2.0, "vocab": 2.0, "coherence": 2.0},
        teacher_and_class, "Email tự nhiên, đúng cấu trúc.",
    )
    assert err is None and graded_w.final_score == 8.5

    # Đối soát số liệu giữa chi tiết bài giao, báo cáo lớp và CSV!
    detail = cw_svc.assignment_detail(db, klass, asg_q.id)
    assert detail["summary"]["assigned"] == 37  # 38 - 1 em miễn
    assert detail["summary"]["exempt"] == 1
    assert detail["summary"]["submitted"] == 30
    assert detail["summary"]["custom_deadline"] == 1

    cls_rep = report_svc.class_report(db, klass)
    assert cls_rep["students"] == 38
    row0 = next(r for r in cls_rep["rows"] if r["student"].id == students[0].id)
    assert row0["submitted_assignments"] == 2  # 1 trắc nghiệm + 1 viết (KHÔNG đếm thành 3!)
    assert row0["attempts"] == 3  # 2 lượt trắc nghiệm + 1 lượt viết
    assert row0["avg"] == 9.2 or row0["avg"] == 9.3  # (10.0 + 8.5) / 2 = 9.25 -> round(9.25, 1) = 9.2

    csv_text = report_svc.class_csv(db, klass)
    assert f"{students[0].email},2,3," in csv_text


class _NoCloseSession:
    """Proxy ngăn job đóng session fixture trong test."""

    def __init__(self, inner):
        self._inner = inner

    def __enter__(self):
        return self._inner

    def __exit__(self, *args):
        return False

    def __getattr__(self, name):
        return getattr(self._inner, name)


def test_family_and_admin_http_api_end_to_end(
    db, teacher_and_class, student, teacher_client, student_client, anon_client, other_teacher, monkeypatch, tmp_path,
):
    from fastapi.testclient import TestClient
    from app.main import app

    monkeypatch.setattr(monthly_email, "OUT_DIR", tmp_path / "monthly_api")
    monkeypatch.setattr(fc_svc, "VERIFY_OUT_DIR", tmp_path / "family_api")
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.setattr(monthly_email, "SessionLocal", lambda: _NoCloseSession(db))
    hdr = {"X-Requested-With": "fetch"}
    klass = db.scalar(select(Class).where(Class.teacher_id == teacher_and_class.id))

    admin_user = User(email="admin.v4@test.vn", password_hash=hash_password("matkhau123"), full_name="Admin V4", role="admin")
    db.add(admin_user)
    db.commit()
    admin_client = TestClient(app)
    assert admin_client.post("/api/auth/login", json={"email": admin_user.email, "password": "matkhau123"}, headers=hdr).status_code == 200

    # 1. Học sinh đề xuất email qua API
    r_st = student_client.post(
        "/api/student/family-contact",
        json={"email": "api.parent@gmail.com", "parent_name": "Chị Lan", "relation": "Mẹ"},
        headers=hdr,
    )
    assert r_st.status_code == 200 and r_st.json()["status"] == "pending_teacher"

    r_st_get = student_client.get("/api/student/family-contact")
    assert r_st_get.status_code == 200
    assert "***" in r_st_get.json()["contact"]["masked_email"]

    # 2. Giáo viên xem danh sách, duyệt, gửi lại, lưu nhận xét tháng, xem trước thư mẫu
    r_list = teacher_client.get(f"/api/teacher/classes/{klass.id}/family-contacts")
    assert r_list.status_code == 200
    item = next(x for x in r_list.json()["items"] if x["student_id"] == student.id)
    assert item["status"] == "pending_teacher"

    r_app = teacher_client.post(
        f"/api/teacher/classes/{klass.id}/family-contacts/{item['contact_id']}/approve",
        json={}, headers=hdr,
    )
    assert r_app.status_code == 200 and "confirm_url" in r_app.json()

    r_resend = teacher_client.post(
        f"/api/teacher/classes/{klass.id}/family-contacts/{item['contact_id']}/resend",
        json={}, headers=hdr,
    )
    assert r_resend.status_code == 200
    token = r_resend.json()["confirm_url"].split("token=")[-1]

    # 3. Phụ huynh công khai xác nhận không cần đăng nhập
    r_pub = anon_client.post("/api/family/public/confirm", json={"token": token}, headers=hdr)
    assert r_pub.status_code == 200

    # 4. Giáo viên lưu nhận xét tháng và xem trước báo cáo tháng
    r_note = teacher_client.put(
        f"/api/teacher/classes/{klass.id}/monthly-notes/{student.id}",
        json={"month_key": "2026-10", "note": "Con học chăm.", "action_tip": "Nghe thêm 10 phút mỗi tối."},
        headers=hdr,
    )
    assert r_note.status_code == 200

    r_prev = teacher_client.get(f"/api/teacher/classes/{klass.id}/monthly-preview?month=2026-10")
    assert r_prev.status_code == 200
    prev_data = r_prev.json()
    assert prev_data["eligible"] == 1
    assert "Con học chăm." in prev_data["sample"]["body"]

    # 5. Quản trị chạy tạo báo cáo tháng, xem danh sách & thử gửi lại
    r_run = admin_client.post("/api/admin/family-reports/run", json={"month_key": "2026-10", "send": True}, headers=hdr)
    assert r_run.status_code == 200 and r_run.json()["created"] == 1

    other_month = admin_client.post(
        "/api/admin/family-reports/run", json={"month_key": "2026-11", "send": True}, headers=hdr,
    )
    assert other_month.status_code == 200 and other_month.json()["created"] == 1
    failed = db.scalar(select(MonthlyReportDelivery).where(MonthlyReportDelivery.month_key == "2026-11"))
    failed.status = "failed"
    db.commit()
    teacher_path = f"/api/teacher/classes/{klass.id}/family-contacts"
    first_month = teacher_client.get(f"{teacher_path}?month=2026-10").json()
    assert first_month["items"][0]["delivery_month"] == "2026-10"
    assert first_month["counts"]["failed"] == 0
    assert teacher_client.get(f"{teacher_path}?month=2026-11").json()["counts"]["failed"] == 1
    assert teacher_client.get(f"{teacher_path}?month=2026-09").json()["items"][0]["delivery_status"] is None
    assert teacher_client.get(f"{teacher_path}?month=2026-13").status_code == 422
    r_adm = admin_client.get("/api/admin/family-reports?month=2026-10")
    assert r_adm.status_code == 200
    delivs = r_adm.json()["deliveries"]
    assert len(delivs) == 1 and delivs[0]["month_key"] == "2026-10"
    assert r_adm.json()["delivery_counts"].get("failed", 0) == 0
    assert admin_client.get("/api/admin/family-reports?month=2026-11").json()["delivery_counts"] == {"failed": 1}
    r_retry = admin_client.post(f"/api/admin/family-reports/deliveries/{delivs[0]['id']}/retry", headers=hdr)
    assert r_retry.status_code == 200

    # 6. Giáo viên nhập nhanh bulk + tạm dừng
    r_bulk = teacher_client.post(
        f"/api/teacher/classes/{klass.id}/family-contacts/bulk",
        json={"rows": [{"student_email": "khongtontai@truong.edu.vn", "parent_email": "x@gmail.com"}]},
        headers=hdr,
    )
    assert r_bulk.status_code == 200 and len(r_bulk.json()["errors"]) == 1

    teacher_pause = f"{teacher_path}/{item['contact_id']}/pause"
    admin_pause = f"/api/admin/family-reports/contacts/{item['contact_id']}/pause"
    assert student_client.post("/api/student/family-contact/pause", headers=hdr).status_code == 404
    assert student_client.post(teacher_pause, headers=hdr).status_code == 403
    assert student_client.post(admin_pause, headers=hdr).status_code == 403
    assert teacher_client.post(admin_pause, headers=hdr).status_code == 403
    outside = TestClient(app)
    assert outside.post("/api/auth/login", json={"email": other_teacher.email, "password": "matkhau123"},
                        headers=hdr).status_code == 200
    assert outside.post(teacher_pause, headers=hdr).status_code == 404
    assert student_client.get("/api/student/family-contact").json()["contact"]["status"] == "verified"

    r_pause = teacher_client.post(teacher_pause, json={"reason": "Kiểm thử tạm dừng"}, headers=hdr)
    assert r_pause.status_code == 200 and r_pause.json()["status"] == "paused"
    db.refresh(failed)
    assert failed.status == "cancelled"

    next_contact, err = fc_svc.propose_by_teacher(db, teacher_and_class, klass, student.id, "new-parent@test.vn")
    assert err is None
    past_delivery = teacher_client.get(f"{teacher_path}?month=2026-11").json()["items"][0]
    assert past_delivery["contact_id"] == next_contact.id
    assert past_delivery["delivery_status"] == "cancelled"
    assert past_delivery["delivery_email"] == fc_svc.mask_email("api.parent@gmail.com")
    admin_pause_next = f"/api/admin/family-reports/contacts/{next_contact.id}/pause"
    assert admin_client.post(admin_pause_next, headers=hdr).json()["status"] == "paused"

