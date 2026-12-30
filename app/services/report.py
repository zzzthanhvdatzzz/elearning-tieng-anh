"""services/report.py — F13/F14: báo cáo học sinh, báo cáo lớp và báo cáo tuần thống nhất.

Quy ước dữ liệu thống nhất (V3):
- Mỗi bài giao chỉ lấy MỘT điểm chính thức theo `assignment.policy` (best | latest).
- Đếm riêng `submitted_assignments` (số bài đã nộp) và `attempts` (số lượt nộp).
- Tách tự luyện (`source='self'`) và đầu vào (`kind='placement'`) khỏi điểm lớp chính thức.
- Điểm kỹ năng và gợi ý ôn tập dùng kết quả chuyên môn TRƯỚC phạt muộn (BR8), có kiểm tra đủ bằng chứng.
"""
from __future__ import annotations

import csv
import io
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session as OrmSession

from app.models import (
    Assignment,
    AssignmentRecipient,
    Class,
    DailyStudyTime,
    Enrollment,
    Lesson,
    Progress,
    StudyEvent,
    Submission,
    Unit,
    User,
)
from app.services import assignments as asg_svc
from app.services.assignments import VIETNAM_TIME

SKILL_LABELS = {
    "grammar": "Ngữ pháp", "reading": "Đọc hiểu", "listening": "Nghe",
    "vocab": "Từ vựng", "phonetics": "Phát âm / Ngữ âm", "writing": "Viết",
    "speaking": "Nói", "mixed": "Tổng hợp",
}
PASS_MARK = 5.0
MIN_MCQ_EVIDENCE = 3


def _skill_scores_for_sub(db: OrmSession, sub: Submission, assignment: Assignment, lesson: Lesson | None) -> list[tuple[str, float, int]]:
    """Trả danh sách (skill, pre_penalty_score, question_count) của một bài nộp."""
    if (assignment.is_quiz or assignment.kind == "placement") and (sub.question_snapshot is not None or sub.answers):
        from app.services.practice import assigned_questions, snapshot_questions
        from app.services.scoring import auto_score

        questions = snapshot_questions(sub, assigned_questions(db, assignment) if sub.question_snapshot is None else [])
        outcomes = {a.question_id: a.is_correct for a in sub.answers}
        skill_answers: dict[str, list[bool]] = {}
        for q in questions:
            skill_answers.setdefault(q.skill, []).append(outcomes.get(q.id, False))
        out = [(skill, auto_score(sum(vals), len(vals)), len(vals)) for skill, vals in skill_answers.items()]
        if assignment.kind == "placement" and sub.teacher_score is not None:
            out.append(("writing", sub.teacher_score, 1))
        return out
    skill = assignment.kind if assignment.kind in SKILL_LABELS else (lesson.skill if lesson else "mixed")
    # Dùng điểm chuyên môn TRƯỚC phạt muộn nếu có (Ca 07).
    raw = sub.teacher_score if sub.teacher_score is not None else (
        sub.auto_score if sub.auto_score is not None else sub.final_score
    )
    if raw is None:
        return []
    return [(skill, float(raw), 1)]


def csv_safe(value: object) -> object:
    """Chặn CSV/Excel Formula Injection khi tên hoặc chuỗi bắt đầu bằng =, +, -, @, tab, CR."""
    if not isinstance(value, str):
        return value
    stripped = value.lstrip(" ")
    if stripped and stripped[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def skill_rows(
    db: OrmSession, student_id: int,
    period: tuple[datetime, datetime] | None = None, class_id: int | None = None,
) -> list[dict]:
    query = (
        select(Submission, Assignment, Lesson)
        .join(Assignment, Assignment.id == Submission.assignment_id)
        .outerjoin(Lesson, Lesson.id == Assignment.lesson_id)
        .outerjoin(
            AssignmentRecipient,
            (AssignmentRecipient.assignment_id == Assignment.id)
            & (AssignmentRecipient.student_id == Submission.student_id),
        )
        .where(
            Submission.student_id == student_id,
            Submission.status == "graded",
            Submission.final_score.is_not(None),
            Assignment.kind != "placement",
            Submission.id.not_in(select(Submission.credited_from_id).where(Submission.credited_from_id.is_not(None))),
            Assignment.status == "published",
            AssignmentRecipient.student_id.is_(None) | AssignmentRecipient.exempt.is_(False),
        )
    )
    if class_id is not None:
        query = query.where(Assignment.class_id == class_id)
    if period is not None:
        graded_at = func.coalesce(Submission.graded_at, Submission.submitted_at)
        query = query.where(graded_at >= period[0], graded_at < period[1])
    rows = db.execute(query.order_by(Submission.attempt_no.asc(), Submission.id.asc())).all()

    # Mỗi bài giao chỉ lấy một lượt đại diện theo policy của bài (Ca 06).
    grouped: dict[int, tuple[Assignment, Lesson | None, list[Submission]]] = {}
    for sub, assignment, lesson in rows:
        entry = grouped.get(assignment.id)
        if entry is None:
            grouped[assignment.id] = (assignment, lesson, [sub])
        else:
            entry[2].append(sub)

    buckets: dict[str, list[float]] = {}
    question_counts: dict[str, int] = {}
    for assignment, lesson, subs in grouped.values():
        chosen = asg_svc.official_submission(assignment, subs)
        if chosen is None:
            continue
        for skill, score, q_count in _skill_scores_for_sub(db, chosen, assignment, lesson):
            buckets.setdefault(skill, []).append(score)
            question_counts[skill] = question_counts.get(skill, 0) + q_count

    result = []
    for s, vals in sorted(buckets.items()):
        avg = round(sum(vals) / len(vals), 1)
        q_cnt = question_counts.get(s, len(vals))
        low_evidence = s not in ("writing", "speaking") and q_cnt < MIN_MCQ_EVIDENCE and len(vals) < 2
        result.append({
            "skill": s,
            "label": SKILL_LABELS.get(s, s),
            "avg": avg,
            "count": len(vals),
            "question_count": q_cnt,
            "low_evidence": low_evidence,
            "weak": (avg < PASS_MARK) and not low_evidence,
        })
    return result


def _minutes(db: OrmSession, student_id: int) -> int:
    rows = db.execute(select(Progress).where(Progress.student_id == student_id)).scalars()
    return round(sum(p.seconds for p in rows) / 60)


def _videos(db: OrmSession, student) -> dict:
    from app.services import video as video_svc

    try:
        s = video_svc.student_summary(db, student)
    except Exception:  # noqa: BLE001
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
    return [{"label": f"Tuần {i}", "minutes": round(value / 60)} for i, value in enumerate(seconds, start=1)]


def weekly_summary(db: OrmSession, student_id: int, start: date) -> dict:
    """Thống kê một tuần ISO theo giờ Việt Nam, tách rõ bài đã nộp vs lượt nộp vs bài được trả."""
    end = start + timedelta(weeks=1)
    start_utc, end_utc = (
        datetime.combine(day, time.min, tzinfo=VIETNAM_TIME)
        .astimezone(timezone.utc).replace(tzinfo=None)
        for day in (start, end)
    )
    skills = skill_rows(db, student_id, (start_utc, end_utc))

    week_subs = list(db.execute(
        select(Submission, Assignment)
        .join(Assignment, Assignment.id == Submission.assignment_id)
        .where(
            Submission.student_id == student_id,
            Submission.status.notin_(("reopened", "audio_removed")),
            Submission.submitted_at >= start_utc,
            Submission.submitted_at < end_utc,
            Assignment.source != "self",
            Assignment.kind != "placement",
        )
    ).all())
    submitted_assignment_ids = {a.id for _, a in week_subs}
    attempts = len(week_subs)

    graded_in_week = db.scalars(
        select(Submission.assignment_id)
        .join(Assignment, Assignment.id == Submission.assignment_id)
        .where(
            Submission.student_id == student_id,
            Submission.status == "graded",
            func.coalesce(Submission.graded_at, Submission.submitted_at) >= start_utc,
            func.coalesce(Submission.graded_at, Submission.submitted_at) < end_utc,
            Assignment.source != "self",
            Assignment.kind != "placement",
        )
    ).all()
    graded_assignment_ids = set(graded_in_week)

    # Kiểm tra bài đến hạn trong tuần và còn thiếu
    student = db.get(User, student_id)
    missing_due: list[str] = []
    due_count = 0
    due_submitted_count = 0
    if student is not None:
        for item in asg_svc.student_todo(db, student):
            dl = item["deadline"]
            if dl is not None and start_utc <= dl < end_utc and not item["exempt"]:
                due_count += 1
                if item["submitted"]:
                    due_submitted_count += 1
                else:
                    missing_due.append(item["assignment"].title)

    return {
        "start": start,
        "end": end - timedelta(days=1),
        "minutes": round(sum(row.seconds for row in _study_days(db, student_id, start, end)) / 60),
        "submitted_assignments": len(submitted_assignment_ids),
        "attempts": attempts,
        "submission_count": len(submitted_assignment_ids),
        "graded_assignments": len(graded_assignment_ids),
        "due_count": due_count,
        "due_submitted_count": due_submitted_count,
        "missing_due": missing_due,
        "skills": skills,
        "weakest": min((skill for skill in skills if skill["weak"]), key=lambda skill: (skill["avg"], skill["skill"]), default=None),
    }


def _submissions(db: OrmSession, student_id: int, limit: int = 12, class_id=None) -> list[dict]:
    rows = db.execute(
        select(Submission, Assignment)
        .join(Assignment, Assignment.id == Submission.assignment_id)
        .where(
            Submission.student_id == student_id,
            Assignment.kind != "placement",
            Submission.status != "reopened",
            Assignment.class_id == class_id if class_id is not None else True,
        )
        .order_by(Submission.submitted_at.desc(), Submission.id.desc())
        .limit(limit)
    ).all()
    return [{"submission": s, "assignment": a} for s, a in rows]


def student_report(db: OrmSession, student: User, class_id=None) -> dict:
    skills = skill_rows(db, student.id, class_id=class_id)
    scope = select(StudyEvent).where(StudyEvent.student_id == student.id, StudyEvent.class_id == class_id)
    scoped = list(db.scalars(scope)) if class_id is not None else []
    minutes = round(sum(r.seconds for r in scoped) / 60) if class_id is not None else _minutes(db, student.id)
    weeks = _weekly(db, student.id)
    if class_id is not None:
        first = week_start(datetime.now(VIETNAM_TIME).date()) - timedelta(weeks=5)
        seconds = [0] * 6
        for item in scoped:
            day = item.created_at.replace(tzinfo=timezone.utc).astimezone(VIETNAM_TIME).date()
            index = (day - first).days // 7
            if 0 <= index < 6:
                seconds[index] += item.seconds
        weeks = [{"label": f"Tuần {i}", "minutes": round(v / 60)} for i, v in enumerate(seconds, 1)]

    all_official_subs = list(db.execute(
        select(Submission, Assignment)
        .join(Assignment, Assignment.id == Submission.assignment_id)
        .where(
            Submission.student_id == student.id,
            Submission.status.notin_(("reopened", "audio_removed")),
            Assignment.source != "self",
            Assignment.kind != "placement",
            Assignment.class_id == class_id if class_id is not None else True,
        )
    ).all())
    submitted_assignments = len({a.id for _, a in all_official_subs})
    attempts = len(all_official_subs)
    todo_items = asg_svc.student_todo(db, student) if class_id is None else []
    overdue_missing = [t["assignment"].title for t in todo_items if t["overdue"]]
    weak = [s for s in skills if s["weak"]]
    return {
        "student": student,
        "skills": skills,
        "weakest": min(weak, key=lambda row: (row["avg"], row["skill"]), default=None),
        "minutes": minutes,
        "videos": _videos(db, student) if class_id is None else None,
        "weekly": weeks,
        "submissions": _submissions(db, student.id, class_id=class_id),
        "submitted_assignments": submitted_assignments,
        "attempts": attempts,
        "submitted_count": submitted_assignments,
        "overdue_missing": overdue_missing,
        "progress": db.execute(
            select(Progress).where(Progress.student_id == student.id, Progress.percent >= 100)
        ).scalars().all(),
    }


def _official_class_assignments(db: OrmSession, klass: Class) -> list[Assignment]:
    return list(db.scalars(
        select(Assignment).where(
            Assignment.class_id == klass.id,
            Assignment.kind != "placement",
            Assignment.source != "self",
            Assignment.status == "published",
        ).order_by(Assignment.created_at.desc(), Assignment.id.desc())
    ))


def class_report(db: OrmSession, klass: Class) -> dict:
    now = datetime.utcnow()
    students = list(db.scalars(
        select(User).join(Enrollment, Enrollment.student_id == User.id)
        .where(Enrollment.class_id == klass.id, Enrollment.status == "active")
        .order_by(User.full_name, User.email)
    ))
    assignments = _official_class_assignments(db, klass)
    assignment_ids = [a.id for a in assignments]

    recs_map: dict[tuple[int, int], AssignmentRecipient] = {}
    if assignment_ids:
        for r in db.scalars(select(AssignmentRecipient).where(AssignmentRecipient.assignment_id.in_(assignment_ids))):
            recs_map[(r.assignment_id, r.student_id)] = r

    subs_map: dict[tuple[int, int], list[Submission]] = {}
    if assignment_ids:
        for sub in db.scalars(
            select(Submission).where(Submission.assignment_id.in_(assignment_ids))
            .order_by(Submission.attempt_no.asc(), Submission.id.asc())
        ):
            subs_map.setdefault((sub.assignment_id, sub.student_id), []).append(sub)

    assignment_summary = []
    for a in assignments:
        a_counts = {
            "assignment_id": a.id, "title": a.title, "kind": a.kind, "policy": a.policy,
            "assigned": 0, "submitted": 0, "on_time": 0, "late": 0,
            "overdue_missing": 0, "awaiting_grade": 0, "graded": 0,
        }
        for s in students:
            rec = recs_map.get((a.id, s.id)) if a.source == "teacher" else None
            if a.source == "teacher" and rec is None:
                continue
            st = asg_svc.student_assignment_status(a, rec, subs_map.get((a.id, s.id), []), now)
            if st["exempt"]:
                continue
            a_counts["assigned"] += 1
            if st["submitted"]:
                a_counts["submitted"] += 1
                a_counts["on_time" if st["on_time"] else "late"] += 1
            elif st["overdue"]:
                a_counts["overdue_missing"] += 1
            if st["awaiting_grade"]:
                a_counts["awaiting_grade"] += 1
            elif st["official_score"] is not None:
                a_counts["graded"] += 1
        assignment_summary.append(a_counts)

    student_ids = [s.id for s in students]
    sec_map = dict(db.execute(
        select(StudyEvent.student_id, func.coalesce(func.sum(StudyEvent.seconds), 0))
        .where(StudyEvent.class_id == klass.id, StudyEvent.student_id.in_(student_ids) if student_ids else False)
        .group_by(StudyEvent.student_id)
    ).all()) if student_ids else {}

    rows = []
    for s in students:
        official_scores: list[float] = []
        submitted_assignments = 0
        total_attempts = 0
        overdue_missing = 0
        for a in assignments:
            rec = recs_map.get((a.id, s.id)) if a.source == "teacher" else None
            if a.source == "teacher" and rec is None:
                continue
            st = asg_svc.student_assignment_status(a, rec, subs_map.get((a.id, s.id), []), now)
            if st["exempt"]:
                continue
            if st["submitted"]:
                submitted_assignments += 1
                total_attempts += st["attempts_used"]
            elif st["overdue"]:
                overdue_missing += 1
            if st["official_score"] is not None:
                official_scores.append(st["official_score"])

        avg = round(sum(official_scores) / len(official_scores), 1) if official_scores else None
        reasons = []
        if avg is not None and avg < PASS_MARK:
            reasons.append(f"Điểm TB {avg}/10")
        if overdue_missing > 0:
            reasons.append(f"Thiếu {overdue_missing} bài quá hạn")
        rows.append({
            "student": s,
            "submitted_assignments": submitted_assignments,
            "attempts": total_attempts,
            "overdue_missing": overdue_missing,
            "avg": avg,
            "minutes": round((sec_map.get(s.id, 0) or 0) / 60),
            "reasons": reasons,
            "needs_help": bool(reasons),
        })

    lesson_rows = db.execute(select(Lesson.id, Lesson.title).join(Unit).where(
        Unit.grade == klass.grade).order_by(Unit.order_no, Lesson.order_no, Lesson.id)).all()
    counts = dict(db.execute(
        select(StudyEvent.lesson_id, func.count(func.distinct(StudyEvent.student_id)))
        .join(Enrollment, Enrollment.student_id == StudyEvent.student_id)
        .where(Enrollment.class_id == klass.id, Enrollment.status == "active",
               StudyEvent.class_id == klass.id, StudyEvent.percent >= 100)
        .group_by(StudyEvent.lesson_id)
    ).all())
    completion = [{"lesson_id": lid, "title": title, "done": counts.get(lid, 0), "total": len(students),
                   "percent": round(100 * counts.get(lid, 0) / len(students), 1) if students else None}
                  for lid, title in lesson_rows]
    with_score = [r["avg"] for r in rows if r["avg"] is not None]
    return {
        "klass": klass,
        "lesson_completion": completion,
        "assignment_summary": assignment_summary,
        "rows": sorted(rows, key=lambda r: (not r["needs_help"], r["avg"] is None, r["avg"] or 0)),
        "class_avg": round(sum(with_score) / len(with_score), 1) if with_score else None,
        "needs_help": [r for r in rows if r["needs_help"]],
        "missing_work": [r for r in rows if r["overdue_missing"] > 0],
        "students": len(rows),
    }


def class_csv(db: OrmSession, klass: Class) -> str:
    report = class_report(db, klass)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Học sinh", "Email", "Số bài đã nộp", "Số lượt nộp",
                     "Bài quá hạn chưa nộp", "Điểm trung bình", "Phút học"])
    for r in report["rows"]:
        writer.writerow([
            csv_safe(r["student"].full_name or ""), csv_safe(r["student"].email),
            r["submitted_assignments"], r["attempts"], r["overdue_missing"],
            r["avg"] if r["avg"] is not None else "", r["minutes"],
        ])
    return buf.getvalue()
