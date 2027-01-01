"""Fetch added sugars and trans fat for the bundled catalogue from Open Food Facts product records.

The search service used by ``fetch_catalogue_details.py`` does not return
``added-sugars`` or ``trans-fat``, so each product record is read once. Only what the provider
holds is stored, including its modifier (``~`` marks an estimate, which the
application does not treat as a label value). Resumable; data is ODbL.
"""

from __future__ import annotations

import argparse
import gzip
import json
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

SEEDS = Path(__file__).resolve().parents[1] / "data" / "seeds"
DETAILS = SEEDS / "openfoodfacts-india-details.json.gz"
OUT = SEEDS / "openfoodfacts-india-product-extras.json.gz"
URL = "https://world.openfoodfacts.org/api/v2/product/{}.json?fields=nutriments"
FIELDS = ("added-sugars_100g", "trans-fat_100g")
USER_AGENT = "Parakh/0.1 (catalogue enrichment)"


def load(path: Path) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        return json.load(handle)


def save(state: dict) -> None:
    temporary = OUT.with_suffix(".tmp")
    with gzip.open(temporary, "wt", encoding="utf-8") as handle:
        json.dump(state, handle, separators=(",", ":"))
    temporary.replace(OUT)


def fetch(code: str) -> dict | None:
    """The record's extra fields ({} if it has none); None if it could not be read."""
    for attempt in range(5):
        try:
            with urlopen(Request(URL.format(code), headers={"User-Agent": USER_AGENT}), timeout=30) as response:  # noqa: S310
                nutriments = (json.load(response).get("product") or {}).get("nutriments") or {}
            break
        except HTTPError as exc:
            if exc.code == 404:
                return {}
            time.sleep(30 * 2**attempt)
        except (OSError, ValueError):
            time.sleep(5 * 2**attempt)
    else:
        return None
    found = {key: nutriments[key] for key in FIELDS if isinstance(nutriments.get(key), (int, float))}
    if not found:
        return {}
    record: dict = {"nutriments": found, "retrieved_at": datetime.now(UTC).isoformat()}
    estimated = [key for key in found if nutriments.get(key.replace("_100g", "_modifier"))]
    if estimated:
        record["estimated"] = estimated
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pause", type=float, default=1.0)
    parser.add_argument("--first", nargs="*", default=[], help="barcodes to read before the rest")
    args = parser.parse_args()

    products = load(DETAILS)["products"]
    state = load(OUT) if OUT.exists() else {"products": {}}
    pending = sorted((code for code in products if code not in state["products"]), key=lambda code: (code not in args.first, -products[code].get("popularity", 0)))
    failures = 0
    for index, code in enumerate(pending, 1):
        record = fetch(code)
        if record is None:
            failures += 1
            if failures >= 3:
                print("Open Food Facts keeps refusing; run again later to resume.", flush=True)
                break
            continue
        failures = 0
        state["products"][code] = record
        if index % 25 == 0 or index == len(pending):
            save(state)
            found = sum(1 for item in state["products"].values() if item)
            print(f"{index}/{len(pending)} read, {found} with extra values", flush=True)
        time.sleep(args.pause)
    save(state)
    print("Done.", flush=True)


if __name__ == "__main__":
    main()
