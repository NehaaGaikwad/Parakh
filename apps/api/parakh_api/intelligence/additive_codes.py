"""Consolidate additive codes that name the same substance at two levels of detail.

"E322" and "E322I" are the class of lecithins and its subtype 322(i): only the
subtype is kept. A letter suffix (E150A, E150D) names a different additive and is
never merged, and two subtypes of one parent are both kept.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

_SUBTYPE = re.compile(r"^(E\d{3,4}[A-H]?)(I|II|III|IV|V|VI|VII|VIII|IX|X)$")


def consolidate(codes: Iterable[str]) -> tuple[str, ...]:
    cleaned = tuple(dict.fromkeys(re.sub(r"[^A-Z0-9]", "", code.upper()) for code in codes if code))
    parents = {match.group(1) for code in cleaned if (match := _SUBTYPE.match(code))}
    return tuple(code for code in cleaned if code not in parents)
