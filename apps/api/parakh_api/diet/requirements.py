"""Daily targets, computed from published reference figures. No model is involved."""

from __future__ import annotations

from .evidence import CARE, ENERGY, GOAL_PROTEIN_G_PER_KG, HEALTHY_BMI_TOP, LACTATION_EXTRA, PLATE_2000, PREGNANCY_EXTRA, PROTEIN_G_PER_KG
from .safety import bmi

_ADJUST = {"weight_loss": -250, "weight_gain": 300, "muscle": 200}
_FLOOR = {"female": 1200, "male": 1500, "unspecified": 1350}


def targets(profile: dict) -> dict[str, object]:
    height, weight, sex = profile["height_cm"], profile["weight_kg"], profile["sex"]
    conditions = [name for name in profile.get("conditions", []) if name in CARE]
    extra_energy, extra_protein = 0, 0.0
    goal = profile["goal"]
    if "pregnancy" in conditions or "breastfeeding" in conditions:
        # The weight asked for is the one before pregnancy, and nothing is cut.
        sex, goal = "female", "healthy" if goal == "weight_loss" else goal
        if "pregnancy" in conditions:
            extra_energy, extra_protein = PREGNANCY_EXTRA[profile.get("trimester") or 1]
        else:
            months = profile.get("baby_months") or 0
            extra_energy, extra_protein = LACTATION_EXTRA["0-6"] if months <= 6 else LACTATION_EXTRA["7-12"] if months <= 12 else (0, 0)
    # Above the healthy range, energy is worked out for a healthy weight at this height, not the actual one.
    healthy = HEALTHY_BMI_TOP * (height / 100) ** 2
    # Extra body fat burns little, so only a quarter of the weight above the healthy range is counted.
    planning_weight = weight if goal in ("weight_gain", "muscle") or extra_energy or weight <= healthy else healthy + 0.25 * (weight - healthy)
    per_kg = [ENERGY[name][profile["activity"]][0] / ENERGY[name][profile["activity"]][1]
              for name in (("female", "male") if sex == "unspecified" else (sex,))]
    energy = planning_weight * sum(per_kg) / len(per_kg) + _ADJUST.get(goal, 0)
    energy = int(round((max(energy, _FLOOR[sex]) + extra_energy) / 10) * 10)
    protein_per_kg = GOAL_PROTEIN_G_PER_KG.get(goal, PROTEIN_G_PER_KG)
    sugar_share = 0.05 if {"diabetes", "fatty_liver"} & set(conditions) else 0.10
    return {
        "energy_kcal": energy,
        "protein_g": round(planning_weight * protein_per_kg + extra_protein),
        "fiber_g": 25,
        "limits": {"sodium_mg": 2000, "free_sugars_g": round(energy * sugar_share / 4), "saturated_fat_g": round(energy * 0.10 / 9), "fat_g": round(energy * 0.30 / 9)},
        "food_groups": {name: round(grams * energy / 2000 / 5) * 5 for name, grams in PLATE_2000.items()},
        "bmi": bmi(height, weight),
        "care": [{"condition": name, "source": CARE[name][0], "points": CARE[name][1]} for name in conditions],
        "basis": [
            f"Energy: ICMR-NIN 2020 kcal per kg for {profile['activity']} activity, applied to {round(planning_weight)} kg.",
            f"Protein: {protein_per_kg:g} g per kg ({'sports nutrition position statement, 2016' if goal in GOAL_PROTEIN_G_PER_KG else 'ICMR-NIN 2020'}).",
            "Limits and fibre: World Health Organization.",
            *([f"Added for {'pregnancy' if 'pregnancy' in conditions else 'breastfeeding'}: {extra_energy} kcal and {extra_protein:g} g protein (ICMR-NIN 2020)."] if extra_energy else []),
        ],
        "sources": sorted({"nin_rda_2020", "who_healthy_diet", "nin_plate", *(["acsm_2016"] if goal in GOAL_PROTEIN_G_PER_KG else []), *(CARE[name][0] for name in conditions)}),
    }
