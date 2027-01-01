"""Recorded differences between a catalogue record and its pack photos.

An annotation only: provider values are never changed by it. Keyed by barcode, so
it cannot attach to another product.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

PATH = Path(__file__).resolve().parents[3] / "data" / "reviews" / "label-checks.json"


@lru_cache(maxsize=1)
def _checks() -> dict[str, dict]:
    try:
        return json.loads(PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def label_check(barcode: str | None) -> dict | None:
    return _checks().get(barcode or "")
