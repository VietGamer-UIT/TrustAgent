"""Audit pipeline: parse -> rule engine (Z3) -> Vietnamese template. Plain functions, no graph runtime."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

from forensics.config import Settings
from forensics.facts import fact_question
from forensics.report import explain
from forensics.rules.engine import Status, evaluate
from forensics.semantic.parser import SemanticParser

logger = logging.getLogger(__name__)


@dataclass
class AuditOutcome:
    scenario: str
    status: str
    violations: list[dict[str, Any]] = field(default_factory=list)
    missing_facts: list[dict[str, str]] = field(default_factory=list)
    explanation: str = ""
    extraction_mode: str = "keyword"
    confidence: float = 1.0
    duration_ms: float = 0.0

    @property
    def is_compliant(self) -> bool:
        return self.status == Status.COMPLIANT


class AuditPipeline:
    def __init__(self, settings: Settings) -> None:
        self._parser = SemanticParser(settings)
        self._timeout_ms = settings.z3_timeout_ms

    def run(self, text: str) -> AuditOutcome:
        started = time.perf_counter()
        parsed = self._parser.parse(text)
        evaluation = evaluate(parsed.scenario, parsed.facts, self._timeout_ms)
        known = parsed.facts.model_dump(exclude_none=True) if parsed.facts is not None else {}

        confidence = evaluation.coverage(set(known)) if evaluation.results else 1.0
        if parsed.llm_confidence is not None:
            confidence = min(confidence, parsed.llm_confidence)

        outcome = AuditOutcome(
            scenario=evaluation.scenario.value,
            status=evaluation.status.value,
            violations=[
                {
                    "rule": r.check.id,
                    "title": r.check.title,
                    "detail": r.check.violation(known),
                    "legal_reference": r.check.citation,
                }
                for r in evaluation.violations
            ],
            missing_facts=[
                {"fact": f, "question": fact_question(evaluation.scenario, f)} for f in evaluation.missing_facts
            ],
            explanation=explain(evaluation, known),
            extraction_mode=parsed.extraction_mode,
            confidence=round(confidence, 2),
        )
        outcome.duration_ms = round((time.perf_counter() - started) * 1000, 2)
        logger.info(
            "audit done scenario=%s status=%s mode=%s ms=%.1f",
            outcome.scenario,
            outcome.status,
            outcome.extraction_mode,
            outcome.duration_ms,
        )
        return outcome
