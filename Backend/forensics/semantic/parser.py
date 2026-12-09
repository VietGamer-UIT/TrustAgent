"""Semantic parsing: Vietnamese free text -> scenario + facts for the rule engine.

Two modes, reported to the caller as `extraction_mode`:
  - "keyword" (default): deterministic KeywordParser.
  - "llm" (TRUSTAGENT_LLM_EXTRACTION=true and a Gemini key): Gemini proposes scenario + facts as JSON,
    validated against the fact models in forensics.facts; any error or unknown field falls back to "keyword".
    The proposal only fills facts the keyword parser left empty; where the two disagree the fact is dropped.
    The keyword facts travel with the result so the pipeline can refuse a "compliant" the keywords do not reach.

Every scenario the text names is checked, not only the first one (a contract that also processes biometric
data is judged on both).

The parser only reports what the text says. A fact the text does not state is None; it is never guessed.
"""

from __future__ import annotations

import json
import logging
import re
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import date
from fractions import Fraction
from typing import TypeVar

from pydantic import BaseModel, Field

from forensics.config import Settings
from forensics.facts import (
    FACT_MODELS,
    BondFacts,
    ContractPenaltyFacts,
    DataLawFacts,
    DataProtectionFacts,
    ScenarioType,
    TaxMgmtFacts,
    TaxRegisterFacts,
)
from forensics.llm import generate_json

from .money import Amount, find_amounts, find_counts

logger = logging.getLogger(__name__)

# Scenario keywords so common in ordinary contracts that they must not pull a contract case elsewhere.
_GENERIC_KEYWORDS = frozenset(
    {"khách hàng", "người dùng", "nhân viên", "địa chỉ", "y tế", "hóa đơn điện tử", "bảo lãnh thanh toán"}
)
_NEGATED_BEFORE = re.compile(r"(?:không|chưa)\s+(?:có\s+)?(?:điều\s+khoản\s+)?$")
_PERCENT_RE = re.compile(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(?:%|phần trăm\b)")
_PENALTY_FIGURE_RE = re.compile(
    r"phạt.{0,60}?(?:\d\s*%|\d\s*phần trăm|\d\s*(?:tỷ|tỉ|triệu|tr\b|nghìn|ngàn|đồng|vnđ|vnd|đ\b))"
)


_SENTENCE_BREAK = re.compile(r"\.(?:\s|$)|[;\n]")
# A fine from the state: an administrative sanction or late-payment interest, or a tax office or tax named
# close to the fine. A sentence that names the contract's own penalty ("phạt vi phạm", "phạt hợp đồng",
# "giá trị hợp đồng") is a contract penalty whatever else it says.
_STATE_FINE = re.compile(
    r"\bxử phạt\b|\bphạt hành chính\b|\bvi phạm hành chính\b|\bphạt chậm nộp\b|\btiền chậm nộp\b"
    r"|\bcơ quan\b.{0,30}\bphạt\b|\bthuế\b.{0,30}\bbị phạt\b|\bbị phạt\b.{0,30}\bthuế\b"
)
_CONTRACT_PENALTY_NAMED = re.compile(r"\bphạt (?:vi phạm|hợp đồng)\b|\bgiá trị hợp đồng\b")


def _contract_penalty_stated(text: str) -> bool:
    """A contractual penalty with a figure: "phạt vi phạm"/"phạt hợp đồng", or "phạt" in a sentence about the
    contract. A fine from the tax office ("nộp thuế chậm và bị phạt 20 triệu") is not a contract penalty."""
    for sentence in _SENTENCE_BREAK.split(text):
        if not _PENALTY_FIGURE_RE.search(sentence):
            continue
        if _CONTRACT_PENALTY_NAMED.search(sentence):
            return True
        if "hợp đồng" in sentence and not _STATE_FINE.search(sentence):
            return True
    return False


class KeywordParser:
    """
    Deterministic scenario detection and fact extraction (default mode, no API cost).

    A fact is True or False only when the text says so; otherwise it stays None and the rule engine
    asks for it. Trigger facts (is the activity described at all?) default to False.
    """

    # ── Từ khoá nhận diện kịch bản ────────────────────────────────────────

    _DP_KEYWORDS = [
        "vân tay",
        "khuôn mặt",
        "sinh trắc",
        "biometric",
        "fingerprint",
        "gps",
        "định vị",
        "location",
        "vị trí",
        "tài khoản ngân hàng",
        "lịch sử giao dịch",
        "sức khỏe",
        "bệnh án",
        "y tế",
        "hồ sơ y tế",
        "tôn giáo",
        "xu hướng tình dục",
        "dữ liệu cá nhân",
        "personal data",
        "gdpr",
        "pdpd",
        "mống mắt",
        "iris",
        "adn",
        "dna",
        "giọng nói",
        "lộ dữ liệu",
        "data breach",
        "rò rỉ",
        "bị tấn công",
        "bị hack",
        "mật khẩu",
        "cccd",
        "căn cước",
        "nghị định 356",
        # Dữ liệu cơ bản (Điều 3 NĐ356) — cũng thuộc phạm vi PDPD
        "họ tên",
        "số điện thoại",
        "sđt",
        "ngày sinh",
        "địa chỉ",
        "hình ảnh cá nhân",
        "tình trạng hôn nhân",
        "tài khoản số",
        "khách hàng",
        "người dùng",
        "nhân viên",
    ]

    _DATA_LAW_KEYWORDS = [
        "dữ liệu quan trọng",
        "dữ liệu cốt lõi",
        "trung tâm dữ liệu quốc gia",
        "luật dữ liệu",
        "nghị định 165",
        "nd 165",
        "lưu trữ nội địa",
        "data localization",
        "dữ liệu nhà nước",
        "quản trị dữ liệu",
        "data governance",
        "hạ tầng dữ liệu",
    ]

    _BOND_KEYWORDS = [
        "trái phiếu",
        "bond",
        "phát hành trái phiếu",
        "trái phiếu doanh nghiệp",
        "chào bán",
        "nhà đầu tư chuyên nghiệp",
        "bảo lãnh thanh toán",
        "nghị định 200",
        "nd 200",
        "thị trường trái phiếu",
    ]

    _TAX_MGMT_KEYWORDS = [
        "kê khai thuế",
        "nộp thuế",
        "đóng thuế",
        "hoàn thuế",
        "kiểm tra thuế",
        "thanh tra thuế",
        "nợ thuế",
        "chậm nộp thuế",
        "tiền thuế",
        "nộp chậm",
        "thuế thu nhập doanh nghiệp",
        "thuế gtgt",
        "nghị định 252",
        "nd 252",
        "luật quản lý thuế",
        "cơ quan thuế",
        "thuế tndn",
        "thuế tncn",
        "hóa đơn điện tử",
    ]

    _TAX_REGISTER_KEYWORDS = [
        "đăng ký thuế",
        "mã số thuế",
        "mst",
        "cấp mã số thuế",
        "thay đổi thông tin thuế",
        "chấm dứt mã số thuế",
        "thông tư 90",
        "tt 90",
        "nhà cung cấp nước ngoài",
        "sàn thương mại điện tử",
        "đăng ký mst",
        "khai thay",
        "nộp thay",
    ]

    _SENSITIVE_KEYWORDS = [
        "vân tay",
        "khuôn mặt",
        "sinh trắc",
        "biometric",
        "fingerprint",
        "mống mắt",
        "iris",
        "adn",
        "dna",
        "giọng nói",
        "gps",
        "định vị",
        "location",
        "vị trí địa lý",
        "tọa độ",
        "tài khoản ngân hàng",
        "lịch sử giao dịch",
        "thông tin tín dụng",
        "sức khỏe",
        "bệnh án",
        "hồ sơ y tế",
        "tôn giáo",
        "xu hướng tình dục",
        "thông tin tội phạm",
        "mật khẩu",
        "cccd",
        "căn cước công dân",
    ]

    # ── Detect scenario ────────────────────────────────────────────────────

    def detect_scenario(self, user_input: str) -> ScenarioType:
        text = user_input.lower()

        # A contract with a concrete penalty figure is a contract case unless the text names a more specific
        # field (bonds, tax, data). Generic words like "khách hàng" or "nhân viên" must not pull it elsewhere.
        is_contract = "hợp đồng" in text and "phạt" in text
        specific = [
            kw
            for kws in (
                self._TAX_REGISTER_KEYWORDS,
                self._TAX_MGMT_KEYWORDS,
                self._BOND_KEYWORDS,
                self._DATA_LAW_KEYWORDS,
                self._DP_KEYWORDS,
                self._SENSITIVE_KEYWORDS,
            )
            for kw in kws
            if kw not in _GENERIC_KEYWORDS
        ]
        if is_contract and _PENALTY_FIGURE_RE.search(text) and not any(kw in text for kw in specific):
            return ScenarioType.VN_CONTRACT_PENALTY

        # Ưu tiên kiểm tra từ khoá đặc trưng nhất trước
        if any(kw in text for kw in self._TAX_REGISTER_KEYWORDS):
            return ScenarioType.VN_TAX_REGISTER
        if any(kw in text for kw in self._TAX_MGMT_KEYWORDS):
            return ScenarioType.VN_TAX_MGMT
        if any(kw in text for kw in self._BOND_KEYWORDS):
            return ScenarioType.VN_BOND
        if any(kw in text for kw in self._DATA_LAW_KEYWORDS):
            return ScenarioType.VN_DATA_LAW
        if any(kw in text for kw in self._DP_KEYWORDS):
            return ScenarioType.VN_DATA_PROTECTION
        if is_contract:
            return ScenarioType.VN_CONTRACT_PENALTY

        return ScenarioType.UNKNOWN

    def detect_scenarios(self, user_input: str) -> list[ScenarioType]:
        """The primary scenario first, then every other scenario the text names with a specific keyword."""
        text = user_input.lower()
        found = [self.detect_scenario(text)]
        for scenario, keywords in (
            (ScenarioType.VN_TAX_REGISTER, self._TAX_REGISTER_KEYWORDS),
            (ScenarioType.VN_TAX_MGMT, self._TAX_MGMT_KEYWORDS),
            (ScenarioType.VN_BOND, self._BOND_KEYWORDS),
            (ScenarioType.VN_DATA_LAW, self._DATA_LAW_KEYWORDS),
            (ScenarioType.VN_DATA_PROTECTION, self._DP_KEYWORDS + self._SENSITIVE_KEYWORDS),
        ):
            if any(kw in text for kw in keywords if kw not in _GENERIC_KEYWORDS):
                found.append(scenario)
        if _contract_penalty_stated(text):
            found.append(ScenarioType.VN_CONTRACT_PENALTY)
        scenarios = list(dict.fromkeys(found))
        return [s for s in scenarios if s != ScenarioType.UNKNOWN] or [ScenarioType.UNKNOWN]


# ── Shared helpers ─────────────────────────────────────────────────────────

_NEGATIONS = frozenset({"không", "chưa", "thiếu", "chẳng"})
# A measure switched off is not in place, before or after it: "đã tắt mã hóa", "ngưng phân quyền",
# "mã hóa đã bị gỡ bỏ", "mã hóa tạm ngưng"; "vô hiệu hóa" is matched as a phrase.
_UNDONE = frozenset({"tắt", "ngừng", "ngưng", "dừng", "gỡ", "bỏ"})
# Words that may sit between a measure and its switching off: "mã hóa đã bị tắt", "mã hóa tạm ngưng".
_UNDONE_LEAD = frozenset({"đã", "bị", "tạm", "cũng", "đều", "vừa", "mới", "sau", "đó"})
# Intention or obligation: the activity may not have happened yet.
_INTENTIONS = frozenset({"cần", "phải", "nên", "sẽ", "muốn"})
# A condition: the clause describes a case, not an event ("phạt 20% nếu lộ dữ liệu").
_CONDITIONS = re.compile(r"\b(?:nếu|giả sử|trong trường hợp)\b")
# Event markers: something happened ("nên bị hack", "đã chuyển"); an intention word before them is "so", not "should".
_EVENT = frozenset({"bị", "đã"})
_CLAUSE_BREAK = re.compile(r"[.,;:!?\n]|\b(?:nhưng|tuy nhiên|song)\b")
# Negation words that do not negate the keyword: "không chỉ ... mà còn".
_NOT_A_NEGATION = re.compile(r"\b(?:không|chưa|chẳng)\s+(?:chỉ|những)\b")
# Readings too uncertain to call either way: "không ai ngoài admin ...", "không thể bị ...", "không cho ...".
_UNSURE_NEGATION = re.compile(r"\bkhông\s+(?:ai|người nào|bên nào|thể|cho|để)\b")
# Words a negation may follow and still negate the keyword: "phân quyền truy cập thì chưa có", including
# the nouns that complete a measure ("phân quyền truy cập còn thiếu").
_NEGATION_LEAD = frozenset(
    {"thì", "còn", "hiện", "vẫn", "đều", "cũng", "hoàn", "toàn", "là", "truy", "cập", "dữ", "liệu", "hệ", "thống"}
)
# Words between a negation and a trigger that show the negation belongs to another verb.
_SCOPE_BREAK = frozenset({"mà", "vì", "do", "nên", "rồi", "bị", "đã", "để"})

AFFIRMED, NEGATED, UNSURE, IGNORED = "affirmed", "negated", "unsure", "ignored"


# ── Evidence: where in the text each fact was read ─────────────────────────
#
# While extract_with_evidence runs, every reading helper notes the span it looked at (the clause around a
# keyword, the match of a number pattern) in _PENDING, and each extractor hands those spans to a fact with
# _fact(name, value). Outside extract_with_evidence nothing is recorded and _fact just returns the value.

Span = tuple[int, int]
T = TypeVar("T")
_PENDING: ContextVar[list[Span] | None] = ContextVar("_PENDING", default=None)
_SHEET: ContextVar[dict[str, list[Span]] | None] = ContextVar("_SHEET", default=None)
_SENTENCE_END = re.compile(r"[.;!?\n]")
# Clause ends for evidence: punctuation only, not "nhưng" (what follows it in the clause often turns the reading
# around: "nộp đúng hạn nhưng bị ngân hàng từ chối"). A dot or comma inside a number ("2.000", "2,5%") is not one.
_EVIDENCE_CLAUSE_END = re.compile(r"[;:!?\n]|[.,](?!\d)")


def _note(text: str, start: int, end: int) -> None:
    pending = _PENDING.get()
    if pending is None:
        return
    start, end = max(0, start), min(end, len(text))
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    if start < end:
        pending.append((start, end))


def _fact(name: str, value: T, *, like: tuple[str, ...] = ()) -> T:
    """Give the spans read since the last _fact to `name` (plus those of the facts in `like`); return value."""
    sheet, pending = _SHEET.get(), _PENDING.get()
    if sheet is not None and pending is not None:
        spans = sheet.setdefault(name, [])
        spans.extend(pending)
        pending.clear()
        for other in like:
            spans.extend(sheet.get(other, ()))
    return value


def _claim(name: str, *, like: tuple[str, ...] = ()) -> None:
    """_fact for a fact whose value is settled later from several readings."""
    _fact(name, None, like=like)


def _search(pattern: str | re.Pattern[str], text: str) -> re.Match[str] | None:
    """re.search that records the match as evidence."""
    m = re.search(pattern, text)
    if m:
        _note(text, m.start(), m.end())
    return m


def _note_clause(text: str, start: int, end: int, reading: str) -> None:
    """Record a keyword; for a negated or unsure reading, up to the end of the sentence, where the word that
    changed the reading may sit ("có mã hóa, nhưng từ tháng 5 đã tắt"). _clause_of widens it to its clause."""
    if reading in (NEGATED, UNSURE):
        tail = text[end : end + 160]
        cut = _SENTENCE_END.search(tail)
        end += cut.start() if cut else len(tail)
    _note(text, start, end)


def _clause_of(text: str, span: Span) -> Span:
    """The span widened to the clause around it: the person checking a fact sees the words that qualify it
    ("dự kiến nộp thuế đúng hạn", "phạt 60 triệu nhưng bên B chưa đồng ý"), not just the keyword or number."""
    start, end = span
    before = [m.end() for m in _EVIDENCE_CLAUSE_END.finditer(text, 0, start)]
    after = _EVIDENCE_CLAUSE_END.search(text, end)
    lo, hi = (before[-1] if before else 0), (after.start() if after else len(text))
    while lo < start and text[lo].isspace():
        lo += 1
    while hi > end and text[hi - 1].isspace():
        hi -= 1
    return lo, hi


def _reading(text: str, start: int, end: int, requirement: bool = True, span: int = 6) -> str:
    result = _read_mention(text, start, end, requirement, span)
    _note_clause(text, start, end, result)
    return result


def _read_mention(text: str, start: int, end: int, requirement: bool = True, span: int = 6) -> str:
    """How the mention text[start:end] is used: affirmed, negated, unsure, or ignored.

    Requirement facts (a measure in place: "phân quyền", "mã hóa", "kiểm toán") are read strictly: a
    negation, or a "tắt/ngừng/gỡ bỏ", among the six syllables before the mention negates it; so does a
    negation opening the rest of the clause ("phân quyền truy cập: chưa xây dựng", "mã hóa còn thiếu"); one
    further along may belong to another verb, so the reading is unsure; "đang" (in progress) and a question
    are unsure; an intention ("cần mã hóa") or a condition is ignored.

    Trigger facts (an activity: "chuyển ra nước ngoài", "bị hack") are read for whether it may have
    happened. A negation counts only when nothing between it and the mention moves it to another verb
    ("không lưu trong nước mà chuyển sang Singapore", "chưa vá lỗi nên bị hack"); a passive event keyword
    ("bị hack") is negated only right after the negation ("không bị hack"). A negation further back than
    six syllables, or an intention, makes it unsure. A condition ("nếu lộ dữ liệu") is ignored. `span` is
    how far back to look; a transfer often puts the verb far from the place.
    """
    before = _CLAUSE_BREAK.split(text[max(0, start - 15 * span) : start])[-1]
    if _CONDITIONS.search(before):
        return IGNORED
    if _UNSURE_NEGATION.search(before):
        return UNSURE
    words = _NOT_A_NEGATION.sub(" ", before).split()[-span:]
    near = words[-6:]
    phrase = " ".join(near)

    negation_at = max((i for i, w in enumerate(near) if w in _NEGATIONS), default=None)
    if negation_at is not None:
        between = near[negation_at + 1 :]
        if requirement:
            return NEGATED
        if text[start:end].startswith(("bị ", "đã ")) and between:
            return UNSURE
        if _SCOPE_BREAK.intersection(between):
            return UNSURE
        return NEGATED
    if requirement and (_UNDONE.intersection(near) or "vô hiệu" in phrase):
        return NEGATED
    if _NEGATIONS.intersection(words[:-6]):
        return IGNORED if requirement else UNSURE
    intention_at = max((i for i, w in enumerate(near) if w in _INTENTIONS), default=None)
    if intention_at is not None and not (
        _EVENT.intersection(near[intention_at + 1 :]) or text[start:end].startswith(("bị ", "đã "))
    ):
        return IGNORED if requirement else UNSURE
    if not requirement:
        return AFFIRMED
    if "đang" in near[-3:]:
        return UNSURE

    rest = text[end : end + 80]
    # "label: value" ("phân quyền truy cập: chưa"): the label may run a few more words past the keyword.
    lead = re.match(r"[^.,;:!?\n]{0,15}?\s*[:\-–=]\s*", rest)
    after = rest[lead.end() :] if lead else rest
    clause = _CLAUSE_BREAK.split(after, maxsplit=1)[0]
    # "về phân quyền truy cập, công ty chưa làm": the topic is stated, the verdict follows the comma.
    if near and near[-1] == "về":
        sentence = re.split(r"[.;!?\n]", after, maxsplit=1)[0]
        return NEGATED if _NEGATIONS.intersection(_NOT_A_NEGATION.sub(" ", sentence).split()) else AFFIRMED
    if re.match(r"[^.;\n]*?\bkhông\s*\?", after):
        return UNSURE
    tail = _NOT_A_NEGATION.sub(" ", clause)
    if _UNSURE_NEGATION.search(tail):
        return UNSURE
    tail_words = tail.split()
    for i, word in enumerate(tail_words):
        if word in _UNDONE or (word == "vô" and tail_words[i + 1 : i + 2] == ["hiệu"]):
            return NEGATED if all(w in _NEGATION_LEAD | _UNDONE_LEAD for w in tail_words[:i]) else UNSURE
        if word == "đang" and all(w in _NEGATION_LEAD for w in tail_words[:i]):
            return UNSURE  # "việc đánh giá tác động đang được thực hiện"
        if word in _NEGATIONS:
            if i and tail_words[i - 1] in ("để", "nên"):
                return AFFIRMED  # a purpose or result: "mã hóa dữ liệu để không bị lộ"
            if all(w in _NEGATION_LEAD for w in tail_words[:i]):
                return NEGATED
            return UNSURE
    return AFFIRMED


def _readings(text: str, keywords: list[str] | tuple[str, ...], requirement: bool = True, span: int = 6) -> set[str]:
    return {
        _reading(text, m.start(), m.end(), requirement, span)
        for kw in keywords
        for m in re.finditer(re.escape(kw), text)
    }


def _stated(text: str, keywords: list[str] | tuple[str, ...]) -> bool | None:
    """For requirement facts: False if any mention is negated, None if any is unsure or none is made, else True.

    Any negation wins, so an unmet requirement is never hidden by another sentence that sounds fine.
    """
    readings = _readings(text, keywords)
    if NEGATED in readings:
        return False
    if UNSURE in readings:
        return None
    return True if AFFIRMED in readings else None


def _mentions(text: str, keywords: list[str] | tuple[str, ...], span: int = 6) -> bool:
    """For trigger facts: True if any mention is affirmed or unsure, even when another is negated.

    "Trước đây không chuyển dữ liệu ra nước ngoài; từ tháng 3 đã chuyển ra nước ngoài" describes a
    transfer, so the checks for it apply. A trigger that may hold makes the engine ask rather than skip.
    Not mentioned, only negated, or only under a condition is False.
    """
    return bool({AFFIRMED, UNSURE} & _readings(text, keywords, requirement=False, span=span))


def _int_after(text: str, *patterns: str) -> int | None:
    for pattern in patterns:
        m = _search(pattern, text)
        if m:
            return int(next(g for g in m.groups() if g is not None))
    return None


def _count(text: str) -> int | None:
    counts = find_counts(text)
    if not counts:
        return None
    _note(text, counts[0].start, counts[0].end)
    return counts[0].value


_BIOMETRIC = ("vân tay", "khuôn mặt", "sinh trắc", "biometric", "fingerprint", "mống mắt", "iris", "giọng nói")
_LOCATION = ("gps", "định vị", "vị trí", "tọa độ", "location")
_DP_CROSS_BORDER = (
    "nước ngoài",
    "xuyên biên giới",
    "cross-border",
    "ra ngoài lãnh thổ",
    "offshore",
    "singapore",
    "aws",
    "azure",
    "gcp",
    "google cloud",
)
# A named foreign country after a word that places the data there ("máy chủ ở Mỹ", "đối tác Trung Quốc",
# "sang Mỹ hằng ngày"). A country name followed by a syllable that makes it a Vietnamese word or place is
# not a country: "mỹ phẩm", "Mỹ Đình", "Lào Cai", "Đức Trọng", "pháp luật", "nhật ký". "Anh" and "Nga" are
# common personal names, so only their long forms count.
COUNTRIES = (
    "mỹ|hoa kỳ|trung quốc|nhật bản|nhật|hàn quốc|singapore|ấn độ|thái lan|malaysia|indonesia|philippines|úc|"
    "châu âu|eu|vương quốc anh|nước anh|pháp|đức|hà lan|ireland|thụy sĩ|liên bang nga|nước nga|canada|"
    "hồng kông|đài loan|campuchia|lào"
)
_NOT_A_COUNTRY_AFTER = (
    "phẩm|đình|tho|thuật|lệ|hào|khê|xuyên|an|tân|phước|lộc|hạnh|hòa|hưng|thạnh|thuận|linh|nhân|nữ|vị|quan|"
    "cai|trọng|thọ|phổ|cơ|luật|lý|chế|định|ký|thực|quang|kiều|giang|sơn|hải|minh|tiến|nhật"
)
_FOREIGN_PLACE = re.compile(
    rf"\b(?:ở|tại|sang|qua|đến|tới|cho|của|đặt ở|đặt tại|đối tác|công ty|máy chủ|server|data center|"
    rf"trung tâm dữ liệu)\s+(?:đối tác\s+|công ty\s+|máy chủ\s+)?(?:{COUNTRIES})\b(?!\s+(?:{_NOT_A_COUNTRY_AFTER})\b)"
)


def _cross_border(text: str, keywords: tuple[str, ...]) -> bool:
    """Trigger fact: data leaves Việt Nam, by a keyword or a named foreign country, read like any trigger."""
    if _mentions(text, keywords, span=12):
        return True
    return any(
        _reading(text, m.start(), m.end(), requirement=False, span=12) == AFFIRMED
        for m in _FOREIGN_PLACE.finditer(text)
    )


_BREACH = (
    "lộ dữ liệu",
    "lộ thông tin",
    "rò rỉ",
    "data breach",
    "bị tấn công",
    "bị hack",
    "tấn công mạng",
    "sự cố bảo mật",
    "sự cố vi phạm",
    "bị xâm nhập",
    "đánh cắp dữ liệu",
    "mất dữ liệu",
)


# ── Fact extraction per scenario ───────────────────────────────────────────


def extract_data_protection(text: str) -> DataProtectionFacts:
    """Facts for Decree 356/2025 (personal data protection)."""
    is_sensitive = _fact("is_sensitive_data", _mentions(text, KeywordParser._SENSITIVE_KEYWORDS))
    is_breach = _fact("is_breach", _mentions(text, _BREACH))
    count = _fact("sensitive_subjects" if is_sensitive else "basic_subjects", _count(text))
    notice_days = _int_after(
        text,
        r"(?:thông báo|báo cho|báo)[^.\d]{0,40}?(?:sau|trong vòng|trong|mất)\s*(\d+)\s*ngày(?!\s*làm)",
        r"(\d+)\s*ngày\s*(?:sau|mới|thì)?\s*(?:mới\s*)?(?:thông báo|báo)",
    )
    notice_hours = _int_after(
        text,
        r"(?:thông báo|báo cho|báo)[^.\d]{0,40}?(?:sau|trong vòng|trong|mất)\s*(\d+)\s*(?:giờ|tiếng)",
        r"(\d+)\s*(?:giờ|tiếng)\s*(?:sau|mới|thì)?\s*(?:mới\s*)?(?:thông báo|báo)",
    )
    if notice_hours is None and notice_days is not None:
        notice_hours = notice_days * 24
    if notice_hours is None and _search(r"(?:thông báo|báo)\s*ngay", text):
        notice_hours = 0
    notice_hours = _fact("breach_notice_hours", notice_hours if is_breach else None)
    dossier_days = _fact(
        "dossier_days",
        _int_after(
            text,
            r"(?:nộp|gửi|lập)\s+hồ sơ[^.\d]{0,50}?(?:sau|trong vòng|trong|mất)\s*(\d+)\s*ngày",
            r"(\d+)\s*ngày[^.\d]{0,30}?(?:mới\s*)?(?:nộp|gửi|lập)\s*hồ sơ",
        ),
    )
    return DataProtectionFacts(
        is_sensitive_data=is_sensitive,
        has_access_control=_fact(
            "has_access_control",
            # Not bare "quyền truy cập": "nhân viên khác không có quyền truy cập" describes a restriction.
            _stated(text, ("phân quyền", "kiểm soát truy cập", "giới hạn truy cập", "access control", "rbac")),
        ),
        has_security_measures=_fact(
            "has_security_measures",
            _stated(text, ("biện pháp bảo mật", "mã hóa", "mã hoá", "encrypt", "aes", "tls", "tường lửa", "firewall")),
        ),
        is_cross_border=_fact("is_cross_border", _cross_border(text, _DP_CROSS_BORDER)),
        dossier_days=dossier_days,
        basic_subjects=None if is_sensitive else count,
        sensitive_subjects=count if is_sensitive else None,
        national_security_assessed=_fact("national_security_assessed", _stated(text, ("an ninh quốc gia",))),
        is_breach=is_breach,
        breach_location_or_biometric=_fact(
            "breach_location_or_biometric", is_breach and _mentions(text, _BIOMETRIC + _LOCATION)
        ),
        breach_notice_hours=notice_hours,
        breach_retention_years=_fact(
            "breach_retention_years",
            _int_after(text, r"(?:lưu|giữ)[^.\d]{0,30}?(\d+)\s*năm", r"(\d+)\s*năm[^.\d]{0,10}?(?:lưu|giữ)"),
        ),
    )


def extract_data_law(text: str) -> DataLawFacts:
    """Facts for Decree 165/2025 (important and core data)."""
    return DataLawFacts(
        is_cross_border=_fact(
            "is_cross_border",
            _cross_border(text, ("nước ngoài", "xuyên biên giới", "ra ngoài lãnh thổ", "cross-border")),
        ),
        is_important_data=_fact("is_important_data", _mentions(text, ("dữ liệu quan trọng",))),
        is_core_data=_fact("is_core_data", _mentions(text, ("dữ liệu cốt lõi",))),
        impact_assessed=_fact("impact_assessed", _stated(text, ("đánh giá tác động",))),
        core_result_passed=_fact("core_result_passed", _stated(text, ("kết quả đánh giá đạt", "đánh giá đạt"))),
    )


_RETAIL_BUYERS = re.compile(
    r"nhà đầu tư cá nhân(?!\s+chuyên nghiệp)|nhỏ lẻ|người dân|bán rộng rãi|không chuyên|không đủ điều kiện"
    r"|không phải (?:là )?nhà đầu tư chuyên nghiệp"
)
# Buyers outside the qualified classes: "và người thân của giám đốc", "và bạn bè", "bán cho các hộ gia đình".
_BUYER_NOUNS = (
    r"(?:người|cá nhân|công chúng|bạn|hộ|gia đình|khách|thành viên|đối tác|cổ đông|nhân viên|cán bộ"
    r"|nhà đầu tư(?![^,.;]{0,25}?(?:chuyên nghiệp|chiến lược)))\b"
)
_OTHER_BUYERS = re.compile(
    rf"\b(?:(?:và|cùng|cũng như|lẫn)\s+(?:cả\s+|một số\s+|các\s+)?|bán cho\s+(?:cả\s+|một số\s+|các\s+)?){_BUYER_NOUNS}"
)


def extract_bond(text: str) -> BondFacts:
    """Facts for Decree 200/2026 (private corporate bonds)."""
    offering = _mentions(text, ("phát hành", "chào bán", "riêng lẻ"))
    public_or_abroad = _mentions(text, ("ra công chúng", "thị trường quốc tế", "ra nước ngoài"))
    _claim("is_private_offering")
    professional = _stated(text, ("chuyên nghiệp",))
    strategic = _stated(text, ("nhà đầu tư chiến lược",))
    retail = any(
        _reading(text, m.start(), m.end(), requirement=False) in (AFFIRMED, UNSURE)
        for m in _RETAIL_BUYERS.finditer(text)
    )
    # Other buyers that may or may not qualify: the "only" facts cannot be True, and are not known to be False.
    other_buyers = _mentions(text, ("người lao động", "cán bộ", "nhân viên", "khách hàng")) or any(
        _reading(text, m.start(), m.end(), requirement=False) in (AFFIRMED, UNSURE)
        for m in _OTHER_BUYERS.finditer(text)
    )
    _claim("professional_investors_only")
    _claim("professional_or_strategic_only", like=("professional_investors_only",))
    if retail:
        professional = professional_or_strategic = False
    elif "cá nhân chuyên nghiệp" in text or other_buyers:
        # Điểm d khoản 1 Điều 9 lets individual professional investors buy some bonds; that case is not modelled.
        professional = professional_or_strategic = None
    elif professional is True or strategic is True:
        professional_or_strategic = True
    elif professional is False and strategic is False:
        professional_or_strategic = False
    else:
        professional_or_strategic = None
    return BondFacts(
        is_public_company=_fact("is_public_company", _mentions(text, ("công ty đại chúng",))),
        is_private_offering=_fact("is_private_offering", offering and not public_or_abroad),
        # "chuyển đổi số" (digital transformation) is not a convertible bond.
        is_convertible_or_warrant=_fact(
            "is_convertible_or_warrant",
            _mentions(text, ("trái phiếu chuyển đổi", "chuyển đổi thành cổ phiếu", "kèm chứng quyền", "chứng quyền")),
        ),
        has_audited_financials=_fact("has_audited_financials", _stated(text, ("kiểm toán", "audit"))),
        professional_investors_only=_fact("professional_investors_only", professional),
        professional_or_strategic_only=_fact("professional_or_strategic_only", professional_or_strategic),
        disclosure_days=_fact(
            "disclosure_days",
            _int_after(
                text,
                r"công bố[^.\d]{0,50}?(?:sau|trong vòng|trong|mất)\s*(\d+)\s*ngày",
                r"(\d+)\s*ngày[^.\d]{0,30}?(?:mới\s*)?công bố",
            ),
        ),
    )


_DATE = r"(\d{1,2})\s*(?:/|-|\s+tháng\s+)\s*(\d{1,2})(?:\s*(?:/|-|\s+năm\s+)\s*(\d{4}))?\b"
# "ngoại trừ thuế GTGT tháng 5", ", riêng thuế TNDN", ", trừ tháng 5"; not "đã trừ thuế đầu vào" or "khấu trừ".
_TAX_EXCEPTION = re.compile(r"\bngoại (?:trừ|lệ)\b|[,;]\s*(?:riêng|trừ)\b|\btrừ (?:tháng|quý|kỳ|khoản)\b")
_PAID_ON = re.compile(
    rf"(?<!hạn )\b(?:nộp|đóng)(?![^.,;\d]{{0,25}}?(?:tờ khai|hồ sơ))[^.,;\d]{{0,25}}?(?:ngày\s*)?{_DATE}"
)
_DUE_ON = re.compile(rf"\bhạn(?: nộp| chót)?[^.,;\d]{{0,25}}?(?:ngày\s*)?{_DATE}")


def _days_after(paid: re.Match[str], due: re.Match[str]) -> int | None:
    """Days from the deadline to the payment; a deadline in late December paid in January crosses the year."""
    try:
        if paid.group(3) and due.group(3):
            d1 = date(int(paid.group(3)), int(paid.group(2)), int(paid.group(1)))
            return (d1 - date(int(due.group(3)), int(due.group(2)), int(due.group(1)))).days
        delta = (
            date(2001, int(paid.group(2)), int(paid.group(1))) - date(2001, int(due.group(2)), int(due.group(1)))
        ).days
    except ValueError:
        return None
    if delta < -180:
        return delta + 365
    if delta > 180:
        return delta - 365
    return delta


def extract_tax_mgmt(text: str) -> TaxMgmtFacts:
    """Facts for Decree 252/2026 (tax administration: payment deadline)."""
    days_late = _int_after(
        text,
        r"(?:chậm|trễ|quá hạn|muộn)[^.\d]{0,25}?(\d+)\s*ngày",
        r"sau (?:thời )?hạn[^.\d]{0,10}?(\d+)\s*ngày",
        r"(\d+)\s*ngày\s*(?:chậm|trễ|quá hạn|sau hạn|sau thời hạn)",
    )
    late = days_late is not None and days_late > 0
    late = late or _mentions(
        text,
        (
            "chậm nộp",
            "nộp chậm",
            "nộp trễ",
            "nộp muộn",
            "quá hạn nộp",
            "nộp sau hạn",
            "nộp sau thời hạn",
            "đóng chậm",
            "đóng trễ",
            "đóng muộn",
        ),
    )
    # Dates: "nộp ngày 25/4, hạn là 20/4" is five days late.
    paid_on, due_on = _search(_PAID_ON, text), _search(_DUE_ON, text)
    if paid_on and due_on and paid_on.start(1) != due_on.start(1):
        delta = _days_after(paid_on, due_on)
        if delta is not None and delta > 0:
            late = True
            days_late = days_late if days_late is not None else delta
    # "nộp thuế TNCN cho nhân viên đúng hạn"; filing a return on time ("nộp tờ khai đúng hạn") is not paying.
    on_time = (
        _search(r"(?:nộp|đóng)(?![^.,;]{0,40}?(?:tờ khai|hồ sơ))[^.,;]{0,40}?đúng (?:hạn|thời hạn)", text) is not None
    )
    # "đúng hạn, ngoại trừ thuế GTGT tháng 5": an exception the text does not settle.
    if on_time and _search(_TAX_EXCEPTION, text):
        on_time = False
    # Tax not paid at all ("vẫn chưa nộp", "không nộp thuế"): "đúng hạn" elsewhere in the text says nothing.
    if _search(
        r"\b(?:chưa|không|vẫn chưa|chưa hề)\s+(?:đóng|nộp)\b(?!\s+(?:tờ khai|hồ sơ|chậm|trễ|muộn|sau|quá))", text
    ):
        on_time = False
    # Late wins over on time: "nộp thuế đúng hạn, riêng thuế GTGT tháng 5 nộp trễ" is a late payment.
    if days_late is None and on_time and not late:
        days_late = 0
    paid_late = _fact("paid_late", True if late else (False if on_time else None))
    days_late = _fact("days_late", days_late, like=("paid_late",))
    is_payment = _mentions(
        text, ("nộp thuế", "đóng thuế", "chậm nộp", "nộp chậm", "nợ thuế", "tiền thuế", "thời hạn nộp")
    )
    is_payment = is_payment or late or _search(r"\bthuế\b[^.,;()]{0,40}\bnộp\b", text) is not None
    is_payment = _fact("is_tax_payment", is_payment, like=("paid_late",) if late else ())
    return TaxMgmtFacts(is_tax_payment=is_payment, days_late=days_late, paid_late=paid_late)


def extract_tax_register(text: str) -> TaxRegisterFacts:
    """Facts for Circular 90/2026 and Decree 252/2026 (tax registration)."""
    # Khoản 3 Điều 6 NĐ 252 (10 working days) covers taxpayers registering directly with the tax office. An
    # enterprise with a business registration certificate registers through the one-stop mechanism (khoản 2)
    # and follows the business-registration deadline, so it is not this check's case.
    # "giấy phép kinh doanh" is what people call the business registration certificate.
    one_stop = _mentions(
        text,
        ("giấy chứng nhận đăng ký doanh nghiệp", "đăng ký doanh nghiệp", "giấy phép kinh doanh", "một cửa liên thông"),
    )
    # The cases of điểm a khoản 3: a licence to be set up and operate (a.1), no business registration (a.2),
    # a foreign contractor declaring directly (a.3). A building permit or a domestic contractor is not one.
    direct = _mentions(
        text,
        (
            "giấy phép thành lập",
            "giấy phép hoạt động",
            "quyết định thành lập",
            "nhà thầu nước ngoài",
            "nhà thầu phụ nước ngoài",
            "trực tiếp với cơ quan thuế",
            "không thuộc diện đăng ký kinh doanh",
            "khai trương hoạt động chi nhánh",
        ),
    )
    change = _mentions(text, ("thay đổi thông tin", "cập nhật thông tin", "đăng ký thay đổi", "bổ sung thông tin"))
    if one_stop or change:
        first = False  # the one-stop deadline, or a change of information, is not this check's case
    elif _mentions(text, ("lần đầu",)):
        first = True if direct else None
    else:
        # A licensed or foreign-contractor taxpayer may be registering for the first time without saying so.
        first = None if direct else False
    first = _fact("is_first_registration", first)
    late = _stated(text, ("trễ hạn", "quá hạn", "chậm đăng ký", "đăng ký muộn", "đăng ký trễ"))
    if late is None and _search(r"đăng ký[^.]{0,20}đúng (?:hạn|thời hạn)", text):
        late = False
    late = _fact("registration_late", late)
    return TaxRegisterFacts(
        is_foreign_supplier=_fact(
            "is_foreign_supplier",
            _mentions(
                text,
                (
                    "nhà cung cấp nước ngoài",
                    "tổ chức nước ngoài",
                    "công ty nước ngoài",
                    "doanh nghiệp nước ngoài",
                    "foreign supplier",
                ),
            ),
        ),
        all_revenue_withheld=_fact("all_revenue_withheld", _withheld_in_full(text)),
        has_registered=_fact("has_registered", _stated(text, ("đăng ký thuế", "mã số thuế", "mst", "đã đăng ký"))),
        is_first_registration=first,
        registration_working_days=_fact("registration_working_days", _int_after(text, r"(\d+)\s*ngày làm việc")),
        registration_calendar_days=_fact(
            "registration_calendar_days", _int_after(text, r"(?:sau|mất|trong)\s*(\d+)\s*ngày(?!\s*làm)")
        ),
        registration_late=late,
    )


def _withheld_in_full(text: str) -> bool | None:
    """The exemption needs "toàn bộ doanh thu" withheld; part of it is not enough, and plain "nộp thay" is unsure."""
    withheld = _stated(text, ("khấu trừ, nộp thay", "khấu trừ và nộp thay", "nộp thay"))
    if withheld is False:
        return False
    if _search(r"một phần|phần lớn|một số|chưa toàn bộ|không toàn bộ", text) and _mentions(text, ("nộp thay",)):
        return False  # only part of the revenue is withheld (checked before "một phần" makes the reading unsure)
    if withheld is None:
        return None
    # "toàn bộ doanh thu" itself, not "toàn bộ hợp đồng", and not narrowed ("từ quảng cáo", "trừ ...").
    whole = _search(r"toàn bộ doanh thu(?:\s+(?:phát sinh\s+)?tại việt nam)?", text)
    if (
        whole is None
        or re.match(r"\s+từ\b", text[whole.end() :])
        or re.search(r"(?<!khấu )\btrừ\b", text[whole.end() :])
    ):
        return None
    return True


_PENALTY_FIGURE_IN_CLAUSE = 60
# Percentages are read to the end of the clause, however long ("5% ... (mức này có thể điều chỉnh lên 12%)").
_PENALTY_CLAUSE_MAX = 240
# A rate that repeats ("0,5% mỗi ngày", "5% cho mỗi lần vi phạm") has no total the text states: leave it open.
_RECURRING = re.compile(
    r"[^.;,]{0,45}?(?:,\s*(?:tính|áp dụng|cộng)[^.;,]{0,20}?)?(?:\bmỗi\b|\btừng\b|\btheo (?:từng |số )?(?:ngày|lần|tuần|tháng)\b|\bmột ngày\b"
    r"|\btrên (?:mỗi )?ngày\b|\bcộng dồn\b|\b(?:hằng|hàng) (?:ngày|tuần|tháng)\b|/\s*(?:ngày|lần)\b|\bgấp\b)"
)
# A penalty clause ends at a sentence break or where damages start ("và bồi thường thiệt hại 200 triệu"). It
# does not end at "nhưng": "phạt 50 triệu, nhưng tái phạm là 150 triệu" still states a 150 million penalty.
_PENALTY_CLAUSE_END = re.compile(r"\.(?:\s|$)|[;\n]|\bbồi thường\b")
_PENALTY_TURN = re.compile(r"\b(?:nhưng|tuy nhiên)\b")
# A ceiling on the penalty ("nhưng không quá 100 triệu") is not the penalty itself.
_PENALTY_CAP = re.compile(r"\b(?:không quá|tối đa|không vượt quá)\s*(?:là\s*)?$")


_BREACHED_LINK = re.compile(r"\s*(?:(?:có\s+)?trị giá|là|bằng|:)?\s*")


def _before_turn(text: str, lo: int, hi: int) -> int:
    """After "nhưng" a penalty clause goes on only for a further penalty ("nhưng tái phạm là 150 triệu"), not for
    a cap or an unrelated sum ("nhưng bên mua đã tạm ứng 300 triệu"). A later "phạt" opens its own clause."""
    turn = _PENALTY_TURN.search(text, lo, hi)
    if turn and not re.search(r"tái phạm|phạt", text[turn.end() : hi]):
        return turn.start()
    return hi


def _contract_evidence(
    text: str,
    value_amt: Amount | None,
    breached_anchor: re.Match[str] | None,
    breached_amt: Amount | None,
    clauses: list[Span],
) -> None:
    """Evidence for the contract facts: the amounts picked, and every penalty clause read (with its figures and any
    repeating rate), or the negated penalty mentions when no clause counted."""
    _claim("breached_value_vnd")  # "toàn bộ hợp đồng", if that is how the breached part was read
    if breached_anchor:
        _note(text, breached_anchor.start(), breached_amt.end if breached_amt else breached_anchor.end())
    _claim("breached_value_vnd")
    if value_amt:
        _note(text, value_amt.start, value_amt.end)
    _claim("contract_value_vnd")
    for lo, hi in clauses:
        _note(text, lo - len("phạt"), hi)
    if not clauses:
        for m in re.finditer("phạt", text):
            _note(text, max(0, m.start() - 30), m.end())
    _claim("penalty_vnd")
    # The clauses speak to the percentage facts only when they hold a percentage.
    if any(_PERCENT_RE.search(text, lo, hi) for lo, hi in clauses):
        _claim("penalty_percent_of_breached", like=("penalty_vnd",))
        _claim("penalty_percent_of_contract", like=("penalty_vnd",))


def extract_contract_penalty(text: str) -> ContractPenaltyFacts:
    """Facts for Article 301 of the 2005 Commercial Law (penalty cap).

    Contract value: the amount right after "trị giá"/"giá trị" (not "giá trị phần ... bị vi phạm"), else the
    first amount that is not a penalty figure. Penalty: every "phạt" clause that is not directly negated
    counts and the largest figure wins, so an over-cap clause is never hidden by a smaller one.
    """
    amounts = find_amounts(text)
    breached_anchor = re.search(r"(?:giá trị\s*)?phần[^.\d]{0,30}?bị vi phạm", text)
    breached_amt = (
        # Only an amount right after the anchor or after "trị giá/là/:": in "5% giá trị phần bị vi phạm + 50 triệu"
        # the 50 million is a second penalty, not the breached value.
        next(
            (
                a
                for a in amounts
                if a.start >= breached_anchor.end() and _BREACHED_LINK.fullmatch(text[breached_anchor.end() : a.start])
            ),
            None,
        )
        if breached_anchor
        else None
    )
    value_amt = None
    for anchor in re.finditer(r"trị giá|giá trị", text):
        if breached_anchor and breached_anchor.start() <= anchor.start() < breached_anchor.end():
            continue
        value_amt = next((a for a in amounts if anchor.end() <= a.start <= anchor.end() + 25), None)
        if value_amt:
            break

    windows = []
    clauses = []  # the whole clause of each penalty mention, for percentages and repeating rates
    for m in re.finditer("phạt", text):
        if _NEGATED_BEFORE.search(text, 0, m.start()):
            continue
        clause_end = _PENALTY_CLAUSE_END.search(text, m.end(), m.end() + _PENALTY_CLAUSE_MAX)
        clause_hi = _before_turn(text, m.end(), clause_end.start() if clause_end else m.end() + _PENALTY_CLAUSE_MAX)
        clauses.append((m.end(), clause_hi))
        windows.append((m.end(), min(clause_hi, m.end() + _PENALTY_FIGURE_IN_CLAUSE)))
    penalty_amounts = [
        a
        for a in amounts
        if a not in (value_amt, breached_amt)
        and any(lo <= a.start <= hi for lo, hi in windows)
        and not _PENALTY_CAP.search(text, 0, a.start)
    ]
    pct_breached: list[Fraction] = []
    pct_contract: list[Fraction] = []
    for lo, hi in clauses:
        for p in _PERCENT_RE.finditer(text, lo, hi):
            pct = Fraction(p.group(1).replace(",", "."))
            basis = text[p.end() : p.end() + 45]
            (pct_breached if re.search(r"phần[^.]{0,30}vi phạm|bị vi phạm", basis) else pct_contract).append(pct)
    figures = [p.end() for lo, hi in clauses for p in _PERCENT_RE.finditer(text, lo, hi)]
    figures += [a.end for a in penalty_amounts]
    if any(_RECURRING.match(text, end) for end in figures):
        penalty_amounts, pct_breached, pct_contract = [], [], []
    if value_amt is None:
        value_amt = next(
            (
                a
                for a in amounts
                if a not in penalty_amounts and a != breached_amt and not _PENALTY_CAP.search(text, 0, a.start)
            ),
            None,
        )

    value = value_amt.vnd if value_amt else None
    breached = breached_amt.vnd if breached_amt else None
    if breached is None and value is not None and _search(r"toàn bộ (?:hợp đồng|nghĩa vụ)", text):
        breached = value
    penalty = max((a.vnd for a in penalty_amounts), default=None)
    if penalty is None and not pct_breached and not pct_contract and "phạt" in text and not windows:
        penalty = 0  # every penalty mention is negated: "không phạt", "không có điều khoản phạt"
    _contract_evidence(text, value_amt, breached_anchor, breached_amt, clauses)
    return ContractPenaltyFacts(
        contract_value_vnd=value,
        breached_value_vnd=breached,
        penalty_vnd=penalty,
        penalty_percent_of_breached=float(max(pct_breached)) if pct_breached else None,
        penalty_percent_of_contract=float(max(pct_contract)) if pct_contract and penalty is None else None,
    )


_EXTRACTORS = {
    ScenarioType.VN_DATA_PROTECTION: extract_data_protection,
    ScenarioType.VN_DATA_LAW: extract_data_law,
    ScenarioType.VN_BOND: extract_bond,
    ScenarioType.VN_TAX_MGMT: extract_tax_mgmt,
    ScenarioType.VN_TAX_REGISTER: extract_tax_register,
    ScenarioType.VN_CONTRACT_PENALTY: extract_contract_penalty,
}


# ── Parser front door ──────────────────────────────────────────────────────


def extract_with_evidence(scenario: ScenarioType, lowered: str) -> tuple[BaseModel, dict[str, tuple[Span, ...]]]:
    """The scenario's facts, and for each fact the spans of `lowered` it was read from (empty if none)."""
    sheet: dict[str, list[Span]] = {}
    sheet_token, pending_token = _SHEET.set(sheet), _PENDING.set([])
    try:
        facts = _EXTRACTORS[scenario](lowered)
    finally:
        _SHEET.reset(sheet_token)
        _PENDING.reset(pending_token)
    spans = {name: {_clause_of(lowered, span) for span in sheet.get(name, ())} for name in type(facts).model_fields}
    _attach_unread_clauses(lowered, {name: sheet.get(name, []) for name in spans}, spans)
    return facts, {name: tuple(sorted(found)) for name, found in spans.items()}


# Where a clause splits into parts that may say different things: before a conjunction, which stays with its part.
_EVIDENCE_JOINT = re.compile(r"\s+(?=(?:và|nhưng|song|còn|mà|rồi|tuy nhiên)\s)")
# A sentence that opens with a contrast or points back ("tính năng đó") qualifies facts read before it.
_OPENS_WITH_CONTRAST = re.compile(r"(?:tuy vậy|tuy nhiên|tuy thế|dù vậy|mặc dù vậy|thế nhưng|nhưng|song(?!\s+song))\b")
# How many sentences back a sentence that points back may reach: one sentence in between, not a whole page.
_REACH_BACK = 3
_POINTS_BACK = re.compile(r"\b(?:đó|này|ấy)\b")


def _attach_unread_clauses(text: str, read: dict[str, list[Span]], spans: dict[str, set[Span]]) -> None:
    """A part of a clause no fact was read from may qualify facts read near it ("có phân quyền và mã hóa, nhưng từ
    tháng 5 đã tắt cả hai và không chuyển ...", "... đã kiểm toán. Báo cáo đó bị thu hồi.", "Dù đã bị gỡ bỏ, mã hóa
    ..."), so the person confirming must see it. It joins the evidence of the facts read earlier in its sentence;
    failing that, of those read in the sentence just before (or, for a sentence that opens with a contrast or points
    back with "đó/này/ấy", the nearest earlier sentence with facts); failing that, later in its sentence, then in the
    next sentence. Only facts read directly count, so a run of unrelated sentences does not pile up in the evidence."""
    sentences = []  # per sentence: [(part, facts read in it)]
    for sentence in _pieces(text, _SENTENCE_BREAK, 0, len(text)):
        parts = [
            part
            for clause in _pieces(text, _EVIDENCE_CLAUSE_END, *sentence)
            for part in _pieces(text, _EVIDENCE_JOINT, *clause)
        ]
        sentences.append(
            [(p, {name for name, found in read.items() if any(s < p[1] and e > p[0] for s, e in found)}) for p in parts]
        )
    facts_of = [set().union(*(here for _, here in parts)) for parts in sentences]
    for i, parts in enumerate(sentences):
        previous = facts_of[i - 1] if i else set()
        if not previous and parts and _refers_back(text, parts[0][0][0], parts[-1][0][1]):
            # "... có mã hóa. Máy chủ ở Hà Nội. Tuy vậy, tính năng đó đã bị gỡ bỏ.": the nearest earlier facts.
            nearest = range(i - 1, max(i - _REACH_BACK, 0) - 1, -1)
            previous = next((facts_of[k] for k in nearest if facts_of[k]), set())
        for j, (part, here) in enumerate(parts):
            if here:
                continue
            earlier = set().union(*(h for _, h in parts[:j]))
            later = set().union(*(h for _, h in parts[j + 1 :]))
            following = facts_of[i + 1] if i + 1 < len(sentences) else set()
            for name in earlier or previous or later or following:
                spans[name].add(part)
    for name, found in spans.items():  # a part already inside a span the row shows adds nothing
        spans[name] = {a for a in found if not any(b != a and b[0] <= a[0] and a[1] <= b[1] for b in found)}


def _refers_back(text: str, lo: int, hi: int) -> bool:
    return bool(_OPENS_WITH_CONTRAST.match(text, lo, hi) or _POINTS_BACK.search(text, lo, hi))


def _pieces(text: str, breaks: re.Pattern[str], lo: int, hi: int) -> list[Span]:
    """text[lo:hi] cut at `breaks`, each piece without surrounding spaces; empty pieces dropped."""
    out, start = [], lo
    for m in [*breaks.finditer(text, lo, hi), None]:
        a, b = start, (m.start() if m else hi)
        while a < b and text[a].isspace():
            a += 1
        while b > a and text[b - 1].isspace():
            b -= 1
        if a < b:
            out.append((a, b))
        start = m.end() if m else hi
    return out


def lower_keeping_offsets(text: str) -> str:
    """text.lower(), except characters whose lower case is longer, so every offset still points at the same
    character of the original text ("İ".lower() is two code points)."""
    return "".join(low if len(low := c.lower()) == 1 else c for c in text)


@dataclass(frozen=True)
class ParseOutcome:
    scenario: ScenarioType
    facts: BaseModel | None
    extraction_mode: str  # "keyword" | "llm"
    llm_confidence: float | None = None
    # In LLM mode, the keyword parser's own facts: an LLM-only fact may not turn a result compliant.
    keyword_facts: BaseModel | None = None
    # Fact -> spans of the text the keyword parser read it from.
    evidence: dict[str, tuple[Span, ...]] = field(default_factory=dict)
    # Fact -> where the LLM's quote for it sits in the text, None when the quote is not in the text verbatim.
    llm_quotes: dict[str, Span | None] = field(default_factory=dict)


class _LLMAnswer(BaseModel):
    scenario_type: ScenarioType
    facts: dict = Field(default_factory=dict)
    confidence: float = Field(ge=0.0, le=1.0)


@dataclass(frozen=True)
class _Proposal:
    scenario: ScenarioType
    facts: BaseModel | None
    confidence: float
    quotes: dict[str, Span | None] = field(default_factory=dict)


_KEYWORD = KeywordParser()

_LLM_SYSTEM = (
    "Bạn trích xuất dữ kiện từ mô tả hoạt động doanh nghiệp. KHÔNG kết luận tuân thủ hay vi phạm. "
    "Chỉ điền trường khi câu nói rõ; không chắc thì để null. Mỗi trường đã điền kèm đoạn trích nguyên văn "
    "từ mô tả làm bằng chứng. Chỉ trả về một JSON object."
)


def _llm_prompt(text: str) -> str:
    schemas = {
        scenario.value: {name: info.description or "" for name, info in model.model_fields.items()}
        for scenario, model in FACT_MODELS.items()
    }
    return "\n".join(
        [
            f"Chọn scenario_type trong: {', '.join([*schemas, 'unknown'])}.",
            "Trường dữ kiện theo từng scenario (tên: ý nghĩa):",
            json.dumps(schemas, ensure_ascii=False),
            'Trả về: {"scenario_type": "...", "facts": {"<tên trường>": {"value": ..., "quote": "<trích nguyên văn>"}},'
            ' "confidence": 0.0-1.0}',
            f"Mô tả: {json.dumps(text, ensure_ascii=False)}",
        ]
    )


def _split_answer(facts: dict, text: str) -> tuple[dict, dict[str, Span | None]]:
    """Values and quote spans from {"field": {"value": v, "quote": q}}; a bare value has no quote. A quote that is
    not in the text verbatim, or shorter than two words (".", "có"), is no evidence."""
    values: dict = {}
    quotes: dict[str, Span | None] = {}
    for name, item in facts.items():
        if isinstance(item, dict) and set(item) <= {"value", "quote"} and "value" in item:
            values[name], quote = item["value"], item.get("quote")
        else:
            values[name], quote = item, None
        at = text.find(quote) if isinstance(quote, str) and len(quote.split()) >= 2 else -1
        quotes[name] = (at, at + len(quote)) if at >= 0 else None
    return values, quotes


class SemanticParser:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def parse(self, text: str) -> list[ParseOutcome]:
        """One outcome per scenario the text names; [UNKNOWN] when none."""
        proposal = self._propose(text) if self._settings.llm_enabled else None
        if proposal is None:
            return parse_keyword(text)
        lowered = lower_keeping_offsets(text)
        scenarios = _KEYWORD.detect_scenarios(lowered)
        if proposal.scenario != ScenarioType.UNKNOWN and proposal.scenario not in scenarios:
            scenarios = [s for s in scenarios if s != ScenarioType.UNKNOWN] + [proposal.scenario]
        outcomes = []
        for scenario in scenarios:
            if scenario == ScenarioType.UNKNOWN:
                outcomes.append(ParseOutcome(scenario, None, "llm", proposal.confidence))
                continue
            keyword_facts, evidence = extract_with_evidence(scenario, lowered)
            own = scenario == proposal.scenario
            facts = _merge(keyword_facts, proposal.facts) if own else keyword_facts
            quotes = proposal.quotes if own else {}
            outcomes.append(ParseOutcome(scenario, facts, "llm", proposal.confidence, keyword_facts, evidence, quotes))
        return outcomes

    def _propose(self, text: str) -> _Proposal | None:
        """Gemini's validated proposal, or None on any failure (bad JSON, unknown field, error, ...)."""
        try:
            answer = _LLMAnswer.model_validate(
                generate_json(_llm_prompt(text), self._settings, system_instruction=_LLM_SYSTEM)
            )
            values, quotes = _split_answer(answer.facts, text)
            facts = (
                None
                if answer.scenario_type == ScenarioType.UNKNOWN
                else FACT_MODELS[answer.scenario_type].model_validate(values)  # unknown fields raise
            )
        except Exception as exc:  # noqa: BLE001 - any doubt about the model's output means keyword mode
            logger.warning("LLM extraction failed (%s); using keyword parser", type(exc).__name__)
            return None
        return _Proposal(answer.scenario_type, facts, answer.confidence, quotes)


def _merge(keyword: BaseModel, proposal: BaseModel | None) -> BaseModel:
    """Keyword facts, with empty ones filled from the proposal; a fact the two disagree on is dropped."""
    if proposal is None:
        return keyword
    merged = keyword.model_dump()
    for name, offered in proposal.model_dump().items():
        if offered is None:
            continue
        if merged[name] is None:
            merged[name] = offered
        elif merged[name] != offered:
            merged[name] = None
    return type(keyword).model_validate(merged)


def parse_named(text: str, scenario: ScenarioType) -> ParseOutcome:
    """The keyword reading of a scenario the person named, whether or not the text's keywords point to it."""
    facts, evidence = extract_with_evidence(scenario, lower_keeping_offsets(text))
    return ParseOutcome(scenario, facts, "keyword", evidence=evidence)


def parse_keyword(text: str) -> list[ParseOutcome]:
    lowered = lower_keeping_offsets(text)
    outcomes = []
    for scenario in _KEYWORD.detect_scenarios(lowered):
        if scenario not in _EXTRACTORS:
            outcomes.append(ParseOutcome(scenario, None, "keyword"))
            continue
        facts, evidence = extract_with_evidence(scenario, lowered)
        outcomes.append(ParseOutcome(scenario, facts, "keyword", evidence=evidence))
    return outcomes
