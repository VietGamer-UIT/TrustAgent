"""HTTP request/response contracts. Kept apart from ORM models and domain dataclasses."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

CONTRACT_EXAMPLE = (
    "Hợp đồng cung cấp dịch vụ phần mềm trị giá 500 triệu VNĐ. Điều khoản phạt vi phạm được ghi là 60 triệu VNĐ."
)


class AuditRequest(BaseModel):
    description: str = Field(
        min_length=5,
        max_length=2000,
        description="Mô tả hành vi/giao dịch doanh nghiệp bằng tiếng Việt",
        examples=[CONTRACT_EXAMPLE],
    )


class ViolationItem(BaseModel):
    rule: str
    detail: str
    severity: str = Field(description="critical | warning | info")
    legal_ref: str


class AuditResult(BaseModel):
    audit_id: str
    is_compliant: bool
    z3_status: str = Field(description="SAT | UNSAT | UNKNOWN")
    scenario: str
    violations: list[ViolationItem]
    explanation: str
    extraction_mode: str = Field(description="keyword | llm")
    duration_ms: float

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "audit_id": "3f1c2d4e-0000-4000-8000-000000000000",
                "is_compliant": False,
                "z3_status": "UNSAT",
                "scenario": "vn_contract_penalty",
                "violations": [
                    {
                        "rule": "vn_contract_penalty_ltm2005",
                        "detail": "Mức phạt 60.000.000 đồng vượt mức tối đa 40.000.000 đồng ...",
                        "severity": "critical",
                        "legal_ref": "Điều 301 Luật Thương mại 2005",
                    }
                ],
                "explanation": "🛡️ TRUSTAGENT — BÁO CÁO KIỂM CHỨNG ...",
                "extraction_mode": "keyword",
                "duration_ms": 12.5,
            }
        }
    )


class VerifyRequest(BaseModel):
    user_input: str = Field(min_length=3, max_length=2000, examples=[CONTRACT_EXAMPLE])


class ViolationDetail(BaseModel):
    rule_name: str
    rule_description: str
    severity: str
    violation_detail: str
    legal_reference: str


class VerifyResponse(BaseModel):
    audit_id: str
    scenario_type: str
    z3_status: str
    is_compliant: bool
    violations: list[ViolationDetail] = Field(default_factory=list)
    legal_thresholds: dict[str, Any] = Field(default_factory=dict)
    explanation: str
    extraction_mode: str
    duration_ms: float


class AuditRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    created_at: datetime
    user_input: str
    scenario_type: str | None
    legal_thresholds: dict[str, Any] | None
    z3_status: str | None
    is_compliant: bool | None
    violations: list[dict[str, Any]] | None
    explanation: str | None
    duration_ms: float | None


class AuditListResponse(BaseModel):
    items: list[AuditRecord]
    total: int
    limit: int
    offset: int
