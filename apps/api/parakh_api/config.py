"""Small, explicit runtime configuration for the API skeleton."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Settings:
    environment: str
    database_url: str | None

    @classmethod
    def from_environment(cls) -> "Settings":
        database_url = os.getenv("PARAKH_DATABASE_URL")
        return cls(
            environment=os.getenv("PARAKH_ENV", "development"),
            database_url=database_url if database_url else None,
        )
