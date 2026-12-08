"""Find Vietnamese money amounts in free text and convert them to exact VND integers.

Handles "500 triệu", "1,5 tỷ" (decimal comma), "1.500 tỷ" / "2,000 tỷ" / "40,000,000 VND" (thousands
separators), "120.000.000,00 đồng" and "1,234.5 triệu" (both separator styles), "500.000.000đ", "30 tr",
"50 million" and compound forms like "2 tỷ 500 triệu". Arithmetic uses integers, so it is exact at any length.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction

_UNITS = {
    "tỷ": 10**9,
    "tỉ": 10**9,
    "billion": 10**9,
    "triệu": 10**6,
    "tr": 10**6,
    "million": 10**6,
    "nghìn": 10**3,
    "ngàn": 10**3,
    "đồng": 1,
    "vnđ": 1,
    "vnd": 1,
    "đ": 1,
}
_UNIT_ALT = "|".join(sorted(map(re.escape, _UNITS), key=len, reverse=True))
# The number must start and end at a digit boundary; the unit must not run into a following letter.
_AMOUNT_RE = re.compile(rf"(?<![\d.,])(\d+(?:[.,]\d+)*)\s*({_UNIT_ALT})(?![a-zà-ỹđ])", re.IGNORECASE)
# Thousands groups: first group 1-3 digits without a leading zero, then groups of exactly 3,
# optionally followed by a decimal part written with the other separator.
_DOT_THOUSANDS = re.compile(r"[1-9]\d{0,2}(?:\.\d{3})+(?:,\d+)?")
_COMMA_THOUSANDS = re.compile(r"[1-9]\d{0,2}(?:,\d{3})+(?:\.\d+)?")


@dataclass(frozen=True)
class Amount:
    start: int
    end: int
    vnd: int


def _number(text: str) -> Fraction | None:
    if text.isdigit():
        return Fraction(int(text))
    if _DOT_THOUSANDS.fullmatch(text):
        text = text.replace(".", "").replace(",", ".")
    elif _COMMA_THOUSANDS.fullmatch(text):
        text = text.replace(",", "")
    elif text.count(",") + text.count(".") == 1:  # 1,5 / 1.5 / 0,500: a single decimal mark
        text = text.replace(",", ".")
    else:
        return None
    whole, _, frac = text.partition(".")
    return Fraction(int(whole)) + (Fraction(int(frac), 10 ** len(frac)) if frac else 0)


def find_amounts(text: str) -> list[Amount]:
    """All money amounts in order. "2 tỷ 500 triệu" becomes one amount."""
    found: list[Amount] = []
    for m in _AMOUNT_RE.finditer(text):
        number = _number(m.group(1))
        if number is None:
            continue
        unit = _UNITS[m.group(2).lower()]
        vnd = int(number * unit)
        prev = found[-1] if found else None
        # Compound "X tỷ Y triệu": a smaller unit directly after a larger one adds up.
        if prev and not text[prev.end : m.start()].strip() and 1 < unit < prev.vnd and vnd < 10**9:
            found[-1] = Amount(prev.start, m.end(), prev.vnd + vnd)
            continue
        found.append(Amount(m.start(), m.end(), vnd))
    return found
