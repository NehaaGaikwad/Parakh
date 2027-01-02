"""Who may be given a generated plan.

Conditions with general dietary guidance from public-health bodies are planned for. Those where a generic diet
can do serious harm (the right one depends on blood results or supervised care) are not.
"""

from __future__ import annotations

PLANNED = {
    "diabetes": "diabetes", "hypertension": "high blood pressure", "heart": "high cholesterol or heart disease",
    "fatty_liver": "fatty liver", "pregnancy": "pregnancy", "breastfeeding": "breastfeeding",
}
NOT_PLANNED = {
    "kidney": "kidney disease", "liver": "cirrhosis or other liver disease", "eating_disorder": "an eating disorder",
    "gut": "a serious digestive condition", "other": "another medical condition",
}
CONDITIONS = {**PLANNED, **NOT_PLANNED}


def bmi(height_cm: float, weight_kg: float) -> float:
    return round(weight_kg / (height_cm / 100) ** 2, 1)


def screen(profile: dict) -> dict[str, object]:
    """``allowed`` False means no meals are generated; ``notes`` are shown with any plan."""
    reasons, notes = [], []
    declared = profile.get("conditions", [])
    if profile["age"] < 18:
        reasons.append("Adult requirements do not apply under 18, so Parakh does not build a plan.")
    unplanned = [NOT_PLANNED[name] for name in declared if name in NOT_PLANNED]
    if unplanned:
        reasons.append(f"Parakh does not build a diet for {', '.join(unplanned)}: a general diet can be harmful there, because the right one depends on your own test results and treatment.")
    index = bmi(profile["height_cm"], profile["weight_kg"])
    expecting = "pregnancy" in declared or "breastfeeding" in declared
    if profile["goal"] == "weight_loss" and index < 18.5 and not expecting:
        reasons.append("Your weight is already below the healthy range, so Parakh will not plan weight loss.")
    elif index < 18.5 and not expecting:
        notes.append("Your weight is below the healthy range.")
    if expecting and profile["goal"] == "weight_loss":
        notes.append("Weight loss is not planned during pregnancy or breastfeeding.")
    if "diabetes" in declared:
        notes.append("If you use insulin or sugar-lowering medicine, changing what you eat can cause low blood sugar, so check your levels.")
    if profile["age"] >= 60:
        notes.append("The reference figures are for adults in general.")
    return {"allowed": not reasons, "reasons": reasons, "notes": notes, "bmi": index}
