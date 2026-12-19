"""Source-aware discovery adapter for Open Food Facts.

Catalogue records are discovery/enrichment data only. They are never converted
to reviewed Parakh facts by this module.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from .nutrition import NutritionObservation, normalize_nutrition


class CatalogueUnavailableError(Exception):
    """The provider could not be reached or returned an invalid response."""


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


class CatalogueProvider(Protocol):
    async def search(self, query: str, *, limit: int = 8) -> list[DiscoveryProduct]: ...

    async def find_by_barcode(self, barcode: str) -> DiscoveryProduct | None: ...


class OpenFoodFactsProvider:
    """Minimal HTTP adapter with a small, stable response surface."""

    base_url = "https://world.openfoodfacts.net"
    user_agent = "Parakh/0.1 (food-label-intelligence; contact: local-development)"

    async def search(self, query: str, *, limit: int = 8) -> list[DiscoveryProduct]:
        payload = await self._get_json(f"/cgi/search.pl?search_terms={quote(query)}&search_simple=1&json=1&page_size={limit}")
        products = payload.get("products")
        if not isinstance(products, list):
            raise CatalogueUnavailableError("The catalogue returned an unexpected search response.")
        retrieved_at = datetime.now(UTC)
        return [product for raw in products if (product := self._to_product(raw, retrieved_at)) is not None]

    async def find_by_barcode(self, barcode: str) -> DiscoveryProduct | None:
        payload = await self._get_json(f"/api/v2/product/{quote(barcode)}.json")
        if payload.get("status") == 0:
            return None
        return self._to_product(payload.get("product"), datetime.now(UTC))

    async def _get_json(self, path: str) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        try:
            return await asyncio.to_thread(self._request_json, url)
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
            raise CatalogueUnavailableError("The catalogue provider is currently unavailable.") from exc

    def _request_json(self, url: str) -> dict[str, Any]:
        request = Request(url, headers={"Accept": "application/json", "User-Agent": self.user_agent})
        with urlopen(request, timeout=8) as response:  # noqa: S310 - fixed HTTPS provider endpoint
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
            nutrition=normalize_nutrition(raw.get("nutriments"), provider="open_food_facts", retrieved_at=retrieved_at),
            allergens=tuple(
                tag.removeprefix("en:").replace("-", " ")
                for tag in raw.get("allergens_hierarchy", [])
                if isinstance(tag, str) and tag.strip()
            ),
            image_url=self._text(raw.get("image_front_url") or raw.get("image_url")),
        )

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
        try:
            remote = await self.remote.search(query, limit=limit)
        except CatalogueUnavailableError:
            if not local:
                raise
            return local
        merged: list[DiscoveryProduct] = []
        seen: set[str] = set()
        for product in (*local, *remote):
            identity = product.barcode.casefold() if product.barcode else f"{product.name.casefold()}|{product.brand or ''}"
            if identity not in seen:
                seen.add(identity)
                merged.append(product)
        return merged[:limit]

    async def find_by_barcode(self, barcode: str) -> DiscoveryProduct | None:
        local = await self.bundled.find_by_barcode(barcode)
        if local is not None:
            return local
        try:
            return await self.remote.find_by_barcode(barcode)
        except CatalogueUnavailableError:
            raise
