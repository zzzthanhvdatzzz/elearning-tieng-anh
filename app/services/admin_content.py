"""services/admin_content.py — F15: quản trị học liệu (Unit, Lesson, Question)."""
from __future__ import annotations

import json

from sqlalchemy import func, select
from sqlalchemy.orm import Session as OrmSession

from app.models import (
    Answer,
    Assignment,
    AssignmentQuestion,
    Lesson,
    Question,
    Unit,
    User,
    VideoProgress,
)
from app.services import audit

SKILLS = ("grammar", "reading", "listening", "vocab", "phonetics", "writing", "speaking", "mixed")
VALID_KEYS = ("A", "B", "C", "D")


def _parse_json_obj(raw) -> tuple[str | None, str | None]:
    if raw is None:
        return "{}", None
    if isinstance(raw, dict):
        return json.dumps(raw, ensure_ascii=False), None
    if isinstance(raw, str):
        txt = raw.strip() or "{}"
        try:
            parsed = json.loads(txt)
        except ValueError:
            return None, "Nội dung JSON (content) không hợp lệ."
        if not isinstance(parsed, dict):
            return None, "Nội dung JSON (content) phải là đối tượng {}."
        return json.dumps(parsed, ensure_ascii=False), None
    return None, "Nội dung JSON (content) không hợp lệ."


def _parse_int(val, default: int | None = None, *, allow_empty: bool = False) -> tuple[int | None, str | None]:
    if val is None or (allow_empty and val == ""):
        return default, None
    if isinstance(val, bool) or val == "":
        return None, "Thứ tự (order_no) phải là số nguyên."
    try:
        return int(val), None
    except (TypeError, ValueError):
        return None, "Thứ tự (order_no) phải là số nguyên."


def _parse_options(raw) -> tuple[list[str] | None, str | None]:
    if not isinstance(raw, list) or len(raw) != 4:
        return None, "Cần đủ 4 lựa chọn (A, B, C, D)."
    opts = [str(x or "").strip() for x in raw]
    if any(not o for o in opts):
        return None, "Cả 4 lựa chọn đều không được để trống."
    return opts, None


def _check_question_refs(db: OrmSession, question_ids: list[int]) -> str | None:
    if not question_ids:
        return None
    if db.execute(select(Answer.id).where(Answer.question_id.in_(question_ids)).limit(1)).first():
        return "Không thể xoá vì đã có học sinh trả lời câu hỏi này."
    if db.execute(
        select(AssignmentQuestion.id).where(AssignmentQuestion.question_id.in_(question_ids)).limit(1)
    ).first():
        return "Không thể xoá vì câu hỏi đang được gắn trong bài giao."
    if db.execute(
        select(VideoProgress.id).where(VideoProgress.checkpoint_question_id.in_(question_ids)).limit(1)
    ).first():
        return "Không thể xoá vì câu hỏi đang được dùng làm checkpoint video."
    return None


def _check_lesson_refs(db: OrmSession, lesson_ids: list[int]) -> str | None:
    if not lesson_ids:
        return None
    if db.execute(select(Assignment.id).where(Assignment.lesson_id.in_(lesson_ids)).limit(1)).first():
        return "Không thể xoá vì bài học đã có bài giao / bài nộp gắn kèm."
    q_ids = list(
        db.execute(select(Question.id).where(Question.lesson_id.in_(lesson_ids))).scalars()
    )
    return _check_question_refs(db, q_ids)


def list_tree(db: OrmSession) -> list[dict]:
    units = list(
        db.execute(select(Unit).order_by(Unit.grade, Unit.order_no, Unit.id)).scalars()
    )
    lessons = list(
        db.execute(select(Lesson).order_by(Lesson.order_no, Lesson.id)).scalars()
    )
    counts = dict(
        db.execute(select(Question.lesson_id, func.count(Question.id)).group_by(Question.lesson_id)).all()
    )
    by_unit: dict[int, list[dict]] = {}
    for ls in lessons:
        by_unit.setdefault(ls.unit_id, []).append({
            "id": ls.id,
            "unit_id": ls.unit_id,
            "code": ls.code,
            "title": ls.title,
            "skill": ls.skill,
            "audio_url": ls.audio_url,
            "order_no": ls.order_no,
            "duration_min": getattr(ls, "duration_min", 10),
            "review_status": getattr(ls, "review_status", "approved"),
            "is_unit_test": bool(getattr(ls, "is_unit_test", False)),
            "question_count": int(counts.get(ls.id, 0)),
        })
    return [
        {
            "id": u.id,
            "grade": u.grade,
            "code": u.code,
            "title": u.title,
            "order_no": u.order_no,
            "lessons": by_unit.get(u.id, []),
        }
        for u in units
    ]


def create_unit(
    db: OrmSession, grade: int, code: str, title: str, order_no: int = 1, actor: User | None = None
) -> tuple[Unit | None, str | None]:
    if grade not in (8, 10):
        return None, "Khối lớp chỉ hỗ trợ 8 hoặc 10."
    code = (code or "").strip()[:16]
    title = (title or "").strip()[:160]
    if not code or not title:
        return None, "Cần nhập mã và tiêu đề Unit."
    unit = Unit(grade=grade, code=code, title=title, order_no=int(order_no or 1))
    db.add(unit)
    db.flush()
    audit.log(db, actor, "content_create", f"unit:{unit.id}", f"grade {grade} · {code} · {title}")
    db.commit()
    db.refresh(unit)
    return unit, None


def update_unit(
    db: OrmSession, unit_id: int, data: dict, actor: User | None = None
) -> tuple[Unit | None, int, str | None]:
    unit = db.get(Unit, unit_id)
    if unit is None:
        return None, 404, "Không tìm thấy Unit."
    if "grade" in data and data["grade"] is not None:
        try:
            grade = int(data["grade"])
        except (TypeError, ValueError):
            return None, 422, "Khối lớp không hợp lệ."
        if grade not in (8, 10):
            return None, 422, "Khối lớp chỉ hỗ trợ 8 hoặc 10."
        unit.grade = grade
    if "code" in data and data["code"] is not None:
        code = str(data["code"]).strip()[:16]
        if not code:
            return None, 422, "Mã Unit không được để trống."
        unit.code = code
    if "title" in data and data["title"] is not None:
        title = str(data["title"]).strip()[:160]
        if not title:
            return None, 422, "Tiêu đề Unit không được để trống."
        unit.title = title
    if "review_status" in data and data["review_status"] in ("draft", "approved"):
        ls.review_status = str(data["review_status"])
    if "duration_min" in data and data["duration_min"] is not None:
        d_min, err = _parse_int(data["duration_min"])
        if err or d_min is None or not 1 <= d_min <= 180:
            return None, 422, "Thời lượng dự kiến phải từ 1 đến 180 phút."
        ls.duration_min = d_min
    if "order_no" in data and data["order_no"] is not None:
        order_no, err = _parse_int(data["order_no"])
        if err or order_no is None:
            return None, 422, err or "Thứ tự (order_no) phải là số nguyên."
        unit.order_no = order_no
    audit.log(db, actor, "content_update", f"unit:{unit.id}", f"{unit.code} · {unit.title}")
    db.commit()
    db.refresh(unit)
    return unit, 200, None


def delete_unit(db: OrmSession, unit_id: int, actor: User | None = None) -> tuple[bool, int, str | None]:
    unit = db.get(Unit, unit_id)
    if unit is None:
        return False, 404, "Không tìm thấy Unit."
    lesson_ids = list(db.execute(select(Lesson.id).where(Lesson.unit_id == unit.id)).scalars())
    conflict = _check_lesson_refs(db, lesson_ids)
    if conflict:
        return False, 409, conflict
    audit.log(db, actor, "content_delete", f"unit:{unit.id}", f"{unit.code} · {unit.title}")
    db.delete(unit)
    db.commit()
    return True, 200, None


def get_lesson(db: OrmSession, lesson_id: int) -> dict | None:
    ls = db.get(Lesson, lesson_id)
    if ls is None:
        return None
    try:
        content = json.loads(ls.content or "{}")
    except ValueError:
        content = {}
    q_count = db.execute(
        select(func.count()).select_from(Question).where(Question.lesson_id == ls.id)
    ).scalar_one()
    return {
        "id": ls.id,
        "unit_id": ls.unit_id,
        "code": ls.code,
        "title": ls.title,
        "skill": ls.skill,
        "content": content,
        "audio_url": ls.audio_url,
        "transcript": ls.transcript,
        "order_no": ls.order_no,
        "duration_min": getattr(ls, "duration_min", 10),
        "review_status": getattr(ls, "review_status", "approved"),
        "is_unit_test": bool(getattr(ls, "is_unit_test", False)),
        "source_meta": ls.source_meta,
        "question_count": int(q_count),
    }


def create_lesson(
    db: OrmSession, unit_id: int, data: dict, actor: User | None = None
) -> tuple[Lesson | None, int, str | None]:
    unit = db.get(Unit, unit_id)
    if unit is None:
        return None, 404, "Không tìm thấy Unit."
    code = str(data.get("code") or "").strip()[:16]
    title = str(data.get("title") or "").strip()[:160]
    skill = str(data.get("skill") or "vocab").strip().lower()
    if not code or not title:
        return None, 422, "Cần nhập mã và tiêu đề bài học."
    if skill not in SKILLS:
        return None, 422, f"Kỹ năng không hợp lệ ({', '.join(SKILLS)})."
    content_json, err = _parse_json_obj(data.get("content"))
    if err:
        return None, 422, err
    audio_url = str(data.get("audio_url") or "").strip()[:255] or None
    transcript = str(data.get("transcript") or "").strip() or None
    order_no, err = _parse_int(data.get("order_no"), 1, allow_empty=True)
    if err or order_no is None:
        return None, 422, err or "Thứ tự (order_no) phải là số nguyên."
    ls = Lesson(
        unit_id=unit.id,
        code=code,
        title=title,
        skill=skill,
        content=content_json or "{}",
        audio_url=audio_url,
        transcript=transcript,
        order_no=order_no,
    )
    db.add(ls)
    db.flush()
    audit.log(db, actor, "content_create", f"lesson:{ls.id}", f"{ls.code} · {ls.title}")
    db.commit()
    db.refresh(ls)
    return ls, 200, None


def update_lesson(
    db: OrmSession, lesson_id: int, data: dict, actor: User | None = None
) -> tuple[Lesson | None, int, str | None]:
    ls = db.get(Lesson, lesson_id)
    if ls is None:
        return None, 404, "Không tìm thấy bài học."
    if "code" in data and data["code"] is not None:
        code = str(data["code"]).strip()[:16]
        if not code:
            return None, 422, "Mã bài học không được để trống."
        ls.code = code
    if "title" in data and data["title"] is not None:
        title = str(data["title"]).strip()[:160]
        if not title:
            return None, 422, "Tiêu đề bài học không được để trống."
        ls.title = title
    if "skill" in data and data["skill"] is not None:
        skill = str(data["skill"]).strip().lower()
        if skill not in SKILLS:
            return None, 422, f"Kỹ năng không hợp lệ ({', '.join(SKILLS)})."
        ls.skill = skill
    if "content" in data:
        content_json, err = _parse_json_obj(data["content"])
        if err:
            return None, 422, err
        ls.content = content_json or "{}"
    if "audio_url" in data:
        ls.audio_url = str(data["audio_url"] or "").strip()[:255] or None
    if "transcript" in data:
        ls.transcript = str(data["transcript"] or "").strip() or None
    if "review_status" in data and data["review_status"] in ("draft", "approved"):
        ls.review_status = str(data["review_status"])
    if "duration_min" in data and data["duration_min"] is not None:
        d_min, err = _parse_int(data["duration_min"])
        if err or d_min is None or not 1 <= d_min <= 180:
            return None, 422, "Thời lượng dự kiến phải từ 1 đến 180 phút."
        ls.duration_min = d_min
    if "order_no" in data and data["order_no"] is not None:
        order_no, err = _parse_int(data["order_no"])
        if err or order_no is None:
            return None, 422, err or "Thứ tự (order_no) phải là số nguyên."
        ls.order_no = order_no
    audit.log(db, actor, "content_update", f"lesson:{ls.id}", f"{ls.code} · {ls.title}")
    db.commit()
    db.refresh(ls)
    return ls, 200, None


def delete_lesson(db: OrmSession, lesson_id: int, actor: User | None = None) -> tuple[bool, int, str | None]:
    ls = db.get(Lesson, lesson_id)
    if ls is None:
        return False, 404, "Không tìm thấy bài học."
    conflict = _check_lesson_refs(db, [ls.id])
    if conflict:
        return False, 409, conflict
    audit.log(db, actor, "content_delete", f"lesson:{ls.id}", f"{ls.code} · {ls.title}")
    db.delete(ls)
    db.commit()
    return True, 200, None


def list_questions(db: OrmSession, lesson_id: int) -> tuple[list[dict] | None, int, str | None]:
    if db.get(Lesson, lesson_id) is None:
        return None, 404, "Không tìm thấy bài học."
    rows = db.execute(
        select(Question).where(Question.lesson_id == lesson_id).order_by(Question.order_no, Question.id)
    ).scalars().all()
    items = []
    for q in rows:
        try:
            opts = json.loads(q.options or "[]")
        except ValueError:
            opts = []
        items.append({
            "id": q.id,
            "lesson_id": q.lesson_id,
            "qtype": q.qtype,
            "skill": q.skill,
            "prompt": q.prompt,
            "options": opts,
            "correct_key": q.correct_key,
            "explanation": q.explanation,
            "order_no": q.order_no,
        })
    return items, 200, None


def create_question(
    db: OrmSession, lesson_id: int, data: dict, actor: User | None = None
) -> tuple[Question | None, int, str | None]:
    if db.get(Lesson, lesson_id) is None:
        return None, 404, "Không tìm thấy bài học."
    skill = str(data.get("skill") or "grammar").strip().lower()
    if skill not in SKILLS:
        return None, 422, f"Kỹ năng không hợp lệ ({', '.join(SKILLS)})."
    prompt = str(data.get("prompt") or "").strip()
    if not prompt:
        return None, 422, "Thiếu nội dung câu hỏi."
    opts, err = _parse_options(data.get("options"))
    if err:
        return None, 422, err
    key = str(data.get("correct_key") or "").strip().upper()
    if key not in VALID_KEYS:
        return None, 422, "correct_key phải là A, B, C hoặc D."
    order_no, err = _parse_int(data.get("order_no"), allow_empty=True)
    if err:
        return None, 422, err
    if order_no is None:
        existing = db.execute(select(Question.order_no).where(Question.lesson_id == lesson_id)).scalars().all()
        order_no = (max(existing) + 1) if existing else 1
    q = Question(
        lesson_id=lesson_id,
        qtype=str(data.get("qtype") or "mcq").strip()[:16] or "mcq",
        skill=skill,
        prompt=prompt,
        options=json.dumps(opts, ensure_ascii=False),
        correct_key=key,
        explanation=str(data.get("explanation") or "").strip(),
        order_no=order_no,
    )
    db.add(q)
    db.flush()
    audit.log(db, actor, "content_create", f"question:{q.id}", f"lesson:{lesson_id} · {skill}")
    db.commit()
    db.refresh(q)
    return q, 200, None


def update_question(
    db: OrmSession, question_id: int, data: dict, actor: User | None = None
) -> tuple[Question | None, int, str | None]:
    q = db.get(Question, question_id)
    if q is None:
        return None, 404, "Không tìm thấy câu hỏi."
    if "skill" in data and data["skill"] is not None:
        skill = str(data["skill"]).strip().lower()
        if skill not in SKILLS:
            return None, 422, f"Kỹ năng không hợp lệ ({', '.join(SKILLS)})."
        q.skill = skill
    if "prompt" in data and data["prompt"] is not None:
        prompt = str(data["prompt"]).strip()
        if not prompt:
            return None, 422, "Nội dung câu hỏi không được để trống."
        q.prompt = prompt
    if "options" in data:
        opts, err = _parse_options(data["options"])
        if err:
            return None, 422, err
        q.options = json.dumps(opts, ensure_ascii=False)
    if "correct_key" in data and data["correct_key"] is not None:
        key = str(data["correct_key"]).strip().upper()
        if key not in VALID_KEYS:
            return None, 422, "correct_key phải là A, B, C hoặc D."
        q.correct_key = key
    if "explanation" in data and data["explanation"] is not None:
        q.explanation = str(data["explanation"]).strip()
    if "review_status" in data and data["review_status"] in ("draft", "approved"):
        ls.review_status = str(data["review_status"])
    if "duration_min" in data and data["duration_min"] is not None:
        d_min, err = _parse_int(data["duration_min"])
        if err or d_min is None or not 1 <= d_min <= 180:
            return None, 422, "Thời lượng dự kiến phải từ 1 đến 180 phút."
        ls.duration_min = d_min
    if "order_no" in data and data["order_no"] is not None:
        order_no, err = _parse_int(data["order_no"])
        if err or order_no is None:
            return None, 422, err or "Thứ tự (order_no) phải là số nguyên."
        q.order_no = order_no
    audit.log(db, actor, "content_update", f"question:{q.id}", f"lesson:{q.lesson_id} · {q.skill}")
    db.commit()
    db.refresh(q)
    return q, 200, None


def delete_question(db: OrmSession, question_id: int, actor: User | None = None) -> tuple[bool, int, str | None]:
    q = db.get(Question, question_id)
    if q is None:
        return False, 404, "Không tìm thấy câu hỏi."
    conflict = _check_question_refs(db, [q.id])
    if conflict:
        return False, 409, conflict
    audit.log(db, actor, "content_delete", f"question:{q.id}", f"lesson:{q.lesson_id}")
    db.delete(q)
    db.commit()
    return True, 200, None
