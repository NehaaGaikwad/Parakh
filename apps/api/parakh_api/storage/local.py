"""Local-filesystem object store for development, tests and single-host deployments.

Files live under a root directory that must be outside any publicly served path. The API
is the only reader. This is not assumed to be the production backend; an S3-compatible
driver can implement the same `ObjectStore` protocol without touching business logic.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import os
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

from .base import KEY_PATTERN, InvalidObjectKey, ObjectExists, ObjectNotFound, StoredEntry, validate_key


class LocalObjectStore:
    def __init__(self, root: str | Path, *, signing_key: str, clock=time.time) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        if len(signing_key) < 16:
            raise ValueError("The storage signing key is too short.")
        self._key = signing_key.encode()
        self._clock = clock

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

    # --- short-lived access URLs (HMAC-signed, bound to a database object id) ---
    def _sign(self, payload: bytes) -> str:
        return base64.urlsafe_b64encode(hmac.new(self._key, payload, hashlib.sha256).digest()).rstrip(b"=").decode()

    def access_url(self, key: str, *, subject: str, expires_in: int) -> str:
        validate_key(key)
        payload = json.dumps({"s": subject, "e": int(self._clock()) + int(expires_in)}, separators=(",", ":")).encode()
        body = base64.urlsafe_b64encode(payload).rstrip(b"=").decode()
        return f"/media/{body}.{self._sign(payload)}"

    def verify_access_token(self, token: str) -> str | None:
        try:
            body, signature = token.split(".", 1)
            payload = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
            if not hmac.compare_digest(self._sign(payload), signature):
                return None
            data = json.loads(payload)
            if not isinstance(data, dict) or int(data["e"]) < int(self._clock()):
                return None
            return str(data["s"])
        except (ValueError, KeyError, TypeError, binascii.Error):
            return None
