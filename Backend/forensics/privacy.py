"""Remove personal identifiers from free text before it is stored, logged or sent to an LLM.

Legal facts (amounts, day counts, percentages) never start with 0 and carry no identifier keyword,
so they pass through unchanged.
"""

from __future__ import annotations

import re

_SEP = r"[\s.\-]?"

_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+"), "[EMAIL]"),
    # Bank account: only after an account keyword, digits possibly grouped.
    (
        re.compile(r"(?i)\b(STK|số\s+tài\s+khoản|tài\s+khoản(?:\s+ngân\s+hàng)?)(\s*:?\s*)\d(?:[\s.\-]?\d){5,29}"),
        r"\1\2[SỐ TÀI KHOẢN]",
    ),
    # Old 9-digit ID card: only after its keyword (bare 9-digit numbers are usually amounts).
    (re.compile(r"(?i)\b(CMND|chứng\s+minh(?:\s+nhân\s+dân)?)(\s*(?:số)?\s*:?\s*)\d{9}\b"), r"\1\2[CMND]"),
    # Citizen ID (CCCD): 12 digits starting with the 0xx province code.
    (re.compile(r"(?<!\d)0\d{11}(?!\d)"), "[CCCD]"),
    # Mobile: 0 or (+)84, then a 3/5/7/8/9 network digit and 8 more digits, optional separators.
    (re.compile(rf"(?<![\d+])(?:\+84|84|0){_SEP}[35789](?:{_SEP}\d){{8}}(?!\d)"), "[SĐT]"),
)


def redact_pii(text: str) -> str:
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text
