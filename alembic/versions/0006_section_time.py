"""Per-section study totals; historical undifferentiated time is not backfilled."""
from alembic import op
import sqlalchemy as sa

revision = "0006_section_time"
down_revision = "0005_parent_consent"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("section_study_time",
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("lesson_id", sa.Integer(), sa.ForeignKey("lessons.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("section", sa.String(20), primary_key=True), sa.Column("seconds", sa.Integer(), nullable=False))


def downgrade():
    op.drop_table("section_study_time")
