"""Fetch images and full label details for the bundled India catalogue from Open Food Facts.

Barcodes are requested in batches from the public search service and written to a
compressed sidecar next to the seed. Re-running resumes where it stopped; use
``--refresh`` to fetch everything again. Data is ODbL; photos are CC BY-SA.
"""

from __future__ import annotations

import argparse
import gzip
import json
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

SEEDS = Path(__file__).resolve().parents[1] / "data" / "seeds"
SEED = SEEDS / "openfoodfacts-india.json"
OUT = SEEDS / "openfoodfacts-india-details.json.gz"
ENDPOINT = "https://search.openfoodfacts.org/search"
USER_AGENT = "Parakh/0.1 (catalogue enrichment)"
FIELDS = (
    "code,product_name,product_name_en,brands,quantity,serving_size,image_front_url,image_front_small_url,"
    "image_ingredients_url,image_nutrition_url,ingredients_text_en,ingredients_text,nutriments,"
    "nutrition_data_per,allergens,additives,categories,unique_scans_n"
)
NUTRIENTS = (
    "energy-kcal_100g", "energy-kj_100g", "proteins_100g", "carbohydrates_100g", "sugars_100g",
    "added-sugars_100g", "fat_100g", "saturated-fat_100g", "trans-fat_100g", "fiber_100g",
    "sodium_100g", "salt_100g",
)


def tags(value: object) -> list[str]:
    """'en:e322' / ['en:milk'] -> readable, de-duplicated values."""
    items = value.split(",") if isinstance(value, str) else value if isinstance(value, list) else []
    cleaned = (str(item).split(":", 1)[-1].replace("-", " ").strip() for item in items)
    return list(dict.fromkeys(item for item in cleaned if item))


def compact(hit: dict) -> dict:
    nutriments = hit.get("nutriments") or {}
    brands = tags(hit.get("brands"))
    record = {
        "name": hit.get("product_name_en") or hit.get("product_name"),
        "brand": brands[0] if brands else None,
        "quantity": hit.get("quantity"),
        "serving_size": hit.get("serving_size"),
        "image_url": hit.get("image_front_url"),
        "thumbnail_url": hit.get("image_front_small_url"),
        "ingredients_image_url": hit.get("image_ingredients_url"),
        "nutrition_image_url": hit.get("image_nutrition_url"),
        "ingredients_text": hit.get("ingredients_text_en") or hit.get("ingredients_text"),
        "nutriments": {key: nutriments[key] for key in NUTRIENTS if isinstance(nutriments.get(key), (int, float))},
        "nutrition_data_per": hit.get("nutrition_data_per"),
        "allergens": tags(hit.get("allergens")),
        "additives": [code.upper().replace(" ", "") for code in tags(hit.get("additives"))],
        "categories": tags(hit.get("categories")),
        "popularity": hit.get("unique_scans_n") or 0,
    }
    return {key: value for key, value in record.items() if value not in (None, "", [], {})}


def fetch(codes: list[str]) -> list[dict]:
    query = f"code:({' OR '.join(codes)})"
    url = f"{ENDPOINT}?{urlencode({'q': query, 'page_size': len(codes), 'fields': FIELDS})}"
    for attempt in range(5):
        try:
            with urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=60) as response:  # noqa: S310
                return json.load(response)["hits"]
        except (OSError, ValueError, KeyError) as exc:
            print(f"  retry {attempt + 1}: {type(exc).__name__} {exc}", flush=True)
            time.sleep(5 * 2**attempt)
    raise RuntimeError("Open Food Facts search kept failing; run again later to resume.")


def save(state: dict) -> None:
    temporary = OUT.with_suffix(".tmp")
    with gzip.open(temporary, "wt", encoding="utf-8") as handle:
        json.dump(state, handle, ensure_ascii=False, separators=(",", ":"))
    temporary.replace(OUT)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=int, default=80)
    parser.add_argument("--pause", type=float, default=3.0)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()

    barcodes = [row["barcode"] for row in json.loads(SEED.read_text(encoding="utf-8"))["products"] if str(row.get("barcode", "")).isdigit()]
    state: dict = {"products": {}, "missing": []}
    if OUT.exists() and not args.refresh:
        with gzip.open(OUT, "rt", encoding="utf-8") as handle:
            state = json.load(handle)
    done = set(state["products"]) | set(state["missing"])
    pending = [code for code in dict.fromkeys(barcodes) if code not in done]
    for start in range(0, len(pending), args.batch):
        codes = pending[start : start + args.batch]
        found = {hit["code"]: compact(hit) for hit in fetch(codes) if hit.get("code") in codes}
        state["products"].update(found)
        state["missing"].extend(code for code in codes if code not in found)
        state["retrieved_at"] = datetime.now(UTC).isoformat()
        save(state)
        print(f"{start + len(codes)}/{len(pending)} requested, {len(state['products'])} found", flush=True)
        time.sleep(args.pause)
    with_image = sum(1 for record in state["products"].values() if record.get("image_url"))
    print(f"Done: {len(barcodes)} barcodes, {len(state['products'])} detailed, {with_image} with a front photo.")


if __name__ == "__main__":
    main()
