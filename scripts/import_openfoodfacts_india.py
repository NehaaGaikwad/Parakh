"""Convert the approved OpenLabel India snapshot into Parakh's attributed seed format."""

from __future__ import annotations

import json
import re
from pathlib import Path


SOURCE = Path(r"C:\tmp\parakh-openlabel-research\src\data\off\off-india.data.ts")
TARGET = Path(__file__).resolve().parents[1] / "data" / "seeds" / "openfoodfacts-india.json"


def main() -> None:
    source = SOURCE.read_text(encoding="utf-8")
    match = re.search(r'OFF_INDIA_DATA\s*=\s*("(?:[^"\\]|\\.)*")\s*;', source, re.DOTALL)
    if match is None:
        raise RuntimeError("Could not locate OFF_INDIA_DATA in the approved snapshot.")
    products = json.loads(json.loads(match.group(1)))
    payload = {
        "schema_version": 1,
        "source": {
            "provider": "open_food_facts",
            "title": "Open Food Facts India product snapshot",
            "locator": "https://world.openfoodfacts.org/",
            "license": "ODbL-1.0",
            "attribution": "Data © Open Food Facts contributors, ODbL licensed.",
            "retrieved_at": "2026-12-18T00:00:00+00:00",
            "upstream_snapshot": "armaanux/openlabel OFF_INDIA_VERSION 2",
        },
        "products": products,
    }
    TARGET.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Imported {len(products)} products into {TARGET}.")


if __name__ == "__main__":
    main()
