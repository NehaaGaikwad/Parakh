"""Health-concern rules: thresholds, drinks, missing data and ingredient flags."""

from __future__ import annotations

import sys
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from parakh_api.intelligence.health import assess  # noqa: E402


def run(name: str = "Snack", *, quantity: str | None = "100 g", ingredients: str = "wheat", additives: tuple[str, ...] = (), **nutrients: str) -> dict:
    return assess(name=name, category=None, quantity=quantity, ingredients=(ingredients,), additives=additives, nutrients={key: Decimal(value) for key, value in nutrients.items()})


def levels(result: dict) -> dict[str, str]:
    return {item["id"]: item["level"] for item in result["concerns"]}


class HealthTests(unittest.TestCase):
    def test_bands_and_share_of_daily_value(self) -> None:
        result = run(sugars="30", sodium="200", saturated_fat="1")
        self.assertEqual(levels(result), {"sugars": "high", "sodium": "moderate"})
        # Total sugars have no reference value; sodium 200 mg is 10 % of 2000 mg.
        self.assertEqual([item["daily_percent"] for item in result["concerns"]], [None, 10])

    def test_drinks_use_halved_thresholds(self) -> None:
        self.assertEqual(levels(run("Cola", quantity="250 ml", sugars="12"))["sugars"], "high")
        self.assertEqual(levels(run(sugars="12"))["sugars"], "moderate")

    def test_salt_stands_in_for_sodium(self) -> None:
        self.assertEqual(levels(run(salt="2.5"))["sodium"], "high")

    def test_missing_values_are_reported_not_treated_as_zero(self) -> None:
        result = run()
        self.assertEqual(result["concerns"], [])
        self.assertIn("total sugars", result["not_supplied"])

    def test_impossible_values_are_ignored(self) -> None:
        self.assertEqual(run(sugars="450")["concerns"], [])

    def test_ingredient_flags(self) -> None:
        found = levels(run(ingredients="hydrogenated vegetable fat, colour (INS 102)", additives=("E951",)))
        self.assertEqual(found, {"hydrogenated": "note", "colours": "note", "sweeteners": "note"})
        self.assertNotIn("hydrogenated", levels(run(ingredients="non-hydrogenated fat")))


if __name__ == "__main__":
    unittest.main()
