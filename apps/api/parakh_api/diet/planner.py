"""Builds meals from the food library to fit a person's targets, tastes and routine."""

from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path

from ..swaps import ALLERGENS, DIETS, allergen_text, food_library

SLOTS = ("early_morning", "breakfast", "mid_morning", "lunch", "evening_snack", "dinner", "bedtime")
SLOT_NAMES = {"early_morning": "Early morning", "breakfast": "Breakfast", "mid_morning": "Mid-morning snack", "lunch": "Lunch",
              "evening_snack": "Evening snack", "dinner": "Dinner", "bedtime": "Bedtime"}
DEFAULT_TIMES = {"early_morning": "07:00", "breakfast": "08:30", "mid_morning": "11:00", "lunch": "13:30", "evening_snack": "17:00", "dinner": "20:30", "bedtime": "22:00"}
_SHARE = {"early_morning": 0.05, "breakfast": 0.25, "mid_morning": 0.10, "lunch": 0.30, "evening_snack": 0.10, "dinner": 0.25, "bedtime": 0.05}
REGIONS = ("north", "south", "west", "east")
_NUMBERS = ("energy", "protein", "carbohydrates", "fat", "saturated_fat", "fiber", "sugars", "sodium")
_DISHES = Path(__file__).resolve().parents[4] / "data" / "foods" / "indian-dishes.json"


@lru_cache(maxsize=1)
def dishes() -> dict[str, dict]:
    """Home-style Indian dishes, built by scripts/build_indian_dishes.py."""
    found = json.loads(_DISHES.read_text(encoding="utf-8"))["dishes"]
    return {dish["id"]: dish for dish in found}


@lru_cache(maxsize=1)
def library() -> dict[str, dict]:
    """Everything a plan can name: the dishes, and the plain foods such as fruit and nuts."""
    return {**{food["id"]: food for food in food_library()["foods"]}, **dishes()}


def allowed(food: dict, profile: dict) -> bool:
    """Safety and taste filters. Foods without numbers are never planned."""
    if not food["per_serving"] or "energy" not in food["per_serving"]:
        return False
    diet = profile.get("diet", "any")
    if diet != "any" and food["diet"] not in DIETS[diet]:
        return False
    avoid = [name for name in profile.get("allergies", []) if name in ALLERGENS]
    parts = " ".join(item["name"] for item in food["ingredients"] or [])
    if any(name in food["allergens"] or re.search(rf"\b(?:{ALLERGENS[name]})\b", parts, re.IGNORECASE) for name in avoid):
        return False
    if not _suits_conditions(food, set(profile.get("conditions", [])), parts):
        return False
    text = f"{food['name']} {' '.join(food['also'])} {parts}".casefold()
    return not any(word.strip().casefold() in text for word in profile.get("dislikes", []) if word.strip())


_SWEET = {"banana-milk", "cocoa-milk", "fruit-lassi"}
# Foods from the plain list that suit an Indian day.
_FRUITS = ("apple", "banana", "guava", "orange", "papaya", "watermelon", "pomegranate", "mango", "sapota", "jamun", "pineapple", "muskmelon", "pear", "grapes")
_NUTS = ("almonds", "walnuts", "pistachios", "roasted-peanuts", "pumpkin-seeds", "dates-almonds")
_CAFFEINE = {"black-coffee", "iced-tea", "green-tea"}


def _suits_conditions(food: dict, conditions: set[str], parts: str) -> bool:
    tags = set(food.get("tags", ()))
    if conditions & {"diabetes", "fatty_liver"} and (food["group"] in ("dessert", "dried_fruit") or food["id"] in _SWEET or tags & {"sweet", "whiterice"}):
        return False
    if "heart" in conditions and food["per_serving"].get("saturated_fat", 0) > 5:
        return False
    return not ("pregnancy" in conditions and (food["id"] in _CAFFEINE or "sprout" in parts))


def low_salt(profile: dict) -> bool:
    return True  # WHO's 5 g of salt a day applies to every adult, so recipes are planned with half


def entry(food_id: str, portion: float, profile: dict) -> dict:
    """A stored meal item. The halved salt is remembered so the numbers stay true if the profile changes."""
    return {"food_id": food_id, "portion": portion, **({"low_salt": True} if low_salt(profile) else {})}


def _time_limit(profile: dict) -> int:
    if profile.get("kitchen") == "none":
        return 10
    return profile.get("max_prep_minutes") or (30 if profile.get("kitchen") == "basic" else 240)


def needs(profile: dict) -> set[str]:
    """The goal and conditions that shape which dishes are chosen."""
    conditions = set(profile.get("conditions", []))
    goal = profile.get("goal", "healthy")
    if conditions & {"pregnancy", "breastfeeding"} and goal == "weight_loss":
        goal = "healthy"
    return {goal, *conditions}


def meal_times(profile: dict) -> dict[str, str]:
    """The meals chosen, plus the small ones this person's plan calls for."""
    wanted = needs(profile)
    extra = []
    if wanted & {"muscle", "weight_gain", "pregnancy", "breastfeeding", "diabetes"}:
        extra.append("mid_morning")
    if wanted & {"weight_gain", "pregnancy", "breastfeeding"}:
        extra.append("bedtime")
    return {**{slot: DEFAULT_TIMES[slot] for slot in extra}, **profile["meals"]}


def _suitability(food: dict, wanted: set[str]) -> float:
    """How well a dish serves this goal or condition, from its own numbers."""
    values = food["per_serving"]
    energy = max(values["energy"], 1)
    protein = values.get("protein", 0) * 4 / energy  # share of energy from protein
    fibre = values.get("fiber", 0) * 100 / energy
    sugar = values.get("sugars", 0) * 4 / energy
    density = energy / (food["serving_g"] or 150)
    fat, sodium, group = values.get("saturated_fat", 0), values.get("sodium", 0), food["group"]
    score = 0.0
    if "muscle" in wanted:
        score += 9 * protein
    if "weight_loss" in wanted:
        score += 3 * protein + 0.3 * fibre - 1.0 * density
    if "weight_gain" in wanted:
        score += energy / 150 + 0.6 * density
    if "balance" in wanted:
        score += 0.3 * fibre + 2 * protein
    if "consistency" in wanted:
        score -= (food["prep_minutes"] or 0) / 20
    if "healthy" in wanted:
        score += 2 * protein
    if "diabetes" in wanted:
        score += 0.4 * fibre - 3 * sugar + (1.5 if "millet" in food.get("tags", ()) else 0)
    if "hypertension" in wanted:
        score += (1.0 if group in ("fruit", "vegetable", "salad") else 0) - sodium / 400
    if "heart" in wanted:
        score += 0.3 * fibre - 0.4 * fat
    if "fatty_liver" in wanted:
        score += 0.2 * fibre - 3 * sugar - 0.3 * fat
    if "pregnancy" in wanted:
        score += (1.0 if group in ("dairy", "fruit") or "egg" in food["id"] else 0) + 2 * protein
    if "breastfeeding" in wanted:
        score += (1.0 if group in ("dairy", "nuts") else 0) + energy / 300
    return max(-2.5, min(2.5, score))  # a preference among good choices, never so strong that the week repeats


def _chance(*parts: object) -> float:
    return int.from_bytes(hashlib.sha256("|".join(map(str, parts)).encode()).digest()[:4], "big") / 2**32


def _regional(food: dict, profile: dict) -> float:
    chosen = [name for name in profile.get("cuisines", []) if name in REGIONS]
    regions = food.get("regions", ["all"])
    if not chosen or "all" in regions:
        return 1.0 if chosen else 0.0
    return 2.5 if any(name[0] in regions for name in chosen) else -4.0


def _rank(food: dict, profile: dict, recent: dict[str, int], seed: str, slot: str) -> float:
    score = 3.0 * _chance(seed, slot, food["id"])
    words = f"{food['name']} {' '.join(food['also'])}".casefold()
    score += 2.0 if any(word.strip().casefold() in words for word in profile.get("favourites", []) if word.strip()) else 0.0
    score += _regional(food, profile) + _suitability(food, needs(profile))
    if profile.get("exercise_time") and slot == "evening_snack" and food["per_serving"].get("protein", 0) >= 8:
        score += 0.6
    return score - 2.5 * recent.get(food["id"], 0)


def _pool(kind: str) -> list[str]:
    if kind == "fruit":
        return list(_FRUITS)
    if kind == "nuts":
        return list(_NUTS)
    return [key for key, dish in dishes().items() if dish["kind"] == kind]


_LIGHT_SNACKS = ("chaas-glass", "fruit-chaat-bowl", "plain-milk", "bhuna-chana", "makhana-cup", "vegetable-soup-cup")
_PROTEIN = ("sprout-chaat-cup", "chana-sundal", "bhuna-chana", "boiled-egg-two", "paneer-tikka-cup", "roasted-peanuts", "plain-milk", "sattu-drink")


def _pick(kinds: tuple[str, ...], slot: str, profile: dict, recent: dict, seed: str, taken: set[str], notes: set[str]) -> dict | None:
    """The best dish of these kinds (or of these named foods) that this person can eat today."""
    foods = library()
    keys = [key for kind in kinds for key in (_pool(kind) if kind not in foods else [kind])]
    pool = [foods[key] for key in dict.fromkeys(keys) if key in foods and key not in taken and allowed(foods[key], profile)]
    quick = [food for food in pool if (food["prep_minutes"] or 0) <= _time_limit(profile)]
    if pool and not quick:
        notes.add("Some meals take longer than your preparation time: nothing quicker matched your choices.")
    pool = quick or pool
    # Dishes from another region are used only when there is nothing else of this kind.
    chosen = {name[0] for name in profile.get("cuisines", []) if name in REGIONS}
    if chosen:
        pool = [food for food in pool if "all" in food.get("regions", ["all"]) or chosen & set(food["regions"])] or pool
    return max(pool, key=lambda food: _rank(food, profile, recent, seed, slot), default=None)


# What is usually eaten alongside a breakfast dish.
_WITH = {
    ("idli", "rava-idli", "plain-dosa", "ragi-dosa", "uttapam", "pesarattu", "ven-pongal", "sprouts-upma"): ("tiffin-sambar", "coconut-chutney"),
    ("appam-stew",): (),
    ("aloo-paratha", "paneer-paratha", "gobi-paratha", "mooli-paratha", "sattu-paratha", "thepla", "thalipeeth"): ("side-curd", "green-chutney"),
    ("besan-cheela", "moong-dal-cheela", "dhokla", "handvo", "egg-omelette-toast", "egg-bhurji-roti", "paneer-bhurji-toast"): ("green-chutney", "tomato-chutney-side"),
    ("poha", "rava-upma", "chirer-pulao", "vegetable-dalia-khichdi", "masala-oats-bowl"): ("side-curd", "plain-milk", "chaas-glass"),
}


def _sides(dish_id: str) -> tuple[str, ...]:
    return next((sides for group, sides in _WITH.items() if dish_id in group), ())


def _energy(items: list[dict]) -> float:
    foods = library()
    return sum(foods[item["food_id"]]["per_serving"]["energy"] * item["portion"] for item in items)


def _step(food: dict) -> float:
    """The smallest change in portion that still reads naturally: one roti, half a bowl."""
    return 1 / food["units"] if food.get("units") and food["units"] > 1 else 0.25


def _fit(food: dict, energy: float, low: float = 0.5, high: float = 2.0) -> float:
    step = _step(food)
    wanted = round(energy / food["per_serving"]["energy"] / step) * step
    return round(min(high, max(low, wanted, step)), 3)


def _largest(food: dict) -> float:
    """The most of one dish that is still a sensible plateful."""
    if food.get("kind") == "roti":
        return 2.5
    if food.get("kind") == "one":
        return 1.5
    if food.get("kind") == "bf":
        return 1.75
    if food.get("kind") == "snack":
        return 2.0
    return 2.0 if food.get("kind") in ("rice", "dal", "nv") else 1.5


def _add(items: list[dict], food: dict, portion: float, profile: dict, recent: dict, taken: set[str]) -> None:
    items.append(entry(food["id"], portion, profile))
    taken.add(food["id"])
    recent[food["id"]] = recent.get(food["id"], 0) + 1


def _nonveg_today(profile: dict, seed: str, slot: str) -> bool:
    """Egg, fish or chicken about four main meals a week for those who eat them, never every meal."""
    return profile.get("diet") in ("eggetarian", "nonvegetarian", "any") and _chance(seed, "nonveg", slot) < 0.3


def _main_meal(slot: str, budget: float, profile: dict, recent: dict, seed: str, taken: set[str], notes: set[str]) -> list[dict]:
    """A home lunch or dinner: roti or rice with dal, sabzi and a side, or a one-pot dish with curd."""
    wanted, items = needs(profile), []
    one_pot = _chance(seed, "onepot", slot) < (0.22 if slot == "lunch" else 0.28)
    main = _pick(("one",), slot, profile, recent, seed, taken, notes) if one_pot else None
    if main:
        side = _pick(("raita",), slot, profile, recent, seed, taken, notes)
        salad = _pick(("salad",), slot, profile, recent, seed, taken, notes)
        rest = sum(food["per_serving"]["energy"] for food in (side, salad) if food)
        _add(items, main, _fit(main, budget - rest, 0.75, _largest(main)), profile, recent, taken)
        for food in (side, salad):
            if food:
                _add(items, food, 1.0, profile, recent, taken)
        return items
    kinds = ("nv",) if _nonveg_today(profile, seed, slot) else ("dal",)
    protein = _pick(kinds, slot, profile, recent, seed, taken, notes) or _pick(("dal",), slot, profile, recent, seed, taken, notes)
    sabzi = _pick(("sabzi",), slot, profile, recent, seed, taken, notes)
    third = ("salad",) if slot == "dinner" or wanted & {"weight_loss"} else ("raita", "salad")
    side = _pick(third, slot, profile, recent, seed, taken, notes)
    # Roti or rice by habit of the region: the south and east lean to rice.
    chosen = set(profile.get("cuisines", []))
    rice_share = 0.75 if chosen & {"south", "east"} and not chosen & {"north", "west"} else 0.2 if chosen & {"north", "west"} and not chosen & {"south", "east"} else 0.45
    if wanted & {"diabetes", "fatty_liver"}:
        rice_share = 0.15
    staple_kinds = ("rice", "roti") if _chance(seed, "staple", slot) < rice_share else ("roti", "rice")
    staple = _pick(staple_kinds[:1], slot, profile, recent, seed, taken, notes) or _pick(staple_kinds[1:], slot, profile, recent, seed, taken, notes)
    for food in (protein, sabzi, side):
        if food:
            portion = 1.5 if food is protein and wanted & {"muscle", "weight_gain", "pregnancy"} else 1.0
            _add(items, food, portion, profile, recent, taken)
    if staple:
        cap = 1.5 if wanted & {"weight_loss", "diabetes"} else _largest(staple)
        items.insert(0, entry(staple["id"], _fit(staple, budget - _energy(items), 0.5, cap), profile))
        taken.add(staple["id"])
        # The everyday roti and rice may repeat; only a light penalty keeps them rotating.
        recent[staple["id"]] = recent.get(staple["id"], 0) + 0.4
    return items


def _meal(slot: str, budget: float, profile: dict, recent: dict, seed: str, taken: set[str], notes: set[str]) -> list[dict]:
    wanted, items = needs(profile), []
    if slot in ("lunch", "dinner"):
        return _main_meal(slot, budget, profile, recent, seed, taken, notes)
    if slot == "breakfast":
        dish = _pick(("bf",), slot, profile, recent, seed, taken, notes)
        if not dish:
            return items
        _add(items, dish, _fit(dish, budget * 0.8, 0.5, 1.75), profile, recent, taken)
        sides = _sides(dish["id"])
        side = _pick(sides, slot, profile, recent, seed, taken, notes) if sides else None
        if side:
            _add(items, side, 1.0, profile, recent, taken)
        if "weight_loss" not in wanted and budget - _energy(items) > 70:
            fruit = _pick(("fruit",), slot, profile, recent, seed, taken, notes)
            if fruit:
                _add(items, fruit, 1.0 if budget - _energy(items) > 120 else 0.5, profile, recent, taken)
        return items
    kinds = {"early_morning": ("nuts",), "mid_morning": ("fruit", "chaas-glass"), "evening_snack": ("snack",), "bedtime": ("haldi-milk", "plain-milk")}[slot]
    if slot == "evening_snack" and "muscle" in wanted:
        kinds = _PROTEIN
    food = _pick(kinds, slot, profile, recent, seed, taken, notes)
    if food:
        _add(items, food, _fit(food, budget, 0.5, 2.0 if wanted & {"weight_gain", "muscle"} else 1.5), profile, recent, taken)
    return items


def build_day(profile: dict, target: dict, seed: str, recent: dict[str, int]) -> tuple[list[dict], list[str]]:
    """Meals for one day. ``recent`` counts how often each food was used lately and is updated.

    Several days are drawn if need be, and the first within the salt limit is kept.
    """
    best = None
    for attempt in range(12):
        used = dict(recent)
        meals, notes = _draw_day(profile, target, f"{seed}:{attempt}" if attempt else seed, used)
        values = totals([describe(item) for meal in meals for item in meal["items"]])["values"]
        miss = max(values["sodium"] - 2000, 0) / 100 + abs(values["energy"] - target["energy_kcal"]) / 50
        if best is None or miss < best[0]:
            best = (miss, meals, notes, used, values["sodium"])
        if values["sodium"] <= 2000 and abs(values["energy"] - target["energy_kcal"]) <= 0.1 * target["energy_kcal"]:
            break
    _, meals, notes, used, sodium = best
    recent.update(used)
    if sodium > 2000:
        notes = [*notes, "Some days go over 2000 mg sodium with your food choices. Use less salt than the recipe."]
    return meals, notes


def _draw_day(profile: dict, target: dict, seed: str, recent: dict[str, int]) -> tuple[list[dict], list[str]]:
    times = meal_times(profile)
    slots = [slot for slot in SLOTS if slot in times]
    total_share = sum(_SHARE[slot] for slot in slots) or 1
    notes: set[str] = set()
    taken: set[str] = set()
    meals = []
    for slot in slots:
        items = _meal(slot, target["energy_kcal"] * _SHARE[slot] / total_share, profile, recent, seed, taken, notes)
        if items:
            meals.append({"slot": slot, "time": times[slot], "items": items})
        else:
            notes.add(f"Nothing in our food list fits your choices for {SLOT_NAMES[slot].lower()}.")
    foods = library()
    protein = sum(foods[item["food_id"]]["per_serving"].get("protein", 0) * item["portion"] for meal in meals for item in meal["items"])
    for meal in sorted(meals, key=lambda entry_: entry_["slot"] not in ("evening_snack", "mid_morning")):
        if protein >= 0.9 * target["protein_g"]:
            break
        extra = _pick(_PROTEIN, meal["slot"], profile, recent, seed + "protein", taken, notes)
        if extra:
            _add(meal["items"], extra, 1.0, profile, recent, taken)
            protein += extra["per_serving"].get("protein", 0)
    _fill_energy(meals, profile, target, recent, seed, taken, notes)
    return meals, sorted(notes)


def _fill_energy(meals: list[dict], profile: dict, target: dict, recent: dict, seed: str, taken: set[str], notes: set[str]) -> None:
    """A day must not fall far short, above all in pregnancy: grow roti, rice and dishes a little, then add snacks."""
    goal, foods = target["energy_kcal"], library()
    items = [item for meal in meals for item in meal["items"]]
    growable = [item for item in items if foods[item["food_id"]]["group"] in ("staple", "meal", "protein")]
    for _ in range(40):
        short = goal * 0.95 - _energy(items)
        smaller = [item for item in growable if item["portion"] < _largest(foods[item["food_id"]])]
        if short <= 0 or not smaller:
            break
        item = min(smaller, key=lambda entry_: entry_["portion"])
        item["portion"] = round(min(_largest(foods[item["food_id"]]), item["portion"] + _step(foods[item["food_id"]])), 3)
    for round_number in range(3):
        for meal in sorted(meals, key=lambda entry_: entry_["slot"] in ("lunch", "dinner")):
            if _energy(items) >= goal * 0.92:
                return
            extra = _pick(("fruit", "nuts", *_LIGHT_SNACKS), meal["slot"], profile, recent, f"{seed}fill{round_number}", taken, notes)
            if extra:
                _add(meal["items"], extra, 1.0, profile, recent, taken)
                items.append(meal["items"][-1])


def measure(food: dict, portion: float) -> str | None:
    """The portion in household terms, such as "2 rotis" or "1½ katori"."""
    if not food.get("unit"):
        return None
    count = round(food["units"] * portion * 4) / 4
    whole, rest = int(count), count - int(count)
    text = f"{whole or ''}{ {0.25: '¼', 0.5: '½', 0.75: '¾'}.get(rest, '') }" or "¼"
    plural = {"roti": "rotis", "dosa": "dosas", "idli": "idlis", "paratha": "parathas", "chilla": "chillas", "bhakri": "bhakris", "uttapam": "uttapams",
              "appam": "appams", "ruti": "rutis", "thepla": "theplas", "piece": "pieces", "slice": "slices", "egg": "eggs", "spoon": "spoons",
              "ladoo": "ladoos", "tikki": "tikkis", "bowl": "bowls", "plate": "plates", "glass": "glasses", "cob": "cobs", "handful": "handfuls"}
    unit = food["unit"]
    return f"{text} {plural.get(unit, unit) if count > 1 else unit}"


def describe(item: dict) -> dict[str, object]:
    """A stored item with its numbers scaled to the portion."""
    food = library().get(item["food_id"])
    if not food:
        return {"food_id": item["food_id"], "portion": item["portion"], "name": "No longer in our food list", "nutrients": {}, "ingredients": []}
    portion = item["portion"]
    credit = food_library()["credits"].get(food["id"])
    ingredients = [{"name": part["name"], "grams": round(part["grams"] * portion, 1)} for part in food["ingredients"] or []]
    nutrients = {key: round(food["per_serving"][key] * portion, 1) for key in _NUMBERS if key in (food["per_serving"] or {})}
    method = food["method"]
    salt = next((part for part in ingredients if part["name"] == "salt"), None)
    if item.get("low_salt") and salt:
        salt["grams"] = round(salt["grams"] / 2, 1)
        if "sodium" in nutrients:
            nutrients["sodium"] = round(max(nutrients["sodium"] - salt["grams"] * 388, 0), 1)
        method = f"{method or ''} Use half the usual salt.".strip()
    return {
        "food_id": food["id"], "portion": portion, "name": food["name"], "group": food["group"],
        "measure": measure(food, portion), "has_page": "kind" not in food, "notes": food.get("notes", []),
        "serving_g": round(food["serving_g"] * portion) if food["serving_g"] else None,
        "ingredients": ingredients,
        "nutrients": nutrients,
        "prep_minutes": food["prep_minutes"], "method": method,
        "allergens": allergen_text(food["allergens"], packaged=False),
        "image": f"/assets/foods/{food['id']}.jpg" if credit else None, "image_credit": credit,
    }


def totals(described: list[dict]) -> dict[str, object]:
    """Sums of what is known. A nutrient missing from any food is listed as partial, never counted as zero."""
    values = {key: round(sum(item["nutrients"].get(key, 0) for item in described)) for key in _NUMBERS}
    partial = sorted(key for key in _NUMBERS if any(key not in item["nutrients"] for item in described))
    return {"values": values, "partial": partial}


def alternatives(profile: dict, slot: str, item: dict, seed: str, *, have: str = "", skip: tuple[str, ...] = (), limit: int = 4) -> list[dict]:
    """Other foods that can take this item's place, portioned to about the same energy."""
    foods = library()
    current = foods.get(item["food_id"])
    if not current:
        return []
    kind = current.get("kind")
    if kind in ("roti", "rice"):
        fits = lambda food: food.get("kind") in ("roti", "rice")  # noqa: E731
    elif kind in ("dal", "nv"):
        fits = lambda food: food.get("kind") in ("dal", "nv")  # noqa: E731
    elif kind:
        fits = lambda food: food.get("kind") == kind  # noqa: E731
    else:
        fits = lambda food: food["group"] == current["group"] or food.get("kind") == "snack"  # noqa: E731
    energy = current["per_serving"]["energy"] * item["portion"]
    owned = [word.strip().casefold() for word in have.split(",") if word.strip()]

    def score(food: dict) -> float:
        parts = " ".join(part["name"] for part in food["ingredients"] or [])
        gap = abs(food["per_serving"]["energy"] * _fit(food, energy) - energy) / max(energy, 1)
        return _rank(food, profile, {}, seed + "swap", slot) + 3.0 * sum(word in parts for word in owned) - 2.0 * gap

    pool = [food for food in foods.values() if food["id"] not in {current["id"], *skip} and allowed(food, profile) and fits(food)]
    pool.sort(key=score, reverse=True)
    return [describe(entry(food["id"], _fit(food, energy), profile)) for food in pool[:limit]]
