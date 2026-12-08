"""Audit pipeline: parse -> legal thresholds -> Z3 -> explanation. Plain functions, no graph runtime."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

from forensics.config import Settings
from forensics.rag.extractor import FALLBACK_THRESHOLDS, ThresholdExtractor
from forensics.rag.retriever import LegalRetriever
from forensics.semantic.parser import SemanticParser, explain_result
from forensics.semantic.schemas import ScenarioType
from forensics.z3_engine.models import VerificationStatus
from forensics.z3_engine.rules.base_rule import BusinessRule
from forensics.z3_engine.rules.vn_bond_rule import VietnamBondRule
from forensics.z3_engine.rules.vn_contract_penalty_rule import VietnamContractPenaltyRule
from forensics.z3_engine.rules.vn_data_law_rule import VietnamDataLawRule
from forensics.z3_engine.rules.vn_dp_rule import VietnamDataProtectionRule
from forensics.z3_engine.rules.vn_tax_mgmt_rule import VietnamTaxMgmtRule
from forensics.z3_engine.rules.vn_tax_register_rule import VietnamTaxRegisterRule
from forensics.z3_engine.solver import TrustAgentSolver

logger = logging.getLogger(__name__)

RULES: tuple[BusinessRule, ...] = (
    VietnamDataProtectionRule(),
    VietnamBondRule(),
    VietnamTaxMgmtRule(),
    VietnamTaxRegisterRule(),
    VietnamDataLawRule(),
    VietnamContractPenaltyRule(),
)

UNKNOWN_EXPLANATION = (
    "⚠️ Không nhận diện được lĩnh vực pháp lý được hỗ trợ. TrustAgent hiện kiểm chứng: "
    "bảo vệ dữ liệu cá nhân (NĐ 356/2025), luật dữ liệu (NĐ 165/2025), trái phiếu doanh nghiệp "
    "(NĐ 200/2026), quản lý thuế (NĐ 252/2026), đăng ký thuế (TT 90/2026), phạt vi phạm hợp đồng "
    "(Điều 301 Luật Thương mại 2005)."
)


@dataclass
class AuditOutcome:
    scenario: str
    z3_status: str
    is_compliant: bool
    violations: list[dict[str, Any]] = field(default_factory=list)
    legal_thresholds: dict[str, int] = field(default_factory=dict)
    explanation: str = ""
    extraction_mode: str = "keyword"
    duration_ms: float = 0.0


class AuditPipeline:
    def __init__(self, settings: Settings) -> None:
        self._parser = SemanticParser(settings)
        self._solver = TrustAgentSolver(timeout_ms=settings.z3_timeout_ms)
        for rule in RULES:
            self._solver.register_rule(rule)
        self._retriever = LegalRetriever()
        self._extractor = ThresholdExtractor()

    def run(self, text: str) -> AuditOutcome:
        started = time.perf_counter()
        parsed = self._parser.parse(text)
        result = parsed.result
        scenario = result.scenario_type

        if scenario == ScenarioType.UNKNOWN:
            outcome = AuditOutcome(
                scenario=scenario.value,
                z3_status=VerificationStatus.UNKNOWN.value,
                is_compliant=False,
                explanation=UNKNOWN_EXPLANATION,
                extraction_mode=parsed.extraction_mode,
            )
        else:
            thresholds = self._thresholds(scenario.value)
            verification = self._solver.verify(
                data=result.to_z3_data(),
                rule_names=result.get_applicable_rules(),
                dynamic_thresholds=thresholds or None,
            )
            violations = [v.model_dump(mode="json") for v in verification.violations]
            outcome = AuditOutcome(
                scenario=scenario.value,
                z3_status=verification.status.value,
                is_compliant=verification.is_compliant,
                violations=violations,
                legal_thresholds=thresholds,
                explanation=explain_result(text, verification.status.value, verification.violations, scenario.value),
                extraction_mode=parsed.extraction_mode,
            )
        outcome.duration_ms = round((time.perf_counter() - started) * 1000, 2)
        logger.info(
            "audit done scenario=%s z3=%s mode=%s ms=%.1f",
            outcome.scenario,
            outcome.z3_status,
            outcome.extraction_mode,
            outcome.duration_ms,
        )
        return outcome

    def _thresholds(self, scenario: str) -> dict[str, int]:
        if scenario not in FALLBACK_THRESHOLDS:
            return {}
        return self._extractor.extract(scenario, self._retriever.get_legal_text(scenario))
