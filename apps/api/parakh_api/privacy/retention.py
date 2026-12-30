"""Scheduled retention and clean-up. Run from `scripts/run_maintenance.py` on a schedule.

Every step is independent, idempotent and bounded by configuration, so a partial failure in one step
never blocks the others and a re-run simply continues.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session, sessionmaker

from ..auth.service import aware, record_audit
from ..config import Settings
from ..media import delete_object
from ..persistence.models import AccountDeletionModel, AuditEventModel, AuthSessionModel, ExtractionRunModel, ScanModel, StoredObjectModel
from ..storage import ObjectStore
from .deletion import delete_scan, process_deletion

logger = logging.getLogger("parakh.retention")
RETRY_AFTER = timedelta(minutes=5)  # an in-progress deletion untouched this long is presumed crashed


def retention_policy(settings: Settings) -> dict[str, object]:
    """Published policy. Provisional engineering defaults, pending legal review; not legal periods."""
    return {
        "status": "provisional_engineering_defaults_pending_legal_review",
        "original_images_days": settings.retention_original_image_days,
        "derived_images_days": settings.retention_derived_image_days,
        "temporary_files_hours": settings.retention_temporary_hours,
        "abandoned_scans_hours": settings.retention_abandoned_scan_hours,
        "audit_events_days": settings.retention_audit_days,
        "ocr_text_and_corrections": "kept until you delete the scan or your account",
        "account_deletion_backup_expiry_days": settings.backup_retention_days,
    }


def expire_images(session: Session, store: ObjectStore, settings: Settings, now: datetime) -> int:
    limits = {"original": timedelta(days=settings.retention_original_image_days), "derived": timedelta(days=settings.retention_derived_image_days), "temp": timedelta(hours=settings.retention_temporary_hours)}
    removed = 0
    for kind, age in limits.items():
        due = session.scalars(select(StoredObjectModel).where(StoredObjectModel.kind == kind, StoredObjectModel.status == "active", StoredObjectModel.created_at < now - age)).all()
        for record in due:
            try:
                removed += int(delete_object(session, store, record, reason="retention", now=now))
                session.commit()
            except Exception:
                session.rollback()
                logger.exception("retention.expire_failed")
    return removed


def remove_abandoned_scans(session: Session, store: ObjectStore, settings: Settings, now: datetime) -> int:
    cutoff = now - timedelta(hours=settings.retention_abandoned_scan_hours)
    has_run = select(ExtractionRunModel.id).where(ExtractionRunModel.scan_id == ScanModel.id).exists()
    scans = session.scalars(select(ScanModel).where(ScanModel.created_at < cutoff, ~has_run)).all()
    removed = 0
    for scan in scans:
        try:
            delete_scan(session, store, scan, reason="abandoned")
            removed += 1
        except Exception:
            session.rollback()
            logger.exception("retention.abandoned_failed")
    return removed


def reconcile_storage(session: Session, store: ObjectStore, settings: Settings, now: datetime) -> dict[str, int]:
    """Files with no row are deleted once past a grace period; active rows whose file vanished are tombstoned."""
    known = set(session.scalars(select(StoredObjectModel.storage_key)).all())
    grace = now - timedelta(hours=settings.orphan_grace_hours)
    orphans = 0
    for entry in list(store.list_entries()):
        if entry.key not in known and aware(entry.modified_at) < grace:
            orphans += int(store.delete(entry.key))
    missing = 0
    for record in session.scalars(select(StoredObjectModel).where(StoredObjectModel.status == "active")).all():
        if not store.exists(record.storage_key):
            record.status = "deleted"
            record.deleted_at = now
            record.deletion_reason = "file_missing"
            missing += 1
    session.commit()
    return {"orphan_files_removed": orphans, "missing_files_tombstoned": missing}


def purge_old_records(session: Session, settings: Settings, now: datetime) -> dict[str, int]:
    session_cutoff = now - timedelta(days=settings.retention_session_days)
    sessions = session.execute(delete(AuthSessionModel).where(or_(AuthSessionModel.expires_at < session_cutoff, AuthSessionModel.revoked_at < session_cutoff))).rowcount or 0
    audit = session.execute(delete(AuditEventModel).where(AuditEventModel.created_at < now - timedelta(days=settings.retention_audit_days))).rowcount or 0
    deletions = session.execute(delete(AccountDeletionModel).where(AccountDeletionModel.status == "completed", AccountDeletionModel.completed_at < now - timedelta(days=settings.retention_deletion_record_days))).rowcount or 0
    session.commit()
    return {"sessions_purged": sessions, "audit_events_purged": audit, "deletion_records_purged": deletions}


def retry_deletions(session: Session, store: ObjectStore, settings: Settings, now: datetime) -> int:
    stuck = session.scalars(select(AccountDeletionModel.id).where(or_(AccountDeletionModel.status.in_(("pending", "failed")), (AccountDeletionModel.status == "in_progress") & (AccountDeletionModel.updated_at < now - RETRY_AFTER)))).all()
    completed = 0
    for deletion_id in stuck:
        result = process_deletion(session, store, deletion_id, settings, now=now)
        completed += int(result is not None and result.status == "completed")
    return completed


def run_maintenance(factory: sessionmaker[Session], store: ObjectStore, settings: Settings, *, now: datetime | None = None) -> dict[str, object]:
    now = now or datetime.now(UTC)
    report: dict[str, object] = {}
    steps = (
        ("deletions_completed", lambda s: retry_deletions(s, store, settings, now)),
        ("images_expired", lambda s: expire_images(s, store, settings, now)),
        ("abandoned_scans_removed", lambda s: remove_abandoned_scans(s, store, settings, now)),
        ("storage", lambda s: reconcile_storage(s, store, settings, now)),
        ("records", lambda s: purge_old_records(s, settings, now)),
    )
    failures = 0
    for name, step in steps:
        with factory() as session:  # a fresh session per step: one failure cannot poison the rest
            try:
                report[name] = step(session)
            except Exception:
                session.rollback()
                logger.exception("maintenance.step_failed step=%s", name)
                report[name] = "failed"
                failures += 1
    with factory() as session:
        record_audit(session, actor_id=None, event_type="maintenance.run", detail={"failures": failures})
        session.commit()
    report["failures"] = failures
    return report
