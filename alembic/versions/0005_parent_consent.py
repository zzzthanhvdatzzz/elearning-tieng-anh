"""Require student authorization for new links, preserving prior approvals."""
from alembic import op
import sqlalchemy as sa

revision = "0005_parent_consent"
down_revision = "0004_practice_content"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("parent_links", sa.Column("student_authorized_at", sa.DateTime(), nullable=True))
    op.add_column("parent_links", sa.Column("legacy_approved", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_table("parent_invitations",
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("parent_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("code_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(), nullable=False))
    # Record prior approval separately. It is not evidence of student authorization.
    links = sa.table("parent_links", sa.column("status"), sa.column("legacy_approved", sa.Boolean()))
    op.execute(links.update().where(links.c.status == "approved").values(legacy_approved=True))
    op.execute(links.update().where(links.c.status == "pending").values(status="legacy_hold"))


def downgrade():
    # Never restore unverifiable approvals when rolling back to older code.
    op.execute("UPDATE parent_links SET status='rejected' WHERE status='legacy_hold'")
    op.drop_table("parent_invitations")
    op.drop_column("parent_links", "legacy_approved")
    op.drop_column("parent_links", "student_authorized_at")
