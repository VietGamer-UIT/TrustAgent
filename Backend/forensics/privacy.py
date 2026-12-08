"""Remove personal identifiers from free text before it is stored, logged or sent to an LLM.

Money amounts are legal facts, so redaction never touches a span that `find_amounts` (the same
function the rules read amounts with) recognises. Identifier patterns apply everywhere else.
"""

from __future__ import annotations

import re

from forensics.semantic.money import find_amounts

_SEP = r"[\s.\-–]?"
# An identifier never starts inside a longer number ("1.000.000.000.000" holds no CCCD).
_START = r"(?<!\d)(?<!\d[.,])"
_END = r"(?!\d)"

# Placeholders stay neutral ASCII tokens: they must never contain a scenario keyword
# (for example "sđt" or "cccd"), or redaction would change which rule set a text is routed to.
EMAIL = "[EMAIL]"
ACCOUNT = "[ACCOUNT]"
ID_CARD = "[ID]"
PHONE = "[PHONE]"
PLACEHOLDERS = (EMAIL, ACCOUNT, ID_CARD, PHONE)

_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+"), EMAIL),
    # Bank account: only after an account keyword, digits possibly grouped.
    (
        re.compile(
            rf"(?i)\b(STK|TK|số\s+tài\s+khoản|tài\s+khoản(?:\s+ngân\s+hàng)?)(\s*:?\s*)\d(?:{_SEP}\d){{5,29}}{_END}"
        ),
        rf"\1\2{ACCOUNT}",
    ),
    # ID card (9 or 12 digits): only after its keyword (bare 9-digit numbers are usually amounts).
    (
        re.compile(
            rf"(?i)\b(CMND|chứng\s+minh(?:\s+nhân\s+dân)?)(\s*(?:số)?\s*:?\s*)\d(?:{_SEP}\d){{8}}(?:(?:{_SEP}\d){{3}})?{_END}"
        ),
        rf"\1\2{ID_CARD}",
    ),
    # Citizen ID (CCCD): 12 digits starting with the 0xx province code, possibly grouped.
    (re.compile(rf"{_START}0\d{{2}}(?:{_SEP}\d){{9}}{_END}"), ID_CARD),
    # Mobile: 0, +84, (+84) or 0084, then a 3/5/7/8/9 network digit and 8 digits.
    (
        re.compile(
            rf"(?i)(?<!\+){_START}(?:(?:\(\s*\+84\s*\)|\+84|0084)\s?(?:\(0\)\s?)?|0)[35789](?:{_SEP}\d){{8}}{_END}"
        ),
        PHONE,
    ),
    # Mobile written as 84 without the plus: spaces or dashes only, since "84.500.000.000" is an amount.
    (re.compile(rf"(?<!\+){_START}84[\s\-]?[35789](?:[\s\-]?\d){{8}}{_END}"), PHONE),
    # Landline: 0, +84 or a bracketed (0)2x area code, then 8 digits.
    (re.compile(rf"(?<!\+){_START}(?:\(\s*0?2\d\s*\)|(?:\+84\s?|0)2\d)(?:{_SEP}\d){{8}}{_END}"), PHONE),
)

# Each pass can expose a neighbour: in "0912345678,0987654321" the second number starts after
# "digit," and is only matched once the first has become a placeholder.
_MAX_PASSES = 3


def _redact_once(text: str) -> str:
    for pattern, replacement in _PATTERNS:
        amounts = [(a.start, a.end) for a in find_amounts(text)]

        def replace(m: re.Match[str], replacement: str = replacement, amounts: list = amounts) -> str:
            if any(m.start() < end and start < m.end() for start, end in amounts):
                return m.group(0)
            return m.expand(replacement)

        text = pattern.sub(replace, text)
    return text


def redact_pii(text: str) -> str:
    for _ in range(_MAX_PASSES):
        redacted = _redact_once(text)
        if redacted == text:
            break
        text = redacted
    return text
