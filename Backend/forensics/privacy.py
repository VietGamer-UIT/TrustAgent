"""Remove personal identifiers from free text before it is stored, logged or sent to an LLM.

Legal facts (amounts, day counts, percentages) never start with 0 and carry no identifier keyword,
so they pass through unchanged.
"""

from __future__ import annotations

import re

_SEP = r"[\s.\-]?"

# Placeholders stay neutral ASCII tokens: they must never contain a scenario keyword
# (for example "sđt" or "cccd"), or redaction would change which rule set a text is routed to.
EMAIL = "[EMAIL]"
ACCOUNT = "[ACCOUNT]"
ID_CARD = "[ID]"
PHONE = "[PHONE]"
PLACEHOLDERS = (EMAIL, ACCOUNT, ID_CARD, PHONE)

# A digit run is never an identifier when more digits follow or when a money/percent unit follows it:
# "tài khoản 100.000.000.000 đồng" and "84.500.000.000 đồng" are amounts, and amounts are legal facts.
_NOT_AMOUNT = r"(?![\s.\-]?\d)(?!\s*(?:đồng|vnđ|vnd|đ(?![a-zà-ỹ])|tỷ|tỉ|triệu|nghìn|ngàn|usd|%))"

_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+"), EMAIL),
    # Bank account: only after an account keyword, digits possibly grouped.
    (
        re.compile(
            rf"(?i)\b(STK|TK|số\s+tài\s+khoản|tài\s+khoản(?:\s+ngân\s+hàng)?)(\s*:?\s*)\d(?:{_SEP}\d){{5,29}}{_NOT_AMOUNT}"
        ),
        rf"\1\2{ACCOUNT}",
    ),
    # ID card (9 or 12 digits): only after its keyword (bare 9-digit numbers are usually amounts).
    (
        re.compile(
            rf"(?i)\b(CMND|chứng\s+minh(?:\s+nhân\s+dân)?)(\s*(?:số)?\s*:?\s*)\d(?:{_SEP}\d){{8}}(?:(?:{_SEP}\d){{3}})?{_NOT_AMOUNT}"
        ),
        rf"\1\2{ID_CARD}",
    ),
    # Citizen ID (CCCD): 12 digits starting with the 0xx province code, possibly grouped.
    (re.compile(rf"(?i)(?<![\d.,])0\d{{2}}(?:{_SEP}\d){{9}}{_NOT_AMOUNT}"), ID_CARD),
    # Mobile: 0, +84, (+84), 0084 or a bare 84 with no separators, then a 3/5/7/8/9 network digit and 8 digits.
    (
        re.compile(
            rf"(?i)(?<![\d+.,])(?:(?:\(\s*\+84\s*\)|\+84|0084)\s?(?:\(0\)\s?)?|0)[35789](?:{_SEP}\d){{8}}{_NOT_AMOUNT}"
        ),
        PHONE,
    ),
    (re.compile(rf"(?i)(?<![\d+.,])84[35789]\d{{8}}{_NOT_AMOUNT}"), PHONE),
    # Landline: 0 or +84, then a 2x area code and 8 digits.
    (re.compile(rf"(?i)(?<![\d+.,])(?:\+84\s?|0)2\d(?:{_SEP}\d){{8}}{_NOT_AMOUNT}"), PHONE),
)


def redact_pii(text: str) -> str:
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text
