"""Rename the product-normalization category for Parakh.

Revision ID: 20261218_0002
Revises: 20261218_0001
Create Date: 2026-12-18
"""

from alembic import op


revision = "20261218_0002"
down_revision = "20261218_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("products", "foodlens_category", new_column_name="parakh_category")


def downgrade() -> None:
    op.alter_column("products", "parakh_category", new_column_name="foodlens_category")
