"""Remove personal identifiers from free text before it is stored, logged or sent to an LLM.

Amounts and head counts are legal facts, so redaction never touches a span that `quantity_spans` (built on
the same functions the rules read them with) recognises. Identifier patterns apply everywhere else.
"""

from __future__ import annotations

import re
import unicodedata

from forensics.semantic.money import quantity_spans
from forensics.semantic.parser import COUNTRIES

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
CARD = "[CARD]"
NAME = "[NAME]"
PLACEHOLDERS = (EMAIL, ACCOUNT, ID_CARD, PHONE, CARD, NAME)

# A person's name after an explicit label ("Ông Nguyễn Văn A", "khách hàng Trần Thị B", "Họ và tên: LÊ C"): one to
# four capitalised or all-caps words on the same line. Country names stay ("khách hàng Hàn Quốc", "sang Anh"): the
# cross-border rules read them; so does the province name "Bà Rịa".
_UPPER = "".join(c for c in map(chr, range(0x41, 0x1F00)) if c.isupper() and c.isalpha())
_LOWER = "".join(c for c in map(chr, range(0x61, 0x1F00)) if c.islower() and c.isalpha())
# A name word is capitalised or all caps ("Nguyễn VĂN AN", "chị HOA"). A role acronym right after the label is not
# a name and stays, and the name after it goes ("khách hàng VIP Nguyễn Văn B" -> "khách hàng VIP [NAME]").
_TITLE = rf"[{_UPPER}][{_LOWER}]*"
_CAPS = rf"[{_UPPER}]{{2,}}"
# A function word in caps after a label is emphasis, not a name: hiding it would drop a negation ("khách hàng CHƯA
# được mã hóa" must keep CHƯA, or the text reads as encrypted). Capitalised, it may be a name ("Ông Từ Văn An").
_FUNCTION = (
    "không|chưa|chẳng|đã|đang|sẽ|có|được|bị|đều|vẫn|cũng|phải|cần|là|và|hoặc|hay|nhưng|thì|mà|của|cho|với|tại|ở|"
    "từ|đến|theo|về|này|đó|rất|chỉ|luôn|xóa|hủy|gỡ|tắt|ngừng"
).upper()
_ROLE = r"(?:VIP|IT|HR|KH|NV|CEO|CFO|CTO|COO|KTT|GĐ|PGĐ)"
_NOT_A_NAME = rf"(?!(?i:{COUNTRIES}|việt nam|quốc|rịa)\b)(?!{_ROLE}\b)"
_LABELS = r"bà|ông|anh|chị|khách hàng|họ(?: và)? tên"


def _name_after(label: str, word: str) -> re.Pattern[str]:
    return re.compile(rf"\b({label}(?:{_ROLE}[ \t]+)?){_NOT_A_NAME}({word}(?:[ \t]+{word}){{0,3}})\b")


_NAME_LABELS = (
    # A form field ("Họ và tên: TỪ VĂN AN"): any capitalised or all-caps words.
    _name_after(rf"(?i:{_LABELS})[ \t]*:[ \t]*", rf"(?:{_TITLE}|{_CAPS})"),
    # A label in running text: capitalised words, or all-caps words other than function words.
    _name_after(
        r"(?:[Bb]à|[Ôô]ng|[Aa]nh|[Cc]hị|[Kk]hách hàng|[Hh]ọ(?: và)? tên)[ \t]+",
        rf"(?:{_TITLE}|(?!(?:{_FUNCTION})\b){_CAPS})",
    ),
    # A label in all caps means the text is all caps: only capitalised words can be told apart as a name
    # ("ÔNG Nguyễn Văn An"); "KHÁCH HÀNG CHUYỂN SANG NHẬT BẢN" keeps its words.
    _name_after(r"(?:BÀ|ÔNG|ANH|CHỊ|KHÁCH HÀNG|HỌ(?: VÀ)? TÊN)[ \t]+", rf"[{_UPPER}][{_LOWER}]+"),
)

_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+"), EMAIL),
    # Bank account: 8+ digits after an account keyword (6-digit "TK 131101" is a ledger account), possibly grouped,
    # with up to eight words between them ("tài khoản số", "STK là", "tài khoản ngân hàng Techcombank").
    (
        re.compile(
            rf"(?i)\b(STK|TK|số\s+tài\s+khoản|tài\s+khoản)((?:\s*:?\s*[^\d\s:]+){{0,8}}?\s*:?\s*)\d(?:{_SEP}\d){{7,29}}{_END}"
        ),
        rf"\1\2{ACCOUNT}",
    ),
    # Passport: a letter and 7-8 digits after its keyword.
    (re.compile(r"(?i)\b(hộ\s+chiếu|passport)((?:\s*:?\s*[^\d\s:]+){0,4}?\s*:?\s*)[A-Z]\d{7,8}\b"), rf"\1\2{ID_CARD}"),
    # Payment card: 13-19 digits, possibly grouped by spaces or dashes. Before the CCCD pattern, which would
    # otherwise take the last 12 digits and leave the prefix.
    (re.compile(rf"{_START}\d(?:[\s\-]?\d){{12,18}}{_END}"), CARD),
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
# Any other run of 9 or more digits (a personal tax code, an account written without its keyword) is treated as
# an identifier. Amounts and head counts the rules read are masked before this runs, so verdicts do not change.
_LONG_NUMBER = re.compile(rf"{_START}\d+(?:[\s.\-]\d+)*{_END}")
_LONG_NUMBER_DIGITS = 9
# "1.000.000.000.000" is a quantity written with thousands separators, not an identifier.
_THOUSANDS = re.compile(r"[1-9]\d{0,2}(?:\.\d{3})+")


def _long_number(m: re.Match[str]) -> str:
    number = m.group(0)
    if sum(c.isdigit() for c in number) < _LONG_NUMBER_DIGITS or _THOUSANDS.fullmatch(number):
        return number
    return ID_CARD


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
    # One form for every Vietnamese letter: keyboards that type "ệ" as "e" + combining marks would otherwise hide
    # every keyword from the reader. The redacted text, and so every evidence offset, is in this form.
    masked, kept = _mask_quantities(unicodedata.normalize("NFC", text))
    # Each pass can expose a neighbour: in "0912345678,0987654321" the second number starts after
    # "digit," and is only matched once the first has become a placeholder. Every change removes
    # digits, so this ends.
    while (redacted := _redact_once(masked)) != masked:
        masked = redacted
    masked = _LONG_NUMBER.sub(_long_number, masked)
    for pattern in _NAME_LABELS:
        masked = pattern.sub(rf"\g<1>{NAME}", masked)
    return _MASK.sub(lambda m: kept[ord(m.group(1)) - _MASK_BASE], masked)
