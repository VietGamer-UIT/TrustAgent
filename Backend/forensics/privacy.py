"""Remove personal identifiers from free text before it is stored, logged or sent to an LLM.

Amounts and head counts are legal facts, so redaction never touches a span that `quantity_spans` (built on
the same functions the rules read them with) recognises. Identifier patterns apply everywhere else.
"""

from __future__ import annotations

import re

from forensics.semantic.money import quantity_spans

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
    # Bank account: 8+ digits after an account keyword (6-digit "TK 131101" is a ledger account), possibly grouped.
    (
        re.compile(
            rf"(?i)\b(STK|TK|số\s+tài\s+khoản|tài\s+khoản(?:\s+ngân\s+hàng)?)(\s*:?\s*)\d(?:{_SEP}\d){{7,29}}{_END}"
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

# Quantities are swapped for digit-free private-use tokens while the patterns run, so an identifier
# can never take digits from an amount ("CMND 123456789 500 triệu") nor hide behind one.
_MASK = re.compile("(.)", re.DOTALL)
_MASK_BASE = 0xE100


def _mask_quantities(text: str) -> tuple[str, list[str]]:
    kept: list[str] = []
    parts: list[str] = []
    pos = 0
    for start, end in quantity_spans(text):
        parts += [text[pos:start], f"{chr(_MASK_BASE + len(kept))}"]
        kept.append(text[start:end])
        pos = end
    parts.append(text[pos:])
    return "".join(parts), kept


def _redact_once(text: str) -> str:
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def redact_pii(text: str) -> str:
    masked, kept = _mask_quantities(text)
    # Each pass can expose a neighbour: in "0912345678,0987654321" the second number starts after
    # "digit," and is only matched once the first has become a placeholder. Every change removes
    # digits, so this ends.
    while (redacted := _redact_once(masked)) != masked:
        masked = redacted
    return _MASK.sub(lambda m: kept[ord(m.group(1)) - _MASK_BASE], masked)
