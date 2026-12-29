"""routers/api_placement.py — JSON API cho kiểm tra đầu vào (S3) & chấm/mở lại (BR4)."""
from __future__ import annotations

import json

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from app.db import get_db
from app.models import Assignment, AuditLog, Class, Question, Submission, User
from app.routers.api import api_user
from app.routers.api_teacher import _owned, teacher_only
from app.services import grading as grading_svc
from app.services import placement as svc
from app.services.security import has_role

router = APIRouter(prefix="/api", tags=["api-placement"])

SKILL_LABELS = {
    "grammar": "Phần 1 — Ngữ pháp (10 câu)",
    "reading": "Phần 2 — Đọc hiểu (8 câu)",
    "listening": "Phần 3 — Nghe (7 câu)",
}


def student_only(user: User = Depends(api_user)) -> User:
    if not has_role(user, "student"):
        raise HTTPException(status_code=403, detail="Chỉ dành cho học sinh")
    return user


def _options_of(q: Question) -> list[str]:
    try:
        opts = json.loads(q.options or "[]")
        return opts if isinstance(opts, list) else []
    except ValueError:
        return []


def _result_payload(db: OrmSession, sub: Submission, questions: list[Question]) -> dict:
    from app.services.practice import snapshot_questions
    questions = snapshot_questions(sub,questions)
    detail = [{"question_id": a.question_id, "is_correct": a.is_correct} for a in sub.answers]
    parts = svc.part_scores(detail, questions)
    rubric = grading_svc.rubric_of(db, sub.id) if sub.status == "graded" else {}
    feedback = grading_svc.feedback_of(db, sub.id) if sub.status == "graded" else ""
    student = db.get(User, sub.student_id)
    return {
        "submission": {
            "id": sub.id,
            "status": sub.status,
            "attempt_no": sub.attempt_no,
            "auto_score": sub.auto_score,
            "teacher_score": sub.teacher_score,
            "final_score": sub.final_score,
            "cefr_proposed": sub.cefr_proposed,
            "student_cefr": student.cefr_level if student else None,
            "essay": sub.text_content or "",
            "submitted_at": sub.submitted_at.isoformat() if sub.submitted_at else None,
            "graded_at": sub.graded_at.isoformat() if sub.graded_at else None,
        },
        "parts": parts,
        "total_questions": len(questions),
        "rubric": rubric,
        "feedback": feedback,
        "labels": svc.RUBRIC_LABELS,
    }


def _reopen_reason(db: OrmSession, submission_id: int) -> str | None:
    row = db.execute(
        select(AuditLog)
        .where(
            AuditLog.action == "reopen_placement",
            AuditLog.target == f"submission:{submission_id}",
        )
        .order_by(AuditLog.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if row is None or not row.detail:
        return None
    if "lý do:" in row.detail:
        return row.detail.split("lý do:", 1)[1].strip()
    return row.detail


@router.get("/placement")
def get_placement(user: User = Depends(student_only), db: OrmSession = Depends(get_db)):
    klass = svc.active_class(db, user.id)
    if klass is None:
        raise HTTPException(status_code=403, detail="Bạn chưa được ghi danh vào lớp nào.")
    assignment = svc.ensure_placement_assignment(db, klass)
    if assignment is None:
        raise HTTPException(status_code=409, detail="Chưa có ngân hàng câu hỏi cho bài kiểm tra đầu vào.")

    questions = svc.placement_questions(db)
    active = svc.student_submission(db, assignment.id, user.id)
    if active is not None:
        return {"submitted": True, "reopened_reason": None, "result": _result_payload(db, active, questions)}

    latest = svc.latest_submission(db, assignment.id, user.id)
    reopened_reason = _reopen_reason(db, latest.id) if latest and latest.status == "reopened" else None
    lesson = svc.placement_lesson(db)

    by_skill: dict[str, list[dict]] = {}
    for q in questions:
        # Không trả correct_key hay explanation trước khi nộp
        by_skill.setdefault(q.skill, []).append({
            "id": q.id,
            "prompt": q.prompt,
            "options": _options_of(q),
            "skill": q.skill,
        })
    groups = [
        {"key": skill, "label": SKILL_LABELS.get(skill, skill), "questions": by_skill[skill]}
        for skill in ("grammar", "reading", "listening")
        if skill in by_skill
    ]
    return {
        "submitted": False,
        "reopened_reason": reopened_reason,
        "klass": {"id": klass.id, "name": klass.name, "grade": klass.grade},
        "audio_url": lesson.audio_url if lesson else None,
        "reading": svc.placement_passage(lesson),
        "groups": groups,
        "total_questions": len(questions),
    }


@router.post("/placement/submit")
def submit_placement_api(payload: dict = Body(...), user: User = Depends(student_only),
                         db: OrmSession = Depends(get_db)):
    klass = svc.active_class(db, user.id)
    if klass is None:
        raise HTTPException(status_code=403, detail="Bạn chưa được ghi danh vào lớp nào.")
    assignment = svc.ensure_placement_assignment(db, klass)
    if assignment is None:
        raise HTTPException(status_code=409, detail="Chưa có ngân hàng câu hỏi cho bài kiểm tra đầu vào.")
    if svc.student_submission(db, assignment.id, user.id) is not None:
        raise HTTPException(status_code=409, detail="Bạn đã làm bài kiểm tra đầu vào trong học kỳ này (BR4).")

    raw_answers = payload.get("answers") or {}
    if not isinstance(raw_answers, dict):
        raise HTTPException(status_code=422, detail="Danh sách câu trả lời không hợp lệ.")
    answers: dict[int, str] = {}
    for k, v in raw_answers.items():
        try:
            qid = int(k)
        except (TypeError, ValueError):
            continue
        choice = str(v or "").strip().upper()[:1]
        if choice:
            answers[qid] = choice

    if not answers:
        raise HTTPException(status_code=422, detail="Chưa có câu trả lời nào được gửi lên.")

    essay = payload.get("essay")
    if not isinstance(essay,str) or not essay.strip():
        raise HTTPException(422,"Cần nộp bài viết kiểm tra đầu vào.")
    sub, error = svc.submit_placement(db, user, answers, essay)
    if error:
        status_code = 409 if "BR4" in error or "đã làm" in error else 422
        raise HTTPException(status_code=status_code, detail=error)
    return {
        "ok": True,
        "submission_id": sub.id,
        "result": _result_payload(db, sub, svc.placement_questions(db)),
    }


@router.get("/placement/result")
def placement_result_api(user: User = Depends(student_only), db: OrmSession = Depends(get_db)):
    klass = svc.active_class(db, user.id)
    if klass is None:
        return {"submission": None, "parts": {}, "total_questions": 0}
    assignment = svc.ensure_placement_assignment(db, klass)
    if assignment is None:
        return {"submission": None, "parts": {}, "total_questions": 0}
    sub = (
        svc.student_submission(db, assignment.id, user.id)
        or svc.latest_submission(db, assignment.id, user.id)
    )
    if sub is None:
        return {"submission": None, "parts": {}, "total_questions": 0}
    return _result_payload(db, sub, svc.placement_questions(db))


@router.get("/teacher/placement")
def teacher_placement_queue(only_pending: bool = True, user: User = Depends(teacher_only),
                            db: OrmSession = Depends(get_db)):
    subs = svc.teacher_placement_list(db, user, only_pending=only_pending)
    items = []
    for sub in subs:
        student = db.get(User, sub.student_id)
        asg = db.get(Assignment, sub.assignment_id)
        klass = db.get(Class, asg.class_id) if asg else None
        items.append({
            "id": sub.id,
            "student": {
                "id": student.id if student else None,
                "name": (student.full_name or student.email) if student else "",
                "email": student.email if student else "",
                "cefr": student.cefr_level if student else None,
            },
            "klass": {
                "id": klass.id if klass else None,
                "name": klass.name if klass else "",
                "grade": klass.grade if klass else None,
            },
            "status": sub.status,
            "attempt_no": sub.attempt_no,
            "auto_score": sub.auto_score,
            "teacher_score": sub.teacher_score,
            "final_score": sub.final_score,
            "cefr_proposed": sub.cefr_proposed,
            "submitted_at": sub.submitted_at.isoformat() if sub.submitted_at else None,
        })
    return {"items": items}


@router.get("/teacher/placement/{submission_id}")
def teacher_placement_detail(submission_id: int, user: User = Depends(teacher_only),
                             db: OrmSession = Depends(get_db)):
    sub = _owned(db, user, submission_id)
    asg = db.get(Assignment, sub.assignment_id)
    if asg is None or asg.kind != "placement":
        raise HTTPException(status_code=404, detail="Không tìm thấy bài kiểm tra đầu vào")
    from app.services.practice import snapshot_questions
    questions = snapshot_questions(sub,svc.placement_questions(db))
    ans_map = {a.question_id: a for a in sub.answers}
    detail = [{"question_id": a.question_id, "is_correct": a.is_correct} for a in sub.answers]
    student = db.get(User, sub.student_id)
    klass = db.get(Class, asg.class_id)
    return {
        "id": sub.id,
        "klass": {"id": klass.id, "name": klass.name, "grade": klass.grade} if klass else None,
        "status": sub.status,
        "attempt_no": sub.attempt_no,
        "auto_score": sub.auto_score,
        "teacher_score": sub.teacher_score,
        "final_score": sub.final_score,
        "essay": sub.text_content or "",
        "parts": svc.part_scores(detail, questions),
        "questions": [
            {
                "id": q.id,
                "skill": q.skill,
                "prompt": q.prompt,
                "options": _options_of(q),
                "correct_key": q.correct_key,
                "chosen": ans_map[q.id].choice if q.id in ans_map else "",
                "is_correct": bool(ans_map[q.id].is_correct) if q.id in ans_map else False,
            }
            for q in questions
        ],
        "criteria": svc.RUBRIC_CRITERIA,
        "labels": svc.RUBRIC_LABELS,
        "rubric": grading_svc.rubric_of(db, sub.id),
        "feedback": grading_svc.feedback_of(db, sub.id),
        "cefr_proposed": sub.cefr_proposed,
        "student_cefr": student.cefr_level if student else None,
        "student": {
            "id": student.id if student else None,
            "name": (student.full_name or student.email) if student else "",
            "email": student.email if student else "",
        },
        "submitted_at": sub.submitted_at.isoformat() if sub.submitted_at else None,
    }


@router.post("/teacher/placement/{submission_id}/grade")
def teacher_placement_grade(submission_id: int, payload: dict = Body(...),
                            user: User = Depends(teacher_only),
                            db: OrmSession = Depends(get_db)):
    sub = _owned(db, user, submission_id)
    asg = db.get(Assignment, sub.assignment_id)
    if asg is None or asg.kind != "placement":
        raise HTTPException(status_code=404, detail="Không tìm thấy bài kiểm tra đầu vào")
    rubric = {c: payload[c] for c in svc.RUBRIC_CRITERIA if c in payload}
    try:
        level_override = int(payload.get("level_override") or 0)
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="Mức điều chỉnh trình độ không hợp lệ")

    comment = payload.get("comment", "")
    student, error = svc.grade_placement(
        db, sub, rubric, user, level_override=level_override, reason=comment
    )
    if error:
        raise HTTPException(status_code=422, detail=error)
    return {
        "ok": True,
        "cefr": sub.cefr_proposed,
        "final_score": sub.final_score,
    }


@router.post("/teacher/placement/{submission_id}/reopen")
def teacher_placement_reopen(submission_id: int, payload: dict = Body(...),
                             user: User = Depends(teacher_only),
                             db: OrmSession = Depends(get_db)):
    sub = _owned(db, user, submission_id)
    asg = db.get(Assignment, sub.assignment_id)
    if asg is None or asg.kind != "placement":
        raise HTTPException(status_code=404, detail="Không tìm thấy bài kiểm tra đầu vào")
    ok, error = svc.reopen_placement(
        db,
        sub,
        user,
        reason=str(payload.get("reason", "")),
        mode=str(payload.get("mode", "retake")),
    )
    if not ok:
        raise HTTPException(status_code=422, detail=error)
    return {"ok": True}
