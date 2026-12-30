"""services/classwork.py — quản lý từng bài giao, ngoại lệ cá nhân, giao bù, nhắc nộp và phân tích câu hỏi."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session as OrmSession

from app.models import (
    Answer,
    Assignment,
    AssignmentRecipient,
    Class,
    Enrollment,
    Submission,
    User,
)
from app.services import assignments as asg_svc
from app.services import audit, grading, notify, practice


def _active_roster(db: OrmSession, klass: Class) -> list[User]:
    return list(db.scalars(
        select(User).join(Enrollment, Enrollment.student_id == User.id)
        .where(Enrollment.class_id == klass.id, Enrollment.status == "active")
        .order_by(User.full_name, User.email)
    ))


def _recipients_for_assignment(db: OrmSession, assignment: Assignment, klass: Class) -> list[tuple[User, AssignmentRecipient | None]]:
    if assignment.source == "teacher":
        rows = db.execute(
            select(User, AssignmentRecipient)
            .join(AssignmentRecipient, AssignmentRecipient.student_id == User.id)
            .where(AssignmentRecipient.assignment_id == assignment.id)
            .order_by(User.full_name, User.email)
        ).all()
        return [(u, rec) for u, rec in rows]
    return [(u, None) for u in _active_roster(db, klass)]


def class_assignments_overview(db: OrmSession, klass: Class) -> list[dict]:
    """Danh sách bài đã giao của lớp (không bao gồm tự luyện source='self')."""
    assignments = list(db.scalars(
        select(Assignment)
        .where(Assignment.class_id == klass.id, Assignment.kind != "placement", Assignment.source != "self")
        .order_by(Assignment.created_at.desc(), Assignment.id.desc())
    ))
    roster_ids = {u.id for u in _active_roster(db, klass)}
    out = []
    for a in assignments:
        if a.source == "teacher":
            recs = list(db.scalars(select(AssignmentRecipient).where(AssignmentRecipient.assignment_id == a.id)))
            active_recs = [r for r in recs if not r.exempt]
            target_ids = {r.student_id for r in active_recs}
        else:
            target_ids = roster_ids
        subs = list(db.scalars(
            select(Submission).where(
                Submission.assignment_id == a.id,
                Submission.status.notin_(("reopened", "audio_removed")),
            )
        ))
        submitted_ids = {s.student_id for s in subs if s.student_id in target_ids}
        out.append({
            "id": a.id,
            "title": a.title,
            "kind": a.kind,
            "source": a.source,
            "lesson_id": a.lesson_id,
            "standalone_practice": a.standalone_practice,
            "deadline": asg_svc.deadline_iso(a.deadline),
            "max_attempts": a.max_attempts,
            "status": a.status,
            "policy": a.policy,
            "instructions": a.instructions,
            "hide_answers": a.review_after_last_attempt,
            "assigned_count": len(target_ids),
            "submitted_count": len(submitted_ids),
        })
    return out


def _item_analysis(db: OrmSession, assignment: Assignment, first_subs: list[Submission]) -> list[dict]:
    if not assignment.is_quiz or not first_subs:
        return []
    questions = practice.assigned_questions(db, assignment)
    sub_ids = [s.id for s in first_subs]
    answers = list(db.scalars(select(Answer).where(Answer.submission_id.in_(sub_ids))))
    by_sub: dict[int, dict[int, bool]] = {}
    for ans in answers:
        by_sub.setdefault(ans.submission_id, {})[ans.question_id] = bool(ans.is_correct)
    total = len(first_subs)
    out = []
    for idx, q in enumerate(questions, start=1):
        correct = sum(1 for sid in sub_ids if by_sub.get(sid, {}).get(q.id, False))
        wrong = total - correct
        out.append({
            "order": idx,
            "question_id": q.id,
            "prompt": q.prompt,
            "skill": q.skill,
            "correct": correct,
            "wrong": wrong,
            "total": total,
            "wrong_rate": round(100 * wrong / total, 1),
        })
    return sorted(out, key=lambda r: (-r["wrong_rate"], r["order"]))


def assignment_detail(db: OrmSession, klass: Class, assignment_id: int) -> dict | None:
    assignment = db.scalar(select(Assignment).where(
        Assignment.id == assignment_id, Assignment.class_id == klass.id,
        Assignment.source != "self", Assignment.kind != "placement",
    ))
    if assignment is None:
        return None

    now = datetime.utcnow()
    pairs = _recipients_for_assignment(db, assignment, klass)
    all_subs = list(db.scalars(
        select(Submission).where(Submission.assignment_id == assignment.id)
        .order_by(Submission.attempt_no.asc(), Submission.id.asc())
    ))
    subs_by_student: dict[int, list[Submission]] = {}
    for s in all_subs:
        subs_by_student.setdefault(s.student_id, []).append(s)

    rows = []
    counts = {
        "assigned": 0, "exempt": 0, "submitted": 0, "on_time": 0, "late": 0,
        "missing": 0, "overdue_missing": 0, "custom_deadline": 0, "custom_attempts": 0,
        "graded": 0, "awaiting_grade": 0, "needs_revision": 0, "oldest_wait_hours": 0,
    }
    first_subs: list[Submission] = []
    recipient_ids = set()
    for user, rec in pairs:
        recipient_ids.add(user.id)
        st = asg_svc.student_assignment_status(assignment, rec, subs_by_student.get(user.id, []), now)
        valid = asg_svc.valid_submissions(subs_by_student.get(user.id, []))
        if valid:
            first_subs.append(valid[0])
        if st["exempt"]:
            counts["exempt"] += 1
        else:
            counts["assigned"] += 1
            if st["has_custom_deadline"]:
                counts["custom_deadline"] += 1
            if st["has_custom_attempts"]:
                counts["custom_attempts"] += 1
            if st["submitted"]:
                counts["submitted"] += 1
                if st["on_time"]:
                    counts["on_time"] += 1
                else:
                    counts["late"] += 1
            else:
                counts["missing"] += 1
                if st["overdue"]:
                    counts["overdue_missing"] += 1
            if st["needs_revision"]:
                counts["needs_revision"] += 1
            if st["awaiting_grade"]:
                counts["awaiting_grade"] += 1
            elif st["official_score"] is not None:
                counts["graded"] += 1

        pending_sub = next((s for s in reversed(valid) if s.status == "awaiting_teacher"), None)
        wait_h = grading.wait_hours(pending_sub) if pending_sub else 0
        if wait_h > counts["oldest_wait_hours"]:
            counts["oldest_wait_hours"] = wait_h

        latest = valid[-1] if valid else st["last"]
        rows.append({
            "student_id": user.id,
            "name": user.full_name or user.email,
            "email": user.email,
            "state": st["state"],
            "credited": st["credited"],
            "attempts_used": st["attempts_used"],
            "max_attempts": st["max_attempts"],
            "deadline": asg_svc.deadline_iso(st["deadline"]),
            "has_custom_deadline": st["has_custom_deadline"],
            "has_custom_attempts": st["has_custom_attempts"],
            "exempt": st["exempt"],
            "revision_after": st["revision_after"],
            "official_score": st["official_score"],
            "latest_score": st["latest_score"],
            "on_time": st["on_time"],
            "late_days": latest.late_days if latest else 0,
            "submitted_at": asg_svc.deadline_iso(valid[0].submitted_at) if valid else None,
            "latest_submission_id": latest.id if latest else None,
            "pending_submission_id": pending_sub.id if pending_sub else None,
            "wait_hours": wait_h,
        })

    unassigned = [
        {"id": u.id, "name": u.full_name or u.email, "email": u.email}
        for u in _active_roster(db, klass)
        if assignment.source == "teacher" and u.id not in recipient_ids
    ]
    return {
        "assignment": {
            "id": assignment.id,
            "title": assignment.title,
            "kind": assignment.kind,
            "source": assignment.source,
            "status": assignment.status,
            "policy": assignment.policy,
            "lesson_id": assignment.lesson_id,
            "standalone_practice": assignment.standalone_practice,
            "deadline": asg_svc.deadline_iso(assignment.deadline),
            "max_attempts": assignment.max_attempts,
            "instructions": assignment.instructions,
            "hide_answers": assignment.review_after_last_attempt,
        },
        "summary": counts,
        "recipients": rows,
        "unassigned": unassigned,
        "item_analysis": _item_analysis(db, assignment, first_subs),
    }


def add_recipients(
    db: OrmSession, teacher: User, klass: Class, assignment_id: int,
    student_ids: list[int], deadline: datetime | None = None, max_attempts: int | None = None,
) -> tuple[int, str | None]:
    assignment = db.scalar(select(Assignment).where(
        Assignment.id == assignment_id, Assignment.class_id == klass.id, Assignment.source == "teacher",
    ))
    if assignment is None:
        return 0, "Chỉ giao bù được cho bài do giáo viên phát hành."
    if assignment.status != "published":
        return 0, "Bài giao đã thu hồi, không thể giao bù."
    if deadline is not None and deadline <= datetime.utcnow():
        return 0, "Hạn nộp giao bù phải ở tương lai."
    if max_attempts is not None and not 1 <= max_attempts <= 100:
        return 0, "Số lượt làm phải từ 1 đến 100."

    active = {u.id for u in _active_roster(db, klass)}
    unique_ids = list(dict.fromkeys(student_ids))
    if not unique_ids or not set(unique_ids) <= active:
        return 0, "Hãy chọn học sinh đang học trong lớp."

    added = 0
    new_ids = []
    for sid in unique_ids:
        if db.get(AssignmentRecipient, (assignment.id, sid)) is not None:
            continue
        db.add(AssignmentRecipient(
            assignment_id=assignment.id, student_id=sid,
            deadline=deadline, max_attempts=max_attempts,
        ))
        added += 1
        new_ids.append(sid)

    if added == 0:
        return 0, "Các học sinh đã có trong danh sách bài giao này."
    eff = deadline or assignment.deadline
    due = asg_svc.deadline_label(eff) if eff else "không có hạn"
    notify.push_many(
        db, new_ids, f"Bài giao bù: {assignment.title[:120]}",
        f"Hạn nộp: {due}. Số lần làm: {max_attempts or assignment.max_attempts}.",
        assignment_id=assignment.id,
    )
    audit.log(db, teacher, "assign_catchup", f"assignment:{assignment.id}", f"thêm {added} học sinh")
    db.commit()
    return added, None


def update_recipient(
    db: OrmSession, teacher: User, klass: Class, assignment_id: int, student_id: int, *,
    deadline: datetime | None = None, clear_deadline: bool = False,
    max_attempts: int | None = None, clear_max_attempts: bool = False,
    exempt: bool | None = None, request_revision: bool = False, reason: str = "",
) -> tuple[bool, str | None]:
    assignment = db.scalar(select(Assignment).where(
        Assignment.id == assignment_id, Assignment.class_id == klass.id,
        Assignment.source != "self", Assignment.kind != "placement",
    ))
    if assignment is None:
        return False, "Không tìm thấy bài giao."
    if assignment.source != "teacher":
        return False, "Bài giao lịch sử chưa hỗ trợ ngoại lệ từng học sinh."

    rec = db.get(AssignmentRecipient, (assignment.id, student_id))
    if rec is None:
        return False, "Học sinh không nằm trong danh sách bài giao này."

    changes = []
    if clear_deadline:
        rec.deadline = None
        changes.append("dùng lại hạn chung")
    elif deadline is not None:
        if deadline <= datetime.utcnow():
            return False, "Hạn nộp riêng phải ở tương lai."
        rec.deadline = deadline
        changes.append(f"dời hạn riêng {asg_svc.deadline_label(deadline)}")

    if clear_max_attempts:
        rec.max_attempts = None
        changes.append("dùng lại số lượt chung")
    elif max_attempts is not None:
        if not 1 <= max_attempts <= 100:
            return False, "Số lượt riêng phải từ 1 đến 100."
        rec.max_attempts = max_attempts
        changes.append(f"đặt {max_attempts} lượt riêng")

    if exempt is not None:
        rec.exempt = exempt
        changes.append("miễn bài" if exempt else "bỏ miễn bài")

    if request_revision:
        subs = asg_svc.valid_submissions(list(db.scalars(
            select(Submission).where(Submission.assignment_id == assignment.id, Submission.student_id == student_id)
        )))
        if not subs:
            return False, "Học sinh chưa nộp bài nào nên chưa thể yêu cầu sửa."
        last_no = subs[-1].attempt_no
        rec.revision_after = last_no
        eff_max = rec.max_attempts if rec.max_attempts is not None else assignment.max_attempts
        if len(subs) >= eff_max:
            rec.max_attempts = len(subs) + 1
        changes.append(f"yêu cầu sửa sau lượt {last_no}")

    if not changes:
        return False, "Chưa có thay đổi nào."

    note_reason = reason.strip()
    detail = "; ".join(changes) + (f" · lý do: {note_reason}" if note_reason else "")
    audit.log(db, teacher, "recipient_update", f"assignment:{assignment.id}:student:{student_id}", detail)
    notify.push(
        db, student_id, f"Cập nhật bài giao: {assignment.title[:120]}",
        detail, assignment_id=assignment.id,
    )
    db.commit()
    return True, None


def update_assignment(
    db: OrmSession, teacher: User, klass: Class, assignment_id: int, *,
    deadline: datetime | None = None, clear_deadline: bool = False,
    max_attempts: int | None = None, reason: str = "",
) -> tuple[bool, str | None]:
    assignment = db.scalar(select(Assignment).where(
        Assignment.id == assignment_id, Assignment.class_id == klass.id,
        Assignment.source != "self", Assignment.kind != "placement",
    ))
    if assignment is None:
        return False, "Không tìm thấy bài giao."
    if assignment.status != "published":
        return False, "Bài đã thu hồi, không thể chỉnh sửa."

    changes = []
    if clear_deadline:
        assignment.deadline = None
        changes.append("bỏ hạn nộp chung")
    elif deadline is not None:
        if deadline <= datetime.utcnow():
            return False, "Hạn nộp mới phải ở tương lai."
        assignment.deadline = deadline
        changes.append(f"đổi hạn chung thành {asg_svc.deadline_label(deadline)}")
    if max_attempts is not None:
        if max_attempts < assignment.max_attempts or max_attempts > 100:
            return False, "Chỉ có thể tăng số lượt làm (tối đa 100)."
        assignment.max_attempts = max_attempts
        changes.append(f"tăng tổng lượt chung thành {max_attempts}")
    if not changes:
        return False, "Chưa có thay đổi nào."

    recipients = [u.id for u, rec in _recipients_for_assignment(db, assignment, klass)
                  if not (rec and rec.exempt)]
    detail = "; ".join(changes) + (f" · lý do: {reason.strip()}" if reason.strip() else "")
    notify.push_many(db, recipients, f"Cập nhật bài giao: {assignment.title[:120]}", detail, assignment_id=assignment.id)
    audit.log(db, teacher, "assignment_update", f"assignment:{assignment.id}", detail)
    db.commit()
    return True, None


def remind_missing(db: OrmSession, teacher: User, klass: Class, assignment_id: int) -> tuple[int, str | None]:
    detail = assignment_detail(db, klass, assignment_id)
    if detail is None:
        return 0, "Không tìm thấy bài giao."
    if detail["assignment"]["status"] != "published":
        return 0, "Bài giao đã thu hồi."
    targets = [r["student_id"] for r in detail["recipients"] if r["state"] in ("todo", "overdue", "needs_revision")]
    if not targets:
        return 0, "Không còn học sinh nào chưa nộp bài này."
    title = detail["assignment"]["title"]
    notify.push_many(
        db, targets, f"Nhắc nộp bài: {title[:120]}",
        "Giáo viên nhắc em hoàn thành và nộp bài được giao.",
        assignment_id=assignment_id,
    )
    audit.log(db, teacher, "assignment_remind", f"assignment:{assignment_id}", f"nhắc {len(targets)} học sinh")
    db.commit()
    return len(targets), None


def withdraw_assignment(
    db: OrmSession, teacher: User, klass: Class, assignment_id: int, reason: str = "",
) -> tuple[bool, str | None]:
    assignment = db.scalar(select(Assignment).where(
        Assignment.id == assignment_id, Assignment.class_id == klass.id,
        Assignment.source != "self", Assignment.kind != "placement",
    ))
    if assignment is None:
        return False, "Không tìm thấy bài giao."
    if assignment.status == "withdrawn":
        return False, "Bài giao này đã được thu hồi trước đó."

    has_subs = db.scalar(select(Submission.id).where(Submission.assignment_id == assignment.id).limit(1)) is not None
    clean_reason = (reason or "").strip()
    if has_subs and len(clean_reason) < 10:
        return False, "Bài đã có học sinh nộp. Cần ghi lý do thu hồi (ít nhất 10 ký tự) để lưu nhật ký."

    assignment.status = "withdrawn"
    recipients = [u.id for u, rec in _recipients_for_assignment(db, assignment, klass) if not (rec and rec.exempt)]
    body = "Bài giao đã được giáo viên thu hồi."
    if has_subs:
        body += f" Lịch sử bài nộp trước đó vẫn được giữ lại. Lý do: {clean_reason}"
    elif clean_reason:
        body += f" Lý do: {clean_reason}"
    notify.push_many(db, recipients, f"Thu hồi bài giao: {assignment.title[:120]}", body, assignment_id=assignment.id)
    audit.log(db, teacher, "assignment_withdraw", f"assignment:{assignment.id}",
              f"{'có bài nộp' if has_subs else 'chưa có bài nộp'} · {clean_reason or 'không ghi chú'}")
    db.commit()
    return True, None
