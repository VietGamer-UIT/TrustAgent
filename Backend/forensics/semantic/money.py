"""Find Vietnamese money amounts in free text and convert them to exact VND integers.

Handles "500 triệu", "1,5 tỷ" (decimal comma), "1.500 tỷ" / "2,000 tỷ" / "40,000,000 VND" / "84 500 000 000 đồng"
(thousands separators), "120.000.000,00 đồng" and "1,234.5 triệu" (both separator styles), "500.000.000đ",
"30 tr", "50 million" and compound forms like "2 tỷ 500 triệu". Arithmetic uses integers, so it is exact at
any length. A number with a leading zero ("0912345678 đồng"), place names ("Đồng Nai") and words such as "tỷ lệ"
are not amounts.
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
# "84 500 000 000 đồng": thousands may also be grouped with single spaces.
# (?<!\d\s): "0912 345 678 đồng" holds no amount "345 678 đồng"; a number never starts mid-group.
_AMOUNT_RE = re.compile(
    rf"(?<![\d.,])(?<!\d\s)([1-9]\d{{0,2}}(?: \d{{3}})+|\d+(?:[.,]\d+)*)\s*({_UNIT_ALT})(?![a-zà-ỹđ])", re.IGNORECASE
)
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
    # A leading zero before another digit marks a phone or ID number, not an amount ("0,5 tỷ" is fine).
    if len(text) > 1 and text[0] == "0" and text[1].isdigit():
        return None
    if text.replace(" ", "").isdigit():
        return Fraction(int(text.replace(" ", "")))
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


# Words whose first syllable is a unit: "123456789 tỷ lệ" is a ratio, "0912345678 đồng nghiệp" a colleague.
_UNIT_COMPOUND = re.compile(
    r"\s+(?:lệ|giá|nghiệp|ý|bộ|hồ|chí|phục|hành|thời|thuận|nghĩa|loạt|sở\s+hữu)(?![a-zà-ỹđ])", re.IGNORECASE
)


def _not_a_unit(text: str, m: re.Match[str]) -> bool:
    """'Đồng Nai' and 'tỷ lệ' start with a unit syllable but are not units."""
    rest = text[m.end() :]
    if m.group(2).lower() in {"tỷ", "tỉ", "đồng"} and _UNIT_COMPOUND.match(rest):
        return True
    # "Đồng Nai", "Đồng Tháp": a capitalised "Đồng" followed by a capitalised word is a place.
    return m.group(2) == "Đồng" and rest.lstrip()[:1].isupper()


def find_amounts(text: str) -> list[Amount]:
    """All money amounts in order. "2 tỷ 500 triệu" becomes one amount."""
    found: list[Amount] = []
    for m in _AMOUNT_RE.finditer(text):
        number = _number(m.group(1))
        if number is None or _not_a_unit(text, m):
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


@dataclass(frozen=True)
class Count:
    start: int
    end: int
    value: int


_COUNT_NOUNS = "chủ thể|người dùng|khách hàng|nhân viên|bệnh nhân|học sinh|người|bản ghi|hồ sơ|record|user"
_COUNT_RE = re.compile(
    rf"(?<![\d.,])([1-9]\d*(?:[.,]\d{{3}})*)\s*(triệu|nghìn|ngàn)?\s*(?:{_COUNT_NOUNS})(?![a-zà-ỹđ])", re.IGNORECASE
)
_COUNT_SCALE = {"triệu": 10**6, "nghìn": 10**3, "ngàn": 10**3}


def find_counts(text: str) -> list[Count]:
    """Head counts such as "150.000 khách hàng" or "2 triệu người dùng" (data-subject thresholds)."""
    return [
        Count(
            m.start(), m.end(), int(re.sub(r"[.,]", "", m.group(1))) * _COUNT_SCALE.get((m.group(2) or "").lower(), 1)
        )
        for m in _COUNT_RE.finditer(text)
    ]


def quantity_spans(text: str) -> list[tuple[int, int]]:
    """Merged spans of every amount and count the rules read; redaction must leave them intact."""
    spans = sorted([(a.start, a.end) for a in find_amounts(text)] + [(c.start, c.end) for c in find_counts(text)])
    merged: list[tuple[int, int]] = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged
