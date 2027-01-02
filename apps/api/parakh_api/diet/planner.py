"""Builds meals from the food library to fit a person's targets, tastes and routine."""

from __future__ import annotations

import hashlib
import re

from ..swaps import ALLERGENS, DIETS, allergen_text, food_library

SLOTS = ("early_morning", "breakfast", "mid_morning", "lunch", "evening_snack", "dinner", "bedtime")
SLOT_NAMES = {"early_morning": "Early morning", "breakfast": "Breakfast", "mid_morning": "Mid-morning snack", "lunch": "Lunch",
              "evening_snack": "Evening snack", "dinner": "Dinner", "bedtime": "Bedtime"}
DEFAULT_TIMES = {"early_morning": "07:00", "breakfast": "08:30", "mid_morning": "11:00", "lunch": "13:30", "evening_snack": "17:00", "dinner": "20:30", "bedtime": "22:00"}
_SHARE = {"early_morning": 0.05, "breakfast": 0.25, "mid_morning": 0.10, "lunch": 0.30, "evening_snack": 0.10, "dinner": 0.25, "bedtime": 0.05}
_SOUTH = {"idli-sambar", "dosa-sambar", "vegetable-upma", "sundal", "curd-rice"}
_NORTH = {"dal-roti", "roti-sabzi", "chana-roti", "rajma-rice", "besan-chilla", "moong-khichdi", "egg-curry-roti"}
# Fine at lunch or dinner, but not what people here eat for breakfast.
_NOT_BREAKFAST = {"dal-roti", "dal-brown-rice", "rajma-rice", "chana-roti", "curd-rice", "veg-pulao", "egg-curry-roti", "chicken-curry-rice", "moong-khichdi"}
_NUMBERS = ("energy", "protein", "carbohydrates", "fat", "saturated_fat", "fiber", "sugars", "sodium")


def library() -> dict[str, dict]:
    return {food["id"]: food for food in food_library()["foods"]}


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
_CAFFEINE = {"black-coffee", "iced-tea", "green-tea"}


def _suits_conditions(food: dict, conditions: set[str], parts: str) -> bool:
    if conditions & {"diabetes", "fatty_liver"} and (food["group"] in ("dessert", "dried_fruit") or food["id"] in _SWEET):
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
        return 5
    return profile.get("max_prep_minutes") or (15 if profile.get("kitchen") == "basic" else 240)


def _is_main(food: dict, slot: str) -> bool:
    return food["group"] in ("meal", "protein") and "meal" in food["traits"] and slot in food["traits"] and not (slot == "breakfast" and food["id"] in _NOT_BREAKFAST)


def _role_filter(role: str, food: dict) -> bool:
    group, traits = food["group"], set(food["traits"])
    if role == "milk":
        return food["id"] in _MILK
    if role in ("breakfast", "lunch", "dinner"):
        return _is_main(food, role)
    if role == "fruit":
        return group == "fruit"
    if role == "salad":
        return group in ("salad", "vegetable") and "filling" not in traits
    if role == "curd":
        return group == "dairy"
    if role == "light":
        return group in ("fruit", "nuts", "dried_fruit") or food["id"] in ("chaas", "low-fat-milk", "soy-milk")
    if role == "snack":
        return group in ("legume_snack", "grain_snack", "salad", "nuts", "fruit", "dried_fruit") or food["id"] == "sundal"
    if role == "protein":
        return food["id"] in ("roasted-peanuts", "moong-bowl", "hung-curd", "tofu", "sprouts-chaat", "sundal", "egg-vegetables", "soy-milk", "low-fat-milk", "edamame")
    return False


_MILK = ("low-fat-milk", "soy-milk", "banana-milk", "chaas")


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


def _roles(slot: str, wanted: set[str]) -> list[str]:
    roles = {"early_morning": ["light"], "breakfast": ["breakfast", "fruit"], "mid_morning": ["light"], "lunch": ["lunch", "salad", "curd"],
             "evening_snack": ["snack"], "dinner": ["dinner", "salad"], "bedtime": ["light"]}[slot]
    if "muscle" in wanted and slot in ("breakfast", "lunch", "dinner", "evening_snack"):
        roles = {"breakfast": ["breakfast", "protein"], "lunch": ["lunch", "protein", "curd"], "dinner": ["dinner", "protein"], "evening_snack": ["protein"]}[slot]
    elif wanted & {"pregnancy", "breastfeeding"} and slot in ("mid_morning", "bedtime"):
        roles = ["fruit"] if slot == "mid_morning" else ["milk"]
    elif "weight_gain" in wanted and slot in ("breakfast", "evening_snack"):
        roles = [roles[0], "light"]
    elif "weight_loss" in wanted and slot == "breakfast":
        roles = ["breakfast"]
    return roles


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
        score += 3 * protein + 0.6 * fibre - 2.0 * density
    if "weight_gain" in wanted:
        score += energy / 120 + 1.2 * density
    if "balance" in wanted:
        score += 0.5 * fibre + 2 * protein
    if "consistency" in wanted:
        score -= (food["prep_minutes"] or 0) / 10
    if "healthy" in wanted and len(wanted) == 1:
        score += 3 * protein
    if "diabetes" in wanted:
        score += 0.9 * fibre - 5 * sugar
    if "hypertension" in wanted:
        score += (1.5 if group in ("fruit", "vegetable", "salad") else 0) - sodium / 150
    if "heart" in wanted:
        score += 0.7 * fibre - 0.6 * fat
    if "fatty_liver" in wanted:
        score += 0.4 * fibre - 5 * sugar - 0.4 * fat
    if "pregnancy" in wanted:
        score += (1.5 if group in ("dairy", "fruit") or "egg" in food["id"] else 0) + 3 * protein
    if "breastfeeding" in wanted:
        score += (1.5 if group in ("dairy", "nuts", "drink") else 0) + energy / 200
    return score


def _chance(*parts: object) -> float:
    return int.from_bytes(hashlib.sha256("|".join(map(str, parts)).encode()).digest()[:4], "big") / 2**32


def _rank(food: dict, profile: dict, recent: dict[str, int], seed: str, slot: str) -> float:
    score = 1.5 * _chance(seed, slot, food["id"])
    words = f"{food['name']} {' '.join(food['also'])}".casefold()
    score += 1.0 if any(word.strip().casefold() in words for word in profile.get("favourites", []) if word.strip()) else 0.0
    cuisines = profile.get("cuisines", [])
    score += 0.6 if ("south" in cuisines and food["id"] in _SOUTH) or ("north" in cuisines and food["id"] in _NORTH) else 0.0
    values = food["per_serving"]
    score += _suitability(food, needs(profile))
    if profile.get("exercise_time") and slot == "evening_snack" and "postworkout" in food["traits"]:
        score += 0.4
    return score - 1.8 * recent.get(food["id"], 0)


def _quarter(value: float) -> float:
    return min(2.0, max(0.5, round(value * 4) / 4))


def _pick(role: str, slot: str, profile: dict, recent: dict, seed: str, taken: set[str], notes: set[str]) -> dict | None:
    pool = [food for food in library().values() if _role_filter(role, food) and allowed(food, profile) and food["id"] not in taken]
    quick = [food for food in pool if (food["prep_minutes"] or 0) <= _time_limit(profile)]
    if pool and not quick:
        notes.add("Some meals take longer than your preparation time: nothing quicker matched your choices.")
    pool = quick or pool
    return max(pool, key=lambda food: _rank(food, profile, recent, seed, slot), default=None)


def _energy(items: list[dict]) -> float:
    foods = library()
    return sum(foods[item["food_id"]]["per_serving"]["energy"] * item["portion"] for item in items)


def build_day(profile: dict, target: dict, seed: str, recent: dict[str, int]) -> tuple[list[dict], list[str]]:
    """Meals for one day. ``recent`` counts how often each food was used lately and is updated.

    Several days are drawn if need be, and the first within the salt limit is kept.
    """
    best = None
    for attempt in range(40):
        used = dict(recent)
        meals, notes = _draw_day(profile, target, f"{seed}:{attempt}" if attempt else seed, used)
        sodium = totals([describe(item) for meal in meals for item in meal["items"]])["values"]["sodium"]
        if best is None or sodium < best[0]:
            best = (sodium, meals, notes, used)
        if sodium <= 2000:
            break
    sodium, meals, notes, used = best
    recent.update(used)
    if sodium > 2000:
        notes = [*notes, "Some days go over 2000 mg sodium with your food choices. Use less salt than the recipe."]
    return meals, notes


def _draw_day(profile: dict, target: dict, seed: str, recent: dict[str, int]) -> tuple[list[dict], list[str]]:
    times, wanted = meal_times(profile), needs(profile)
    slots = [slot for slot in SLOTS if slot in times]
    total_share = sum(_SHARE[slot] for slot in slots) or 1
    notes: set[str] = set()
    taken: set[str] = set()
    meals = []
    for slot in slots:
        budget = target["energy_kcal"] * _SHARE[slot] / total_share
        items: list[dict] = []
        for position, role in enumerate(_roles(slot, wanted)):
            food = _pick(role, slot, profile, recent, seed, taken, notes)
            if not food:
                if position == 0:
                    notes.add(f"Nothing in our food list fits your choices for {SLOT_NAMES[slot].lower()}.")
                    break
                continue
            energy = food["per_serving"]["energy"]
            if position == 0:
                portion = _quarter(budget * (0.75 if len(_roles(slot, wanted)) > 1 else 1.0) / energy)
            else:
                spare = budget - _energy(items)
                if spare < energy * 0.4 and role != "salad":
                    continue
                portion = _quarter(spare / energy) if role != "salad" else 1.0
                portion = min(portion, 1.0)
            items.append(entry(food["id"], portion, profile))
            taken.add(food["id"])
            recent[food["id"]] = recent.get(food["id"], 0) + 1
        if items:
            meals.append({"slot": slot, "time": times[slot], "items": items})
    foods = library()
    protein = sum(foods[item["food_id"]]["per_serving"].get("protein", 0) * item["portion"] for meal in meals for item in meal["items"])
    for meal in sorted(meals, key=lambda entry: entry["slot"] not in ("evening_snack", "mid_morning")):
        if protein >= 0.9 * target["protein_g"]:
            break
        extra = _pick("protein", meal["slot"], profile, recent, seed + "protein", taken, notes)
        if extra:
            meal["items"].append(entry(extra["id"], 1.0, profile))
            taken.add(extra["id"])
            protein += extra["per_serving"].get("protein", 0)
    _fill_energy(meals, profile, target, recent, seed, taken, notes)
    return meals, sorted(notes)


def _fill_energy(meals: list[dict], profile: dict, target: dict, recent: dict, seed: str, taken: set[str], notes: set[str]) -> None:
    """A day must not fall far short, above all in pregnancy: grow portions a little, then add light foods."""
    goal = target["energy_kcal"]
    items = [item for meal in meals for item in meal["items"]]
    for _ in range(40):
        short = goal * 0.95 - _energy(items)
        smaller = [item for item in items if item["portion"] < 1.5]
        if short <= 0 or not smaller:
            break
        min(smaller, key=lambda item: item["portion"])["portion"] += 0.25
    for round_number in range(3):
        for meal in sorted(meals, key=lambda entry_: entry_["slot"] in ("lunch", "dinner")):
            if _energy(items) >= goal * 0.92:
                return
            extra = _pick("light", meal["slot"], profile, recent, f"{seed}fill{round_number}", taken, notes)
            if extra:
                added = entry(extra["id"], 1.0, profile)
                meal["items"].append(added)
                items.append(added)
                taken.add(extra["id"])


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
    if _is_main(current, slot):
        fits = lambda food: _is_main(food, slot)  # noqa: E731
    else:
        role = {"fruit": "snack", "salad": "salad", "vegetable": "salad", "dairy": "curd", "drink": "light"}.get(current["group"], "snack")
        fits = lambda food: _role_filter(role, food) or food["group"] == current["group"]  # noqa: E731
    energy = current["per_serving"]["energy"] * item["portion"]
    owned = [word.strip().casefold() for word in have.split(",") if word.strip()]

    def score(food: dict) -> float:
        parts = " ".join(part["name"] for part in food["ingredients"] or [])
        gap = abs(food["per_serving"]["energy"] * _quarter(energy / food["per_serving"]["energy"]) - energy) / max(energy, 1)
        return _rank(food, profile, {}, seed + "swap", slot) + 2.0 * sum(word in parts for word in owned) - 2.0 * gap

    pool = [food for food in foods.values() if food["id"] not in {current["id"], *skip} and allowed(food, profile) and fits(food)]
    pool.sort(key=score, reverse=True)
    return [describe(entry(food["id"], _quarter(energy / food["per_serving"]["energy"]), profile)) for food in pool[:limit]]
