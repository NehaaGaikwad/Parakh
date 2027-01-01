"""Indian daily reference values used to express a quantity as a share of a day.

Only nutrients named in the FSSAI labelling regulation have a value here. Total
sugars, protein, carbohydrates and fibre have none, so no percentage is shown
for them. WHO guidance and UK label bands are NOT reference values and live with
the health statements in ``intelligence/health.py``.
"""

from __future__ import annotations

SOURCE = {
    "authority": "FSSAI",
    "title": "Food Safety and Standards (Labelling and Display) Regulations, 2020, regulation 5(3)(b)",
    "url": "https://fssai.gov.in/docs/food-law/regulations/Comp_Labelling_Display_Version_IX_04_12_2026.pdf",
    "notified": "2020-11-17",
    "edition": "Compendium Version IX, dated 04.12.2026",
    "population": "Average adult, 2000 kcal per day",
    "definition": "Value on which the per-serve % contribution on Indian labels is calculated",
}

# nutrient_id: (amount per day, unit)
DAILY = {
    "energy": (2000, "kcal"),
    "fat": (67, "g"),
    "saturated_fat": (22, "g"),
    "trans_fat": (2, "g"),
    "added_sugars": (50, "g"),
    "sodium": (2000, "mg"),
    "salt": (5, "g"),
}


def payload() -> dict[str, object]:
    return {**SOURCE, "values": {key: {"amount": amount, "unit": unit} for key, (amount, unit) in DAILY.items()}}
