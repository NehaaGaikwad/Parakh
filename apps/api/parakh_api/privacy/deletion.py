"""Scan deletion and the account-deletion process.

Account deletion is a resumable state machine, not a single request handler:
  1. request   - synchronously deactivate the account and revoke every session (immediate lock-out),
                 and record a pending deletion. Idempotent: a second request returns the same record.
  2. process   - remove files, then erase/anonymise rows in ONE database transaction, then delete the user.
                 Files go first and `store.delete` is idempotent, so a crash at any point is safe to retry:
                 rows still describe what remains. On failure the record is marked `failed` with a
                 non-identifying error class; the maintenance job retries it.
Backups are outside this process; `backup_purge_due_at` records when they will have aged out.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from ..auth.service import record_audit
from ..config import Settings
from ..persistence.models import (
    AccountDeletionModel, AuditEventModel, AuthSessionModel, ExtractionRunModel, ScanModel, StoredObjectModel,
    UserModel, UserProductMarkModel,
)
from ..storage import ObjectStore
from .erasure import anonymise_reviewer, erase_runs, erase_sources

logger = logging.getLogger("parakh.privacy")


def _delete_object_rows(session: Session, where) -> int:
    """Delete stored_objects rows leaf-first (derived crops reference their parent with RESTRICT)."""
    total = 0
    while True:
        parents = select(StoredObjectModel.parent_object_id).where(StoredObjectModel.parent_object_id.is_not(None), where)
        removed = session.execute(delete(StoredObjectModel).where(where, StoredObjectModel.id.not_in(parents))).rowcount or 0
        total += removed
        if not removed:
            return total


def delete_scan(session: Session, store: ObjectStore, scan: ScanModel, *, reason: str) -> dict[str, int]:
    """Remove a scan: its files, its private runs and review data, then the scan itself. Commits."""
    keys = list(session.scalars(select(StoredObjectModel.storage_key).where(StoredObjectModel.scan_id == scan.id)).all())
    files = sum(1 for key in keys if store.delete(key))  # files first; idempotent
    run_rows = session.execute(select(ExtractionRunModel.id, ExtractionRunModel.source_id).where(ExtractionRunModel.scan_id == scan.id)).all()
    counts = erase_runs(session, [row[0] for row in run_rows], user_id=scan.owner_user_id)
    counts.update(erase_sources(session, scan.owner_user_id, [row[1] for row in run_rows]))
    counts["files_removed"] = files
    counts["image_rows_deleted"] = _delete_object_rows(session, StoredObjectModel.scan_id == scan.id)
    session.delete(scan)
    record_audit(session, actor_id=scan.owner_user_id, event_type="scan.deleted", target_type="scan", target_id=scan.id, detail={"reason": reason})
    session.commit()
    return counts


def request_account_deletion(session: Session, user: UserModel, *, now: datetime | None = None) -> AccountDeletionModel:
    now = now or datetime.now(UTC)
    existing = session.scalar(select(AccountDeletionModel).where(AccountDeletionModel.user_id == user.id, AccountDeletionModel.status != "completed"))
    if existing is not None:
        return existing
    user.is_active = False
    session.execute(update(AuthSessionModel).where(AuthSessionModel.user_id == user.id, AuthSessionModel.revoked_at.is_(None)).values(revoked_at=now))
    record = AccountDeletionModel(user_id=user.id, status="pending", requested_at=now, updated_at=now, steps={})
    session.add(record)
    session.flush()
    # No actor: the audit trail must not tie the request to the person once the account is gone.
    record_audit(session, actor_id=None, event_type="account.deletion_requested", target_type="account_deletion", target_id=record.id)
    session.commit()
    return record


def process_deletion(session: Session, store: ObjectStore, deletion_id: UUID, settings: Settings, *, now: datetime | None = None) -> AccountDeletionModel | None:
    now = now or datetime.now(UTC)
    record = session.get(AccountDeletionModel, deletion_id)
    if record is None or record.status == "completed" or record.user_id is None:
        return record
    user_id = record.user_id
    record.status = "in_progress"
    record.attempts += 1
    record.updated_at = now
    session.commit()
    steps: dict[str, int] = {}
    try:
        user = session.get(UserModel, user_id)
        if user is not None:
            user.is_active = False
        session.execute(update(AuthSessionModel).where(AuthSessionModel.user_id == user_id, AuthSessionModel.revoked_at.is_(None)).values(revoked_at=now))
        # 1. Files (originals, derived crops, temp files, tombstoned rows' leftovers). Idempotent.
        keys = list(session.scalars(select(StoredObjectModel.storage_key).where(StoredObjectModel.owner_user_id == user_id)).all())
        steps["files_removed"] = sum(1 for key in keys if store.delete(key))
        # 2. Rows, in dependency order, one transaction.
        run_rows = session.execute(select(ExtractionRunModel.id).where(ExtractionRunModel.owner_user_id == user_id)).all()
        steps.update(erase_runs(session, [row[0] for row in run_rows], user_id=user_id))
        steps["image_rows_deleted"] = _delete_object_rows(session, StoredObjectModel.owner_user_id == user_id)
        steps["scans_deleted"] = session.execute(delete(ScanModel).where(ScanModel.owner_user_id == user_id)).rowcount or 0
        steps["saved_items_deleted"] = session.execute(delete(UserProductMarkModel).where(UserProductMarkModel.user_id == user_id)).rowcount or 0
        steps.update(erase_sources(session, user_id))
        steps.update(anonymise_reviewer(session, user_id))
        # Audit rows are retained for the audit period but detached from the person, irreversibly.
        session.execute(update(AuditEventModel).where(AuditEventModel.actor_user_id == user_id).values(actor_user_id=None))
        session.execute(update(AuditEventModel).where(AuditEventModel.target_type == "user", AuditEventModel.target_id == str(user_id)).values(target_id=None))
        steps["sessions_deleted"] = session.execute(delete(AuthSessionModel).where(AuthSessionModel.user_id == user_id)).rowcount or 0
        session.execute(delete(UserModel).where(UserModel.id == user_id))
        record.user_id = None
        record.status = "completed"
        record.steps = steps
        record.last_error = None
        record.completed_at = now
        record.updated_at = now
        record.backup_purge_due_at = now + timedelta(days=settings.backup_retention_days)
        record_audit(session, actor_id=None, event_type="account.deleted", target_type="account_deletion", target_id=record.id)
        session.commit()
    except Exception as exc:
        session.rollback()
        logger.exception("account_deletion.failed deletion_id=%s", deletion_id)
        failed = session.get(AccountDeletionModel, deletion_id)
        if failed is not None:
            failed.status = "failed"
            failed.last_error = type(exc).__name__[:300]  # class only: messages could echo user data
            failed.updated_at = now
            session.commit()
        return failed
    return record
