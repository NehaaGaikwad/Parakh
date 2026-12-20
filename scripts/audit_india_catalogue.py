"""Read-only integrity audit for the bundled India catalogue.

Writes JSON and Markdown reports; it never alters seed records.
"""
from __future__ import annotations
import json
from collections import Counter
from pathlib import Path
from datetime import datetime, UTC

ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "data" / "seeds" / "openfoodfacts-india.json"
REPORT = ROOT / "docs" / "research" / "catalogue-audit.json"
SUMMARY = ROOT / "docs" / "research" / "catalogue-audit.md"

def valid_gtin(value: object) -> bool:
    if not isinstance(value, str) or not value.isdigit() or len(value) not in {8, 12, 13, 14}: return False
    digits = [int(x) for x in value]
    total = sum(digit * (3 if index % 2 == 0 else 1) for index, digit in enumerate(reversed(digits[:-1])))
    return (10 - total % 10) % 10 == digits[-1]

def classify_barcode(value: object) -> str:
    if value is None or value == "": return "missing_identifier"
    if not isinstance(value, str) or not value.isdigit(): return "non_gtin_internal_identifier"
    if len(value) not in {8, 12, 13, 14}: return "invalid_length"
    if not valid_gtin(value): return "invalid_check_digit"
    return f"valid_gtin_{len(value)}"

def nutrition_review_status(field: str, value: object) -> str:
    """Classify source observations without converting or correcting them.

    The seed does not consistently carry units/bases, so an extreme value is a
    review signal, not proof that the value is wrong.
    """
    if value is None:
        return "missing"
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "structurally_invalid"
    if value < 0 or value > 100000:
        return "suspected_anomaly"
    if field not in {"energyKcal100g", "novaGroup"} and value > 1000:
        return "suspected_anomaly"
    return "valid"

def main() -> None:
    rows = json.loads(SEED.read_text(encoding="utf-8"))["products"]
    duplicate = Counter(str(row.get("barcode", "")) for row in rows)
    issues: list[dict[str, object]] = []
    barcode_classes: Counter[str] = Counter()
    nutrition_count = image_count = ingredient_count = allergen_count = 0
    nutrition_statuses: Counter[str] = Counter()
    for row in rows:
        barcode = row.get("barcode")
        barcode_class = classify_barcode(barcode)
        barcode_classes[barcode_class] += 1
        if not barcode_class.startswith("valid_"): issues.append({"barcode": barcode, "reason": barcode_class})
        if duplicate[str(barcode)] > 1: issues.append({"barcode": barcode, "reason": "duplicate_barcode"})
        if row.get("image_url"): image_count += 1
        if row.get("ingredients"): ingredient_count += 1
        if row.get("allergens"): allergen_count += 1
        nutrition = row.get("nutrition")
        if isinstance(nutrition, dict):
            nutrition_count += 1
            for field, value in nutrition.items():
                status = nutrition_review_status(field, value)
                nutrition_statuses[status] += 1
                if status in {"structurally_invalid", "suspected_anomaly"}:
                    issues.append({"barcode": barcode, "field": field, "value": value, "review_status": status, "reason": "requires_human_verification"})
    payload = {"generated_at": datetime.now(UTC).isoformat(), "seed": str(SEED.relative_to(ROOT)), "metrics": {"total_products": len(rows), "valid_barcodes": sum(valid_gtin(row.get("barcode")) for row in rows), "invalid_barcodes": sum(not valid_gtin(row.get("barcode")) for row in rows), "barcode_classification": dict(sorted(barcode_classes.items())), "duplicate_barcodes": sum(1 for count in duplicate.values() if count > 1), "products_with_verified_images": image_count, "products_without_images": len(rows) - image_count, "products_with_nutrition": nutrition_count, "products_with_ingredients": ingredient_count, "products_with_allergens": allergen_count, "nutrition_review_statuses": dict(sorted(nutrition_statuses.items())), "observations_requiring_human_verification": len([x for x in issues if x["reason"] == "requires_human_verification"])}, "issues": issues}
    REPORT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    SUMMARY.write_text("# Bundled India catalogue audit\n\n" + "\n".join(f"- **{key.replace('_', ' ')}:** {value}" for key, value in payload["metrics"].items()) + "\n\nThis is a non-destructive audit. Records listed in the JSON report require source review; values are not silently changed.\n", encoding="utf-8")
    print(json.dumps(payload["metrics"], indent=2))
if __name__ == "__main__": main()
