"""services/report.py — F13/F14: báo cáo học sinh và báo cáo lớp.

Quyết định ở Bảng 3.12: báo cáo TÍNH LẠI mỗi lần xem, không lưu bảng tổng hợp.
Đúng ở quy mô thử nghiệm, nhanh hơn việc phải đồng bộ job.
"""
from __future__ import annotations

import csv
import io
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session as OrmSession

from app.models import (
    Assignment,
    Class,
    DailyStudyTime,
    Enrollment,
    Lesson,
    Progress,
    RubricScore,
    Submission,
    User,
)
from app.services.assignments import VIETNAM_TIME

SKILL_LABELS = {
    "grammar": "Ngữ pháp", "reading": "Đọc hiểu", "listening": "Nghe",
    "vocab": "Từ vựng", "writing": "Viết", "speaking": "Nói", "mixed": "Tổng hợp",
}
PASS_MARK = 5.0


def _skill_rows(db: OrmSession, student_id: int,
                period: tuple[datetime, datetime] | None = None) -> list[dict]:
    query = (
        select(Submission, Assignment, Lesson)
        .join(Assignment, Assignment.id == Submission.assignment_id)
        .outerjoin(Lesson, Lesson.id == Assignment.lesson_id)
        .where(Submission.student_id == student_id, Submission.final_score.is_not(None))
    )
    if period is not None:
        graded_at = func.coalesce(Submission.graded_at, Submission.submitted_at)
        query = query.where(graded_at >= period[0], graded_at < period[1])
    rows = db.execute(query).all()

    buckets: dict[str, list[float]] = {}
    for sub, assignment, lesson in rows:
        skill = "writing" if assignment.kind == "writing" else (lesson.skill if lesson else "mixed")
        buckets.setdefault(skill, []).append(sub.final_score)
    return [
        {"skill": s, "label": SKILL_LABELS.get(s, s),
         "avg": round(sum(v) / len(v), 1), "count": len(v),
         "weak": (sum(v) / len(v)) < PASS_MARK}
        for s, v in sorted(buckets.items())
    ]


def _minutes(db: OrmSession, student_id: int) -> int:
    rows = db.execute(select(Progress).where(Progress.student_id == student_id)).scalars()
    return round(sum(p.seconds for p in rows) / 60)


def _videos(db: OrmSession, student) -> dict:
    """Video đã xem — nối bảng video_progress vào báo cáo (trước đây dữ liệu nằm chết)."""
    from app.services import video as video_svc

    try:
        s = video_svc.student_summary(db, student)
    except Exception:  # noqa: BLE001 - báo cáo không được chết vì phần phụ
        return {"videos_total": 0, "videos_completed": 0, "watched_seconds": 0, "percent": 0}
    return {k: s[k] for k in ("videos_total", "videos_completed", "watched_seconds", "percent")}


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _study_days(db: OrmSession, student_id: int, start: date, end: date):
    return db.scalars(select(DailyStudyTime).where(
        DailyStudyTime.student_id == student_id, DailyStudyTime.day >= start, DailyStudyTime.day < end,
    ))


def _weekly(db: OrmSession, student_id: int, weeks: int = 6) -> list[dict]:
    today = datetime.now(VIETNAM_TIME).date()
    first = week_start(today) - timedelta(weeks=weeks - 1)
    seconds = [0] * weeks
    for row in _study_days(db, student_id, first, today + timedelta(days=1)):
        seconds[(row.day - first).days // 7] += row.seconds
    return [{"label": f"tuần {i}", "minutes": round(value / 60)} for i, value in enumerate(seconds, start=1)]


def weekly_summary(db: OrmSession, student_id: int, start: date) -> dict:
    """Thống kê một tuần ISO theo giờ Việt Nam, từ thứ Hai đến hết Chủ nhật."""
    end = start + timedelta(weeks=1)
    start_utc, end_utc = (
        datetime.combine(day, time.min, tzinfo=VIETNAM_TIME)
        .astimezone(timezone.utc).replace(tzinfo=None)
        for day in (start, end)
    )
    skills = _skill_rows(db, student_id, (start_utc, end_utc))
    return {
        "minutes": round(sum(row.seconds for row in _study_days(db, student_id, start, end)) / 60),
        "submission_count": db.scalar(select(func.count()).select_from(Submission).where(
            Submission.student_id == student_id, Submission.submitted_at >= start_utc,
            Submission.submitted_at < end_utc,
        )),
        "skills": skills,
        "weakest": min((skill for skill in skills if skill["weak"]), key=lambda skill: skill["avg"], default=None),
    }


def _submissions(db: OrmSession, student_id: int, limit: int = 12) -> list[dict]:
    rows = db.execute(
        select(Submission, Assignment)
        .join(Assignment, Assignment.id == Submission.assignment_id)
        .where(Submission.student_id == student_id)
        .order_by(Submission.submitted_at.desc())
        .limit(limit)
    ).all()
    return [{"submission": s, "assignment": a} for s, a in rows]


def student_report(db: OrmSession, student: User) -> dict:
    skills = _skill_rows(db, student.id)
    weak = [s for s in skills if s["weak"]]
    return {
        "student": student,
        "skills": skills,
        "weakest": weak[0] if weak else None,
        "minutes": _minutes(db, student.id),
        "videos": _videos(db, student),
        "weekly": _weekly(db, student.id),
        "submissions": _submissions(db, student.id),
        "progress": db.execute(
            select(Progress).where(Progress.student_id == student.id,
                                   Progress.percent >= 100)
        ).scalars().all(),
    }


def class_report(db: OrmSession, klass: Class) -> dict:
    students = db.execute(
        select(User).join(Enrollment, Enrollment.student_id == User.id)
        .where(Enrollment.class_id == klass.id, Enrollment.status == "active")
    ).scalars().all()

    rows = []
    for s in students:
        subs = db.execute(
            select(Submission).join(Assignment, Assignment.id == Submission.assignment_id)
            .where(Assignment.class_id == klass.id, Submission.student_id == s.id,
                   Submission.final_score.is_not(None))
        ).scalars().all()
        scores = [x.final_score for x in subs]
        avg = round(sum(scores) / len(scores), 1) if scores else None
        rows.append({
            "student": s,
            "attempts": len(subs),
            "avg": avg,
            "minutes": _minutes(db, s.id),
            "needs_help": avg is not None and avg < PASS_MARK,
        })

    with_score = [r["avg"] for r in rows if r["avg"] is not None]
    return {
        "klass": klass,
        "rows": sorted(rows, key=lambda r: (r["avg"] is None, r["avg"] or 0)),
        "class_avg": round(sum(with_score) / len(with_score), 1) if with_score else None,
        "needs_help": [r for r in rows if r["needs_help"]],
        "students": len(rows),
    }


def class_csv(db: OrmSession, klass: Class) -> str:
    report = class_report(db, klass)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Học sinh", "Email", "CEFR", "Số bài đã nộp", "Điểm trung bình", "Phút học"])
    for r in report["rows"]:
        writer.writerow([
            r["student"].full_name or "", r["student"].email, r["student"].cefr_level or "",
            r["attempts"], r["avg"] if r["avg"] is not None else "", r["minutes"],
        ])
    return buf.getvalue()
