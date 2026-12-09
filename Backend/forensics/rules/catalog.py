"""Every legal check TrustAgent runs, each tied to words that exist in rag/legal_data/.

A check is `trigger -> requirement` over the scenario's facts. `quote` must appear (whitespace
normalised) in `legal_file`; tests/test_rules.py enforces it, so a check cannot cite text the repo
does not hold. Wording and numbers come from those quotes, nothing else.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from z3 import And, BoolRef, BoolVal, Implies, Not, Or

from forensics.facts import ScenarioType

Vars = dict[str, Any]  # fact name -> z3 variable
Facts = dict[str, Any]  # fact name -> known value (missing facts absent)

PDPD = "NghiDinh_356_2025_PDPD.md"
DATA_LAW = "NghiDinh_165_2025.md"
BOND = "NghiDinh_200_2026.md"
TAX = "NghiDinh_252_2026.md"
TAX_REG = "ThongTu_90_2026_DangKyThue.md"
COMMERCIAL = "LuatThuongMai_2005_Dieu301.md"

DOSSIER_DAYS = 60
NATSEC_BASIC_SUBJECTS = 100_000
NATSEC_SENSITIVE_SUBJECTS = 10_000
BREACH_NOTICE_HOURS = 72
BREACH_RECORD_YEARS = 5
BOND_DISCLOSURE_DAYS = 10
TAX_REGISTRATION_WORKING_DAYS = 10
PENALTY_CAP_PERCENT = 8


@dataclass(frozen=True)
class Check:
    id: str
    scenario: ScenarioType
    title: str
    trigger: Callable[[Vars], BoolRef]
    requirement: Callable[[Vars], BoolRef]
    legal_file: str
    citation: str
    quote: str
    violation: Callable[[Facts], str]


@dataclass(frozen=True)
class ScenarioRules:
    checks: tuple[Check, ...]
    # Facts that hold by definition (e.g. a part of a contract is worth no more than the contract).
    axioms: Callable[[Vars], list[BoolRef]] = field(default=lambda v: [])


def _always(_: Vars) -> BoolRef:
    return BoolVal(True)


def _vnd(x: Any) -> str:
    return f"{int(x):,}".replace(",", ".") + " đồng"


_DP = ScenarioType.VN_DATA_PROTECTION
_DP_SENSITIVE_QUOTE = (
    "Trong quá trình xử lý dữ liệu cá nhân nhạy cảm, cơ quan, tổ chức phải thiết lập quy định phân quyền "
    "giới hạn truy cập, quy trình xử lý và các biện pháp bảo mật."
)
_DP_BREACH = lambda v: And(v["is_breach"], v["breach_location_or_biometric"])  # noqa: E731

# TODO(legal-review): the Decree's consent requirements are not modelled; only the checks below are.
_DATA_PROTECTION = ScenarioRules(
    checks=(
        Check(
            id="DP-ACCESS",
            scenario=_DP,
            title="Dữ liệu nhạy cảm phải có quy định phân quyền giới hạn truy cập",
            trigger=lambda v: v["is_sensitive_data"],
            requirement=lambda v: v["has_access_control"],
            legal_file=PDPD,
            citation="Khoản 2 Điều 4 Nghị định 356/2025/NĐ-CP",
            quote=_DP_SENSITIVE_QUOTE,
            violation=lambda f: (
                "Hoạt động xử lý dữ liệu cá nhân nhạy cảm nhưng chưa có quy định phân quyền giới hạn truy cập."
            ),
        ),
        Check(
            id="DP-SECURITY",
            scenario=_DP,
            title="Dữ liệu nhạy cảm phải có biện pháp bảo mật",
            trigger=lambda v: v["is_sensitive_data"],
            requirement=lambda v: v["has_security_measures"],
            legal_file=PDPD,
            citation="Khoản 2 Điều 4 Nghị định 356/2025/NĐ-CP",
            quote=_DP_SENSITIVE_QUOTE,
            violation=lambda f: "Hoạt động xử lý dữ liệu cá nhân nhạy cảm nhưng chưa áp dụng biện pháp bảo mật.",
        ),
        Check(
            id="DP-CROSS-BORDER-DOSSIER",
            scenario=_DP,
            title=f"Nộp hồ sơ đánh giá tác động chuyển dữ liệu xuyên biên giới trong {DOSSIER_DAYS} ngày",
            trigger=lambda v: v["is_cross_border"],
            requirement=lambda v: v["dossier_days"] <= DOSSIER_DAYS,
            legal_file=PDPD,
            citation="Khoản 4 Điều 18 Nghị định 356/2025/NĐ-CP",
            quote=("trong thời hạn 60 ngày kể từ ngày tiến hành chuyển dữ liệu cá nhân xuyên biên giới"),
            violation=lambda f: (
                f"Hồ sơ đánh giá tác động chuyển dữ liệu xuyên biên giới nộp sau {f['dossier_days']} ngày, "
                f"quá thời hạn {DOSSIER_DAYS} ngày kể từ ngày tiến hành chuyển dữ liệu."
            ),
        ),
        # TODO(legal-review): the thresholds come from the impact-assessment form (Mẫu số 09), not from an
        # article; a lawyer should confirm the form creates this obligation.
        Check(
            id="DP-NATIONAL-SECURITY",
            scenario=_DP,
            title="Hồ sơ đánh giá tác động phải đánh giá tác động đến an ninh quốc gia khi vượt ngưỡng",
            trigger=lambda v: And(
                v["is_cross_border"],
                Or(v["basic_subjects"] > NATSEC_BASIC_SUBJECTS, v["sensitive_subjects"] > NATSEC_SENSITIVE_SUBJECTS),
            ),
            requirement=lambda v: v["national_security_assessed"],
            legal_file=PDPD,
            citation="Mục 2.3 Mẫu số 09 Phụ lục Nghị định 356/2025/NĐ-CP",
            quote=(
                "xử lý và chuyển dữ liệu cá nhân cơ bản của trên 100.000 chủ thể dữ liệu hoặc xử lý dữ liệu "
                "cá nhân nhạy cảm của trên 10.000 chủ thể dữ liệu"
            ),
            violation=lambda f: (
                f"Chuyển dữ liệu ra nước ngoài vượt ngưỡng (trên {NATSEC_BASIC_SUBJECTS:,} chủ thể dữ liệu cơ bản "
                f"hoặc trên {NATSEC_SENSITIVE_SUBJECTS:,} chủ thể dữ liệu nhạy cảm) nhưng chưa đánh giá tác động "
                "đến an ninh quốc gia."
            ).replace(",", "."),
        ),
        Check(
            id="DP-BREACH-NOTICE",
            scenario=_DP,
            title=f"Báo chủ thể dữ liệu trong {BREACH_NOTICE_HOURS} giờ khi lộ dữ liệu vị trí hoặc sinh trắc học",
            trigger=_DP_BREACH,
            requirement=lambda v: v["breach_notice_hours"] <= BREACH_NOTICE_HOURS,
            legal_file=PDPD,
            citation="Điểm a khoản 1 Điều 29 Nghị định 356/2025/NĐ-CP",
            quote=(
                "Thông báo cho chủ thể dữ liệu bị ảnh hưởng trong thời hạn không quá 72 giờ kể từ thời điểm "
                "phát hiện vi phạm"
            ),
            violation=lambda f: (
                f"Sự cố lộ dữ liệu vị trí hoặc sinh trắc học được báo cho chủ thể sau {f['breach_notice_hours']} giờ, "
                f"quá thời hạn {BREACH_NOTICE_HOURS} giờ kể từ khi phát hiện."
            ),
        ),
        Check(
            id="DP-BREACH-RECORDS",
            scenario=_DP,
            title=f"Lưu hồ sơ vi phạm tối thiểu {BREACH_RECORD_YEARS} năm",
            trigger=_DP_BREACH,
            requirement=lambda v: v["breach_retention_years"] >= BREACH_RECORD_YEARS,
            legal_file=PDPD,
            citation="Điểm c khoản 1 Điều 29 Nghị định 356/2025/NĐ-CP",
            quote=("Tổ chức phải lưu hồ sơ vi phạm trong thời gian tối thiểu 5 năm kể từ ngày khắc phục xong sự cố."),
            violation=lambda f: (
                f"Hồ sơ vi phạm chỉ lưu {f['breach_retention_years']} năm, ít hơn mức tối thiểu "
                f"{BREACH_RECORD_YEARS} năm kể từ ngày khắc phục xong sự cố."
            ),
        ),
    ),
)

_DL = ScenarioType.VN_DATA_LAW
_DATA_LAW = ScenarioRules(
    checks=(
        Check(
            id="DL-IMPACT-ASSESSMENT",
            scenario=_DL,
            title="Chuyển dữ liệu quan trọng hoặc cốt lõi ra nước ngoài phải đánh giá tác động",
            trigger=lambda v: And(v["is_cross_border"], Or(v["is_important_data"], v["is_core_data"])),
            requirement=lambda v: v["impact_assessed"],
            legal_file=DATA_LAW,
            citation="Khoản 1 Điều 12 Nghị định 165/2025/NĐ-CP",
            quote=(
                "khi cần chuyển, xử lý dữ liệu cốt lõi, dữ liệu quan trọng xuyên biên giới thì thực hiện đánh "
                "giá tác động"
            ),
            violation=lambda f: (
                "Chuyển hoặc xử lý dữ liệu quan trọng, cốt lõi xuyên biên giới khi chưa đánh giá tác động."
            ),
        ),
        Check(
            id="DL-CORE-RESULT",
            scenario=_DL,
            title="Chuyển dữ liệu cốt lõi ra nước ngoài cần kết quả đánh giá đạt",
            trigger=lambda v: And(v["is_cross_border"], v["is_core_data"]),
            requirement=lambda v: v["core_result_passed"],
            legal_file=DATA_LAW,
            citation="Điểm d khoản 5 Điều 12 Nghị định 165/2025/NĐ-CP",
            quote=(
                "Sau khi nhận được kết quả đánh giá đạt, chủ quản dữ liệu quyết định việc chuyển dữ liệu cốt "
                "lõi ra nước ngoài"
            ),
            violation=lambda f: "Chuyển dữ liệu cốt lõi ra nước ngoài khi chưa nhận kết quả đánh giá đạt.",
        ),
    ),
)

_BD = ScenarioType.VN_BOND
# TODO(legal-review): offerings by public companies (Điều 16) are not modelled; the audited-accounts and
# disclosure checks give them no verdict. Who counts as a strategic investor (điểm e khoản 1 Điều 9) is
# taken from the text as stated, not checked.
_BOND_TRIGGER = lambda v: And(v["is_private_offering"], Not(v["is_public_company"]))  # noqa: E731
_BOND = ScenarioRules(
    axioms=lambda v: [Implies(v["professional_investors_only"], v["professional_or_strategic_only"])],
    checks=(
        Check(
            id="BOND-AUDITED-FS",
            scenario=_BD,
            title="Chào bán riêng lẻ cần báo cáo tài chính năm trước đã kiểm toán",
            trigger=_BOND_TRIGGER,
            requirement=lambda v: v["has_audited_financials"],
            legal_file=BOND,
            citation="Điểm e khoản 1 Điều 13 Nghị định 200/2026/NĐ-CP",
            quote=(
                "Có báo cáo tài chính năm trước liền kề của năm phát hành được kiểm toán bởi tổ chức kiểm toán "
                "đủ điều kiện"
            ),
            violation=lambda f: (
                "Chào bán trái phiếu riêng lẻ khi báo cáo tài chính năm trước liền kề chưa được kiểm toán."
            ),
        ),
        Check(
            id="BOND-PROFESSIONAL-INVESTORS",
            scenario=_BD,
            title="Trái phiếu riêng lẻ không chuyển đổi chỉ bán cho nhà đầu tư chuyên nghiệp",
            trigger=lambda v: And(_BOND_TRIGGER(v), Not(v["is_convertible_or_warrant"])),
            requirement=lambda v: v["professional_investors_only"],
            legal_file=BOND,
            citation="Điểm a khoản 1 Điều 9 Nghị định 200/2026/NĐ-CP",
            quote=(
                "Đối với trái phiếu không chuyển đổi, không kèm chứng quyền riêng lẻ: đối tượng tham gia mua, "
                "giao dịch, chuyển nhượng trái phiếu là nhà đầu tư chứng khoán chuyên nghiệp"
            ),
            violation=lambda f: (
                "Trái phiếu riêng lẻ không chuyển đổi được bán cho người không phải nhà đầu tư chứng khoán chuyên nghiệp."
            ),
        ),
        Check(
            id="BOND-CONVERTIBLE-INVESTORS",
            scenario=_BD,
            title="Trái phiếu chuyển đổi, kèm chứng quyền riêng lẻ chỉ bán cho nhà đầu tư chuyên nghiệp, chiến lược",
            trigger=lambda v: And(v["is_private_offering"], v["is_convertible_or_warrant"]),
            requirement=lambda v: v["professional_or_strategic_only"],
            legal_file=BOND,
            citation="Điểm b khoản 1 Điều 9 Nghị định 200/2026/NĐ-CP",
            quote=(
                "Đối với trái phiếu chuyển đổi riêng lẻ, trái phiếu kèm chứng quyền riêng lẻ: đối tượng tham gia "
                "mua, giao dịch, chuyển nhượng trái phiếu là nhà đầu tư chứng khoán chuyên nghiệp, nhà đầu tư "
                "chiến lược"
            ),
            violation=lambda f: (
                "Trái phiếu chuyển đổi hoặc kèm chứng quyền riêng lẻ được bán cho người không phải nhà đầu tư "
                "chứng khoán chuyên nghiệp hay nhà đầu tư chiến lược."
            ),
        ),
        Check(
            id="BOND-RESULT-DISCLOSURE",
            scenario=_BD,
            title=f"Công bố kết quả đợt chào bán chậm nhất {BOND_DISCLOSURE_DAYS} ngày",
            trigger=_BOND_TRIGGER,
            requirement=lambda v: v["disclosure_days"] <= BOND_DISCLOSURE_DAYS,
            legal_file=BOND,
            citation="Khoản 1 Điều 30 Nghị định 200/2026/NĐ-CP",
            quote="Chậm nhất 10 ngày kể từ ngày kết thúc đợt chào bán trái phiếu, doanh nghiệp công bố thông tin",
            violation=lambda f: (
                f"Kết quả đợt chào bán được công bố sau {f['disclosure_days']} ngày, quá thời hạn "
                f"{BOND_DISCLOSURE_DAYS} ngày kể từ ngày kết thúc đợt chào bán."
            ),
        ),
    ),
)

_TM = ScenarioType.VN_TAX_MGMT
_TAX_MGMT = ScenarioRules(
    checks=(
        Check(
            id="TAX-LATE-PAYMENT",
            scenario=_TM,
            title="Nộp thuế sau thời hạn phát sinh tiền chậm nộp",
            trigger=lambda v: v["is_tax_payment"],
            requirement=lambda v: v["days_late"] == 0,
            legal_file=TAX,
            citation="Điểm a khoản 1 Điều 26 Nghị định 252/2026/NĐ-CP",
            quote=(
                "Thời gian tính tiền chậm nộp được tính liên tục kể từ ngày tiếp theo liền kề của ngày cuối "
                "cùng của thời hạn nộp thuế"
            ),
            # TODO(legal-review): the late-payment rate (Luật Quản lý thuế) is not in legal_data, so no amount.
            violation=lambda f: (
                (
                    f"Thuế được nộp chậm {f['days_late']} ngày. "
                    if f.get("days_late")
                    else "Thuế được nộp sau thời hạn. "
                )
                + "Tiền chậm nộp được tính liên tục từ ngày tiếp theo ngày cuối cùng của thời hạn nộp thuế."
            ),
        ),
    ),
    axioms=lambda v: [v["paid_late"] == (v["days_late"] > 0)],
)

_TR = ScenarioType.VN_TAX_REGISTER
_TAX_REGISTER = ScenarioRules(
    checks=(
        Check(
            id="TAXREG-FOREIGN-SUPPLIER",
            scenario=_TR,
            title="Nhà cung cấp nước ngoài phải đăng ký thuế, trừ khi toàn bộ doanh thu đã được khấu trừ, nộp thay",
            trigger=lambda v: v["is_foreign_supplier"],
            requirement=lambda v: Or(v["has_registered"], v["all_revenue_withheld"]),
            legal_file=TAX_REG,
            citation="Điểm đ khoản 2 Điều 4 Thông tư 90/2026/TT-BTC",
            quote=(
                "Nhà cung cấp nước ngoài không phải thực hiện thủ tục đăng ký thuế trong trường hợp toàn bộ doanh "
                "thu phát sinh tại Việt Nam đã được khấu trừ, nộp thay thuế"
            ),
            violation=lambda f: (
                "Nhà cung cấp nước ngoài có doanh thu tại Việt Nam chưa đăng ký thuế, và doanh thu chưa được "
                "khấu trừ, nộp thay toàn bộ."
            ),
        ),
        # Only taxpayers registering directly with the tax office (khoản 3 Điều 6). The parser leaves the
        # trigger empty, and the engine asks, when the text does not say which mechanism applies.
        # TODO(legal-review): one-stop registrants (khoản 2) follow the business-registration deadline, which
        # is not in legal_data, so they get no deadline check.
        Check(
            id="TAXREG-FIRST-DEADLINE",
            scenario=_TR,
            title=f"Đăng ký thuế lần đầu trong {TAX_REGISTRATION_WORKING_DAYS} ngày làm việc",
            trigger=lambda v: v["is_first_registration"],
            requirement=lambda v: v["registration_working_days"] <= TAX_REGISTRATION_WORKING_DAYS,
            legal_file=TAX,
            citation="Điểm a khoản 3 Điều 6 Nghị định 252/2026/NĐ-CP",
            quote="Thời hạn đăng ký thuế lần đầu là 10 ngày làm việc kể từ ngày sau đây",
            violation=lambda f: (
                f"Đăng ký thuế lần đầu quá thời hạn {TAX_REGISTRATION_WORKING_DAYS} ngày làm việc"
                + (
                    f" (sau {f['registration_working_days']} ngày làm việc)."
                    if f.get("registration_working_days") is not None
                    else "."
                )
            ),
        ),
    ),
    # Working days never exceed calendar days; "late" means past the 10-working-day limit.
    axioms=lambda v: [
        v["registration_working_days"] <= v["registration_calendar_days"],
        v["registration_late"] == (v["registration_working_days"] > TAX_REGISTRATION_WORKING_DAYS),
    ],
)

_CP = ScenarioType.VN_CONTRACT_PENALTY


def _penalty_message(f: Facts) -> str:
    if f.get("penalty_vnd") is not None:
        penalty = f"Mức phạt {_vnd(f['penalty_vnd'])}"
    elif f.get("penalty_percent_of_contract") is not None:
        penalty = f"Mức phạt {f['penalty_percent_of_contract']:g}% giá trị hợp đồng"
    else:
        penalty = f"Mức phạt {f.get('penalty_percent_of_breached', 0):g}%"
    bound = (
        f" (hợp đồng trị giá {_vnd(f['contract_value_vnd'])}, nên phần bị vi phạm không thể lớn hơn)"
        if f.get("contract_value_vnd") is not None and f.get("breached_value_vnd") is None
        else ""
    )
    return (
        f"{penalty} vượt {PENALTY_CAP_PERCENT}% giá trị phần nghĩa vụ bị vi phạm{bound}. "
        "Ngoại lệ của Điều 266 Luật Thương mại không được xét."
    )


_CONTRACT = ScenarioRules(
    checks=(
        # TODO(legal-review): the Điều 266 exception is not in legal_data and is not modelled; the
        # violation text says so.
        Check(
            id="CONTRACT-PENALTY-CAP",
            scenario=_CP,
            title=f"Mức phạt không quá {PENALTY_CAP_PERCENT}% giá trị phần nghĩa vụ bị vi phạm",
            trigger=_always,
            requirement=lambda v: 100 * v["penalty_vnd"] <= PENALTY_CAP_PERCENT * v["breached_value_vnd"],
            legal_file=COMMERCIAL,
            citation="Điều 301 Luật Thương mại 2005",
            quote="nhưng không quá 8% giá trị phần nghĩa vụ hợp đồng bị vi phạm, trừ trường hợp quy định tại Điều 266",
            violation=lambda f: _penalty_message(f),
        ),
    ),
    # The breached part is a positive share of the contract; a percentage of it fixes the amount.
    axioms=lambda v: [
        v["breached_value_vnd"] > 0,
        v["breached_value_vnd"] <= v["contract_value_vnd"],
        100 * v["penalty_vnd"] == v["penalty_percent_of_breached"] * v["breached_value_vnd"],
        100 * v["penalty_vnd"] == v["penalty_percent_of_contract"] * v["contract_value_vnd"],
    ],
)

RULES: dict[ScenarioType, ScenarioRules] = {
    _DP: _DATA_PROTECTION,
    _DL: _DATA_LAW,
    _BD: _BOND,
    _TM: _TAX_MGMT,
    _TR: _TAX_REGISTER,
    _CP: _CONTRACT,
}

ALL_CHECKS: tuple[Check, ...] = tuple(c for rules in RULES.values() for c in rules.checks)
