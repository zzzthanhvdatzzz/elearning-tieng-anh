"""Add classwork recipients and separate identifiable historical self-practice."""
from datetime import timedelta

from alembic import op
import sqlalchemy as sa

revision = "0009_classwork"
down_revision = "0008_audit_controls"
branch_labels = depends_on = None


def _classify_legacy_self_practice():
    assignments = sa.table("assignments", sa.column("id"), sa.column("kind"),
        sa.column("title"), sa.column("lesson_id"), sa.column("source"), sa.column("deadline"),
        sa.column("created_at", sa.DateTime()), sa.column("max_attempts"), sa.column("weight_auto"),
        sa.column("weight_teacher"))
    lessons = sa.table("lessons", sa.column("id"), sa.column("title"))
    notifications = sa.table("notifications", sa.column("title"), sa.column("created_at", sa.DateTime()))
    questions = sa.table("assignment_questions", sa.column("assignment_id"))
    # These are the exact defaults of the V2 lazy assignment creators.
    signatures = (
        ("practice", "Luyện tập — ", 3, 1.0, 0.0),
        ("writing", "Bài viết — ", 2, 0.0, 1.0),
        ("speaking", "Bài nói — ", 2, 0.0, 1.0),
    )
    db = op.get_bind()
    for kind, prefix, attempts, auto_weight, teacher_weight in signatures:
        generated_title = sa.literal(prefix) + lessons.c.title
        conditions = [
            assignments.c.source == "legacy", assignments.c.kind == kind,
            assignments.c.deadline.is_(None), assignments.c.title == generated_title,
            assignments.c.max_attempts == attempts, assignments.c.weight_auto == auto_weight,
            assignments.c.weight_teacher == teacher_weight,
        ]
        if kind != "practice":
            conditions.append(~sa.select(questions.c.assignment_id).where(
                questions.c.assignment_id == assignments.c.id).exists())
        candidates = db.execute(sa.select(assignments.c.id, assignments.c.title, assignments.c.created_at)
            .join(lessons, lessons.c.id == assignments.c.lesson_id).where(*conditions)).all()
        for row in candidates:
            # Teacher publications used the same transaction as the matching notification.
            # Allow for SQLite inserts crossing a clock second.
            publication = db.scalar(sa.select(notifications.c.title).where(
                notifications.c.title == "Bài mới: " + row.title[:120],
                notifications.c.created_at.between(
                    row.created_at - timedelta(seconds=1), row.created_at + timedelta(minutes=1),
                ),
            ).limit(1))
            if publication is None:
                db.execute(assignments.update().where(assignments.c.id == row.id).values(source="self"))


def upgrade():
    for column in (
        sa.Column("source", sa.String(16), nullable=False, server_default="legacy"),
        sa.Column("status", sa.String(16), nullable=False, server_default="published"),
        sa.Column("policy", sa.String(10), nullable=False, server_default="best"),
        sa.Column("instructions", sa.Text(), nullable=False, server_default=""),
        sa.Column("question_snapshot", sa.Text()),
        sa.Column("materials", sa.Text()),
        sa.Column("hide_answers", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("term", sa.String(40)),
        sa.Column("request_id", sa.String(100)),
    ):
        op.add_column("assignments", column)
    op.create_index("uq_assignment_request", "assignments", ["request_id"], unique=True)
    op.add_column("submissions", sa.Column("request_id", sa.String(64)))
    op.create_index("uq_submission_request", "submissions", ["assignment_id", "student_id", "request_id"], unique=True)
    op.add_column("notifications", sa.Column("assignment_id", sa.Integer()))
    op.create_table("assignment_recipients",
        sa.Column("assignment_id", sa.Integer(), sa.ForeignKey("assignments.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("assigned_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("deadline", sa.DateTime()), sa.Column("max_attempts", sa.Integer()),
        sa.Column("exempt", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("revision_after", sa.Integer()))
    op.create_index("ix_assignment_recipients_student_id", "assignment_recipients", ["student_id"])
    _classify_legacy_self_practice()


def downgrade():
    raise RuntimeError("V2 cannot represent recipient history. Restore the pre-upgrade snapshot.")
