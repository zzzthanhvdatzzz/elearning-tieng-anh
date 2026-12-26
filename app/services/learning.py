"""services/learning.py — F5/F6: lộ trình theo Unit và ghi nhận tiến độ học.

Ghi cả phần trăm VÀ số giây (quyết định ở mục 3.7): phần trăm một mình không phân biệt
được người học 5 phút với người học 50 phút.
"""
from __future__ import annotations

import json
import re
from uuid import uuid4
from datetime import datetime, timezone

from sqlalchemy import case, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session as OrmSession

from app.models import DailyStudyTime, Lesson, Progress, SectionStudyTime, StudyEvent, Unit, User
from app.services.assignments import VIETNAM_TIME
from app.services.placement import active_class

MAX_SECONDS_PER_PING = 3600  # chặn client gửi số giây vô lý (tab ngủ 8 tiếng)


def student_grade(db: OrmSession, student: User) -> int | None:
    klass = active_class(db, student.id)
    return klass.grade if klass else None


def units_for_student(db: OrmSession, student: User) -> list[dict]:
    """Các Unit của đúng khối lớp học sinh, kèm % hoàn thành từng bài."""
    grade = student_grade(db, student)
    if grade is None:
        return []

    units = list(
        db.execute(select(Unit).where(Unit.grade == grade).order_by(Unit.order_no)).scalars()
    )
    progress_rows = {
        p.lesson_id: p
        for p in db.execute(select(Progress).where(Progress.student_id == student.id)).scalars()
    }

    out = []
    for unit in units:
        lessons = list(
            db.execute(select(Lesson).where(Lesson.unit_id == unit.id).order_by(Lesson.order_no)).scalars()
        )
        items = []
        done = 0
        for lesson in lessons:
            p = progress_rows.get(lesson.id)
            percent = p.percent if p else 0
            done += int(percent >= 100)
            items.append({"lesson": lesson, "percent": percent, "seconds": p.seconds if p else 0})
        out.append({
            "unit": unit,
            "lessons": items,
            "percent": round(100 * done / len(items)) if items else 0,
        })
    return out


def next_lesson(db: OrmSession, student: User, plan: list[dict] | None = None) -> dict | None:
    """Prefer the least proficient measured skill, preserving syllabus order within a skill."""
    from app.services.report import skill_rows

    if plan is None:
        plan = units_for_student(db, student)
    pending = [{"unit": unit["unit"], **item} for unit in plan for item in unit["lessons"]
               if item["percent"] < 100]
    if not pending:
        return None
    for row in sorted(skill_rows(db, student.id), key=lambda item: (item["avg"], item["skill"])):
        for item in pending:
            if item["lesson"].skill == row["skill"]:
                return item
    return pending[0]


def lesson_detail(db: OrmSession, student: User, lesson_id: int) -> dict | None:
    """Trả dữ liệu bài học nếu bài thuộc khối lớp của học sinh; ngược lại None.

    Chặn ở service, không tin vào id do client gửi (chống IDOR — NFR3).
    """
    lesson = db.get(Lesson, lesson_id)
    if lesson is None:
        return None
    grade = student_grade(db, student)
    if grade is None:
        return None
    unit = db.get(Unit, lesson.unit_id)
    if unit is None or unit.grade != grade:
        return None

    content = {}
    if lesson.content:
        try:
            content = json.loads(lesson.content)
        except json.JSONDecodeError:
            content = {}

    p = db.execute(
        select(Progress).where(Progress.student_id == student.id, Progress.lesson_id == lesson.id)
    ).scalar_one_or_none()

    return {
        "lesson": lesson,
        "unit": unit,
        "content": content,
        "percent": p.percent if p else 0,
        "seconds": p.seconds if p else 0,
        "question_count": len(lesson.questions),
        "sections": dict(db.execute(select(SectionStudyTime.section, SectionStudyTime.seconds).where(
            SectionStudyTime.student_id == student.id, SectionStudyTime.lesson_id == lesson_id)).all()),
    }


def add_progress(
    db: OrmSession,
    student: User,
    lesson_id: int,
    seconds: int = 0,
    percent: int | None = None,
    completed: bool = False,
    sections: dict[str, int] | None = None,
    event_id: str | None = None,
) -> dict:
    """Cộng dồn thời gian học. Phần trăm chỉ tăng, không bao giờ giảm; kẹp 0–100."""
    lesson = db.get(Lesson, lesson_id)
    if lesson is None:
        raise ValueError("lesson_not_found")

    now = datetime.utcnow()
    delta = min(max(0, int(seconds)), MAX_SECONDS_PER_PING)
    if sections is not None:
        allowed = {"overview", "listening", "vocab", "grammar", "reading", "writing", "speaking", "video"}
        if (not isinstance(sections, dict) or any(key not in allowed or type(n) is not int or n < 0
                                                for key, n in sections.items())
                or sum(sections.values()) > MAX_SECONDS_PER_PING):
            raise ValueError("invalid_sections")
        delta = sum(sections.values())  # do not count the same seconds twice
    else:
        sections = {"overview": delta}  # old clients still send an undifferentiated delta
    progress_percent = 100 if completed else max(0, min(100, int(percent or 0)))
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    klass=active_class(db,student.id)
    if klass is None or lesson.unit.grade != klass.grade:
        raise ValueError("lesson_not_found")
    if event_id is not None and (not isinstance(event_id,str) or not re.fullmatch(r"[A-Za-z0-9_-]{8,64}",event_id)):
        raise ValueError("invalid_sections")
    event_id=event_id or uuid4().hex
    accepted=db.scalar(insert(StudyEvent).values(student_id=student.id,event_id=event_id,lesson_id=lesson.id,
      class_id=klass.id,seconds=delta,percent=progress_percent).on_conflict_do_nothing(
      index_elements=[StudyEvent.student_id,StudyEvent.event_id]).returning(StudyEvent.event_id))
    if accepted is None:
        original=db.get(StudyEvent,(student.id,event_id))
        if original.lesson_id != lesson.id: raise ValueError("invalid_sections")
        row=db.scalar(select(Progress).where(Progress.student_id==student.id,Progress.lesson_id==lesson.id))
        db.commit()
        return {"percent":row.percent if row else 0,"seconds":row.seconds if row else 0}
    progress = insert(Progress).values(
        student_id=student.id, lesson_id=lesson_id, seconds=delta,
        percent=progress_percent, last_seen_at=now,
    )
    row = db.scalars(progress.on_conflict_do_update(
        index_elements=[Progress.student_id, Progress.lesson_id],
        set_={"seconds": Progress.seconds + delta, "last_seen_at": now,
              "percent": case((Progress.percent > progress_percent, Progress.percent), else_=progress_percent)},
    ).returning(Progress), execution_options={"populate_existing": True}).one()
    for section, count in sections.items():
        if count:
            db.execute(insert(SectionStudyTime).values(student_id=student.id, lesson_id=lesson_id,
                section=section, seconds=count).on_conflict_do_update(
                    index_elements=[SectionStudyTime.student_id, SectionStudyTime.lesson_id, SectionStudyTime.section],
                    set_={"seconds": SectionStudyTime.seconds + count}))
    if delta:
        day = now.replace(tzinfo=timezone.utc).astimezone(VIETNAM_TIME).date()
        db.execute(insert(DailyStudyTime).values(student_id=student.id, day=day, seconds=delta)
                   .on_conflict_do_update(index_elements=[DailyStudyTime.student_id, DailyStudyTime.day],
                                          set_={"seconds": DailyStudyTime.seconds + delta}))

    db.commit()
    db.refresh(row)
    if row.percent >= 100:
        from app.services import badges

        badges.evaluate_badges(db, student)
    return {"percent": row.percent, "seconds": row.seconds}


def progress_summary(db: OrmSession, student: User) -> dict:
    """Số liệu cho dashboard S4: thời gian tuần này, số bài hoàn thành."""
    rows = list(db.execute(select(Progress).where(Progress.student_id == student.id)).scalars())
    return {
        "lessons_started": len(rows),
        "lessons_done": sum(1 for r in rows if r.percent >= 100),
        "total_seconds": sum(r.seconds for r in rows),
    }
