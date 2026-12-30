"""Storing, reading and deleting private label images.

Ordering rules that keep files and rows consistent without a distributed transaction:
  * store: write the file first, then commit the row. A failed commit removes the file; a crash in
    between leaves an unreferenced file that the orphan sweep removes after a grace period.
  * delete: remove the file first, then tombstone the row. A failed file deletion leaves the row
    active so the operation can simply be retried.
"""

from __future__ import annotations

import hashlib
import logging
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import Settings
from .errors import ApiError
from .image_security import ImageValidationError, validate_image
from .persistence.models import ScanModel, StoredObjectModel
from .storage import ObjectStore, StorageError, new_object_key

logger = logging.getLogger("parakh.media")
CONTENT_TYPE = "image/jpeg"  # every stored image is re-encoded by validate_image


def active_bytes_for(session: Session, owner_id: UUID) -> int:
    return int(session.scalar(select(func.coalesce(func.sum(StoredObjectModel.size_bytes), 0)).where(StoredObjectModel.owner_user_id == owner_id, StoredObjectModel.status == "active")) or 0)


def store_original_image(session: Session, store: ObjectStore, settings: Settings, *, scan: ScanModel, panel: str, raw: bytes) -> tuple[StoredObjectModel, bool]:
    """Validate, normalise and store an uploaded label panel. Returns (object, deduplicated)."""
    try:
        image = validate_image(raw)
    except ImageValidationError as exc:
        raise ApiError(status_code=422, code="invalid_image", message=str(exc)) from None
    digest = hashlib.sha256(image.content).hexdigest()
    existing = session.scalar(select(StoredObjectModel).where(StoredObjectModel.scan_id == scan.id, StoredObjectModel.sha256 == digest, StoredObjectModel.status == "active", StoredObjectModel.kind == "original"))
    if existing is not None:
        return existing, True  # a retried upload is idempotent
    in_scan = session.scalar(select(func.count()).select_from(StoredObjectModel).where(StoredObjectModel.scan_id == scan.id, StoredObjectModel.status == "active", StoredObjectModel.kind == "original")) or 0
    if in_scan >= settings.max_images_per_scan:
        raise ApiError(status_code=409, code="scan_image_limit", message=f"A scan can hold at most {settings.max_images_per_scan} images.")
    if active_bytes_for(session, scan.owner_user_id) + len(image.content) > settings.user_storage_quota_bytes:
        raise ApiError(status_code=413, code="storage_quota_exceeded", message="Your stored-image quota is full. Delete older scans or images to upload more.")
    key = new_object_key("original")
    try:
        store.put(key, image.content)
    except StorageError:
        logger.exception("media.store_failed")
        raise ApiError(status_code=503, code="storage_unavailable", message="Image storage is temporarily unavailable.") from None
    record = StoredObjectModel(
        owner_user_id=scan.owner_user_id, scan_id=scan.id, kind="original", panel=panel, storage_key=key, content_type=CONTENT_TYPE,
        size_bytes=len(image.content), sha256=digest, width=image.width, height=image.height,
        # Processing history. The stored copy is orientation-corrected and re-encoded, which also strips EXIF
        # (including GPS); the digest/size of the bytes as uploaded are kept so the transformation is traceable.
        processing={"pipeline": ["validate", "exif_transpose", "rgb", "jpeg_q95"], "uploaded_bytes": len(raw), "uploaded_sha256": hashlib.sha256(raw).hexdigest(), "metadata_stripped": True},
    )
    session.add(record)
    try:
        session.commit()
    except Exception:
        session.rollback()
        store.delete(key)
        raise
    return record, False


def read_object(store: ObjectStore, record: StoredObjectModel) -> bytes:
    if record.status != "active":
        raise ApiError(status_code=410, code="image_deleted", message="This image has been deleted.")
    try:
        return store.get(record.storage_key)
    except StorageError:
        raise ApiError(status_code=404, code="image_unavailable", message="The image file is not available.") from None


def delete_object(session: Session, store: ObjectStore, record: StoredObjectModel, *, reason: str, now: datetime | None = None) -> bool:
    """Remove the file, then tombstone the row (and any derived crops). The caller commits."""
    if record.status == "deleted":
        return False
    now = now or datetime.now(UTC)
    for child in session.scalars(select(StoredObjectModel).where(StoredObjectModel.parent_object_id == record.id, StoredObjectModel.status == "active")).all():
        delete_object(session, store, child, reason=reason, now=now)
    store.delete(record.storage_key)  # raises on a real failure, leaving the row active for a retry
    record.status = "deleted"
    record.deleted_at = now
    record.deletion_reason = reason
    return True
