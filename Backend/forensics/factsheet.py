"""The fact sheet: what the machine read from a text, fact by fact, for a person to confirm before Z3 decides.

Each row carries the value read, how sure the reading is, who proposed it, and the spans of the (redacted) text
it came from, so a person can see "Biện pháp bảo mật: có" next to "mã hóa đã bị xóa" and correct it.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ValidationError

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
    # Not read, and a check that may apply cannot be decided without it: the person must answer (or say unknown).
    needs_answer: bool = False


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
                needs_answer=value is None and name in evaluation.missing_facts,
            )
        )
    return ScenarioReading(parsed.scenario, SCENARIO_LABELS[parsed.scenario], tuple(rows))


# ── Confirmation: the facts a person sends back ───────────────────────────


class ConfirmationError(ValueError):
    """The confirmed facts do not fit the fact sheet; the message is for the user (Vietnamese)."""


def as_record(readings: tuple[ScenarioReading, ...]) -> list[dict[str, Any]]:
    """The fact sheet as plain JSON, as it is stored until confirmed."""
    return [asdict(r) for r in readings]


def summary(stored: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What the audit log keeps of a stored fact sheet: value, status and source per fact (no evidence text)."""
    return [
        {
            "scenario": r["scenario"],
            "facts": {f["name"]: {k: f[k] for k in ("value", "status", "source")} for f in r["facts"]},
        }
        for r in stored
    ]


def confirm(stored: list[dict[str, Any]], submitted: dict[str, dict[str, Any]]) -> dict[ScenarioType, BaseModel]:
    """Validate the confirmed facts against the stored sheet: exactly its scenarios, every fact in play present
    (null = not known), values of the declared type (strict: no "yes" for a boolean, no 1 for True). A fact no rule
    reads may be left out: it counts as not known (null), never as the machine's value, because a trigger the person
    changed can bring a rule, and the facts it reads, into play."""
    expected = [r["scenario"] for r in stored]
    if set(submitted) != set(expected):
        raise ConfirmationError(
            f"Cần xác nhận đúng các lĩnh vực của bản trích xuất: {', '.join(expected) or 'không có'}."
        )
    confirmed: dict[ScenarioType, BaseModel] = {}
    for reading in stored:
        scenario, values = ScenarioType(reading["scenario"]), submitted[reading["scenario"]]
        missing = [f["label"] for f in reading["facts"] if f["used_by_rules"] and f["name"] not in values]
        if missing:
            raise ConfirmationError(f"Chưa xác nhận: {'; '.join(missing)}. Gửi null nếu chưa rõ.")
        try:
            confirmed[scenario] = FACT_MODELS[scenario].model_validate(values, strict=True)
        except ValidationError as exc:
            fields = sorted({str(e["loc"][0]) for e in exc.errors() if e["loc"]})
            raise ConfirmationError(f"Giá trị không hợp lệ ({reading['scenario']}): {', '.join(fields)}.") from None
    return confirmed


def changes(stored: list[dict[str, Any]], submitted: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Rows the person sent with a value different from what the machine read (left-out rows are not changes)."""
    out = []
    for reading in stored:
        values = submitted[reading["scenario"]]
        for fact in reading["facts"]:
            if fact["name"] in values and values[fact["name"]] != fact["value"]:
                out.append(
                    {
                        "scenario": reading["scenario"],
                        "fact": fact["name"],
                        "label": fact["label"],
                        "machine_value": fact["value"],
                        "confirmed_value": values[fact["name"]],
                    }
                )
    return out
