"""Semantic parsing: Vietnamese free text -> scenario + typed facts for Z3.

Two modes, reported to the caller as `extraction_mode`:
  - "keyword" (default): deterministic KeywordParser.
  - "llm": Gemini proposes scenario + facts as JSON, validated against the Pydantic
    schemas; any error or invalid field falls back to "keyword".
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from fractions import Fraction

from pydantic import ValidationError

from forensics.config import Settings
from forensics.llm import LLMUnavailable, generate_json

from .money import find_amounts
from .schemas import (
    SCENARIO_MODELS,
    ParsedVNBond,
    ParsedVNContractPenalty,
    ParsedVNDataLaw,
    ParsedVNDataProtection,
    ParsedVNTaxMgmt,
    ParsedVNTaxRegister,
    ParseResult,
    ScenarioType,
)

logger = logging.getLogger(__name__)

# Float fields (billion / million VND) are capped so a absurd amount stays finite; the cap is far above any
# real figure, so comparisons against legal thresholds keep their meaning.
_FLOAT_CAP_VND = 10**30


def _scaled(vnd: int, unit: int) -> float:
    return min(vnd, _FLOAT_CAP_VND) / unit


def _amount_after(text: str, *patterns: str, window: int = 30) -> int | None:
    """First money amount within `window` characters after a keyword; patterns are tried in priority order."""
    amounts = find_amounts(text)
    for pattern in patterns:
        for m in re.finditer(pattern, text):
            hit = next((a.vnd for a in amounts if m.end() <= a.start <= m.end() + window), None)
            if hit is not None:
                return hit
    return None


# Scenario keywords so common in ordinary contracts that they must not pull a contract case elsewhere.
_GENERIC_KEYWORDS = frozenset(
    {"khách hàng", "người dùng", "nhân viên", "địa chỉ", "y tế", "hóa đơn điện tử", "bảo lãnh thanh toán"}
)
_NEGATED_BEFORE = re.compile(r"(?:không|chưa)\s+(?:có\s+)?(?:điều\s+khoản\s+)?$")
_PERCENT_RE = re.compile(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*%")
_PENALTY_FIGURE_RE = re.compile(r"phạt.{0,60}?(?:\d\s*%|\d\s*(?:tỷ|tỉ|triệu|tr\b|nghìn|ngàn|đồng|vnđ|vnd|đ\b))")


class KeywordParser:
    """
    Deterministic keyword/regex fact extraction (default mode, no API cost).

    Anti-hallucination:
    - Chỉ set True khi từ khoá xuất hiện RÕ RÀNG trong câu
    - Mọi trường mặc định = False / 999 (worst-case)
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

    # ── Parse từng kịch bản ───────────────────────────────────────────────

    def parse_vn_data_protection(self, user_input: str) -> ParsedVNDataProtection:
        """NghiDinh_356_2025_PDPD.md — Bảo vệ dữ liệu cá nhân."""
        text = user_input.lower()

        is_sensitive = any(kw in text for kw in self._SENSITIVE_KEYWORDS)
        data_type_biometric = any(
            kw in text
            for kw in [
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
            ]
        )
        data_type_location = any(
            kw in text
            for kw in [
                "gps",
                "định vị",
                "location",
                "vị trí",
                "tọa độ",
            ]
        )

        # Anti-hallucination: chỉ True khi có từ khoá TÍCH CỰC, không có từ khoá PHỦ ĐỊNH
        _negative = ["chưa", "không có", "thiếu", "chưa thiết lập", "chưa có", "không thiết lập"]

        def _has_negative_before(kws: list[str]) -> bool:
            return any(
                any(neg in text[max(0, text.find(kw) - 20) : text.find(kw)] for neg in _negative)
                for kw in kws
                if kw in text
            )

        _access_kws = ["phân quyền", "access control", "rbac", "giới hạn truy cập", "quyền truy cập"]
        _access_positive = any(kw in text for kw in _access_kws)
        _access_negated = _has_negative_before(_access_kws)
        has_access_ctrl = _access_positive and not _access_negated

        _sec_kws = ["mã hóa", "encrypt", "aes", "tls", "ssl", "firewall", "bảo mật", "security measures"]
        has_security = any(kw in text for kw in _sec_kws)

        is_cross_border = any(
            kw in text
            for kw in [
                "aws",
                "azure",
                "gcp",
                "google cloud",
                "máy chủ nước ngoài",
                "offshore",
                "nước ngoài",
                "cross-border",
                "singapore",
                "chuyển ra nước ngoài",
                "lưu trữ nước ngoài",
                "server nước ngoài",
            ]
        )

        # Số ngày nộp hồ sơ — nhiều pattern hơn
        dossier_days = 999
        day_match = re.search(r"(?:sau|trong|nộp hồ sơ sau|hồ sơ sau)\s*(\d+)\s*ngày", text) or re.search(
            r"(\d+)\s*ngày\s*(?:sau|kể từ|từ khi|nộp|hồ sơ)", text
        )
        if day_match:
            dossier_days = int(day_match.group(1))
        elif any(kw in text for kw in ["đã nộp hồ sơ", "nộp đúng hạn", "đã hoàn thành hồ sơ", "nộp ngay"]):
            dossier_days = 0

        # Số bản ghi
        basic_count = 0
        sensitive_count = 0
        count_matches = re.findall(r"([\d,\.]+)\s*(?:bản ghi|người dùng|khách hàng|nhân viên|record|user|người)", text)
        if count_matches:
            counts = [
                int(m.replace(",", "").replace(".", ""))
                for m in count_matches
                if m.replace(",", "").replace(".", "").isdigit()
            ]
            if counts:
                if is_sensitive:
                    sensitive_count = counts[0]
                else:
                    basic_count = counts[0]

        ns_assessed = any(
            kw in text
            for kw in [
                "đánh giá an ninh quốc gia",
                "national security assessment",
                "an ninh quốc gia",
            ]
        )

        is_breach = any(
            kw in text
            for kw in [
                "lộ dữ liệu",
                "rò rỉ",
                "data breach",
                "bị tấn công",
                "bị hack",
                "mất dữ liệu",
                "tấn công mạng",
                "unauthorized access",
                "sự cố bảo mật",
                "bị xâm nhập",
                "đánh cắp dữ liệu",
            ]
        )

        notice_hours = 999
        if is_breach:
            # Pattern: "thông báo sau X giờ" hoặc "X giờ sau đó thông báo"
            hour_match = re.search(
                r"(?:thông báo sau|sau|báo cáo sau)\s*(\d+)\s*(?:giờ|tiếng|hours?)", text
            ) or re.search(r"(\d+)\s*(?:giờ|tiếng|hours?)\s*(?:sau|thông báo|notify|report)", text)
            if hour_match:
                notice_hours = int(hour_match.group(1))
            elif any(kw in text for kw in ["thông báo ngay", "thông báo trong vòng 24", "báo ngay"]):
                notice_hours = 24

        retention_match = re.search(
            r"(\d+)\s*năm\s*(?:lưu|giữ|bảo quản|retain|lưu trữ)"
            r"|(?:lưu trữ|giữ|lưu)\s*(?:trong|tối thiểu)?\s*(\d+)\s*năm",
            text,
        )
        if retention_match:
            retention_years = int(retention_match.group(1) or retention_match.group(2))
        else:
            retention_years = 0

        return ParsedVNDataProtection(
            is_sensitive_data=is_sensitive,
            data_type_location=data_type_location,
            data_type_biometric=data_type_biometric,
            has_access_control=has_access_ctrl,
            has_security_measures=has_security,
            is_cross_border=is_cross_border,
            dossier_submitted_days=dossier_days,
            basic_record_count=basic_count,
            sensitive_record_count=sensitive_count,
            national_security_assessed=ns_assessed,
            is_breach=is_breach,
            breach_notice_hours=notice_hours,
            breach_retention_years=retention_years,
            description=user_input[:150],
            confidence=0.75,
            raw_input=user_input,
        )

    def parse_vn_data_law(self, user_input: str) -> ParsedVNDataLaw:
        """NghiDinh_165_2025.md — Luật Dữ liệu."""
        text = user_input.lower()
        return ParsedVNDataLaw(
            is_important_data=any(
                kw in text
                for kw in [
                    "dữ liệu quan trọng",
                    "dữ liệu cốt lõi",
                    "hạ tầng quan trọng",
                    "an ninh quốc gia",
                ]
            ),
            is_core_data="dữ liệu cốt lõi" in text,
            is_stored_domestically=any(
                kw in text
                for kw in [
                    "lưu tại việt nam",
                    "máy chủ trong nước",
                    "data center việt nam",
                    "lưu nội địa",
                ]
            ),
            has_data_governance=any(
                kw in text
                for kw in [
                    "quản trị dữ liệu",
                    "data governance",
                    "chính sách dữ liệu",
                ]
            ),
            has_audit_mechanism=any(
                kw in text
                for kw in [
                    "kiểm toán",
                    "audit",
                    "nhật ký",
                    "log hệ thống",
                ]
            ),
            is_shared_to_foreign=any(
                kw in text
                for kw in [
                    "chia sẻ nước ngoài",
                    "cung cấp cho nước ngoài",
                    "foreign",
                    "quốc tế",
                ]
            ),
            foreign_share_approved=any(
                kw in text
                for kw in [
                    "đã được phê duyệt",
                    "được chấp thuận",
                    "có giấy phép",
                ]
            ),
            description=user_input[:150],
            confidence=0.75,
            raw_input=user_input,
        )

    def parse_vn_bond(self, user_input: str) -> ParsedVNBond:
        """NghiDinh_200_2026.md — Trái phiếu doanh nghiệp."""
        text = user_input.lower()
        amounts = find_amounts(text)
        amount = _scaled(amounts[0].vnd, 10**9) if amounts else 0.0

        disc_match = re.search(r"(\d+)\s*ngày\s*(?:sau|công bố|thông báo)", text)
        disc_days = int(disc_match.group(1)) if disc_match else 999

        # Anti-hallucination: kiểm tra phủ định trước khi set True
        _negative = ["chưa", "không", "thiếu", "chưa được", "chưa có"]

        def _has_neg(kws: list[str]) -> bool:
            return any(
                any(neg in text[max(0, text.find(kw) - 15) : text.find(kw)] for neg in _negative)
                for kw in kws
                if kw in text
            )

        _audit_kws = ["kiểm toán", "audit", "bctc"]
        _audit_positive = any(kw in text for kw in _audit_kws)
        _audit_negated = _has_neg(_audit_kws)
        has_audited = _audit_positive and not _audit_negated

        return ParsedVNBond(
            is_issuance=any(kw in text for kw in ["phát hành", "chào bán", "issuance"]),
            is_domestic=not any(kw in text for kw in ["quốc tế", "international", "nước ngoài"]),
            has_audited_financial=has_audited,
            meets_equity_requirement=any(
                kw in text for kw in ["đủ vốn", "vốn chủ sở hữu đáp ứng", "đáp ứng điều kiện vốn"]
            ),
            has_payment_guarantee=any(kw in text for kw in ["bảo lãnh", "tài sản đảm bảo", "guarantee"]),
            disclosure_done=any(kw in text for kw in ["đã công bố", "công bố thông tin", "disclosure"]),
            disclosure_days=disc_days,
            sold_to_professional_investors_only=any(
                kw in text
                for kw in [
                    "nhà đầu tư chuyên nghiệp",
                    "professional investor",
                ]
            ),
            issuance_amount_billion_vnd=amount,
            description=user_input[:150],
            confidence=0.75,
            raw_input=user_input,
        )

    def parse_vn_tax_mgmt(self, user_input: str) -> ParsedVNTaxMgmt:
        """NghiDinh_252_2026.md — Quản lý Thuế."""
        text = user_input.lower()

        tax_type = "other"
        if any(kw in text for kw in ["thuế tndn", "thuế thu nhập doanh nghiệp"]):
            tax_type = "income_tax"
        elif any(kw in text for kw in ["thuế gtgt", "thuế giá trị gia tăng", "vat"]):
            tax_type = "vat"
        elif any(kw in text for kw in ["thuế tncn", "thu nhập cá nhân", "personal income"]):
            tax_type = "personal_income"
        elif any(kw in text for kw in ["xuất khẩu", "nhập khẩu", "hải quan", "customs"]):
            tax_type = "export_import"

        overdue_match = re.search(
            r"(\d+)\s*ngày\s*(?:chậm|quá hạn|trễ)"
            r"|(?:chậm|trễ|quá hạn)\s*(\d+)\s*ngày",
            text,
        )
        if overdue_match:
            days_overdue = int(overdue_match.group(1) or overdue_match.group(2))
        else:
            days_overdue = 0

        def parse_vietnamese_tax_amounts(t: str) -> tuple[float, float]:
            refund = _amount_after(t, "hoàn thuế", "đề nghị hoàn", r"hoàn(?!\s*(?:thành|tất|toàn|chỉnh))")
            debt = _amount_after(t, "nợ thuế", "nợ chưa thanh toán", "chưa thanh toán", "nợ")
            return (_scaled(refund, 10**6) if refund else 0.0, _scaled(debt, 10**6) if debt else 0.0)

        refund_amt, debt_amt = parse_vietnamese_tax_amounts(text)

        return ParsedVNTaxMgmt(
            tax_type=tax_type,
            declaration_on_time=any(kw in text for kw in ["kê khai đúng hạn", "nộp đúng hạn kê khai"]),
            payment_on_time=any(kw in text for kw in ["nộp đúng hạn", "thanh toán đúng hạn"]) and days_overdue == 0,
            days_overdue=days_overdue,
            is_refund_request=any(kw in text for kw in ["hoàn thuế", "refund", "xin hoàn"]),
            refund_amount_million_vnd=refund_amt,
            under_inspection=any(kw in text for kw in ["kiểm tra thuế", "thanh tra thuế", "đang bị kiểm tra"]),
            has_tax_debt=any(kw in text for kw in ["nợ thuế", "chậm nộp", "tax debt"]) or debt_amt > 0,
            tax_debt_million_vnd=debt_amt,
            description=user_input[:150],
            confidence=0.75,
            raw_input=user_input,
        )

    def parse_vn_tax_register(self, user_input: str) -> ParsedVNTaxRegister:
        """ThongTu_90_2026_DangKyThue.md — Đăng ký Thuế."""
        text = user_input.lower()

        action_type = "register"
        if any(kw in text for kw in ["cập nhật", "thay đổi thông tin", "update"]):
            action_type = "update"
        elif any(kw in text for kw in ["tạm ngừng", "suspend"]):
            action_type = "suspend"
        elif any(kw in text for kw in ["chấm dứt", "terminate", "đóng mst"]):
            action_type = "terminate"
        elif any(kw in text for kw in ["nhà cung cấp nước ngoài", "foreign supplier", "ncc nước ngoài"]):
            action_type = "foreign_supplier"

        overdue_match = re.search(r"(\d+)\s*ngày\s*(?:chậm|quá hạn|trễ)\s*(?:đăng ký)?", text)
        days_overdue = int(overdue_match.group(1)) if overdue_match else 0

        # Phát hiện nhà cung cấp nước ngoài / sàn TMĐT
        is_foreign_supplier = any(
            kw in text
            for kw in [
                "nhà cung cấp nước ngoài",
                "foreign supplier",
                "ncc ngoại",
                "shopee",
                "tiktok",
                "facebook",
                "google",
                "netflix",
                "amazon",
                "nền tảng số nước ngoài",
                "công ty nước ngoài",
            ]
        )
        is_ecommerce_platform = any(
            kw in text
            for kw in [
                "sàn tmđt",
                "sàn thương mại điện tử",
                "e-commerce platform",
                "khai thay",
                "shopee",
                "tiktok shop",
                "lazada",
            ]
        )

        # Xác định has_tax_code:
        # - "cần đăng ký", "đang đăng ký", "nộp hồ sơ đăng ký", "tiến hành đăng ký"
        #   → Tuân thủ đúng quy trình = có MST (đang trong quá trình hợp lệ)
        # - "chưa có mst", "chưa đăng ký", "không đăng ký", "từ chối đăng ký"
        #   → Vi phạm = không có MST
        # - "đã có mst", "có mã số thuế" → đã có rồi
        violation_keywords = [
            "chưa có mst",
            "chưa đăng ký",
            "không đăng ký",
            "từ chối đăng ký",
            "bỏ qua đăng ký",
            "không có mã số thuế",
        ]
        compliance_keywords = [
            "cần đăng ký",
            "đang đăng ký",
            "nộp hồ sơ đăng ký",
            "tiến hành đăng ký",
            "thực hiện đăng ký",
            "đăng ký mã số thuế",
            "đã có mst",
            "có mã số thuế",
            "mst hiện tại",
        ]

        if any(kw in text for kw in violation_keywords) or days_overdue > 0:
            has_tax_code = False  # Vi phạm rõ ràng
        elif any(kw in text for kw in compliance_keywords):
            has_tax_code = True  # Đang tuân thủ quy trình
        else:
            has_tax_code = any(kw in text for kw in ["đã có mst", "có mã số thuế", "mst hiện tại"])

        return ParsedVNTaxRegister(
            action_type=action_type,
            has_tax_code=has_tax_code,
            is_foreign_supplier=is_foreign_supplier,
            is_ecommerce_platform=is_ecommerce_platform,
            registration_days_overdue=days_overdue,
            update_on_time=any(kw in text for kw in ["cập nhật đúng hạn", "thay đổi đúng hạn"]) and days_overdue == 0,
            description=user_input[:150],
            confidence=0.75,
            raw_input=user_input,
        )

    def parse_vn_contract_penalty(self, user_input: str) -> ParsedVNContractPenalty:
        """LuatThuongMai_2005_Dieu301.md — penalty cap (8%).

        Value: the amount right after "trị giá"/"giá trị", else the first amount that is not a penalty figure.
        Penalty: the largest figure (amount, or percentage of the value) within 60 characters after any
        "phạt" that is not directly negated.
        """
        text = user_input.lower()
        amounts = find_amounts(text)
        anchor = re.search(r"trị giá|giá trị", text)
        value_amt = next((a for a in amounts if anchor.end() <= a.start <= anchor.end() + 25), None) if anchor else None

        # Every "phạt" clause that is not negated right before it counts ("không phạt nếu bất khả kháng"
        # does not cancel "phạt 20%"). The largest figure decides, so an over-cap clause is never hidden.
        windows = [
            (m.end(), m.end() + 60) for m in re.finditer("phạt", text) if not _NEGATED_BEFORE.search(text, 0, m.start())
        ]
        penalty_amounts = [a for a in amounts if a != value_amt and any(lo <= a.start <= hi for lo, hi in windows)]
        percents = [
            Fraction(p.group(1).replace(",", ".")) for lo, hi in windows for p in _PERCENT_RE.finditer(text, lo, hi)
        ]

        if value_amt is None:
            value_amt = next((a for a in amounts if a not in penalty_amounts), None)
        value = value_amt.vnd if value_amt else 0
        candidates = [a.vnd for a in penalty_amounts] + [int(value * p / 100) for p in percents]
        penalty = max(candidates, default=0)
        return ParsedVNContractPenalty(
            contract_value_vnd=value,
            penalty_amount_vnd=penalty,
            description=user_input[:150],
            confidence=0.75,
            raw_input=user_input,
        )

    _LAW_BY_SCENARIO = {
        "vn_bond": ("Nghị định 200/2026/NĐ-CP (Trái phiếu doanh nghiệp)", "Phát hành / giao dịch trái phiếu"),
        "vn_tax_register": ("Thông tư 90/2026/TT-BTC (Đăng ký thuế)", "Đăng ký / thay đổi mã số thuế"),
        "vn_tax_mgmt": ("Nghị định 252/2026/NĐ-CP (Quản lý thuế)", "Kê khai / nộp / hoàn thuế"),
        "vn_data_law": ("Nghị định 165/2025/NĐ-CP (Luật Dữ liệu)", "Xử lý / lưu trữ / chia sẻ dữ liệu quan trọng"),
        "vn_data_protection": ("Nghị định 356/2025/NĐ-CP (Bảo vệ dữ liệu cá nhân)", "Xử lý dữ liệu cá nhân"),
        "vn_contract_penalty": ("Điều 301 Luật Thương mại 2005 (Mức phạt vi phạm)", "Điều khoản phạt hợp đồng"),
    }

    def explain_result(self, original_request: str, status: str, violations: list, scenario: str = "unknown") -> str:
        """Tạo báo cáo Audit Trail bằng tiếng Việt (không dùng ANSI — dành cho UI web)."""
        law_ref, scenario_label = self._LAW_BY_SCENARIO.get(
            scenario, ("Chưa xác định văn bản áp dụng", "Hoạt động doanh nghiệp cần kiểm chứng pháp lý")
        )
        is_compliant = status == "SAT"
        if status not in ("SAT", "UNSAT"):
            return "\n".join(
                [
                    "🛡️ TRUSTAGENT — BÁO CÁO KIỂM CHỨNG",
                    "",
                    "1) Thông tin hoạt động",
                    f"   • Nội dung: {scenario_label}",
                    f"   • Khung pháp lý: {law_ref}",
                    "",
                    "2) Kết quả kiểm chứng (Z3)",
                    "   • Phán quyết: UNKNOWN — CHƯA KẾT LUẬN ĐƯỢC",
                    "   • Hành động: cần người có chuyên môn xem xét",
                ]
            )
        scenario = scenario_label

        lines: list[str] = [
            "🛡️ TRUSTAGENT — BÁO CÁO KIỂM CHỨNG",
            "",
            "1) Thông tin hoạt động",
            f"   • Nội dung: {scenario}",
            f"   • Khung pháp lý: {law_ref}",
            "",
            "2) Kết quả kiểm chứng (Z3)",
        ]

        if is_compliant:
            lines.append("   • Phán quyết: SAT — TUÂN THỦ")
            lines.append("   • Hành động: CHO PHÉP thực thi")
            lines.extend(
                [
                    "",
                    "3) Nhận xét",
                    "   Hệ thống không phát hiện vi phạm. Các biện pháp bảo vệ / "
                    "điều kiện pháp lý yêu cầu đã được đáp ứng.",
                    "",
                    "4) Hành động của TrustAgent",
                    "   Cho phép luồng xử lý tiếp tục.",
                ]
            )
        else:
            lines.append("   • Phán quyết: UNSAT — VI PHẠM")
            lines.append("   • Hành động: CHẶN thực thi ngay")
            lines.extend(["", "3) Các vấn đề phát hiện"])
            bullets: list[str] = []
            for v in violations:
                raw = getattr(v, "violation_detail", None) or "Phát hiện vi phạm quy định pháp luật."
                for sub in [s.strip() for s in raw.replace("\\n", "\n").split("\n\n") if s.strip()]:
                    clean = " ".join(sub.replace("\n", " ").split())
                    # Bỏ prefix "Căn cứ ..." lặp lại nếu có nhiều lần
                    bullets.append(clean)
            if not bullets:
                bullets.append("Phát hiện vi phạm quy định pháp luật liên quan.")
            for i, b in enumerate(bullets, 1):
                lines.append(f"   {i}. {b}")
            lines.extend(
                [
                    "",
                    "4) Hành động của TrustAgent",
                    "   Đã chặn luồng dữ liệu / giao dịch để giảm rủi ro pháp lý "
                    "và xử phạt hành chính cho doanh nghiệp.",
                ]
            )

        return "\n".join(lines)


_KEYWORD = KeywordParser()

_LLM_SYSTEM = (
    "Bạn trích xuất dữ kiện từ mô tả hoạt động doanh nghiệp để đưa vào bộ kiểm chứng Z3. "
    "KHÔNG kết luận tuân thủ hay vi phạm. Chỉ điền trường khi câu nói rõ; không chắc thì để null. "
    "Chỉ trả về một JSON object."
)


def _llm_prompt(text: str) -> str:
    schemas = {
        scenario.value: {
            name: field.description or ""
            for name, field in model.model_fields.items()
            if name not in {"description", "confidence", "raw_input"}
        }
        for scenario, model in SCENARIO_MODELS.items()
    }
    lines = [
        f"Chọn scenario_type trong: {', '.join([*schemas, 'unknown'])}.",
        "Trường dữ kiện theo từng scenario (tên: ý nghĩa):",
        json.dumps(schemas, ensure_ascii=False),
        'Trả về: {"scenario_type": "...", "facts": {...}}',
        f"Mô tả: {json.dumps(text, ensure_ascii=False)}",
    ]
    return "\n".join(lines)


@dataclass(frozen=True)
class ParseOutcome:
    result: ParseResult
    extraction_mode: str  # "llm" | "keyword"


class SemanticParser:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def parse(self, text: str) -> ParseOutcome:
        if self._settings.llm_enabled:
            try:
                return ParseOutcome(self._parse_llm(text), "llm")
            except (LLMUnavailable, ValidationError, ValueError, TypeError) as exc:
                logger.warning("LLM extraction failed (%s); using keyword parser", type(exc).__name__)
        return ParseOutcome(self._parse_keyword(text), "keyword")

    def _parse_llm(self, text: str) -> ParseResult:
        data = generate_json(_llm_prompt(text), self._settings, system_instruction=_LLM_SYSTEM)
        scenario = ScenarioType(data.get("scenario_type", "unknown"))
        if scenario == ScenarioType.UNKNOWN:
            return ParseResult(scenario_type=scenario)
        facts = data.get("facts") or {}
        if not isinstance(facts, dict):
            raise ValueError("facts must be an object")
        model = SCENARIO_MODELS[scenario]
        clean = {k: v for k, v in facts.items() if k in model.model_fields and v is not None}
        parsed = model(**clean, raw_input=text)
        return ParseResult(scenario_type=scenario, **{scenario.value: parsed})

    def _parse_keyword(self, text: str) -> ParseResult:
        scenario = _KEYWORD.detect_scenario(text)
        extract = {
            ScenarioType.VN_DATA_PROTECTION: _KEYWORD.parse_vn_data_protection,
            ScenarioType.VN_DATA_LAW: _KEYWORD.parse_vn_data_law,
            ScenarioType.VN_BOND: _KEYWORD.parse_vn_bond,
            ScenarioType.VN_TAX_MGMT: _KEYWORD.parse_vn_tax_mgmt,
            ScenarioType.VN_TAX_REGISTER: _KEYWORD.parse_vn_tax_register,
            ScenarioType.VN_CONTRACT_PENALTY: _KEYWORD.parse_vn_contract_penalty,
        }.get(scenario)
        if extract is None:
            return ParseResult(scenario_type=ScenarioType.UNKNOWN)
        return ParseResult(scenario_type=scenario, **{scenario.value: extract(text)})


def explain_result(original_request: str, status: str, violations: list, scenario: str = "unknown") -> str:
    return _KEYWORD.explain_result(original_request, status, violations, scenario)
