"""Conservative allergen declaration interpretation.

Absence of a declaration is NOT_DECLARED, never "allergen free". A free-from
statement is only a claim made by the label. Negation is checked first so that
"does not contain peanuts" can never be read as a positive peanut declaration,
and an ambiguous or conflicting statement is surfaced rather than resolved.

The lexicon below is a seed vocabulary and has not been expert reviewed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum


class DeclarationType(StrEnum):
    CONTAINS = "contains"
    MAY_CONTAIN = "may_contain"
    CROSS_CONTACT = "cross_contact"
    FREE_FROM_CLAIM = "free_from_claim"


class AllergenStatus(StrEnum):
    CONTAINS = "contains"
    MAY_CONTAIN = "may_contain"
    CROSS_CONTACT = "cross_contact"
    FREE_FROM_CLAIM = "free_from_claim"
    NOT_DECLARED = "not_declared"  # nothing on the inspected text; not proof of absence
    CONFLICT_REVIEW_REQUIRED = "conflict_review_required"


# canonical allergen -> label terms (matched as whole words, case-insensitive)
LEXICON: dict[str, tuple[str, ...]] = {
    "gluten_cereals": ("gluten", "wheat", "barley", "rye", "oats", "oat", "spelt", "kamut", "triticale", "maida", "atta", "semolina", "rava", "sooji"),
    "crustaceans": ("crustacean", "crustaceans", "shrimp", "prawn", "prawns", "crab", "lobster"),
    "milk": ("milk", "dairy", "lactose", "whey", "casein", "butter", "ghee", "cream", "paneer", "curd", "milk solids"),
    "egg": ("egg", "eggs", "albumen", "albumin"),
    "fish": ("fish", "anchovy", "anchovies", "tuna", "salmon"),
    "peanuts": ("peanut", "peanuts", "groundnut", "groundnuts"),
    "tree_nuts": ("tree nut", "tree nuts", "almond", "almonds", "cashew", "cashews", "walnut", "walnuts", "hazelnut", "hazelnuts", "pistachio", "pistachios", "pecan", "pecans"),
    "soybeans": ("soy", "soya", "soybean", "soybeans", "soyabean", "soyabeans"),
    "sulphites": ("sulphite", "sulphites", "sulfite", "sulfites", "sulphur dioxide", "sulfur dioxide"),
    "sesame": ("sesame", "til"),
    "mustard": ("mustard",),
}
_TERM_TO_ALLERGEN = {term: allergen for allergen, terms in LEXICON.items() for term in terms}
_TERM_PATTERN = re.compile(r"\b(" + "|".join(sorted((re.escape(t) for t in _TERM_TO_ALLERGEN), key=len, reverse=True)) + r")\b", re.IGNORECASE)

_NEGATION = re.compile(r"\b(?:does\s*n[o']?t\s+contain|do\s*n[o']?t\s+contain|contains?\s+no|free\s+(?:from|of)|without|no\s+added)\b", re.IGNORECASE)
_FREE_SUFFIX = re.compile(r"^[\s-]*free\b", re.IGNORECASE)  # "gluten free", "peanut-free": follows the term
_MAY_CONTAIN = re.compile(r"\b(?:may\s+contain|might\s+contain|could\s+contain|traces?\s+of|may\s+have\s+traces)\b", re.IGNORECASE)
_CROSS_CONTACT = re.compile(r"\b(?:processed|manufactured|produced|packed|packaged|made|handled)\b.{0,60}?\b(?:facility|factory|plant|unit|premises|line|equipment)\b|\bshared\s+(?:equipment|line|facility)\b|\bcross[- ](?:contact|contamination)\b", re.IGNORECASE)
_CONTAINS = re.compile(r"\bcontains?\b", re.IGNORECASE)
_SENTENCE_BREAK = re.compile(r"[.;\n]+")


@dataclass(frozen=True, slots=True)
class AllergenDeclaration:
    declaration_type: DeclarationType
    allergen: str | None  # canonical id; None when the text could not be mapped
    raw_text: str  # exact sentence from the label
    matched_term: str | None = None


def interpret_allergen_text(text: str) -> tuple[list[AllergenDeclaration], list[str]]:
    """Return (declarations, unresolved_statements). Original text is never altered.

    Each allergen term takes the type of the nearest cue before it, so one
    sentence can hold several meanings ("Contains milk, gluten free") without a
    free-from phrase swallowing a positive declaration.
    """
    declarations: list[AllergenDeclaration] = []
    unresolved: list[str] = []
    for sentence in _SENTENCE_BREAK.split(text):
        sentence = sentence.strip()
        if not sentence:
            continue
        cues = _cues(sentence)
        terms = list(_TERM_PATTERN.finditer(sentence))
        if not cues and not any(_FREE_SUFFIX.match(sentence[m.end():]) for m in terms):
            if terms and re.search(r"\ballergens?\b", sentence, re.IGNORECASE):
                unresolved.append(sentence)  # "Allergen: milk" has no polarity; never guess, never drop
            continue  # otherwise not an allergen statement
        seen: set[tuple[DeclarationType, str]] = set()
        mapped = False
        for match in terms:
            kind = DeclarationType.FREE_FROM_CLAIM if _FREE_SUFFIX.match(sentence[match.end():]) else _nearest_cue(cues, match.start())
            if kind is None:
                continue
            allergen = _TERM_TO_ALLERGEN[match.group(0).casefold()]
            if (kind, allergen) in seen:
                continue
            seen.add((kind, allergen))
            mapped = True
            declarations.append(AllergenDeclaration(kind, allergen, sentence, match.group(0)))
        if not mapped:
            unresolved.append(sentence)  # looks like an allergen statement but nothing mapped; keep for review
    return declarations, unresolved


def _cues(sentence: str) -> list[tuple[int, DeclarationType]]:
    cues: list[tuple[int, int, DeclarationType]] = []
    for pattern, kind in ((_NEGATION, DeclarationType.FREE_FROM_CLAIM), (_MAY_CONTAIN, DeclarationType.MAY_CONTAIN), (_CROSS_CONTACT, DeclarationType.CROSS_CONTACT)):
        cues.extend((m.start(), m.end(), kind) for m in pattern.finditer(sentence))
    # A bare "contain(s)" inside a longer cue ("may contain", "does not contain") is part of that cue.
    for m in _CONTAINS.finditer(sentence):
        if not any(start <= m.start() < end for start, end, _ in cues):
            cues.append((m.start(), m.end(), DeclarationType.CONTAINS))
    return sorted((start, kind) for start, _, kind in cues)


def _nearest_cue(cues: list[tuple[int, DeclarationType]], position: int) -> DeclarationType | None:
    preceding = [kind for start, kind in cues if start <= position]
    return preceding[-1] if preceding else None


def allergen_status(declarations: list[AllergenDeclaration], allergen: str) -> AllergenStatus:
    """Status of one allergen. Never returns an 'absent'/'safe' state."""
    kinds = {d.declaration_type for d in declarations if d.allergen == allergen}
    if not kinds:
        return AllergenStatus.NOT_DECLARED
    positive = kinds - {DeclarationType.FREE_FROM_CLAIM}
    if DeclarationType.FREE_FROM_CLAIM in kinds and positive:
        return AllergenStatus.CONFLICT_REVIEW_REQUIRED
    if DeclarationType.CONTAINS in kinds:
        return AllergenStatus.CONTAINS
    if DeclarationType.MAY_CONTAIN in kinds:
        return AllergenStatus.MAY_CONTAIN
    if DeclarationType.CROSS_CONTACT in kinds:
        return AllergenStatus.CROSS_CONTACT
    return AllergenStatus.FREE_FROM_CLAIM
