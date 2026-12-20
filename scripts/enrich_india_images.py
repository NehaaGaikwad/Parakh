"""Resumable, non-destructive Open Food Facts image metadata enrichment.

Writes provider-declared image URLs to a separate sidecar file. Review the report
before merging any metadata into a seed release.
"""
from __future__ import annotations
import argparse, asyncio, json, sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))
from parakh_api.catalogue import CatalogueUnavailableError, OpenFoodFactsProvider  # noqa: E402
from parakh_api.config import Settings  # noqa: E402

SEED = ROOT / "data" / "seeds" / "openfoodfacts-india.json"
OUT = ROOT / "data" / "enrichment" / "openfoodfacts-india-images.json"
REPORT = ROOT / "docs" / "research" / "image-enrichment-report.json"

async def main(limit: int, pause: float, retry_failures: bool) -> None:
    rows = json.loads(SEED.read_text(encoding="utf-8"))["products"]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    existing = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"images": {}, "missing": [], "failures": []}
    # Provider outages are transient: retry prior failures on the next run. Only
    # confirmed images and confirmed missing products are terminal states.
    known = set(existing["images"]) | set(existing["missing"])
    if not retry_failures:
        known |= {item["barcode"] for item in existing["failures"] if isinstance(item, dict) and isinstance(item.get("barcode"), str)}
    settings = Settings.from_environment()
    provider = OpenFoodFactsProvider(base_url=settings.off_base_url, username=settings.off_username, password=settings.off_password, user_agent=settings.off_user_agent, timeout=settings.off_timeout)
    processed = 0
    consecutive_failures = 0
    for row in rows:
        barcode = row.get("barcode")
        if not isinstance(barcode, str) or barcode in known: continue
        try:
            product = await provider.find_by_barcode(barcode)
            if product and product.image_url:
                existing["images"][barcode] = {"image_url": product.image_url, "source": product.source_locator, "retrieved_at": datetime.now(UTC).isoformat()}
                consecutive_failures = 0
            else:
                existing["missing"].append(barcode)
                consecutive_failures = 0
        except CatalogueUnavailableError:
            existing["failures"] = [item for item in existing["failures"] if item.get("barcode") != barcode]
            existing["failures"].append({"barcode": barcode, "reason": "provider_unavailable", "retrieved_at": datetime.now(UTC).isoformat()})
            consecutive_failures += 1
        processed += 1
        OUT.write_text(json.dumps(existing, indent=2), encoding="utf-8")
        if limit and processed >= limit: break
        await asyncio.sleep(min(60.0, pause * (2 ** min(consecutive_failures, 5))))
    report = {"generated_at": datetime.now(UTC).isoformat(), "processed_this_run": processed, "verified_images": len(existing["images"]), "missing_images": len(existing["missing"]), "failures": len(existing["failures"]), "sidecar": str(OUT.relative_to(ROOT))}
    REPORT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="0 processes every not-yet-recorded barcode")
    parser.add_argument("--pause", type=float, default=2.0, help="Seconds between provider requests; increase after a 429 response")
    parser.add_argument("--retry-failures", action="store_true", help="Retry prior transient provider failures with exponential backoff")
    args = parser.parse_args()
    asyncio.run(main(args.limit, args.pause, args.retry_failures))
