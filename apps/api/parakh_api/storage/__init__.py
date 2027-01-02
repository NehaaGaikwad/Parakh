"""Private object storage behind a driver-neutral interface."""

from __future__ import annotations

from ..config import Settings
from .base import (
    OBJECT_KINDS, InvalidObjectKey, ObjectExists, ObjectKind, ObjectNotFound, ObjectStore,
    StorageError, StoredEntry, new_object_key, validate_key,
)
from .database import DatabaseObjectStore
from .local import LocalObjectStore


def build_store(settings: Settings, factory=None) -> ObjectStore:
    """Pick the driver from configuration. Settings rejects anything but 'local' and 'database'."""
    if settings.storage_backend == "database":
        if factory is None:
            raise ValueError("Database storage needs PARAKH_DATABASE_URL.")
        return DatabaseObjectStore(factory, signing_key=settings.storage_signing_key)
    if settings.storage_backend == "local":
        return LocalObjectStore(settings.storage_dir, signing_key=settings.storage_signing_key)
    raise ValueError(f"Unsupported storage backend: {settings.storage_backend}")


__all__ = [
    "OBJECT_KINDS", "DatabaseObjectStore", "InvalidObjectKey", "LocalObjectStore", "ObjectExists", "ObjectKind", "ObjectNotFound",
    "ObjectStore", "StorageError", "StoredEntry", "build_store", "new_object_key", "validate_key",
]
