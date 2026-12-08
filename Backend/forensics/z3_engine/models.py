"""Result models of the Z3 verification engine."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field


class VerificationStatus(StrEnum):
    SAT = "SAT"  # facts consistent with every encoded rule
    UNSAT = "UNSAT"  # facts contradict at least one rule
    UNKNOWN = "UNKNOWN"  # not verified (unknown scenario, solver error)


class RuleSeverity(StrEnum):
    CRITICAL = "critical"
    WARNING = "warning"
    INFO = "info"


class RuleViolation(BaseModel):
    rule_name: str
    rule_description: str
    severity: RuleSeverity = RuleSeverity.CRITICAL
    violation_detail: str
    legal_reference: str = ""


class VerificationResult(BaseModel):
    status: VerificationStatus
    is_compliant: bool
    violations: list[RuleViolation] = Field(default_factory=list)
    rules_checked: list[str] = Field(default_factory=list)
    verification_time_ms: float = 0.0
