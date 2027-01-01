"""Run "Better food choices" over the whole bundled catalogue and check every card shown.

Exits with status 1 if any card breaks a rule.
    python scripts/evaluate_swaps.py [--examples]
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))
sys.stdout.reconfigure(encoding="utf-8")

from parakh_api.bundled_catalogue import load_bundled_catalogue  # noqa: E402
from parakh_api.swaps import classify, find_swaps  # noqa: E402

BUCKETS = ("better", "options", "homemade")


def problems(product, bucket: str, card: dict) -> list[str]:
    """Rules every shown card must satisfy, checked independently of how it was built."""
    found = []
    rows = {row["nutrient"]: row for row in card["comparisons"]}
    if any(row["verdict"] in ("better", "worse") and (row["selected"] is None or row["alternative"] is None) for row in rows.values()):
        found.append("missing value compared")
    if card["badge"] != "idea" and not card["advantages"]:
        found.append("no advantage")
    if card["badge"] == "idea" and rows:
        found.append("idea with numbers")
    if bucket == "better" and any(rows.get(name, {}).get("verdict") == "worse" for name in ("sodium", "sugars", "saturated_fat")):
        found.append("better fit with a trade-off in a limit nutrient")
    if "free" in card["allergens"].casefold().replace("fat-free", ""):
        found.append("allergen wording")
    if not card["verification"] or (rows and not card["source"]):
        found.append("unsourced comparison")
    if card["kind"] == "product":
        other = card["product"]
        if (other.barcode or "") == product.barcode:
            found.append("the product itself")
        if (other.brand or "").casefold() == (product.brand or "x").casefold():
            found.append("same brand")
        if card["category"] == classify(product)[0] and classify(product)[1] not in ("paneer", "cheese", "milk", "curd", "bread", "nuts", "tofu", "ketchup", "mayonnaise", "jam", "pickle", "peanut_butter"):
            found.append("another of the same food")
    return found


def show(product, result: dict) -> None:
    print(f"\n## {product.name} ({product.barcode}) - {result['role']}: {result['status']}; concerns: "
          + ", ".join(f"{item['level']} {item['label']}" for item in result["concerns"]))
    for bucket in BUCKETS:
        for card in result[bucket]:
            print(f"  {bucket}: {card['name']} | + {', '.join(card['advantages']) or '-'} | - {', '.join(card['tradeoffs']) or '-'}")


def main() -> int:
    catalogue = load_bundled_catalogue()
    statuses, pairs, shown, violations = Counter(), Counter(), Counter(), Counter()
    roles: dict[str, Counter] = {}
    for product in catalogue.products:
        result = find_swaps(catalogue, product, stats=pairs)
        statuses[result["status"]] += 1
        if result["role"]:
            count = roles.setdefault(result["role"], Counter())
            count["products"] += 1
            for bucket in BUCKETS:
                count[bucket] += bool(result[bucket])
        for bucket in BUCKETS:
            for card in result[bucket]:
                shown[bucket] += 1
                violations.update(problems(product, bucket, card))

    print(f"Products: {len(catalogue.products)}")
    for status, count in statuses.most_common():
        print(f"  {status}: {count}")
    print(f"Packaged candidate pairs: {dict(pairs)}")
    print(f"Cards shown: {dict(shown)}")
    print("By role: products | with better fit | with options | with homemade")
    for name, count in sorted(roles.items(), key=lambda entry: -entry[1]["products"]):
        print(f"  {name}: {count['products']} | {count['better']} | {count['options']} | {count['homemade']}")
    print(f"Rule violations: {dict(violations) or 'none'}")

    if "--examples" in sys.argv:
        for code in ("8901058017793", "8901491100519", "8901063139329", "8901764042911", "8902979050883", "8901262200028"):
            show(next(item for item in catalogue.products if item.barcode == code), find_swaps(catalogue, next(item for item in catalogue.products if item.barcode == code)))
    return 1 if violations else 0


if __name__ == "__main__":
    raise SystemExit(main())
