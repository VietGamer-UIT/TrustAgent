"""Scenarios and the facts each one is judged on.

Every fact is optional: None means the text does not say. The rule engine never treats a missing
fact as compliant; it reports it back as a question (see FACT_QUESTIONS).

Trigger facts (does the activity happen at all?) are False when the text does not mention the
activity, because TrustAgent only checks what is described. Requirement facts stay None.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class ScenarioType(StrEnum):
    VN_DATA_PROTECTION = "vn_data_protection"
    VN_DATA_LAW = "vn_data_law"
    VN_BOND = "vn_bond"
    VN_TAX_MGMT = "vn_tax_mgmt"
    VN_TAX_REGISTER = "vn_tax_register"
    VN_CONTRACT_PENALTY = "vn_contract_penalty"
    UNKNOWN = "unknown"


class _Facts(BaseModel):
    # inf would reach Z3 as a literal it cannot parse; NaN is already refused by ge=0.
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class DataProtectionFacts(_Facts):
    is_sensitive_data: bool | None = Field(None, description="Có xử lý dữ liệu cá nhân nhạy cảm không")
    has_access_control: bool | None = Field(None, description="Đã có quy định phân quyền giới hạn truy cập chưa")
    has_security_measures: bool | None = Field(None, description="Đã áp dụng biện pháp bảo mật chưa")
    is_cross_border: bool | None = Field(None, description="Có chuyển dữ liệu cá nhân ra nước ngoài không")
    dossier_days: int | None = Field(None, ge=0, description="Số ngày từ khi chuyển ra nước ngoài đến khi nộp hồ sơ")
    basic_subjects: int | None = Field(None, ge=0, description="Số chủ thể có dữ liệu cá nhân cơ bản được chuyển")
    sensitive_subjects: int | None = Field(None, ge=0, description="Số chủ thể có dữ liệu nhạy cảm được xử lý")
    national_security_assessed: bool | None = Field(
        None, description="Hồ sơ đánh giá tác động đã đánh giá tác động đến an ninh quốc gia chưa"
    )
    is_breach: bool | None = Field(None, description="Có sự cố vi phạm, lộ hoặc rò rỉ dữ liệu không")
    breach_location_or_biometric: bool | None = Field(
        None, description="Sự cố có liên quan dữ liệu vị trí hoặc sinh trắc học không"
    )
    breach_notice_hours: int | None = Field(None, ge=0, description="Số giờ từ khi phát hiện đến khi báo chủ thể")
    breach_retention_years: int | None = Field(None, ge=0, description="Số năm lưu hồ sơ vi phạm")


class DataLawFacts(_Facts):
    is_cross_border: bool | None = Field(None, description="Có chuyển hoặc xử lý dữ liệu ra nước ngoài không")
    is_important_data: bool | None = Field(None, description="Dữ liệu có phải dữ liệu quan trọng không")
    is_core_data: bool | None = Field(None, description="Dữ liệu có phải dữ liệu cốt lõi không")
    impact_assessed: bool | None = Field(None, description="Đã đánh giá tác động chuyển dữ liệu xuyên biên giới chưa")
    core_result_passed: bool | None = Field(
        None, description="Đã nhận kết quả đánh giá đạt của Bộ Công an hoặc Bộ Quốc phòng chưa"
    )


class BondFacts(_Facts):
    is_public_company: bool | None = Field(None, description="Doanh nghiệp phát hành có phải công ty đại chúng không")
    is_private_offering: bool | None = Field(None, description="Có chào bán trái phiếu doanh nghiệp riêng lẻ không")
    is_convertible_or_warrant: bool | None = Field(
        None, description="Trái phiếu có chuyển đổi hoặc kèm chứng quyền không"
    )
    has_audited_financials: bool | None = Field(
        None, description="Báo cáo tài chính năm trước liền kề đã được kiểm toán chưa"
    )
    professional_investors_only: bool | None = Field(
        None, description="Chỉ bán cho nhà đầu tư chứng khoán chuyên nghiệp không"
    )
    professional_or_strategic_only: bool | None = Field(
        None, description="Chỉ bán cho nhà đầu tư chứng khoán chuyên nghiệp hoặc nhà đầu tư chiến lược không"
    )
    disclosure_days: int | None = Field(
        None, ge=0, description="Số ngày từ khi kết thúc đợt chào bán đến khi công bố kết quả"
    )


class TaxMgmtFacts(_Facts):
    is_tax_payment: bool | None = Field(None, description="Mô tả có nói về việc nộp thuế không")
    days_late: int | None = Field(None, ge=0, description="Số ngày nộp thuế sau hạn (0 nếu đúng hạn)")
    paid_late: bool | None = Field(None, description="Thuế có bị nộp sau thời hạn không")


class TaxRegisterFacts(_Facts):
    is_foreign_supplier: bool | None = Field(
        None, description="Có phải nhà cung cấp nước ngoài có doanh thu tại Việt Nam qua nền tảng số không"
    )
    all_revenue_withheld: bool | None = Field(
        None, description="Toàn bộ doanh thu tại Việt Nam đã được khấu trừ, nộp thay thuế chưa"
    )
    has_registered: bool | None = Field(None, description="Đã đăng ký thuế chưa")
    is_first_registration: bool | None = Field(
        None,
        description=(
            "Có phải đăng ký thuế lần đầu trực tiếp với cơ quan thuế không (không qua đăng ký doanh nghiệp "
            "theo cơ chế một cửa liên thông)"
        ),
    )
    registration_working_days: int | None = Field(
        None, ge=0, description="Số ngày làm việc từ ngày được cấp giấy phép đến khi đăng ký thuế"
    )
    registration_calendar_days: int | None = Field(
        None, ge=0, description="Số ngày (theo lịch) từ ngày được cấp giấy phép đến khi đăng ký thuế"
    )
    registration_late: bool | None = Field(None, description="Đăng ký thuế lần đầu có bị trễ hạn không")


class ContractPenaltyFacts(_Facts):
    contract_value_vnd: int | None = Field(None, ge=0, description="Giá trị hợp đồng (đồng)")
    breached_value_vnd: int | None = Field(None, ge=0, description="Giá trị phần nghĩa vụ hợp đồng bị vi phạm (đồng)")
    penalty_vnd: int | None = Field(None, ge=0, description="Tổng mức phạt (đồng)")
    penalty_percent_of_breached: float | None = Field(
        None, ge=0, description="Mức phạt tính theo % giá trị phần nghĩa vụ bị vi phạm"
    )
    penalty_percent_of_contract: float | None = Field(None, ge=0, description="Mức phạt tính theo % giá trị hợp đồng")


FACT_MODELS: dict[ScenarioType, type[_Facts]] = {
    ScenarioType.VN_DATA_PROTECTION: DataProtectionFacts,
    ScenarioType.VN_DATA_LAW: DataLawFacts,
    ScenarioType.VN_BOND: BondFacts,
    ScenarioType.VN_TAX_MGMT: TaxMgmtFacts,
    ScenarioType.VN_TAX_REGISTER: TaxRegisterFacts,
    ScenarioType.VN_CONTRACT_PENALTY: ContractPenaltyFacts,
}


def fact_question(scenario: ScenarioType, fact: str) -> str:
    """The Vietnamese question shown to the user when `fact` is missing."""
    field = FACT_MODELS[scenario].model_fields[fact]
    return f"{field.description}?"
