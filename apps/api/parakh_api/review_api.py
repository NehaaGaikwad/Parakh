"""Persisted extraction, correction, audit-history, and conflict HTTP resources."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from .errors import ApiError
from .persistence.database import database_session
from .persistence.models import ExtractionRunModel, FieldConflictModel, FieldRecordModel, ProductModel, ReviewEventModel, SourceReferenceModel
from .persistence.reviews import ReviewRepository

router = APIRouter(prefix="/extraction-runs", tags=["review"])
LOCAL_REVIEWER_ID = "local-development-reviewer"


class SourceInput(BaseModel):
    kind: Literal["label_image", "catalogue_provider", "manufacturer", "user_correction", "regulatory_source", "scientific_source"]
    locator: str = Field(min_length=1, max_length=4000)
    title: str | None = Field(default=None, max_length=500)


class CandidateInput(BaseModel):
    field_name: str = Field(min_length=1, max_length=150)
    value: Any | None = None
    source_region: dict[str, Any] | list[Any] | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)


class ExtractionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: UUID | None = None
    source: SourceInput | None = None
    product_id: UUID | None = None
    engine: str = Field(min_length=1, max_length=100)
    mode: str = Field(min_length=1, max_length=50)
    status: Literal["succeeded", "empty", "failed"]
    result: Any | None = None
    candidates: list[CandidateInput] = Field(default_factory=list, max_length=200)

    @model_validator(mode="after")
    def source_is_unambiguous(self) -> "ExtractionCreate":
        if (self.source_id is None) == (self.source is None):
            raise ValueError("Provide exactly one of source_id or source.")
        if self.status != "succeeded" and self.candidates:
            raise ValueError("Only successful extraction runs may contain candidates.")
        return self


class ReviewSubmit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    original_field_id: UUID
    value: Any | None = None


def source_payload(source: SourceReferenceModel) -> dict[str, Any]:
    return {"id": str(source.id), "kind": source.kind, "locator": source.locator, "title": source.title, "retrieved_at": source.retrieved_at.isoformat()}


def field_payload(field: FieldRecordModel) -> dict[str, Any]:
    return {
        "id": str(field.id), "field_name": field.field_name, "state": field.state,
        "analysis_kind": field.analysis_kind, "value": field.value_json,
        "source_region": field.source_region, "confidence": field.confidence,
        "reviewer_id": field.reviewer_id, "replaces_field_id": str(field.replaces_field_id) if field.replaces_field_id else None,
        "created_at": field.created_at.isoformat() if field.created_at else None,
    }


def run_payload(session: Session, run: ExtractionRunModel) -> dict[str, Any]:
    source = session.get(SourceReferenceModel, run.source_id)
    candidates = session.scalars(select(FieldRecordModel).where(FieldRecordModel.extraction_run_id == run.id).order_by(FieldRecordModel.created_at, FieldRecordModel.id)).all()
    return {
        "id": str(run.id), "source": source_payload(source) if source else None, "engine": run.engine, "mode": run.mode,
        "status": run.status, "result": run.result_json, "created_at": run.created_at.isoformat() if run.created_at else None,
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
        "candidates": [field_payload(field) for field in candidates if field.state == "extracted"],
    }


def require_run(session: Session, run_id: UUID) -> ExtractionRunModel:
    run = session.get(ExtractionRunModel, run_id)
    if run is None:
        raise ApiError(status_code=404, code="extraction_not_found", message="The extraction run was not found.")
    return run


@router.post("", status_code=status.HTTP_201_CREATED)
def create_extraction(payload: ExtractionCreate, session: Session = Depends(database_session)) -> dict[str, Any]:
    try:
        if payload.source_id:
            source = session.get(SourceReferenceModel, payload.source_id)
            if source is None:
                raise ApiError(status_code=404, code="source_not_found", message="The source reference was not found.")
        else:
            assert payload.source is not None
            source = SourceReferenceModel(**payload.source.model_dump(), retrieved_at=datetime.now(UTC))
            session.add(source)
            session.flush()
        if payload.product_id and session.get(ProductModel, payload.product_id) is None:
            raise ApiError(status_code=404, code="product_not_found", message="The product was not found.")
        repository = ReviewRepository(session)
        run = repository.record_extraction(source_id=source.id, engine=payload.engine.strip(), mode=payload.mode.strip(), result=payload.result, status=payload.status)
        for candidate in payload.candidates:
            session.add(FieldRecordModel(product_id=payload.product_id, source_id=source.id, field_name=candidate.field_name.strip(), state="extracted", analysis_kind="extraction_candidate", value_json=candidate.value, source_region=candidate.source_region, extraction_run_id=run.id, confidence=candidate.confidence))
        session.commit()
        return run_payload(session, run)
    except ApiError:
        session.rollback()
        raise
    except (IntegrityError, ValueError):
        session.rollback()
        raise ApiError(status_code=422, code="invalid_extraction", message="The extraction data could not be persisted.") from None


@router.get("/{run_id}")
def get_extraction(run_id: UUID, session: Session = Depends(database_session)) -> dict[str, Any]:
    return run_payload(session, require_run(session, run_id))


@router.post("/{run_id}/reviews", status_code=status.HTTP_201_CREATED)
def submit_review(run_id: UUID, payload: ReviewSubmit, request: Request, session: Session = Depends(database_session)) -> dict[str, Any]:
    run = require_run(session, run_id)
    original = session.get(FieldRecordModel, payload.original_field_id)
    if original is None or original.extraction_run_id != run.id:
        raise ApiError(status_code=422, code="invalid_review", message="The reviewed field is not an original candidate for this extraction run.")
    duplicate = session.scalar(select(ReviewEventModel).where(ReviewEventModel.original_field_id == original.id, ReviewEventModel.corrected_value_json == payload.value))
    if duplicate is not None:
        raise ApiError(status_code=409, code="duplicate_review", message="This confirmation or correction has already been submitted.")
    try:
        # Authentication is not implemented. The API deliberately ignores client-provided identities.
        reviewer_id = LOCAL_REVIEWER_ID
        result = ReviewRepository(session).confirm_field(original=original, value=payload.value, reviewer_id=reviewer_id)
        session.commit()
        event = session.scalar(select(ReviewEventModel).where(ReviewEventModel.resulting_field_id == result.id))
        return {"field": field_payload(result), "event": {"id": str(event.id), "event_type": event.event_type, "reviewer_id": event.reviewer_id, "original_value": event.original_value_json, "reviewed_value": event.corrected_value_json, "created_at": event.created_at.isoformat() if event.created_at else None}}
    except IntegrityError:
        session.rollback()
        raise ApiError(status_code=422, code="invalid_review", message="The review could not be persisted.") from None


@router.get("/{run_id}/reviews")
def get_review_history(run_id: UUID, session: Session = Depends(database_session)) -> dict[str, Any]:
    require_run(session, run_id)
    events = session.scalars(select(ReviewEventModel).where(ReviewEventModel.extraction_run_id == run_id).order_by(ReviewEventModel.created_at, ReviewEventModel.id)).all()
    return {"extraction_run_id": str(run_id), "events": [{"id": str(event.id), "event_type": event.event_type, "reviewer_id": event.reviewer_id, "original_field_id": str(event.original_field_id), "resulting_field_id": str(event.resulting_field_id), "original_value": event.original_value_json, "reviewed_value": event.corrected_value_json, "created_at": event.created_at.isoformat() if event.created_at else None} for event in events]}


@router.get("/{run_id}/conflicts")
def get_conflicts(run_id: UUID, session: Session = Depends(database_session)) -> dict[str, Any]:
    require_run(session, run_id)
    left = aliased(FieldRecordModel)
    right = aliased(FieldRecordModel)
    conflicts = session.execute(select(FieldConflictModel, left, right).join(left, FieldConflictModel.left_field_id == left.id).join(right, FieldConflictModel.right_field_id == right.id).where(or_(left.extraction_run_id == run_id, right.extraction_run_id == run_id))).all()
    return {"extraction_run_id": str(run_id), "conflicts": [{"id": str(conflict.id), "status": conflict.status, "resolution_note": conflict.resolution_note, "created_at": conflict.created_at.isoformat() if conflict.created_at else None, "reviewed_at": conflict.reviewed_at.isoformat() if conflict.reviewed_at else None, "left": {"field": field_payload(left_field), "source": source_payload(session.get(SourceReferenceModel, left_field.source_id))}, "right": {"field": field_payload(right_field), "source": source_payload(session.get(SourceReferenceModel, right_field.source_id))}} for conflict, left_field, right_field in conflicts]}
