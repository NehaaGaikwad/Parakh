"""Explore: sorting, measurement basis, pagination and filtering over the bundled catalogue."""

from __future__ import annotations

import re
import sys
import unittest
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from fastapi.testclient import TestClient  # noqa: E402

from parakh_api.bundled_catalogue import BundledCatalogue, load_bundled_catalogue  # noqa: E402
from parakh_api.catalogue import DiscoveryProduct  # noqa: E402
from parakh_api.intelligence.additive_codes import consolidate  # noqa: E402
from parakh_api.intelligence.health import record_basis  # noqa: E402
from parakh_api.main import app, discovery_payload  # noqa: E402
from parakh_api.nutrition import MeasurementBasis, normalize_nutrition  # noqa: E402


def product(barcode: str, name: str = "Item", *, quantity: str | None = "100 g", aisle: str = "snacks", category: str | None = None, popularity: int = 0, **nutriments: float) -> DiscoveryProduct:
    basis = MeasurementBasis.PER_100_ML if quantity and quantity.endswith("ml") else MeasurementBasis.PER_100_G
    return DiscoveryProduct(
        name=name, barcode=barcode, brand="Brand", source_category=category, provider_product_id=barcode, source_locator="https://example.test",
        retrieved_at=datetime.now(UTC), quantity=quantity, aisle=aisle, popularity=popularity,
        nutrition=normalize_nutrition(nutriments, provider="open_food_facts", retrieved_at=datetime.now(UTC), basis=basis),
    )


def order(catalogue: BundledCatalogue, **options: object) -> list[str]:
    return [item.barcode for item in catalogue.browse(**options)[1]]


class SortingTests(unittest.TestCase):
    catalogue = BundledCatalogue((
        product("1", "Banana", energy_kcal_100g=100),
        product("2", "apple", energy_kcal_100g=400),
        product("3", "Cherry"),
        product("4", "Drink", quantity="250 ml", aisle="beverages", energy_kcal_100g=900),
        product("5", "Zero", energy_kcal_100g=0),
    ), "test")

    def test_missing_and_other_basis_values_follow_the_ranked_ones(self) -> None:
        self.assertEqual(order(self.catalogue, sort="energy_desc")[:3], ["2", "1", "5"])
        self.assertEqual(order(self.catalogue, sort="energy_asc")[:3], ["5", "1", "2"])
        self.assertEqual(set(order(self.catalogue, sort="energy_asc")[3:]), {"3", "4"})
        self.assertEqual(self.catalogue.ranked(sort="energy_asc"), 3)
        self.assertEqual(order(self.catalogue, sort="energy_desc", basis="ml")[0], "4")

    def test_names_sort_both_ways_ignoring_case(self) -> None:
        self.assertEqual(order(self.catalogue, sort="name")[:3], ["2", "1", "3"])
        self.assertEqual(order(self.catalogue, sort="name_desc")[-3:], ["3", "1", "2"])

    def test_equal_values_are_ordered_by_barcode(self) -> None:
        catalogue = BundledCatalogue((product("b", sodium_100g=1), product("a", sodium_100g=1)), "test")
        self.assertEqual(order(catalogue, sort="sodium_desc"), ["a", "b"])


class BasisTests(unittest.TestCase):
    def test_volume_in_the_name_beats_the_provider_default(self) -> None:
        payload = discovery_payload(product("1", "Cola can 300ml", quantity=None, aisle="beverages", category="Colas", sugars_100g=10.5))
        self.assertEqual((payload["nutrition_unit"], payload["basis_confirmed"]), ("ml", True))
        self.assertEqual(payload["nutrition_observations"][0]["basis"], "per_100ml")

    def test_a_drink_with_no_size_is_not_rated_or_assumed_to_be_grams(self) -> None:
        payload = discovery_payload(product("1", "Cola", quantity=None, aisle="beverages", category="Colas", sugars_100g=40))
        self.assertFalse(payload["basis_confirmed"])
        self.assertEqual(payload["health"]["concerns"], [])
        self.assertIn("per 100 g or 100 ml", payload["health"]["unclassified_reason"])
        self.assertEqual(payload["nutrition_observations"][0]["basis"], "unknown")

    def test_drink_powders_and_solid_foods_stay_in_grams(self) -> None:
        for name, quantity, aisle in (("Health drink powder", None, "beverages"), ("Boost", "9 g", "beverages"), ("Biscuit", None, "biscuits")):
            self.assertIs(record_basis(name, None, quantity, aisle, ()), MeasurementBasis.PER_100_G)


class EnergyTests(unittest.TestCase):
    def test_actual_zero_is_kept_and_impossible_zero_is_flagged(self) -> None:
        water = normalize_nutrition({"energy_kcal_100g": 0}, provider="x", retrieved_at=datetime.now(UTC))
        self.assertTrue(water[0].usable)
        biscuit = normalize_nutrition({"energy_kcal_100g": 0, "fat_100g": 20}, provider="x", retrieved_at=datetime.now(UTC))
        self.assertFalse(biscuit[0].usable)

    def test_energy_far_below_the_macronutrients_is_flagged(self) -> None:
        biscuit = normalize_nutrition({"energy_kcal_100g": 3.4, "carbohydrates_100g": 77, "fat_100g": 12}, provider="x", retrieved_at=datetime.now(UTC))
        self.assertIn("implausible_value", biscuit[0].issues)
        cola = normalize_nutrition({"energy_kcal_100g": 42, "carbohydrates_100g": 10.6}, provider="x", retrieved_at=datetime.now(UTC))
        self.assertEqual(cola[0].issues, ())

    def test_missing_energy_is_not_zero(self) -> None:
        self.assertNotIn("energy_kcal_100g", discovery_payload(product("1"))["nutrition"])


class EndpointTests(unittest.TestCase):
    client = TestClient(app)

    def page(self, **params: object) -> dict:
        response = self.client.get("/products", params=params)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_pages_cover_the_end_of_the_catalogue_without_overlap(self) -> None:
        total = self.page(page_size=24)["total"]
        last = (total + 23) // 24
        for sort in ("popular", "name_desc", "sugars_desc"):
            codes = [item["barcode"] for number in (1, 2) for item in self.page(sort=sort, page=number)["results"]]
            self.assertEqual(len(codes), len(set(codes)), sort)
        self.assertEqual(len(self.page(page=last)["results"]), total - 24 * (last - 1))
        self.assertEqual(self.page(page=last + 1)["results"], [])

    def test_category_search_and_sort_combine(self) -> None:
        found = self.page(q="cola", aisle="beverages", sort="sugars_desc", basis="ml")
        self.assertTrue(found["results"])
        self.assertTrue(all(item["aisle"] == "beverages" for item in found["results"]))
        values = [next(float(o["value"]) for o in item["nutrition_observations"] if o["nutrient_id"] == "sugars") for item in found["results"][:5]]
        self.assertEqual(values, sorted(values, reverse=True))
        self.assertEqual(found["aisle_counts"]["beverages"], found["total"])

    def test_unknown_category_and_empty_search_are_empty(self) -> None:
        self.assertEqual(self.page(aisle="nope")["total"], 0)
        self.assertEqual(self.page(q="zzzzqqqq")["total"], 0)

    def test_invalid_sort_and_page_are_rejected(self) -> None:
        self.assertEqual(self.client.get("/products", params={"sort": "healthiest"}).status_code, 422)
        self.assertEqual(self.client.get("/products", params={"page": 0}).status_code, 422)

    def test_barcode_search_ignores_leading_zeros(self) -> None:
        barcode = load_bundled_catalogue().products[0].barcode
        self.assertIn(barcode, [item["barcode"] for item in self.page(q=f"0{barcode}")["results"]])

class AdditiveNameTests(unittest.TestCase):
    def test_every_catalogue_additive_has_a_name(self) -> None:
        register = (Path(__file__).resolve().parents[1] / "apps" / "web" / "src" / "lib" / "additiveNames.ts").read_text(encoding="utf-8")
        codes = {code for item in load_bundled_catalogue().products for code in consolidate(item.additives)}
        parents = {code: re.sub(r"[IVX]+$", "", code) for code in codes}
        self.assertEqual(sorted(code for code in codes if f'"{code}":' not in register and f'"{parents[code]}":' not in register), [])


if __name__ == "__main__":
    unittest.main()
