"""Decide each check with Z3 from the facts the text states; missing facts stay free variables.

For a check `trigger -> requirement`, with known facts and axioms as premises:
  - premises entail trigger and not requirement  -> VIOLATED
  - premises entail not trigger                  -> NOT_APPLICABLE
  - premises entail trigger and requirement      -> SATISFIED
  - premises entail the implication only         -> NOT_APPLICABLE (holds whatever the trigger is)
  - otherwise                                    -> UNDETERMINED, with the missing facts it depends on

Overall status: any violation -> violation; else any undetermined check, contradictory facts, a solver
timeout or no check that actually applied -> needs_review; else compliant. A missing fact never makes
a text compliant.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from pydantic import BaseModel
from z3 import And, Bool, BoolRef, BoolVal, Implies, Not, Real, Solver, sat, unsat

from forensics.facts import FACT_MODELS, ScenarioType

from .catalog import RULES, Check

# Z3's Python API shares one global context and is not thread-safe. Checks run in worker threads
# (api.deps), and a timed-out thread keeps running, so every use of Z3 goes through this lock.
Z3_LOCK = threading.Lock()


class Status(StrEnum):
    COMPLIANT = "compliant"
    VIOLATION = "violation"
    NEEDS_REVIEW = "needs_review"
    OUT_OF_SCOPE = "out_of_scope"


class Outcome(StrEnum):
    VIOLATED = "violated"
    SATISFIED = "satisfied"
    NOT_APPLICABLE = "not_applicable"
    UNDETERMINED = "undetermined"


@dataclass(frozen=True)
class CheckResult:
    check: Check
    outcome: Outcome
    depends_on: tuple[str, ...]  # facts the check reads
    missing: tuple[str, ...] = ()


@dataclass
class Evaluation:
    scenario: ScenarioType
    status: Status
    results: list[CheckResult] = field(default_factory=list)
    missing_facts: list[str] = field(default_factory=list)
    contradictory: bool = False

    @property
    def violations(self) -> list[CheckResult]:
        return [r for r in self.results if r.outcome == Outcome.VIOLATED]

    def coverage(self, known: set[str]) -> float:
        """Share of the facts the applicable checks read that the text states (1.0 = nothing missing)."""
        applicable = [r for r in self.results if r.outcome != Outcome.NOT_APPLICABLE] or self.results
        relevant = {name for r in applicable for name in r.depends_on}
        return round(len(relevant & known) / len(relevant), 2) if relevant else 1.0


class _Recorder(dict):
    """Fact name -> z3 variable; remembers which facts a formula touched."""

    def __init__(self, variables: dict[str, Any]) -> None:
        super().__init__(variables)
        self.touched: set[str] = set()

    def __getitem__(self, name: str) -> Any:
        self.touched.add(name)
        return super().__getitem__(name)


def _variables(model: type[BaseModel]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, info in model.model_fields.items():
        out[name] = Bool(name) if info.annotation == bool | None else Real(name)
    return out


def _bindings(variables: dict[str, Any], facts: dict[str, Any]) -> list[BoolRef]:
    out: list[BoolRef] = []
    for name, var in variables.items():
        value = facts.get(name)
        if isinstance(var, BoolRef):
            if value is not None:
                out.append(var == BoolVal(bool(value)))
        else:
            out.append(var >= 0)
            if value is not None:
                out.append(var == value)
    return out


class _Prover:
    def __init__(self, premises: list[BoolRef], timeout_ms: int) -> None:
        self._premises = premises
        self._timeout_ms = timeout_ms
        self.timed_out = False

    def consistent(self) -> bool:
        return self._check(BoolVal(True)) == sat

    def entails(self, formula: BoolRef) -> bool:
        return self._check(Not(formula)) == unsat

    def _check(self, extra: BoolRef):
        solver = Solver()
        solver.set("timeout", self._timeout_ms)
        solver.add(*self._premises, extra)
        result = solver.check()
        if result not in (sat, unsat):
            self.timed_out = True
        return result


def evaluate(scenario: ScenarioType, facts: BaseModel | None, timeout_ms: int = 5000) -> Evaluation:
    if scenario == ScenarioType.UNKNOWN or facts is None:
        return Evaluation(scenario=ScenarioType.UNKNOWN, status=Status.OUT_OF_SCOPE)
    with Z3_LOCK:
        return _evaluate(scenario, facts, timeout_ms)


def _evaluate(scenario: ScenarioType, facts: BaseModel, timeout_ms: int) -> Evaluation:

    rules = RULES[scenario]
    known = facts.model_dump(exclude_none=True)
    variables = _variables(FACT_MODELS[scenario])
    axioms = rules.axioms(_Recorder(variables))
    prover = _Prover(_bindings(variables, known) + axioms, timeout_ms)

    if not prover.consistent():
        return Evaluation(scenario=scenario, status=Status.NEEDS_REVIEW, contradictory=True)

    results = [_decide(check, variables, known, prover) for check in rules.checks]
    missing = list(dict.fromkeys(m for r in results for m in r.missing))
    outcomes = {r.outcome for r in results}
    if Outcome.VIOLATED in outcomes:
        status = Status.VIOLATION
    elif Outcome.UNDETERMINED in outcomes or prover.timed_out or Outcome.SATISFIED not in outcomes:
        status = Status.NEEDS_REVIEW
    else:
        status = Status.COMPLIANT
    return Evaluation(scenario=scenario, status=status, results=results, missing_facts=missing)


def _decide(check: Check, variables: dict[str, Any], known: dict[str, Any], prover: _Prover) -> CheckResult:
    v = _Recorder(variables)
    trigger, requirement = check.trigger(v), check.requirement(v)
    reads = tuple(sorted(v.touched))
    if prover.entails(And(trigger, Not(requirement))):
        return CheckResult(check, Outcome.VIOLATED, reads)
    if prover.entails(Not(trigger)):
        return CheckResult(check, Outcome.NOT_APPLICABLE, reads)
    if prover.entails(Implies(trigger, requirement)):
        applied = prover.entails(trigger)
        return CheckResult(check, Outcome.SATISFIED if applied else Outcome.NOT_APPLICABLE, reads)
    return CheckResult(check, Outcome.UNDETERMINED, reads, tuple(n for n in reads if n not in known))
