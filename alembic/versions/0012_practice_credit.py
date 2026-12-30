"""Record the practice evidence used when publishing an assignment."""
from alembic import op
import sqlalchemy as sa

revision = "0012_practice_credit"
down_revision = "0011_v4_curriculum_family"
branch_labels = depends_on = None


def upgrade():
    sub_cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("submissions")}
    with op.batch_alter_table("submissions") as batch:
        if "practice_materials" not in sub_cols:
            batch.add_column(sa.Column("practice_materials", sa.Text()))
        if "credited_from_id" not in sub_cols:
            batch.add_column(sa.Column("credited_from_id", sa.Integer()))
            batch.create_foreign_key("fk_practice_source", "submissions", ["credited_from_id"], ["id"], ondelete="SET NULL")
            batch.create_unique_constraint("uq_practice_source", ["credited_from_id"])


def downgrade():
    with op.batch_alter_table("submissions") as batch:
        batch.drop_constraint("uq_practice_source", type_="unique")
        batch.drop_constraint("fk_practice_source", type_="foreignkey")
        batch.drop_column("credited_from_id")
        batch.drop_column("practice_materials")
