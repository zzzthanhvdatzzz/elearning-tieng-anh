"""Update the built-in practice and placement questions in place."""

import json
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "0004_practice_content"
down_revision = "0003_en_invitation_practice"
branch_labels = None
depends_on = None

QUESTIONS = sa.table(
    "questions", sa.column("id"), sa.column("lesson_id"), sa.column("order_no"),
    sa.column("prompt"), sa.column("options"), sa.column("explanation"),
)
LESSONS = sa.table(
    "lessons", sa.column("id"), sa.column("unit_id"), sa.column("code"), sa.column("content"),
)
UNITS = sa.table("units", sa.column("id"), sa.column("grade"), sa.column("code"))


def _update_question(db, lesson_id: int, change: dict, reverse: bool) -> None:
    source, target = ("to", "from") if reverse else ("from", "to")
    matches = sa.and_(
        QUESTIONS.c.lesson_id == lesson_id,
        QUESTIONS.c.order_no == change["order"],
        QUESTIONS.c.prompt == change[source],
    )
    values = {"prompt": change[target]}
    if f"{source}_explanation" in change:
        matches = sa.and_(matches, QUESTIONS.c.explanation == change[f"{source}_explanation"])
        values["explanation"] = change[f"{target}_explanation"]
    if f"{source}_options" not in change:
        db.execute(QUESTIONS.update().where(matches).values(values))
        return

    values["options"] = json.dumps(change[f"{target}_options"], ensure_ascii=False)
    for row in db.execute(sa.select(QUESTIONS.c.id, QUESTIONS.c.options).where(matches)).all():
        try:
            options = json.loads(row.options or "[]")
        except ValueError:
            continue
        if options == change[f"{source}_options"]:
            db.execute(QUESTIONS.update().where(QUESTIONS.c.id == row.id, matches).values(values))


def _update_passage(db, lesson, passage: str, reverse: bool) -> None:
    try:
        content = json.loads(lesson.content or "{}")
    except ValueError:
        return
    if not isinstance(content, dict):
        return
    if reverse and content.get("reading") == passage:
        del content["reading"]
    elif not reverse and not content.get("reading"):
        content["reading"] = passage
    else:
        return
    db.execute(LESSONS.update().where(LESSONS.c.id == lesson.id).values(
        content=json.dumps(content, ensure_ascii=False),
    ))


def _apply(reverse: bool) -> None:
    edits = json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf-8"))
    db = op.get_bind()
    for edit in edits:
        lessons = db.execute(
            sa.select(LESSONS.c.id, LESSONS.c.content)
            .join(UNITS, LESSONS.c.unit_id == UNITS.c.id)
            .where(UNITS.c.grade == edit["grade"], UNITS.c.code == edit["unit"],
                   LESSONS.c.code == edit["lesson"])
        ).all()
        for lesson in lessons:
            for change in edit["questions"]:
                _update_question(db, lesson.id, change, reverse)
            if "reading" in edit:
                _update_passage(db, lesson, edit["reading"], reverse)


def upgrade() -> None:
    _apply(reverse=False)


def downgrade() -> None:
    _apply(reverse=True)
