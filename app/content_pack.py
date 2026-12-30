"""content_pack.py — 4 Unit × 8 thành phần (32 hoạt động, 320 câu) chuẩn SGK Global Success 8 & 10 (V4).

Nạp và nâng cấp idempotent từ `app/data/sgk_content.json` theo `source_key` ổn định
(giữ nguyên FK, video giáo viên gắn và bản chốt đề của các bài đã giao).
"""
from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from app.models import Lesson, Question, Unit

DATA_FILE = Path(__file__).resolve().parent / "data" / "sgk_content.json"


def load_sgk_data() -> dict:
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))


def _payload_json(qdata: dict) -> str | None:
    payload = qdata.get("answer_payload")
    return json.dumps(payload, ensure_ascii=False) if payload is not None else None


def _upsert_question(
    db: OrmSession,
    lesson_id: int,
    order_no: int,
    qdata: dict,
    by_source_key: dict[str, Question],
    by_order: dict[int, Question],
) -> bool:
    opts_json = json.dumps(qdata.get("options", []), ensure_ascii=False)
    payload_json = _payload_json(qdata)
    qtype = qdata.get("qtype", "mcq")
    skey = qdata.get("source_key")

    existing = (by_source_key.get(skey) if skey else None) or by_order.get(order_no)
    if existing is not None:
        existing.qtype = qtype
        existing.skill = qdata["skill"]
        existing.prompt = qdata["prompt"]
        existing.options = opts_json
        existing.correct_key = qdata.get("correct_key", "")
        existing.answer_payload = payload_json
        existing.explanation = qdata.get("explanation", "")
        existing.source_key = skey or existing.source_key
        existing.review_status = qdata.get("review_status", "approved")
        existing.source_ref = qdata.get("source_ref")
        existing.order_no = order_no
        if existing.source_key:
            by_source_key[existing.source_key] = existing
        by_order[order_no] = existing
        return False

    row = Question(
        lesson_id=lesson_id,
        qtype=qtype,
        skill=qdata["skill"],
        order_no=order_no,
        prompt=qdata["prompt"],
        options=opts_json,
        correct_key=qdata.get("correct_key", ""),
        answer_payload=payload_json,
        explanation=qdata.get("explanation", ""),
        source_key=skey,
        review_status=qdata.get("review_status", "approved"),
        source_ref=qdata.get("source_ref"),
    )
    db.add(row)
    if skey:
        by_source_key[skey] = row
    by_order[order_no] = row
    return True


def _upgrade_placement(db: OrmSession, pl_data: dict) -> int:
    """Cập nhật audio_url, transcript và 7 câu nghe cho PL-25 nếu đã tồn tại trong CSDL."""
    pl = db.execute(select(Lesson).where(Lesson.code == "PL-25")).scalar_one_or_none()
    if pl is None:
        return 0
    pl.audio_url = pl_data["audio_url"]
    pl.transcript = pl_data["transcript"]
    content = json.loads(pl.content or "{}")
    content["reading"] = pl_data["reading"]
    pl.content = json.dumps(content, ensure_ascii=False)

    rows = db.execute(
        select(Question).where(Question.lesson_id == pl.id).order_by(Question.order_no, Question.id)
    ).scalars().all()
    by_source_key = {row.source_key: row for row in rows if row.source_key}
    by_order: dict[int, Question] = {}
    for row in rows:
        by_order.setdefault(row.order_no, row)

    created = 0
    for idx, qdata in enumerate(pl_data["listening_questions"], start=19):
        if _upsert_question(db, pl.id, idx, qdata, by_source_key, by_order):
            created += 1
    return created


def ensure_content(db: OrmSession) -> dict:
    """Nạp/nâng cấp 4 Unit, 32 hoạt động, 320 câu (và PL-25). Idempotent và giữ nguyên FK/video."""
    result = apply_content(db, load_sgk_data())
    db.commit()
    return result


def apply_content(db: OrmSession, data: dict) -> dict:
    """Nạp học liệu trong giao dịch do bên gọi quản lý."""
    units_created = lessons_created = questions_created = 0

    for udata in data["units"]:
        unit = db.execute(
            select(Unit).where(Unit.code == udata["code"], Unit.grade == udata["grade"])
        ).scalar_one_or_none()
        if unit is None:
            unit = Unit(
                grade=udata["grade"],
                code=udata["code"],
                title=udata["title"],
                order_no=udata["order_no"],
            )
            db.add(unit)
            db.flush()
            units_created += 1
        else:
            unit.title = udata["title"]
            unit.order_no = udata["order_no"]

        for ldata in udata["lessons"]:
            lesson = db.execute(
                select(Lesson).where(Lesson.code == ldata["code"])
            ).scalar_one_or_none()
            content_json = json.dumps(ldata["content"], ensure_ascii=False)
            source_meta_json = (
                json.dumps(ldata["source_meta"], ensure_ascii=False)
                if ldata.get("source_meta") is not None
                else None
            )
            duration_min = int(ldata.get("duration_min") or ldata.get("content", {}).get("minutes") or 10)
            review_status = ldata.get("review_status", "approved")
            is_unit_test = bool(ldata.get("is_unit_test", False))
            if lesson is None:
                lesson = Lesson(
                    unit_id=unit.id,
                    code=ldata["code"],
                    title=ldata["title"],
                    skill=ldata["skill"],
                    order_no=ldata["order_no"],
                    content=content_json,
                    audio_url=ldata.get("audio_url"),
                    transcript=ldata.get("transcript"),
                    duration_min=duration_min,
                    review_status=review_status,
                    source_meta=source_meta_json,
                    is_unit_test=is_unit_test,
                )
                db.add(lesson)
                db.flush()
                lessons_created += 1
            else:
                # Giữ nguyên video_url, video_path, video_title, video_by do giáo viên gắn
                lesson.unit_id = unit.id
                lesson.title = ldata["title"]
                lesson.skill = ldata["skill"]
                lesson.order_no = ldata["order_no"]
                lesson.content = content_json
                lesson.audio_url = ldata.get("audio_url")
                lesson.transcript = ldata.get("transcript")
                lesson.duration_min = duration_min
                lesson.review_status = review_status
                lesson.source_meta = source_meta_json
                lesson.is_unit_test = is_unit_test

            qrows = db.execute(
                select(Question)
                .where(Question.lesson_id == lesson.id)
                .order_by(Question.order_no, Question.id)
            ).scalars().all()
            by_source_key = {row.source_key: row for row in qrows if row.source_key}
            by_order: dict[int, Question] = {}
            for row in qrows:
                by_order.setdefault(row.order_no, row)

            for order_no, qdata in enumerate(ldata["questions"], start=1):
                if _upsert_question(db, lesson.id, order_no, qdata, by_source_key, by_order):
                    questions_created += 1

    return {"units": units_created, "lessons": lessons_created, "questions": questions_created}


if __name__ == "__main__":
    from app.db import Base, SessionLocal, engine

    Base.metadata.create_all(engine)
    s = SessionLocal()
    try:
        print(ensure_content(s))
    finally:
        s.close()
