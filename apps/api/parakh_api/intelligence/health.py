"""Health concerns for a product, from declared nutrition and listed ingredients.

These are population-level statements about regularly eating too much of something.
They are not a prediction for any person, and no disease probability is computed for
a product. Every statement carries its source. A product with no concern listed has
not been shown to be healthy.

Classification
* "High" / "moderate" use the UK front-of-pack criteria (Department of Health,
  "Guide to creating a front of pack nutrition label", tables 2 and 3): total
  sugars, salt, fat and saturated fat, per 100 g or 100 ml, plus the per-portion
  "high" criteria for large portions. These are not Indian law.
* No band is applied to trans fat, added sugars, or a liquid that is not
  recognisably a drink: no verified criterion covers them.
* Shares of a day use FSSAI reference values (``reference_values.py``). Total
  sugars have none; only added sugars are compared with the added-sugar value.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from decimal import Decimal

from ..nutrition import MeasurementBasis, NutritionObservation, parse_amount
from ..reference_values import DAILY
from ..reference_values import payload as reference_payload

_UK = ("UK Department of Health front-of-pack guidance", "https://assets.publishing.service.gov.uk/media/5a80cd03ed915d74e33fc7c5/FoP_Nutrition_labelling_UK_guidance.pdf")
_SOURCES = {
    "sugars": ("WHO: reducing sugars intake", "https://www.who.int/news/item/04-03-2015-who-calls-on-countries-to-reduce-sugars-intake-among-adults-and-children"),
    "saturated_fat": ("WHO: guidelines on fats and carbohydrates (2023)", "https://www.who.int/news/item/17-07-2023-who-updates-guidelines-on-fats-and-carbohydrates"),
    "fat": ("WHO: healthy diet", "https://www.who.int/news-room/fact-sheets/detail/healthy-diet"),
    "trans_fat": ("WHO: trans fat", "https://www.who.int/news-room/fact-sheets/detail/trans-fat"),
    "sodium": ("WHO: sodium reduction", "https://www.who.int/news-room/fact-sheets/detail/sodium-reduction"),
    "hydrogenated": ("FSSAI rules: foods using these fats must declare trans fat", "https://fssai.gov.in/docs/food-law/regulations/Comp_Labelling_Display_Version_IX_04_12_2026.pdf"),
    "colours": ("EU Regulation 1333/2008, Annex V", "https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:02008R1333-20231029"),
    "aspartame": ("WHO: aspartame assessment (2023)", "https://www.who.int/news/item/14-07-2023-aspartame-hazard-and-risk-assessment-results-released"),
    "sweeteners": ("WHO: non-sugar sweeteners guideline (2023)", "https://www.who.int/news/item/15-05-2023-who-advises-not-to-use-non-sugar-sweeteners-for-weight-control-in-newly-released-guideline"),
    "msg": ("FSSAI Labelling and Display Regulations", "https://fssai.gov.in/docs/food-law/regulations/Comp_Labelling_Display_Version_IX_04_12_2026.pdf"),
}

# Per 100 g (food) or 100 ml (drink): moderate above, high above. Per portion: high above,
# applied only to food portions over 100 g and drink portions over 150 ml. Salt is in g.
_FOOD = {"sugars": ("5", "22.5", "27"), "salt": ("0.3", "1.5", "1.8"), "saturated_fat": ("1.5", "5", "6"), "fat": ("3", "17.5", "21")}
_DRINK = {"sugars": ("2.5", "11.25", "13.5"), "salt": ("0.3", "0.75", "0.9"), "saturated_fat": ("0.75", "2.5", "3"), "fat": ("1.5", "8.75", "10.5")}
_NAMES = {"sugars": "Total sugars", "salt": "Salt", "saturated_fat": "Saturated fat", "fat": "Total fat"}
_EFFECTS: dict[str, tuple[str, tuple[str, ...]]] = {
    "sugars": ("WHO's advice is about free sugars (added sugar, and sugar in honey, syrups and juices), which it links to unhealthy weight gain and tooth decay. Labels do not state free sugars, so that advice cannot be applied to this total.", ("Overweight and obesity", "Tooth decay")),
    "salt": ("Regularly eating too much sodium raises blood pressure, which increases the risk of heart and blood vessel disease. WHO also associates high intake with stomach cancer and kidney disease.", ("High blood pressure", "Heart disease and stroke")),
    "saturated_fat": ("WHO advises keeping saturated fat under 10% of daily energy, to lower the risk of heart and blood vessel disease.", ("Heart disease",)),
    "fat": ("WHO advises adults to keep total fat to 30% of daily energy or less, to help prevent unhealthy weight gain.", ("Overweight and obesity",)),
    "trans_fat": ("WHO advises keeping trans fat under 1% of daily energy because it raises the risk of heart disease. No High or Medium band has been verified for a single food.", ()),
}
_LIQUID = re.compile(r"\d\s*(?:ml|l|ltr|lit(?:re|er)s?|cl)\b", re.IGNORECASE)
_DRINK_WORDS = re.compile(r"\b(?:juice|soda|cola|drink|water|beverage|squash|lassi|buttermilk|milk|shake|smoothie|tea|nectar)s?\b", re.IGNORECASE)
_POWDER = re.compile(r"\b(?:powder|concentrate|mix|tea bags?|condensed|syrup)\b", re.IGNORECASE)
_HYDROGENATED = re.compile(r"(?<!non-)(?<!non )(?<!non)(?:\b(partially|fully|completely)[\s-]+)?\bhydrogenated\b|\bvanaspati\b", re.IGNORECASE)
_NOT_DRINK = re.compile(r"\b(?:oil|ghee|sauce|ketchup|vinegar|ice cream|dressing|chocolate bar)\b", re.IGNORECASE)
_COLOURS = {"102": "tartrazine", "104": "quinoline yellow", "110": "sunset yellow", "122": "carmoisine", "124": "ponceau 4R", "129": "allura red"}
_SWEETENERS = {"950": "acesulfame K", "951": "aspartame", "954": "saccharin", "955": "sucralose", "960": "steviol glycosides", "961": "neotame"}


def band(key: str, value: float, *, drink: bool) -> str:
    """"low", "moderate" or "high" per 100 g or ml, for "sugars", "salt" (g), "saturated_fat" or "fat"."""
    low, high, _ = (_DRINK if drink else _FOOD)[key]
    amount = Decimal(str(value))
    return "high" if amount > Decimal(high) else "moderate" if amount > Decimal(low) else "low"


def _number(value: Decimal) -> str:
    return format(value.quantize(Decimal("0.01")).normalize(), "f")


def measurement_unit(quantity: str | None, data_per: str | None = None) -> str:
    """Whether catalogue "per 100" values refer to grams or millilitres."""
    return "ml" if data_per == "100ml" or bool(quantity and _LIQUID.search(quantity)) else "g"


# Dry or concentrated goods in the drinks aisle are weighed, so a missing size is not ambiguous in the same way.
_DRY_DRINK = re.compile(r"\b(?:powder|concentrate|mix|preparations?|syrup|tea|teas|coffees?)\b", re.IGNORECASE)


def record_basis(name: str, category: str | None, quantity: str | None, aisle: str | None, observations: Sequence[NutritionObservation]) -> MeasurementBasis:
    """What a record's "per 100" values refer to, judged from everything the record says.

    The provider labels values "per 100 g" by default, including for many drinks.
    A size in the pack quantity or the name settles it. A drink with neither is
    reported as unknown rather than treated as grams.
    """
    if observations and observations[0].basis is MeasurementBasis.PER_100_ML:
        return MeasurementBasis.PER_100_ML
    pack = parse_amount(quantity)
    if pack:
        return MeasurementBasis.PER_100_ML if pack[1] == "ml" else MeasurementBasis.PER_100_G
    if measurement_unit(quantity) == "ml" or measurement_unit(name) == "ml":
        return MeasurementBasis.PER_100_ML
    if aisle == "beverages" and not _DRY_DRINK.search(f"{name} {category or ''}"):
        return MeasurementBasis.UNKNOWN
    return MeasurementBasis.PER_100_G


def is_drink(name: str, category: str | None, quantity: str | None) -> bool:
    text = f"{name} {category or ''}"
    if _POWDER.search(text) or _NOT_DRINK.search(text):
        return False
    return bool(_DRINK_WORDS.search(text))


def _concern(
    key: str, component: str, level: str, detail: str, effect: str, conditions: Iterable[str], source: str, *,
    kind: str = "ingredient", conditions_label: str = "", also_linked: Iterable[str] = (),
    daily_percent: int | None = None, daily_nutrient: str | None = None, threshold: str | None = None,
) -> dict[str, object]:
    label, url = _SOURCES[source]
    return {
        "id": key, "kind": kind, "component": component, "level": level, "detail": detail,
        "daily_percent": daily_percent, "daily_nutrient": daily_nutrient, "threshold": threshold, "effect": effect,
        "conditions_label": conditions_label, "conditions": list(conditions), "also_linked": list(also_linked),
        "source_label": label, "source_url": url,
    }


def _nutrient_concerns(values: dict[str, Decimal], *, unit: str, drink: bool, serving: Decimal | None) -> list[dict[str, object]]:
    per = f"per 100 {unit}"
    found: list[dict[str, object]] = []
    # A liquid that is not recognisably a drink has no applicable criterion.
    bands = _DRINK if drink else _FOOD if unit == "g" else {}
    for nutrient, limits in bands.items():
        value = values.get(nutrient)
        if value is None:
            continue
        moderate, high, portion_high = (Decimal(limit) for limit in limits)
        portion = value * serving / 100 if serving and serving > (150 if drink else 100) else None
        large_portion = portion is not None and portion > portion_high
        if value <= moderate and not large_portion:
            continue
        level = "high" if value > high or large_portion else "moderate"
        daily_key, daily_value = nutrient, value
        component, key = _NAMES[nutrient], nutrient
        amount = f"{_number(value)} g {_NAMES[nutrient].lower()} {per}"
        conditions_label, also_linked = "Regularly eating too much is linked to", ()
        effect, conditions = _EFFECTS[nutrient]
        if nutrient == "salt":
            component, key, daily_key, daily_value = "Sodium", "sodium", "sodium", value * 400
            amount = f"{_number(daily_value)} mg sodium {per} (equivalent to {_number(value)} g salt)"
            also_linked = ("Stomach cancer", "Kidney disease")
        elif nutrient == "sugars":
            # The share of a day is only ever added sugars against the added-sugar value.
            daily_key, daily_value = "added_sugars", values.get("added_sugars")
            conditions_label = "WHO links a high intake of free sugars to"
            if daily_value is None:
                amount = f"Total sugars are {_number(value)} g {per}. This counts sugars from all sources. Added sugars are not in this record, so their amount cannot be determined."
            else:
                amount = f"Total sugars are {_number(value)} g {per}, of which added sugars are {_number(daily_value)} g."
        if large_portion:
            amount += f" One serving holds {_number(portion)} g."
        share = None if daily_value is None else round(daily_value / DAILY[daily_key][0] * 100)
        by_portion = large_portion and value <= high
        limit = portion_high if by_portion else high if level == "high" else moderate
        threshold = f"UK {'total-sugar ' if nutrient == 'sugars' else ''}label threshold for adults: above {limit} g{' salt' if nutrient == 'salt' else ''} {'per serving' if by_portion else per} counts as {'High' if level == 'high' else 'Medium'} ({'drinks' if drink else 'foods'}). Not an Indian legal limit."
        found.append(_concern(key, component, level, amount, effect, conditions, key, kind="nutrient", conditions_label=conditions_label, also_linked=also_linked, daily_percent=share, daily_nutrient=None if daily_value is None else daily_key, threshold=threshold))
    trans = values.get("trans_fat")
    if trans is not None and trans > 0:
        effect, conditions = _EFFECTS["trans_fat"]
        found.append(_concern("trans_fat", "Trans fat", "note", f"{_number(trans)} g trans fat {per}", effect, conditions, "trans_fat", kind="nutrient", daily_percent=round(trans / DAILY["trans_fat"][0] * 100), daily_nutrient="trans_fat"))
    return found


def hydrogenation_types(text: str) -> tuple[str, ...]:
    """'partially', 'fully' or 'unspecified' for each kind of hydrogenation the ingredients state."""
    found = {(match.group(1) or "unspecified").casefold() for match in _HYDROGENATED.finditer(text)}
    return tuple(sorted({"fully" if kind == "completely" else kind for kind in found}))


def _hydrogenated_note(text: str, trans: Decimal | None, per: str) -> dict[str, object] | None:
    kinds = hydrogenation_types(text)
    if not kinds:
        return None
    if "partially" in kinds:
        component, effect = "Partially hydrogenated fat", "Partially hydrogenated oils are a main industrial source of trans fat. The ingredient list alone does not show how much this product contains."
    elif kinds == ("fully",):
        component, effect = "Fully hydrogenated fat", "Full hydrogenation is a different process from partial hydrogenation. The ingredient list alone does not show how much trans fat this product contains."
    else:
        component, effect = "Hydrogenated fat", "The ingredient list does not say whether it is partially or fully hydrogenated, and does not show how much trans fat this product contains."
    declared = f"Declared trans fat: {_number(trans)} g {per}." if trans is not None else "Trans fat is not in this record; check the nutrition table on the pack."
    return _concern("hydrogenated", component, "note", f"Listed in the ingredients. {declared}", effect, (), "hydrogenated")


def _ingredient_concerns(text: str, additives: Iterable[str], trans: Decimal | None = None, per: str = "per 100 g") -> list[dict[str, object]]:
    """Observations about what is listed. They carry no quantity, so none is rated High or Medium."""
    lowered = text.casefold()
    codes = {match.group(1) for code in additives if (match := re.match(r"E(\d{3})", code))}
    codes |= set(re.findall(r"\bins\s*[-:]?\s*(\d{3})", lowered))
    found: list[dict[str, object]] = []
    if note := _hydrogenated_note(lowered, trans, per):
        found.append(note)
    colours = [name for code, name in _COLOURS.items() if code in codes or name.casefold() in lowered]
    if colours:
        found.append(_concern("colours", "Synthetic food colour", "note", ", ".join(colours), "The EU requires a warning on foods with these colours: they may have an adverse effect on activity and attention in children.", (), "colours"))
    sweeteners = [name for code, name in _SWEETENERS.items() if code in codes or name.casefold() in lowered]
    if sweeteners:
        effect = "WHO advises against relying on non-sugar sweeteners for weight control; links with type 2 diabetes and heart disease rest on low-certainty evidence."
        if "aspartame" in sweeteners:
            effect += " IARC classes aspartame as possibly carcinogenic (Group 2B, limited evidence); the WHO/FAO committee kept the acceptable daily intake at 40 mg per kg of body weight. People with phenylketonuria must avoid it."
        found.append(_concern("sweeteners", "Non-sugar sweetener", "note", ", ".join(sweeteners), effect, (), "aspartame" if "aspartame" in sweeteners else "sweeteners"))
    if "621" in codes or "monosodium glutamate" in lowered:
        found.append(_concern("msg", "Monosodium glutamate", "note", "Flavour enhancer", "FSSAI requires the pack to state that it is not recommended for infants below 12 months.", (), "msg"))
    return found


def assess(
    *, name: str, category: str | None, quantity: str | None, ingredients: Iterable[str], additives: Iterable[str],
    nutrients: dict[str, Decimal], unit: str | None = None, serving: Decimal | None = None, basis_confirmed: bool = True,
) -> dict[str, object]:
    """``nutrients`` holds usable per-100 values only; conflicting or implausible ones are left out by the caller."""
    values = {key: value for key, value in nutrients.items() if value >= 0 and value <= (40000 if key == "sodium" else 900 if key == "energy" else 100)}
    if "salt" not in values and "sodium" in values:
        values["salt"] = values["sodium"] * Decimal("2.5") / 1000
    unit = unit or measurement_unit(quantity)
    drink = unit == "ml" and is_drink(name, category, quantity)
    text = " ".join(ingredients)
    per = f"per 100 {unit}" if basis_confirmed else "per 100 g or ml"
    # Without knowing whether the figures are per 100 g or 100 ml, no band can be chosen.
    rated = _nutrient_concerns(values, unit=unit, drink=drink, serving=serving) if basis_confirmed else []
    concerns = rated + _ingredient_concerns(text, additives, values.get("trans_fat"), per)
    order = {"high": 0, "moderate": 1, "note": 2}
    concerns.sort(key=lambda item: order[str(item["level"])])
    wanted = (("sugars", "total sugars"), ("added_sugars", "added sugars"), ("salt", "salt and sodium"), ("saturated_fat", "saturated fat"), ("trans_fat", "trans fat"))
    missing = [label for key, label in wanted if key not in values]
    if not text:
        missing.append("ingredient list")
    unclassified = "Values per 100 ml for a product that is not recognisably a drink are not rated: no verified criterion applies." if unit == "ml" and not drink else None
    if not basis_confirmed:
        unclassified = "This record does not say whether its values are per 100 g or 100 ml, so amounts are not rated."
    return {"concerns": concerns, "not_supplied": missing, "unclassified_reason": unclassified, "threshold_source": {"label": _UK[0], "url": _UK[1]}, "reference": reference_payload()}
