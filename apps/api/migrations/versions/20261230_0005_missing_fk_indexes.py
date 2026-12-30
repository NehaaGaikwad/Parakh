"""Add the two foreign-key indexes the ORM declares but earlier migrations omitted.

Revision ID: 20261230_0005
Revises: 20261219_0004
"""

from __future__ import annotations

from alembic import op

revision = "20261230_0005"
down_revision = "20261219_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_field_records_extraction_run_id", "field_records", ["extraction_run_id"])
    op.create_index("ix_review_events_resulting_field_id", "review_events", ["resulting_field_id"])


def downgrade() -> None:
    op.drop_index("ix_review_events_resulting_field_id", table_name="review_events")
    op.drop_index("ix_field_records_extraction_run_id", table_name="field_records")
