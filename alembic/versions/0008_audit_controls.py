"""Audit follow-up: immutable submission questions, study event identity, login history and BR2."""
from alembic import op
import sqlalchemy as sa

revision="0008_audit_controls"
down_revision="0007_placement_term"
branch_labels=None
depends_on=None

def upgrade():
    op.add_column("submissions",sa.Column("question_snapshot",sa.Text(),nullable=True))
    op.create_table("login_history",
        sa.Column("id",sa.Integer(),primary_key=True),
        sa.Column("user_id",sa.Integer(),sa.ForeignKey("users.id",ondelete="CASCADE"),nullable=False),
        sa.Column("at",sa.DateTime(),nullable=False))
    op.create_index("ix_login_history_user_id","login_history",["user_id"])
    op.create_index("ix_login_history_at","login_history",["at"])
    op.create_table("study_events",
        sa.Column("student_id",sa.Integer(),sa.ForeignKey("users.id",ondelete="CASCADE"),primary_key=True),
        sa.Column("event_id",sa.String(64),primary_key=True),
        sa.Column("lesson_id",sa.Integer(),sa.ForeignKey("lessons.id",ondelete="CASCADE"),nullable=False),
        sa.Column("class_id",sa.Integer(),sa.ForeignKey("classes.id",ondelete="CASCADE"),nullable=False),
        sa.Column("seconds",sa.Integer(),nullable=False),sa.Column("percent",sa.Integer(),nullable=False),
        sa.Column("created_at",sa.DateTime(),server_default=sa.func.now(),nullable=False))
    op.create_index("ix_study_events_lesson_id","study_events",["lesson_id"])
    op.create_index("ix_study_events_class_id","study_events",["class_id"])
    # No arbitrary class choice for conflicting historical rows. Keep them in review status.
    op.execute("UPDATE enrollments SET status='review' WHERE status='active' AND student_id IN "
               "(SELECT student_id FROM enrollments WHERE status='active' GROUP BY student_id HAVING COUNT(*)>1)")
    op.create_index("uq_active_student_enrollment","enrollments",["student_id"],unique=True,
        sqlite_where=sa.text("status='active'"),postgresql_where=sa.text("status='active'"))

def downgrade():
    op.drop_index("uq_active_student_enrollment",table_name="enrollments")
    op.drop_table("study_events")
    op.drop_table("login_history")
    op.drop_column("submissions","question_snapshot")
