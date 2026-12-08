"""Find Vietnamese money amounts in free text and convert them to exact VND integers.

Handles "500 triệu", "1,5 tỷ" (decimal comma), "1.500 tỷ" / "2,000 tỷ" / "40,000,000 VND" (thousands
separators), "500.000.000đ", "30 tr", "50 million" and compound forms like "2 tỷ 500 triệu".
Arithmetic is exact (Decimal -> int), so any length of digits is safe.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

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
_THOUSANDS_RE = re.compile(r"\d{1,3}(?:([.,])\d{3})(?:\1\d{3})*")


@dataclass(frozen=True)
class Amount:
    start: int
    end: int
    vnd: int


def _number(text: str) -> Decimal | None:
    if text.isdigit():
        pass
    elif _THOUSANDS_RE.fullmatch(text):  # 1.500 / 2,000 / 40,000,000: separators, not decimals
        text = re.sub(r"[.,]", "", text)
    elif text.count(",") + text.count(".") == 1:  # 1,5 / 1.5: one decimal mark
        text = text.replace(",", ".")
    else:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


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
        # Compound "X tỷ Y triệu": a smaller unit right after a larger one adds up.
        if prev and text[prev.end : m.start()].strip() in ("", "và") and 1 < unit < prev.vnd and vnd < 10**9:
            found[-1] = Amount(prev.start, m.end(), prev.vnd + vnd)
            continue
        found.append(Amount(m.start(), m.end(), vnd))
    return found
