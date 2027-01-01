"""Group free-form provider categories into a small set of browsable aisles.

A keyword heuristic for navigation only; it is not a food classification.
"""

from __future__ import annotations

import re

# Order matters: the first aisle with a matching word wins.
AISLES: tuple[tuple[str, str, str], ...] = (
    ("noodles-pasta", "Noodles & pasta", r"noodle|pasta|vermicelli|macaroni|spaghetti|ramen|soup"),
    ("biscuits", "Biscuits & cookies", r"biscuit|cookie|rusk|cracker|wafer"),
    ("chocolates-sweets", "Chocolates & sweets", r"chocolate|candy|candies|confectioner|toffee|gum|sweets?|mithai|dessert|ice cream"),
    ("snacks", "Chips & namkeen", r"crisps?|chips|namkeen|snack|bhujia|popcorn|appetizer|mixture"),
    ("beverages", "Drinks", r"beverage|drinks?|juice|soda|cola|water|tea|teas|coffee|squash|syrup"),
    ("dairy", "Dairy", r"milk|curd|yogh?urt|paneer|cheese|butter(?!.*peanut)|ghee|dairy|lassi|cream"),
    ("breakfast", "Breakfast & cereal", r"cereal|muesli|oats?|flakes|granola|porridge|poha"),
    ("spreads-sauces", "Spreads & sauces", r"spread|sauce|ketchup|jam|honey|peanut butter|mayonnaise|chutney|pickle|dip"),
    ("staples", "Atta, rice, dal & oils", r"flour|atta|rice|dal|lentil|legume|pulse|oils?|salt|sugar|jaggery|grain|besan"),
    ("spices", "Spices & masala", r"spice|masala|seasoning|condiment|powder mix|herb"),
    ("bakery", "Bread & bakery", r"bread|bun|cake|muffin|pastr|roll|khakhra|roti|paratha"),
    ("fruits-nuts", "Dry fruits & nuts", r"dates?|raisin|nuts?|almond|cashew|seeds?|dried fruit"),
    ("health", "Protein, bars & supplements", r"supplement|protein|nutrition|bars?|health"),
)

_PATTERNS = tuple((slug, re.compile(rf"\b(?:{pattern})(?:e?s)?\b", re.IGNORECASE)) for slug, _, pattern in AISLES)
LABELS = {slug: label for slug, label, _ in AISLES}
# Not an aisle: the filter value for records the keywords above could not place.
UNSORTED = "other"


def aisle_for(category: str | None, name: str, extra: tuple[str, ...] = ()) -> str | None:
    """Prefer the specific seed category, then the product name, then broad provider categories."""
    # "Peanut butter" is a spread, not dairy.
    for text in (category or "", name, " ".join(reversed(extra))):
        if re.search(r"peanut butter", text, re.IGNORECASE):
            return "spreads-sauces"
        for slug, pattern in _PATTERNS:
            if pattern.search(text):
                return slug
    return None
