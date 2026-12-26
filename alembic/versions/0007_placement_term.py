"""Explicit school-term identity for placement; do not guess historical terms."""
from alembic import op
import sqlalchemy as sa

revision = "0007_placement_term"
down_revision = "0006_section_time"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("assignments", sa.Column("placement_term", sa.String(40), nullable=True))


def downgrade():
    op.drop_column("assignments", "placement_term")
