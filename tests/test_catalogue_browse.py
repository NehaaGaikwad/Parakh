"""Browsing, search ranking and provider adapters for the bundled catalogue."""

from __future__ import annotations

import asyncio
import sys
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from parakh_api.aisles import aisle_for  # noqa: E402
from parakh_api.bundled_catalogue import load_bundled_catalogue  # noqa: E402
from parakh_api.catalogue import OpenFoodFactsProvider  # noqa: E402
from parakh_api.nutrition import normalize_nutrition  # noqa: E402


class CatalogueBrowseTests(unittest.TestCase):
    def test_pages_do_not_overlap_and_aisle_filter_applies(self) -> None:
        catalogue = load_bundled_catalogue()
        total, first = catalogue.browse(aisle="biscuits", limit=5)
        _, second = catalogue.browse(aisle="biscuits", offset=5, limit=5)
        self.assertGreater(total, 10)
        self.assertTrue(all(product.aisle == "biscuits" for product in (*first, *second)))
        self.assertFalse({product.barcode for product in first} & {product.barcode for product in second})

    def test_unsorted_products_make_the_aisle_counts_add_up(self) -> None:
        catalogue = load_bundled_catalogue()
        unsorted, sample = catalogue.browse(aisle="other", limit=5)
        self.assertTrue(all(product.aisle is None for product in sample))
        self.assertEqual(sum(aisle["count"] for aisle in catalogue.aisles()) + unsorted, len(catalogue.products))

    def test_search_ignores_punctuation(self) -> None:
        _, matches = load_bundled_catalogue().browse("parle g", sort="relevance", limit=5)
        self.assertTrue(matches)
        self.assertIn("parle", f"{matches[0].brand} {matches[0].name}".casefold())

    def test_peanut_butter_is_a_spread_not_dairy(self) -> None:
        self.assertEqual(aisle_for("Peanut butters", "Crunchy"), "spreads-sauces")

    def test_open_food_facts_sodium_grams_become_milligrams(self) -> None:
        sodium, salt = normalize_nutrition({"sodium_100g": 1.2}, provider="open_food_facts", retrieved_at=datetime.now(UTC))
        self.assertEqual((float(sodium.value), sodium.unit), (1200.0, "mg"))
        self.assertEqual((float(salt.value), salt.unit), (3.0, "g"))

    def test_live_search_reads_the_search_service_shape(self) -> None:
        provider = OpenFoodFactsProvider()
        hit = {"code": "890000000001", "product_name": "Test Bar", "brands": ["xx:acme"], "allergens": "en:milk", "image_front_url": "https://images.example/a.jpg"}
        with patch.object(provider, "_request_json", return_value={"hits": [hit]}):
            (product,) = asyncio.run(provider.search("test bar"))
        self.assertEqual((product.brand, product.allergens, product.image_url), ("acme", ("milk",), "https://images.example/a.jpg"))


if __name__ == "__main__":
    unittest.main()
