"""routers/api_admin_content.py — F15: CRUD quản trị Unit, Bài học và Câu hỏi."""
from __future__ import annotations

import json

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session as OrmSession

from app.db import get_db
from app.models import User
from app.routers.api_misc import role_only
from app.services import admin_content as svc

router = APIRouter(prefix="/api/admin", tags=["api-admin-content"])


def _q_dict(q) -> dict:
    try:
        opts = json.loads(q.options or "[]")
    except ValueError:
        opts = []
    return {
        "id": q.id,
        "lesson_id": q.lesson_id,
        "qtype": q.qtype,
        "skill": q.skill,
        "prompt": q.prompt,
        "options": opts,
        "correct_key": q.correct_key,
        "explanation": q.explanation,
        "order_no": q.order_no,
    }


@router.get("/units")
def admin_units_list(user: User = Depends(role_only("admin")), db: OrmSession = Depends(get_db)):
    return {"items": svc.list_tree(db), "skills": list(svc.SKILLS)}


@router.post("/units")
def admin_create_unit(payload: dict = Body(...), user: User = Depends(role_only("admin")),
                      db: OrmSession = Depends(get_db)):
    try:
        grade = int(payload.get("grade", 8))
        order_no = int(payload.get("order_no", 1))
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="Khối lớp hoặc thứ tự không hợp lệ")
    unit, err = svc.create_unit(
        db, grade, str(payload.get("code", "")), str(payload.get("title", "")), order_no, actor=user
    )
    if err:
        raise HTTPException(status_code=422, detail=err)
    return {"ok": True, "unit": {"id": unit.id, "grade": unit.grade, "code": unit.code,
                                  "title": unit.title, "order_no": unit.order_no}}


@router.put("/units/{unit_id}")
def admin_update_unit(unit_id: int, payload: dict = Body(...),
                      user: User = Depends(role_only("admin")),
                      db: OrmSession = Depends(get_db)):
    unit, code, err = svc.update_unit(db, unit_id, payload, actor=user)
    if err:
        raise HTTPException(status_code=code, detail=err)
    return {"ok": True, "unit": {"id": unit.id, "grade": unit.grade, "code": unit.code,
                                  "title": unit.title, "order_no": unit.order_no}}


@router.delete("/units/{unit_id}")
def admin_delete_unit(unit_id: int, user: User = Depends(role_only("admin")),
                      db: OrmSession = Depends(get_db)):
    ok, code, err = svc.delete_unit(db, unit_id, actor=user)
    if not ok:
        raise HTTPException(status_code=code, detail=err)
    return {"ok": True}


@router.post("/lessons")
def admin_create_lesson(payload: dict = Body(...), user: User = Depends(role_only("admin")),
                        db: OrmSession = Depends(get_db)):
    try:
        unit_id = int(payload.get("unit_id", 0))
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="unit_id không hợp lệ")
    ls, code, err = svc.create_lesson(db, unit_id, payload, actor=user)
    if err:
        raise HTTPException(status_code=code, detail=err)
    return {"ok": True, "lesson": svc.get_lesson(db, ls.id)}


@router.get("/lessons/{lesson_id}")
def admin_get_lesson(lesson_id: int, user: User = Depends(role_only("admin")),
                     db: OrmSession = Depends(get_db)):
    data = svc.get_lesson(db, lesson_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài học")
    return data


@router.put("/lessons/{lesson_id}")
def admin_update_lesson(lesson_id: int, payload: dict = Body(...),
                        user: User = Depends(role_only("admin")),
                        db: OrmSession = Depends(get_db)):
    _, code, err = svc.update_lesson(db, lesson_id, payload, actor=user)
    if err:
        raise HTTPException(status_code=code, detail=err)
    return {"ok": True, "lesson": svc.get_lesson(db, lesson_id)}


@router.delete("/lessons/{lesson_id}")
def admin_delete_lesson(lesson_id: int, user: User = Depends(role_only("admin")),
                        db: OrmSession = Depends(get_db)):
    ok, code, err = svc.delete_lesson(db, lesson_id, actor=user)
    if not ok:
        raise HTTPException(status_code=code, detail=err)
    return {"ok": True}


@router.get("/lessons/{lesson_id}/questions")
def admin_list_questions(lesson_id: int, user: User = Depends(role_only("admin")),
                         db: OrmSession = Depends(get_db)):
    items, code, err = svc.list_questions(db, lesson_id)
    if err:
        raise HTTPException(status_code=code, detail=err)
    return {"items": items, "skills": list(svc.SKILLS)}


@router.post("/lessons/{lesson_id}/questions")
def admin_create_question(lesson_id: int, payload: dict = Body(...),
                          user: User = Depends(role_only("admin")),
                          db: OrmSession = Depends(get_db)):
    q, code, err = svc.create_question(db, lesson_id, payload, actor=user)
    if err:
        raise HTTPException(status_code=code, detail=err)
    return {"ok": True, "question": _q_dict(q)}


@router.put("/questions/{question_id}")
def admin_update_question(question_id: int, payload: dict = Body(...),
                          user: User = Depends(role_only("admin")),
                          db: OrmSession = Depends(get_db)):
    q, code, err = svc.update_question(db, question_id, payload, actor=user)
    if err:
        raise HTTPException(status_code=code, detail=err)
    return {"ok": True, "question": _q_dict(q)}


@router.delete("/questions/{question_id}")
def admin_delete_question(question_id: int, user: User = Depends(role_only("admin")),
                          db: OrmSession = Depends(get_db)):
    ok, code, err = svc.delete_question(db, question_id, actor=user)
    if not ok:
        raise HTTPException(status_code=code, detail=err)
    return {"ok": True}
