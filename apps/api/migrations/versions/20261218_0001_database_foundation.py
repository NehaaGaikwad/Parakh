"""Create the Day 3 database foundation.

Revision ID: 20261218_0001
Revises:
Create Date: 2026-12-18
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "20261218_0001"
down_revision = None
branch_labels = None
depends_on = None


json_value = sa.JSON(none_as_null=True).with_variant(postgresql.JSONB(none_as_null=True), "postgresql")


def upgrade() -> None:
    op.create_table(
        "products",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=500), nullable=False),
        sa.Column("barcode", sa.String(length=64), nullable=True),
        sa.Column("brand", sa.String(length=300), nullable=True),
        sa.Column("source_category", sa.String(length=500), nullable=True),
        sa.Column("foodlens_category", sa.String(length=500), nullable=True),
        sa.Column("fssai_legal_category", sa.String(length=100), nullable=True),
        sa.Column("fssai_mapping_state", sa.String(length=32), server_default="not_evaluated", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_products_name_not_blank"),
        sa.CheckConstraint("barcode IS NULL OR length(trim(barcode)) > 0", name="ck_products_barcode_not_blank"),
        sa.CheckConstraint(
            "fssai_legal_category IS NULL OR fssai_mapping_state IN ('reviewed', 'corrected')",
            name="ck_products_legal_category_reviewed",
        ),
        sa.CheckConstraint(
            "fssai_mapping_state IN ('reviewed', 'corrected', 'unknown', 'not_evaluated')",
            name="ck_products_mapping_state",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("barcode"),
    )
    op.create_table(
        "source_references",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("locator", sa.Text(), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "kind IN ('label_image', 'catalogue_provider', 'manufacturer', 'user_correction', "
            "'regulatory_source', 'scientific_source')",
            name="ck_source_references_kind",
        ),
        sa.CheckConstraint("length(trim(locator)) > 0", name="ck_source_references_locator_not_blank"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "product_sources",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("provider_product_id", sa.String(length=256), nullable=True),
        sa.Column("raw_payload_locator", sa.Text(), nullable=True),
        sa.Column("raw_payload", json_value, nullable=True),
        sa.Column("freshness_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("conflict_status", sa.String(length=32), server_default="not_evaluated", nullable=False),
        sa.CheckConstraint(
            "conflict_status IN ('reviewed', 'unknown', 'not_evaluated')",
            name="ck_product_sources_conflict_status",
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["source_id"], ["source_references.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("product_id", "source_id", "provider_product_id", name="uq_product_sources_identity"),
    )
    op.create_index("ix_product_sources_product_id", "product_sources", ["product_id"])
    op.create_table(
        "field_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=True),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("field_name", sa.String(length=150), nullable=False),
        sa.Column("state", sa.String(length=32), nullable=False),
        sa.Column("analysis_kind", sa.String(length=32), nullable=False),
        sa.Column("value_json", json_value, nullable=True),
        sa.Column("source_region", json_value, nullable=True),
        sa.Column("extraction_run_id", sa.Uuid(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("reviewer_id", sa.String(length=256), nullable=True),
        sa.Column("replaces_field_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("length(trim(field_name)) > 0", name="ck_field_records_name_not_blank"),
        sa.CheckConstraint(
            "state IN ('observed', 'extracted', 'reviewed', 'corrected', 'not_declared', "
            "'not_detected', 'unknown', 'not_evaluated', 'not_applicable')",
            name="ck_field_records_state",
        ),
        sa.CheckConstraint(
            "analysis_kind IN ('label_statement', 'extraction_candidate', 'calculation', "
            "'scientific_reference', 'regulatory_assessment')",
            name="ck_field_records_analysis_kind",
        ),
        sa.CheckConstraint("confidence IS NULL OR (confidence >= 0 AND confidence <= 1)", name="ck_field_records_confidence"),
        sa.CheckConstraint(
            "state != 'extracted' OR (extraction_run_id IS NOT NULL AND analysis_kind = 'extraction_candidate')",
            name="ck_field_records_extracted_context",
        ),
        sa.CheckConstraint(
            "state NOT IN ('reviewed', 'corrected') OR reviewer_id IS NOT NULL",
            name="ck_field_records_reviewed_by",
        ),
        sa.CheckConstraint(
            "state != 'corrected' OR replaces_field_id IS NOT NULL",
            name="ck_field_records_correction_history",
        ),
        sa.CheckConstraint(
            "state NOT IN ('not_declared', 'not_detected', 'unknown', 'not_evaluated', 'not_applicable') "
            "OR value_json IS NULL",
            name="ck_field_records_empty_unknowns",
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["replaces_field_id"], ["field_records.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["source_id"], ["source_references.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_field_records_product_id", "field_records", ["product_id"])


def downgrade() -> None:
    op.drop_index("ix_field_records_product_id", table_name="field_records")
    op.drop_table("field_records")
    op.drop_index("ix_product_sources_product_id", table_name="product_sources")
    op.drop_table("product_sources")
    op.drop_table("source_references")
    op.drop_table("products")
