"""Bracket-aware ingredient statement parser.

Structure only. This module does not decide what an ingredient *is*: it never
resolves aliases, assigns a technological function or maps to a canonical
entity. It preserves the original text, the label order, nesting and any
declared percentage, and reports a structural problem instead of guessing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal

OPEN_TO_CLOSE = {"(": ")", "[": "]", "{": "}"}
CLOSERS = set(OPEN_TO_CLOSE.values())
SEPARATORS = {",", ";"}
_PREFIX = re.compile(r"^\s*ingredients?\s*[:\-]\s*", re.IGNORECASE)
_PERCENT = re.compile(r"(?<![\w.])(\d{1,3}(?:\.\d+)?)\s*%")
# A bracket whose whole content is a percentage, e.g. "(45%)" or "(min. 12.5 %)".
_PERCENT_ONLY = re.compile(r"^\s*(?:min\.?|max\.?|minimum|maximum|approx\.?|about)?\s*\d{1,3}(?:\.\d+)?\s*%\s*$", re.IGNORECASE)


@dataclass(slots=True)
class IngredientNode:
    raw: str  # exact label text of this item, including its own brackets
    name: str  # text outside brackets, whitespace-trimmed; not normalised
    position: int  # zero-based order among siblings, as declared
    start: int  # character span in the original statement
    end: int
    percentage_text: str | None = None  # as printed, e.g. "45%"
    percentage: Decimal | None = None
    children: list["IngredientNode"] = field(default_factory=list)


@dataclass(slots=True)
class ParsedIngredients:
    original: str  # never modified
    prefix: str  # e.g. "INGREDIENTS: " when present
    ingredients: list[IngredientNode]
    warnings: list[str]

    @property
    def is_clean(self) -> bool:
        return not self.warnings


def parse_ingredient_statement(statement: str) -> ParsedIngredients:
    match = _PREFIX.match(statement)
    offset = match.end() if match else 0
    prefix = statement[:offset]
    warnings: list[str] = []
    nodes = _parse_level(statement, offset, len(statement), warnings, top_level=True)
    return ParsedIngredients(statement, prefix, nodes, warnings)


def _matching_close(text: str, open_index: int, limit: int) -> int | None:
    """Index of the bracket closing text[open_index], honouring nesting and mixed types."""
    stack: list[str] = []
    for index in range(open_index, limit):
        character = text[index]
        if character in OPEN_TO_CLOSE:
            stack.append(OPEN_TO_CLOSE[character])
        elif character in CLOSERS:
            if not stack or stack.pop() != character:
                return None
            if not stack:
                return index
    return None


def _split_top_level(text: str, start: int, end: int, warnings: list[str]) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    depth_stack: list[str] = []
    item_start = start
    for index in range(start, end):
        character = text[index]
        if character in OPEN_TO_CLOSE:
            depth_stack.append(OPEN_TO_CLOSE[character])
        elif character in CLOSERS:
            if depth_stack and depth_stack[-1] == character:
                depth_stack.pop()
            else:
                warnings.append(f"Unmatched closing bracket '{character}' at position {index}.")
        elif character in SEPARATORS and not depth_stack:
            spans.append((item_start, index))
            item_start = index + 1
    if depth_stack:
        warnings.append("Unclosed bracket in ingredient statement; the affected item was kept as one unparsed item.")
    spans.append((item_start, end))
    return spans


def _parse_level(text: str, start: int, end: int, warnings: list[str], *, top_level: bool) -> list[IngredientNode]:
    nodes: list[IngredientNode] = []
    for item_start, item_end in _split_top_level(text, start, end, warnings):
        # Trim whitespace and a trailing full stop (end of the whole statement) from the span.
        while item_start < item_end and text[item_start].isspace():
            item_start += 1
        while item_end > item_start and (text[item_end - 1].isspace() or (top_level and text[item_end - 1] == "." and item_end == end)):
            item_end -= 1
        if item_start >= item_end:
            continue  # empty slot (e.g. ", ,"); nothing to record, nothing invented
        nodes.append(_parse_item(text, item_start, item_end, len(nodes), warnings))
    return nodes


def _parse_item(text: str, start: int, end: int, position: int, warnings: list[str]) -> IngredientNode:
    raw = text[start:end]
    node = IngredientNode(raw=raw, name=raw.strip(), position=position, start=start, end=end)
    open_index = next((i for i in range(start, end) if text[i] in OPEN_TO_CLOSE), None)
    if open_index is None:
        _take_inline_percentage(node, raw)
        return node
    close_index = _matching_close(text, open_index, end)
    if close_index is None:
        warnings.append(f"Could not parse brackets in '{raw}'; kept as a single item.")
        return node
    inner = text[open_index + 1 : close_index]
    before = text[start:open_index]
    after = text[close_index + 1 : end]
    node.name = before.strip()
    if _PERCENT_ONLY.match(inner) and not after.strip():
        node.percentage_text = inner.strip()
        node.percentage = Decimal(_PERCENT.search(inner).group(1))  # type: ignore[union-attr]
    elif after.strip():
        # Text after the bracket (e.g. "Flour (wheat) 40%"): keep it, do not guess its meaning.
        node.children = _parse_level(text, open_index + 1, close_index, warnings, top_level=False)
        _take_inline_percentage(node, after)
        node.name = f"{before.strip()} {after.strip()}".strip() if not node.percentage_text else before.strip()
    else:
        node.children = _parse_level(text, open_index + 1, close_index, warnings, top_level=False)
    if not node.name:
        warnings.append(f"Bracketed group without a parent name: '{raw}'.")
    return node


def _take_inline_percentage(node: IngredientNode, source: str) -> None:
    found = list(_PERCENT.finditer(source))
    if len(found) == 1:
        node.percentage_text = found[0].group(0).strip()
        node.percentage = Decimal(found[0].group(1))
        node.name = (node.name.replace(found[0].group(0), "").strip(" -:")).strip() or node.name
