"""routers/api_v4_learning.py — Endpoints V4 cho tổng quan Unit và luyện lại câu sai (giữ api.py ≤ 500 dòng)."""
from __future__ import annotations

import json

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session as OrmSession

from app.db import get_db
from app.models import User
from app.routers.api import api_user
from app.services import assignments as asg_svc
from app.services import learning as learning_svc
from app.services import practice as practice_svc
from app.services.security import has_role

router = APIRouter(prefix="/api", tags=["api-v4-learning"])


def parse_practice_answers(raw: object) -> dict[int, object]:
    if not isinstance(raw, dict):
        return {}
    answers: dict[int, object] = {}
    for k, v in raw.items():
        try:
            qid = int(k)
        except (TypeError, ValueError):
            continue
        if isinstance(v, dict):
            answers[qid] = {str(mk): str(mv) for mk, mv in v.items()}
        elif v is not None:
            answers[qid] = str(v)[:400]
    return answers


@router.get("/units/{unit_id}")
def api_unit_detail(unit_id: int, user: User = Depends(api_user), db: OrmSession = Depends(get_db)):
    if not has_role(user, "student"):
        raise HTTPException(status_code=403, detail="Chỉ dành cho học sinh")
    plan = learning_svc.units_for_student(db, user)
    target = next((u for u in plan if u["unit"].id == unit_id), None)
    if target is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy Unit thuộc khối lớp của em")
    lesson_ids = {i["lesson"].id for i in target["lessons"]}
    unit_assignments = [
        {
            "id": t["assignment"].id,
            "title": t["assignment"].title,
            "kind": t["assignment"].kind,
            "lesson_id": t["assignment"].lesson_id,
            "standalone_practice": t["assignment"].standalone_practice,
            "state": t["state"],
            "deadline": asg_svc.deadline_iso(t["deadline"]),
            "attempts_used": t["attempts_used"],
            "max_attempts": t["max_attempts"],
            "attempts_left": t["attempts_left"],
            "official_score": t["official_score"],
            "credited": t["credited"],
            "needs_action": t["needs_action"],
            "overdue": t["overdue"],
        }
        for t in asg_svc.student_todo(db, user)
        if t["assignment"].lesson_id in lesson_ids
    ]
    vocabulary = {}
    for item in target["lessons"]:
        try:
            content = json.loads(item["lesson"].content or "{}")
        except json.JSONDecodeError:
            continue
        words = content.get("vocab") if isinstance(content, dict) else None
        for entry in words if isinstance(words, list) else []:
            if isinstance(entry, dict) and isinstance(entry.get("word"), str) and isinstance(entry.get("vi"), str):
                vocabulary.setdefault(entry["word"].strip().casefold(), entry)
    next_in_unit = next((i for i in target["lessons"] if i["percent"] < 100), None)
    return {
        "unit": {
            "id": target["unit"].id,
            "code": target["unit"].code,
            "grade": target["unit"].grade,
            "title": target["unit"].title,
            "percent": target["percent"],
        },
        "vocabulary": list(vocabulary.values()),
        "continue_lesson": (
            {"id": next_in_unit["lesson"].id, "title": next_in_unit["lesson"].title,
             "skill": next_in_unit["lesson"].skill}
            if next_in_unit else None
        ),
        "lessons": [
            {
                "id": i["lesson"].id,
                "code": i["lesson"].code,
                "title": i["lesson"].title,
                "skill": i["lesson"].skill,
                "percent": i["percent"],
                "seconds": i["seconds"],
                "duration_min": getattr(i["lesson"], "duration_min", 10),
                "is_unit_test": bool(getattr(i["lesson"], "is_unit_test", False)),
                "question_count": len(i["lesson"].approved_questions),
                "qtypes": sorted({q.qtype or "mcq" for q in i["lesson"].approved_questions}),
                "has_audio": bool(i["lesson"].audio_url),
            }
            for i in target["lessons"]
        ],
        "assignments": unit_assignments,
    }


@router.post("/practice/{lesson_id}/retry-check")
def api_practice_retry_check(lesson_id: int, payload: dict = Body(...),
                             user: User = Depends(api_user), db: OrmSession = Depends(get_db)):
    """Luyện lại các câu đã làm sai — chỉ chấm nhanh, không trừ lượt bài giao chính thức."""
    if not has_role(user, "student"):
        raise HTTPException(status_code=403, detail="Chỉ dành cho học sinh")
    answers = parse_practice_answers(payload.get("answers"))
    res, err = practice_svc.check_retry_answers(db, user, lesson_id, answers)
    if err:
        raise HTTPException(status_code=422, detail=err)
    return res
