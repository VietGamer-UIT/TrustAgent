"""HTTP request/response contracts. Kept apart from ORM models and domain dataclasses."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Status = Literal["compliant", "violation", "needs_review", "out_of_scope"]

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
}


class AuditRequest(BaseModel):
    description: str = Field(
        min_length=5,
        max_length=2000,
        description="Mô tả hành vi/giao dịch doanh nghiệp bằng tiếng Việt",
        examples=[CONTRACT_EXAMPLE],
    )


class VerifyRequest(BaseModel):
    user_input: str = Field(min_length=3, max_length=2000, examples=[CONTRACT_EXAMPLE])


class Violation(BaseModel):
    rule: str = Field(description="Mã quy tắc, ví dụ CONTRACT-PENALTY-CAP")
    title: str
    detail: str
    legal_reference: str = Field(description="Điều, khoản và văn bản làm căn cứ")


class MissingFact(BaseModel):
    fact: str
    question: str = Field(description="Câu hỏi để người dùng bổ sung")


class AuditResult(BaseModel):
    audit_id: str
    scenario: str
    status: Status = Field(
        description="violation: có vi phạm; compliant: đáp ứng mọi quy tắc đã áp dụng; "
        "needs_review: thiếu dữ kiện hoặc không quy tắc nào áp dụng; out_of_scope: ngoài lĩnh vực hỗ trợ"
    )
    is_compliant: bool = Field(description="True chỉ khi status là compliant")
    violations: list[Violation]
    missing_facts: list[MissingFact] = Field(description="Dữ kiện còn thiếu để kết luận")
    explanation: str = Field(description="Giải thích tiếng Việt theo mẫu cố định, luôn kèm lưu ý hỗ trợ quyết định")
    extraction_mode: Literal["keyword", "llm"]
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Tỷ lệ dữ kiện mà các quy tắc áp dụng cần và mô tả đã nêu; với llm lấy thêm mức nhỏ hơn "
        "giữa tỷ lệ này và độ tin cậy mô hình tự báo",
    )
    duration_ms: float

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "audit_id": "3f1c2d4e-0000-4000-8000-000000000000",
                "scenario": "vn_contract_penalty",
                "status": "violation",
                "is_compliant": False,
                "violations": [CONTRACT_EXAMPLE_VIOLATION],
                "missing_facts": [],
                "explanation": "Lĩnh vực: Phạt vi phạm hợp đồng (Điều 301 Luật Thương mại 2005)\nKết luận: VI PHẠM. ...",
                "extraction_mode": "keyword",
                "confidence": 0.5,
                "duration_ms": 12.5,
            }
        }
    )


class AuditRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    created_at: datetime
    user_input: str = Field(description="Mô tả đã ẩn thông tin định danh")
    scenario_type: str
    status: Status
    violations: list[Violation]
    missing_facts: list[MissingFact]
    explanation: str
    extraction_mode: str
    confidence: float
    duration_ms: float


class AuditListResponse(BaseModel):
    items: list[AuditRecord]
    total: int
    limit: int
    offset: int
