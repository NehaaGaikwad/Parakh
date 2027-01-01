"""Canonical, provenance-preserving nutrition observations."""

from __future__ import annotations

from dataclasses import asdict, dataclass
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
    "saturated_fat_100g": ("saturated_fat", "g"), "saturated-fat_100g": ("saturated_fat", "g"),
    "fiber_100g": ("fiber", "g"), "proteins_100g": ("protein", "g"),
    "carbohydrates_100g": ("carbohydrates", "g"), "fat_100g": ("fat", "g"),
    "trans-fat_100g": ("trans_fat", "g"), "trans_fat_100g": ("trans_fat", "g"),
    "sodium_100g": ("sodium", "mg"),
    "energyKcal100g": ("energy", "kcal"), "sugars100g": ("sugars", "g"), "salt100g": ("salt", "g"),
    "saturatedFat100g": ("saturated_fat", "g"), "fiber100g": ("fiber", "g"), "proteins100g": ("protein", "g"),
    "carbohydrates100g": ("carbohydrates", "g"), "fat100g": ("fat", "g"),
    "transFat100g": ("trans_fat", "g"), "sodium100g": ("sodium", "mg"),
}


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

    def payload(self) -> dict[str, Any]:
        result = asdict(self)
        result["value"] = str(self.value) if self.value is not None else None
        result["basis"] = self.basis.value
        result["retrieved_at"] = self.retrieved_at.isoformat()
        return result


def normalize_nutrition(raw: object, *, provider: str, retrieved_at: datetime) -> tuple[NutritionObservation, ...]:
    if not isinstance(raw, dict):
        return ()
    observations: list[NutritionObservation] = []
    for field, raw_value in raw.items():
        alias = NUTRIENT_ALIASES.get(field)
        if alias is None:
            continue
        value = _decimal(raw_value)
        if value is None or value < 0:
            continue
        nutrient_id, unit = alias
        if provider == "open_food_facts" and nutrient_id == "sodium":
            value *= 1000  # Open Food Facts supplies sodium in grams; Parakh reports milligrams
        observations.append(NutritionObservation(nutrient_id, value, unit, MeasurementBasis.PER_100_G, provider, retrieved_at, original_field=field, original_value=str(raw_value)))
    return tuple(observations)


def _decimal(value: object) -> Decimal | None:
    if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
