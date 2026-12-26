"""Keep V2 history unclassified. Only explicit publications have a roster."""
from alembic import op
import sqlalchemy as sa

revision = "0009_classwork"
down_revision = "0008_audit_controls"
branch_labels = depends_on = None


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


def downgrade():
    raise RuntimeError("V2 cannot represent recipient history. Restore the pre-upgrade snapshot.")
