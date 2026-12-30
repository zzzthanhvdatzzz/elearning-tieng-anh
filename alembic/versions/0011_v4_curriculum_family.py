"""V4: interactive question metadata, lesson review/unit test flags, and family email monthly reports."""
from alembic import op
import sqlalchemy as sa

revision = "0011_v4_curriculum_family"
down_revision = "0010_teacher_questions"
branch_labels = depends_on = None


def _cols(table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def _tables() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def upgrade():
    lesson_cols = _cols("lessons")
    for col in (
        sa.Column("duration_min", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("review_status", sa.String(16), nullable=False, server_default="approved"),
        sa.Column("source_meta", sa.Text()),
        sa.Column("is_unit_test", sa.Boolean(), nullable=False, server_default=sa.false()),
    ):
        if col.name not in lesson_cols:
            op.add_column("lessons", col)

    q_cols = _cols("questions")
    for col in (
        sa.Column("answer_payload", sa.Text()),
        sa.Column("source_key", sa.String(64)),
        sa.Column("review_status", sa.String(16), nullable=False, server_default="approved"),
        sa.Column("source_ref", sa.String(120)),
    ):
        if col.name not in q_cols:
            op.add_column("questions", col)
    q_indexes = {ix["name"] for ix in sa.inspect(op.get_bind()).get_indexes("questions")}
    if "ix_questions_source_key" not in q_indexes:
        op.create_index("ix_questions_source_key", "questions", ["source_key"])

    if "response_text" not in _cols("answers"):
        op.add_column("answers", sa.Column("response_text", sa.Text()))

    tables = _tables()
    if "family_contacts" not in tables:
        op.create_table(
            "family_contacts",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("class_id", sa.Integer(), sa.ForeignKey("classes.id", ondelete="SET NULL")),
            sa.Column("parent_name", sa.String(120), nullable=False, server_default=""),
            sa.Column("relation", sa.String(40), nullable=False, server_default="Phụ huynh"),
            sa.Column("email", sa.String(255), nullable=False),
            sa.Column("proposed_by", sa.String(16), nullable=False, server_default="teacher"),
            sa.Column("status", sa.String(24), nullable=False, server_default="pending_student"),
            sa.Column("student_confirmed_at", sa.DateTime()),
            sa.Column("teacher_approved_by", sa.Integer(), sa.ForeignKey("users.id")),
            sa.Column("teacher_approved_at", sa.DateTime()),
            sa.Column("parent_confirmed_at", sa.DateTime()),
            sa.Column("verify_token_hash", sa.String(64), unique=True),
            sa.Column("verify_expires_at", sa.DateTime()),
            sa.Column("action_token_hash", sa.String(64), unique=True),
            sa.Column("paused_reason", sa.String(200)),
            sa.Column("unsubscribed_at", sa.DateTime()),
            sa.Column("wrong_person_reported_at", sa.DateTime()),
            sa.Column("delivery_mode", sa.String(16), nullable=False, server_default="monthly"),
            sa.Column("legacy_parent_id", sa.Integer(), sa.ForeignKey("users.id")),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        )
        op.create_index("ix_family_contacts_student_id", "family_contacts", ["student_id"])
        op.create_index("ix_family_contacts_class_id", "family_contacts", ["class_id"])
        op.create_index("ix_family_contacts_email", "family_contacts", ["email"])
        op.create_index("ix_family_contacts_status", "family_contacts", ["status"])

    if "monthly_report_deliveries" not in tables:
        op.create_table(
            "monthly_report_deliveries",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("contact_id", sa.Integer(), sa.ForeignKey("family_contacts.id", ondelete="CASCADE"), nullable=False),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("month_key", sa.String(7), nullable=False),
            sa.Column("recipient_email", sa.String(255), nullable=False),
            sa.Column("status", sa.String(24), nullable=False, server_default="preview_created"),
            sa.Column("subject", sa.String(200), nullable=False, server_default=""),
            sa.Column("body", sa.Text(), nullable=False, server_default=""),
            sa.Column("snapshot_json", sa.Text(), nullable=False, server_default="{}"),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("last_error", sa.Text()),
            sa.Column("preview_path", sa.String(255)),
            sa.Column("sent_at", sa.DateTime()),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("contact_id", "student_id", "month_key", name="uq_monthly_delivery"),
        )
        op.create_index("ix_monthly_report_deliveries_contact_id", "monthly_report_deliveries", ["contact_id"])
        op.create_index("ix_monthly_report_deliveries_student_id", "monthly_report_deliveries", ["student_id"])
        op.create_index("ix_monthly_report_deliveries_month_key", "monthly_report_deliveries", ["month_key"])
        op.create_index("ix_monthly_report_deliveries_status", "monthly_report_deliveries", ["status"])

    if "teacher_monthly_notes" not in tables:
        op.create_table(
            "teacher_monthly_notes",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("class_id", sa.Integer(), sa.ForeignKey("classes.id", ondelete="CASCADE"), nullable=False),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("month_key", sa.String(7), nullable=False),
            sa.Column("teacher_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("note", sa.Text(), nullable=False, server_default=""),
            sa.Column("action_tip", sa.Text(), nullable=False, server_default=""),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("class_id", "student_id", "month_key", name="uq_teacher_monthly_note"),
        )
        op.create_index("ix_teacher_monthly_notes_class_id", "teacher_monthly_notes", ["class_id"])
        op.create_index("ix_teacher_monthly_notes_student_id", "teacher_monthly_notes", ["student_id"])
        op.create_index("ix_teacher_monthly_notes_month_key", "teacher_monthly_notes", ["month_key"])


def downgrade():
    raise RuntimeError("V3 cannot represent V4/V6 family contacts and interactive payloads. Restore snapshot.")
