"""Better food choices: concerns, substitutions across categories, trade-offs and safeguards."""

from __future__ import annotations

import json
import sys
import unittest
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from fastapi.testclient import TestClient  # noqa: E402

from parakh_api.bundled_catalogue import BundledCatalogue, load_bundled_catalogue  # noqa: E402
from parakh_api.catalogue import DiscoveryProduct, IndiaFirstCatalogueProvider, OpenFoodFactsProvider  # noqa: E402
from parakh_api.main import app  # noqa: E402
from parakh_api.nutrition import MeasurementBasis, normalize_nutrition  # noqa: E402
from parakh_api.swaps import SwapContext, classify, compare, concerns, find_swaps, food_library, offers, reliable_values  # noqa: E402

SNACK = {"energy": 500, "fat": 25, "saturated_fat": 10, "carbohydrates": 60, "protein": 7, "sugars": 3, "sodium": 0.8}


def product(barcode: str, name: str, *, category: str = "Crisps", aisle: str = "snacks", quantity: str = "100 g",
            brand: str = "", ingredients: tuple[str, ...] = ("potato, oil, salt",), additives: tuple[str, ...] = (), **changes: float | None) -> DiscoveryProduct:
    values = {**SNACK, **changes}
    keys = {"energy": "energy_kcal_100g", "fat": "fat_100g", "saturated_fat": "saturated_fat_100g", "carbohydrates": "carbohydrates_100g",
            "protein": "proteins_100g", "sugars": "sugars_100g", "sodium": "sodium_100g", "fiber": "fiber_100g"}
    basis = MeasurementBasis.PER_100_ML if quantity.endswith("ml") else MeasurementBasis.PER_100_G
    return DiscoveryProduct(
        name=name, barcode=barcode, brand=brand or f"Maker {chr(65 + int(barcode[-1]))}", source_category=category, provider_product_id=barcode,
        source_locator="https://example.test", retrieved_at=datetime.now(UTC), quantity=quantity, aisle=aisle,
        ingredients=ingredients, additives=additives, image_url="https://example.test/a.jpg",
        nutrition=normalize_nutrition({keys[key]: value for key, value in values.items() if value is not None}, provider="open_food_facts", retrieved_at=datetime.now(UTC), basis=basis),
    )


def swaps(selected: DiscoveryProduct, *others: DiscoveryProduct, **context) -> dict:
    return find_swaps(BundledCatalogue((selected, *others), "test"), selected, context=SwapContext(**context))


def cards(result: dict, kind: str | None = None) -> list[dict]:
    return [card for group in result["groups"] for card in group["cards"] if kind in (None, card["kind"])]


def names(result: dict, kind: str = "product") -> list[str]:
    return [card["name"] for card in cards(result, kind)]


CHIPS = product("1", "Salted chips")
CHANA = product("2", "Roasted chana", category="Chickpeas", aisle="staples", sodium=0.05, saturated_fat=0.6, fat=5, energy=360, carbohydrates=58, protein=20, fiber=12, ingredients=("bengal gram",))
OTHER_CHIPS = product("3", "Baked chips", sodium=0.3, saturated_fat=3, fat=12, energy=420, carbohydrates=70)


def paneer(code: str, name: str, **changes) -> DiscoveryProduct:
    values = {"sodium": 0.02, "saturated_fat": 15, "fat": 24, "energy": 300, "carbohydrates": 3, "protein": 18, "sugars": 2, "fiber": None}
    return product(code, name, category="Paneer", aisle="dairy", ingredients=("milk solids",), **{**values, **changes})


class ConcernTests(unittest.TestCase):
    def test_concerns_come_from_the_label_bands_and_low_fibre(self) -> None:
        found = {item["nutrient"]: item["level"] for item in concerns({"sodium": 800, "saturated_fat": 10, "fat": 25, "sugars": 3, "fiber": 1}, "savoury_snack")}
        self.assertEqual(found, {"saturated_fat": "high", "fat": "high", "sodium": "high", "fiber": "low"})

    def test_a_missing_value_is_neither_a_concern_nor_zero(self) -> None:
        self.assertEqual(concerns({"sugars": 2}, "savoury_snack"), [])
        result = compare({"sodium": 800, "sugars": 3}, {"sugars": 3}, {"sodium"}, drink=False)
        self.assertEqual(result, "no_improvement")

    def test_nothing_to_improve_means_nothing_is_claimed(self) -> None:
        plain = product("1", "Plain chips", sodium=0.05, saturated_fat=1, fat=2, energy=350, carbohydrates=78, sugars=1, fiber=8)
        self.assertEqual(swaps(plain, CHANA)["status"], "no_concern")

    def test_an_unreadable_record_gets_ideas_but_no_claims(self) -> None:
        bad = product("1", "Mystery chips", sodium=None, saturated_fat=None, fat=None, sugars=None)
        result = swaps(bad, CHANA)
        self.assertEqual((result["status"], names(result)), ("insufficient", []))
        self.assertTrue(cards(result, "food"))
        self.assertTrue(all(item["badge"] == "idea" and not item["advantages"] for item in cards(result)))


class SubstitutionTests(unittest.TestCase):
    def test_a_snack_is_answered_with_a_different_food_not_another_of_itself(self) -> None:
        result = swaps(CHIPS, CHANA, OTHER_CHIPS)
        self.assertEqual(names(result), ["Roasted chana"])
        self.assertEqual(cards(result, "product")[0]["badge"], "better")

    def test_the_same_brand_is_never_the_answer(self) -> None:
        same = product("2", "Roasted chana", category="Chickpeas", aisle="staples", brand="Maker B", sodium=0.05, saturated_fat=0.6, fat=5, energy=360, protein=20, carbohydrates=58)
        self.assertEqual(names(swaps(CHIPS, same)), [])

    def test_paneer_can_be_answered_with_lower_fat_paneer_and_trade_offs_are_named(self) -> None:
        lighter = paneer("2", "Low fat paneer", saturated_fat=5, fat=8, energy=170, protein=22)
        saltier = paneer("3", "Soft paneer slim", saturated_fat=6, fat=10, energy=190, sodium=0.4, protein=12)
        result = swaps(paneer("1", "Malai paneer"), lighter, saltier)
        badges = {card["name"]: card["badge"] for card in cards(result, "product")}
        self.assertEqual(badges["Low fat paneer"], "better")
        self.assertNotEqual(badges.get("Soft paneer slim"), "better")

    def test_a_large_disadvantage_rules_a_food_out(self) -> None:
        self.assertEqual(compare({"sodium": 800, "sugars": 3}, {"sodium": 200, "sugars": 30}, {"sodium"}, drink=False), "disadvantage")
        self.assertEqual(compare({"sodium": 800, "fat": 10}, {"sodium": 200, "fat": 40}, {"sodium"}, drink=False), "disadvantage")

    def test_sugar_in_whole_fruit_is_disclosed_but_does_not_rule_fruit_out(self) -> None:
        result = compare({"saturated_fat": 3, "sugars": 7}, {"saturated_fat": 0.1, "sugars": 14}, {"saturated_fat"}, drink=False, whole_fruit=True)
        self.assertIn("sugars", result.worse)
        self.assertFalse(result.fit)

    def test_sodium_is_counted_once_and_salt_is_not_compared(self) -> None:
        (item,) = cards(swaps(CHIPS, CHANA), "product")
        self.assertEqual([row["nutrient"] for row in item["comparisons"]].count("sodium"), 1)
        self.assertNotIn("salt", [row["nutrient"] for row in item["comparisons"]])

    def test_total_sugars_never_become_added_sugars(self) -> None:
        (item,) = cards(swaps(CHIPS, CHANA), "product")
        self.assertNotIn("added_sugars", [row["nutrient"] for row in item["comparisons"]])

    def test_contradictory_records_are_rejected(self) -> None:
        for bad in (product("3", "A chips", sodium=0.001), product("4", "B chips", energy=40), product("5", "C chips", saturated_fat=40), product("6", "D chips", sodium=0)):
            self.assertIsNone(reliable_values(bad, "savoury_snack"), bad.name)


class AllergenTests(unittest.TestCase):
    def test_an_avoided_allergen_and_unknown_allergens_are_both_left_out(self) -> None:
        peanut = product("3", "Roasted peanuts", category="Peanuts", aisle="snacks", sodium=0.05, saturated_fat=3, fat=20, energy=400, protein=25, carbohydrates=20, ingredients=("peanuts",))
        result = swaps(CHIPS, CHANA, peanut, avoid=frozenset({"peanuts"}))
        self.assertEqual(names(result), [])  # CHANA declares no allergens at all, so it cannot be offered
        self.assertNotIn("roasted-peanuts", [item["id"] for item in cards(result)])

    def test_absent_allergens_are_never_called_free(self) -> None:
        (item,) = cards(swaps(CHIPS, CHANA), "product")
        self.assertIn("unavailable", item["allergens"])
        self.assertNotIn("free", item["allergens"].casefold())


class LibraryTests(unittest.TestCase):
    def test_every_number_is_traceable_to_a_usda_record(self) -> None:
        for food in food_library()["foods"]:
            if food["per_serving"]:
                self.assertTrue(food["ingredients"] and all(part["fdc_id"] for part in food["ingredients"]), food["id"])
                self.assertAlmostEqual(food["serving_g"], sum(part["grams"] for part in food["ingredients"]))
            else:
                self.assertEqual(food["verification"], "no_composition_data")

    def test_every_photo_has_a_credit(self) -> None:
        library = food_library()
        photos = Path(__file__).resolve().parents[1] / "apps" / "web" / "public" / "assets" / "foods"
        for path in photos.glob("*.jpg"):
            self.assertIn(path.stem, library["credits"])


FAMILIES_TESTED = ("instant_noodles", "savoury_snack", "sweet_biscuit", "chocolate", "ice_cream", "soft_drink", "juice", "paneer", "cereal", "ketchup", "bar")


class CatalogueTests(unittest.TestCase):
    """General properties over real records of many kinds, not fixed product mappings."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.catalogue = load_bundled_catalogue()
        cls.results = []
        seen: dict[str, int] = {}
        for item in sorted(cls.catalogue.products, key=lambda entry: (-entry.popularity, entry.barcode)):
            kind = classify(item)
            if kind and kind[1] in FAMILIES_TESTED and seen.get(kind[1], 0) < 6:
                result = find_swaps(cls.catalogue, item)
                if result["status"] == "found":
                    seen[kind[1]] = seen.get(kind[1], 0) + 1
                    cls.results.append((item, kind, result))

    def suggested(self, family: str) -> set[str]:
        return {card["id"] for _, kind, result in self.results if kind[1] == family for card in cards(result)}

    def foods(self, family: str) -> list[dict]:
        library = {food["id"]: food for food in food_library()["foods"]}
        return [library[key] for key in self.suggested(family) if key in library]

    def test_every_kind_of_food_gets_its_own_kind_of_answer(self) -> None:
        expected = {"instant_noodles": {"meal"}, "savoury_snack": {"savoury", "snack"}, "chocolate": {"sweet"}, "ice_cream": {"sweet", "cold"}, "soft_drink": {"drink"}}
        for family, traits in expected.items():
            self.assertTrue(self.foods(family), family)
            for food in self.foods(family):
                self.assertLessEqual(traits, set(food["traits"]), f"{food['id']} for {family}")

    def test_unrelated_products_do_not_share_one_shortlist(self) -> None:
        self.assertFalse(self.suggested("instant_noodles") & self.suggested("chocolate"))
        self.assertFalse(self.suggested("savoury_snack") & self.suggested("soft_drink"))

    def test_the_same_kind_of_product_is_offered_a_range_not_a_fixed_answer(self) -> None:
        for family in ("instant_noodles", "savoury_snack", "chocolate"):
            lists = [frozenset(card["id"] for card in cards(result)) for _, kind, result in self.results if kind[1] == family]
            self.assertGreater(len(set(lists)), 1, family)
            self.assertGreaterEqual(len(self.suggested(family)), 10, family)

    def test_one_shortlist_mixes_food_groups(self) -> None:
        for item, kind, result in self.results:
            if kind[1] in ("instant_noodles", "savoury_snack", "chocolate"):
                self.assertGreaterEqual(len({card["category"] for card in cards(result)}), 2, item.name)
            shown = [card["name"].casefold() for card in cards(result)]
            self.assertEqual(len(shown), len(set(shown)), item.name)

    def test_every_product_gets_something_except_infant_and_medical_food(self) -> None:
        for item in self.catalogue.products[::25]:
            result = find_swaps(self.catalogue, item)
            if result["status"] != "found" and not cards(result):
                self.assertRegex(result["message"], "infants or for medical", item.name)
            self.assertLessEqual(len(cards(result)), 4)

    def test_asking_for_other_ideas_gives_different_ones(self) -> None:
        item, _, first = self.results[0]
        seen = frozenset(card["id"] for card in cards(first))
        again = find_swaps(self.catalogue, item, context=SwapContext(seen=seen))
        self.assertTrue(cards(again))
        self.assertFalse(seen & {card["id"] for card in cards(again)})

    def test_diet_and_occasion_are_respected(self) -> None:
        library = {food["id"]: food for food in food_library()["foods"]}
        for item, _, _ in self.results[::5]:
            for card in cards(find_swaps(self.catalogue, item, context=SwapContext(diet="vegan")), "food"):
                self.assertEqual(library[card["id"]]["diet"], "vegan", card["id"])
            for card in cards(find_swaps(self.catalogue, item, context=SwapContext(occasion="breakfast")), "food"):
                self.assertIn("breakfast", library[card["id"]]["traits"], card["id"])

    def test_every_claim_matches_its_own_numbers(self) -> None:
        self.assertGreater(len(self.results), 40)
        for item, _, result in self.results:
            for card in cards(result):
                rows = {row["nutrient"]: row for row in card["comparisons"]}
                for row in rows.values():
                    if row["verdict"] in ("better", "worse"):
                        self.assertIsNotNone(row["selected"])
                        self.assertIsNotNone(row["alternative"])
                self.assertEqual(card["badge"] == "idea", not card["comparisons"])
                if card["badge"] == "better":
                    self.assertTrue(card["advantages"])
                    self.assertFalse([name for name in ("sodium", "saturated_fat", "sugars") if rows.get(name, {}).get("verdict") == "worse"], item.name)

    def test_there_is_no_price_anywhere(self) -> None:
        shown = [{**result, "groups": [{key: value for key, value in card.items() if key != "product"} for card in cards(result)]} for _, _, result in self.results]
        text = json.dumps(shown).casefold()
        for word in ("price", "cheap", "afford", "₹"):
            self.assertNotIn(word, text)

    def test_what_a_food_is_decides_what_it_can_replace(self) -> None:
        self.assertFalse(offers("savoury_snack", {"sweet", "snack"}))
        self.assertFalse(offers("meal", {"fruit", "sweet", "snack"}))
        self.assertFalse(offers("drink", {"drink", "milkdrink"}))
        self.assertTrue(offers("cold_dessert", {"sweet", "cold", "dessert"}))


class EndpointTests(unittest.TestCase):
    client = TestClient(app)

    def setUp(self) -> None:
        # Other test modules leave their fake provider on the shared app.
        app.state.catalogue_provider = IndiaFirstCatalogueProvider(load_bundled_catalogue(), OpenFoodFactsProvider())

    def test_the_endpoint_returns_sourced_choices_and_honours_avoid(self) -> None:
        body = self.client.get("/products/barcode/8901491100519/swaps?avoid=peanuts,nuts&diet=vegan").json()
        self.assertEqual(body["status"], "found")
        self.assertEqual((body["avoid"], body["diet"]), (["nuts", "peanuts"], "vegan"))
        for card in cards(body, "product"):
            self.assertTrue(card["product"]["source"]["locator"])
        self.assertNotIn("roasted-peanuts", [card["id"] for card in cards(body)])

    def test_a_food_can_be_opened(self) -> None:
        body = self.client.get("/foods/besan-chilla").json()
        self.assertTrue(body["ingredients"] and body["per_serving"] and body["source"]["url"])
        self.assertEqual(self.client.get("/foods/nothing-here").status_code, 404)

    def test_unknown_barcode_is_not_found(self) -> None:
        self.assertEqual(self.client.get("/products/barcode/abc/swaps").status_code, 404)

    def test_malformed_filters_are_refused(self) -> None:
        for query in ("avoid=<x>", "diet=keto", "seen=a%20b"):
            self.assertEqual(self.client.get(f"/products/barcode/8901491100519/swaps?{query}").status_code, 422, query)


if __name__ == "__main__":
    unittest.main()
