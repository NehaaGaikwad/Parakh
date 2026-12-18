"""Core language and invariants.

These types intentionally have no database, HTTP, or OCR dependency. Day 3 will
map them to persistence; Day 4 will expose them through the API.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4


class FieldState(StrEnum):
    """Evidence/review state of one displayed field, never a truth guarantee."""

    OBSERVED = "observed"
    EXTRACTED = "extracted"
    REVIEWED = "reviewed"
    CORRECTED = "corrected"
    NOT_DECLARED = "not_declared"
    NOT_DETECTED = "not_detected"
    UNKNOWN = "unknown"
    NOT_EVALUATED = "not_evaluated"
    NOT_APPLICABLE = "not_applicable"


class SourceKind(StrEnum):
    LABEL_IMAGE = "label_image"
    CATALOGUE_PROVIDER = "catalogue_provider"
    MANUFACTURER = "manufacturer"
    USER_CORRECTION = "user_correction"
    REGULATORY_SOURCE = "regulatory_source"
    SCIENTIFIC_SOURCE = "scientific_source"


class AnalysisKind(StrEnum):
    LABEL_STATEMENT = "label_statement"
    EXTRACTION_CANDIDATE = "extraction_candidate"
    CALCULATION = "calculation"
    SCIENTIFIC_REFERENCE = "scientific_reference"
    REGULATORY_ASSESSMENT = "regulatory_assessment"


@dataclass(frozen=True, slots=True)
class SourceReference:
    """A stable pointer to where a fact or assessment came from."""

    kind: SourceKind
    locator: str
    retrieved_at: datetime
    title: str | None = None
    published_at: datetime | None = None
    source_id: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        if not self.locator.strip():
            raise ValueError("A source locator is required for every source reference.")


@dataclass(frozen=True, slots=True)
class CategorySet:
    """Category vocabularies are separate and must never be substituted."""

    source_category: str | None = None
    parakh_category: str | None = None
    fssai_legal_category: str | None = None
    fssai_mapping_state: FieldState = FieldState.NOT_EVALUATED

    def __post_init__(self) -> None:
        allowed_mapping_states = {
            FieldState.REVIEWED,
            FieldState.CORRECTED,
            FieldState.UNKNOWN,
            FieldState.NOT_EVALUATED,
        }
        if self.fssai_mapping_state not in allowed_mapping_states:
            raise ValueError("FSSAI mapping must be reviewed, corrected, unknown, or not evaluated.")
        if self.fssai_legal_category and self.fssai_mapping_state in {
            FieldState.UNKNOWN,
            FieldState.NOT_EVALUATED,
        }:
            raise ValueError("A legal category requires a reviewed or corrected mapping.")


@dataclass(frozen=True, slots=True)
class ProductSource:
    """A source record is additive; conflicting records are preserved, not overwritten."""

    product_id: UUID
    source: SourceReference
    provider_product_id: str | None = None
    raw_payload_locator: str | None = None
    freshness_checked_at: datetime | None = None
    conflict_status: FieldState = FieldState.NOT_EVALUATED
    id: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        if self.conflict_status not in {
            FieldState.REVIEWED,
            FieldState.UNKNOWN,
            FieldState.NOT_EVALUATED,
        }:
            raise ValueError("Source conflict status must be reviewed, unknown, or not evaluated.")


@dataclass(frozen=True, slots=True)
class Product:
    """A product identity without claiming that any catalogue source is ground truth."""

    name: str
    categories: CategorySet = field(default_factory=CategorySet)
    barcode: str | None = None
    brand: str | None = None
    id: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("A product name is required.")
        if self.barcode is not None and not self.barcode.strip():
            raise ValueError("A barcode cannot be blank when supplied.")


@dataclass(frozen=True, slots=True)
class FieldRecord:
    """One fact-shaped value and the evidence needed to present it honestly."""

    field_name: str
    state: FieldState
    analysis_kind: AnalysisKind
    source: SourceReference
    value: Any | None = None
    source_region: tuple[int, int, int, int] | None = None
    extraction_run_id: UUID | None = None
    confidence: float | None = None
    reviewer_id: str | None = None
    replaces_field_id: UUID | None = None
    id: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        if not self.field_name.strip():
            raise ValueError("A field name is required.")
        if self.confidence is not None and not 0 <= self.confidence <= 1:
            raise ValueError("Confidence must be between 0 and 1.")
        if self.state is FieldState.EXTRACTED:
            if self.extraction_run_id is None:
                raise ValueError("Extracted fields require an extraction run.")
            if self.analysis_kind is not AnalysisKind.EXTRACTION_CANDIDATE:
                raise ValueError("Extracted fields must be extraction candidates.")
        if self.state in {FieldState.REVIEWED, FieldState.CORRECTED} and not self.reviewer_id:
            raise ValueError("Reviewed or corrected fields require a reviewer.")
        if self.state is FieldState.CORRECTED and self.replaces_field_id is None:
            raise ValueError("Corrected fields must retain the field they replace.")
        if self.state in {
            FieldState.NOT_DECLARED,
            FieldState.NOT_DETECTED,
            FieldState.UNKNOWN,
            FieldState.NOT_EVALUATED,
            FieldState.NOT_APPLICABLE,
        } and self.value is not None:
            raise ValueError("Absence and uncertainty states cannot carry an invented value.")
