"""Source-aware discovery adapter for Open Food Facts.

Catalogue records are discovery/enrichment data only. They are never converted
to reviewed Parakh facts by this module.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from .nutrition import MeasurementBasis, NutritionObservation, normalize_nutrition

logger = logging.getLogger("parakh.catalogue")


class CatalogueUnavailableError(Exception):
    """The provider could not be reached or returned an invalid response."""


class CatalogueProductNotFoundError(Exception):
    """The remote provider confirmed that a product barcode is unknown."""


@dataclass(frozen=True, slots=True)
class DiscoveryProduct:
    name: str
    barcode: str | None
    brand: str | None
    source_category: str | None
    provider_product_id: str
    source_locator: str
    retrieved_at: datetime
    source_title: str = "Open Food Facts catalogue record"
    catalogue_tier: str = "live_fallback"
    ingredients: tuple[str, ...] = ()
    nutrition: tuple[NutritionObservation, ...] = ()
    allergens: tuple[str, ...] = ()
    image_url: str | None = None
    thumbnail_url: str | None = None
    ingredients_image_url: str | None = None
    nutrition_image_url: str | None = None
    quantity: str | None = None
    serving_size: str | None = None
    additives: tuple[str, ...] = ()
    aisle: str | None = None
    popularity: int = 0


class CatalogueProvider(Protocol):
    async def search(self, query: str, *, limit: int = 8) -> list[DiscoveryProduct]: ...

    async def find_by_barcode(self, barcode: str) -> DiscoveryProduct | None: ...


class OpenFoodFactsProvider:
    """Minimal HTTP adapter with a small, stable response surface."""

    base_url = "https://world.openfoodfacts.org"
    search_url = "https://search.openfoodfacts.org/search"
    user_agent = "Parakh/0.1 (food-label-intelligence; contact: local-development)"

    def __init__(self, *, base_url: str | None = None, username: str | None = None, password: str | None = None, user_agent: str | None = None, timeout: float = 8) -> None:
        self.base_url = (base_url or self.base_url).rstrip("/")
        self.username = username
        self.password = password
        self.user_agent = user_agent or self.user_agent
        self.timeout = max(1.0, min(timeout, 60.0))

    @property
    def uses_staging_auth(self) -> bool:
        host = (urlparse(self.base_url).hostname or "").casefold()
        return host.endswith("openfoodfacts.net")

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json", "User-Agent": self.user_agent}
        if self.uses_staging_auth and self.username and self.password:
            token = base64.b64encode(f"{self.username}:{self.password}".encode("utf-8")).decode("ascii")
            headers["Authorization"] = f"Basic {token}"
        return headers

    async def search(self, query: str, *, limit: int = 8) -> list[DiscoveryProduct]:
        if self.base_url == OpenFoodFactsProvider.base_url:
            products = await self._search_service(query, limit)
        else:
            payload = await self._get_json(f"/cgi/search.pl?search_terms={quote(query)}&search_simple=1&json=1&page_size={limit}")
            products = payload.get("products")
        if not isinstance(products, list):
            raise CatalogueUnavailableError("The catalogue returned an unexpected search response.")
        retrieved_at = datetime.now(UTC)
        return [product for raw in products if (product := self._to_product(raw, retrieved_at)) is not None]

    async def _search_service(self, query: str, limit: int) -> list[dict[str, Any]]:
        """Open Food Facts full-text service, restricted to products sold in India."""
        terms = " ".join(re.findall(r"\w+", query))
        if not terms:
            return []
        lucene = f'{terms} countries_tags:"en:india"'
        url = f"{self.search_url}?q={quote(lucene)}&page_size={limit}&langs=en"
        hits = (await self._get_json(url, absolute=True)).get("hits")
        if not isinstance(hits, list):
            raise CatalogueUnavailableError("The catalogue returned an unexpected search response.")
        return [self._from_search_hit(hit) for hit in hits if isinstance(hit, dict)]

    @staticmethod
    def _from_search_hit(hit: dict[str, Any]) -> dict[str, Any]:
        """The search service returns lists where the product API returns strings."""
        row = dict(hit)
        for key in ("brands", "categories"):
            if isinstance(row.get(key), list):
                row[key] = ", ".join(str(item).split(":", 1)[-1] for item in row[key]) or None
        if isinstance(row.get("allergens"), str):
            row["allergens_tags"] = [item for item in row["allergens"].split(",") if item]
        return row

    async def find_by_barcode(self, barcode: str) -> DiscoveryProduct | None:
        try:
            payload = await self._get_json(f"/api/v2/product/{quote(barcode)}.json")
        except CatalogueProductNotFoundError:
            return None
        if payload.get("status") == 0:
            return None
        product = self._to_product(payload.get("product"), datetime.now(UTC))
        if product and (product.barcode or "").lstrip("0") != barcode.lstrip("0"):
            logger.warning("catalogue.barcode_mismatch")
            return None
        return product

    async def _get_json(self, path: str, *, absolute: bool = False) -> dict[str, Any]:
        url = path if absolute else f"{self.base_url}{path}"
        try:
            return await asyncio.to_thread(self._request_json, url)
        except HTTPError as exc:
            if exc.code == 404:
                logger.info("catalogue.product_not_found host=%s", urlparse(url).hostname)
                raise CatalogueProductNotFoundError from exc
            if exc.code in (401, 403):
                logger.warning("catalogue.authentication_failed status=%s host=%s", exc.code, urlparse(url).hostname)
            elif exc.code == 429:
                logger.warning("catalogue.rate_limited host=%s", urlparse(url).hostname)
            elif 500 <= exc.code <= 599:
                logger.warning("catalogue.upstream_error status=%s host=%s", exc.code, urlparse(url).hostname)
            else:
                logger.warning("catalogue.http_error status=%s host=%s", exc.code, urlparse(url).hostname)
            raise CatalogueUnavailableError("The catalogue provider is currently unavailable.") from exc
        except (URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
            logger.warning("catalogue.request_failed type=%s host=%s", type(exc).__name__, urlparse(url).hostname)
            raise CatalogueUnavailableError("The catalogue provider is currently unavailable.") from exc

    def _request_json(self, url: str) -> dict[str, Any]:
        request = Request(url, headers=self._headers())
        with urlopen(request, timeout=self.timeout) as response:  # noqa: S310 - configured HTTPS provider endpoint
            payload = json.load(response)
        if not isinstance(payload, dict):
            raise CatalogueUnavailableError("The catalogue returned an invalid response.")
        return payload

    def _to_product(self, raw: object, retrieved_at: datetime) -> DiscoveryProduct | None:
        if not isinstance(raw, dict):
            return None
        name = self._text(raw.get("product_name") or raw.get("product_name_en"))
        product_id = self._text(raw.get("id") or raw.get("code"))
        if not name or not product_id:
            return None
        barcode = self._text(raw.get("code"))
        return DiscoveryProduct(
            name=name,
            barcode=barcode,
            brand=self._text(raw.get("brands")),
            source_category=self._text(raw.get("categories")),
            provider_product_id=product_id,
            source_locator=f"{self.base_url}/product/{quote(product_id)}",
            retrieved_at=retrieved_at,
            ingredients=tuple(filter(None, (self._text(raw.get("ingredients_text")),))),
            nutrition=normalize_nutrition(
                raw.get("nutriments"), provider="open_food_facts", retrieved_at=retrieved_at,
                basis=MeasurementBasis.PER_100_ML if raw.get("nutrition_data_per") == "100ml" else MeasurementBasis.PER_100_G,
                estimated=("added-sugars_100g",) if (raw.get("nutriments") or {}).get("added-sugars_modifier") else (),
            ),
            allergens=self._allergens(raw),
            image_url=self._image_url(raw),
            thumbnail_url=self._text(raw.get("image_front_small_url")),
            ingredients_image_url=self._text(raw.get("image_ingredients_url")),
            nutrition_image_url=self._text(raw.get("image_nutrition_url")),
            quantity=self._text(raw.get("quantity")),
            serving_size=self._text(raw.get("serving_size")),
            additives=self._additives(raw),
        )

    @staticmethod
    def _additives(raw: dict[str, Any]) -> tuple[str, ...]:
        tags = raw.get("additives_tags") or raw.get("additives")
        if not isinstance(tags, list):
            return ()
        return tuple(dict.fromkeys(str(tag).split(":", 1)[-1].upper() for tag in tags if tag))

    @classmethod
    def _image_url(cls, raw: dict[str, Any]) -> str | None:
        """Resolve only provider-declared product images; never construct URLs from barcodes."""
        selected = raw.get("selected_images")
        front = selected.get("front") if isinstance(selected, dict) else None
        candidates = (
            raw.get("image_front_url"), raw.get("image_url"),
            front.get("display") if isinstance(front, dict) else None,
            front.get("small") if isinstance(front, dict) else None,
        )
        for candidate in candidates:
            url = cls._text(candidate)
            parsed = urlparse(url) if url else None
            if parsed and parsed.scheme in {"http", "https"} and parsed.netloc:
                return url
        return None

    @staticmethod
    def _allergens(raw: dict[str, Any]) -> tuple[str, ...]:
        declared = raw.get("allergens_hierarchy") or raw.get("allergens_tags")
        if isinstance(declared, list):
            values = [tag.removeprefix("en:").replace("-", " ").strip() for tag in declared if isinstance(tag, str)]
        else:
            text = raw.get("allergens")
            values = [item.strip() for item in text.split(",")] if isinstance(text, str) else []
        return tuple(dict.fromkeys(value for value in values if value))

    @staticmethod
    def _text(value: object) -> str | None:
        if not isinstance(value, str):
            return None
        value = value.strip()
        return value or None


class IndiaFirstCatalogueProvider:
    """Resolve the bundled India catalogue before falling back to live OFF."""

    def __init__(self, bundled: CatalogueProvider, remote: CatalogueProvider) -> None:
        self.bundled = bundled
        self.remote = remote

    async def search(self, query: str, *, limit: int = 8) -> list[DiscoveryProduct]:
        local = await self.bundled.search(query, limit=limit)
        if len(local) >= limit:
            return local  # the bundled catalogue filled the page; skip the slow network round trip
        try:
            remote = await self.remote.search(query, limit=limit)
        except CatalogueUnavailableError:
            if local:
                return local
            raise
        merged: list[DiscoveryProduct] = []
        seen: set[str] = set()
        for product in (*local, *remote):
            identity = product.barcode.casefold() if product.barcode else f"{' '.join(product.name.casefold().split())}|{' '.join((product.brand or '').casefold().split())}"
            if identity not in seen:
                seen.add(identity)
                merged.append(product)
        return merged[:limit]

    async def find_by_barcode(self, barcode: str) -> DiscoveryProduct | None:
        local = await self.bundled.find_by_barcode(barcode)
        if local is not None:
            if local.image_url:
                return local
            try:
                remote = await self.remote.find_by_barcode(barcode)
            except CatalogueUnavailableError:
                return local
            if remote and remote.image_url:
                return replace(local, image_url=remote.image_url, allergens=local.allergens or remote.allergens)
            return local
        try:
            return await self.remote.find_by_barcode(barcode)
        except CatalogueUnavailableError:
            raise
