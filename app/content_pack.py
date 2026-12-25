"""content_pack.py — 4 Unit × 6 bài × 10 câu (240 câu) chuẩn SGK Tiếng Anh Global Success 8 & 10.

Nạp và nâng cấp idempotent từ `app/data/sgk_content.json` kèm audio MP3 & transcript.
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


def _upsert_question(
    db: OrmSession,
    lesson_id: int,
    order_no: int,
    qdata: dict,
    by_order: dict[int, Question],
) -> bool:
    opts_json = json.dumps(qdata["options"], ensure_ascii=False)
    existing = by_order.get(order_no)
    if existing is not None:
        existing.qtype = "mcq"
        existing.skill = qdata["skill"]
        existing.prompt = qdata["prompt"]
        existing.options = opts_json
        existing.correct_key = qdata["correct_key"]
        existing.explanation = qdata["explanation"]
        return False

    row = Question(
        lesson_id=lesson_id,
        qtype="mcq",
        skill=qdata["skill"],
        order_no=order_no,
        prompt=qdata["prompt"],
        options=opts_json,
        correct_key=qdata["correct_key"],
        explanation=qdata["explanation"],
    )
    db.add(row)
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
    by_order: dict[int, Question] = {}
    for row in rows:
        by_order.setdefault(row.order_no, row)

    created = 0
    for idx, qdata in enumerate(pl_data["listening_questions"], start=19):
        if _upsert_question(db, pl.id, idx, qdata, by_order):
            created += 1
    return created


def ensure_content(db: OrmSession) -> dict:
    """Nạp/nâng cấp 4 Unit, 24 bài, 240 câu (và PL-25). Idempotent và giữ nguyên FK/video."""
    data = load_sgk_data()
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

            qrows = db.execute(
                select(Question)
                .where(Question.lesson_id == lesson.id)
                .order_by(Question.order_no, Question.id)
            ).scalars().all()
            by_order: dict[int, Question] = {}
            for row in qrows:
                by_order.setdefault(row.order_no, row)

            for order_no, qdata in enumerate(ldata["questions"], start=1):
                if _upsert_question(db, lesson.id, order_no, qdata, by_order):
                    questions_created += 1

    questions_created += _upgrade_placement(db, data["placement"])
    db.commit()
    return {"units": units_created, "lessons": lessons_created, "questions": questions_created}


if __name__ == "__main__":
    from app.db import Base, SessionLocal, engine

    Base.metadata.create_all(engine)
    s = SessionLocal()
    try:
        print(ensure_content(s))
    finally:
        s.close()
