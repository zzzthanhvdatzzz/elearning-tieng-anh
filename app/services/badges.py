"""services/badges.py — xét và trao huy hiệu (badges, student_badges)."""
from __future__ import annotations

import json

from sqlalchemy import func, select
from sqlalchemy.orm import Session as OrmSession

from app.models import Assignment, Badge, Progress, StudentBadge, Submission, User
from app.services import notify

BADGE_DEFS: list[tuple[str, str, dict]] = [
    ("first_lesson", "Hoàn thành bài đầu tiên", {"lessons_done": 1}),
    ("placement_done", "Hoàn thành kiểm tra đầu vào", {"placement_graded": True}),
    ("five_lessons", "Hoàn thành 5 bài học", {"lessons_done": 5}),
    ("high_score", "Đạt điểm >= 8.0 ở một bài", {"high_score": 8.0}),
]


def ensure_catalog(db: OrmSession) -> dict[str, Badge]:
    existing = {b.code: b for b in db.execute(select(Badge)).scalars().all()}
    created = False
    for code, title, cond in BADGE_DEFS:
        if code not in existing:
            badge = Badge(code=code, title=title, condition=json.dumps(cond, ensure_ascii=False))
            db.add(badge)
            existing[code] = badge
            created = True
    if created:
        db.flush()
    return existing


def _qualified_codes(db: OrmSession, student_id: int) -> set[str]:
    lessons_done = db.execute(
        select(func.count()).select_from(Progress).where(
            Progress.student_id == student_id, Progress.percent >= 100
        )
    ).scalar_one()

    placement_done = db.execute(
        select(Submission.id)
        .join(Assignment, Assignment.id == Submission.assignment_id)
        .where(
            Submission.student_id == student_id,
            Assignment.kind == "placement",
            Submission.status == "graded",
        )
        .limit(1)
    ).first() is not None

    has_high = db.execute(
        select(Submission.id)
        .where(Submission.student_id == student_id, Submission.final_score >= 8.0)
        .limit(1)
    ).first() is not None

    earned: set[str] = set()
    if lessons_done >= 1:
        earned.add("first_lesson")
    if placement_done:
        earned.add("placement_done")
    if lessons_done >= 5:
        earned.add("five_lessons")
    if has_high:
        earned.add("high_score")
    return earned


def evaluate_badges(db: OrmSession, student: User) -> list[Badge]:
    """Xét điều kiện và trao huy hiệu mới (idempotent). Trả danh sách huy hiệu vừa đạt."""
    catalog = ensure_catalog(db)
    already = {
        sb.badge_id
        for sb in db.execute(
            select(StudentBadge).where(StudentBadge.student_id == student.id)
        ).scalars()
    }
    qualified = _qualified_codes(db, student.id)
    newly_awarded: list[Badge] = []

    for code, _, _ in BADGE_DEFS:
        badge = catalog.get(code)
        if badge is None or code not in qualified or badge.id in already:
            continue
        db.add(StudentBadge(student_id=student.id, badge_id=badge.id))
        notify.push(
            db,
            student.id,
            f"Nhận huy hiệu mới: {badge.title}",
            f"Chúc mừng bạn đã đạt huy hiệu '{badge.title}'.",
        )
        newly_awarded.append(badge)

    if newly_awarded:
        db.commit()
    return newly_awarded


def badges_for_student(db: OrmSession, student_id: int) -> dict:
    """Trả huy hiệu đã đạt và tiến độ danh mục cho dashboard / báo cáo."""
    catalog = ensure_catalog(db)
    db.flush()
    rows = db.execute(
        select(StudentBadge, Badge)
        .join(Badge, Badge.id == StudentBadge.badge_id)
        .where(StudentBadge.student_id == student_id)
        .order_by(StudentBadge.awarded_at.asc(), StudentBadge.id.asc())
    ).all()
    earned_list = [
        {
            "code": b.code,
            "title": b.title,
            "awarded_at": sb.awarded_at.isoformat() if sb.awarded_at else None,
        }
        for sb, b in rows
    ]
    earned_map = {e["code"]: e["awarded_at"] for e in earned_list}
    return {
        "earned": earned_list,
        "earned_count": len(earned_list),
        "total": len(BADGE_DEFS),
        "catalog": [
            {
                "code": code,
                "title": catalog[code].title if code in catalog else title,
                "earned": code in earned_map,
                "awarded_at": earned_map.get(code),
            }
            for code, title, _ in BADGE_DEFS
        ],
    }
