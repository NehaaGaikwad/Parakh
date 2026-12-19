"""Read-only India-first catalogue bundled with Parakh for discovery."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from .catalogue import DiscoveryProduct
from .nutrition import normalize_nutrition


@dataclass(frozen=True, slots=True)
class BundledCatalogue:
    products: tuple[DiscoveryProduct, ...]
    attribution: str

    async def search(self, query: str, *, limit: int = 8) -> list[DiscoveryProduct]:
        terms = tuple(term for term in query.casefold().split() if term)
        matches: list[tuple[int, DiscoveryProduct]] = []
        for product in self.products:
            haystack = " ".join((*filter(None, (product.name, product.brand, product.source_category)), *product.ingredients)).casefold()
            score = sum(term in haystack for term in terms)
            if score == len(terms):
                starts = product.name.casefold().startswith(query.casefold())
                matches.append((score * 10 + int(starts), product))
        return [product for _, product in sorted(matches, key=lambda item: (-item[0], item[1].name))[:limit]]

    async def find_by_barcode(self, barcode: str) -> DiscoveryProduct | None:
        return next((product for product in self.products if product.barcode == barcode), None)


@lru_cache(maxsize=1)
def load_bundled_catalogue() -> BundledCatalogue:
    path = Path(__file__).resolve().parents[3] / "data" / "seeds" / "openfoodfacts-india.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    enrichment_path = path.parents[1] / "enrichment" / "openfoodfacts-india-images.json"
    try:
        enrichment = json.loads(enrichment_path.read_text(encoding="utf-8")) if enrichment_path.exists() else {}
        verified_images = enrichment.get("images", {}) if isinstance(enrichment, dict) else {}
    except (OSError, json.JSONDecodeError):
        verified_images = {}
    source = payload["source"]
    retrieved_at = datetime.fromisoformat(source["retrieved_at"])
    products = tuple(
        DiscoveryProduct(
            name=row["name"],
            barcode=row["barcode"],
            brand=row.get("brand"),
            source_category=row.get("category"),
            provider_product_id=row["barcode"],
            source_locator=f"https://world.openfoodfacts.org/product/{row['barcode']}",
            source_title=source["title"],
            retrieved_at=retrieved_at,
            catalogue_tier="bundled_india",
            ingredients=tuple(item for item in row.get("ingredients", []) if isinstance(item, str) and item.strip()),
            nutrition=normalize_nutrition(row.get("nutrition"), provider="open_food_facts", retrieved_at=retrieved_at),
            allergens=tuple(item for item in row.get("allergens", []) if isinstance(item, str) and item.strip()),
            image_url=(verified_images.get(row["barcode"], {}).get("image_url") if isinstance(verified_images.get(row["barcode"]), dict) else None) or (row.get("image_url") if isinstance(row.get("image_url"), str) else None),
        )
        for row in payload["products"]
        if row.get("name") and row.get("barcode")
    )
    return BundledCatalogue(products=products, attribution=source["attribution"])
