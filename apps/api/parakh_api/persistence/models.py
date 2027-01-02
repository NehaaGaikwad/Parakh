"""SQLAlchemy schema for the Parakh domain baseline.

This module defines persistence only. It intentionally does not expose an API or
perform OCR. PostgreSQL is the production target; the metadata can also be
compiled against SQLite for fast structural tests.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, JSON, LargeBinary, String, Text, UniqueConstraint, Uuid, true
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


OBJECT_KINDS = ("original", "derived", "temp")
OBJECT_STATUSES = ("active", "deleted")
IMAGE_PANELS = ("nutrition", "ingredients", "allergens", "front", "other")
MARK_KINDS = ("saved", "history")
DELETION_STATUSES = ("pending", "in_progress", "completed", "failed")
USER_ROLES = ("user", "reviewer", "admin")
PRIVILEGED_ROLES = ("reviewer", "admin")


class Base(DeclarativeBase):
    pass


class UserModel(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'reviewer', 'admin')", name="ck_users_role"),
        CheckConstraint("email = lower(email) AND length(trim(email)) > 3", name="ck_users_email_normalised"),
        CheckConstraint("failed_login_count >= 0", name="ck_users_failed_logins"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    email: Mapped[str] = mapped_column(String(254), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="user", server_default="user")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=true())
    failed_login_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuthSessionModel(Base):
    """Server-side session. Only the SHA-256 of the cookie token is stored."""

    __tablename__ = "auth_sessions"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    csrf_token: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user_agent: Mapped[str | None] = mapped_column(String(300))


class AuditEventModel(Base):
    """Append-only record of security-relevant and privileged actions. Never stores secrets."""

    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_audit_events_type_created", "event_type", "created_at"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    actor_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    target_type: Mapped[str | None] = mapped_column(String(64))
    target_id: Mapped[str | None] = mapped_column(String(64))
    detail: Mapped[object | None] = mapped_column(JSON_VALUE)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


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
    # Set for private, user-supplied sources (label images, corrections); NULL for shared reference sources.
    owner_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)


class ScanModel(Base):
    """A user's label-scan session: one or more label images, plus the extraction runs made from them."""

    __tablename__ = "scans"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    owner_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    barcode: Mapped[str | None] = mapped_column(String(64))
    product_id: Mapped[UUID | None] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class StoredObjectModel(Base):
    """Metadata for a file in private object storage. The bytes live in the store; only the key lives here.

    Rows are tombstoned (status='deleted', key kept for audit but file removed) when an image is deleted
    for retention or by request, so scan provenance survives while the pixels do not.
    """

    __tablename__ = "stored_objects"
    __table_args__ = (
        CheckConstraint("kind IN ('original', 'derived', 'temp')", name="ck_stored_objects_kind"),
        CheckConstraint("status IN ('active', 'deleted')", name="ck_stored_objects_status"),
        CheckConstraint("panel IS NULL OR panel IN ('nutrition', 'ingredients', 'allergens', 'front', 'other')", name="ck_stored_objects_panel"),
        CheckConstraint("size_bytes >= 0", name="ck_stored_objects_size"),
        CheckConstraint("status != 'deleted' OR deleted_at IS NOT NULL", name="ck_stored_objects_deleted_at"),
        Index("ix_stored_objects_status_created", "status", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    owner_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    scan_id: Mapped[UUID | None] = mapped_column(ForeignKey("scans.id", ondelete="RESTRICT"), index=True)
    parent_object_id: Mapped[UUID | None] = mapped_column(ForeignKey("stored_objects.id", ondelete="RESTRICT"), index=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    panel: Mapped[str | None] = mapped_column(String(24))
    storage_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    content_type: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    # Processing history: what the upload went through before storage (no user text, no secrets).
    processing: Mapped[object | None] = mapped_column(JSON_VALUE)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active", server_default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deletion_reason: Mapped[str | None] = mapped_column(String(32))


class UserProductMarkModel(Base):
    """Server-side replacement for the browser's saved-products and scan-history lists."""

    __tablename__ = "user_product_marks"
    __table_args__ = (
        UniqueConstraint("user_id", "kind", "barcode", name="uq_user_product_marks_identity"),
        CheckConstraint("kind IN ('saved', 'history')", name="ck_user_product_marks_kind"),
        CheckConstraint("length(trim(barcode)) > 0", name="ck_user_product_marks_barcode"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    barcode: Mapped[str] = mapped_column(String(64), nullable=False)
    # What the user saw, with the provider's own provenance; catalogue data stays unverified.
    snapshot: Mapped[object | None] = mapped_column(JSON_VALUE)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())


class AccountDeletionModel(Base):
    """Progress record for an account-deletion request.

    `user_id` is deliberately NOT a foreign key and is cleared on completion, so a finished record
    cannot be linked back to a person. The random `id` is the only handle the requester keeps.
    """

    __tablename__ = "account_deletions"
    __table_args__ = (CheckConstraint("status IN ('pending', 'in_progress', 'completed', 'failed')", name="ck_account_deletions_status"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending", server_default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    steps: Mapped[object | None] = mapped_column(JSON_VALUE)
    last_error: Mapped[str | None] = mapped_column(String(300))
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    backup_purge_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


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
    # NULL only for rows created before authentication existed; those are visible to reviewers/admins only.
    owner_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    scan_id: Mapped[UUID | None] = mapped_column(ForeignKey("scans.id", ondelete="RESTRICT"), index=True)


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
    reviewer_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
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
    reviewer_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    # Role held when the review was made, so a later promotion cannot retroactively upgrade old reviews.
    reviewer_role: Mapped[str | None] = mapped_column(String(16))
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


# --- Diet plan (every table is deleted with its user) ------------------------

_OWNER = "users.id"


class DietProfileModel(Base):
    __tablename__ = "diet_profiles"

    user_id: Mapped[UUID] = mapped_column(ForeignKey(_OWNER, ondelete="CASCADE"), primary_key=True)
    data: Mapped[object] = mapped_column(JSON_VALUE, nullable=False)
    consent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class DietMealModel(Base):
    __tablename__ = "diet_meals"
    __table_args__ = (
        UniqueConstraint("user_id", "day", "slot", name="uq_diet_meals_user_day_slot"),
        CheckConstraint("status IN ('planned', 'completed', 'skipped')", name="ck_diet_meals_status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey(_OWNER, ondelete="CASCADE"), nullable=False, index=True)
    day: Mapped[str] = mapped_column(String(10), nullable=False)  # local date, YYYY-MM-DD
    slot: Mapped[str] = mapped_column(String(32), nullable=False)
    time: Mapped[str] = mapped_column(String(5), nullable=False)  # local HH:MM
    title: Mapped[str | None] = mapped_column(String(200))  # set for a meal the user wrote themselves
    items: Mapped[object] = mapped_column(JSON_VALUE, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="planned")
    substituted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class DietReminderSettingsModel(Base):
    __tablename__ = "diet_reminder_settings"

    user_id: Mapped[UUID] = mapped_column(ForeignKey(_OWNER, ondelete="CASCADE"), primary_key=True)
    data: Mapped[object] = mapped_column(JSON_VALUE, nullable=False)


class DietReminderModel(Base):
    __tablename__ = "diet_reminders"
    __table_args__ = (
        UniqueConstraint("user_id", "key", name="uq_diet_reminders_user_key"),
        CheckConstraint("status IN ('pending', 'sent', 'dismissed', 'missed', 'quiet')", name="ck_diet_reminders_status"),
        Index("ix_diet_reminders_status_due", "status", "due_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey(_OWNER, ondelete="CASCADE"), nullable=False, index=True)
    key: Mapped[str] = mapped_column(String(80), nullable=False)  # makes creation idempotent
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(String(400), nullable=False)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    snoozed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class PushSubscriptionModel(Base):
    __tablename__ = "push_subscriptions"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey(_OWNER, ondelete="CASCADE"), nullable=False, index=True)
    endpoint: Mapped[str] = mapped_column(String(1000), nullable=False, unique=True)
    p256dh: Mapped[str] = mapped_column(String(200), nullable=False)
    auth: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class DietEventModel(Base):
    __tablename__ = "diet_events"
    __table_args__ = (Index("ix_diet_events_user_created", "user_id", "created_at"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey(_OWNER, ondelete="CASCADE"), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class DietTemplateModel(Base):
    """A plan written or reviewed by a named professional. None are shipped; each needs real verification."""

    __tablename__ = "diet_templates"
    __table_args__ = (CheckConstraint("review_status IN ('unverified', 'verified', 'withdrawn')", name="ck_diet_templates_review"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    professional_name: Mapped[str] = mapped_column(String(200), nullable=False)
    qualifications: Mapped[str] = mapped_column(String(300), nullable=False)
    registration: Mapped[str | None] = mapped_column(String(200))
    expertise: Mapped[str] = mapped_column(String(200), nullable=False)
    organisation: Mapped[str | None] = mapped_column(String(300))
    source: Mapped[str] = mapped_column(String(500), nullable=False)
    reuse_permission: Mapped[str] = mapped_column(String(300), nullable=False)
    reviewed_on: Mapped[str | None] = mapped_column(String(10))
    updated_on: Mapped[str] = mapped_column(String(10), nullable=False)
    review_status: Mapped[str] = mapped_column(String(16), nullable=False, default="unverified")


class FileBlobModel(Base):
    """A private file held in the database (the "database" storage driver)."""

    __tablename__ = "file_blobs"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
