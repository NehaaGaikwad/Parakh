"""Build data/foods/indian-dishes.json from scripts/indian_dishes.txt.

The dishes are Parakh's own home-style recipes. Every number is the sum of the listed
ingredients in USDA FoodData Central, SR Legacy (public domain). Where SR Legacy has no
record for an Indian ingredient, the closest one is used and named on the dish.

    python -I scripts/build_indian_dishes.py <FoodData_Central_sr_legacy_food_json.zip>
"""

from __future__ import annotations

import json
import runpy
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(__file__).with_name("indian_dishes.txt")
OUTPUT = ROOT / "data" / "foods" / "indian-dishes.json"
LIBRARY = runpy.run_path(str(Path(__file__).with_name("build_food_library.py")), run_name="library")

# Ingredient -> exact SR Legacy description, and a note when it stands in for something else.
EXTRA: dict[str, tuple[str, str | None]] = {
    "ghee": ("Butter oil, anhydrous", None),
    "mustard oil": ("Oil, mustard", None),
    "ragi": ("Millet, raw", "ragi uses USDA millet"),
    "bajra": ("Millet, raw", "bajra uses USDA millet"),
    "sorghum": ("Sorghum grain", None),
    "poha": ("Rice, white, long-grain, regular, raw, unenriched", "poha uses USDA raw white rice"),
    "vermicelli": ("Semolina, unenriched", "vermicelli uses USDA semolina"),
    "moong dal": ("Mung beans, mature seeds, raw", "moong dal uses USDA whole mung beans"),
    "chana dal": ("Chickpeas (garbanzo beans, bengal gram), mature seeds, raw", "chana dal uses USDA chickpeas"),
    "urad whole": ("Mungo beans, mature seeds, raw", None),
    "masoor": ("Lentils, raw", None),
    "split peas": ("Peas, green, split, mature seeds, raw", None),
    "sattu": ("Chickpea flour (besan)", "sattu uses USDA chickpea flour"),
    "makhana": ("Seeds, lotus seeds, dried", "makhana uses USDA dried lotus seeds"),
    "paneer": ("Cheese, ricotta, whole milk", "paneer uses USDA whole-milk ricotta, which is moister than paneer"),
    "jaggery": ("Sugars, brown", "jaggery uses USDA brown sugar"),
    "bottle gourd": ("Gourd, white-flowered (calabash), raw", None),
    "ridge gourd": ("Gourd, dishcloth (towelgourd), raw", None),
    "bitter gourd": ("Balsam-pear (bitter gourd), pods, raw", None),
    "okra": ("Okra, raw", None),
    "eggplant": ("Eggplant, raw", None),
    "beans": ("Beans, snap, green, raw", None),
    "pumpkin": ("Pumpkin, raw", None),
    "drumstick": ("Drumstick pods, raw", None),
    "coriander": ("Coriander (cilantro) leaves, raw", None),
    "mustard greens": ("Mustard greens, raw", None),
    "tamarind": ("Tamarinds, raw", None),
    "coconut milk": ("Nuts, coconut milk, canned (liquid expressed from grated meat and water)", None),
    "carp": ("Fish, carp, raw", "fish uses USDA carp"),
    "mackerel": ("Fish, mackerel, Atlantic, raw", "fish uses USDA mackerel"),
    "shrimp": ("Crustaceans, shrimp, raw", None),
    "soya chunks": ("Soy flour, defatted", "soya chunks use USDA defatted soy flour"),
}
ALLERGEN = {"ghee": "milk", "paneer": "milk", "vermicelli": "gluten", "mustard oil": "mustard", "carp": "fish", "mackerel": "fish",
            "shrimp": "shellfish", "soya chunks": "soybeans"}


def main() -> int:
    archive = zipfile.ZipFile(sys.argv[1])
    records = json.loads(archive.read(archive.namelist()[0]))["SRLegacyFoods"]
    by_id = {item["fdcId"]: item for item in records}
    by_name = {item["description"].casefold(): item for item in records}
    chosen, notes = {}, {}
    for name, fdc_id in LIBRARY["I"].items():
        chosen[name] = by_id[fdc_id]
    missing = [text for text, _ in EXTRA.values() if text.casefold() not in by_name]
    if missing:
        raise SystemExit(f"No such USDA record: {missing}")
    for name, (description, note) in EXTRA.items():
        chosen[name] = by_name[description.casefold()]
        if note:
            notes[name] = note
    numbers, allergen_of = LIBRARY["NUMBERS"], {**LIBRARY["ALLERGEN_OF"], **ALLERGEN}

    def per100(name: str) -> dict[str, float]:
        return {numbers[row["nutrient"]["number"]]: float(row["amount"]) for row in chosen[name]["foodNutrients"]
                if row.get("nutrient", {}).get("number") in numbers and "amount" in row}

    dishes = []
    for line in SOURCE.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        kind, key, name, regions, unit, units, minutes, parts, article, tags = line.split("|")
        pairs = _parts(parts)
        rows = [(per100(ingredient), grams) for ingredient, grams in pairs]
        totals = {}
        for nutrient in numbers.values():
            if all(nutrient in values or (ingredient == "salt" and nutrient != "sodium") for (values, _), (ingredient, _) in zip(rows, pairs, strict=True)):
                totals[nutrient] = round(sum(values.get(nutrient, 0.0) * grams / 100 for values, grams in rows), 2)
        names = [ingredient for ingredient, _ in pairs]
        diet = ("nonveg" if {"chicken", "carp", "mackerel", "shrimp"} & set(names) else "egg" if "egg" in names
                else "vegetarian" if {"milk", "curd", "strained curd", "paneer", "ghee"} & set(names) else "vegan")
        dishes.append({
            "id": key, "kind": kind, "name": name, "regions": regions.split(), "unit": unit, "units": float(units), "prep_minutes": int(minutes),
            "article": article, "tags": tags.split(), "group": _GROUP[kind], "traits": [], "also": [], "method": None,
            "serving_g": round(sum(grams for _, grams in pairs), 1), "per_serving": totals,
            "ingredients": [{"name": ingredient, "grams": grams, "record": chosen[ingredient]["description"]} for ingredient, grams in pairs],
            "notes": sorted({notes[ingredient] for ingredient in names if ingredient in notes}),
            "allergens": sorted({allergen_of[ingredient] for ingredient in names if ingredient in allergen_of}), "diet": diet,
        })
    ids = [dish["id"] for dish in dishes]
    assert len(ids) == len(set(ids)), "duplicate dish id"
    OUTPUT.write_text(json.dumps({"source": "Parakh home-style recipes; values from USDA FoodData Central, SR Legacy (public domain)",
                                  "dishes": dishes}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(dishes)} dishes")
    return 0


def _parts(text: str) -> list[tuple[str, float]]:
    """"name grams, ..." where a name may itself contain a comma, such as "chickpeas, boiled"."""
    import re

    return [(name, float(grams)) for name, grams in re.findall(r"([a-z][a-z ,]*?) ([\d.]+)(?:, |$)", text)]


_GROUP = {"bf": "meal", "acc": "accompaniment", "roti": "staple", "rice": "staple", "dal": "protein", "nv": "protein", "sabzi": "vegetable",
          "raita": "dairy", "salad": "salad", "one": "meal", "snack": "snack"}

if __name__ == "__main__":
    raise SystemExit(main())
