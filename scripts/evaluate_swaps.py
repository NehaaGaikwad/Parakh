"""Run "Better food choices" over the whole bundled catalogue and check every card shown.

Also reports how often the same suggestion repeats. Exits with status 1 if any card breaks a rule.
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

def cards(result: dict) -> list[dict]:
    return [card for group in result["groups"] for card in group["cards"]]


def problems(product, card: dict) -> list[str]:
    """Rules every shown card must satisfy, checked independently of how it was built."""
    found = []
    rows = {row["nutrient"]: row for row in card["comparisons"]}
    if any(row["verdict"] in ("better", "worse") and (row["selected"] is None or row["alternative"] is None) for row in rows.values()):
        found.append("missing value compared")
    if card["badge"] != "idea" and not card["advantages"]:
        found.append("no advantage")
    if card["badge"] == "idea" and rows:
        found.append("idea with numbers")
    if card["badge"] == "better" and any(rows.get(name, {}).get("verdict") == "worse" for name in ("sodium", "sugars", "saturated_fat")):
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
        if card["category"] == classify(product)[0] and classify(product)[1] not in ("paneer", "cheese", "milk", "curd", "bread", "nuts", "tofu", "ketchup", "mayonnaise", "jam", "peanut_butter"):
            found.append("another of the same food")
    return found


def show(product, result: dict) -> None:
    print(f"\n## {product.name} ({product.barcode}) - {result['role']}: {result['status']}; concerns: "
          + ", ".join(f"{item['level']} {item['label']}" for item in result["concerns"]))
    for group in result["groups"]:
        for card in group["cards"]:
            print(f"  {group['title']}: {card['name']} | + {', '.join(card['advantages']) or '-'} | - {', '.join(card['tradeoffs']) or '-'}")


def main() -> int:
    catalogue = load_bundled_catalogue()
    statuses, pairs, shown, violations, names = Counter(), Counter(), Counter(), Counter(), Counter()
    roles: dict[str, Counter] = {}
    covered = 0
    shortlists: dict[str, set] = {}
    for product in catalogue.products:
        result = find_swaps(catalogue, product, stats=pairs)
        statuses[result["status"]] += 1
        covered += bool(cards(result))
        if result["status"] != "found":
            continue
        count = roles.setdefault(result["role"], Counter())
        count["__products"] += 1
        shortlists.setdefault(result["role"], set()).add(frozenset(card["id"] for card in cards(result)))
        for card in cards(result):
            shown[card["kind"]] += 1
            count[card["name"]] += 1
            names[card["name"]] += 1
            violations.update(problems(product, card))

    print(f"Products: {len(catalogue.products)}")
    for status, count in statuses.most_common():
        print(f"  {status}: {count}")
    print(f"Products with suggestions or ideas: {covered}")
    print(f"Packaged candidate pairs: {dict(pairs)}")
    print(f"Cards shown: {dict(shown)}; distinct suggestions: {len(names)}")
    print("By role: products | distinct shortlists | distinct suggestions | most repeated")
    for role, count in sorted(roles.items(), key=lambda entry: -entry[1]["__products"]):
        total = count.pop("__products")
        top = ", ".join(f"{name} {value * 100 // total}%" for name, value in count.most_common(3))
        print(f"  {role}: {total} | {len(shortlists[role])} | {len(count)} | {top}")
    print(f"Rule violations: {dict(violations) or 'none'}")

    if "--examples" in sys.argv:
        for code in ("8901058017793", "8901491100519", "8901063139329", "8901764042911", "8902979050883", "8901262200028"):
            show(next(item for item in catalogue.products if item.barcode == code), find_swaps(catalogue, next(item for item in catalogue.products if item.barcode == code)))
    return 1 if violations else 0


if __name__ == "__main__":
    raise SystemExit(main())
