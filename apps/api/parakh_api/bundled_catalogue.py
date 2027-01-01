"""Read-only India-first catalogue bundled with Parakh for discovery."""

from __future__ import annotations

import gzip
import html
import json
import unicodedata
from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from .aisles import AISLES, UNSORTED, aisle_for
from .catalogue import DiscoveryProduct
from .intelligence.health import measurement_unit, record_basis
from .nutrition import MeasurementBasis, NutritionObservation, normalize_nutrition


@dataclass(frozen=True, slots=True)
class BundledCatalogue:
    products: tuple[DiscoveryProduct, ...]
    attribution: str

    def match(self, query: str) -> list[DiscoveryProduct]:
        """All products containing every query word, best first."""
        # A barcode typed with or without leading zeros finds the same pack.
        terms = tuple(term.lstrip("0") if term.isdigit() and len(term) >= 8 else term for term in _fold(query).split())
        phrase = " ".join(terms)
        matches: list[tuple[tuple[object, ...], DiscoveryProduct]] = []
        for product in self.products:
            name, brand = _fold(product.name), _fold(product.brand or "")
            head = f"{brand} {name} {_fold(product.source_category or '')}"
            haystack = f"{head} {_fold(' '.join(product.ingredients))} {product.barcode}"
            if not all(term in haystack for term in terms):
                continue
            # Name/brand hits outrank ingredient-only hits; photographed and popular products come first.
            rank = (
                -sum(term in head for term in terms),
                -int(name.startswith(phrase) or brand.startswith(phrase)),
                -int(product.image_url is not None),
                -product.popularity,
                name,
            )
            matches.append((rank, product))
        return [product for _, product in sorted(matches, key=lambda item: item[0])]

    async def search(self, query: str, *, limit: int = 8) -> list[DiscoveryProduct]:
        return self.match(query)[:limit]

    def _filtered(self, query: str, aisle: str | None) -> list[DiscoveryProduct]:
        found = self.match(query) if query else list(self.products)
        if aisle:
            wanted = None if aisle == UNSORTED else aisle
            found = [product for product in found if product.aisle == wanted]
        return found

    def browse(self, query: str = "", *, aisle: str | None = None, sort: str = "popular", basis: str = "g", offset: int = 0, limit: int = 24) -> tuple[int, list[DiscoveryProduct]]:
        found = self._filtered(query, aisle)
        nutrient, _, direction = sort.partition("_")
        if sort in ("name", "name_desc"):
            found.sort(key=_popularity_key)
            # A stable sort keeps the tie order above in both directions.
            found.sort(key=lambda product: _fold(product.name), reverse=sort == "name_desc")
        elif direction:
            values = {product.barcode: _sort_value(product, nutrient, basis) for product in found}
            sign = -1 if direction == "desc" else 1
            found.sort(key=lambda product: (values[product.barcode] is None, sign * (values[product.barcode] or 0), _popularity_key(product)))
        elif sort == "popular" or not query:
            found.sort(key=_popularity_key)
        return len(found), found[offset : offset + limit]

    def ranked(self, query: str = "", *, aisle: str | None = None, sort: str = "popular", basis: str = "g") -> int | None:
        """How many matches have a value a nutrient sort can rank; None for other sorts."""
        nutrient, _, direction = sort.partition("_")
        if direction not in ("asc", "desc") or nutrient == "name":
            return None
        return sum(_sort_value(product, nutrient, basis) is not None for product in self._filtered(query, aisle))

    def aisle_counts(self, query: str = "") -> dict[str, int]:
        """Matches per aisle, including unsorted ones, for the filter chips."""
        return dict(Counter(product.aisle or UNSORTED for product in self._filtered(query, None)))

    def aisles(self) -> list[dict[str, object]]:
        counts = Counter(product.aisle for product in self.products if product.aisle)
        result = []
        for slug, label, _ in AISLES:
            if not counts[slug]:
                continue
            _, top = self.browse(aisle=slug, limit=1)
            result.append({"slug": slug, "label": label, "count": counts[slug], "image_url": top[0].thumbnail_url or top[0].image_url})
        return result

    async def find_by_barcode(self, barcode: str) -> DiscoveryProduct | None:
        return next((product for product in self.products if product.barcode == barcode), None)


def _popularity_key(product: DiscoveryProduct) -> tuple[object, ...]:
    """Photographed Indian barcodes first, then Open Food Facts scan counts. The barcode settles ties."""
    barcode = product.barcode or ""
    return (product.image_url is None, not barcode.startswith("890"), -product.popularity, _fold(product.name), barcode)


def _sort_value(product: DiscoveryProduct, nutrient: str, basis: str) -> float | None:
    """A usable value on the requested basis. Missing, disputed and unknown-basis values are never ranked."""
    item = next((observation for observation in product.nutrition if observation.nutrient_id == nutrient), None)
    if item is None or not item.usable:
        return None
    actual = record_basis(product.name, product.source_category, product.quantity, product.aisle, product.nutrition)
    wanted = MeasurementBasis.PER_100_ML if basis == "ml" else MeasurementBasis.PER_100_G
    return float(item.value) if actual is wanted else None


# The same names and ingredient lists are folded for every search, so the results are kept.
@lru_cache(maxsize=50_000)
def _fold(value: str) -> str:
    """Case-, accent- and punctuation-insensitive form used for matching."""
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return " ".join("".join(char if char.isalnum() else " " for char in decomposed if not unicodedata.combining(char)).split())


def _tidy_name(name: str) -> str:
    """Community entries are often typed in one case; mixed-case names are left as written."""
    name = " ".join(name.split())
    if name.islower() or (name.isupper() and len(name) > 4):
        return " ".join(word[:1].upper() + word[1:].lower() for word in name.split(" "))
    return name


def _clean_text(value: str) -> str:
    """Decode HTML entities and drop the underscores the provider uses to mark allergens."""
    return " ".join(html.unescape(value).replace("_", "").split())


def _legible(value: str | None) -> str | None:
    return value if value and "\ufffd" not in value else None


def _quantity(value: str | None) -> str | None:
    """A bare number is not a pack size."""
    return value if value and any(char.isalpha() for char in value) else None


def _load_json(path: Path) -> dict:
    try:
        opener = gzip.open if path.suffix == ".gz" else open
        with opener(path, "rt", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _nutrition(nutriments: dict, detail: dict, added: dict, retrieved_at: datetime) -> tuple[NutritionObservation, ...]:
    basis = MeasurementBasis.PER_100_ML if measurement_unit(detail.get("quantity"), detail.get("nutrition_data_per")) == "ml" else MeasurementBasis.PER_100_G
    extra = added.get("nutriments", {})
    nutriments = {**nutriments, **extra}
    estimated = tuple(f"{key}" for key in added.get("estimated", ()))
    observations = normalize_nutrition(nutriments, provider="open_food_facts", retrieved_at=retrieved_at, basis=basis, estimated=estimated)
    if not extra:
        return observations
    fetched = datetime.fromisoformat(added["retrieved_at"])
    return tuple(replace(item, retrieved_at=fetched) if item.original_field in extra else item for item in observations)


def _product(row: dict, detail: dict, fallback_image: str | None, source: dict, retrieved_at: datetime, added: dict) -> DiscoveryProduct:
    barcode = row["barcode"]
    # The seed cannot tell "zero" from "not supplied", so its zeros are dropped; detailed values keep real zeros.
    nutriments = detail.get("nutriments") or {key: value for key, value in (row.get("nutrition") or {}).items() if value != 0}
    text = detail.get("ingredients_text")
    raw_ingredients = [text] if text else [item for item in row.get("ingredients", []) if isinstance(item, str)]
    ingredients = tuple(cleaned for item in raw_ingredients if (cleaned := _clean_text(item)))
    nutriments = {key: int(value) if isinstance(value, float) and value.is_integer() else value for key, value in nutriments.items()}
    category = row.get("category")
    return DiscoveryProduct(
        name=_tidy_name(html.unescape(row["name"])),
        barcode=barcode,
        brand=_legible(row.get("brand")) or _legible(detail.get("brand")),
        source_category=category,
        provider_product_id=barcode,
        source_locator=f"https://world.openfoodfacts.org/product/{barcode}",
        source_title=source["title"],
        retrieved_at=retrieved_at,
        catalogue_tier="bundled_india",
        ingredients=ingredients,
        nutrition=_nutrition(nutriments, detail, added, retrieved_at),
        allergens=tuple(detail.get("allergens") or (item for item in row.get("allergens", []) if isinstance(item, str) and item.strip())),
        image_url=detail.get("image_url") or fallback_image or row.get("image_url"),
        thumbnail_url=detail.get("thumbnail_url"),
        ingredients_image_url=detail.get("ingredients_image_url"),
        nutrition_image_url=detail.get("nutrition_image_url"),
        quantity=_quantity(detail.get("quantity")),
        serving_size=detail.get("serving_size"),
        additives=tuple(detail.get("additives") or ()),
        aisle=aisle_for(category, row["name"], tuple(detail.get("categories") or ())),
        popularity=int(detail.get("popularity") or 0),
    )


@lru_cache(maxsize=1)
def load_bundled_catalogue() -> BundledCatalogue:
    path = Path(__file__).resolve().parents[3] / "data" / "seeds" / "openfoodfacts-india.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    details = _load_json(path.with_name("openfoodfacts-india-details.json.gz"))
    detailed = details.get("products", {})
    images = _load_json(path.parents[1] / "enrichment" / "openfoodfacts-india-images.json").get("images", {})
    added = _load_json(path.with_name("openfoodfacts-india-product-extras.json.gz")).get("products", {})
    source = payload["source"]
    seeded_at = datetime.fromisoformat(source["retrieved_at"])
    detailed_at = datetime.fromisoformat(details["retrieved_at"]) if details.get("retrieved_at") else seeded_at
    products = tuple(
        _product(
            row,
            detailed.get(row["barcode"], {}),
            (images.get(row["barcode"]) or {}).get("image_url"),
            source,
            detailed_at if row["barcode"] in detailed else seeded_at,
            added.get(row["barcode"], {}),
        )
        for row in payload["products"]
        if row.get("name") and row.get("barcode")
    )
    return BundledCatalogue(products=products, attribution=source["attribution"])
