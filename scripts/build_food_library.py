"""Build data/foods/alternatives.json: unpackaged foods and simple meals for substitutions.

Every number comes from USDA FoodData Central, SR Legacy (public domain). A meal is
the sum of its stated ingredients, so it includes the cooking oil listed and no salt.
Foods with no suitable USDA record carry no numbers.

    python -I scripts/build_food_library.py <FoodData_Central_sr_legacy_food_json.zip>
"""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

OUTPUT = Path(__file__).resolve().parents[1] / "data" / "foods" / "alternatives.json"
NUMBERS = {"208": "energy", "203": "protein", "204": "fat", "606": "saturated_fat", "605": "trans_fat",
           "205": "carbohydrates", "291": "fiber", "269": "sugars", "307": "sodium"}
OATS, BULGUR, CARROT, PEAS, ONION, TOMATO, OIL, CUCUMBER = 173904, 170688, 170393, 170419, 170000, 170457, 171025, 168409
VEGETABLES = ((CARROT, 30), (PEAS, 30), (ONION, 30), (TOMATO, 40))
GLUTEN, MILK, SOY, PEANUTS, NUTS, SESAME = "gluten", "milk", "soybeans", "peanuts", "nuts", "sesame"

# id, name, other names, category, type, roles, preparation, ingredients (FDC id, grams), allergens
FOODS = (
    ("vegetable-oats", "Vegetable oats", ("masala oats, homemade",), "Homemade meal", "meal", ("instant_meal", "breakfast"), "40 g dry oats, 130 g vegetables and 5 g oil, cooked in water.", ((OATS, 40), *VEGETABLES, (OIL, 5)), (GLUTEN,)),
    ("vegetable-dalia", "Vegetable dalia", ("daliya", "broken wheat"), "Homemade meal", "meal", ("instant_meal", "breakfast"), "50 g dry cracked wheat, 130 g vegetables and 5 g oil, cooked in water. Values use USDA bulgur, the closest record to dalia.", ((BULGUR, 50), *VEGETABLES, (OIL, 5)), (GLUTEN,)),
    ("vegetable-poha", "Vegetable poha", ("pohe", "aval"), "Homemade meal", "meal", ("instant_meal", "breakfast"), "Flattened rice with onion, peas and a little oil.", None, ()),
    ("dal-brown-rice", "Dal with brown rice", ("dal chawal",), "Homemade meal", "meal", ("instant_meal",), "150 g cooked lentils and 150 g cooked brown rice with 5 g oil.", ((172421, 150), (169704, 150), (OIL, 5)), ()),
    ("oats-porridge", "Oats porridge with banana", ("oatmeal",), "Homemade meal", "meal", ("breakfast",), "40 g dry oats, 150 g low-fat milk and half a banana.", ((OATS, 40), (170872, 150), (173944, 60)), (GLUTEN, MILK)),
    ("chana-chaat", "Boiled chana chaat", ("chole chaat", "kabuli chana"), "Homemade snack", "meal", ("crunchy_snack", "instant_meal"), "100 g boiled chickpeas with onion, tomato and cucumber.", ((173757, 100), (ONION, 30), (TOMATO, 40), (CUCUMBER, 40)), ()),
    ("moong-chaat", "Boiled moong chaat", ("green gram chaat",), "Homemade snack", "meal", ("crunchy_snack",), "120 g boiled whole moong with onion, tomato and cucumber.", ((174257, 120), (ONION, 30), (TOMATO, 40), (CUCUMBER, 40)), ()),
    ("roasted-chana", "Roasted chana", ("bhuna chana", "phutana"), "Pulses", "food", ("crunchy_snack", "sweet_snack", "nuts"), "Dry roasted Bengal gram, without added salt.", None, ()),
    ("roasted-makhana", "Roasted makhana", ("fox nuts", "phool makhana"), "Seeds", "food", ("crunchy_snack",), "Dry roasted with little or no oil and salt.", None, ()),
    ("plain-popcorn", "Plain air-popped popcorn", ("unsalted popcorn",), "Whole grain", "food", ("crunchy_snack",), "Popped without oil or salt.", ((170246, 30),), ()),
    ("roasted-peanuts", "Dry roasted peanuts, unsalted", ("moongfali", "groundnuts"), "Nuts and seeds", "food", ("crunchy_snack", "sweet_snack", "nuts", "peanut or nut butter"), "Dry roasted, no salt.", ((173806, 30),), (PEANUTS,)),
    ("almonds", "Almonds", ("badam",), "Nuts and seeds", "food", ("sweet_snack", "nuts"), "Plain, unsalted.", ((170567, 28),), (NUTS,)),
    ("walnuts", "Walnuts", ("akhrot",), "Nuts and seeds", "food", ("sweet_snack", "nuts"), "Plain.", ((170187, 28),), (NUTS,)),
    ("apple", "Apple", ("seb",), "Fruit", "fruit", ("sweet_snack",), "One medium apple, with skin.", ((171688, 180),), ()),
    ("banana", "Banana", ("kela",), "Fruit", "fruit", ("sweet_snack",), "One medium banana.", ((173944, 120),), ()),
    ("guava", "Guava", ("amrud", "peru"), "Fruit", "fruit", ("sweet_snack",), "One medium guava.", ((173044, 110),), ()),
    ("orange", "Orange", ("santra",), "Fruit", "fruit", ("sweet_snack", "beverage"), "One whole orange, not juiced.", ((169097, 130),), ()),
    ("crunchy-vegetables", "Carrot and cucumber sticks", ("gajar", "kheera"), "Vegetables", "food", ("crunchy_snack",), "Raw, with lemon.", ((CARROT, 60), (CUCUMBER, 90)), ()),
    ("sweet-potato", "Boiled sweet potato", ("shakarkandi",), "Vegetables", "food", ("sweet_snack",), "Boiled without skin or salt.", ((168484, 150),), ()),
    ("plain-curd", "Plain low-fat curd", ("dahi",), "Dairy", "food", ("sweet_snack", "curd"), "Unsweetened.", ((170886, 100),), (MILK,)),
    ("hung-curd", "Fat-free strained curd", ("hung curd", "Greek yoghurt"), "Dairy", "food", ("curd", "mayonnaise"), "Unsweetened.", ((170894, 100),), (MILK,)),
    ("tofu", "Firm tofu", ("soya paneer",), "Soy protein", "food", ("protein_dairy",), "Plain firm tofu; use where paneer would go.", ((172475, 100),), (SOY,)),
    ("hummus", "Homemade hummus", ("chickpea spread",), "Spread", "meal", ("mayonnaise",), "Chickpeas with sesame paste, lemon and oil, as recorded by USDA.", ((172454, 15),), (SESAME,)),
    ("low-fat-milk", "Low-fat milk", ("toned or double toned is closest",), "Dairy", "drink", ("milk", "milk_drink"), "1% fat milk.", ((170872, 200),), (MILK,)),
    ("soy-milk", "Unsweetened soya milk", ("soy drink",), "Soy drink", "drink", ("milk", "milk_drink"), "Unsweetened, fortified.", ((175215, 200),), (SOY,)),
    ("chaas", "Plain chaas", ("buttermilk", "majjige", "taak"), "Homemade drink", "drink", ("beverage", "milk_drink"), "60 g low-fat curd whisked into 190 g water, no salt.", ((170886, 60), (174158, 190)), (MILK,)),
    ("water", "Plain water", ("paani",), "Drink", "drink", ("beverage",), "Nothing added.", ((174158, 250),), ()),
    ("lemon-water", "Unsweetened lemon water", ("nimbu pani",), "Homemade drink", "drink", ("beverage",), "240 g water and one tablespoon of lemon juice, no sugar or salt.", ((174158, 240), (167747, 15)), ()),
    ("coconut-water", "Tender coconut water", ("nariyal pani", "elaneer"), "Drink", "drink", ("beverage",), "Fresh, nothing added.", ((170174, 240),), ()),
)


def main() -> int:
    archive = zipfile.ZipFile(sys.argv[1])
    foods = {food["fdcId"]: food for food in json.loads(archive.read(archive.namelist()[0]))["SRLegacyFoods"]}

    def per100(fdc: int) -> dict[str, float]:
        return {NUMBERS[row["nutrient"]["number"]]: float(row["amount"]) for row in foods[fdc]["foodNutrients"]
                if row.get("nutrient", {}).get("number") in NUMBERS and "amount" in row}

    entries = []
    for key, name, also, category, kind, roles, preparation, parts, allergens in FOODS:
        serving, sources = None, []
        totals: dict[str, float] = {}
        if parts:
            rows = [(per100(fdc), grams) for fdc, grams in parts]
            serving = sum(grams for _, grams in parts)
            # A nutrient missing from any ingredient is unknown for the whole dish, never zero.
            for nutrient in NUMBERS.values():
                if all(nutrient in values for values, _ in rows):
                    totals[nutrient] = round(sum(values[nutrient] * grams / 100 for values, grams in rows), 2)
            sources = [{"fdc_id": fdc, "description": foods[fdc]["description"], "grams": grams} for fdc, grams in parts]
        entries.append({
            "id": key, "name": name, "also": list(also), "category": category, "type": kind, "roles": list(roles),
            "preparation": preparation, "serving_g": serving, "per_serving": totals or None, "ingredients": sources,
            "allergens": list(allergens), "vegetarian": True, "vegan": MILK not in allergens,
            "verification": "usda_reference" if parts else "no_composition_data",
        })
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps({
        "source": "USDA FoodData Central, SR Legacy (April 2018), public domain",
        "source_url": "https://fdc.nal.usda.gov/", "foods": entries,
    }, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(entries)} foods, {sum(1 for item in entries if item['per_serving'])} with numbers")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
