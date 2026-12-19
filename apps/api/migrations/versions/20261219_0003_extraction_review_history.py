"""Add immutable extraction runs and review-event history.

Revision ID: 20261219_0003
Revises: 20261218_0002
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261219_0003"
down_revision = "20261218_0002"
branch_labels = None
depends_on = None

json_value = sa.JSON(none_as_null=True).with_variant(postgresql.JSONB(none_as_null=True), "postgresql")


def upgrade() -> None:
    op.create_table(
        "extraction_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("engine", sa.String(length=100), nullable=False),
        sa.Column("mode", sa.String(length=50), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="running", nullable=False),
        sa.Column("result_json", json_value, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('running', 'succeeded', 'empty', 'failed')", name="ck_extraction_runs_status"),
        sa.CheckConstraint("length(trim(engine)) > 0", name="ck_extraction_runs_engine_not_blank"),
        sa.ForeignKeyConstraint(["source_id"], ["source_references.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_extraction_runs_source_id", "extraction_runs", ["source_id"])
    op.create_foreign_key("fk_field_records_extraction_run", "field_records", "extraction_runs", ["extraction_run_id"], ["id"], ondelete="RESTRICT")
    op.create_table(
        "review_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("extraction_run_id", sa.Uuid(), nullable=False),
        sa.Column("original_field_id", sa.Uuid(), nullable=False),
        sa.Column("resulting_field_id", sa.Uuid(), nullable=False),
        sa.Column("reviewer_id", sa.String(length=256), nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("original_value_json", json_value, nullable=True),
        sa.Column("corrected_value_json", json_value, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("event_type IN ('reviewed', 'corrected')", name="ck_review_events_type"),
        sa.ForeignKeyConstraint(["extraction_run_id"], ["extraction_runs.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["original_field_id"], ["field_records.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["resulting_field_id"], ["field_records.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_review_events_extraction_run_id", "review_events", ["extraction_run_id"])
    op.create_index("ix_review_events_original_field_id", "review_events", ["original_field_id"])
    op.create_table(
        "field_conflicts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("left_field_id", sa.Uuid(), nullable=False),
        sa.Column("right_field_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="not_evaluated", nullable=False),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('not_evaluated', 'no_conflict_detected', 'conflict_detected', 'reviewed', 'resolved')", name="ck_field_conflicts_status"),
        sa.ForeignKeyConstraint(["left_field_id"], ["field_records.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["right_field_id"], ["field_records.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("left_field_id", "right_field_id", name="uq_field_conflicts_pair"),
    )
    op.create_index("ix_field_conflicts_left_field_id", "field_conflicts", ["left_field_id"])
    op.create_index("ix_field_conflicts_right_field_id", "field_conflicts", ["right_field_id"])


def downgrade() -> None:
    op.drop_index("ix_field_conflicts_right_field_id", table_name="field_conflicts")
    op.drop_index("ix_field_conflicts_left_field_id", table_name="field_conflicts")
    op.drop_table("field_conflicts")
    op.drop_index("ix_review_events_original_field_id", table_name="review_events")
    op.drop_index("ix_review_events_extraction_run_id", table_name="review_events")
    op.drop_table("review_events")
    op.drop_constraint("fk_field_records_extraction_run", "field_records", type_="foreignkey")
    op.drop_index("ix_extraction_runs_source_id", table_name="extraction_runs")
    op.drop_table("extraction_runs")
