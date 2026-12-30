"""services/monthly_report.py — V4: tổng hợp báo cáo tháng theo lịch Việt Nam & dựng mẫu email phụ huynh.

Quy tắc chốt (DE_XUAT_PHU_HUYNH_VA_HOC_LIEU.md §2):
- Chốt theo tháng lịch tại Việt Nam (UTC+7), gửi lúc 07:00 ngày 1 tháng kế tiếp.
- Mẫu số = bài chính thức giao cho đúng em có hạn hiệu lực (hạn riêng nếu có) trong tháng;
  loại trừ bài miễn, thu hồi, đầu vào và tự luyện; bài không hạn hiển thị riêng.
- Một bài nộp 3 lần vẫn chỉ đếm là 1 bài; bài chờ chấm tách khỏi chưa nộp và không tính 0.
- Bài tháng trước được trả điểm trong tháng này hiện ở mục "Phản hồi mới".
- Tách kết quả bài giao vs tự luyện; kỹ năng thiếu bằng chứng ghi "Chưa đủ dữ liệu".
"""
from __future__ import annotations

import calendar
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session as OrmSession

from app.models import (
    Assignment,
    AssignmentRecipient,
    Class,
    DailyStudyTime,
    FamilyContact,
    Lesson,
    Submission,
    TeacherMonthlyNote,
    User,
)
from app.services import assignments as asg_svc
from app.services import report as report_svc
from app.services.assignments import VIETNAM_TIME
from app.services.placement import active_class


def previous_month_key(now_utc: datetime | None = None) -> str:
    """Tháng lịch vừa kết thúc theo giờ Việt Nam (có hiệu lực sau 07:00 ngày 1 tháng mới)."""
    now = now_utc or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    effective_day = (now.astimezone(VIETNAM_TIME) - timedelta(hours=7)).date()
    first_of_this_month = effective_day.replace(day=1)
    last_of_prev = first_of_this_month - timedelta(days=1)
    return f"{last_of_prev.year:04d}-{last_of_prev.month:02d}"


def shift_month_key(month_key: str, delta_months: int) -> str:
    year, month = map(int, month_key.split("-"))
    total = year * 12 + (month - 1) + delta_months
    return f"{total // 12:04d}-{(total % 12) + 1:02d}"


def month_bounds_utc(month_key: str) -> tuple[datetime, datetime, date, date]:
    year, month = map(int, month_key.split("-"))
    last_day = calendar.monthrange(year, month)[1]
    start_vn = date(year, month, 1)
    end_vn = date(year, month, last_day)
    next_vn = end_vn + timedelta(days=1)
    start_utc = datetime.combine(start_vn, time.min, tzinfo=VIETNAM_TIME).astimezone(timezone.utc).replace(tzinfo=None)
    end_utc = datetime.combine(next_vn, time.min, tzinfo=VIETNAM_TIME).astimezone(timezone.utc).replace(tzinfo=None)
    return start_utc, end_utc, start_vn, end_vn


def _format_minutes(minutes: int) -> str:
    if minutes <= 0:
        return "chưa ghi nhận thời gian học trong tháng"
    hours, mins = divmod(minutes, 60)
    if hours and mins:
        return f"{hours} giờ {mins} phút"
    if hours:
        return f"{hours} giờ"
    return f"{mins} phút"


def _skill_rows_filtered(
    db: OrmSession, student_id: int, start_utc: datetime, end_utc: datetime,
    *, official_only: bool, class_id: int | None = None,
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
            Assignment.status == "published",
            Assignment.kind != "placement",
            AssignmentRecipient.student_id.is_(None) | AssignmentRecipient.exempt.is_(False),
            func.coalesce(Submission.graded_at, Submission.submitted_at) >= start_utc,
            func.coalesce(Submission.graded_at, Submission.submitted_at) < end_utc,
        )
    )
    if official_only:
        query = query.where(Assignment.source != "self")
    else:
        query = query.where(Assignment.source == "self")
    if class_id is not None:
        query = query.where(Assignment.class_id == class_id)

    rows = db.execute(query.order_by(Submission.attempt_no.asc(), Submission.id.asc())).all()
    grouped: dict[int, tuple[Assignment, Lesson | None, list[Submission]]] = {}
    for sub, asg, lesson in rows:
        entry = grouped.get(asg.id)
        if entry is None:
            grouped[asg.id] = (asg, lesson, [sub])
        else:
            entry[2].append(sub)

    buckets: dict[str, list[float]] = {}
    q_counts: dict[str, int] = {}
    for asg, lesson, subs in grouped.values():
        chosen = asg_svc.official_submission(asg, subs)
        if chosen is None:
            continue
        for skill, score, q_cnt in report_svc._skill_scores_for_sub(db, chosen, asg, lesson):
            # Không suy ra điểm nói từ trắc nghiệm ngữ âm
            if skill == "speaking" and asg.kind != "speaking":
                continue
            if skill == "writing" and asg.kind != "writing":
                continue
            buckets.setdefault(skill, []).append(score)
            q_counts[skill] = q_counts.get(skill, 0) + q_cnt

    out = []
    for skill, vals in sorted(buckets.items()):
        avg = round(sum(vals) / len(vals), 1)
        q_cnt = q_counts.get(skill, len(vals))
        low_evidence = skill not in ("writing", "speaking") and q_cnt < report_svc.MIN_MCQ_EVIDENCE and len(vals) < 2
        out.append({
            "skill": skill,
            "label": report_svc.SKILL_LABELS.get(skill, skill),
            "avg": avg,
            "count": len(vals),
            "question_count": q_cnt,
            "low_evidence": low_evidence,
            "weak": (avg < report_svc.PASS_MARK) and not low_evidence,
        })
    return out


def monthly_summary(
    db: OrmSession, student: User, month_key: str, *, class_id: int | None = None,
) -> dict:
    start_utc, end_utc, start_vn, end_vn = month_bounds_utc(month_key)
    klass = db.get(Class, class_id) if class_id else active_class(db, student.id)
    target_class_id = klass.id if klass else class_id

    stmt = select(Assignment).where(
        Assignment.status == "published",
        Assignment.source != "self",
        Assignment.kind != "placement",
    )
    if target_class_id is not None:
        stmt = stmt.where(Assignment.class_id == target_class_id)
    assignments = list(db.scalars(stmt.order_by(Assignment.deadline.is_(None), Assignment.deadline, Assignment.id)))

    due_total = submitted_due = on_time_due = late_due = missing_due = 0
    awaiting_grade_due = needs_revision_due = total_attempts_due = 0
    no_deadline_total = no_deadline_submitted = 0
    graded_scores_due: list[float] = []
    missing_items: list[dict] = []
    new_feedback: list[dict] = []
    now_utc = datetime.utcnow()

    for asg in assignments:
        rec = asg_svc.recipient_of(db, asg.id, student.id) if asg.source == "teacher" else None
        if asg.source == "teacher" and (rec is None or rec.exempt):
            continue
        eff_dl = rec.deadline if (rec and rec.deadline is not None) else asg.deadline
        all_subs = list(db.scalars(
            select(Submission)
            .where(Submission.assignment_id == asg.id, Submission.student_id == student.id)
            .order_by(Submission.attempt_no.asc(), Submission.id.asc())
        ))
        valid = asg_svc.valid_submissions(all_subs)
        subs_by_cutoff = [s for s in valid if s.submitted_at < end_utc]

        if eff_dl is None:
            if asg.created_at < end_utc:
                no_deadline_total += 1
                if subs_by_cutoff:
                    no_deadline_submitted += 1
            continue

        # Bài của tháng trước nhưng được giáo viên trả điểm trong tháng này → "Phản hồi mới"
        if eff_dl < start_utc:
            graded_now = [
                s for s in valid
                if s.status == "graded" and s.final_score is not None
                and s.graded_at is not None and start_utc <= s.graded_at < end_utc
            ]
            if graded_now:
                off = asg_svc.official_submission(asg, valid)
                new_feedback.append({
                    "assignment_id": asg.id,
                    "title": asg.title,
                    "kind": asg.kind,
                    "score": off.final_score if off else graded_now[-1].final_score,
                })
            continue

        if not (start_utc <= eff_dl < end_utc):
            continue

        due_total += 1
        if subs_by_cutoff:
            submitted_due += 1
            total_attempts_due += len(subs_by_cutoff)
            if subs_by_cutoff[0].submitted_at <= eff_dl:
                on_time_due += 1
            else:
                late_due += 1
            if any(s.status == "awaiting_teacher" for s in subs_by_cutoff):
                awaiting_grade_due += 1
            else:
                off = asg_svc.official_submission(asg, subs_by_cutoff)
                if off is not None and off.final_score is not None:
                    graded_scores_due.append(off.final_score)
            if rec and rec.revision_after is not None and subs_by_cutoff[-1].attempt_no <= rec.revision_after:
                needs_revision_due += 1
        else:
            missing_due += 1
            # Chỉ nêu hạn nộp muộn nếu thực sự còn trong ngưỡng nộp muộn (≤ 3 ngày) hoặc có gia hạn tương lai
            grace_end = eff_dl + timedelta(days=3)
            still_open = now_utc <= grace_end
            missing_items.append({
                "assignment_id": asg.id,
                "title": asg.title,
                "kind": asg.kind,
                "deadline_label": asg_svc.deadline_label(eff_dl),
                "late_window_open": still_open,
                "late_until_label": asg_svc.deadline_label(grace_end) if still_open else None,
            })

    # Thời gian học ghi nhận theo lịch Việt Nam trong tháng
    study_sec = db.scalar(
        select(func.coalesce(func.sum(DailyStudyTime.seconds), 0)).where(
            DailyStudyTime.student_id == student.id,
            DailyStudyTime.day >= start_vn,
            DailyStudyTime.day <= end_vn,
        )
    ) or 0
    minutes = round(study_sec / 60)

    # Kỹ năng chính thức + so sánh tháng trước khi cả hai tháng đều đủ bằng chứng
    official_skills = _skill_rows_filtered(db, student.id, start_utc, end_utc, official_only=True, class_id=target_class_id)
    prev_key = shift_month_key(month_key, -1)
    p_start, p_end, _, _ = month_bounds_utc(prev_key)
    prev_skills = {
        s["skill"]: s
        for s in _skill_rows_filtered(db, student.id, p_start, p_end, official_only=True, class_id=target_class_id)
        if not s["low_evidence"]
    }
    for s in official_skills:
        prev = prev_skills.get(s["skill"])
        s["delta"] = round(s["avg"] - prev["avg"], 1) if (prev and not s["low_evidence"]) else None

    self_skills = _skill_rows_filtered(db, student.id, start_utc, end_utc, official_only=False, class_id=target_class_id)
    self_attempts = db.scalar(
        select(func.count(Submission.id))
        .join(Assignment, Assignment.id == Submission.assignment_id)
        .where(
            Submission.student_id == student.id,
            Assignment.source == "self",
            Submission.submitted_at >= start_utc,
            Submission.submitted_at < end_utc,
        )
    ) or 0

    note_row = (
        db.scalar(select(TeacherMonthlyNote).where(
            TeacherMonthlyNote.class_id == target_class_id,
            TeacherMonthlyNote.student_id == student.id,
            TeacherMonthlyNote.month_key == month_key,
        ))
        if target_class_id is not None else None
    )

    avg_score = round(sum(graded_scores_due) / len(graded_scores_due), 1) if graded_scores_due else None
    weakest = min((s for s in official_skills if s["weak"]), key=lambda s: (s["avg"], s["skill"]), default=None)
    strongest = max((s for s in official_skills if not s["low_evidence"]), key=lambda s: (s["avg"], s["count"]), default=None)

    return {
        "month_key": month_key,
        "period_start": start_vn.strftime("%d/%m/%Y"),
        "period_end": end_vn.strftime("%d/%m/%Y"),
        "class_name": klass.name if klass else "",
        "due_total": due_total,
        "submitted_due": submitted_due,
        "total_attempts_due": total_attempts_due,
        "on_time_due": on_time_due,
        "late_due": late_due,
        "missing_due": missing_due,
        "awaiting_grade_due": awaiting_grade_due,
        "needs_revision_due": needs_revision_due,
        "no_deadline_total": no_deadline_total,
        "no_deadline_submitted": no_deadline_submitted,
        "graded_count": len(graded_scores_due),
        "avg_score": avg_score,
        "minutes": minutes,
        "minutes_label": _format_minutes(minutes),
        "missing_items": missing_items,
        "new_feedback": new_feedback,
        "official_skills": official_skills,
        "self_practice": {"attempts": int(self_attempts), "skills": self_skills},
        "weakest": weakest,
        "strongest": strongest,
        "teacher_note": note_row.note.strip() if note_row and note_row.note else "",
        "teacher_action_tip": note_row.action_tip.strip() if note_row and note_row.action_tip else "",
    }


def render_monthly_email(
    db: OrmSession, contact: FamilyContact, student: User, month_key: str,
    *, action_token: str = "",
) -> tuple[str, str, dict]:
    from app.services.family_contacts import public_web_base

    year, month = map(int, month_key.split("-"))
    summary = monthly_summary(db, student, month_key, class_id=contact.class_id)
    student_name = student.full_name or student.email
    class_part = f", lớp {summary['class_name']}" if summary["class_name"] else ""
    subject = f"EnglishHub · Tổng kết học tập tháng {month:02d}/{year} — {student_name}"

    lines = [
        f"EnglishHub · Tổng kết học tập tháng {month:02d}/{year}",
        f"Kính gửi {contact.parent_name or contact.relation} của em {student_name}{class_part}.",
        f"Kỳ tổng hợp: {summary['period_start']} – {summary['period_end']} (theo giờ Việt Nam).",
        "",
    ]

    if summary["due_total"] == 0:
        lines.append("Trong tháng này, lớp không có bài tập chính thức đến hạn cho em.")
    else:
        summary_line = (
            f"Trong {summary['due_total']} bài đến hạn, con đã nộp {summary['submitted_due']} bài "
            f"(gồm {summary['on_time_due']} bài đúng hạn và {summary['late_due']} bài nộp muộn)."
        )
        lines.append(summary_line)
        if summary["awaiting_grade_due"] > 0:
            lines.append(
                f"Trong các bài đã nộp có {summary['awaiting_grade_due']} bài đang chờ giáo viên chấm "
                "(chưa tính điểm, không tính 0)."
            )
        if summary["needs_revision_due"] > 0:
            lines.append(f"Có {summary['needs_revision_due']} bài giáo viên yêu cầu con sửa và nộp lại.")
        if summary["avg_score"] is not None:
            lines.append(f"Điểm trung bình các bài đã trả ({summary['graded_count']} bài): {summary['avg_score']}/10.")

    if summary["no_deadline_total"] > 0:
        lines.append(
            f"Bài chính thức không đặt hạn: đã nộp {summary['no_deadline_submitted']}/{summary['no_deadline_total']} bài."
        )
    lines.append(f"Thời gian học ghi nhận trong tháng: {summary['minutes_label']}.")
    lines.append("")

    if summary["missing_items"]:
        lines.append(f"Bài còn thiếu ({len(summary['missing_items'])}):")
        for item in summary["missing_items"][:6]:
            extra = f" (còn hạn nộp muộn đến {item['late_until_label']})" if item["late_window_open"] else ""
            lines.append(f"  - {item['title']}{extra}")
        lines.append("")

    if summary["new_feedback"]:
        lines.append("Phản hồi mới (bài kỳ trước được trả điểm trong tháng này):")
        for fb in summary["new_feedback"][:5]:
            lines.append(f"  - {fb['title']}: {fb['score']}/10")
        lines.append("")

    if summary["official_skills"]:
        lines.append("Kết quả theo kỹ năng (bài giao chính thức, trước phạt muộn):")
        for s in summary["official_skills"]:
            if s["low_evidence"]:
                lines.append(f"  - {s['label']}: Chưa đủ dữ liệu ({s['count']} bài)")
            else:
                delta = ""
                if s["delta"] is not None:
                    sign = "+" if s["delta"] >= 0 else ""
                    delta = f" (so với tháng trước: {sign}{s['delta']})"
                lines.append(f"  - {s['label']}: {s['avg']}/10 ({s['count']} bài){delta}")
        lines.append("")
    else:
        lines.append("Kết quả theo kỹ năng: Chưa đủ dữ liệu bài giao được chấm trong tháng.")
        lines.append("")

    if summary["self_practice"]["attempts"] > 0:
        lines.append(
            f"Hoạt động tự luyện (tách riêng bài giao): con đã tự luyện {summary['self_practice']['attempts']} lượt trong tháng."
        )
        lines.append("")

    if summary["teacher_note"]:
        lines.append(f"Nhận xét của giáo viên: {summary['teacher_note']}")
    elif summary["strongest"] and summary["strongest"]["avg"] >= 7.0:
        lines.append(
            f"Điểm tích cực: Con đạt kết quả tốt ở phần {summary['strongest']['label']} "
            f"({summary['strongest']['avg']}/10 qua {summary['strongest']['count']} bài đã chấm)."
        )

    tip = summary["teacher_action_tip"]
    if not tip:
        if summary["missing_items"]:
            first = summary["missing_items"][0]
            tip = f"Nhắc con hoàn thành sớm bài còn thiếu: {first['title']}."
        elif summary["weakest"]:
            tip = f"Khuyến khích con dành 10–15 phút mỗi ngày tự ôn thêm phần {summary['weakest']['label']}."
        else:
            tip = "Duy trì thói quen xem bài học và hoàn thành bài đúng hạn cùng lớp."
    lines.append(f"Gia đình có thể hỗ trợ: {tip}")
    lines.append("")

    base = public_web_base()
    if action_token:
        lines.append(f"Báo nhầm người: {base}/family/wrong-person?token={action_token}")
        lines.append(f"Dừng nhận báo cáo cho học sinh này: {base}/family/unsubscribe?token={action_token}")
    else:
        lines.append("Liên hệ giáo viên phụ trách lớp · Báo nhầm người · Dừng nhận báo cáo cho học sinh này")
    lines += ["", "Trân trọng,", "EnglishHub — Giáo viên bộ môn Tiếng Anh"]
    return subject, "\n".join(lines), summary
