"""Semantic parsing: Vietnamese free text -> scenario + facts for the rule engine.

Two modes, reported to the caller as `extraction_mode`:
  - "keyword" (default): deterministic KeywordParser.
  - "llm" (TRUSTAGENT_LLM_EXTRACTION=true and a Gemini key): Gemini proposes scenario + facts as JSON,
    validated against the fact models in forensics.facts; any error or unknown field falls back to "keyword".

The parser only reports what the text says. A fact the text does not state is None; it is never guessed.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from fractions import Fraction

from pydantic import BaseModel, Field, ValidationError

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
from forensics.llm import LLMUnavailable, generate_json

from .money import find_amounts

logger = logging.getLogger(__name__)

# Scenario keywords so common in ordinary contracts that they must not pull a contract case elsewhere.
_GENERIC_KEYWORDS = frozenset(
    {"khách hàng", "người dùng", "nhân viên", "địa chỉ", "y tế", "hóa đơn điện tử", "bảo lãnh thanh toán"}
)
_NEGATED_BEFORE = re.compile(r"(?:không|chưa)\s+(?:có\s+)?(?:điều\s+khoản\s+)?$")
_PERCENT_RE = re.compile(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*%")
_PENALTY_FIGURE_RE = re.compile(r"phạt.{0,60}?(?:\d\s*%|\d\s*(?:tỷ|tỉ|triệu|tr\b|nghìn|ngàn|đồng|vnđ|vnd|đ\b))")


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


# ── Shared helpers ─────────────────────────────────────────────────────────

_NEGATIONS = frozenset({"không", "chưa", "thiếu", "chẳng"})
_MODALS = frozenset({"cần", "phải", "nên", "sẽ", "định", "muốn"})
_CLAUSE_BREAK = re.compile(r"[.,;:!?\n]|\b(?:nhưng|tuy nhiên|song)\b")


def _stated(text: str, keywords: list[str] | tuple[str, ...]) -> bool | None:
    """True if a keyword is affirmed, False if one is negated, None if none is mentioned.

    Negation is looked for in the six syllables before the keyword, inside the same clause
    ("chưa đánh giá tác động đến an ninh quốc gia"). A keyword
    under a modal ("cần đăng ký") states an intention, not a fact, so it is ignored.
    """
    verdict: bool | None = None
    for kw in keywords:
        for m in re.finditer(re.escape(kw), text):
            words = _CLAUSE_BREAK.split(text[max(0, m.start() - 60) : m.start()])[-1].split()[-6:]
            if _NEGATIONS.intersection(words):
                return False
            if not _MODALS.intersection(words):
                verdict = True
    return verdict


def _mentions(text: str, keywords: list[str] | tuple[str, ...]) -> bool:
    """For trigger facts: True only if a keyword is affirmed; not mentioned or negated is False."""
    return _stated(text, keywords) is True


def _int_after(text: str, *patterns: str) -> int | None:
    for pattern in patterns:
        m = re.search(pattern, text)
        if m:
            return int(next(g for g in m.groups() if g is not None))
    return None


_COUNT_RE = re.compile(
    r"(?<![\d.,])(\d+(?:[.,]\d{3})*)\s*(triệu|nghìn|ngàn)?\s*"
    r"(?:chủ thể|người dùng|khách hàng|nhân viên|bệnh nhân|học sinh|người|bản ghi|hồ sơ)"
)


def _count(text: str) -> int | None:
    m = _COUNT_RE.search(text)
    if not m:
        return None
    n = int(re.sub(r"[.,]", "", m.group(1)))
    return n * {"triệu": 10**6, "nghìn": 10**3, "ngàn": 10**3}.get(m.group(2) or "", 1)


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
    is_sensitive = _mentions(text, KeywordParser._SENSITIVE_KEYWORDS)
    is_breach = _mentions(text, _BREACH)
    count = _count(text)
    notice_days = _int_after(
        text, r"(?:thông báo|báo cho|báo)[^.\d]{0,40}?(?:sau|trong vòng|trong|mất)\s*(\d+)\s*ngày(?!\s*làm)"
    )
    notice_hours = _int_after(
        text,
        r"(?:thông báo|báo cho|báo)[^.\d]{0,40}?(?:sau|trong vòng|trong|mất)\s*(\d+)\s*(?:giờ|tiếng)",
        r"(\d+)\s*(?:giờ|tiếng)\s*(?:sau|mới|thì)?\s*(?:mới\s*)?(?:thông báo|báo)",
    )
    if notice_hours is None and notice_days is not None:
        notice_hours = notice_days * 24
    if notice_hours is None and re.search(r"(?:thông báo|báo)\s*ngay", text):
        notice_hours = 0
    dossier_days = _int_after(
        text,
        r"hồ sơ[^.\d]{0,50}?(?:sau|trong vòng|trong|mất)\s*(\d+)\s*ngày",
        r"(\d+)\s*ngày[^.\d]{0,30}?(?:mới\s*)?(?:nộp|gửi)\s*hồ sơ",
    )
    return DataProtectionFacts(
        is_sensitive_data=is_sensitive,
        has_access_control=_stated(
            text, ("phân quyền", "kiểm soát truy cập", "giới hạn truy cập", "quyền truy cập", "access control", "rbac")
        ),
        has_security_measures=_stated(
            text, ("biện pháp bảo mật", "mã hóa", "mã hoá", "encrypt", "aes", "tls", "tường lửa", "firewall")
        ),
        is_cross_border=_mentions(text, _DP_CROSS_BORDER),
        dossier_days=dossier_days,
        basic_subjects=None if is_sensitive else count,
        sensitive_subjects=count if is_sensitive else None,
        national_security_assessed=_stated(text, ("an ninh quốc gia",)),
        is_breach=is_breach,
        breach_location_or_biometric=is_breach and _mentions(text, _BIOMETRIC + _LOCATION),
        breach_notice_hours=notice_hours if is_breach else None,
        breach_retention_years=_int_after(
            text, r"(?:lưu|giữ)[^.\d]{0,30}?(\d+)\s*năm", r"(\d+)\s*năm[^.\d]{0,10}?(?:lưu|giữ)"
        ),
    )


def extract_data_law(text: str) -> DataLawFacts:
    """Facts for Decree 165/2025 (important and core data)."""
    return DataLawFacts(
        is_cross_border=_mentions(text, ("nước ngoài", "xuyên biên giới", "ra ngoài lãnh thổ", "cross-border")),
        is_important_data=_mentions(text, ("dữ liệu quan trọng",)),
        is_core_data=_mentions(text, ("dữ liệu cốt lõi",)),
        impact_assessed=_stated(text, ("đánh giá tác động",)),
        core_result_passed=_stated(text, ("kết quả đánh giá đạt", "đánh giá đạt")),
    )


def extract_bond(text: str) -> BondFacts:
    """Facts for Decree 200/2026 (private corporate bonds)."""
    offering = _mentions(text, ("phát hành", "chào bán", "riêng lẻ"))
    public_or_abroad = _mentions(text, ("ra công chúng", "thị trường quốc tế", "ra nước ngoài"))
    professional = _stated(text, ("chuyên nghiệp",))
    if professional is not False and _mentions(
        text, ("nhà đầu tư cá nhân", "nhỏ lẻ", "người dân", "bán rộng rãi", "không chuyên")
    ):
        professional = False
    return BondFacts(
        is_public_company=_mentions(text, ("công ty đại chúng",)),
        is_private_offering=offering and not public_or_abroad,
        is_convertible_or_warrant=_mentions(text, ("chuyển đổi", "chứng quyền")),
        has_audited_financials=_stated(text, ("kiểm toán", "audit")),
        professional_investors_only=professional,
        disclosure_days=_int_after(
            text,
            r"công bố[^.\d]{0,50}?(?:sau|trong vòng|trong|mất)\s*(\d+)\s*ngày",
            r"(\d+)\s*ngày[^.\d]{0,30}?(?:mới\s*)?công bố",
        ),
    )


def extract_tax_mgmt(text: str) -> TaxMgmtFacts:
    """Facts for Decree 252/2026 (tax administration: payment deadline)."""
    days_late = _int_after(
        text,
        r"(?:chậm|trễ|quá hạn|muộn)[^.\d]{0,25}?(\d+)\s*ngày",
        r"(\d+)\s*ngày\s*(?:chậm|trễ|quá hạn|sau hạn|sau thời hạn)",
    )
    if days_late is None and re.search(r"nộp[^.]{0,20}đúng (?:hạn|thời hạn)", text):
        days_late = 0
    paid_late = (
        True if days_late is None and _mentions(text, ("chậm nộp", "nộp chậm", "nộp trễ", "quá hạn nộp")) else None
    )
    return TaxMgmtFacts(
        is_tax_payment=_mentions(text, ("nộp thuế", "chậm nộp", "nộp chậm", "nợ thuế", "tiền thuế", "thời hạn nộp")),
        days_late=days_late,
        paid_late=paid_late,
    )


def extract_tax_register(text: str) -> TaxRegisterFacts:
    """Facts for Circular 90/2026 and Decree 252/2026 (tax registration)."""
    first = _mentions(text, ("lần đầu", "giấy phép", "thành lập", "giấy chứng nhận đăng ký"))
    late = _stated(text, ("trễ hạn", "quá hạn", "chậm đăng ký", "đăng ký muộn", "đăng ký trễ"))
    if late is None and re.search(r"đăng ký[^.]{0,20}đúng (?:hạn|thời hạn)", text):
        late = False
    return TaxRegisterFacts(
        is_foreign_supplier=_mentions(
            text,
            (
                "nhà cung cấp nước ngoài",
                "tổ chức nước ngoài",
                "công ty nước ngoài",
                "doanh nghiệp nước ngoài",
                "foreign supplier",
            ),
        ),
        all_revenue_withheld=_stated(
            text, ("khấu trừ, nộp thay", "khấu trừ và nộp thay", "nộp thay toàn bộ", "nộp thay")
        ),
        has_registered=_stated(text, ("đăng ký thuế", "mã số thuế", "mst", "đã đăng ký")),
        is_first_registration=first,
        registration_working_days=_int_after(text, r"(\d+)\s*ngày làm việc"),
        registration_calendar_days=_int_after(text, r"(?:sau|mất|trong)\s*(\d+)\s*ngày(?!\s*làm)"),
        registration_late=late,
    )


_PENALTY_FIGURE_IN_CLAUSE = 60


def extract_contract_penalty(text: str) -> ContractPenaltyFacts:
    """Facts for Article 301 of the 2005 Commercial Law (penalty cap).

    Contract value: the amount right after "trị giá"/"giá trị" (not "giá trị phần ... bị vi phạm"), else the
    first amount that is not a penalty figure. Penalty: every "phạt" clause that is not directly negated
    counts and the largest figure wins, so an over-cap clause is never hidden by a smaller one.
    """
    amounts = find_amounts(text)
    breached_anchor = re.search(r"(?:giá trị\s*)?phần[^.\d]{0,30}?bị vi phạm[^.\d]{0,15}?(?:trị giá|là|:)?", text)
    breached_amt = (
        next((a for a in amounts if breached_anchor.end() <= a.start <= breached_anchor.end() + 15), None)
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

    windows = [
        (m.end(), m.end() + _PENALTY_FIGURE_IN_CLAUSE)
        for m in re.finditer("phạt", text)
        if not _NEGATED_BEFORE.search(text, 0, m.start())
    ]
    penalty_amounts = [
        a for a in amounts if a not in (value_amt, breached_amt) and any(lo <= a.start <= hi for lo, hi in windows)
    ]
    pct_breached: list[Fraction] = []
    pct_contract: list[Fraction] = []
    for lo, hi in windows:
        for p in _PERCENT_RE.finditer(text, lo, hi):
            pct = Fraction(p.group(1).replace(",", "."))
            basis = text[p.end() : p.end() + 45]
            (pct_breached if re.search(r"phần[^.]{0,30}vi phạm|bị vi phạm", basis) else pct_contract).append(pct)
    if value_amt is None:
        value_amt = next((a for a in amounts if a not in penalty_amounts and a != breached_amt), None)

    value = value_amt.vnd if value_amt else None
    breached = breached_amt.vnd if breached_amt else None
    if breached is None and value is not None and re.search(r"toàn bộ (?:hợp đồng|nghĩa vụ)", text):
        breached = value
    penalty = max((a.vnd for a in penalty_amounts), default=None)
    if penalty is None and not pct_breached and not pct_contract and "phạt" in text and not windows:
        penalty = 0  # every penalty mention is negated: "không phạt", "không có điều khoản phạt"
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


@dataclass(frozen=True)
class ParseOutcome:
    scenario: ScenarioType
    facts: BaseModel | None
    extraction_mode: str  # "keyword" | "llm"
    llm_confidence: float | None = None


class _LLMAnswer(BaseModel):
    scenario_type: ScenarioType
    facts: dict = Field(default_factory=dict)
    confidence: float = Field(ge=0.0, le=1.0)


_KEYWORD = KeywordParser()

_LLM_SYSTEM = (
    "Bạn trích xuất dữ kiện từ mô tả hoạt động doanh nghiệp. KHÔNG kết luận tuân thủ hay vi phạm. "
    "Chỉ điền trường khi câu nói rõ; không chắc thì để null. Chỉ trả về một JSON object."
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
            'Trả về: {"scenario_type": "...", "facts": {...}, "confidence": 0.0-1.0}',
            f"Mô tả: {json.dumps(text, ensure_ascii=False)}",
        ]
    )


class SemanticParser:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def parse(self, text: str) -> ParseOutcome:
        if self._settings.llm_enabled:
            try:
                return self._parse_llm(text)
            except (LLMUnavailable, ValidationError, ValueError, TypeError, KeyError) as exc:
                logger.warning("LLM extraction failed (%s); using keyword parser", type(exc).__name__)
        return parse_keyword(text)

    def _parse_llm(self, text: str) -> ParseOutcome:
        answer = _LLMAnswer.model_validate(
            generate_json(_llm_prompt(text), self._settings, system_instruction=_LLM_SYSTEM)
        )
        if answer.scenario_type == ScenarioType.UNKNOWN:
            return ParseOutcome(ScenarioType.UNKNOWN, None, "llm", answer.confidence)
        facts = FACT_MODELS[answer.scenario_type].model_validate(answer.facts)  # unknown fields raise
        return ParseOutcome(answer.scenario_type, facts, "llm", answer.confidence)


def parse_keyword(text: str) -> ParseOutcome:
    lowered = text.lower()
    scenario = _KEYWORD.detect_scenario(lowered)
    extract = _EXTRACTORS.get(scenario)
    return ParseOutcome(scenario, extract(lowered) if extract else None, "keyword")
