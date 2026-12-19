"""Add idempotency protection for persisted review submissions.

Revision ID: 20261219_0004
Revises: 20261219_0003
"""

from alembic import op
import sqlalchemy as sa

revision = "20261219_0004"
down_revision = "20261219_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("review_events", sa.Column("idempotency_key", sa.String(length=64), nullable=True))
    op.create_unique_constraint("uq_review_events_idempotency_key", "review_events", ["idempotency_key"])


def downgrade() -> None:
    op.drop_constraint("uq_review_events_idempotency_key", "review_events", type_="unique")
    op.drop_column("review_events", "idempotency_key")
