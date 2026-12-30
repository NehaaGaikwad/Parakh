"""Row-level erasure of a user's private data, shared by scan deletion and account deletion.

Rules (see docs/architecture/storage-and-retention.md):
  * Shared catalogue records (products, product_sources) are never touched.
  * A user's extraction run is deleted with its candidates, reviews and conflicts, EXCEPT when a
    different reviewer independently verified a product-linked field in it. Such a run is kept as
    shared provenance with all link to the user removed (owner, scan, source locator).
  * Reviewer attributions the user left on retained records are replaced by a constant, so the
    record cannot be tied back to the person.
Nothing here commits; callers own the transaction.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from ..persistence.models import ExtractionRunModel, FieldConflictModel, FieldRecordModel, ReviewEventModel, SourceReferenceModel

REDACTED_REVIEWER = "deleted-reviewer"
REDACTED_LOCATOR = "redacted://removed-with-account"


def _independently_verified(session: Session, run_ids: list[UUID], user_id: UUID) -> set[UUID]:
    """Runs holding a product-linked, reviewed/corrected field whose reviewer is someone else."""
    if not run_ids:
        return set()
    rows = session.scalars(
        select(FieldRecordModel.extraction_run_id).where(
            FieldRecordModel.extraction_run_id.in_(run_ids), FieldRecordModel.product_id.is_not(None),
            FieldRecordModel.state.in_(("reviewed", "corrected")), FieldRecordModel.reviewer_user_id.is_not(None),
            FieldRecordModel.reviewer_user_id != user_id,
        )
    ).all()
    return set(rows)


def _delete_fields(session: Session, field_ids: list[UUID]) -> None:
    """Delete fields leaf-first: a correction references what it replaced (RESTRICT), so it must go first."""
    remaining = set(field_ids)
    if not remaining:
        return
    links = dict(session.execute(select(FieldRecordModel.id, FieldRecordModel.replaces_field_id).where(FieldRecordModel.id.in_(remaining))).all())
    while remaining:
        referenced = {target for fid, target in links.items() if fid in remaining and target in remaining}
        leaves = [fid for fid in remaining if fid not in referenced]
        if not leaves:
            raise RuntimeError("Field replacement chain is cyclic; refusing to erase.")
        session.execute(delete(FieldRecordModel).where(FieldRecordModel.id.in_(leaves)))
        remaining.difference_update(leaves)


def erase_runs(session: Session, run_ids: list[UUID], *, user_id: UUID) -> dict[str, int]:
    counts = {"runs_deleted": 0, "runs_retained_anonymised": 0, "fields_deleted": 0, "review_events_deleted": 0, "conflicts_deleted": 0}
    if not run_ids:
        return counts
    retained = _independently_verified(session, run_ids, user_id)
    doomed = [run_id for run_id in run_ids if run_id not in retained]
    if retained:
        session.execute(update(ExtractionRunModel).where(ExtractionRunModel.id.in_(retained)).values(owner_user_id=None, scan_id=None))
        counts["runs_retained_anonymised"] = len(retained)
    if doomed:
        field_ids = list(session.scalars(select(FieldRecordModel.id).where(FieldRecordModel.extraction_run_id.in_(doomed))).all())
        if field_ids:
            counts["conflicts_deleted"] = session.execute(delete(FieldConflictModel).where(or_(FieldConflictModel.left_field_id.in_(field_ids), FieldConflictModel.right_field_id.in_(field_ids)))).rowcount or 0
        counts["review_events_deleted"] = session.execute(delete(ReviewEventModel).where(ReviewEventModel.extraction_run_id.in_(doomed))).rowcount or 0
        _delete_fields(session, field_ids)
        counts["fields_deleted"] = len(field_ids)
        session.execute(delete(ExtractionRunModel).where(ExtractionRunModel.id.in_(doomed)))
        counts["runs_deleted"] = len(doomed)
    return counts


def erase_sources(session: Session, user_id: UUID, source_ids: list[UUID] | None = None) -> dict[str, int]:
    """Delete the user's private sources that nothing needs any more.

    A source still used by one of the user's live runs is left alone. A source still referenced only by
    retained (anonymised) records is kept but stripped of owner, locator and title.
    """
    query = select(SourceReferenceModel).where(SourceReferenceModel.owner_user_id == user_id)
    if source_ids is not None:
        query = query.where(SourceReferenceModel.id.in_(source_ids))
    deleted = anonymised = 0
    for source in list(session.scalars(query).all()):
        if session.scalar(select(ExtractionRunModel.id).where(ExtractionRunModel.source_id == source.id, ExtractionRunModel.owner_user_id == user_id).limit(1)) is not None:
            continue
        in_use = session.scalar(select(FieldRecordModel.id).where(FieldRecordModel.source_id == source.id).limit(1)) is not None or session.scalar(select(ExtractionRunModel.id).where(ExtractionRunModel.source_id == source.id).limit(1)) is not None
        if in_use:
            source.owner_user_id = None
            source.locator = REDACTED_LOCATOR
            source.title = None
            anonymised += 1
        else:
            session.delete(source)
            deleted += 1
    session.flush()
    return {"sources_deleted": deleted, "sources_anonymised": anonymised}


def anonymise_reviewer(session: Session, user_id: UUID) -> dict[str, int]:
    """Irreversibly detach the user from reviews they made on records that are being kept."""
    fields = session.execute(update(FieldRecordModel).where(or_(FieldRecordModel.reviewer_user_id == user_id, FieldRecordModel.reviewer_id == str(user_id))).values(reviewer_user_id=None, reviewer_id=REDACTED_REVIEWER)).rowcount or 0
    events = session.execute(update(ReviewEventModel).where(or_(ReviewEventModel.reviewer_user_id == user_id, ReviewEventModel.reviewer_id == str(user_id))).values(reviewer_user_id=None, reviewer_id=REDACTED_REVIEWER)).rowcount or 0
    return {"field_attributions_removed": fields, "review_attributions_removed": events}
