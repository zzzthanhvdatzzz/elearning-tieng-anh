"""BR3: persist only explicit student authorization; no automatic grandfathering."""
from alembic import op
import sqlalchemy as sa

revision = "0005_parent_consent"
down_revision = "0004_practice_content"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("parent_links", sa.Column("student_authorized_at", sa.DateTime(), nullable=True))
    op.create_table("parent_invitations",
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("parent_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("code_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(), nullable=False))
    # Keep old links for investigation/re-consent, without granting new or existing reports.
    op.execute("UPDATE parent_links SET status='legacy_hold' WHERE status IN ('approved','pending')")


def downgrade():
    # Never restore unverifiable approvals when rolling back to older code.
    op.execute("UPDATE parent_links SET status='rejected' WHERE status='legacy_hold'")
    op.drop_table("parent_invitations")
    op.drop_column("parent_links", "student_authorized_at")
