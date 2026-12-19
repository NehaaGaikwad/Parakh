"""Small, explicit runtime configuration for the API skeleton."""

from __future__ import annotations

import os
from dataclasses import dataclass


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

    @classmethod
    def from_environment(cls) -> "Settings":
        database_url = os.getenv("PARAKH_DATABASE_URL")
        if database_url and database_url.startswith("postgres://"):
            database_url = "postgresql+psycopg://" + database_url.removeprefix("postgres://")
        configured_origins = os.getenv("PARAKH_WEB_ORIGINS", "")
        local_origins = ("http://127.0.0.1:5173", "http://localhost:5173")
        web_origins = tuple(origin.strip().rstrip("/") for origin in configured_origins.split(",") if origin.strip())
        off_base_url = os.getenv("PARAKH_OFF_BASE_URL", "https://world.openfoodfacts.org").strip().rstrip("/")
        try:
            off_timeout = float(os.getenv("PARAKH_OFF_TIMEOUT", "8"))
        except ValueError:
            off_timeout = 8.0
        return cls(
            environment=os.getenv("PARAKH_ENV", "development"),
            database_url=database_url if database_url else None,
            web_origins=tuple(dict.fromkeys((*local_origins, *web_origins))),
            off_base_url=off_base_url or "https://world.openfoodfacts.org",
            off_username=os.getenv("PARAKH_OFF_USERNAME") or None,
            off_password=os.getenv("PARAKH_OFF_PASSWORD") or None,
            off_user_agent=os.getenv("PARAKH_OFF_USER_AGENT", "Parakh/0.1 (food-label-intelligence; contact: local-development)").strip() or "Parakh/0.1",
            off_timeout=max(1.0, min(off_timeout, 60.0)),
        )
