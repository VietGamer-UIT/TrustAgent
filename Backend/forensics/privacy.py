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

_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+"), EMAIL),
    # Bank account: only after an account keyword, digits possibly grouped.
    (
        re.compile(r"(?i)\b(STK|số\s+tài\s+khoản|tài\s+khoản(?:\s+ngân\s+hàng)?)(\s*:?\s*)\d(?:[\s.\-]?\d){5,29}"),
        rf"\1\2{ACCOUNT}",
    ),
    # Old 9-digit ID card: only after its keyword (bare 9-digit numbers are usually amounts).
    (re.compile(r"(?i)\b(CMND|chứng\s+minh(?:\s+nhân\s+dân)?)(\s*(?:số)?\s*:?\s*)\d{9}\b"), rf"\1\2{ID_CARD}"),
    # Citizen ID (CCCD): 12 digits starting with the 0xx province code.
    (re.compile(r"(?<!\d)0\d{11}(?!\d)"), ID_CARD),
    # Mobile: 0 or (+)84, then a 3/5/7/8/9 network digit and 8 more digits, optional separators.
    (re.compile(rf"(?<![\d+])(?:\+84|84|0){_SEP}[35789](?:{_SEP}\d){{8}}(?!\d)"), PHONE),
)


def redact_pii(text: str) -> str:
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text
