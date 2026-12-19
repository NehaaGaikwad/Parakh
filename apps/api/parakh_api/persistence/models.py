"""SQLAlchemy schema for the Parakh domain baseline.

This module defines persistence only. It intentionally does not expose an API or
perform OCR. PostgreSQL is the production target; the metadata can also be
compiled against SQLite for fast structural tests.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, JSON, String, Text, UniqueConstraint, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.sql import func


JSON_VALUE = JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql")

FIELD_STATES = (
    "observed",
    "extracted",
    "reviewed",
    "corrected",
    "not_declared",
    "not_detected",
    "unknown",
    "not_evaluated",
    "not_applicable",
)
ANALYSIS_KINDS = (
    "label_statement",
    "extraction_candidate",
    "calculation",
    "scientific_reference",
    "regulatory_assessment",
)
SOURCE_KINDS = (
    "label_image",
    "catalogue_provider",
    "manufacturer",
    "user_correction",
    "regulatory_source",
    "scientific_source",
)


class Base(DeclarativeBase):
    pass


class ProductModel(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("length(trim(name)) > 0", name="ck_products_name_not_blank"),
        CheckConstraint(
            "barcode IS NULL OR length(trim(barcode)) > 0",
            name="ck_products_barcode_not_blank",
        ),
        CheckConstraint(
            "fssai_legal_category IS NULL OR fssai_mapping_state IN ('reviewed', 'corrected')",
            name="ck_products_legal_category_reviewed",
        ),
        CheckConstraint(
            "fssai_mapping_state IN ('reviewed', 'corrected', 'unknown', 'not_evaluated')",
            name="ck_products_mapping_state",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(500), nullable=False)
    barcode: Mapped[str | None] = mapped_column(String(64), unique=True)
    brand: Mapped[str | None] = mapped_column(String(300))
    source_category: Mapped[str | None] = mapped_column(String(500))
    parakh_category: Mapped[str | None] = mapped_column(String(500))
    fssai_legal_category: Mapped[str | None] = mapped_column(String(100))
    fssai_mapping_state: Mapped[str] = mapped_column(
        String(32), nullable=False, default="not_evaluated", server_default="not_evaluated"
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class SourceReferenceModel(Base):
    __tablename__ = "source_references"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('label_image', 'catalogue_provider', 'manufacturer', 'user_correction', "
            "'regulatory_source', 'scientific_source')",
            name="ck_source_references_kind",
        ),
        CheckConstraint("length(trim(locator)) > 0", name="ck_source_references_locator_not_blank"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    locator: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str | None] = mapped_column(String(500))
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProductSourceModel(Base):
    __tablename__ = "product_sources"
    __table_args__ = (
        UniqueConstraint("product_id", "source_id", "provider_product_id", name="uq_product_sources_identity"),
        CheckConstraint(
            "conflict_status IN ('reviewed', 'unknown', 'not_evaluated')",
            name="ck_product_sources_conflict_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    product_id: Mapped[UUID] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True)
    source_id: Mapped[UUID] = mapped_column(ForeignKey("source_references.id", ondelete="RESTRICT"), nullable=False)
    provider_product_id: Mapped[str | None] = mapped_column(String(256))
    raw_payload_locator: Mapped[str | None] = mapped_column(Text)
    raw_payload: Mapped[object | None] = mapped_column(JSON_VALUE)
    freshness_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    conflict_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="not_evaluated", server_default="not_evaluated"
    )


class ExtractionRunModel(Base):
    __tablename__ = "extraction_runs"
    __table_args__ = (
        CheckConstraint("status IN ('running', 'succeeded', 'empty', 'failed')", name="ck_extraction_runs_status"),
        CheckConstraint("length(trim(engine)) > 0", name="ck_extraction_runs_engine_not_blank"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    source_id: Mapped[UUID] = mapped_column(ForeignKey("source_references.id", ondelete="RESTRICT"), nullable=False, index=True)
    engine: Mapped[str] = mapped_column(String(100), nullable=False)
    mode: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running", server_default="running")
    result_json: Mapped[object | None] = mapped_column(JSON_VALUE)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FieldRecordModel(Base):
    __tablename__ = "field_records"
    __table_args__ = (
        CheckConstraint("length(trim(field_name)) > 0", name="ck_field_records_name_not_blank"),
        CheckConstraint(
            "state IN ('observed', 'extracted', 'reviewed', 'corrected', 'not_declared', "
            "'not_detected', 'unknown', 'not_evaluated', 'not_applicable')",
            name="ck_field_records_state",
        ),
        CheckConstraint(
            "analysis_kind IN ('label_statement', 'extraction_candidate', 'calculation', "
            "'scientific_reference', 'regulatory_assessment')",
            name="ck_field_records_analysis_kind",
        ),
        CheckConstraint("confidence IS NULL OR (confidence >= 0 AND confidence <= 1)", name="ck_field_records_confidence"),
        CheckConstraint(
            "state != 'extracted' OR (extraction_run_id IS NOT NULL AND analysis_kind = 'extraction_candidate')",
            name="ck_field_records_extracted_context",
        ),
        CheckConstraint(
            "state NOT IN ('reviewed', 'corrected') OR reviewer_id IS NOT NULL",
            name="ck_field_records_reviewed_by",
        ),
        CheckConstraint(
            "state != 'corrected' OR replaces_field_id IS NOT NULL",
            name="ck_field_records_correction_history",
        ),
        CheckConstraint(
            "state NOT IN ('not_declared', 'not_detected', 'unknown', 'not_evaluated', 'not_applicable') "
            "OR value_json IS NULL",
            name="ck_field_records_empty_unknowns",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    product_id: Mapped[UUID | None] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), index=True)
    source_id: Mapped[UUID] = mapped_column(ForeignKey("source_references.id", ondelete="RESTRICT"), nullable=False)
    field_name: Mapped[str] = mapped_column(String(150), nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    analysis_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    value_json: Mapped[object | None] = mapped_column(JSON_VALUE)
    source_region: Mapped[object | None] = mapped_column(JSON_VALUE)
    extraction_run_id: Mapped[UUID | None] = mapped_column(ForeignKey("extraction_runs.id", ondelete="RESTRICT"), index=True)
    confidence: Mapped[float | None] = mapped_column()
    reviewer_id: Mapped[str | None] = mapped_column(String(256))
    replaces_field_id: Mapped[UUID | None] = mapped_column(ForeignKey("field_records.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class ReviewEventModel(Base):
    __tablename__ = "review_events"
    __table_args__ = (CheckConstraint("event_type IN ('reviewed', 'corrected')", name="ck_review_events_type"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    idempotency_key: Mapped[str | None] = mapped_column(String(64), unique=True)
    extraction_run_id: Mapped[UUID] = mapped_column(ForeignKey("extraction_runs.id", ondelete="RESTRICT"), nullable=False, index=True)
    original_field_id: Mapped[UUID] = mapped_column(ForeignKey("field_records.id", ondelete="RESTRICT"), nullable=False, index=True)
    resulting_field_id: Mapped[UUID] = mapped_column(ForeignKey("field_records.id", ondelete="RESTRICT"), nullable=False, index=True)
    reviewer_id: Mapped[str] = mapped_column(String(256), nullable=False)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    original_value_json: Mapped[object | None] = mapped_column(JSON_VALUE)
    corrected_value_json: Mapped[object | None] = mapped_column(JSON_VALUE)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class FieldConflictModel(Base):
    __tablename__ = "field_conflicts"
    __table_args__ = (
        CheckConstraint("status IN ('not_evaluated', 'no_conflict_detected', 'conflict_detected', 'reviewed', 'resolved')", name="ck_field_conflicts_status"),
        UniqueConstraint("left_field_id", "right_field_id", name="uq_field_conflicts_pair"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    left_field_id: Mapped[UUID] = mapped_column(ForeignKey("field_records.id", ondelete="RESTRICT"), nullable=False, index=True)
    right_field_id: Mapped[UUID] = mapped_column(ForeignKey("field_records.id", ondelete="RESTRICT"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="not_evaluated", server_default="not_evaluated")
    resolution_note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
