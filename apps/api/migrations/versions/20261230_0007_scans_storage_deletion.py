"""Server-side scans, private object metadata, saved/history lists and account deletion records.

Revision ID: 20261230_0007
Revises: 20261230_0006

Purely additive: new tables plus one nullable column on extraction_runs, so existing
rows and the existing API keep working. Downgrade drops only what this revision added.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261230_0007"
down_revision = "20261230_0006"
branch_labels = None
depends_on = None

JSON_VALUE = sa.JSON(none_as_null=True).with_variant(postgresql.JSONB(none_as_null=True), "postgresql")


def upgrade() -> None:
    op.create_table(
        "scans",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("barcode", sa.String(64)),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("products.id", ondelete="RESTRICT")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_scans_owner_user_id", "scans", ["owner_user_id"])
    op.create_index("ix_scans_product_id", "scans", ["product_id"])

    op.create_table(
        "stored_objects",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("scan_id", sa.Uuid(), sa.ForeignKey("scans.id", ondelete="RESTRICT")),
        sa.Column("parent_object_id", sa.Uuid(), sa.ForeignKey("stored_objects.id", ondelete="RESTRICT")),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("panel", sa.String(24)),
        sa.Column("storage_key", sa.String(64), nullable=False),
        sa.Column("content_type", sa.String(64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("width", sa.Integer()),
        sa.Column("height", sa.Integer()),
        sa.Column("processing", JSON_VALUE),
        sa.Column("status", sa.String(16), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.Column("deletion_reason", sa.String(32)),
        sa.UniqueConstraint("storage_key", name="uq_stored_objects_storage_key"),
        sa.CheckConstraint("kind IN ('original', 'derived', 'temp')", name="ck_stored_objects_kind"),
        sa.CheckConstraint("status IN ('active', 'deleted')", name="ck_stored_objects_status"),
        sa.CheckConstraint("panel IS NULL OR panel IN ('nutrition', 'ingredients', 'allergens', 'front', 'other')", name="ck_stored_objects_panel"),
        sa.CheckConstraint("size_bytes >= 0", name="ck_stored_objects_size"),
        sa.CheckConstraint("status != 'deleted' OR deleted_at IS NOT NULL", name="ck_stored_objects_deleted_at"),
    )
    op.create_index("ix_stored_objects_owner_user_id", "stored_objects", ["owner_user_id"])
    op.create_index("ix_stored_objects_scan_id", "stored_objects", ["scan_id"])
    op.create_index("ix_stored_objects_parent_object_id", "stored_objects", ["parent_object_id"])
    op.create_index("ix_stored_objects_status_created", "stored_objects", ["status", "created_at"])

    op.create_table(
        "user_product_marks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("barcode", sa.String(64), nullable=False),
        sa.Column("snapshot", JSON_VALUE),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "kind", "barcode", name="uq_user_product_marks_identity"),
        sa.CheckConstraint("kind IN ('saved', 'history')", name="ck_user_product_marks_kind"),
        sa.CheckConstraint("length(trim(barcode)) > 0", name="ck_user_product_marks_barcode"),
    )
    op.create_index("ix_user_product_marks_user_id", "user_product_marks", ["user_id"])

    op.create_table(
        "account_deletions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid()),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("steps", JSON_VALUE),
        sa.Column("last_error", sa.String(300)),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("backup_purge_due_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status IN ('pending', 'in_progress', 'completed', 'failed')", name="ck_account_deletions_status"),
    )
    op.create_index("ix_account_deletions_user_id", "account_deletions", ["user_id"])

    op.add_column("extraction_runs", sa.Column("scan_id", sa.Uuid(), sa.ForeignKey("scans.id", ondelete="RESTRICT")))
    op.create_index("ix_extraction_runs_scan_id", "extraction_runs", ["scan_id"])


def downgrade() -> None:
    op.drop_index("ix_extraction_runs_scan_id", table_name="extraction_runs")
    op.drop_column("extraction_runs", "scan_id")
    op.drop_index("ix_account_deletions_user_id", table_name="account_deletions")
    op.drop_table("account_deletions")
    op.drop_index("ix_user_product_marks_user_id", table_name="user_product_marks")
    op.drop_table("user_product_marks")
    for name in ("ix_stored_objects_status_created", "ix_stored_objects_parent_object_id", "ix_stored_objects_scan_id", "ix_stored_objects_owner_user_id"):
        op.drop_index(name, table_name="stored_objects")
    op.drop_table("stored_objects")
    op.drop_index("ix_scans_product_id", table_name="scans")
    op.drop_index("ix_scans_owner_user_id", table_name="scans")
    op.drop_table("scans")
