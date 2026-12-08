"""Audit pipeline: parse -> rule engine (Z3) -> Vietnamese template. Plain functions, no graph runtime.

A text can name several scenarios (a contract that also processes biometric data). Each is judged on its
own; the overall status is the worst of the scenarios whose rules actually apply.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

from forensics.config import Settings
from forensics.facts import fact_question
from forensics.report import Section, explain
from forensics.rules.engine import Evaluation, Outcome, Status, evaluate
from forensics.semantic.parser import ParseOutcome, SemanticParser

logger = logging.getLogger(__name__)

_SEVERITY = [Status.VIOLATION, Status.NEEDS_REVIEW, Status.COMPLIANT, Status.OUT_OF_SCOPE]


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


def _applies(evaluation: Evaluation) -> bool:
    """A scenario counts towards the verdict when one of its rules applies or its facts could not be read."""
    return (
        evaluation.contradictory
        or evaluation.timed_out
        or any(r.outcome != Outcome.NOT_APPLICABLE for r in evaluation.results)
    )


class AuditPipeline:
    def __init__(self, settings: Settings) -> None:
        self._parser = SemanticParser(settings)
        self._timeout_ms = settings.z3_timeout_ms

    def _judge(self, parsed: ParseOutcome) -> Section:
        evaluation = evaluate(parsed.scenario, parsed.facts, self._timeout_ms)
        facts = parsed.facts
        unconfirmed = False
        # LLM-proposed facts may raise a violation or a question, but not clear a text on their own.
        if evaluation.status == Status.COMPLIANT and parsed.keyword_facts not in (None, parsed.facts):
            by_keywords = evaluate(parsed.scenario, parsed.keyword_facts, self._timeout_ms)
            if by_keywords.status != Status.COMPLIANT:
                evaluation, facts, unconfirmed = by_keywords, parsed.keyword_facts, True
                evaluation.status = Status.NEEDS_REVIEW
        known = facts.model_dump(exclude_none=True) if facts is not None else {}
        return Section(evaluation, known, unconfirmed)

    def run(self, text: str) -> AuditOutcome:
        started = time.perf_counter()
        parsed = self._parser.parse(text)
        judged = [self._judge(p) for p in parsed]
        sections = [s for s in judged if _applies(s.evaluation)] or judged[:1]
        status = min((s.evaluation.status for s in sections), key=_SEVERITY.index)

        confidence = min(s.evaluation.coverage(set(s.facts)) if s.evaluation.results else 1.0 for s in sections)
        llm_confidence = [p.llm_confidence for p in parsed if p.llm_confidence is not None]
        if llm_confidence:
            confidence = min(confidence, *llm_confidence)

        missing = {
            (f, fact_question(s.evaluation.scenario, f)): None for s in sections for f in s.evaluation.missing_facts
        }
        outcome = AuditOutcome(
            scenario=sections[0].evaluation.scenario.value,
            status=status.value,
            violations=[
                {
                    "rule": r.check.id,
                    "title": r.check.title,
                    "detail": r.check.violation(s.facts),
                    "legal_reference": r.check.citation,
                }
                for s in sections
                for r in s.evaluation.violations
            ],
            missing_facts=[{"fact": f, "question": q} for f, q in missing],
            explanation=explain(sections, status),
            extraction_mode=parsed[0].extraction_mode,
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
