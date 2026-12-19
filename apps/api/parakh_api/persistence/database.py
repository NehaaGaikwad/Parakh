"""Small SQLAlchemy session boundary for persisted review resources."""

from __future__ import annotations

from collections.abc import Generator

from fastapi import Request
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from ..errors import ApiError


def session_factory_for(database_url: str) -> sessionmaker[Session]:
    engine = create_engine(database_url, pool_pre_ping=True)
    return sessionmaker(bind=engine, expire_on_commit=False)


def database_session(request: Request) -> Generator[Session, None, None]:
    factory: sessionmaker[Session] | None = getattr(request.app.state, "session_factory", None)
    if factory is None:
        raise ApiError(
            status_code=503,
            code="database_not_configured",
            message="Persisted label review is unavailable because the database is not configured.",
        )
    session = factory()
    try:
        yield session
    finally:
        session.close()
