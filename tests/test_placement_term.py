from sqlalchemy import select
from app.models import Class, Enrollment, Submission
from app.services import placement


def test_semester_guard_survives_class_transfer_and_opens_new_term(db, student, teacher_and_class, monkeypatch):
    old_class = placement.active_class(db, student.id)
    monkeypatch.setenv("SCHOOL_TERM", "fixture-T1")
    first = placement.ensure_placement_assignment(db, old_class)
    row = Submission(assignment_id=first.id, student_id=student.id, status="graded", attempt_no=1)
    db.add(row)
    new_class = Class(name="Synthetic other class", grade=8, join_code="MOVE01", teacher_id=teacher_and_class.id)
    db.add(new_class); db.flush()
    db.scalar(select(Enrollment).where(Enrollment.student_id == student.id)).status = "removed"
    db.add(Enrollment(class_id=new_class.id, student_id=student.id)); db.commit()
    same_term = placement.ensure_placement_assignment(db, new_class)
    assert placement.student_submission(db, same_term.id, student.id).id == row.id
    monkeypatch.setenv("SCHOOL_TERM", "fixture-T2")
    next_term = placement.ensure_placement_assignment(db, new_class)
    assert next_term.id != same_term.id
    assert placement.student_submission(db, next_term.id, student.id) is None
    first.placement_term = None; db.commit()  # unclassifiable historical row: do not infer a new attempt
    assert placement.student_submission(db, next_term.id, student.id).id == row.id
