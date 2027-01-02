"""Local-filesystem object store for development, tests and single-host deployments.

Files live under a root directory that must be outside any publicly served path. The API
is the only reader. This is not assumed to be the production backend; an S3-compatible
driver can implement the same `ObjectStore` protocol without touching business logic.
"""

from __future__ import annotations

import os
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

from .base import KEY_PATTERN, InvalidObjectKey, ObjectExists, ObjectNotFound, StoredEntry, validate_key
from .signing import SignedLinks


class LocalObjectStore(SignedLinks):
    def __init__(self, root: str | Path, *, signing_key: str, clock=time.time) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        super().__init__(signing_key=signing_key, clock=clock)

    def _path(self, key: str) -> Path:
        validate_key(key)
        path = (self.root / key).resolve()
        # Defence in depth: the key regex already forbids separators and dots, so this should be unreachable.
        if not path.is_relative_to(self.root) or path == self.root:
            raise InvalidObjectKey("Object key escapes the storage root.")
        return path

    def put(self, key: str, data: bytes) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            raise ObjectExists("An object with this key already exists.") from None
        try:
            with os.fdopen(handle, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        except BaseException:
            path.unlink(missing_ok=True)  # never leave a partial file behind
            raise

    def get(self, key: str) -> bytes:
        try:
            return self._path(key).read_bytes()
        except FileNotFoundError:
            raise ObjectNotFound("Object not found.") from None

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def delete(self, key: str) -> bool:
        try:
            self._path(key).unlink()
            return True
        except FileNotFoundError:
            return False

    def list_entries(self) -> Iterator[StoredEntry]:
        for path in self.root.rglob("*"):
            if not path.is_file():
                continue
            key = path.relative_to(self.root).as_posix()
            if not KEY_PATTERN.fullmatch(key):
                continue  # foreign files are never ours to delete
            info = path.stat()
            yield StoredEntry(key, info.st_size, datetime.fromtimestamp(info.st_mtime, UTC))
