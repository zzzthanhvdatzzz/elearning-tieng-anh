from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from app.models import Assignment, Class, DailyStudyTime, Lesson, Progress, Submission, Unit
from app.seed import ensure_demo_unit
from app.services import learning
from app.services.report import weekly_summary


def test_weekly_report_filters_dates_and_counts_every_submission(db, student):
    ensure_demo_unit(db)
    klass = db.scalar(select(Class).where(Class.join_code == "TEST01"))
    lesson = db.scalar(select(Lesson).join(Unit).where(Unit.grade == 8, Lesson.code == "U1-L1"))
    assignment = Assignment(class_id=klass.id, teacher_id=klass.teacher_id, lesson_id=lesson.id,
                            kind="practice", title="Weekly test", max_attempts=30)
    db.add(assignment)
    db.flush()
    start = date(2026, 12, 21)
    monday_vietnam = datetime(2026, 12, 20, 17)
    following_week = monday_vietnam + timedelta(weeks=1)
    db.add_all([
        Progress(student_id=student.id, lesson_id=lesson.id, seconds=42000, last_seen_at=monday_vietnam),
        DailyStudyTime(student_id=student.id, day=start - timedelta(days=1), seconds=600),
        DailyStudyTime(student_id=student.id, day=start, seconds=120),
        DailyStudyTime(student_id=student.id, day=start + timedelta(days=6), seconds=180),
        DailyStudyTime(student_id=student.id, day=start + timedelta(days=7), seconds=660),
    ])
    db.add_all(Submission(assignment_id=assignment.id, student_id=student.id, attempt_no=i,
                          status="graded", final_score=4, submitted_at=monday_vietnam,
                          graded_at=monday_vietnam) for i in range(1, 14))
    for attempt, outside in enumerate((monday_vietnam - timedelta(seconds=1), following_week), start=14):
        db.add(Submission(assignment_id=assignment.id, student_id=student.id, attempt_no=attempt,
                          status="graded", final_score=10, submitted_at=outside, graded_at=outside))
    db.commit()
    summary = weekly_summary(db, student.id, start)
    assert summary["minutes"] == 5
    assert summary["submitted_assignments"] == 1
    assert summary["attempts"] == 13
    assert summary["skills"][0]["count"] == 1
    assert summary["skills"][0]["avg"] == 4


def test_learning_progress_keeps_daily_seconds_when_same_lesson_is_revisited(db, student, monkeypatch):
    ensure_demo_unit(db)
    lesson = db.scalar(select(Lesson).where(Lesson.code == "U1-L1"))

    class Clock(datetime):
        now_utc = datetime(2026, 12, 20, 16, 59)

        @classmethod
        def utcnow(cls):
            return cls.now_utc

    monkeypatch.setattr(learning, "datetime", Clock)
    learning.add_progress(db, student, lesson.id, seconds=120, percent=60)
    Clock.now_utc = datetime(2026, 12, 20, 17, 1, tzinfo=timezone.utc).replace(tzinfo=None)
    assert learning.add_progress(db, student, lesson.id, seconds=120, percent=20) == {"seconds": 240, "percent": 60}
    assert learning.add_progress(db, student, lesson.id, seconds=60) == {"seconds": 300, "percent": 60}
    assert weekly_summary(db, student.id, date(2026, 12, 14))["minutes"] == 2
    assert weekly_summary(db, student.id, date(2026, 12, 21))["minutes"] == 3
