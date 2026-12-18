"""Small, explicit runtime configuration for the API skeleton."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Settings:
    environment: str
    database_url: str | None
    web_origins: tuple[str, ...]

    @classmethod
    def from_environment(cls) -> "Settings":
        database_url = os.getenv("PARAKH_DATABASE_URL")
        if database_url and database_url.startswith("postgres://"):
            database_url = "postgresql+psycopg://" + database_url.removeprefix("postgres://")
        configured_origins = os.getenv("PARAKH_WEB_ORIGINS", "")
        local_origins = ("http://127.0.0.1:5173", "http://localhost:5173")
        web_origins = tuple(origin.strip().rstrip("/") for origin in configured_origins.split(",") if origin.strip())
        return cls(
            environment=os.getenv("PARAKH_ENV", "development"),
            database_url=database_url if database_url else None,
            web_origins=tuple(dict.fromkeys((*local_origins, *web_origins))),
        )
