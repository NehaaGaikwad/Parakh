"""Sodium/salt, total/added sugars, sizes, reference values and classification rules."""

from __future__ import annotations

import asyncio
import sys
import unittest
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from parakh_api.bundled_catalogue import load_bundled_catalogue  # noqa: E402
from parakh_api.catalogue import OpenFoodFactsProvider  # noqa: E402
from parakh_api.intelligence.additive_codes import consolidate  # noqa: E402
from parakh_api.intelligence.health import assess, hydrogenation_types  # noqa: E402
from parakh_api.label_checks import label_check  # noqa: E402
from parakh_api.main import discovery_payload  # noqa: E402
from parakh_api.nutrition import normalize_nutrition, parse_amount  # noqa: E402
from parakh_api.reference_values import DAILY  # noqa: E402


def observe(raw: dict, **kwargs) -> dict:
    return {item.nutrient_id: item for item in normalize_nutrition(raw, provider="open_food_facts", retrieved_at=datetime.now(UTC), **kwargs)}


def concerns(*, quantity: str = "100 g", name: str = "Snack", serving: str | None = None, **nutrients: str) -> dict:
    result = assess(name=name, category=None, quantity=quantity, ingredients=("wheat",), additives=(),
                    nutrients={key: Decimal(value) for key, value in nutrients.items()}, serving=Decimal(serving) if serving else None)
    return {item["id"]: item for item in result["concerns"]}


class SaltAndSodiumTests(unittest.TestCase):
    def test_salt_is_derived_from_sodium_with_provenance(self) -> None:
        found = observe({"sodium_100g": 0.796})
        self.assertEqual(found["sodium"].value, Decimal("796"))
        self.assertEqual((found["sodium"].original_value, found["sodium"].original_unit), ("0.796", "g"))
        self.assertIsNone(found["sodium"].derivation)
        self.assertEqual((found["salt"].value, found["salt"].unit), (Decimal("1.99"), "g"))
        self.assertIn("x 2.5", found["salt"].derivation)
        self.assertIsNone(found["salt"].original_field)

    def test_sodium_is_derived_from_salt(self) -> None:
        found = observe({"salt_100g": 1.99})
        self.assertEqual((found["sodium"].value, found["sodium"].unit), (Decimal("796"), "mg"))
        self.assertIn("x 400", found["sodium"].derivation)

    def test_consistent_pair_is_kept_as_supplied_even_with_rounding(self) -> None:
        found = observe({"sodium_100g": 0.796, "salt_100g": 2.0})
        self.assertEqual(found["salt"].value, Decimal("2.0"))
        self.assertIsNone(found["salt"].derivation)
        self.assertEqual(found["salt"].issues + found["sodium"].issues, ())

    def test_conflicting_pair_is_flagged_and_not_overwritten(self) -> None:
        found = observe({"sodium_100g": 0.836, "salt_100g": 2.3875})
        self.assertEqual(found["salt"].value, Decimal("2.3875"))
        self.assertEqual(found["sodium"].value, Decimal("836"))
        for item in found.values():
            self.assertIn("salt_sodium_conflict", item.issues)
            self.assertFalse(item.usable)

    def test_missing_is_never_zero(self) -> None:
        self.assertEqual(observe({"fat_100g": 3, "salt_100g": None, "sodium_100g": ""}).keys(), {"fat"})

    def test_invalid_values_and_zero(self) -> None:
        self.assertEqual(observe({"salt_100g": -1, "sodium_100g": "NaN", "sugars_100g": "12 g", "fat_100g": True}), {})
        self.assertEqual(observe({"sodium_100g": 0})["salt"].value, 0)
        self.assertIn("implausible_value", observe({"sodium_100g": 211})["sodium"].issues)  # 211 g of sodium in 100 g
        self.assertFalse(observe({"sodium_100g": 211})["salt"].usable)

    def test_the_payload_keeps_exact_values(self) -> None:
        self.assertEqual(observe({"sodium_100g": 0.7231})["salt"].payload()["value"], "1.80775")


class SugarTests(unittest.TestCase):
    def test_total_and_added_are_separate_and_neither_is_inferred(self) -> None:
        self.assertNotIn("added_sugars", observe({"sugars_100g": 40}))
        self.assertNotIn("sugars", observe({"added-sugars_100g": 5}))
        both = observe({"sugars_100g": 2.2, "added-sugars_100g": 0.8})
        self.assertEqual((both["sugars"].value, both["added_sugars"].value), (Decimal("2.2"), Decimal("0.8")))

    def test_provider_estimate_is_not_used(self) -> None:
        found = observe({"added-sugars_100g": 30.4, "sugars_100g": 32.9}, estimated=("added-sugars_100g",))
        self.assertFalse(found["added_sugars"].usable)
        self.assertTrue(found["sugars"].usable)

    def test_added_above_total_is_flagged(self) -> None:
        self.assertIn("exceeds_parent_nutrient", observe({"sugars_100g": 5, "added-sugars_100g": 12})["added_sugars"].issues)

    def test_total_sugars_never_use_the_added_sugar_reference(self) -> None:
        item = concerns(sugars="30")["sugars"]
        self.assertIsNone(item["daily_percent"])
        self.assertIn("cannot be determined", item["detail"])

    def test_added_sugar_share_when_supplied(self) -> None:
        item = concerns(sugars="30", added_sugars="20")["sugars"]
        self.assertEqual((item["daily_percent"], item["daily_nutrient"]), (40, "added_sugars"))

    def test_added_sugar_does_not_drive_the_total_sugar_band(self) -> None:
        self.assertNotIn("sugars", concerns(added_sugars="30"))
        self.assertEqual(concerns(sugars="30", added_sugars="1")["sugars"]["level"], "high")


class SizeAndReferenceTests(unittest.TestCase):
    def test_readable_sizes(self) -> None:
        for text, expected in (("78 g", (78, "g")), ("1 portion (30 g)", (30, "g")), ("1.5L", (1500, "ml")), ("1 kg", (1000, "g")),
                               ("200 ml", (200, "ml")), ("4 x 70 g", (280, "g")), ("20g", (20, "g"))):
            self.assertEqual(parse_amount(text), expected, text)

    def test_ambiguous_or_unitless_sizes_are_not_guessed(self) -> None:
        for text in (None, "", "78.9", "2 pieces", "0 g", "500 g (2 x 250 g)", "100 g + 20 g", "30 g (25 ml)", "1 portion (undefined)"):
            self.assertIsNone(parse_amount(text), text)

    def test_reference_values_follow_fssai_and_nothing_else(self) -> None:
        self.assertEqual({key: DAILY[key][0] for key in DAILY}, {"energy": 2000, "fat": 67, "saturated_fat": 22, "trans_fat": 2, "added_sugars": 50, "sodium": 2000, "salt": 5})
        for missing in ("sugars", "protein", "carbohydrates", "fiber"):
            self.assertNotIn(missing, DAILY)


class ClassificationTests(unittest.TestCase):
    def test_one_warning_for_salt_and_sodium(self) -> None:
        found = concerns(salt="1.99", sodium="796")
        self.assertEqual([key for key in found if key in ("salt", "sodium")], ["sodium"])
        self.assertEqual(found["sodium"]["daily_percent"], 40)
        self.assertEqual(found["sodium"]["level"], "high")

    def test_boundaries_are_strictly_above(self) -> None:
        self.assertNotIn("fat", concerns(fat="3"))
        self.assertEqual(concerns(fat="17.5")["fat"]["level"], "moderate")
        self.assertEqual(concerns(fat="17.6")["fat"]["level"], "high")

    def test_drink_criteria_and_large_portions(self) -> None:
        self.assertEqual(concerns(name="Cola drink", quantity="1 l", salt="0.2"), {})
        self.assertEqual(concerns(name="Cola drink", quantity="1 l", sugars="11")["sugars"]["level"], "moderate")
        self.assertEqual(concerns(name="Cola drink", quantity="1 l", sugars="11", serving="200")["sugars"]["level"], "high")
        self.assertEqual(concerns(sugars="20", serving="150")["sugars"]["level"], "high")

    def test_a_liquid_that_is_not_a_drink_is_not_rated(self) -> None:
        self.assertEqual(concerns(name="Mustard oil", quantity="1 l", fat="100", saturated_fat="12"), {})

    def test_trans_fat_has_no_band_and_zero_raises_nothing(self) -> None:
        self.assertEqual(concerns(trans_fat="3")["trans_fat"]["level"], "note")
        self.assertEqual(concerns(trans_fat="0", sugars="0", salt="0"), {})


def full(ingredients: str = "wheat", **nutrients: str) -> dict:
    result = assess(name="Bar", category=None, quantity="100 g", ingredients=(ingredients,), additives=(), nutrients={key: Decimal(value) for key, value in nutrients.items()})
    return {item["id"]: item for item in result["concerns"]}


class WordingTests(unittest.TestCase):
    def test_total_sugars_alone_are_not_called_added_or_free(self) -> None:
        item = full(sugars="35.1")["sugars"]
        self.assertIn("all sources", item["detail"])
        self.assertIn("cannot be determined", item["detail"])
        self.assertIn("cannot be applied to this total", item["effect"])
        self.assertIn("free sugars", item["conditions_label"])
        self.assertIn("UK total-sugar", item["threshold"])
        self.assertIn("Not an Indian legal limit", item["threshold"])
        self.assertIsNone(item["daily_percent"])

    def test_total_sugars_with_added_supplied(self) -> None:
        item = full(sugars="35.1", added_sugars="28.9")["sugars"]
        self.assertIn("added sugars are 28.9 g", item["detail"])
        self.assertEqual(item["daily_percent"], 58)

    def test_sodium_card_leads_with_sodium_and_keeps_weaker_links_apart(self) -> None:
        item = full(sodium="796", salt="1.99")["sodium"]
        self.assertEqual(item["component"], "Sodium")
        self.assertTrue(item["detail"].startswith("796 mg sodium"))
        self.assertNotIn("Stomach cancer", item["conditions"])
        self.assertIn("Stomach cancer", item["also_linked"])

    def test_no_card_quotes_a_risk_percentage(self) -> None:
        self.assertNotIn("34%", str(full("partially hydrogenated oil", trans_fat="3")))


class HydrogenatedFatTests(unittest.TestCase):
    def test_types(self) -> None:
        self.assertEqual(hydrogenation_types("Hydrogenated Vegetable fats"), ("unspecified",))
        self.assertEqual(hydrogenation_types("partially hydrogenated oil"), ("partially",))
        self.assertEqual(hydrogenation_types("fully hydrogenated fat"), ("fully",))
        self.assertEqual(hydrogenation_types("completely-hydrogenated fat"), ("fully",))
        self.assertEqual(hydrogenation_types("non-hydrogenated oil"), ())

    def test_every_type_is_an_unrated_ingredient_note_without_invented_trans_fat(self) -> None:
        for text, title in (("hydrogenated fat", "Hydrogenated fat"), ("partially hydrogenated fat", "Partially hydrogenated fat"), ("fully hydrogenated fat", "Fully hydrogenated fat")):
            result = full(text)
            item = result["hydrogenated"]
            self.assertEqual((item["component"], item["level"], item["kind"], item["daily_percent"]), (title, "note", "ingredient", None))
            self.assertNotIn("trans_fat", result)
        self.assertIn("0.04 g", full("hydrogenated fat", trans_fat="0.04")["hydrogenated"]["detail"])


class AdditiveTests(unittest.TestCase):
    def test_parent_and_subtype_become_the_subtype(self) -> None:
        self.assertEqual(consolidate(["E322", "E322I", "E516"]), ("E322I", "E516"))
        self.assertEqual(consolidate(["e500(i)", "E500", "E500II"]), ("E500I", "E500II"))

    def test_different_additives_are_kept(self) -> None:
        codes = ["E150", "E150A", "E150D", "E32", "E320", "E322", "E1422", "E142"]
        self.assertEqual(consolidate(codes), tuple(codes))


class IdentityTests(unittest.TestCase):
    def test_label_check_belongs_to_one_barcode(self) -> None:
        self.assertIn("sesame", label_check("8901058005233")["allergen_warning"])
        self.assertIsNone(label_check("8901058005240"))
        self.assertIsNone(label_check(None))

    def test_provider_answer_for_another_barcode_is_refused(self) -> None:
        provider = OpenFoodFactsProvider()
        reply = {"status": 1, "product": {"code": "8901058005233", "product_name": "Other"}}
        with patch.object(provider, "_request_json", return_value=reply):
            self.assertIsNone(asyncio.run(provider.find_by_barcode("8901491100519")))


class KitKatRegressionTests(unittest.TestCase):
    """Barcode 8901058005233; expected per-serving figures are those printed on the pack."""

    def test_record_payload(self) -> None:
        payload = discovery_payload(asyncio.run(load_bundled_catalogue().find_by_barcode("8901058005233")))
        self.assertTrue(payload["barcode_valid"])
        self.assertEqual(payload["serving_amount"], {"value": 11.9, "unit": "g"})
        self.assertEqual(payload["pack_amount"], {"value": 11.9, "unit": "g"})
        self.assertEqual(payload["additives"], ["E322I", "E516"])
        self.assertEqual(payload["additives_listed"], ["E322", "E322I", "E516"])
        values = {item["nutrient_id"]: item["value"] for item in payload["nutrition_observations"]}
        self.assertEqual({key: values[key] for key in ("sugars", "added_sugars", "sodium", "salt", "trans_fat")},
                         {"sugars": "35.1", "added_sugars": "28.9", "sodium": "97.4", "salt": "0.2435", "trans_fat": "0.04"})
        cards = {item["id"]: item["level"] for item in payload["health"]["concerns"]}
        self.assertEqual(cards["hydrogenated"], "note")
        self.assertNotIn("sodium", cards)

    def test_missing_pack_size_is_not_invented(self) -> None:
        product = asyncio.run(load_bundled_catalogue().find_by_barcode("8901058005233"))
        payload = discovery_payload(replace(product, quantity=None))
        self.assertIsNone(payload["pack_amount"])
        self.assertIsNotNone(payload["serving_amount"])


class KurkureRegressionTests(unittest.TestCase):
    def test_the_catalogue_record(self) -> None:
        product = asyncio.run(load_bundled_catalogue().find_by_barcode("8901491100519"))
        values = {item.nutrient_id: item.value for item in product.nutrition}
        for key, expected in {"energy": "557", "fat": "33.7", "saturated_fat": "7.7", "sugars": "2.2", "salt": "1.99", "sodium": "796"}.items():
            self.assertEqual(values[key], Decimal(expected), key)
        self.assertEqual(parse_amount(product.quantity), (78, "g"))
        self.assertEqual(parse_amount(product.serving_size), (20, "g"))
        self.assertEqual(values.get("added_sugars"), Decimal("0.8"))


if __name__ == "__main__":
    unittest.main()
