"""Scans, private label images, saved/history lists, signed media access and account deletion."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .auth import service as auth_service
from .auth.deps import AuthContext, app_settings, limit_auth_attempts, require_auth
from .auth.service import record_audit
from .errors import ApiError
from .image_security import MAX_IMAGE_BYTES
from .media import delete_object, read_object, store_original_image
from .persistence.database import database_session
from .persistence.models import IMAGE_PANELS, AccountDeletionModel, ExtractionRunModel, ProductModel, ScanModel, StoredObjectModel, UserProductMarkModel
from .privacy.deletion import delete_scan, process_deletion, request_account_deletion
from .privacy.retention import retention_policy
from .storage import ObjectStore

router = APIRouter(tags=["scans"])
NO_STORE = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff", "Content-Disposition": 'inline; filename="label.jpg"'}
MAX_SNAPSHOT_BYTES = 32 * 1024
MARK_LIMITS = {"saved": 500, "history": 200}


def object_store(request: Request) -> ObjectStore:
    store = getattr(request.app.state, "object_store", None)
    if store is None:
        raise ApiError(status_code=503, code="storage_unavailable", message="Image storage is not configured.")
    return store


# ---------------------------------------------------------------- scans
class ScanCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    barcode: str | None = Field(default=None, min_length=1, max_length=64)
    product_id: UUID | None = None


def image_payload(record: StoredObjectModel, settings) -> dict[str, Any]:
    created = auth_service.aware(record.created_at) if record.created_at else None
    days = settings.retention_original_image_days if record.kind == "original" else settings.retention_derived_image_days
    return {
        "id": str(record.id), "kind": record.kind, "panel": record.panel, "status": record.status, "content_type": record.content_type,
        "size_bytes": record.size_bytes, "width": record.width, "height": record.height, "sha256": record.sha256,
        "created_at": created.isoformat() if created else None,
        # Storage keys are never exposed.
        "retention_expires_at": (created + timedelta(days=days)).isoformat() if created and record.status == "active" else None,
        "deleted_at": record.deleted_at.isoformat() if record.deleted_at else None, "deletion_reason": record.deletion_reason,
        "processing": record.processing,
    }


def scan_payload(session: Session, scan: ScanModel, settings, *, detail: bool = True) -> dict[str, Any]:
    images = session.scalars(select(StoredObjectModel).where(StoredObjectModel.scan_id == scan.id).order_by(StoredObjectModel.created_at, StoredObjectModel.id)).all()
    runs = session.execute(select(ExtractionRunModel.id, ExtractionRunModel.status, ExtractionRunModel.engine, ExtractionRunModel.mode, ExtractionRunModel.created_at).where(ExtractionRunModel.scan_id == scan.id).order_by(ExtractionRunModel.created_at)).all()
    payload: dict[str, Any] = {
        "id": str(scan.id), "barcode": scan.barcode, "product_id": str(scan.product_id) if scan.product_id else None,
        "created_at": scan.created_at.isoformat() if scan.created_at else None,
        "image_count": sum(1 for image in images if image.status == "active"),
        "extraction_runs": [{"id": str(row[0]), "status": row[1], "engine": row[2], "mode": row[3], "created_at": row[4].isoformat() if row[4] else None} for row in runs],
    }
    if detail:
        payload["images"] = [image_payload(image, settings) for image in images]
    return payload


def load_scan(session: Session, scan_id: UUID, context: AuthContext, *, write: bool = False) -> ScanModel:
    """Owners reach their scans; reviewers/admins may READ any (audited); nobody else, and nobody else may write."""
    scan = session.get(ScanModel, scan_id)
    if scan is not None and scan.owner_user_id == context.user.id:
        return scan
    if scan is not None and context.is_privileged and not write:
        record_audit(session, actor_id=context.user.id, event_type="scan.accessed", target_type="scan", target_id=scan.id, detail={"role": context.user.role})
        session.commit()
        return scan
    raise ApiError(status_code=404, code="scan_not_found", message="The scan was not found.")


def load_image(session: Session, scan: ScanModel, image_id: UUID) -> StoredObjectModel:
    record = session.get(StoredObjectModel, image_id)
    if record is None or record.scan_id != scan.id:  # an id from another scan is indistinguishable from a missing one
        raise ApiError(status_code=404, code="image_not_found", message="The image was not found.")
    return record


@router.post("/scans", status_code=status.HTTP_201_CREATED)
def create_scan(payload: ScanCreate, request: Request, session: Session = Depends(database_session), context: AuthContext = Depends(require_auth)) -> dict[str, Any]:
    if payload.product_id and session.get(ProductModel, payload.product_id) is None:
        raise ApiError(status_code=404, code="product_not_found", message="The product was not found.")
    scan = ScanModel(owner_user_id=context.user.id, barcode=payload.barcode.strip() if payload.barcode else None, product_id=payload.product_id)
    session.add(scan)
    session.commit()
    session.refresh(scan)
    return scan_payload(session, scan, app_settings(request))


@router.get("/scans")
def list_scans(request: Request, limit: int = 25, offset: int = 0, session: Session = Depends(database_session), context: AuthContext = Depends(require_auth)) -> dict[str, Any]:
    """The caller's own scans, newest first. Reviewers see only their own here too; they open others by id."""
    limit, offset = max(1, min(limit, 100)), max(0, offset)
    where = ScanModel.owner_user_id == context.user.id
    total = session.scalar(select(func.count()).select_from(ScanModel).where(where)) or 0
    scans = session.scalars(select(ScanModel).where(where).order_by(ScanModel.created_at.desc(), ScanModel.id).limit(limit).offset(offset)).all()
    settings = app_settings(request)
    return {"total": total, "limit": limit, "offset": offset, "scans": [scan_payload(session, scan, settings, detail=False) for scan in scans]}


@router.get("/scans/{scan_id}")
def get_scan(scan_id: UUID, request: Request, session: Session = Depends(database_session), context: AuthContext = Depends(require_auth)) -> dict[str, Any]:
    return scan_payload(session, load_scan(session, scan_id, context), app_settings(request))


@router.delete("/scans/{scan_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_scan(scan_id: UUID, session: Session = Depends(database_session), store: ObjectStore = Depends(object_store), context: AuthContext = Depends(require_auth)) -> Response:
    scan = load_scan(session, scan_id, context, write=True)
    delete_scan(session, store, scan, reason="user_request")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------- images
@router.post("/scans/{scan_id}/images", status_code=status.HTTP_201_CREATED)
async def upload_image(scan_id: UUID, request: Request, image: UploadFile = File(...), panel: str = Form(default="other"), session: Session = Depends(database_session), store: ObjectStore = Depends(object_store), context: AuthContext = Depends(require_auth)) -> dict[str, Any]:
    settings = app_settings(request)
    if panel not in IMAGE_PANELS:
        raise ApiError(status_code=422, code="invalid_panel", message=f"panel must be one of: {', '.join(IMAGE_PANELS)}.")
    scan = load_scan(session, scan_id, context, write=True)
    if not request.app.state.rate_limiter.allow(f"upload:{context.user.id}", limit=settings.upload_rate_limit):
        raise ApiError(status_code=429, code="rate_limited", message="Too many uploads. Wait a minute and try again.")
    raw = await image.read(MAX_IMAGE_BYTES + 1)
    record, duplicate = store_original_image(session, store, settings, scan=scan, panel=panel, raw=raw)
    return {**image_payload(record, settings), "deduplicated": duplicate}


def _serve(record: StoredObjectModel, store: ObjectStore) -> Response:
    return Response(content=read_object(store, record), media_type=record.content_type, headers=NO_STORE)


@router.get("/scans/{scan_id}/images/{image_id}/content")
def image_content(scan_id: UUID, image_id: UUID, session: Session = Depends(database_session), store: ObjectStore = Depends(object_store), context: AuthContext = Depends(require_auth)) -> Response:
    scan = load_scan(session, scan_id, context)
    record = load_image(session, scan, image_id)
    if scan.owner_user_id != context.user.id:
        record_audit(session, actor_id=context.user.id, event_type="image.accessed", target_type="stored_object", target_id=record.id, detail={"role": context.user.role})
        session.commit()
    return _serve(record, store)


@router.get("/scans/{scan_id}/images/{image_id}/access-url")
def image_access_url(scan_id: UUID, image_id: UUID, request: Request, session: Session = Depends(database_session), store: ObjectStore = Depends(object_store), context: AuthContext = Depends(require_auth)) -> dict[str, Any]:
    """A short-lived link for contexts that cannot send the session cookie. Issued only after the ownership check."""
    settings = app_settings(request)
    scan = load_scan(session, scan_id, context)
    record = load_image(session, scan, image_id)
    if record.status != "active":
        raise ApiError(status_code=410, code="image_deleted", message="This image has been deleted.")
    if scan.owner_user_id != context.user.id:
        record_audit(session, actor_id=context.user.id, event_type="image.access_url_issued", target_type="stored_object", target_id=record.id, detail={"role": context.user.role})
        session.commit()
    url = store.access_url(record.storage_key, subject=str(record.id), expires_in=settings.signed_url_ttl_seconds)
    return {"url": url, "expires_at": (datetime.now(UTC) + timedelta(seconds=settings.signed_url_ttl_seconds)).isoformat()}


@router.get("/media/{token}")
def signed_media(token: str, session: Session = Depends(database_session), store: ObjectStore = Depends(object_store)) -> Response:
    """Capability URL: valid only while the HMAC verifies, the token is unexpired and the image is still active."""
    subject = store.verify_access_token(token)
    record = None
    if subject:
        try:
            record = session.get(StoredObjectModel, UUID(subject))
        except ValueError:
            record = None
    if record is None or record.status != "active":
        raise ApiError(status_code=404, code="media_not_found", message="This link is invalid or has expired.")
    return _serve(record, store)


@router.delete("/scans/{scan_id}/images/{image_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_image(scan_id: UUID, image_id: UUID, session: Session = Depends(database_session), store: ObjectStore = Depends(object_store), context: AuthContext = Depends(require_auth)) -> Response:
    scan = load_scan(session, scan_id, context, write=True)
    record = load_image(session, scan, image_id)
    try:
        delete_object(session, store, record, reason="user_request")
        record_audit(session, actor_id=context.user.id, event_type="image.deleted", target_type="stored_object", target_id=record.id)
        session.commit()
    except Exception:
        session.rollback()
        raise ApiError(status_code=503, code="storage_unavailable", message="The image could not be deleted right now. Try again.") from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------- saved products and history
class MarkBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    snapshot: dict[str, Any] | None = None


class MarkImport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["saved", "history"]
    items: list[dict[str, Any]] = Field(max_length=200)


def mark_payload(mark: UserProductMarkModel) -> dict[str, Any]:
    return {"kind": mark.kind, "barcode": mark.barcode, "snapshot": mark.snapshot, "created_at": mark.created_at.isoformat() if mark.created_at else None, "updated_at": mark.updated_at.isoformat() if mark.updated_at else None}


def _check_snapshot(snapshot: dict[str, Any] | None) -> None:
    if snapshot is not None and len(json.dumps(snapshot, default=str)) > MAX_SNAPSHOT_BYTES:
        raise ApiError(status_code=413, code="snapshot_too_large", message="The product snapshot is too large.")


def _upsert_mark(session: Session, user_id: UUID, kind: str, barcode: str, snapshot: dict[str, Any] | None) -> UserProductMarkModel:
    mark = session.scalar(select(UserProductMarkModel).where(UserProductMarkModel.user_id == user_id, UserProductMarkModel.kind == kind, UserProductMarkModel.barcode == barcode))
    if mark is None:
        now = datetime.now(UTC)  # explicit, microsecond-resolution: the rolling-window order must be deterministic
        mark = UserProductMarkModel(user_id=user_id, kind=kind, barcode=barcode, snapshot=snapshot, created_at=now, updated_at=now)
        session.add(mark)
    else:
        mark.snapshot = snapshot
        mark.updated_at = datetime.now(UTC)
    session.flush()
    count = session.scalar(select(func.count()).select_from(UserProductMarkModel).where(UserProductMarkModel.user_id == user_id, UserProductMarkModel.kind == kind)) or 0
    if count > MARK_LIMITS[kind]:
        if kind == "saved":
            raise ApiError(status_code=409, code="saved_limit", message=f"You can save up to {MARK_LIMITS['saved']} products.")
        oldest = session.scalars(select(UserProductMarkModel).where(UserProductMarkModel.user_id == user_id, UserProductMarkModel.kind == kind).order_by(UserProductMarkModel.updated_at, UserProductMarkModel.id).limit(count - MARK_LIMITS[kind])).all()
        for stale in oldest:
            session.delete(stale)  # history is a rolling window
    return mark


def _barcode(value: str) -> str:
    cleaned = value.strip()
    if not cleaned or len(cleaned) > 64:
        raise ApiError(status_code=422, code="invalid_barcode", message="The barcode is invalid.")
    return cleaned


@router.get("/me/products")
def list_marks(kind: Literal["saved", "history"], limit: int = 100, offset: int = 0, session: Session = Depends(database_session), context: AuthContext = Depends(require_auth)) -> dict[str, Any]:
    limit, offset = max(1, min(limit, 200)), max(0, offset)
    rows = session.scalars(select(UserProductMarkModel).where(UserProductMarkModel.user_id == context.user.id, UserProductMarkModel.kind == kind).order_by(UserProductMarkModel.updated_at.desc(), UserProductMarkModel.id).limit(limit).offset(offset)).all()
    return {"kind": kind, "items": [mark_payload(row) for row in rows]}


@router.put("/me/products/{kind}/{barcode}")
def put_mark(kind: Literal["saved", "history"], barcode: str, payload: MarkBody, session: Session = Depends(database_session), context: AuthContext = Depends(require_auth)) -> dict[str, Any]:
    _check_snapshot(payload.snapshot)
    try:
        mark = _upsert_mark(session, context.user.id, kind, _barcode(barcode), payload.snapshot)
        session.commit()
    except ApiError:
        session.rollback()
        raise
    return mark_payload(mark)


@router.delete("/me/products/{kind}/{barcode}", status_code=status.HTTP_204_NO_CONTENT)
def delete_mark(kind: Literal["saved", "history"], barcode: str, session: Session = Depends(database_session), context: AuthContext = Depends(require_auth)) -> Response:
    mark = session.scalar(select(UserProductMarkModel).where(UserProductMarkModel.user_id == context.user.id, UserProductMarkModel.kind == kind, UserProductMarkModel.barcode == _barcode(barcode)))
    if mark is not None:
        session.delete(mark)
        session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/me/products/import")
def import_marks(payload: MarkImport, session: Session = Depends(database_session), context: AuthContext = Depends(require_auth)) -> dict[str, Any]:
    """One-time import of a browser's old localStorage list. Never overwrites an existing server entry."""
    imported = 0
    try:
        for item in payload.items:
            barcode = item.get("barcode")
            if not isinstance(barcode, str) or not barcode.strip() or len(barcode.strip()) > 64:
                continue
            _check_snapshot(item)
            exists = session.scalar(select(UserProductMarkModel.id).where(UserProductMarkModel.user_id == context.user.id, UserProductMarkModel.kind == payload.kind, UserProductMarkModel.barcode == barcode.strip()))
            if exists is None:
                _upsert_mark(session, context.user.id, payload.kind, barcode.strip(), item)
                imported += 1
        session.commit()
    except ApiError:
        session.rollback()
        raise
    return {"imported": imported}


# ---------------------------------------------------------------- privacy: policy and account deletion
class AccountDeletion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str = Field(max_length=1024)


def deletion_payload(record: AccountDeletionModel) -> dict[str, Any]:
    return {
        "id": str(record.id), "status": record.status,
        "requested_at": record.requested_at.isoformat(), "completed_at": record.completed_at.isoformat() if record.completed_at else None,
        "backup_purge_due_at": record.backup_purge_due_at.isoformat() if record.backup_purge_due_at else None,
        "note": "Live data is removed when status is 'completed'. Encrypted backups may retain copies until backup_purge_due_at.",
    }


@router.get("/privacy/retention")
def get_retention_policy(request: Request) -> dict[str, object]:
    return retention_policy(app_settings(request))


@router.delete("/me", status_code=status.HTTP_202_ACCEPTED)
def delete_account(payload: AccountDeletion, request: Request, response: Response, session: Session = Depends(database_session), store: ObjectStore = Depends(object_store), context: AuthContext = Depends(require_auth), _: None = Depends(limit_auth_attempts)) -> dict[str, Any]:
    settings = app_settings(request)
    try:
        auth_service.reauthenticate(session, context.user, password=payload.password, settings=settings)
    except auth_service.InvalidCredentials:
        raise ApiError(status_code=403, code="invalid_credentials", message="The password is incorrect.") from None
    record = request_account_deletion(session, context.user)
    deletion_id = record.id
    process_deletion(session, store, deletion_id, settings)  # best effort now; the maintenance job retries failures
    session.expire_all()
    record = session.get(AccountDeletionModel, deletion_id)
    response.delete_cookie(settings.session_cookie_name, path="/", secure=settings.cookie_secure, httponly=True, samesite=settings.cookie_samesite)
    for prefix in ("ocr", "upload"):
        request.app.state.rate_limiter.forget(f"{prefix}:{context.user.id}")
    return deletion_payload(record)


@router.get("/account/deletions/{deletion_id}")
def deletion_status(deletion_id: UUID, session: Session = Depends(database_session)) -> dict[str, Any]:
    """Capability lookup by the random id returned at request time; reveals no identity."""
    record = session.get(AccountDeletionModel, deletion_id)
    if record is None:
        raise ApiError(status_code=404, code="deletion_not_found", message="No such deletion request.")
    return deletion_payload(record)
