"""Audit pipeline: parse -> rule engine (Z3) -> Vietnamese template. Plain functions, no graph runtime.

A text can name several scenarios (a contract that also processes biometric data). Each is judged on its
own; the overall status is the worst of the scenarios whose rules actually apply.

Three ways in:
  - extract(text) + decide(confirmed facts): the two-step flow. The machine proposes a fact sheet with evidence,
    a person confirms or corrects it, and only then may Z3 call a text compliant.
  - one_step(text): for clients that send one request. Its verdict rests on facts nobody confirmed, so it never
    says compliant: a text with no violation found is NEEDS_CONFIRMATION.
  - run(text): Z3's verdict on the machine-read facts, unchanged; the evaluation measures this.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel

from forensics.config import Settings
from forensics.facts import ScenarioType, fact_question
from forensics.factsheet import ScenarioReading, read_scenario
from forensics.report import NEEDS_CONFIRMATION, Section, explain
from forensics.rules.engine import Evaluation, Outcome, Status, evaluate
from forensics.semantic.parser import ParseOutcome, SemanticParser, parse_named

logger = logging.getLogger(__name__)

_SEVERITY = [Status.VIOLATION, Status.NEEDS_REVIEW, Status.COMPLIANT, Status.OUT_OF_SCOPE]


@dataclass
class AuditOutcome:
    scenario: str
    status: str
    violations: list[dict[str, Any]] = field(default_factory=list)
    missing_facts: list[dict[str, str]] = field(default_factory=list)
    # Every rule of the judged areas and how it came out; returned to the caller, not stored.
    checks: list[dict[str, Any]] = field(default_factory=list)
    explanation: str = ""
    extraction_mode: str = "keyword"
    confidence: float = 1.0
    duration_ms: float = 0.0

    @property
    def is_compliant(self) -> bool:
        return self.status == Status.COMPLIANT


@dataclass(frozen=True)
class Extraction:
    """What the machine read from one (redacted) text, before anyone confirmed it."""

    text: str
    extraction_mode: str
    parsed: tuple[ParseOutcome, ...]
    readings: tuple[ScenarioReading, ...]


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

    def _judge(self, parsed: ParseOutcome, deadline: float) -> Section:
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
        known = facts.model_dump(exclude_none=True) if facts is not None else {}
        return Section(evaluation, known, unconfirmed)

    def extract(self, text: str, named: Iterable[ScenarioType] = ()) -> Extraction:
        """The fact sheet for every scenario the text names, plus those the person named (the machine's list of
        scenarios is a proposal too). None when the text is out of scope and the person named none."""
        parsed = [p for p in self._parser.parse(text) if p.scenario != ScenarioType.UNKNOWN or not named]
        found = {p.scenario for p in parsed}
        parsed = tuple(parsed + [parse_named(text, s) for s in dict.fromkeys(named) if s not in found])
        deadline = time.monotonic() + self._timeout_ms / 1000
        readings = tuple(
            read_scenario(p, text, evaluate(p.scenario, p.facts, _left_ms(deadline)))
            for p in parsed
            if p.facts is not None
        )
        return Extraction(text, parsed[0].extraction_mode, parsed, readings)

    def decide(self, confirmed: dict[ScenarioType, BaseModel], extraction_mode: str) -> AuditOutcome:
        """Z3's verdict on facts a person confirmed; the only verdict that may be compliant."""
        parsed = [ParseOutcome(scenario, facts, extraction_mode) for scenario, facts in confirmed.items()]
        return self._verdict(parsed or [ParseOutcome(ScenarioType.UNKNOWN, None, extraction_mode)], time.perf_counter())

    def one_step(self, text: str) -> tuple[Extraction, AuditOutcome]:
        """Fact sheet and verdict in one call. Nobody confirmed the facts, so compliant becomes NEEDS_CONFIRMATION."""
        started = time.perf_counter()
        extraction = self.extract(text)
        return extraction, self._verdict(list(extraction.parsed), started, machine_read=True)

    def run(self, text: str) -> AuditOutcome:
        started = time.perf_counter()
        return self._verdict(self._parser.parse(text), started)

    def _verdict(self, parsed: list[ParseOutcome], started: float, *, machine_read: bool = False) -> AuditOutcome:
        # One solver budget for the whole request, however many scenarios it names.
        deadline = time.monotonic() + self._timeout_ms / 1000
        judged = [self._judge(p, deadline) for p in parsed]
        sections = [s for s in judged if _applies(s.evaluation)] or judged[:1]
        status = min((s.evaluation.status for s in sections), key=_SEVERITY.index)
        deciding = next(s for s in sections if s.evaluation.status == status)
        unconfirmed = machine_read and status == Status.COMPLIANT

        confidence = min(s.evaluation.coverage(set(s.facts)) if s.evaluation.results else 1.0 for s in sections)
        llm_confidence = [p.llm_confidence for p in parsed if p.llm_confidence is not None]
        if llm_confidence:
            confidence = min(confidence, *llm_confidence)

        missing = {
            (s.evaluation.scenario.value, f, fact_question(s.evaluation.scenario, f)): None
            for s in sections
            for f in s.evaluation.missing_facts
        }
        outcome = AuditOutcome(
            scenario=deciding.evaluation.scenario.value,
            status=NEEDS_CONFIRMATION if unconfirmed else status.value,
            violations=[
                {
                    "rule": r.check.id,
                    "title": r.check.title,
                    "detail": r.check.violation(s.facts),
                    "legal_reference": r.check.citation,
                    "quote": r.check.quote,
                }
                for s in sections
                for r in s.evaluation.violations
            ],
            missing_facts=[{"scenario": a, "fact": f, "question": q} for a, f, q in missing],
            checks=[
                {
                    "rule": r.check.id,
                    "title": r.check.title,
                    "legal_reference": r.check.citation,
                    "scenario": s.evaluation.scenario.value,
                    "outcome": r.outcome.value,
                    "missing": list(r.missing),
                }
                for s in sections
                for r in s.evaluation.results
            ],
            explanation=explain(sections, status, machine_read=machine_read),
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
