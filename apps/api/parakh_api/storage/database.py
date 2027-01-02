"""Object store that keeps files in the application database, for hosts without a persistent disk.

Suited to small volumes such as label photos under a per-user quota. Access links are
signed exactly as for the local driver.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from ..persistence.models import FileBlobModel
from .base import ObjectExists, ObjectNotFound, StoredEntry, validate_key
from .signing import SignedLinks


class DatabaseObjectStore(SignedLinks):
    def __init__(self, factory: sessionmaker[Session], *, signing_key: str, clock=None) -> None:
        super().__init__(signing_key=signing_key, **({"clock": clock} if clock else {}))
        self._factory = factory

    def put(self, key: str, data: bytes) -> None:
        validate_key(key)
        with self._factory() as session:
            session.add(FileBlobModel(key=key, data=data, size=len(data), created_at=datetime.now(UTC)))
            try:
                session.commit()
            except IntegrityError:
                raise ObjectExists("An object with this key already exists.") from None

    def get(self, key: str) -> bytes:
        with self._factory() as session:
            data = session.scalar(select(FileBlobModel.data).where(FileBlobModel.key == validate_key(key)))
        if data is None:
            raise ObjectNotFound("Object not found.")
        return data

    def exists(self, key: str) -> bool:
        with self._factory() as session:
            return bool(session.scalar(select(func.count()).select_from(FileBlobModel).where(FileBlobModel.key == validate_key(key))))

    def delete(self, key: str) -> bool:
        with self._factory() as session:
            removed = session.execute(delete(FileBlobModel).where(FileBlobModel.key == validate_key(key))).rowcount
            session.commit()
        return bool(removed)

    def list_entries(self) -> Iterator[StoredEntry]:
        with self._factory() as session:
            rows = session.execute(select(FileBlobModel.key, FileBlobModel.size, FileBlobModel.created_at)).all()
        for key, size, created in rows:
            yield StoredEntry(key, size, created if created.tzinfo else created.replace(tzinfo=UTC))
