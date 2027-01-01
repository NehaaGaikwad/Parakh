"""Health concerns for a product, from declared nutrition and listed ingredients.

These are population-level statements about regularly eating too much of something.
They are not a prediction for any person, and no disease probability is computed for
a product. Every statement carries its source. A product with no concern listed has
not been shown to be healthy.

Thresholds
* "High" / "moderate" per 100 g or 100 ml: UK front-of-pack criteria. Indian
  regulation does not currently set per-100 g bands, so these are not legal limits.
* Daily reference values: FSSAI Labelling and Display Regulations (2000 kcal adult:
  67 g fat, 22 g saturated fat, 2 g trans fat, 50 g added sugar, 2000 mg sodium).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from decimal import Decimal

_UK = ("NHS: UK food label thresholds", "https://www.nhs.uk/live-well/eat-well/food-guidelines-and-food-labels/how-to-read-food-labels/")
_SOURCES = {
    "sugars": ("WHO: reducing sugars intake", "https://www.who.int/news/item/04-03-2015-who-calls-on-countries-to-reduce-sugars-intake-among-adults-and-children"),
    "saturated_fat": ("WHO: healthy diet", "https://www.who.int/news-room/fact-sheets/detail/healthy-diet"),
    "fat": ("WHO: healthy diet", "https://www.who.int/news-room/fact-sheets/detail/healthy-diet"),
    "trans_fat": ("WHO: trans fat", "https://www.who.int/news-room/fact-sheets/detail/trans-fat"),
    "sodium": ("WHO: sodium reduction", "https://www.who.int/news-room/fact-sheets/detail/sodium-reduction"),
    "colours": ("EU Regulation 1333/2008, Annex V", "https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:02008R1333-20231029"),
    "aspartame": ("WHO: aspartame assessment (2023)", "https://www.who.int/news/item/14-07-2023-aspartame-hazard-and-risk-assessment-results-released"),
    "sweeteners": ("WHO: non-sugar sweeteners guideline (2023)", "https://www.who.int/news/item/15-05-2023-who-advises-not-to-use-non-sugar-sweeteners-for-weight-control-in-newly-released-guideline"),
    "msg": ("FSSAI Labelling and Display Regulations", "https://fssai.gov.in/docs/food-law/regulations/Comp_Labelling_Display_Version_IX_04_12_2026.pdf"),
}

# nutrient: (label, moderate above, high above) per 100 g; drinks use half of each, per 100 ml.
_BANDS = {
    "sugars": ("Sugar", Decimal("5"), Decimal("22.5")),
    "sodium": ("Salt", Decimal("120"), Decimal("600")),  # mg sodium; equals 0.3 g and 1.5 g salt
    "saturated_fat": ("Saturated fat", Decimal("1.5"), Decimal("5")),
    "fat": ("Total fat", Decimal("3"), Decimal("17.5")),
}
_DAILY = {"sugars": (Decimal(50), "g"), "sodium": (Decimal(2000), "mg"), "saturated_fat": (Decimal(22), "g"), "fat": (Decimal(67), "g"), "trans_fat": (Decimal(2), "g")}
_EFFECTS: dict[str, tuple[str, tuple[str, ...]]] = {
    "sugars": ("Regularly eating a lot of free sugar raises the risk of unhealthy weight gain and tooth decay. Excess weight in turn raises the risk of type 2 diabetes and heart disease.", ("Overweight and obesity", "Tooth decay", "Type 2 diabetes (through excess weight)")),
    "sodium": ("Too much sodium raises blood pressure, which increases the risk of heart and blood vessel disease. WHO also links high intake to stomach cancer and kidney disease.", ("High blood pressure", "Heart disease and stroke", "Kidney disease", "Stomach cancer")),
    "saturated_fat": ("Regularly eating a lot of saturated fat raises LDL cholesterol, which increases the risk of heart disease.", ("High cholesterol", "Heart disease")),
    "fat": ("High-fat foods are energy dense, which makes unhealthy weight gain more likely.", ("Overweight and obesity",)),
    "trans_fat": ("WHO reports that a high intake of trans fat increases the risk of death from any cause by 34%, of death from coronary heart disease by 28%, and of coronary heart disease by 21%.", ("Coronary heart disease",)),
}
_LIQUID = re.compile(r"\d\s*(?:ml|l|ltr|lit(?:re|er)s?|cl)\b", re.IGNORECASE)
_DRINK_WORDS = re.compile(r"\b(?:juice|soda|cola|drink|water|beverage|squash|lassi|buttermilk)s?\b", re.IGNORECASE)
_POWDER = re.compile(r"\b(?:powder|concentrate|mix|tea bags?|coffee)\b", re.IGNORECASE)
_HYDROGENATED = re.compile(r"(?<!non[- ])(?<!non)\b(?:partially\s+)?hydrogenated\b|\bvanaspati\b", re.IGNORECASE)
_COLOURS = {"102": "tartrazine", "104": "quinoline yellow", "110": "sunset yellow", "122": "carmoisine", "124": "ponceau 4R", "129": "allura red"}
_SWEETENERS = {"950": "acesulfame K", "951": "aspartame", "954": "saccharin", "955": "sucralose", "960": "steviol glycosides", "961": "neotame"}


def _number(value: Decimal) -> str:
    return format(value.quantize(Decimal("0.01")).normalize(), "f")


def is_drink(name: str, category: str | None, quantity: str | None) -> bool:
    text = f"{name} {category or ''}"
    if _POWDER.search(text):
        return False
    return bool(quantity and _LIQUID.search(quantity)) or bool(_DRINK_WORDS.search(text))


def _concern(key: str, component: str, level: str, detail: str, effect: str, conditions: Iterable[str], source: str, *, daily_percent: int | None = None) -> dict[str, object]:
    label, url = _SOURCES[source]
    return {"id": key, "component": component, "level": level, "detail": detail, "daily_percent": daily_percent, "effect": effect, "conditions": list(conditions), "source_label": label, "source_url": url}


def _nutrient_concerns(values: dict[str, Decimal], drink: bool) -> list[dict[str, object]]:
    unit_basis = "100 ml" if drink else "100 g"
    found: list[dict[str, object]] = []
    for nutrient, (label, moderate, high) in _BANDS.items():
        key = "added_sugars" if nutrient == "sugars" and "added_sugars" in values else nutrient
        value = values.get(key)
        if value is None:
            continue
        if drink:
            moderate, high = moderate / 2, high / 2
        if value <= moderate:
            continue
        limit, unit = _DAILY[nutrient]
        amount = f"{_number(value)} {unit} {'sodium' if nutrient == 'sodium' else label.lower()} per {unit_basis}"
        if key == "added_sugars":
            amount = f"{_number(value)} g added sugar per {unit_basis}"
        elif nutrient == "sugars":
            amount = f"{_number(value)} g total sugar per {unit_basis} (includes sugar naturally present)"
        effect, conditions = _EFFECTS[nutrient]
        found.append(_concern(nutrient, label, "high" if value > high else "moderate", amount, effect, conditions, nutrient, daily_percent=round(value / limit * 100)))
    trans = values.get("trans_fat")
    if trans is not None and trans >= Decimal("0.2"):
        effect, conditions = _EFFECTS["trans_fat"]
        found.append(_concern("trans_fat", "Trans fat", "high" if trans >= 1 else "moderate", f"{_number(trans)} g per {unit_basis}", effect, conditions, "trans_fat", daily_percent=round(trans / 2 * 100)))
    return found


def _ingredient_concerns(text: str, additives: Iterable[str]) -> list[dict[str, object]]:
    lowered = text.casefold()
    codes = {match.group(1) for code in additives if (match := re.match(r"E(\d{3})", code))}
    codes |= set(re.findall(r"\bins\s*[-:]?\s*(\d{3})", lowered))
    found: list[dict[str, object]] = []
    if _HYDROGENATED.search(lowered):
        found.append(_concern("hydrogenated", "Hydrogenated fat", "moderate", "Listed in the ingredients", "Partially hydrogenated oils are the main industrial source of trans fat. " + _EFFECTS["trans_fat"][0], _EFFECTS["trans_fat"][1], "trans_fat"))
    colours = [name for code, name in _COLOURS.items() if code in codes or name.casefold() in lowered]
    if colours:
        found.append(_concern("colours", "Synthetic food colour", "moderate", ", ".join(colours), "The EU requires a warning on foods with these colours: they may have an adverse effect on activity and attention in children.", ("Effects on children's attention and activity",), "colours"))
    sweeteners = [name for code, name in _SWEETENERS.items() if code in codes or name.casefold() in lowered]
    if "aspartame" in sweeteners:
        found.append(_concern("aspartame", "Aspartame", "moderate", "Listed sweetener", "IARC classes aspartame as possibly carcinogenic to humans (Group 2B, limited evidence). The WHO/FAO expert committee kept the acceptable daily intake at 40 mg per kg of body weight. People with phenylketonuria must avoid it.", ("Possible cancer risk (limited evidence)",), "aspartame"))
    if sweeteners:
        found.append(_concern("sweeteners", "Non-sugar sweetener", "moderate", ", ".join(sweeteners), "WHO advises against relying on these for weight control. Long-term use may be linked to type 2 diabetes and heart disease (low-certainty evidence).", ("Type 2 diabetes (possible)", "Heart disease (possible)"), "sweeteners"))
    if "621" in codes or "monosodium glutamate" in lowered:
        found.append(_concern("msg", "Monosodium glutamate", "note", "Flavour enhancer", "FSSAI requires the pack to state that it is not recommended for infants below 12 months.", ("Not for infants under 12 months",), "msg"))
    return found


def assess(*, name: str, category: str | None, quantity: str | None, ingredients: Iterable[str], additives: Iterable[str], nutrients: dict[str, Decimal]) -> dict[str, object]:
    # Community data contains typing errors; impossible values are ignored.
    values = {key: value for key, value in nutrients.items() if value >= 0 and value <= (40000 if key == "sodium" else 900 if key == "energy" else 100)}
    if "sodium" not in values and "salt" in values:
        values["sodium"] = values["salt"] * 400
    text = " ".join(ingredients)
    concerns = _nutrient_concerns(values, is_drink(name, category, quantity)) + _ingredient_concerns(text, additives)
    order = {"high": 0, "moderate": 1, "note": 2}
    concerns.sort(key=lambda item: order[str(item["level"])])
    missing = [label for key, label in (("sugars", "sugar"), ("sodium", "salt"), ("saturated_fat", "saturated fat"), ("trans_fat", "trans fat")) if key not in values]
    if not text:
        missing.append("ingredient list")
    return {"concerns": concerns, "not_supplied": missing, "threshold_source": {"label": _UK[0], "url": _UK[1]}}
