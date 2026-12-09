"""The fact sheet: what the machine read from a text, fact by fact, for a person to confirm before Z3 decides.

Each row carries the value read, how sure the reading is, who proposed it, and the spans of the (redacted) text
it came from, so a person can see "Biện pháp bảo mật: có" next to "mã hóa đã bị xóa" and correct it.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from forensics.facts import FACT_MODELS, ScenarioType
from forensics.report import SCENARIO_LABELS
from forensics.rules.engine import Evaluation, facts_in_play
from forensics.semantic.parser import ParseOutcome


class FactStatus(StrEnum):
    STATED = "stated"  # the text says it; the evidence shows where
    NOT_STATED = "not_stated"  # the text does not say it (a trigger it does not mention reads as "no")
    UNCERTAIN = "uncertain"  # the text mentions it, but the reading is unsure


class FactSource(StrEnum):
    KEYWORD = "keyword"
    LLM = "llm"


_KINDS = {bool | None: "boolean", int | None: "integer", float | None: "number"}


@dataclass(frozen=True)
class Evidence:
    start: int
    end: int
    text: str


@dataclass(frozen=True)
class FactReading:
    name: str
    label: str
    kind: str  # boolean | integer | number
    value: Any
    status: FactStatus
    source: FactSource
    evidence: tuple[Evidence, ...]
    # A rule that may apply to this text reads the fact, or the fact decides whether a rule applies.
    used_by_rules: bool


@dataclass(frozen=True)
class ScenarioReading:
    scenario: ScenarioType
    label: str
    facts: tuple[FactReading, ...]

    def values(self) -> dict[str, Any]:
        return {f.name: f.value for f in self.facts}


def _evidence(text: str, spans: Any) -> tuple[Evidence, ...]:
    return tuple(Evidence(a, b, text[a:b]) for a, b in sorted(set(spans)))


def read_scenario(parsed: ParseOutcome, text: str, evaluation: Evaluation) -> ScenarioReading:
    """The fact sheet of one scenario. `text` is the redacted text the parser read; `evaluation` is Z3's verdict
    on the machine-read facts, which says which facts are in play."""
    assert parsed.facts is not None
    model = FACT_MODELS[parsed.scenario]
    values = parsed.facts.model_dump()
    keyword = (parsed.keyword_facts or parsed.facts).model_dump()
    used = facts_in_play(evaluation)
    rows = []
    for name, info in model.model_fields.items():
        value, spans = values[name], parsed.evidence.get(name, ())
        quote = parsed.llm_quotes.get(name)
        if keyword[name] is None and value is not None:
            # Filled by the LLM: stated only when its quote is in the text verbatim.
            source, spans = FactSource.LLM, (quote,) if quote else ()
            status = FactStatus.STATED if quote else FactStatus.UNCERTAIN
        elif keyword[name] is not None and value is None:
            # The LLM disagreed with the keywords, so the fact was dropped: a person decides.
            source, status = FactSource.KEYWORD, FactStatus.UNCERTAIN
            spans = (*spans, quote) if quote else spans
        else:
            source = FactSource.KEYWORD
            if value is None:
                status = FactStatus.UNCERTAIN if spans else FactStatus.NOT_STATED
            else:
                status = FactStatus.STATED if spans else FactStatus.NOT_STATED
        rows.append(
            FactReading(
                name=name,
                label=info.description or name,
                kind=_KINDS[info.annotation],
                value=value,
                status=status,
                source=source,
                evidence=_evidence(text, spans),
                used_by_rules=name in used,
            )
        )
    return ScenarioReading(parsed.scenario, SCENARIO_LABELS[parsed.scenario], tuple(rows))
