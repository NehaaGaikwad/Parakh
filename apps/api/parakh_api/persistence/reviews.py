"""Transactional persistence for immutable extraction candidates and review events."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from .models import ExtractionRunModel, FieldConflictModel, FieldRecordModel, ReviewEventModel


class ReviewRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def record_extraction(self, *, source_id: UUID, engine: str, mode: str, result: object, status: str) -> ExtractionRunModel:
        run = ExtractionRunModel(source_id=source_id, engine=engine, mode=mode, result_json=result, status=status, completed_at=datetime.now(UTC))
        self.session.add(run)
        self.session.flush()
        return run

    def confirm_field(self, *, original: FieldRecordModel, value: object | None, reviewer_id: str, idempotency_key: str, reviewer_user_id: UUID | None = None, reviewer_role: str | None = None) -> FieldRecordModel:
        """Never mutate OCR output; create a reviewed/corrected successor and event."""
        if original.extraction_run_id is None:
            raise ValueError("Only extraction candidates can be confirmed through this workflow.")
        corrected = value != original.value_json
        successor = FieldRecordModel(
            product_id=original.product_id,
            source_id=original.source_id,
            field_name=original.field_name,
            state="corrected" if corrected else "reviewed",
            analysis_kind="label_statement",
            value_json=value,
            source_region=original.source_region,
            extraction_run_id=original.extraction_run_id,
            reviewer_id=reviewer_id,
            reviewer_user_id=reviewer_user_id,
            replaces_field_id=original.id,
        )
        self.session.add(successor)
        self.session.flush()
        self.session.add(ReviewEventModel(
            idempotency_key=idempotency_key,
            extraction_run_id=original.extraction_run_id,
            original_field_id=original.id,
            resulting_field_id=successor.id,
            reviewer_id=reviewer_id,
            reviewer_user_id=reviewer_user_id,
            reviewer_role=reviewer_role,
            event_type="corrected" if corrected else "reviewed",
            original_value_json=original.value_json,
            corrected_value_json=value,
        ))
        self.session.flush()
        return successor

    def record_conflict(
        self,
        *,
        left: FieldRecordModel,
        right: FieldRecordModel,
        status: str = "conflict_detected",
        resolution_note: str | None = None,
    ) -> FieldConflictModel:
        """Keep disagreeing source claims visible; never collapse either source value."""
        if left.id == right.id:
            raise ValueError("A field cannot conflict with itself.")
        conflict = FieldConflictModel(
            left_field_id=left.id,
            right_field_id=right.id,
            status=status,
            resolution_note=resolution_note,
            reviewed_at=datetime.now(UTC) if status in {"reviewed", "resolved"} else None,
        )
        self.session.add(conflict)
        self.session.flush()
        return conflict
