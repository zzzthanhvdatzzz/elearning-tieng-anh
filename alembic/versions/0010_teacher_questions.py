"""Allow assignment-only questions outside the lesson bank."""
import sqlalchemy as sa
from alembic import op

revision = "0010_teacher_questions"
down_revision = "0009_classwork"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("questions") as batch:
        batch.alter_column("lesson_id", existing_type=sa.Integer(), nullable=True)


def downgrade():
    questions = sa.table("questions", sa.column("lesson_id"))
    if op.get_bind().scalar(sa.select(sa.func.count()).select_from(questions).where(questions.c.lesson_id.is_(None))):
        raise RuntimeError("Restore the pre-upgrade backup to keep authored assignment answers intact.")
    with op.batch_alter_table("questions") as batch:
        batch.alter_column("lesson_id", existing_type=sa.Integer(), nullable=False)
