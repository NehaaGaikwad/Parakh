"""Better food choices: diverse, practical substitutes, including fresh foods and home cooking.

Deterministic. No model writes or ranks anything and there is no health score.

1. *What is being replaced.* The product's family gives its eating experience (sweet or
   savoury, crunchy, creamy, cold, a meal, a drink) and the words in its name its flavour.
2. *Candidates.* Every food in ``data/foods`` and packaged products are described the same
   way; only those that offer the same kind of experience are considered. No product or
   food is mapped to another by name.
3. *Safety and nutrition.* Diet, allergens and occasion filter first. A food with numbers
   must improve something the product is medium or high in, without a large disadvantage.
4. *Variety.* Suggestions are picked for suitability and for being unlike those already
   picked. Near-equal candidates take turns from product to product.
"""

from __future__ import annotations

import hashlib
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


# --- What is being replaced ------------------------------------------------------

# family -> (slot, how it is eaten, typical serving in g or ml when the record states none)
EXPERIENCE: dict[str, tuple[str, str, float]] = {
    "instant_noodles": ("meal", "savoury warm soft filling breakfast lunch dinner snack", 70),
    "pasta": ("meal", "savoury warm soft filling lunch dinner", 70),
    "soup": ("meal", "savoury warm liquid light lunch dinner", 200),
    "savoury_snack": ("savoury_snack", "savoury crunchy snack tea", 30),
    "cracker": ("savoury_snack", "savoury crunchy snack tea light", 30),
    "rusk": ("sweet", "sweet crunchy tea snack", 30),
    "sweet_biscuit": ("sweet", "sweet crunchy tea snack", 30),
    "cake": ("sweet", "sweet soft dessert tea", 50),
    "chocolate": ("sweet", "sweet dessert snack creamy", 30),
    "bar": ("sweet", "sweet chewy snack ontogo postworkout", 40),
    "ice_cream": ("cold_dessert", "sweet cold creamy dessert", 100),
    "soft_drink": ("drink", "drink liquid cold sweet", 250),
    "juice": ("drink", "drink liquid cold sweet juicy", 200),
    "energy_drink": ("drink", "drink liquid cold sweet", 250),
    "syrup": ("drink", "drink liquid cold sweet", 250),
    "milk_drink": ("milk_drink", "drink liquid creamy cold sweet", 200),
    "paneer": ("protein", "savoury soft protein lunch dinner", 100),
    "cheese": ("protein", "savoury creamy protein snack", 30),
    "tofu": ("protein", "savoury soft protein lunch dinner", 100),
    "milk": ("milk", "liquid creamy breakfast", 200),
    "curd": ("curd", "creamy cold breakfast snack", 100),
    "cereal": ("breakfast", "breakfast filling", 40),
    "ketchup": ("dip", "savoury tangy dip", 15),
    "mayonnaise": ("dip", "savoury creamy dip", 15),
    "peanut_butter": ("nut_spread", "savoury nut creamy", 15),
    "jam": ("fruit_spread", "sweet soft", 20),
    "pickle": ("pickle", "savoury tangy", 10),
    "bread": ("bread", "savoury soft breakfast", 50),
    "nuts": ("nuts", "nut crunchy snack", 30),
}
SLOT_LABEL = {
    "meal": "a quick meal", "savoury_snack": "a crunchy, savoury snack", "sweet": "something sweet", "cold_dessert": "a cold dessert",
    "drink": "a drink", "milk_drink": "a milk-based drink", "protein": "a protein food such as paneer", "milk": "milk",
    "curd": "curd or yoghurt", "breakfast": "a breakfast food", "dip": "a sauce or dip", "nut_spread": "a nut spread",
    "fruit_spread": "a fruit spread", "pickle": "a pickle", "bread": "bread", "nuts": "nuts",
}
# Products we cannot compare still get ideas: aisle -> (slot, how it is eaten).
AISLE_IDEAS: dict[str | None, tuple[str, str]] = {
    "beverages": ("drink", "drink liquid"), "snacks": ("savoury_snack", "savoury crunchy snack tea"),
    "chocolates-sweets": ("sweet", "sweet dessert snack"), "biscuits": ("sweet", "sweet crunchy tea snack"),
    "fruits-nuts": ("fruit_nut", "sweet chewy crunchy snack"), "noodles-pasta": ("meal", "savoury warm filling lunch dinner"),
    "breakfast": ("breakfast", "breakfast filling"), "staples": ("meal", "savoury warm filling lunch dinner"),
    "bakery": ("breakfast", "breakfast soft"), "spices": ("salad", "savoury fresh tangy"),
    "spreads-sauces": ("dip", "savoury tangy dip"), "dairy": ("dip", "savoury creamy dip"),
    "health": ("protein", "protein postworkout"), None: ("anything", "snack"),
}
# A suggestion for food meant for infants or for medical use could do harm.
_NO_IDEAS = re.compile(r"\b(?:infant|baby|first age|follow[- ]?up formula|infant formulas?|rehydration|tablets?|capsules?)\b", re.IGNORECASE)
# Packaged kinds that may stand in for others, described like the library foods.
KIND_TRAITS = {
    "roasted snack": "savoury crunchy snack tea ontogo", "popcorn": "savoury crunchy snack tea light", "nuts": "nut neutral crunchy snack tea ontogo",
    "oats": "meal breakfast savoury warm soft filling", "dalia": "meal breakfast savoury warm soft filling", "poha": "meal breakfast savoury warm soft filling",
    "muesli": "breakfast filling sweet crunchy", "water": "drink liquid cold neutral light", "soft drink": "drink liquid cold", "coconut water": "drink liquid cold sweet",
    "buttermilk": "drink milkdrink liquid cold savoury", "milk": "drink milk milkdrink liquid creamy", "curd or yogurt": "curd creamy cold",
    "tofu": "protein savoury soft", "paneer": "protein savoury soft",
}
# For these a better version of the very same food is a genuine substitute.
_SAME_KIND_ALLOWED = {"protein", "milk", "curd", "dip", "nut_spread", "fruit_spread", "bread", "nuts"}
_FLAVOURS = {
    "chocolate": r"choco|cocoa", "mango": r"mango|aam", "banana": r"banana", "orange": r"orange", "apple": r"apple", "strawberry": r"strawberr",
    "berry": r"berry|berries", "pineapple": r"pineapple", "grape": r"grape", "lemon": r"lemon|lime|nimbu", "coconut": r"coconut",
    "almond": r"almond|badam", "cashew": r"cashew|kaju", "nut": r"nuts?|hazelnut|peanut", "masala": r"masala|spicy|chill?i|peri",
    "tomato": r"tomato", "corn": r"corn", "caramel": r"caramel|butterscotch|toffee", "cola": r"cola|coke|pepsi|thums", "coffee": r"coffee|mocha",
    "tea": r"tea", "soda": r"soda", "curd": r"curd|dahi|yogh?urt", "chips": r"chips|crisps",
}
_ANIMAL = re.compile(r"\b(?:chicken|egg|fish|meat|mutton|prawn)s?\b", re.IGNORECASE)
_NOT_VEGAN = re.compile(r"\b(?:milk|ghee|butter(?!\s*scotch)|whey|casein|curd|cheese|cream|paneer|yogh?urt|honey|egg|lactose)\b", re.IGNORECASE)
ALLERGENS = {
    "milk": r"milk|dairy|lactose|whey|casein", "gluten": r"gluten|wheat|barley|rye|oats?", "soybeans": r"soy|soya|soybeans?",
    "peanuts": r"pea ?nuts?|groundnuts?", "nuts": r"(?<!pea)(?<!ground)nuts?|almonds?|cashews?|walnuts?|pistachios?|hazelnuts?",
    "sesame": r"sesame(?: seeds)?", "mustard": r"mustard", "egg": r"eggs?",
}
DIETS = {"vegan": {"vegan"}, "vegetarian": {"vegan", "vegetarian"}, "eggetarian": {"vegan", "vegetarian", "egg"}, "nonvegetarian": {"vegan", "vegetarian", "egg", "nonveg"}}
OCCASIONS = {"breakfast", "lunch", "dinner", "snack", "tea", "dessert", "postworkout", "ontogo"}
GROUPS = {
    "meal": "Quick meal alternatives", "crunchy": "Crunchy and savoury alternatives", "sweet": "Naturally sweet alternatives",
    "fresh": "Fresh food choices", "drinks": "Drinks to try", "other": "Other suitable options",
}
_LIBRARY = Path(__file__).resolve().parents[3] / "data" / "foods"
_CONCERN_KEYS = ("sugars", "saturated_fat", "sodium", "fat")
_LOW_FIBRE = 3.0  # Codex "source of fibre" starts at 3 g per 100 g
_SHOWN = ("sugars", "added_sugars", "sodium", "saturated_fat", "fat", "trans_fat", "fiber", "protein", "energy")
# A disadvantage only rules a food out when what it brings is itself a real amount:
# roughly "not low" per 100 g, or a fifth of a day in one serving.
_FLOOR_PER_100 = {"sugars": 5.0, "added_sugars": 5.0, "sodium": 120.0, "saturated_fat": 1.5, "fat": 3.0}
_FLOOR_PER_SERVING = {"sugars": 12.0, "added_sugars": 10.0, "sodium": 500.0, "saturated_fat": 4.0, "fat": 15.0}


@dataclass(frozen=True, slots=True)
class SwapContext:
    """What is known about the person asking. A diet plan can fill this in later;
    nothing about anyone's requirements is assumed."""

    avoid: frozenset[str] = frozenset()
    diet: str | None = None
    occasion: str | None = None
    seen: frozenset[str] = frozenset()  # ids already shown, to offer different ones


@lru_cache(maxsize=1)
def food_library() -> dict:
    data = json.loads((_LIBRARY / "alternatives.json").read_text(encoding="utf-8"))
    credits = _LIBRARY / "photo-credits.json"
    data["credits"] = json.loads(credits.read_text(encoding="utf-8")) if credits.exists() else {}
    return data


def food_detail(food_id: str) -> dict[str, object] | None:
    library = food_library()
    item = next((food for food in library["foods"] if food["id"] == food_id), None)
    if not item:
        return None
    credit = library["credits"].get(food_id)
    return {
        **item, "image": f"/assets/foods/{food_id}.jpg" if credit else None, "image_credit": credit,
        "source": {"label": library["source"], "url": library["source_url"]} if item["per_serving"] else None,
        "allergen_text": allergen_text(item["allergens"], packaged=False),
    }


def flavours(text: str) -> set[str]:
    return {name for name, words in _FLAVOURS.items() if re.search(rf"\b(?:{words})", text, re.IGNORECASE)}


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


def offers(slot: str, traits: set[str]) -> bool:
    """Whether something with these traits can be what the person was after."""
    drink, meal = "drink" in traits, "meal" in traits
    if slot == "meal":
        return meal
    if slot == "savoury_snack":
        return {"savoury", "snack"} <= traits and not drink and not meal
    if slot == "sweet":
        # Frozen foods answer a craving for ice cream, not for a biscuit or a chocolate.
        return "sweet" in traits and "frozen" not in traits and not drink and not meal and bool(traits & {"snack", "dessert", "tea"})
    if slot == "cold_dessert":
        return {"sweet", "cold"} <= traits and not drink and not meal
    if slot == "drink":
        return drink and "milkdrink" not in traits and "milk" not in traits
    if slot == "milk_drink":
        return "milkdrink" in traits
    if slot == "salad":
        return "salad" in traits and not drink
    if slot == "fruit_nut":
        return bool(traits & {"fruit", "nuts", "dried_fruit"}) and not drink
    if slot == "anything":
        return "snack" in traits and not drink and "frozen" not in traits
    if slot == "breakfast":
        return "breakfast" in traits and not drink
    if slot == "curd":
        return "curd" in traits and "dip" not in traits and not drink
    return {"protein": "protein", "milk": "milk", "dip": "dip", "nut_spread": "nutspread", "fruit_spread": "fruitspread", "nuts": "nut"}.get(slot, "") in traits


def experience_score(wanted: set[str], flavour: set[str], traits: set[str], offered: set[str], minutes: int | None) -> float:
    score = 2.0 * len(wanted & traits & {"crunchy", "creamy", "chewy", "juicy", "liquid", "soft"})
    score += 2.0 * len(wanted & traits & {"cold", "warm"})
    score += 3.0 * min(len(flavour & offered), 2)
    score += 0.5 * min(len(wanted & traits & OCCASIONS), 3)
    if "filling" in wanted and "filling" in traits:
        score += 1.0
    if minutes is not None:
        score += 1.0 if minutes <= 10 else 0.5 if minutes <= 20 else -0.5 if minutes > 30 else 0.0
    return score


@dataclass(frozen=True, slots=True)
class Comparison:
    rows: list[dict[str, object]]
    better: list[str]
    worse: list[str]
    unknown: list[str]  # something to improve, or a limit nutrient, that the candidate does not state
    fit: bool  # improves a concern with no important known trade-off


def compare(
    mine: dict[str, float], theirs: dict[str, float], targets: set[str], *, drink: bool, whole_fruit: bool = False, per_serving: bool = False,
) -> Comparison | str:
    """The comparison, or why this is not a substitute: "no_improvement" or "disadvantage"."""
    floor = _FLOOR_PER_SERVING if per_serving else _FLOOR_PER_100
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
            if abs(b - a) >= max(NUTRIENTS[nutrient][3][1 if drink else 0], _MAJOR_SHARE * a) and b > floor.get(nutrient, float("inf")):
                major.append(nutrient)
    if set(major).intersection(("sugars", "added_sugars", "sodium", "saturated_fat")) or ("fat" in major and "saturated_fat" not in better):
        return "disadvantage"
    # A concern must improve; where there is none to improve, more fibre or protein can count.
    helped = set(better).intersection(targets)
    if not helped and not set(better).intersection(("fiber", "protein")):
        return "no_improvement"
    limited = {"sugars", "added_sugars", "sodium", "saturated_fat"}
    fit = bool(helped) and not unknown and not set(worse).intersection(limited)
    return Comparison(rows, better, worse, unknown, fit)


def _phrase(nutrient: str, *, improved: bool = True) -> str:
    label, _, more_is_better, *_ = NUTRIENTS[nutrient]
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


def _avoided(declared: list[str], ingredients: str, avoid: frozenset[str]) -> bool:
    text = f"{' '.join(declared)} {ingredients}"
    return any(re.search(rf"\b(?:{ALLERGENS[name]})\b", text, re.IGNORECASE) for name in avoid)


def _serving(product: DiscoveryProduct, unit: str, default: float) -> tuple[float, bool]:
    stated = parse_amount(product.serving_size)
    # A stated serving far below a normal portion (one biscuit) would make every whole food look worse.
    if stated and stated[1] == unit and 0.6 * default <= stated[0] <= 500:
        return float(stated[0]), True
    return default, False


def _card(result: Comparison | None) -> dict[str, object]:
    rows = result.rows if result else []
    return {
        "comparisons": rows,
        "advantages": [_sentence(_phrase(key)) for key in result.better] if result else [],
        "tradeoffs": [_sentence(_phrase(key, improved=False)) for key in result.worse] if result else [],
        "not_compared": [NUTRIENTS[row["nutrient"]][0] for row in rows if row["verdict"] == "unknown"],
        "badge": "idea" if not result else "better" if result.fit and not result.worse else "fit" if result.fit else "tradeoffs" if result.worse else "partial",
    }


def _why(wanted: set[str], flavour: set[str], traits: set[str], offered: set[str], minutes: int | None, result: Comparison | None, targets: dict, basis: str) -> str:
    shared = [word for word in ("sweet", "savoury", "crunchy", "creamy", "chewy", "cold", "warm", "filling") if word in wanted and word in traits]
    parts = []
    if shared:
        parts.append(f"{_sentence(_join(shared[:3]))}, like what you are replacing.")
    match = sorted(flavour & offered - {"chips", "cola", "soda"})
    if match:
        parts.append(f"Keeps a {_join(match[:2])} flavour.")
    if minutes is not None:
        parts.append("Nothing to prepare." if minutes == 0 else f"Ready in about {minutes} minutes.")
    if result:
        helped = [targets[key] for key in result.better if key in targets]
        sentence = f"{_sentence(basis)} it has {_join([_phrase(key) for key in result.better])}"
        if helped:
            sentence += f" than this product, which is {_join([item['level'] + ' in ' + item['label'] for item in helped])}"
        else:
            sentence += " than this product"
        parts.append(sentence + (f", but {_join([_phrase(key, improved=False) for key in result.worse])}." if result.worse else "."))
    return " ".join(parts)


def _turn(barcode: str | None, candidate: str) -> float:
    """A stable number from 0 to 1 for a product and a candidate, so near-equal candidates take turns."""
    return int.from_bytes(hashlib.sha256(f"{barcode}|{candidate}".encode()).digest()[:4], "big") / 2**32


@dataclass(frozen=True, slots=True)
class Candidate:
    id: str
    score: float
    family: str  # food group, or the packaged kind
    base: str | None  # main ingredient, so two versions of one thing are not shown together
    group: str
    build: object  # () -> card


def diverse(candidates: list[Candidate], limit: int) -> list[Candidate]:
    """Best first, each later pick discounted by how much it resembles those already picked."""
    picked: list[Candidate] = []
    pool = sorted(candidates, key=lambda item: (-item.score, item.id))
    while pool and len(picked) < limit:
        def value(item: Candidate) -> float:
            same = sum(other.family == item.family for other in picked)
            base = any(item.base and other.base == item.base for other in picked)
            return item.score - 3.0 * same - (6.0 if base else 0.0)
        best = max(pool, key=value)
        pool.remove(best)
        picked.append(best)
    return picked


def _display_group(group: str, slot: str, traits: set[str]) -> str:
    if "drink" in traits:
        return "drinks"
    if slot == "meal" or group == "meal" and slot == "breakfast":
        return "meal"
    if group in ("fruit", "salad", "vegetable"):
        return "fresh"
    if slot in ("savoury_snack", "sweet", "cold_dessert"):
        return "crunchy" if slot == "savoury_snack" else "sweet"
    return "other"


def _library_candidates(
    slot: str, wanted: set[str], flavour: set[str], selected: Profile | None, portion: tuple[float, bool], unit: str,
    targets: dict, context: SwapContext, barcode: str | None, animal: bool, stats: Counter | None,
) -> list[Candidate]:
    library = food_library()
    serving, stated = portion
    mine = {key: value * serving / 100 for key, value in selected.values.items()} if selected else {}
    diets = DIETS.get(context.diet or "", DIETS["nonvegetarian" if animal else "vegetarian"])
    found = []
    for food in library["foods"]:
        traits = set(food["traits"]) | {food["group"]}
        if not offers(slot, traits) or food["id"] in context.seen or food["diet"] not in diets:
            continue
        if context.occasion and context.occasion not in traits:
            continue
        if context.avoid and _avoided(food["allergens"], "", context.avoid):
            continue
        result = None
        if targets and food["per_serving"]:
            outcome = compare(mine, food["per_serving"], set(targets), drink=FAMILIES[selected.family].drink,
                              whole_fruit=food["group"] == "fruit", per_serving=True)
            if isinstance(outcome, str):
                if stats is not None:
                    stats["food_" + outcome] += 1
                continue
            result = outcome
        offered = flavours(f"{food['name']} {food['id']}") | (set(food["traits"]) & set(_FLAVOURS))
        nutrition = 0.0
        if result:
            limited = set(result.worse) & {"sugars", "sodium", "saturated_fat"}
            nutrition = (1.5 * len(set(result.better) & set(targets)) + 0.5 * len(set(result.better) - set(targets))
                         - 1.0 * len(limited) - 0.3 * len(set(result.worse) - limited) - 0.5 * len(result.unknown) + (2.0 if result.fit else 0.0))
        score = min(nutrition, 4.0) + 0.6 * experience_score(wanted, flavour, traits, offered, food["prep_minutes"]) + 12.0 * _turn(barcode, food["id"])
        main = food["ingredients"][0]["name"] if food["ingredients"] else food["id"]

        def build(food=food, result=result, traits=traits, offered=offered) -> dict[str, object]:
            notes = []
            if food["group"] == "fruit":
                notes.append("The sugar in whole fruit is not the free sugar that intake advice limits.")
            added = food["added"]
            if added["salt"] or added["oil"]:
                notes.append("Includes " + _join([f"{added[key]:g} g {key}" for key in ("oil", "salt") if added[key]]) + ".")
            credit = library["credits"].get(food["id"])
            amount = f"{food['serving_g']:g} g" if food["serving_g"] else None
            if amount and food["group"] == "meal":
                amount += " of ingredients, before cooking water"
            return {
                "kind": "food", "id": food["id"], "name": food["name"], "also": food["also"], "category": food["group"].replace("_", " "),
                "why": _why(wanted, flavour, traits, offered, food["prep_minutes"], result, targets, "Per serving,"), **_card(result), "notes": notes,
                "prep_minutes": food["prep_minutes"], "serving": amount,
                "image": f"/assets/foods/{food['id']}.jpg" if credit else None, "image_credit": credit,
                "portion": f"Compared with {serving:g} {unit} of this product{'' if stated else ' (an assumed serving)'}." if result else None,
                "basis": "per serving" if result else None,
                "allergens": allergen_text(food["allergens"], packaged=False),
                "source": {"label": library["source"], "url": library["source_url"]} if food["per_serving"] else None,
                "verification": "USDA reference values, not measured in your kitchen." if food["per_serving"] else "No composition data: a suggestion, not a comparison.",
            }

        found.append(Candidate(food["id"], score, food["group"], main, _display_group(food["group"], slot, traits), build))
    return found


def _brand(product: DiscoveryProduct) -> str:
    return re.sub(r"[^a-z]", "", (product.brand or "").casefold().split(",")[0])


def _name_key(product: DiscoveryProduct) -> str:
    return re.sub(r"[^a-z]|\d+\s*(?:g|gm|ml)\b", "", (product.name or "").casefold())


def _packaged_candidates(
    catalogue: BundledCatalogue, slot: str, wanted: set[str], flavour: set[str], selected: Profile, targets: dict,
    context: SwapContext, portion: tuple[float, bool], animal: bool, stats: Counter | None,
) -> list[Candidate]:
    product, drink = selected.product, FAMILIES[selected.family].drink
    unit = "ml" if selected.basis is MeasurementBasis.PER_100_ML else "g"
    barcode, brand = (product.barcode or "").lstrip("0"), _brand(product)
    found = []
    for (_, basis), candidates in _candidates(catalogue).items():
        if basis is not selected.basis:
            continue
        for other in candidates:
            item = other.product
            if other.kind == "popcorn" and re.search(r"\bkernels?\b", item.name or "", re.IGNORECASE):
                continue  # uncooked kernels are an ingredient, not a snack
            same = other.kind == selected.kind
            traits = set(KIND_TRAITS.get(other.kind, "").split())
            offered = flavours(f"{item.name}")
            if offered & {"chocolate", "caramel"}:
                traits.add("sweet")
                traits.discard("savoury")
            if same:
                if slot not in _SAME_KIND_ALLOWED:
                    continue
            elif not offers(slot, traits):
                continue
            if item.barcode in context.seen or (item.barcode or "").lstrip("0") == barcode or (brand and _brand(item) == brand) or _name_key(item) == _name_key(product):
                continue
            text = f"{item.name} {' '.join(item.ingredients)}"
            if not animal and context.diet not in ("eggetarian", "nonvegetarian") and _ANIMAL.search(f"{item.name} {' '.join(item.allergens)}"):
                continue
            if context.diet == "vegetarian" and _ANIMAL.search(text) or context.diet == "vegan" and _NOT_VEGAN.search(f"{text} {' '.join(item.allergens)}"):
                continue
            if context.occasion and context.occasion not in traits:
                continue
            # A drink offered in place of another is an unsweetened one.
            if slot == "drink" and other.kind == "soft drink" and (
                other.values.get("sugars", 1) >= 0.5 or _SWEETENERS.intersection(code.upper() for code in item.additives)
            ):
                continue
            # With something to avoid, a record that says nothing about allergens cannot be offered.
            if context.avoid and (not item.allergens or _avoided(list(item.allergens), " ".join(item.ingredients), context.avoid)):
                continue
            result = compare(selected.values, other.values, set(targets), drink=drink)
            if stats is not None:
                stats["pairs"] += 1
                stats[result if isinstance(result, str) else "fit" if result.fit else "tradeoff"] += 1
            if isinstance(result, str):
                continue
            nutrition = 1.0 * len(set(result.better) & set(targets)) - 1.0 * len(set(result.worse)) - 0.5 * len(result.unknown) + (3.0 if result.fit else 0.0)
            score = (nutrition + experience_score(wanted, flavour, traits, offered, None)
                     + (0.5 if (item.barcode or "").startswith("890") else 0.0) + 6.0 * _turn(product.barcode, item.barcode or ""))

            def build(item=item, kind=other.kind, result=result, traits=traits, offered=offered) -> dict[str, object]:
                declared = sorted({name.casefold() for name in item.allergens})
                warning = (label_check(item.barcode) or {}).get("allergen_warning")
                notes = ["Sweetened with non-sugar sweeteners."] if _SWEETENERS.intersection(code.upper() for code in item.additives) else []
                return {
                    "kind": "product", "id": item.barcode, "name": item.name, "product": item, "category": kind,
                    "why": _why(wanted, flavour, traits, offered, None, result, targets, f"Per 100 {unit},"), **_card(result), "notes": notes,
                    "prep_minutes": None, "serving": None,
                    "portion": f"A serving of yours is {portion[0]:g} {unit}{'' if portion[1] else ' (assumed)'}.",
                    "basis": f"per 100 {unit}", "allergens": " ".join(filter(None, (allergen_text(declared, packaged=True), warning))),
                    "source": {"label": "Open Food Facts record", "url": item.source_locator}, "verification": confidence(item.barcode)["text"],
                }

            found.append(Candidate(item.barcode or "", score, f"packaged {other.kind}", _name_key(item), _display_group("packaged", slot, traits), build))
    # Records with one name look like the same thing twice; the best of each name stands for it.
    unique: dict[str, Candidate] = {}
    for item in sorted(found, key=lambda entry: -entry.score):
        unique.setdefault(item.base or item.id, item)
    return list(unique.values())


def _ideas(base: dict, product: DiscoveryProduct, context: SwapContext, limit: int, message: str | None) -> str | None:
    """Fill ``base`` with suggestions that compare nothing and claim nothing."""
    text = f"{product.name} {product.source_category or ''}"
    if _NO_IDEAS.search(text):
        return "This looks like food for infants or for medical use, so we don't suggest substitutes. Ask a doctor."
    kind = classify(product)
    if kind and kind[1] in EXPERIENCE and EXPERIENCE[kind[1]][0] not in ("pickle", "bread"):
        slot, traits, serving = EXPERIENCE[kind[1]]
    else:
        slot, traits = AISLE_IDEAS.get(product.aisle, AISLE_IDEAS[None])
        serving = 100.0
    animal = bool(_ANIMAL.search(text))
    pool = _library_candidates(slot, set(traits.split()), flavours(text), None, (serving, False), "g", {}, context, product.barcode, animal, None)
    chosen = diverse(pool, limit)
    cards: dict[str, list] = {}
    for item in chosen:
        cards.setdefault(item.group, []).append(item.build())
    base["groups"] = [{"key": key, "title": title, "cards": cards[key]} for key, title in GROUPS.items() if key in cards]
    base["more"] = len(pool) > len(chosen)
    if not chosen:
        return message or "We couldn't find a suitable idea that meets these choices."
    return f"{message} Here are some ideas to try; they are not compared with this product." if message else None


def find_swaps(
    catalogue: BundledCatalogue, product: DiscoveryProduct, *, context: SwapContext = SwapContext(),
    limit: int = 4, stats: Counter | None = None,
) -> dict[str, object]:
    """Status is "found", "none", "no_concern", "insufficient" or "unsupported".

    ``groups`` holds the suggestions, unpackaged foods and packaged products together.
    """
    context = SwapContext(
        avoid=frozenset(name for name in context.avoid if name in ALLERGENS), diet=context.diet if context.diet in DIETS else None,
        occasion=context.occasion if context.occasion in OCCASIONS else None, seen=context.seen,
    )
    base: dict[str, object] = {
        "role": None, "basis": None, "concerns": [], "groups": [], "more": False, "confidence": confidence(product.barcode),
        "avoid": sorted(context.avoid), "diet": context.diet, "occasion": context.occasion,
    }

    def finish(status: str, message: str | None) -> dict[str, object]:
        if not base["groups"]:
            message = _ideas(base, product, context, limit, message)
        return {**base, "status": status, "message": message}

    kind = classify(product)
    if not kind or kind[1] not in EXPERIENCE or EXPERIENCE[kind[1]][0] in ("pickle", "bread"):
        return finish("unsupported", "We don't yet have suitable alternatives for this kind of food." if kind else "We can't yet tell what this food is used for well enough to suggest a substitute.")
    slot, traits, serving = EXPERIENCE[kind[1]]
    wanted = set(traits.split())
    flavour = flavours(f"{product.name} {product.source_category or ''}")
    base["role"] = SLOT_LABEL[slot]
    animal = bool(_ANIMAL.search(f"{product.name} {' '.join(product.ingredients)}"))
    selected = profile(product)
    unit = "ml" if FAMILIES[kind[1]].drink else "g"
    targets: dict = {}
    status, message = "found", None
    if not selected or not any(key in selected.values for key in _CONCERN_KEYS):
        selected = None
        portion = (serving, False)
        status, message = "insufficient", "This record lacks reliable sugar, sodium or fat values, so these are ideas only: nothing here is claimed to be better than it."
    else:
        unit = "ml" if selected.basis is MeasurementBasis.PER_100_ML else "g"
        base["basis"] = f"100 {unit}"
        targets = {item["nutrient"]: item for item in concerns(selected.values, selected.family)}
        base["concerns"] = list(targets.values())
        portion = _serving(product, unit, serving)
        if not targets:
            return finish("no_concern", "On the values listed, this product is low in sugars, salt and fat, so we have nothing specific to improve on.")

    pool = _library_candidates(slot, wanted, flavour, selected, portion, unit, targets, context, product.barcode, animal, stats)
    shop = _packaged_candidates(catalogue, slot, wanted, flavour, selected, targets, context, portion, animal, stats) if selected else []
    # The best few only: mostly foods, with room for one packaged product when there is one.
    chosen = diverse(pool, limit - 1 if shop else limit)
    taken = {re.sub(r"[^a-z]", "", item.id) for item in chosen}
    # A packaged "Almonds" beside the food "Almonds" would read as the same suggestion twice.
    chosen += diverse([item for item in shop if item.base not in taken], limit - len(chosen))
    base["more"] = len(pool) + len(shop) > len(chosen)
    if not chosen:
        return finish("none", "We couldn't find a suitable alternative that meets these choices yet.")
    cards: dict[str, list] = {}
    for item in chosen:
        cards.setdefault(item.group, []).append(item.build())
    base["groups"] = [{"key": key, "title": title, "cards": cards[key]} for key, title in GROUPS.items() if key in cards]
    return finish(status, message)
