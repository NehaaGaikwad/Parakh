"""Better food choices: practical substitutes, including ones from other kinds of food.

Deterministic. No model writes or ranks anything and there is no health score.

1. The nutrients a product is medium or high in (UK front-of-pack bands, per 100 g or
   ml), and low fibre, are what a substitute should improve.
2. The product's role (quick meal, crunchy snack, drink...) decides what could stand
   in for it: other packaged products, and the foods in ``data/foods``.
3. A candidate must improve at least one of those, without a large disadvantage.
   Packaged products are compared per 100 g or ml; unpackaged foods serving for serving.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .bundled_catalogue import BundledCatalogue
from .catalogue import DiscoveryProduct
from .intelligence.health import band, record_basis
from .label_checks import label_check
from .nutrition import MeasurementBasis, parse_amount


@dataclass(frozen=True, slots=True)
class Family:
    label: str
    essential: tuple[str, ...]  # both products must state these
    compared: tuple[str, ...]  # shown, and any of them may be the reason
    drink: bool = False
    same_kind: bool = False  # only the very same type is comparable


# The nutrients that matter for each kind of food. Energy is shown, but less of it is
# never by itself counted as better.
_SNACK = ("sodium", "saturated_fat", "fat", "fiber", "protein", "energy")
_BISCUIT = ("sugars", "saturated_fat", "fat", "fiber", "protein", "energy")
_DRINK = ("sugars", "added_sugars", "energy")
_DAIRY = ("protein", "saturated_fat", "sugars", "added_sugars", "sodium", "energy")
_NOODLE = ("sodium", "saturated_fat", "fat", "protein", "fiber", "sugars", "energy")
FAMILIES: dict[str, Family] = {
    "savoury_snack": Family("savoury snacks", ("sodium", "saturated_fat"), _SNACK),
    "sweet_biscuit": Family("sweet biscuits and cookies", ("sugars", "saturated_fat"), _BISCUIT),
    "cracker": Family("savoury crackers", ("sodium", "saturated_fat"), _SNACK),
    "rusk": Family("rusks and toasts", ("sugars",), _BISCUIT),
    "soft_drink": Family("soft drinks", ("sugars",), _DRINK, drink=True),
    "juice": Family("juices and fruit drinks", ("sugars",), _DRINK, drink=True),
    "energy_drink": Family("energy and sports drinks", ("sugars",), _DRINK, drink=True),
    "milk_drink": Family("milk-based drinks", ("sugars",), _DAIRY, drink=True),
    "syrup": Family("squashes and syrups", ("sugars",), _DRINK, drink=True),
    "instant_noodles": Family("instant noodles", ("sodium", "saturated_fat"), _NOODLE),
    "pasta": Family("pasta and vermicelli", ("sodium",), _NOODLE),
    "soup": Family("soups", ("sodium",), ("sodium", "sugars", "saturated_fat", "energy")),
    "chocolate": Family("chocolates", ("sugars", "saturated_fat"), _BISCUIT),
    "ice_cream": Family("ice creams", ("sugars", "saturated_fat"), _DAIRY),
    "milk": Family("milks", ("saturated_fat",), _DAIRY),
    "curd": Family("curd and yogurt", ("saturated_fat",), _DAIRY),
    "paneer": Family("paneer", ("saturated_fat",), _DAIRY),
    "cheese": Family("cheeses", ("saturated_fat", "sodium"), _DAIRY),
    "cereal": Family("breakfast cereals", ("sugars",), ("fiber", "sugars", "added_sugars", "protein", "sodium", "energy")),
    "bar": Family("snack and protein bars", ("sugars", "saturated_fat"), ("sugars", "saturated_fat", "fat", "protein", "fiber", "sodium", "energy")),
    "peanut_butter": Family("peanut and nut butters", ("sugars",), ("sugars", "sodium", "saturated_fat", "protein", "fiber")),
    "jam": Family("jams", ("sugars",), ("sugars", "energy")),
    "ketchup": Family("ketchups and sauces", ("sugars", "sodium"), ("sugars", "sodium", "energy"), same_kind=True),
    "mayonnaise": Family("mayonnaise", ("saturated_fat",), ("saturated_fat", "sodium", "fat", "energy")),
    "pickle": Family("pickles", ("sodium",), ("sodium", "saturated_fat", "sugars")),
    "bread": Family("breads", ("sodium",), ("sodium", "fiber", "protein", "sugars", "energy")),
    "cake": Family("cakes and muffins", ("sugars", "saturated_fat"), ("sugars", "saturated_fat", "fat", "sodium", "energy")),
    "nuts": Family("nuts", ("sodium",), ("sodium", "saturated_fat", "fiber", "protein")),
    "flour": Family("flours and atta", ("fiber",), ("fiber", "protein", "energy"), same_kind=True),
    "grain": Family("dalia and poha", (), ("fiber", "protein", "sodium", "energy")),
    "tofu": Family("tofu", (), _DAIRY),
    "water": Family("packaged water", (), _DRINK, drink=True),
}

# (type, family, aisles it may appear in, words in the name or category). First match wins.
_RULES: tuple[tuple[str, str, tuple[str | None, ...], str], ...] = (
    ("roasted snack", "savoury_snack", ("snacks", "fruits-nuts", "staples", "beverages", "health", None), r"makhana|fox ?nuts?|roasted (?:chana|chick ?peas?|peanuts?)|(?:chana|peanuts?) roasted"),
    ("popcorn", "savoury_snack", ("snacks", None), r"pop ?corn"),
    ("namkeen", "savoury_snack", ("snacks", None), r"namkeen|bhujia|sev|mixture|mathri|chivda|moong dal|salted peanuts?|boondi"),
    ("puffed snack", "savoury_snack", ("snacks", None), r"puffs?|puffcorn|kurkure|munch|corn rings?|curls"),
    ("chips", "savoury_snack", ("snacks", None), r"crisps?|chips|nachos"),
    ("rusk", "rusk", ("biscuits", "bakery"), r"rusks?|toasts?"),
    ("cracker", "cracker", ("biscuits",), r"crackers?|monaco|50[- ]50|krack ?jack|cheese ?lings?|salt(?:ed|y)? biscuits?|jeera|masala|aperitifs?"),
    ("cake or muffin", "cake", ("biscuits",), r"cakes?|muffins?|brownies?"),
    ("wafer biscuit", "sweet_biscuit", ("biscuits",), r"wafers?"),
    ("cream biscuit", "sweet_biscuit", ("biscuits",), r"cream|sandwich|bourbon|oreo|filled|stuffed"),
    ("cookie", "sweet_biscuit", ("biscuits",), r"cookies?"),
    ("plain biscuit", "sweet_biscuit", ("biscuits",), r"biscuits?|marie|glucose|digestive|parle[- ]?g"),
    ("tofu", "tofu", ("dairy", "health", "staples", "snacks", None), r"tofu"),
    ("dalia", "grain", ("breakfast", "staples", None), r"dalia|daliya|broken wheat"),
    ("poha", "grain", ("breakfast", "staples", None), r"poha"),
    ("energy drink", "energy_drink", ("beverages",), r"energy drinks?|sports drinks?|electrolytes?|red bull|sting"),
    ("squash or syrup", "syrup", ("beverages",), r"squash|syrups?|sharbat|crush|concentrate"),
    ("buttermilk", "milk_drink", ("beverages", "dairy"), r"butter ?milk|chaas"),
    ("milk drink", "milk_drink", ("beverages", "dairy", "chocolates-sweets"), r"lassi|butter ?milk|chaas|flavou?red milks?|milk ?shakes?|cold coffee|chocolate milks?"),
    ("coconut water", "juice", ("beverages",), r"coconut waters?"),
    ("water", "water", ("beverages",), r"(?:mineral|drinking|spring|packaged|natural) water|bisleri|aquafina|kinley water"),
    ("juice or fruit drink", "juice", ("beverages",), r"juices?|nectar|fruit[- ]based|fruit drinks?|mango drinks?|aam panna"),
    ("soft drink", "soft_drink", ("beverages",), r"sodas?|colas?|carbonated|soft drinks?|pepsi|coke|sprite|fanta|limca|thums ?up|7 ?up|mirinda"),
    ("instant pasta", "instant_noodles", ("noodles-pasta", "spices", None), r"pazz?ta|instant pasta"),
    ("instant noodles", "instant_noodles", ("noodles-pasta", "spices", None), r"instant|ramen|maggi|cup noodles?|masala noodles?|yippee|top ramen"),
    ("soup", "soup", ("noodles-pasta",), r"soups?"),
    ("pasta", "pasta", ("noodles-pasta",), r"pastas?|vermicelli|semiya|macaroni|spaghetti"),
    ("ice cream", "ice_cream", ("chocolates-sweets", "dairy"), r"ice ?creams?|kulfi|frozen desserts?"),
    ("cereal flakes", "cereal", ("chocolates-sweets",), r"chocos|flakes|mue?se?li|granola"),
    ("chocolate", "chocolate", ("chocolates-sweets",), r"chocolates?"),
    ("paneer", "paneer", ("dairy",), r"paneer"),
    ("cheese", "cheese", ("dairy",), r"cheeses?|mozzarella"),
    ("curd or yogurt", "curd", ("dairy",), r"curd|yogh?urts?|dahi"),
    ("milk", "milk", ("dairy",), r"milks?"),
    ("muesli", "cereal", ("breakfast",), r"mueslis?"),
    ("granola", "cereal", ("breakfast",), r"granola"),
    ("oats", "cereal", ("breakfast",), r"oats?"),
    ("cereal flakes", "cereal", ("breakfast",), r"flakes|chocos|breakfast cereals?"),
    ("bar", "bar", ("health", "breakfast", "snacks", "chocolates-sweets"), r"(?:protein|energy|cereal|granola|snack|peanut) bars?|bars"),
    ("peanut or nut butter", "peanut_butter", ("spreads-sauces", "dairy"), r"(?:peanut|almond|cashew|nut) butters?"),
    ("jam", "jam", ("spreads-sauces",), r"jams?"),
    ("mayonnaise", "mayonnaise", ("spreads-sauces",), r"mayonnaises?|mayo"),
    ("pickle", "pickle", ("spreads-sauces",), r"pickles?|achaa?r"),
    # Sauces differ too much in use to be compared unless they are the same kind.
    ("soy sauce", "ketchup", ("spreads-sauces",), r"so(?:y|ya)[- ]?sauce"),
    ("chilli sauce", "ketchup", ("spreads-sauces",), r"chill?i sauce"),
    ("pasta or pizza sauce", "ketchup", ("spreads-sauces",), r"(?:pasta|pizza) sauce"),
    ("tomato ketchup or sauce", "ketchup", ("spreads-sauces",), r"ketchup|tomato sauce"),
    ("cake or muffin", "cake", ("bakery",), r"cakes?|muffins?|brownies?"),
    ("bread", "bread", ("bakery",), r"breads?|buns?|pav"),
    ("nuts", "nuts", ("fruits-nuts",), r"almonds?|cashews?|pista\w*|walnuts?|nuts"),
    ("besan", "flour", ("staples",), r"besan|gram flour"),
    ("maida", "flour", ("staples",), r"maida|refined wheat flour"),
    ("atta", "flour", ("staples",), r"atta|whole wheat flour"),
)
_PATTERNS = tuple((kind, family, aisles, re.compile(rf"\b(?:{words})\b", re.IGNORECASE)) for kind, family, aisles, words in _RULES)
# Ingredients, supplements and infant food are not swapped: a "better" one cannot be judged this way.
# Also foods that are cooked from raw, which are not like-for-like with ready ones.
_EXCLUDED = re.compile(r"\b(?:infant|baby|follow[- ]?up formula|supplements?|whey|creatine|protein powder|tea bags?|powder|premix|masala for|seasoning|"
                       r"chunks|semolina|rava|hakka|chow|chikki|diskettes?|unnamed product)\b", re.IGNORECASE)
_PLAIN_COCOA = re.compile(r"\s*(?:pure |natural )?cocoa\s*$", re.IGNORECASE)  # a cooking ingredient, not a chocolate
# Dry foods cannot plausibly provide less energy than this per 100 g.
_ENERGY_FLOOR = {"savoury_snack": 250, "sweet_biscuit": 300, "cracker": 300, "rusk": 300, "chocolate": 300, "cake": 250, "cereal": 250, "bar": 200, "nuts": 400, "flour": 250, "instant_noodles": 250, "pasta": 250, "grain": 250}
_SUGAR_FREE = re.compile(r"\b(?:diet|zero|sugar[- ]?free|no sugar|no added sugar|artificially|unsweetened|water|soda)\b", re.IGNORECASE)
_SWEETENERS = {"E950", "E951", "E952", "E954", "E955", "E960", "E961", "E962", "E965", "E967", "E968"}
_PARTIAL_FAT = re.compile(r"\bpartially[\s-]+hydrogenated\b|\bvanaspati\b", re.IGNORECASE)

# label, unit, whether more is better, and the smallest absolute difference that counts
# as better (food, drink) and as worse (food, drink). A claim of "better" needs a wider
# margin than the disclosure of a trade-off.
NUTRIENTS = {
    "sugars": ("total sugars", "g", False, (2.5, 1.0), (1.0, 0.5)),
    "added_sugars": ("added sugars", "g", False, (2.5, 1.0), (1.0, 0.5)),
    "sodium": ("sodium", "mg", False, (100, 25), (50, 15)),
    "saturated_fat": ("saturated fat", "g", False, (1.0, 0.5), (0.5, 0.25)),
    "fat": ("total fat", "g", False, (3.0, 1.0), (1.0, 0.5)),
    "fiber": ("fibre", "g", True, (1.5, 1.0), (1.0, 0.5)),
    "protein": ("protein", "g", True, (2.0, 1.0), (0.5, 0.3)),
    "energy": ("energy", "kcal", False, (40, 8), (20, 8)),
}
_BETTER_SHARE, _WORSE_SHARE = 0.2, 0.08
# A disadvantage this large in one of these rules a suggestion out altogether.
_LIMITED = ("sugars", "added_sugars", "sodium", "saturated_fat")
_MAJOR_SHARE = 0.25


@dataclass(frozen=True, slots=True)
class Profile:
    product: DiscoveryProduct
    kind: str
    family: str
    basis: MeasurementBasis
    values: dict[str, float]


def classify(product: DiscoveryProduct) -> tuple[str, str] | None:
    """(type, family), only when the record's own words identify it."""
    text = f"{product.name} {product.source_category or ''}"
    if _EXCLUDED.search(text) or _PLAIN_COCOA.match(product.name):
        return None
    for kind, family, aisles, pattern in _PATTERNS:
        if product.aisle in aisles and pattern.search(text):
            return kind, family
    return None


def reliable_values(product: DiscoveryProduct, family: str) -> dict[str, float] | None:
    """Usable per-100 values, or None when the record contradicts itself."""
    values = {
        item.nutrient_id: float(item.value) for item in product.nutrition
        # A value in an unexpected unit is not comparable with anything.
        if item.usable and (item.nutrient_id not in NUTRIENTS or item.unit == NUTRIENTS[item.nutrient_id][1])
    }
    if any({"implausible_value", "exceeds_parent_nutrient"}.intersection(item.issues) for item in product.nutrition):
        return None
    if not FAMILIES[family].drink:
        # In solid foods a 0 for fibre or protein is usually a blank, so it is not a baseline to improve on.
        for key in ("fiber", "protein"):
            if values.get(key) == 0:
                del values[key]
    macros = [values.get(key) for key in ("fat", "carbohydrates", "protein")]
    if sum(value for value in macros if value) > 105:
        return None
    for part, whole in (("saturated_fat", "fat"), ("sugars", "carbohydrates")):
        if part in values and whole in values and values[part] > values[whole] + 0.5:
            return None
    energy = values.get("energy")
    if energy is not None and all(value is not None for value in macros):
        expected = 9 * values["fat"] + 4 * (values["carbohydrates"] + values["protein"])
        if expected > 40 and not 0.7 * expected <= energy <= 1.3 * expected:
            return None
    if energy is not None and energy < _ENERGY_FLOOR.get(family, 0):
        return None
    # A record that lists salt or sugar as an ingredient but reports almost none of it is wrong.
    listed = " ".join(product.ingredients)
    if values.get("sodium", 100) < 30 and re.search(r"\bsalt\b", listed, re.IGNORECASE):
        return None
    if values.get("sugars", 100) < 0.5 and re.search(r"(?<!no added )\bsugar\b(?![- ]free)", listed, re.IGNORECASE):
        return None
    # Zeros that are far more likely to be a blank typed as 0 than a real measurement.
    words = f"{product.name} {product.source_category or ''}"
    if values.get("sugars") == 0 and family in ("sweet_biscuit", "chocolate", "cake", "jam", "ice_cream") and not _SUGAR_FREE.search(words):
        return None
    sweetened = _SWEETENERS.intersection(code.upper() for code in product.additives)
    if FAMILIES[family].drink and values.get("sugars", 100) < 0.5 and not sweetened and not _SUGAR_FREE.search(words):
        return None  # a sugar-free drink says so or lists a sweetener
    if values.get("sodium") == 0 and family in ("savoury_snack", "cracker", "instant_noodles", "pickle", "ketchup", "cheese", "bread"):
        return None
    if values.get("fat", 0) >= 10 and values.get("saturated_fat", 100) < 0.05 * values["fat"]:
        return None
    return values


def profile(product: DiscoveryProduct) -> Profile | None:
    found = classify(product)
    if not found:
        return None
    kind, family = found
    basis = record_basis(product.name, product.source_category, product.quantity, product.aisle, product.nutrition)
    wanted = MeasurementBasis.PER_100_ML if FAMILIES[family].drink else MeasurementBasis.PER_100_G
    values = reliable_values(product, family)
    # Curd, milk and sauces are sold both by weight and by volume; each compares only with its own.
    flexible = family in ("milk", "curd", "ice_cream", "ketchup", "mayonnaise", "soup")
    if values is None or basis is MeasurementBasis.UNKNOWN or (basis is not wanted and not flexible):
        return None
    return Profile(product, kind, family, basis, values)


@lru_cache(maxsize=1)
def _candidates(catalogue: BundledCatalogue) -> dict[tuple[str, MeasurementBasis], tuple[Profile, ...]]:
    """Every product good enough to be suggested: reliable values, a photo and an ingredient list."""
    grouped: dict[tuple[str, MeasurementBasis], list[Profile]] = {}
    for product in catalogue.products:
        if not product.image_url or not product.ingredients or not product.brand or _PARTIAL_FAT.search(" ".join(product.ingredients)):
            continue
        if product.quantity and not re.search(r"\d", product.quantity):
            continue
        if len(re.findall(r"[A-Za-z]{3,}", " ".join(product.ingredients))) < 2:
            continue  # a date or a code typed into the ingredient box
        # A suggestion needs a fuller record than a product being looked at.
        stated = {observation.nutrient_id for observation in product.nutrition if observation.usable}
        item = profile(product)
        if item and "energy" in stated and (FAMILIES[item.family].drink or {"fat", "carbohydrates", "protein"} <= stated):
            grouped.setdefault((item.family, item.basis), []).append(item)
    return {key: tuple(items) for key, items in grouped.items()}


def difference(nutrient: str, selected: float, other: float, *, drink: bool) -> str:
    """"better", "similar" or "worse" for the other food; energy is only "lower" or "higher"."""
    _, _, more_is_better, better_step, worse_step = NUTRIENTS[nutrient]
    gain = other - selected if more_is_better else selected - other
    column = 1 if drink else 0
    if nutrient == "energy":
        step = max(better_step[column], _BETTER_SHARE * selected)
        return "lower" if gain >= step else "higher" if gain <= -step else "similar"
    if gain >= max(better_step[column], _BETTER_SHARE * selected):
        return "better"
    return "worse" if -gain >= max(worse_step[column], _WORSE_SHARE * selected) else "similar"


# --- What a food is for, and what could stand in for it -----------------------------

_ROLE_OF_FAMILY = {
    "instant_noodles": "instant_meal", "pasta": "instant_meal", "soup": "instant_meal",
    "savoury_snack": "crunchy_snack", "cracker": "crunchy_snack", "rusk": "crunchy_snack",
    "sweet_biscuit": "sweet_snack", "cake": "sweet_snack", "chocolate": "sweet_snack", "bar": "sweet_snack", "ice_cream": "sweet_snack",
    "soft_drink": "beverage", "juice": "beverage", "energy_drink": "beverage", "syrup": "beverage",
    "milk_drink": "milk_drink", "paneer": "protein_dairy", "cheese": "protein_dairy", "tofu": "protein_dairy",
    "milk": "milk", "curd": "curd", "cereal": "breakfast", "bread": "bread", "nuts": "nuts",
    "ketchup": "spread", "mayonnaise": "spread", "jam": "spread", "pickle": "spread", "peanut_butter": "spread",
}
# label, typical serving in g or ml (used only when the record states none), and the
# kinds of packaged food that can take its place.
ROLES: dict[str, tuple[str, float, tuple[str, ...]]] = {
    "instant_meal": ("a quick meal", 70, ("oats", "dalia", "poha")),
    "crunchy_snack": ("a crunchy snack", 30, ("roasted snack", "popcorn", "nuts")),
    "sweet_snack": ("a sweet snack", 30, ("roasted snack", "nuts")),
    "beverage": ("a drink", 250, ("water", "soft drink", "coconut water", "buttermilk")),
    "milk_drink": ("a milk-based drink", 200, ("milk", "buttermilk")),
    "protein_dairy": ("a protein food such as paneer", 100, ("paneer", "tofu")),
    "milk": ("milk", 200, ("milk",)),
    "curd": ("curd or yoghurt", 100, ("curd or yogurt",)),
    "breakfast": ("a breakfast food", 40, ("oats", "muesli", "dalia")),
    "spread": ("a spread or condiment", 15, ()),  # the same kind only
    "bread": ("bread", 50, ("bread",)),
    "nuts": ("nuts", 30, ("roasted snack", "nuts")),
}
# For these a better version of the same kind of food is a genuine substitute. A quick
# meal, snack or drink is never answered with another of itself.
_SAME_KIND_ALLOWED = {"protein_dairy", "milk", "curd", "spread", "bread", "nuts"}
_ANIMAL = re.compile(r"\b(?:chicken|egg|fish|meat|mutton|prawn)s?\b", re.IGNORECASE)
ALLERGENS = {
    "milk": r"milk|dairy|lactose|whey|casein", "gluten": r"gluten|wheat|barley|rye|oats?", "soybeans": r"soy|soya",
    "peanuts": r"pea ?nuts?|groundnuts?", "nuts": r"(?<!pea)(?<!ground)nuts?|almonds?|cashews?|walnuts?|pistachios?|hazelnuts?",
    "sesame": r"sesame", "mustard": r"mustard",
}
_LIBRARY = Path(__file__).resolve().parents[3] / "data" / "foods"
_CONCERN_KEYS = ("sugars", "saturated_fat", "sodium", "fat")
_LOW_FIBRE = 3.0  # Codex "source of fibre" starts at 3 g per 100 g
_SHOWN = ("sugars", "added_sugars", "sodium", "saturated_fat", "fat", "trans_fat", "fiber", "protein", "energy")


@lru_cache(maxsize=1)
def food_library() -> dict:
    data = json.loads((_LIBRARY / "alternatives.json").read_text(encoding="utf-8"))
    credits = _LIBRARY / "photo-credits.json"
    data["credits"] = json.loads(credits.read_text(encoding="utf-8")) if credits.exists() else {}
    return data


def concerns(values: dict[str, float], family: str) -> list[dict[str, object]]:
    """What a substitute should improve: medium or high nutrients, and low fibre in solid food."""
    drink = FAMILIES[family].drink
    found = []
    for key in _CONCERN_KEYS:
        if key not in values:
            continue
        measured = values[key] * 2.5 / 1000 if key == "sodium" else values[key]  # the bands are for salt
        level = band("salt" if key == "sodium" else key, measured, drink=drink)
        if level != "low":
            found.append({"nutrient": key, "label": NUTRIENTS[key][0], "level": level, "value": values[key], "unit": NUTRIENTS[key][1]})
    if not drink and family not in ("milk", "curd", "paneer", "cheese", "tofu") and values.get("fiber", _LOW_FIBRE) < _LOW_FIBRE:
        found.append({"nutrient": "fiber", "label": "fibre", "level": "low", "value": values["fiber"], "unit": "g"})
    return found


@dataclass(frozen=True, slots=True)
class Comparison:
    rows: list[dict[str, object]]
    better: list[str]
    worse: list[str]
    unknown: list[str]  # something to improve, or a limit nutrient, that the candidate does not state
    fit: bool  # improves a concern with no important known trade-off


def compare(mine: dict[str, float], theirs: dict[str, float], targets: set[str], *, drink: bool, whole_fruit: bool = False) -> Comparison | str:
    """The comparison, or why this is not a substitute: "no_improvement" or "disadvantage"."""
    rows, better, worse, unknown, major = [], [], [], [], []
    for nutrient in _SHOWN:
        a, b = mine.get(nutrient), theirs.get(nutrient)
        if nutrient == "trans_fat":
            if a is not None and b is not None:
                rows.append({"nutrient": nutrient, "label": "trans fat", "unit": "g", "selected": a, "alternative": b, "verdict": "similar" if abs(a - b) < 0.2 else "lower" if b < a else "higher"})
            continue
        if a is None and b is None:
            continue
        verdict = "unknown" if a is None or b is None else difference(nutrient, a, b, drink=drink)
        label, unit, *_ = NUTRIENTS[nutrient]
        rows.append({"nutrient": nutrient, "label": label, "unit": unit, "selected": a, "alternative": b, "verdict": verdict})
        if a is not None and b is None and (nutrient in targets or nutrient in ("sugars", "sodium", "saturated_fat")):
            unknown.append(nutrient)
        if verdict == "better":
            better.append(nutrient)
        elif verdict in ("worse", "higher"):
            worse.append(nutrient)
            # Sugar held inside whole fruit is not the free sugar that intake advice limits.
            if nutrient == "sugars" and whole_fruit:
                continue
            if abs(b - a) >= max(NUTRIENTS[nutrient][3][1 if drink else 0], _MAJOR_SHARE * a):
                major.append(nutrient)
    if set(major).intersection(("sugars", "added_sugars", "sodium", "saturated_fat")) or ("fat" in major and "saturated_fat" not in better):
        return "disadvantage"
    # A concern must improve; where there is none to improve, more fibre or protein can count.
    helped = set(better).intersection(targets)
    if not helped and not set(better).intersection(("fiber", "protein")):
        return "no_improvement"
    limited = {"sugars", "added_sugars", "sodium", "saturated_fat"}
    fit = bool(helped) and not unknown and not set(worse).intersection(limited) and not set(major).difference({"fat", "sugars"})
    return Comparison(rows, better, worse, unknown, fit)


def _phrase(nutrient: str, *, improved: bool = True) -> str:
    label, _, more_is_better, *_ = NUTRIENTS[nutrient]
    if nutrient in ("fiber", "protein"):
        return f"{'more' if improved else 'less'} {label}"
    return f"{'more' if more_is_better == improved else 'less'} {label}"


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def _sentence(text: str) -> str:
    return text[:1].upper() + text[1:]


def confidence(barcode: str | None) -> dict[str, str]:
    """How far a packaged record can be trusted. None has been checked against a physical pack."""
    if label_check(barcode):
        return {"level": "pack_photo", "text": "Compared with pack photos, not with a physical pack."}
    return {"level": "community", "text": "Community record · not verified against a pack."}


def allergen_text(declared: list[str], *, packaged: bool) -> str:
    """An allergen that is not listed is never described as absent."""
    if not packaged:
        return f"Contains {_join(declared)}." if declared else "Check your ingredients for anything you react to."
    if declared:
        return f"This record declares {_join(declared)}. Others may be present but not listed. Check the pack."
    return "Allergen information is unavailable in this record. Check the pack."


def _avoided(declared: list[str], ingredients: str, avoid: set[str]) -> bool:
    text = f"{' '.join(declared)} {ingredients}"
    return any(re.search(rf"\b(?:{ALLERGENS[name]})\b", text, re.IGNORECASE) for name in avoid)


def _serving(product: DiscoveryProduct, unit: str, default: float) -> tuple[float, bool]:
    stated = parse_amount(product.serving_size)
    if stated and stated[1] == unit and 5 <= stated[0] <= 500:
        return float(stated[0]), True
    return default, False


def _explanation(name: str, result: Comparison, targets: dict[str, dict], basis: str) -> str:
    gains = _join([_phrase(key) for key in result.better])
    text = f"Suggested because {name} has {gains} {basis} than this product"
    helped = [targets[key] for key in result.better if key in targets]
    if helped:
        text += f", which is {_join([item['level'] + ' in ' + item['label'] for item in helped])}"
    text += "."
    if result.worse:
        text += f" It also has {_join([_phrase(key, improved=False) for key in result.worse])}."
    if result.unknown:
        text += f" {_sentence(_join([NUTRIENTS[key][0] for key in result.unknown]))}: not listed, so not compared."
    return text


def _card(result: Comparison | None) -> dict[str, object]:
    rows = result.rows if result else []
    return {
        "comparisons": rows,
        "advantages": [_sentence(_phrase(key)) for key in result.better] if result else [],
        "tradeoffs": [_sentence(_phrase(key, improved=False)) for key in result.worse] if result else [],
        "not_compared": [NUTRIENTS[row["nutrient"]][0] for row in rows if row["verdict"] == "unknown"],
        "badge": "idea" if not result else "better" if result.fit and not result.worse else "fit" if result.fit else "tradeoffs" if result.worse else "partial",
    }


def _brand(product: DiscoveryProduct) -> str:
    return re.sub(r"[^a-z]", "", (product.brand or "").casefold().split(",")[0])


def _line(product: DiscoveryProduct) -> tuple[str, str]:
    """Pack sizes of one product are one suggestion, not several."""
    squash = lambda text: re.sub(r"[^a-z]|\d+\s*(?:g|gm|ml)\b", "", (text or "").casefold())  # noqa: E731
    return _brand(product), squash(product.name)


def _packaged(
    catalogue: BundledCatalogue, selected: Profile, role: str, targets: dict[str, dict], avoid: set[str], stats: Counter | None,
) -> list[tuple[tuple, Profile, Comparison]]:
    product, drink = selected.product, FAMILIES[selected.family].drink
    kinds = set(ROLES[role][2])
    barcode, brand = (product.barcode or "").lstrip("0"), _brand(product)
    animal = _ANIMAL.search(f"{product.name} {' '.join(product.ingredients)}")
    found = []
    for (family, basis), candidates in _candidates(catalogue).items():
        if basis is not selected.basis:
            continue
        for other in candidates:
            item = other.product
            same_kind = other.kind == selected.kind
            if same_kind:
                if role not in _SAME_KIND_ALLOWED:
                    continue
            elif other.kind not in kinds:
                continue
            if (item.barcode or "").lstrip("0") == barcode or (brand and _brand(item) == brand) or _line(item) == _line(product):
                continue
            if not animal and _ANIMAL.search(f"{item.name} {' '.join(item.allergens)}"):
                continue
            # A drink offered in place of another is an unsweetened one.
            if role == "beverage" and other.kind == "soft drink" and (
                other.values.get("sugars", 1) >= 0.5 or _SWEETENERS.intersection(code.upper() for code in item.additives)
            ):
                continue
            # With something to avoid, a record that says nothing about allergens cannot be offered.
            if avoid and (not item.allergens or _avoided(list(item.allergens), " ".join(item.ingredients), avoid)):
                continue
            result = compare(selected.values, other.values, set(targets), drink=drink)
            if stats is not None:
                stats["pairs"] += 1
                stats[result if isinstance(result, str) else "fit" if result.fit else "tradeoff"] += 1
            if isinstance(result, str):
                continue
            rank = (
                not result.fit, -len(set(result.better).intersection(targets)), len(result.worse), len(result.unknown),
                confidence(item.barcode)["level"] != "pack_photo", -len(result.better),
                not (item.barcode or "").startswith("890"), -item.popularity, item.barcode,
            )
            found.append((rank, other, result))
    return sorted(found, key=lambda entry: entry[0])


def _pick(entries: list[tuple[tuple, Profile, Comparison]], limit: int, lines: set) -> list[tuple[tuple, Profile, Comparison]]:
    """The best few, at most two of one kind, so that the choices really differ."""
    picked: list = []
    kinds: Counter = Counter()
    for entry in entries:
        other = entry[1]
        line = _line(other.product)[1]  # two cards with one name look like a mistake
        if line in lines or kinds[other.kind] >= 2:
            continue
        picked.append(entry)
        lines.add(line)
        kinds[other.kind] += 1
        if len(picked) == limit:
            break
    return picked


def _homemade(
    role: str, selected: Profile | None, portion: tuple[float, bool], unit: str, targets: dict[str, dict], avoid: set[str], limit: int = 4,
) -> list[dict[str, object]]:
    library = food_library()
    serving = portion[0]
    mine = {key: value * serving / 100 for key, value in selected.values.items()} if selected else {}
    compared, ideas = [], []
    for food in library["foods"]:
        # Dips stand in for particular sauces only, so a food may name a kind instead of a role.
        if not {role, selected.kind if selected else ""}.intersection(food["roles"]) or (avoid and _avoided(food["allergens"], "", avoid)):
            continue
        result = None
        if selected and food["per_serving"]:
            outcome = compare(mine, food["per_serving"], set(targets), drink=FAMILIES[selected.family].drink, whole_fruit=food["type"] == "fruit")
            if isinstance(outcome, str):
                continue
            result = outcome
        notes = []
        if food["type"] == "fruit":
            notes.append("The sugar in whole fruit is not the free sugar that intake advice limits.")
        if food["type"] == "meal" and food["ingredients"] and food["id"] != "hummus":
            notes.append("Calculated from the stated ingredients. Salt is not included: adding it raises the sodium.")
        amount = f"{food['serving_g']:g} g" if food["serving_g"] else None
        if food["type"] == "meal" and food["serving_g"]:
            amount = f"{amount} of ingredients, before cooking water"
        why = (
            _explanation(food["name"].lower(), result, targets, "per serving") if result else
            f"An idea for {ROLES[role][0]}. " + ("We have no reliable composition figures for it, so it is not compared." if not food["per_serving"] else "This record's values are not good enough to compare against it.")
        )
        credit = library["credits"].get(food["id"])
        card = {
            "kind": "food", "id": food["id"], "name": food["name"], "also": food["also"], "category": food["category"],
            "preparation": food["preparation"], "why": why, **_card(result), "notes": notes,
            "image": f"/assets/foods/{food['id']}.jpg" if credit else None, "image_credit": credit,
            "portion": (f"{amount or 'One serving'} compared with {serving:g} {unit} of this product{'' if portion[1] else ' (an assumed serving)'}." if result else amount),
            "basis": "per serving" if result else None,
            "allergens": allergen_text(food["allergens"], packaged=False),
            "source": {"label": library["source"], "url": library["source_url"]} if food["per_serving"] else None,
            "verification": "USDA reference values, not measured in your kitchen." if food["per_serving"] else "No composition data.",
        }
        if result:
            compared.append(((not result.fit, -len(set(result.better).intersection(targets)), len(result.worse), -len(result.better)), card))
        else:
            ideas.append(card)
    cards = [card for _, card in sorted(compared, key=lambda entry: entry[0])][:limit]
    return cards + ideas[:min(2, limit - len(cards))]


def find_swaps(
    catalogue: BundledCatalogue, product: DiscoveryProduct, *, avoid: set[str] | None = None,
    limit: int = 3, stats: Counter | None = None,
) -> dict[str, object]:
    """Status is "found", "none", "no_concern", "insufficient" or "unsupported".

    ``better`` and ``options`` are packaged products; ``homemade`` are unpackaged foods.
    """
    avoid = {name for name in (avoid or set()) if name in ALLERGENS}
    base: dict[str, object] = {
        "role": None, "basis": None, "concerns": [], "better": [], "options": [], "homemade": [],
        "confidence": confidence(product.barcode), "avoid": sorted(avoid),
    }

    def finish(status: str, message: str | None) -> dict[str, object]:
        return {**base, "status": status, "message": message}

    kind = classify(product)
    role = _ROLE_OF_FAMILY.get(kind[1]) if kind else None
    if not kind or not role:
        return finish("unsupported", "We can't yet tell what this food is used for well enough to suggest a substitute.")
    base["role"] = ROLES[role][0]
    selected = profile(product)
    unit = "ml" if FAMILIES[kind[1]].drink else "g"
    if not selected or not any(key in selected.values for key in _CONCERN_KEYS):
        base["homemade"] = _homemade(role, None, (ROLES[role][1], False), unit, {}, avoid)
        return finish("insufficient", "This record lacks reliable sugar, sodium or fat values on a known basis, so nothing here is claimed to be better than it.")

    unit = "ml" if selected.basis is MeasurementBasis.PER_100_ML else "g"
    base["basis"] = f"100 {unit}"
    targets = {item["nutrient"]: item for item in concerns(selected.values, selected.family)}
    base["concerns"] = list(targets.values())
    if not targets:
        return finish("no_concern", "On the values listed, this product is low in sugars, salt and fat, so we have nothing specific to improve on.")

    portion = _serving(product, unit, ROLES[role][1])
    entries = _packaged(catalogue, selected, role, targets, avoid, stats)
    lines: set = set()
    fits = _pick([entry for entry in entries if entry[2].fit], limit, lines)
    rest = _pick([entry for entry in entries if not entry[2].fit], limit, lines)
    for bucket, picked in (("better", fits), ("options", rest)):
        for _, other, result in picked:
            item = other.product
            declared = sorted({name.casefold() for name in item.allergens})
            warning = (label_check(item.barcode) or {}).get("allergen_warning")
            notes = ["Sweetened with non-sugar sweeteners."] if _SWEETENERS.intersection(code.upper() for code in item.additives) else []
            base[bucket].append({
                "kind": "product", "id": item.barcode, "name": item.name, "product": item, "category": other.kind,
                "why": _explanation("this one", result, targets, f"per 100 {unit}"), **_card(result), "notes": notes,
                "portion": f"Compared per 100 {unit}. A serving of yours is {portion[0]:g} {unit}{'' if portion[1] else ' (assumed)'}.",
                "basis": f"per 100 {unit}", "allergens": " ".join(filter(None, (allergen_text(declared, packaged=True), warning))),
                "source": {"label": "Open Food Facts record", "url": item.source_locator}, "verification": confidence(item.barcode)["text"],
            })
    base["homemade"] = _homemade(role, selected, portion, unit, targets, avoid)
    if not (base["better"] or base["options"] or base["homemade"]):
        return finish("none", "We couldn't find a suitable substitute with enough reliable information yet.")
    return finish("found", None)
