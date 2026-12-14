"""HTTP request/response contracts. Kept apart from ORM models and domain dataclasses."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictFloat, StrictInt, field_validator

# The verdict on facts a person confirmed (POST /api/v1/facts/verify).
Status = Literal["compliant", "violation", "needs_review", "out_of_scope"]
# A one-step verdict rests on facts nobody confirmed, so it has no "compliant": a text with no violation found is
# "needs_confirmation". Two types keep the one-step answer from ever carrying "compliant".
UnconfirmedStatus = Literal["violation", "needs_review", "needs_confirmation", "out_of_scope"]
AnyStatus = Literal["compliant", "violation", "needs_review", "needs_confirmation", "out_of_scope"]
FactValue = bool | int | float | None
# Confirmed values are taken as sent: "yes" is not True and 1 is not True.
StrictFactValue = StrictBool | StrictInt | StrictFloat | None

CONTRACT_EXAMPLE = (
    "Hợp đồng cung cấp dịch vụ phần mềm trị giá 500 triệu VNĐ. Điều khoản phạt vi phạm được ghi là 60 triệu VNĐ."
)
# The documented answer for CONTRACT_EXAMPLE; tests/test_app.py runs the example and compares.
CONTRACT_EXAMPLE_VIOLATION = {
    "rule": "CONTRACT-PENALTY-CAP",
    "title": "Mức phạt không quá 8% giá trị phần nghĩa vụ bị vi phạm",
    "detail": (
        "Mức phạt 60.000.000 đồng vượt 8% giá trị phần nghĩa vụ bị vi phạm (hợp đồng trị giá 500.000.000 đồng, "
        "nên phần bị vi phạm không thể lớn hơn). Ngoại lệ của Điều 266 Luật Thương mại không được xét."
    ),
    "legal_reference": "Điều 301 Luật Thương mại 2005",
    "quote": "nhưng không quá 8% giá trị phần nghĩa vụ hợp đồng bị vi phạm, trừ trường hợp quy định tại Điều 266",
}


class AuditRequest(BaseModel):
    description: str = Field(
        min_length=5,
        max_length=2000,
        description="Mô tả hành vi/giao dịch doanh nghiệp bằng tiếng Việt",
        examples=[CONTRACT_EXAMPLE],
    )


class Violation(BaseModel):
    rule: str = Field(description="Mã quy tắc, ví dụ CONTRACT-PENALTY-CAP")
    title: str
    detail: str
    legal_reference: str = Field(description="Điều, khoản và văn bản làm căn cứ")
    # Records saved before quotes were returned have none; the UI then shows only the reference.
    quote: str = Field("", description="Nguyên văn câu trong văn bản làm căn cứ")


class MissingFact(BaseModel):
    # Empty in records saved before areas were named per question.
    scenario: str = Field("", description="Lĩnh vực của dữ kiện còn thiếu (một mô tả có thể thuộc nhiều lĩnh vực)")
    fact: str
    question: str = Field(description="Câu hỏi để người dùng bổ sung")


class Evidence(BaseModel):
    start: int = Field(description="Vị trí ký tự bắt đầu trong redacted_text")
    end: int = Field(description="Vị trí ký tự kết thúc (không gồm) trong redacted_text")
    text: str = Field(description="Đoạn chữ gốc đã che dữ liệu cá nhân, đúng bằng redacted_text[start:end]")


class FactRow(BaseModel):
    name: str
    label: str = Field(description="Ý nghĩa dữ kiện bằng tiếng Việt")
    kind: Literal["boolean", "integer", "number"]
    value: FactValue = Field(description="Giá trị máy đọc được; null là chưa có")
    status: Literal["stated", "not_stated", "uncertain"] = Field(
        description="stated: mô tả nêu rõ (xem evidence); not_stated: mô tả không nêu; uncertain: có nhắc nhưng đọc "
        "không chắc"
    )
    source: Literal["keyword", "llm"] = Field(description="Bộ đọc từ khóa hay mô hình ngôn ngữ đề xuất giá trị")
    evidence: list[Evidence]
    used_by_rules: bool = Field(
        description="Một quy tắc có thể áp dụng cho mô tả này đọc dữ kiện này, hoặc dữ kiện này quyết định quy tắc "
        "nào áp dụng"
    )
    needs_answer: bool = Field(
        description="Máy chưa đọc được và một quy tắc có thể áp dụng không kết luận được nếu thiếu dữ kiện này: "
        "người dùng cần trả lời hoặc chọn chưa rõ"
    )


class ScenarioFacts(BaseModel):
    scenario: str
    label: str = Field(description="Lĩnh vực và văn bản pháp luật")
    facts: list[FactRow]


class ChangedFact(BaseModel):
    scenario: str
    fact: str
    label: str
    machine_value: FactValue
    confirmed_value: FactValue


Area = Literal["vn_data_protection", "vn_data_law", "vn_bond", "vn_tax_mgmt", "vn_tax_register", "vn_contract_penalty"]


class ExtractRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str = Field(
        min_length=5, max_length=2000, description="Mô tả hành vi/giao dịch doanh nghiệp bằng tiếng Việt"
    )
    scenarios: list[Area] = Field(
        default_factory=list,
        max_length=6,
        description="Lĩnh vực người dùng chọn thêm (ví dụ khi máy không nhận ra lĩnh vực của mô tả); máy đọc dữ kiện "
        "của các lĩnh vực này từ chính mô tả",
    )


class ExtractResponse(BaseModel):
    extraction_id: uuid.UUID = Field(description="Gửi lại ở POST /api/v1/facts/verify; dùng được một lần")
    expires_at: datetime
    redacted_text: str = Field(description="Mô tả sau khi che dữ liệu cá nhân; evidence trỏ vào chuỗi này")
    extraction_mode: Literal["keyword", "llm"]
    scenarios: list[ScenarioFacts] = Field(description="Rỗng khi mô tả ngoài các lĩnh vực TrustAgent hỗ trợ")


class VerifyFactsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    extraction_id: uuid.UUID
    facts: dict[str, dict[str, StrictFactValue]] = Field(
        description="Dữ kiện đã xác nhận theo từng lĩnh vực của bản trích xuất: {scenario: {tên dữ kiện: giá trị}}. "
        "Phải gửi mọi dữ kiện có used_by_rules (thiếu thì 422); null nghĩa là chưa rõ. Dữ kiện không quy tắc nào "
        "dùng tới thì có thể bỏ, khi đó được coi là chưa rõ (null), không bao giờ lấy giá trị máy đọc."
    )


class CheckOutcome(BaseModel):
    rule: str
    title: str
    legal_reference: str
    scenario: str
    outcome: Literal["violated", "satisfied", "not_applicable", "undetermined"] = Field(
        description="violated: vi phạm; satisfied: đáp ứng; not_applicable: không áp dụng; undetermined: thiếu dữ kiện"
    )
    missing: list[str] = Field(default_factory=list, description="Dữ kiện còn thiếu để kết luận quy tắc này")


class _ResultBase(BaseModel):
    audit_id: str
    scenario: str
    violations: list[Violation]
    missing_facts: list[MissingFact] = Field(description="Dữ kiện còn thiếu để kết luận")
    checks: list[CheckOutcome] = Field(
        default_factory=list, description="Kết quả từng quy tắc của các lĩnh vực đã đối chiếu"
    )
    explanation: str = Field(description="Giải thích tiếng Việt theo mẫu cố định, luôn kèm lưu ý hỗ trợ quyết định")
    extraction_mode: Literal["keyword", "llm"]
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Tỷ lệ dữ kiện mà các quy tắc áp dụng cần và mô tả đã nêu; với llm lấy thêm mức nhỏ hơn "
        "giữa tỷ lệ này và độ tin cậy mô hình tự báo",
    )
    duration_ms: float


class AuditResult(_ResultBase):
    """One-step answer (POST /api/v1/audit): the verdict on facts the machine read and nobody confirmed."""

    status: UnconfirmedStatus = Field(
        description="violation: dữ kiện máy đọc cho thấy vi phạm; needs_confirmation: chưa thấy vi phạm nhưng dữ kiện "
        "chưa được xác nhận, chưa phải kết luận tuân thủ; needs_review: thiếu dữ kiện hoặc không quy tắc nào áp dụng; "
        "out_of_scope: ngoài lĩnh vực hỗ trợ"
    )
    is_compliant: Literal[False] = Field(description="Luôn false: chỉ dữ kiện đã xác nhận mới cho kết luận tuân thủ")
    facts_confirmed: Literal[False] = Field(description="Luôn false ở luồng một bước")
    scenarios: list[ScenarioFacts] = Field(description="Bảng dữ kiện máy đọc, kèm bằng chứng, để người dùng rà")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "audit_id": "3f1c2d4e-0000-4000-8000-000000000000",
                "scenario": "vn_contract_penalty",
                "status": "violation",
                "is_compliant": False,
                "facts_confirmed": False,
                "scenarios": [],
                "violations": [CONTRACT_EXAMPLE_VIOLATION],
                "missing_facts": [],
                "explanation": "Lĩnh vực: Phạt vi phạm hợp đồng (Điều 301 Luật Thương mại 2005)\nKết luận: VI PHẠM. ...",
                "extraction_mode": "keyword",
                "confidence": 1.0,
                "duration_ms": 12.5,
            }
        }
    )


class VerifiedResult(_ResultBase):
    """Two-step answer (POST /api/v1/facts/verify): the verdict on facts a person confirmed."""

    status: Status = Field(
        description="violation: có vi phạm; compliant: đáp ứng mọi quy tắc đã áp dụng trên dữ kiện đã xác nhận; "
        "needs_review: còn dữ kiện chưa rõ hoặc không quy tắc nào áp dụng; out_of_scope: ngoài lĩnh vực hỗ trợ"
    )
    is_compliant: bool = Field(description="True chỉ khi status là compliant")
    facts_confirmed: Literal[True] = True
    changed_facts: list[ChangedFact] = Field(description="Các dòng người dùng đã đổi so với máy đọc")


class AuditRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    created_at: datetime
    user_input: str = Field(description="Mô tả đã ẩn thông tin định danh")

    @field_validator("created_at")
    @classmethod
    def _utc(cls, value: datetime) -> datetime:
        # Stored in UTC; SQLite returns it without a zone, which a browser would read as local time.
        return value if value.tzinfo else value.replace(tzinfo=UTC)

    scenario_type: str
    status: AnyStatus
    basis: Literal["confirmed", "machine_read"] = Field(
        description="confirmed: người dùng đã xác nhận dữ kiện; machine_read: luồng một bước, chưa ai xác nhận"
    )
    violations: list[Violation]
    missing_facts: list[MissingFact]
    machine_facts: list[dict] = Field(
        description="Dữ kiện máy đọc: [{scenario, facts: {tên: {value, status, source}}}]"
    )
    confirmed_facts: dict[str, dict[str, FactValue]] | None = Field(description="Dữ kiện người dùng xác nhận")
    changed_facts: list[ChangedFact]
    explanation: str
    extraction_mode: str
    confidence: float
    duration_ms: float


class AuditListResponse(BaseModel):
    items: list[AuditRecord]
    total: int
    limit: int
    offset: int
