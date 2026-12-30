"""routers/api.py — lớp JSON cho frontend Next.js.

Giữ nguyên toàn bộ service ở dưới: router này chỉ là adapter HTTP, không chứa nghiệp vụ.
Khác router HTML ở một điểm: chưa đăng nhập trả 401 JSON thay vì chuyển hướng 303.
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from app.db import get_db
from app.models import Assignment, Class, Enrollment, Submission, User
from app.services import assignments as asg_svc
from app.services import grading as grading_svc
from app.services import learning as learning_svc
from app.services import practice as practice_svc
from app.services.security import (
    COOKIE_NAME,
    SECURE_COOKIES,
    SESSION_HOURS,
    create_session,
    get_session_user,
    has_role,
    hash_password,
    parse_extra_roles,
    registration_password_error,
    revoke_session,
    verify_password,
)

router = APIRouter(prefix="/api", tags=["api"])

ROLE_HOME = {"student": "/dashboard", "teacher": "/dashboard", "admin": "/dashboard"}


def api_user(request: Request, db: OrmSession = Depends(get_db)) -> User:
    user = get_session_user(db, request.cookies.get(COOKIE_NAME))
    if user is None:
        raise HTTPException(status_code=401, detail="Chưa đăng nhập")
    return user


def _user_json(user: User) -> dict:
    return {
        "id": user.id, "email": user.email, "full_name": user.full_name,
        "role": user.role, "extra_roles": parse_extra_roles(getattr(user, "extra_roles", "")),
        "home": ROLE_HOME.get(user.role, "/"),
    }


def _set_session_cookie(response: JSONResponse, token: str) -> None:
    response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="lax", secure=SECURE_COOKIES,
                        max_age=SESSION_HOURS * 3600, path="/")


def _session_response(user: User, token: str) -> JSONResponse:
    resp = JSONResponse(_user_json(user))
    _set_session_cookie(resp, token)
    return resp


@router.post("/auth/login")
def api_login(payload: dict = Body(...), db: OrmSession = Depends(get_db)):
    email = str(payload.get("email", "")).strip().lower()
    password = str(payload.get("password", ""))
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if user is None or user.role == "parent" or not verify_password(password, user.password_hash):
        raise HTTPException(status_code=401, detail="Email hoặc mật khẩu không đúng")
    if not user.is_active:
        raise HTTPException(status_code=423, detail="Tài khoản đã bị khoá")
    return _session_response(user, create_session(db, user))


@router.post("/auth/register")
def api_register(payload: dict = Body(...), db: OrmSession = Depends(get_db)):
    email = str(payload.get("email", "")).strip().lower()
    password = payload.get("password")
    join_code = str(payload.get("join_code", "")).strip().upper()
    full_name = str(payload.get("full_name", "")).strip()
    from app.services.security import valid_email
    if not valid_email(email):
        raise HTTPException(422, detail="Email không hợp lệ.")
    if db.execute(select(User).where(User.email == email)).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Email này đã được đăng ký")
    if error := registration_password_error(password, payload.get("password_confirmation")):
        raise HTTPException(status_code=422, detail=error)

    klass = db.execute(select(Class).where(Class.join_code == join_code)).scalar_one_or_none()
    if klass is None:
        raise HTTPException(status_code=422, detail="Mã lớp không đúng, hãy hỏi giáo viên")

    user = User(email=email, password_hash=hash_password(password), full_name=full_name, role="student")
    db.add(user)
    db.flush()
    db.add(Enrollment(class_id=klass.id, student_id=user.id))
    db.commit()
    return _session_response(user, create_session(db, user))


@router.post("/auth/logout")
def api_logout(request: Request, db: OrmSession = Depends(get_db)):
    revoke_session(db, request.cookies.get(COOKIE_NAME))
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(COOKIE_NAME, path="/", secure=SECURE_COOKIES, httponly=True, samesite="lax")
    return resp


@router.get("/version")
def api_version():
    """Dùng để biết backend đang chạy bản nào — tránh cảnh 'mã đã sửa mà vẫn Not Found'."""
    import subprocess

    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                             text=True, timeout=3).stdout.strip()
    except Exception:  # noqa: BLE001 - không có git trong container là bình thường
        sha = ""
    return {"ok": True, "git": sha or "unknown"}


@router.get("/me")
def api_me(user: User = Depends(api_user), db: OrmSession = Depends(get_db)):
    from app.services import notify

    return {**_user_json(user), "unread": notify.unread_count(db, user.id)}


# ------------------------------------------------------------------ học sinh


@router.get("/units")
def api_units(user: User = Depends(api_user), db: OrmSession = Depends(get_db)):
    if not has_role(user, "student"):
        raise HTTPException(status_code=403, detail="Chỉ dành cho học sinh")
    plan = learning_svc.units_for_student(db, user)
    nxt = learning_svc.next_lesson(db, user, plan)
    todo_items = asg_svc.student_todo(db, user)
    pending_by_lesson: dict[int, int] = {}
    for item in todo_items:
        lid = item["assignment"].lesson_id
        if lid and item["needs_action"]:
            pending_by_lesson[lid] = pending_by_lesson.get(lid, 0) + 1
    return {
        "next": ({"id": nxt["lesson"].id, "title": nxt["lesson"].title} if nxt else None),
        "summary": learning_svc.progress_summary(db, user),
        "units": [
            {
                "id": u["unit"].id,
                "code": u["unit"].code,
                "title": u["unit"].title,
                "percent": u["percent"],
                "assigned_pending": sum(pending_by_lesson.get(i["lesson"].id, 0) for i in u["lessons"]),
                "lessons": [
                    {
                        "id": i["lesson"].id, "code": i["lesson"].code, "title": i["lesson"].title,
                        "skill": i["lesson"].skill, "percent": i["percent"], "seconds": i["seconds"],
                        "duration_min": getattr(i["lesson"], "duration_min", 10),
                        "is_unit_test": bool(getattr(i["lesson"], "is_unit_test", False)),
                        "question_count": len(i["lesson"].approved_questions),
                        "qtypes": sorted({q.qtype or "mcq" for q in i["lesson"].approved_questions}),
                        "has_audio": bool(i["lesson"].audio_url),
                        "assigned_pending": pending_by_lesson.get(i["lesson"].id, 0),
                    }
                    for i in u["lessons"]
                ],
            }
            for u in plan
        ],
    }


@router.get("/lessons/{lesson_id}")
def api_lesson(lesson_id: int, user: User = Depends(api_user), db: OrmSession = Depends(get_db)):
    if not has_role(user, "student"):
        raise HTTPException(status_code=403, detail="Chỉ dành cho học sinh")
    data = learning_svc.lesson_detail(db, user, lesson_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài học")
    lesson = data["lesson"]
    return {
        "id": lesson.id, "code": lesson.code, "title": lesson.title, "skill": lesson.skill,
        "unit": data["unit"].title, "content": data["content"],
        "transcript": lesson.transcript, "audio_url": lesson.audio_url,
        "percent": data["percent"], "seconds": data["seconds"],
        "question_count": data["question_count"], "sections": data["sections"],
    }


@router.post("/lessons/{lesson_id}/progress")
def api_progress(lesson_id: int, payload: dict = Body(...),
                 user: User = Depends(api_user), db: OrmSession = Depends(get_db)):
    if not has_role(user, "student"):
        raise HTTPException(status_code=403, detail="Chỉ dành cho học sinh")
    if learning_svc.lesson_detail(db, user, lesson_id) is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài học")
    try:
        return learning_svc.add_progress(db, user, lesson_id, seconds=int(payload.get("seconds") or 0),
            percent=int(payload["percent"]) if payload.get("percent") is not None else None,
            completed=payload.get("completed") is True, sections=payload.get("sections"), event_id=payload.get("event_id"))
    except (TypeError, ValueError):
        raise HTTPException(422, "Dữ liệu thời gian học không hợp lệ.")


@router.get("/assignments")
def api_assignments(user: User = Depends(api_user), db: OrmSession = Depends(get_db)):
    if not has_role(user, "student"):
        raise HTTPException(status_code=403, detail="Chỉ dành cho học sinh")
    return {"items": [
        {"id": t["assignment"].id, "title": t["assignment"].title,
         "kind": t["assignment"].kind, "lesson_id": t["assignment"].lesson_id,
         "standalone_practice": t["assignment"].standalone_practice,
         "status": t["assignment"].status, "state": t["state"], "policy": t["policy"],
         "deadline": asg_svc.deadline_iso(t["deadline"]),
         "max_attempts": t["max_attempts"],
         "attempts_used": t["attempts_used"], "attempts_left": t["attempts_left"],
         "credited": t["credited"], "best": t["official_score"], "official_score": t["official_score"],
         "latest_score": t["latest_score"], "submitted": t["submitted"],
         "on_time": t["on_time"], "overdue": t["overdue"],
         "awaiting_grade": t["awaiting_grade"], "needs_revision": t["needs_revision"],
         "needs_action": t["needs_action"]}
        for t in asg_svc.student_todo(db, user)
    ]}


def _late_penalty_percent(late_days: int) -> int:
    if late_days <= 0:
        return 0
    return 100 if late_days > 3 else late_days * 10


def _practice_result(
    db: OrmSession, submission: Submission, attempts_left: int,
    *, assignment: Assignment | None = None, official_score: float | None = None,
    attempts_used: int | None = None,
) -> dict:
    assignment = assignment or db.get(Assignment, submission.assignment_id)
    hide = practice_svc.answers_hidden(assignment, attempts_left)
    if not hide and assignment and assignment.source == "self" and assignment.lesson_id:
        student = db.get(User, submission.student_id)
        if student and practice_svc.has_active_hidden_assignment(db, student, assignment.lesson_id):
            hide = True
    review = practice_svc.submission_review(db, submission)
    eff_deadline = asg_svc.effective_deadline(db, assignment, submission.student_id) if assignment else None
    review_items = [] if hide else [
        {
            "question_id": row["question"].id,
            "qtype": getattr(row["question"], "qtype", "mcq") or "mcq",
            "prompt": row["question"].prompt,
            "options": json.loads(row["question"].options or "[]"),
            "chosen": row.get("chosen_display", row["choice"]),
            "correct_key": row.get("correct_display", row["question"].correct_key),
            "is_correct": row["is_correct"],
            "explanation": row["question"].explanation,
        }
        for row in review
    ]
    return {
        "submission_id": submission.id,
        "assignment_id": submission.assignment_id,
        "attempt_no": submission.attempt_no,
        "attempts_used": attempts_used if attempts_used is not None else submission.attempt_no,
        "submitted_at": asg_svc.deadline_iso(submission.submitted_at),
        "deadline": asg_svc.deadline_iso(eff_deadline),
        "raw_score": submission.auto_score,
        "late_days": submission.late_days,
        "penalty_percent": _late_penalty_percent(submission.late_days),
        "score": submission.final_score,
        "attempt_score": submission.final_score,
        "official_score": official_score if official_score is not None else submission.final_score,
        "policy": assignment.policy if assignment else "best",
        "is_self": bool(assignment and assignment.source == "self"),
        "answers_hidden": hide,
        "correct": sum(1 for row in review if row["is_correct"]),
        "total": len(review),
        "wrong_question_ids": [] if hide else [r["question_id"] for r in review_items if not r["is_correct"]],
        "review": review_items,
        "attempts_left": attempts_left,
    }


@router.get("/assignments/{assignment_id}/result")
def api_assignment_result(assignment_id: int, user: User = Depends(api_user),
                          db: OrmSession = Depends(get_db)) -> JSONResponse:
    if not has_role(user, "student"):
        raise HTTPException(status_code=403, detail="Chỉ dành cho học sinh")
    latest = asg_svc.latest_student_submission(db, user, assignment_id)
    if latest is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài nộp.")
    assignment, submission = latest
    all_subs = list(db.scalars(
        select(Submission).where(Submission.assignment_id == assignment.id, Submission.student_id == user.id)
        .order_by(Submission.attempt_no.asc(), Submission.id.asc())
    ))
    rec = asg_svc.recipient_of(db, assignment.id, user.id) if assignment.source == "teacher" else None
    st = asg_svc.student_assignment_status(assignment, rec, all_subs)
    result = {
        "title": assignment.title,
        "kind": assignment.kind,
        "policy": assignment.policy,
        "status": submission.status,
        "attempt_no": submission.attempt_no,
        "attempts_used": st["attempts_used"],
        "attempts_left": st["attempts_left"],
        "official_score": st["official_score"],
        "attempt_score": submission.final_score,
        "score": st["official_score"] if st["official_score"] is not None else submission.final_score,
        "raw_score": submission.auto_score if assignment.is_quiz else submission.teacher_score,
        "late_days": submission.late_days,
        "penalty_percent": _late_penalty_percent(submission.late_days),
        "submitted_at": asg_svc.deadline_iso(submission.submitted_at),
        "deadline": asg_svc.deadline_iso(st["deadline"]),
        "on_time": st["on_time"],
    }
    if assignment.is_quiz:
        pr = _practice_result(
            db, submission, st["attempts_left"],
            assignment=assignment, official_score=st["official_score"], attempts_used=st["attempts_used"],
        )
        pr["score"] = st["official_score"] if st["official_score"] is not None else submission.final_score
        result.update(pr)
    else:
        graded = submission.status == "graded"
        _, labels = grading_svc.criteria_for(assignment.kind)
        result.update(
            text=submission.text_content if assignment.kind == "writing" else "",
            audio_url=f"/audio/{submission.id}" if assignment.kind == "speaking" and submission.audio_path else None,
            rubric=grading_svc.rubric_of(db, submission.id) if graded else {},
            feedback=grading_svc.feedback_of(db, submission.id) if graded else "",
            labels=labels,
        )
    return JSONResponse(result, headers={"Cache-Control": "private, no-store"})


# ------------------------------------------------------------------ luyện tập


@router.get("/practice/{lesson_id}")
def api_practice(lesson_id: int, user: User = Depends(api_user), db: OrmSession = Depends(get_db),
                 assignment_id: int | None = None):
    return _practice_exam(lesson_id, assignment_id, user, db)


@router.get("/assignments/{assignment_id}/practice")
def api_standalone_practice(assignment_id: int, user: User = Depends(api_user),
                            db: OrmSession = Depends(get_db)):
    return _practice_exam(None, assignment_id, user, db)


def _practice_exam(lesson_id, assignment_id, user, db):
    from app.services.scoring import public_question_payload

    if not has_role(user, "student"):
        raise HTTPException(status_code=403, detail="Chỉ dành cho học sinh")
    state = practice_svc.practice_state(db, user, lesson_id, assignment_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài luyện tập")
    lesson = state["lesson"]
    questions = state["questions"]
    a = state["assignment"]
    return {
        "lesson": {"id": lesson.id, "title": lesson.title, "code": getattr(lesson, "code", None),
                   "is_unit_test": bool(getattr(lesson, "is_unit_test", False))},
        "title": a.title if a is not None else f"Tự luyện — {lesson.title}",
        "is_self": state["is_self"],
        "policy": state["policy"],
        "deadline": asg_svc.deadline_iso(state["deadline"]),
        "hide_answers": state["hide_answers"],
        "materials": practice_svc.practice_materials(state),
        "assignment_id": a.id if a is not None else None,
        "attempts_used": state["attempts_used"],
        "attempts_left": state["attempts_left"], "max_attempts": state["max_attempts"],
        "questions": [public_question_payload(q) for q in questions],
    }


@router.post("/practice/{lesson_id}/submit")
def api_practice_submit(lesson_id: int, payload: dict = Body(...),
                        user: User = Depends(api_user), db: OrmSession = Depends(get_db),
                        assignment_id: int | None = None):
    return _submit_practice(lesson_id, assignment_id, payload, user, db)


@router.post("/assignments/{assignment_id}/practice/submit")
def api_standalone_practice_submit(assignment_id: int, payload: dict = Body(...),
                                   user: User = Depends(api_user), db: OrmSession = Depends(get_db)):
    return _submit_practice(None, assignment_id, payload, user, db)


def _submit_practice(lesson_id, assignment_id, payload, user, db):
    from app.routers.api_v4_learning import parse_practice_answers

    if not has_role(user, "student"):
        raise HTTPException(status_code=403, detail="Chỉ dành cho học sinh")
    answers = parse_practice_answers(payload.get("answers"))
    submission, error = practice_svc.submit_practice(
        db, user, lesson_id, answers, assignment_id, request_id=payload.get("request_id"),
    )
    if error:
        raise HTTPException(status_code=409, detail=error)

    assignment = db.get(Assignment, submission.assignment_id)
    all_subs = list(db.scalars(
        select(Submission).where(Submission.assignment_id == assignment.id, Submission.student_id == user.id)
        .order_by(Submission.attempt_no.asc(), Submission.id.asc())
    ))
    rec = asg_svc.recipient_of(db, assignment.id, user.id) if assignment.source == "teacher" else None
    st = asg_svc.student_assignment_status(assignment, rec, all_subs)
    return _practice_result(
        db, submission, st["attempts_left"],
        assignment=assignment, official_score=st["official_score"], attempts_used=st["attempts_used"],
    )
