"""Private object storage behind a driver-neutral interface."""

from __future__ import annotations

from ..config import Settings
from .base import (
    OBJECT_KINDS, InvalidObjectKey, ObjectExists, ObjectKind, ObjectNotFound, ObjectStore,
    StorageError, StoredEntry, new_object_key, validate_key,
)
from .local import LocalObjectStore


def build_store(settings: Settings) -> ObjectStore:
    """Pick the driver from configuration. Only 'local' exists; Settings rejects anything else."""
    if settings.storage_backend == "local":
        return LocalObjectStore(settings.storage_dir, signing_key=settings.storage_signing_key)
    raise ValueError(f"Unsupported storage backend: {settings.storage_backend}")


__all__ = [
    "OBJECT_KINDS", "InvalidObjectKey", "LocalObjectStore", "ObjectExists", "ObjectKind", "ObjectNotFound",
    "ObjectStore", "StorageError", "StoredEntry", "build_store", "new_object_key", "validate_key",
]
