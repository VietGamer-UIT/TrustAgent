"""Decide each check with Z3 from the facts the text states; missing facts stay free variables.

For a check `trigger -> requirement`, with known facts and axioms as premises:
  - premises entail trigger and not requirement  -> VIOLATED
  - premises entail not trigger                  -> NOT_APPLICABLE
  - premises entail trigger and requirement      -> SATISFIED
  - premises entail the implication only         -> NOT_APPLICABLE (holds whatever the trigger is)
  - otherwise                                    -> UNDETERMINED, with the missing facts it depends on

Overall status: any violation -> violation; else any undetermined check, contradictory facts, a solver
timeout or no check that actually applied -> needs_review; else compliant. A missing fact never makes
a text compliant. `timeout_ms` is the budget for the whole evaluation, not for each solver call.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cache
from typing import Any

from pydantic import BaseModel
from z3 import And, Bool, BoolRef, BoolVal, Implies, Not, Real, Solver, sat, unsat
from z3.z3util import get_vars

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
    timed_out: bool = False

    @property
    def violations(self) -> list[CheckResult]:
        return [r for r in self.results if r.outcome == Outcome.VIOLATED]

    def coverage(self, known: set[str]) -> float:
        """Share of the facts the applicable checks read that are settled (1.0 = nothing missing).

        A decided check (violated or satisfied) had what it needed, so its facts count as settled even when
        the text gives them only through others ("8% giá trị phần bị vi phạm" fixes no amount, yet decides).
        """
        applicable = [r for r in self.results if r.outcome != Outcome.NOT_APPLICABLE] or self.results
        relevant = {name for r in applicable for name in r.depends_on}
        decided = {
            name for r in applicable if r.outcome in (Outcome.VIOLATED, Outcome.SATISFIED) for name in r.depends_on
        }
        return round(len(relevant & (known | decided)) / len(relevant), 2) if relevant else 1.0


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
        self._deadline = time.monotonic() + timeout_ms / 1000
        self.timed_out = False

    def check(self) -> Any:
        return self._check(BoolVal(True))

    def entails(self, formula: BoolRef) -> bool:
        return self._check(Not(formula)) == unsat

    def _solver(self, extra: BoolRef) -> Solver | None:
        left_ms = int((self._deadline - time.monotonic()) * 1000)
        if left_ms <= 0:
            self.timed_out = True
            return None
        solver = Solver()
        solver.set("timeout", left_ms)
        solver.add(*self._premises, extra)
        return solver

    def _check(self, extra: BoolRef) -> Any:
        solver = self._solver(extra)
        result = solver.check() if solver is not None else None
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

    consistent = prover.check()
    if consistent != sat:
        return Evaluation(
            scenario=scenario,
            status=Status.NEEDS_REVIEW,
            contradictory=consistent == unsat,
            timed_out=consistent != unsat,
        )

    results = [_decide(check, variables, known, prover) for check in rules.checks]
    missing = list(dict.fromkeys(m for r in results for m in r.missing))
    outcomes = {r.outcome for r in results}
    if Outcome.VIOLATED in outcomes:
        status = Status.VIOLATION
    elif Outcome.UNDETERMINED in outcomes or prover.timed_out or Outcome.SATISFIED not in outcomes:
        status = Status.NEEDS_REVIEW
    else:
        status = Status.COMPLIANT
    return Evaluation(
        scenario=scenario,
        status=status,
        results=results,
        missing_facts=missing,
        timed_out=prover.timed_out,
    )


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


@cache
def trigger_facts(scenario: ScenarioType) -> frozenset[str]:
    """The facts that decide whether a check of the scenario applies at all."""
    rules = RULES[scenario]
    with Z3_LOCK:
        v = _Recorder(_variables(FACT_MODELS[scenario]))
        for check in rules.checks:
            check.trigger(v)
    return frozenset(v.touched)


def facts_in_play(evaluation: Evaluation) -> frozenset[str]:
    """Facts that matter for this text: the triggers, and every fact a check that may apply reads."""
    if evaluation.scenario == ScenarioType.UNKNOWN:
        return frozenset()
    in_play = {name for r in evaluation.results if r.outcome != Outcome.NOT_APPLICABLE for name in r.depends_on}
    if not evaluation.results:  # contradictory or timed out: every fact may matter
        in_play = set(FACT_MODELS[evaluation.scenario].model_fields)
    in_play |= trigger_facts(evaluation.scenario)
    # An axiom ties facts together (a percentage of the contract fixes the penalty amount), so a fact linked to
    # one in play decides the verdict too.
    links = _axiom_links(evaluation.scenario)
    grown = True
    while grown:
        grown = False
        for linked in links:
            if linked & in_play and not linked <= in_play:
                in_play |= linked
                grown = True
    return frozenset(in_play)


@cache
def _axiom_links(scenario: ScenarioType) -> tuple[frozenset[str], ...]:
    """The facts each axiom of the scenario reads."""
    with Z3_LOCK:
        axioms = RULES[scenario].axioms(_variables(FACT_MODELS[scenario]))
        return tuple(frozenset(str(var) for var in get_vars(axiom)) for axiom in axioms)
