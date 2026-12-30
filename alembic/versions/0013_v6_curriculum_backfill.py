"""Apply the V6 curriculum to an existing catalog while retaining published work."""

import json

from alembic import op
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.content_pack import apply_content, load_sgk_data
from app.models import Answer, Assignment, Lesson, Question, Submission
from app.services.practice import assigned_questions, question_snapshot

revision = "0013_v6_curriculum_backfill"
down_revision = "0012_practice_credit"
branch_labels = depends_on = None


def upgrade():
    data = load_sgk_data()
    lesson_codes = [lesson["code"] for unit in data["units"] for lesson in unit["lessons"]]
    with Session(bind=op.get_bind()) as db:
        legacy = db.execute(
            select(Assignment, Lesson)
            .join(Lesson, Lesson.id == Assignment.lesson_id)
            .where(Lesson.code.in_(lesson_codes), Assignment.kind.in_(Assignment.QUIZ_KINDS))
        ).all()
        for assignment, lesson in legacy:
            questions = assigned_questions(db, assignment)
            if assignment.source != "self":
                if assignment.question_snapshot is None:
                    assignment.question_snapshot = question_snapshot(questions)
                if assignment.materials is None:
                    assignment.materials = json.dumps({
                        "reading": json.loads(lesson.content or "{}").get("reading"),
                        "audio_url": lesson.audio_url,
                    }, ensure_ascii=False)

            submissions = db.scalars(select(Submission).where(
                Submission.assignment_id == assignment.id, Submission.question_snapshot.is_(None),
            ))
            for submission in submissions:
                # Older practice could use a different question list from the assignment.
                answered = list(db.scalars(
                    select(Question).join(Answer, Answer.question_id == Question.id)
                    .where(Answer.submission_id == submission.id).order_by(Answer.id)
                ))
                if answered or questions:
                    submission.question_snapshot = question_snapshot(answered or questions)

        db.flush()
        counts = apply_content(db, data)
        db.flush()
        print(f"V6 curriculum: {counts['units']} units, {counts['lessons']} lessons, "
              f"{counts['questions']} questions added.")


def downgrade():
    raise RuntimeError("Restore the pre-upgrade database backup to revert the V6 curriculum.")
