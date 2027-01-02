"""Small, explicit runtime configuration for the API skeleton."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Settings:
    environment: str
    database_url: str | None
    web_origins: tuple[str, ...]
    off_base_url: str
    off_username: str | None
    off_password: str | None
    off_user_agent: str
    off_timeout: float
    # --- authentication (see docs/architecture/security.md) ---
    session_cookie_name: str = "parakh_session"
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    session_idle_seconds: int = 3 * 24 * 3600
    session_absolute_seconds: int = 14 * 24 * 3600
    lockout_threshold: int = 5
    lockout_seconds: int = 15 * 60
    auth_rate_limit: int = 10  # attempts per IP per minute on register/login/password
    ocr_rate_limit: int = 20  # extractions per user per minute
    # --- private object storage (see docs/architecture/storage-and-retention.md) ---
    storage_backend: str = "local"
    storage_dir: str = ""  # resolved at startup; must not be a publicly served directory
    storage_signing_key: str = ""  # HMAC key for short-lived access URLs; mandatory in production
    signed_url_ttl_seconds: int = 120
    upload_rate_limit: int = 30  # image uploads per user per minute
    max_images_per_scan: int = 12
    user_storage_quota_bytes: int = 200 * 1024 * 1024
    # --- retention: PROVISIONAL engineering defaults, not legal determinations (pending DPDP review) ---
    retention_original_image_days: int = 90
    retention_derived_image_days: int = 90
    retention_temporary_hours: int = 24
    retention_abandoned_scan_hours: int = 24
    retention_audit_days: int = 365
    retention_session_days: int = 30  # expired/revoked session rows kept this long, then purged
    retention_deletion_record_days: int = 90
    orphan_grace_hours: int = 2  # files younger than this are never treated as orphans (in-flight uploads)
    backup_retention_days: int = 35  # how long backups may still hold deleted data; set to the real provider value

    @classmethod
    def from_environment(cls) -> "Settings":
        database_url = os.getenv("PARAKH_DATABASE_URL")
        # Hosts hand out postgres:// or postgresql://; only the psycopg 3 driver is installed.
        if database_url and database_url.startswith(("postgres://", "postgresql://")):
            database_url = "postgresql+psycopg://" + database_url.split("://", 1)[1]
        configured_origins = os.getenv("PARAKH_WEB_ORIGINS", "")
        local_origins = ("http://127.0.0.1:5173", "http://localhost:5173")
        # Render sets this to the service's own public address.
        configured_origins += "," + os.getenv("RENDER_EXTERNAL_URL", "")
        web_origins = tuple(origin.strip().rstrip("/") for origin in configured_origins.split(",") if origin.strip())
        off_base_url = os.getenv("PARAKH_OFF_BASE_URL", "https://world.openfoodfacts.org").strip().rstrip("/")
        try:
            off_timeout = float(os.getenv("PARAKH_OFF_TIMEOUT", "8"))
        except ValueError:
            off_timeout = 8.0
        environment = os.getenv("PARAKH_ENV", "development")
        # Secure cookies are mandatory in production; plain-HTTP local development may opt out.
        cookie_secure = _flag("PARAKH_COOKIE_SECURE", default=environment == "production")
        if environment == "production" and not cookie_secure:
            raise ValueError("PARAKH_COOKIE_SECURE cannot be disabled when PARAKH_ENV=production.")
        samesite = os.getenv("PARAKH_COOKIE_SAMESITE", "lax").strip().lower()
        if samesite not in {"lax", "strict", "none"}:
            raise ValueError("PARAKH_COOKIE_SAMESITE must be lax, strict or none.")
        if samesite == "none" and not cookie_secure:
            raise ValueError("SameSite=None cookies require PARAKH_COOKIE_SECURE=true.")
        signing_key = os.getenv("PARAKH_STORAGE_SIGNING_KEY", "").strip()
        if environment == "production" and len(signing_key) < 32:
            raise ValueError("PARAKH_STORAGE_SIGNING_KEY (at least 32 characters) is required when PARAKH_ENV=production.")
        if not signing_key:
            # Development only: an ephemeral key means signed URLs simply stop working after a restart.
            signing_key = secrets.token_urlsafe(48)
        storage_backend = os.getenv("PARAKH_STORAGE_BACKEND", "local").strip().lower()
        if storage_backend != "local":
            raise ValueError("PARAKH_STORAGE_BACKEND must be 'local'; no other storage driver is implemented yet.")
        default_dir = str(Path(__file__).resolve().parents[3] / "storage" / "private")
        return cls(
            environment=environment,
            database_url=database_url if database_url else None,
            web_origins=tuple(dict.fromkeys((*local_origins, *web_origins))),
            off_base_url=off_base_url or "https://world.openfoodfacts.org",
            off_username=os.getenv("PARAKH_OFF_USERNAME") or None,
            off_password=os.getenv("PARAKH_OFF_PASSWORD") or None,
            off_user_agent=os.getenv("PARAKH_OFF_USER_AGENT", "Parakh/0.1 (food-label-intelligence; contact: local-development)").strip() or "Parakh/0.1",
            off_timeout=max(1.0, min(off_timeout, 60.0)),
            session_cookie_name=os.getenv("PARAKH_SESSION_COOKIE", "parakh_session").strip() or "parakh_session",
            cookie_secure=cookie_secure,
            cookie_samesite=samesite,
            session_idle_seconds=_positive_int("PARAKH_SESSION_IDLE_SECONDS", 3 * 24 * 3600),
            session_absolute_seconds=_positive_int("PARAKH_SESSION_ABSOLUTE_SECONDS", 14 * 24 * 3600),
            lockout_threshold=_positive_int("PARAKH_LOCKOUT_THRESHOLD", 5),
            lockout_seconds=_positive_int("PARAKH_LOCKOUT_SECONDS", 15 * 60),
            auth_rate_limit=_positive_int("PARAKH_AUTH_RATE_LIMIT", 10),
            ocr_rate_limit=_positive_int("PARAKH_OCR_RATE_LIMIT", 20),
            storage_backend=storage_backend,
            storage_dir=os.getenv("PARAKH_STORAGE_DIR", "").strip() or default_dir,
            storage_signing_key=signing_key,
            signed_url_ttl_seconds=_positive_int("PARAKH_SIGNED_URL_TTL_SECONDS", 120),
            upload_rate_limit=_positive_int("PARAKH_UPLOAD_RATE_LIMIT", 30),
            max_images_per_scan=_positive_int("PARAKH_MAX_IMAGES_PER_SCAN", 12),
            user_storage_quota_bytes=_positive_int("PARAKH_USER_STORAGE_QUOTA_MB", 200) * 1024 * 1024,
            retention_original_image_days=_positive_int("PARAKH_RETENTION_ORIGINAL_IMAGE_DAYS", 90),
            retention_derived_image_days=_positive_int("PARAKH_RETENTION_DERIVED_IMAGE_DAYS", 90),
            retention_temporary_hours=_positive_int("PARAKH_RETENTION_TEMPORARY_HOURS", 24),
            retention_abandoned_scan_hours=_positive_int("PARAKH_RETENTION_ABANDONED_SCAN_HOURS", 24),
            retention_audit_days=_positive_int("PARAKH_RETENTION_AUDIT_DAYS", 365),
            retention_session_days=_positive_int("PARAKH_RETENTION_SESSION_DAYS", 30),
            retention_deletion_record_days=_positive_int("PARAKH_RETENTION_DELETION_RECORD_DAYS", 90),
            orphan_grace_hours=_positive_int("PARAKH_ORPHAN_GRACE_HOURS", 2),
            backup_retention_days=_positive_int("PARAKH_BACKUP_RETENTION_DAYS", 35),
        )


def _flag(name: str, *, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _positive_int(name: str, default: int) -> int:
    try:
        value = int(os.getenv(name, ""))
    except ValueError:
        return default
    return value if value > 0 else default
