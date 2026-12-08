"""Audit pipeline: parse -> rule engine (Z3) -> Vietnamese template. Plain functions, no graph runtime.

A text can name several scenarios (a contract that also processes biometric data). Each is judged on its
own; the overall status is the worst of the scenarios whose rules actually apply.
"""

from __future__ import annotations

import logging
import re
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
# Words that often mark an exception, a reversal or a partial measure ("ngoại trừ", "đã tắt", "bị từ chối",
# "mỗi ngày", "bản nháp"). The keyword parser reads many of them, not all; a compliant verdict on a text that
# holds one is reported as needs review, never as compliant. "riêng lẻ" and "khấu trừ" are ordinary terms.
_DOUBT = re.compile(
    r"\b(?:ngoại trừ|riêng(?! lẻ)|(?<!khấu )trừ|(?<!tóm )tắt|gỡ|ngưng|ngừng|vô hiệu|từ chối|thu hồi|bản nháp"
    r"|dự thảo|mỗi|một phần|thì chưa|không đủ điều kiện|hết hạn)\b"
)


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


def _left_ms(deadline: float) -> int:
    return max(0, int((deadline - time.monotonic()) * 1000))


class AuditPipeline:
    def __init__(self, settings: Settings) -> None:
        self._parser = SemanticParser(settings)
        self._timeout_ms = settings.z3_timeout_ms

    def _judge(self, parsed: ParseOutcome, deadline: float, doubt: str) -> Section:
        evaluation = evaluate(parsed.scenario, parsed.facts, _left_ms(deadline))
        facts = parsed.facts
        unconfirmed = False
        # LLM-proposed facts may raise a violation or a question, but never outweigh the keyword facts: a
        # violation the keyword facts alone prove stands whatever the merged facts say, and a text the keyword
        # facts leave open is a question, not compliant.
        if parsed.keyword_facts not in (None, parsed.facts) and evaluation.status != Status.VIOLATION:
            by_keywords = evaluate(parsed.scenario, parsed.keyword_facts, _left_ms(deadline))
            if by_keywords.status == Status.VIOLATION:
                evaluation, facts = by_keywords, parsed.keyword_facts
            elif evaluation.status == Status.COMPLIANT and by_keywords.status != Status.COMPLIANT:
                evaluation, facts = by_keywords, parsed.keyword_facts
                evaluation.status, unconfirmed = Status.NEEDS_REVIEW, True
        if evaluation.status == Status.COMPLIANT and doubt:
            evaluation.status = Status.NEEDS_REVIEW
        else:
            doubt = ""
        known = facts.model_dump(exclude_none=True) if facts is not None else {}
        return Section(evaluation, known, unconfirmed, doubt)

    def run(self, text: str) -> AuditOutcome:
        started = time.perf_counter()
        parsed = self._parser.parse(text)
        # One solver budget for the whole request, however many scenarios it names.
        deadline = time.monotonic() + self._timeout_ms / 1000
        found = _DOUBT.search(text.lower())
        judged = [self._judge(p, deadline, found.group(0) if found else "") for p in parsed]
        sections = [s for s in judged if _applies(s.evaluation)] or judged[:1]
        status = min((s.evaluation.status for s in sections), key=_SEVERITY.index)
        deciding = next(s for s in sections if s.evaluation.status == status)

        confidence = min(s.evaluation.coverage(set(s.facts)) if s.evaluation.results else 1.0 for s in sections)
        llm_confidence = [p.llm_confidence for p in parsed if p.llm_confidence is not None]
        if llm_confidence:
            confidence = min(confidence, *llm_confidence)

        missing = {
            (f, fact_question(s.evaluation.scenario, f)): None for s in sections for f in s.evaluation.missing_facts
        }
        outcome = AuditOutcome(
            scenario=deciding.evaluation.scenario.value,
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
