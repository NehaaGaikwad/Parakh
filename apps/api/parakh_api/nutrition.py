"""Canonical, provenance-preserving nutrition observations.

Canonical identifiers: ``sugars`` is TOTAL sugars and ``added_sugars`` is added
sugars; neither is ever derived from the other. ``sodium`` (mg) and ``salt`` (g)
are separate; one is calculated from the other only when it is not supplied, and
the calculated observation says so. Supplied values are never overwritten.
Problems are recorded on the observation instead of silently dropping data.
"""

from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Any


class MeasurementBasis(StrEnum):
    PER_100_G = "per_100g"
    PER_100_ML = "per_100ml"
    PER_SERVING = "per_serving"
    PER_PACKAGE = "per_package"
    UNKNOWN = "unknown"


NUTRIENT_ALIASES = {
    "energy_kcal_100g": ("energy", "kcal"), "energy-kcal_100g": ("energy", "kcal"),
    "sugars_100g": ("sugars", "g"), "salt_100g": ("salt", "g"),
    "added-sugars_100g": ("added_sugars", "g"), "added_sugars_100g": ("added_sugars", "g"),
    "saturated_fat_100g": ("saturated_fat", "g"), "saturated-fat_100g": ("saturated_fat", "g"),
    "fiber_100g": ("fiber", "g"), "proteins_100g": ("protein", "g"),
    "carbohydrates_100g": ("carbohydrates", "g"), "fat_100g": ("fat", "g"),
    "trans-fat_100g": ("trans_fat", "g"), "trans_fat_100g": ("trans_fat", "g"),
    "sodium_100g": ("sodium", "mg"),
    "energyKcal100g": ("energy", "kcal"), "sugars100g": ("sugars", "g"), "salt100g": ("salt", "g"),
    "addedSugars100g": ("added_sugars", "g"),
    "saturatedFat100g": ("saturated_fat", "g"), "fiber100g": ("fiber", "g"), "proteins100g": ("protein", "g"),
    "carbohydrates100g": ("carbohydrates", "g"), "fat100g": ("fat", "g"),
    "transFat100g": ("trans_fat", "g"), "sodium100g": ("sodium", "mg"),
}

# Salt is sodium chloride: salt = sodium x 2.5 (the factor behind FSSAI's "2000 mg sodium (5 g salt)").
SALT_PER_SODIUM = Decimal("2.5")
# Supplied salt and sodium may differ by label rounding: the larger of 0.05 g salt or 5 %.
SALT_TOLERANCE_G = Decimal("0.05")
SALT_TOLERANCE_RATIO = Decimal("0.05")
_PART_TOLERANCE_G = Decimal("0.5")
_PARTS = (("sugars", "carbohydrates"), ("added_sugars", "sugars"), ("saturated_fat", "fat"), ("trans_fat", "fat"))
# Issues that make a value unusable for calculations and classifications.
BLOCKING_ISSUES = frozenset({"salt_sodium_conflict", "implausible_value", "exceeds_parent_nutrient", "provider_estimate"})


@dataclass(frozen=True, slots=True)
class NutritionObservation:
    nutrient_id: str
    value: Decimal | None
    unit: str | None
    basis: MeasurementBasis
    source_provider: str
    retrieved_at: datetime
    review_state: str = "not_evaluated"
    original_field: str | None = None
    original_value: str | None = None
    original_unit: str | None = None
    derivation: str | None = None
    issues: tuple[str, ...] = ()

    @property
    def usable(self) -> bool:
        return self.value is not None and not BLOCKING_ISSUES.intersection(self.issues)

    def payload(self) -> dict[str, Any]:
        result = asdict(self)
        result["value"] = _plain(self.value) if self.value is not None else None
        result["basis"] = self.basis.value
        result["retrieved_at"] = self.retrieved_at.isoformat()
        result["issues"] = list(self.issues)
        return result


def normalize_nutrition(
    raw: object,
    *,
    provider: str,
    retrieved_at: datetime,
    basis: MeasurementBasis = MeasurementBasis.PER_100_G,
    estimated: Collection[str] = (),
) -> tuple[NutritionObservation, ...]:
    """Supplied values first, then any derived salt/sodium. ``estimated`` lists fields the provider guessed."""
    if not isinstance(raw, dict):
        return ()
    observations: dict[str, NutritionObservation] = {}
    for field, raw_value in raw.items():
        alias = NUTRIENT_ALIASES.get(field)
        if alias is None:
            continue
        value = _decimal(raw_value)
        if value is None or value < 0:
            continue
        nutrient_id, unit = alias
        if nutrient_id in observations:
            continue
        original_unit = unit
        if provider == "open_food_facts" and nutrient_id == "sodium":
            value *= 1000  # Open Food Facts supplies sodium in grams; Parakh reports milligrams
            original_unit = "g"
        limit = {"energy": 900, "sodium": 40000}.get(nutrient_id, 100)
        issues = ("implausible_value",) if value > limit else ()
        if field in estimated:
            issues += ("provider_estimate",)
        observations[nutrient_id] = NutritionObservation(
            nutrient_id, value, unit, basis, provider, retrieved_at,
            original_field=field, original_value=str(raw_value), original_unit=original_unit, issues=issues,
        )
    _check_consistency(observations)
    _derive_salt_or_sodium(observations)
    return tuple(observations.values())


def _flag(observations: dict[str, NutritionObservation], key: str, issue: str) -> None:
    item = observations[key]
    if issue not in item.issues:
        observations[key] = replace(item, issues=(*item.issues, issue))


def _check_consistency(observations: dict[str, NutritionObservation]) -> None:
    salt, sodium = observations.get("salt"), observations.get("sodium")
    if salt and sodium:
        expected = sodium.value * SALT_PER_SODIUM / 1000
        if abs(salt.value - expected) > max(SALT_TOLERANCE_G, expected * SALT_TOLERANCE_RATIO):
            _flag(observations, "salt", "salt_sodium_conflict")
            _flag(observations, "sodium", "salt_sodium_conflict")
    energy = observations.get("energy")
    if energy:
        # Energy far below what the record's own protein, carbohydrate and fat provide cannot be right.
        grams = {key: observations[key].value for key in ("protein", "carbohydrates", "fat") if key in observations}
        expected = 4 * (grams.get("protein", 0) + grams.get("carbohydrates", 0)) + 9 * grams.get("fat", 0)
        if expected > 20 and energy.value < expected / 4:
            _flag(observations, "energy", "implausible_value")
    for part, whole in _PARTS:
        if part in observations and whole in observations and observations[part].usable and observations[whole].usable:
            if observations[part].value > observations[whole].value + _PART_TOLERANCE_G:
                _flag(observations, part, "exceeds_parent_nutrient")


def _derive_salt_or_sodium(observations: dict[str, NutritionObservation]) -> None:
    for source, target, unit, factor, formula in (
        ("sodium", "salt", "g", SALT_PER_SODIUM / 1000, "salt (g) = sodium (mg) x 2.5 / 1000"),
        ("salt", "sodium", "mg", 1000 / SALT_PER_SODIUM, "sodium (mg) = salt (g) x 400"),
    ):
        item = observations.get(source)
        if item is not None and target not in observations:
            observations[target] = NutritionObservation(
                target, item.value * factor, unit, item.basis, item.source_provider, item.retrieved_at,
                derivation=formula, issues=item.issues,
            )


_AMOUNT = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(kg|kilograms?|gms?|grams?|g|ml|millilit(?:re|er)s?|cl|ltr|lit(?:re|er)s?|l)\b", re.IGNORECASE)
_MULTIPACK = re.compile(r"^\s*(\d{1,3})\s*[x×*]\s*(\d+(?:[.,]\d+)?)\s*(kg|gms?|grams?|g|ml|cl|ltr|l)\s*$", re.IGNORECASE)
_FACTORS = {"kg": (1000, "g"), "g": (1, "g"), "gm": (1, "g"), "gram": (1, "g"), "ml": (1, "ml"), "cl": (10, "ml"), "l": (1000, "ml"), "ltr": (1000, "ml")}


def _unit_of(word: str) -> tuple[int, str]:
    word = word.casefold()
    if word.startswith("kilo"):
        return _FACTORS["kg"]
    if word.startswith("millil"):
        return _FACTORS["ml"]
    if word.startswith("lit"):
        return _FACTORS["l"]
    return _FACTORS[word.rstrip("s")]


def parse_amount(text: str | None) -> tuple[Decimal, str] | None:
    """A pack or serving size in g or ml, or None when the text is ambiguous.

    "78 g", "1 portion (30 g)" and "4 x 70 g" are read; "2 pieces" or two
    different weights are not, because guessing would corrupt every calculation.
    """
    if not text:
        return None
    multipack = _MULTIPACK.match(text)
    if multipack:
        factor, unit = _unit_of(multipack.group(3))
        amount = Decimal(multipack.group(1)) * Decimal(multipack.group(2).replace(",", ".")) * factor
        return (amount, unit) if 0 < amount <= 50000 else None
    if re.search(r"\d\s*[x×*+]\s*\d", text):
        return None
    found = set()
    for number, word in _AMOUNT.findall(text):
        factor, unit = _unit_of(word)
        found.add((Decimal(number.replace(",", ".")) * factor, unit))
    if len(found) != 1:
        return None
    amount, unit = found.pop()
    return (amount, unit) if 0 < amount <= 50000 else None


def _plain(value: Decimal) -> str:
    """Exact decimal without exponent or padding zeros (no rounding)."""
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _decimal(value: object) -> Decimal | None:
    if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
        return None
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return parsed if parsed.is_finite() else None
