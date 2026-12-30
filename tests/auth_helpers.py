"""Shared fixtures: in-memory database, real sessions, and an HTTP caller that sends cookie + CSRF."""

from __future__ import annotations

import sys
from asyncio import run
from dataclasses import dataclass
from pathlib import Path

from argon2 import PasswordHasher
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from parakh_api.auth import security, service  # noqa: E402
from parakh_api.auth.ratelimit import RateLimiter  # noqa: E402
from parakh_api.config import Settings  # noqa: E402
from parakh_api.main import app  # noqa: E402
from parakh_api.persistence.models import Base  # noqa: E402

PASSWORD = "correct horse battery staple"
ORIGIN = "http://localhost:5173"
# Cheap argon2 parameters keep the suite fast; production uses the library defaults.
security.password_hasher = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)


@dataclass
class Actor:
    user_id: object
    email: str
    token: str
    csrf: str

    def headers(self, *, csrf: bool = True, origin: str | None = ORIGIN) -> dict[str, str]:
        headers = {"Cookie": f"{app.state.settings.session_cookie_name}={self.token}"}
        if csrf:
            headers["X-CSRF-Token"] = self.csrf
        if origin:
            headers["Origin"] = origin
        return headers


def make_database():
    engine = create_engine("sqlite+pysqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    event.listen(engine, "connect", lambda connection, _: connection.execute("PRAGMA foreign_keys=ON"))
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine, expire_on_commit=False)


def install(factory, storage_dir=None, **settings_overrides) -> Settings:
    """Point the shared app at a fresh database, limiter, settings and (isolated) object store."""
    import dataclasses
    import tempfile

    from parakh_api.storage import build_store

    directory = str(storage_dir) if storage_dir else tempfile.mkdtemp(prefix="parakh-test-store-")
    settings = dataclasses.replace(Settings.from_environment(), storage_dir=directory, **settings_overrides)
    app.state.object_store = build_store(settings)
    app.state.session_factory = factory
    app.state.settings = settings
    app.state.rate_limiter = RateLimiter()
    return settings


def create_actor(factory, email: str, role: str = "user") -> Actor:
    with factory() as session:
        user = service.register_user(session, email=email, password=PASSWORD, role=role)
        token, row = service.create_session(session, user, app.state.settings, user_agent="tests")
        return Actor(user.id, user.email, token, row.csrf_token)


def call(method: str, path: str, *, actor: Actor | None = None, headers: dict | None = None, **kwargs):
    merged = dict(actor.headers()) if actor else {}
    merged.update(headers or {})

    async def send():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client:
            return await client.request(method, path, headers=merged, **kwargs)

    return run(send())
