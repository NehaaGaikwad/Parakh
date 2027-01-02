"""Send due diet reminders once. For a cron job where the API is not always running.

    python scripts/run_diet_reminders.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from parakh_api.config import Settings  # noqa: E402
from parakh_api.diet.reminders import run_due  # noqa: E402
from parakh_api.persistence.database import session_factory_for  # noqa: E402

if __name__ == "__main__":
    url = Settings.from_environment().database_url
    if not url:
        raise SystemExit("PARAKH_DATABASE_URL is not set.")
    print(f"{run_due(session_factory_for(url))} notifications sent")
