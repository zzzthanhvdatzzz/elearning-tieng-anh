from sqlalchemy import select
from app.models import Assignment, Class, Enrollment, Lesson, Unit
from app.seed import ensure_demo_unit

H = {"X-Requested-With": "fetch"}


def test_reinstate_existing_roster_row(db, student, teacher_client):
    row = db.scalar(select(Enrollment).where(Enrollment.student_id == student.id))
    row_id, class_id = row.id, row.class_id
    path = f"/api/teacher/classes/{class_id}/students"
    assert teacher_client.delete(f"{path}/{student.id}", headers=H).status_code == 200
    assert teacher_client.post(path, headers=H, json={"email": student.email}).status_code == 200
    db.expire_all()
    rows = list(db.scalars(select(Enrollment).where(Enrollment.student_id == student.id)))
    assert [(r.id, r.status) for r in rows] == [(row_id, "active")]
    assert teacher_client.post(path, headers=H, json={"email": student.email}).status_code == 422


def test_selected_questions_and_teacher_retry_extension(db, student_client, teacher_client):
    ensure_demo_unit(db)
    klass = db.scalar(select(Class).where(Class.join_code == "TEST01"))
    lesson = db.scalar(select(Lesson).join(Unit).where(Unit.grade == 8, Lesson.code == "U1-L1"))
    q = lesson.questions[-1]
    path = f"/api/teacher/classes/{klass.id}/assignments"
    payload = {"title": "Revision", "lesson_id": lesson.id, "max_attempts": 1, "question_ids": [q.id]}
    new = teacher_client.post(path, headers=H, json=payload)
    assert new.status_code == 200, new.text
    aid = new.json()["id"]
    student_path = f"/api/practice/{lesson.id}"
    suffix = f"?assignment_id={aid}"
    state = student_client.get(student_path + suffix).json()
    assert [item["id"] for item in state["questions"]] == [q.id]
    submit = student_path + "/submit" + suffix
    correct = {"answers": {str(q.id): q.correct_key}}
    assert student_client.post(submit, headers=H, json=correct).status_code == 200
    review = student_client.get(f"/api/assignments/{aid}/result").json()
    assert review["score"] == 10 and review["total"] == 1
    assert [item["question_id"] for item in review["review"]] == [q.id]
    choices = teacher_client.get(f"/api/teacher/classes/{klass.id}/lessons/{lesson.id}/question-options").json()
    assert choices["revision"]
    assert any(item["id"] == q.id and item["correct_key"] == q.correct_key and item["options"] for item in choices["items"])
    assert all("correct_key" not in item for item in state["questions"])
    assert student_client.post(submit, headers=H, json=correct).status_code in (409, 422)
    extend = f"{path}/{aid}/attempt-limit"
    for _ in range(2):  # retrying an identical request must not issue an extra attempt
        assert teacher_client.put(extend, headers=H, json={"max_attempts": 2}).status_code == 200
    assert teacher_client.put(extend, headers=H, json={"max_attempts": 1}).status_code == 409
    assert student_client.get(student_path + suffix).json()["attempts_left"] == 1
    assert student_client.post(submit, headers=H, json=correct).status_code == 200
    assert student_client.get(student_path + suffix).json()["attempts_left"] == 0
    assert teacher_client.post(path, headers=H, json={**payload, "question_ids": []}).status_code == 422
    assert teacher_client.post(path, headers=H, json={**payload, "question_ids": [q.id, q.id]}).status_code == 422
    assert teacher_client.post(path, headers=H, json={**payload, "question_ids": [-1]}).status_code == 422
    assert len(list(db.scalars(select(Assignment).where(Assignment.title == "Revision")))) == 1


def test_bulk_valid_rows_and_row_numbers(db, teacher_client, teacher_and_class):
    from app.models import User
    klass = db.scalar(select(Class).where(Class.join_code == "TEST01"))
    emails = [f"roster-{i}@example.invalid" for i in range(22)]
    db.add_all(User(email=e, role="student", full_name="Fixture", password_hash="test-only") for e in emails)
    db.commit()
    path = f"/api/teacher/classes/{klass.id}/students/bulk"
    r = teacher_client.post(path, headers=H, json={"emails": [*emails, emails[0], "absent@example.invalid"]})
    assert r.status_code == 200
    assert r.json()["added"] == 22
    assert [e["row"] for e in r.json()["errors"]] == [23, 24]
    roster = teacher_client.get(f"/api/teacher/classes/{klass.id}").json()["roster"]
    assert len(roster) == 22


def test_skill_ranking_and_class_completion(db, student, teacher_and_class):
    from app.models import Progress, Submission
    from app.services import learning, report
    ensure_demo_unit(db)
    klass = db.scalar(select(Class).where(Class.join_code == "TEST01"))
    unit = db.scalar(select(Unit).where(Unit.grade == 8))
    lessons = list(db.scalars(select(Lesson).where(Lesson.unit_id == unit.id).order_by(Lesson.order_no)))
    for lesson, kind, score in [(lessons[0], "writing", 4), (lessons[0], "speaking", 1)]:
        a = Assignment(class_id=klass.id, teacher_id=teacher_and_class.id, lesson_id=lesson.id,
                       kind=kind, title=kind)
        db.add(a); db.flush()
        db.add(Submission(assignment_id=a.id, student_id=student.id, attempt_no=1, status="graded", final_score=score))
    target = Lesson(unit_id=unit.id, code="speaking-fixture", title="Speaking fixture", skill="speaking", order_no=100)
    db.add(target)
    learning.add_progress(db,student,lessons[0].id,seconds=120,completed=True)
    db.commit()
    assert report.student_report(db, student)["weakest"]["skill"] == "speaking"
    assert learning.next_lesson(db, student)["lesson"].skill == "speaking"
    completion = {r["lesson_id"]: r for r in report.class_report(db, klass)["lesson_completion"]}
    assert completion[lessons[0].id]["percent"] == 100 and completion[target.id]["percent"] == 0


def test_section_time_accumulates_once_and_keeps_historical_total(db, student_client):
    ensure_demo_unit(db)
    lid = db.scalar(select(Lesson.id).join(Unit).where(Unit.grade == 8))
    path = f"/api/lessons/{lid}"
    for body in ({"seconds": 7}, {"seconds": 50, "sections": {"reading": 30, "vocab": 20}},
                 {"sections": {"reading": 2}}):
        assert student_client.post(path+"/progress", headers=H, json=body).status_code == 200
    assert student_client.post(path+"/progress", headers=H, json={"sections":{"reading":-1}}).status_code == 422
    data = student_client.get(path).json()
    assert data["seconds"] == 59 and data["sections"] == {"overview": 7, "reading": 32, "vocab": 20}
