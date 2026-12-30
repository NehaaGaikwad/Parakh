"""Run retention and clean-up. Schedule this (cron, Render cron job, systemd timer) at least hourly.

    python scripts/run_maintenance.py            # prints a JSON report, exits 1 if any step failed

Steps: retry unfinished account deletions, expire images past retention, remove abandoned scans,
reconcile orphaned/missing files, purge old sessions, audit events and deletion records.
It is idempotent and safe to run concurrently with the API.
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from parakh_api.config import Settings  # noqa: E402
from parakh_api.persistence.database import session_factory_for  # noqa: E402
from parakh_api.privacy.retention import run_maintenance  # noqa: E402
from parakh_api.storage import build_store  # noqa: E402


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    settings = Settings.from_environment()
    if not settings.database_url:
        print("PARAKH_DATABASE_URL is not set.", file=sys.stderr)
        return 2
    report = run_maintenance(session_factory_for(settings.database_url), build_store(settings), settings)
    print(json.dumps(report, indent=2, default=str))
    return 1 if report["failures"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
