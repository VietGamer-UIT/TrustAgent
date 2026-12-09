"""Score the reader and the rules against tests/fixtures/golden_cases.jsonl and unusual_phrasing.jsonl.

Usage: python scripts/eval_golden.py [--mode keyword|llm] [--json]

Three numbers per set, with case counts:
  (a) verdict on machine facts: what Z3 says on the facts the reader proposed, before anyone confirms them
      (scenario, status and the set of violated rules must all match);
  (b) facts matching gold_facts: every fact of the gold scenarios, machine value against the hand-written value
      (null against null counts as a match: "the text does not say" is a reading too);
  (c) verdict on gold_facts: what Z3 says on the hand-written facts. Anything below 100% is a fault in a rule.
For the unusual set also:
  evidence: cases where every row the misleading phrase can mislead and the reader filled with a wrong value
            shows the phrase in its evidence, so the person confirming sees the words that matter. A row the reader
            left empty is not a misreading: it goes as unknown unless the person fills it in, which can only lead to
            needs_review (counted separately). A case whose area the reader does not
            recognise is read with the area added, as a person does in the UI;
  corrected: cases where correcting those rows to their gold values gives the expected verdict.

Keyword mode (default) is deterministic and free. LLM mode runs only when GEMINI_API_KEY or GOOGLE_API_KEY is
already in this process's environment; it never reads .env, and makes one Gemini call per case. The gates live in
scripts/verify.py.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "Backend")]

from forensics.config import Settings  # noqa: E402
from forensics.facts import FACT_MODELS, ScenarioType  # noqa: E402
from forensics.pipeline import AuditPipeline, Extraction  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"
SETS = {"golden": FIXTURES / "golden_cases.jsonl", "unusual": FIXTURES / "unusual_phrasing.jsonl"}


def load_cases(path: Path) -> list[dict]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [case for case in map(json.loads, filter(None, lines)) if "_comment" not in case]


def _gold(case: dict) -> dict[ScenarioType, dict]:
    return {
        ScenarioType(s): FACT_MODELS[ScenarioType(s)].model_validate(v).model_dump()
        for s, v in case["gold_facts"].items()
    }


def _matches(case: dict, outcome) -> bool:
    rules = sorted(v["rule"] for v in outcome.violations)
    return (
        outcome.scenario == case["expected_scenario"]
        and outcome.status == case["expected_status"]
        and rules == sorted(case["expected_rules"])
    )


def _decide(pipeline: AuditPipeline, facts: dict[ScenarioType, dict], mode: str):
    return pipeline.decide({s: FACT_MODELS[s].model_validate(v) for s, v in facts.items()}, mode)


def _machine(extraction: Extraction) -> dict[ScenarioType, dict]:
    return {r.scenario: r.values() for r in extraction.readings}


def _ratio(hit: int, total: int) -> dict:
    return {"hit": hit, "total": total, "rate": round(hit / total, 3) if total else 1.0}


def evaluate(cases: list[dict], pipeline: AuditPipeline, unusual: bool = False) -> dict:
    verdict_machine = verdict_gold = fact_hits = fact_total = stated_hits = stated_total = filled = 0
    shown = corrected = area_added = left_open = misread = misread_cases = 0
    misses: list[dict] = []
    for case in cases:
        gold = _gold(case)
        machine_outcome = pipeline.run(case["text"])
        gold_outcome = _decide(pipeline, gold, machine_outcome.extraction_mode)
        verdict_machine += _matches(case, machine_outcome)
        verdict_gold += _matches(case, gold_outcome)

        extraction = pipeline.extract(case["text"])
        if unusual and not set(gold) <= {r.scenario for r in extraction.readings}:
            area_added += 1
            extraction = pipeline.extract(case["text"], list(gold))
        machine = _machine(extraction)
        for scenario, values in gold.items():
            read = machine.get(scenario, {})
            for name, want in values.items():
                got = read.get(name)
                fact_total += 1
                fact_hits += got == want
                if want is not None:
                    stated_total += 1
                    stated_hits += got == want
                elif got is not None:
                    filled += 1

        miss = {}
        if not _matches(case, machine_outcome):
            miss["machine"] = [
                machine_outcome.scenario,
                machine_outcome.status,
                sorted(v["rule"] for v in machine_outcome.violations),
            ]
        if not _matches(case, gold_outcome):
            miss["gold"] = [
                gold_outcome.scenario,
                gold_outcome.status,
                sorted(v["rule"] for v in gold_outcome.violations),
            ]

        if unusual:
            rows = {(r.scenario, f.name): f for r in extraction.readings for f in r.facts}
            phrase, hidden, misread_before = case["misleading_phrase"], [], misread
            fixed = {s: dict(v) for s, v in machine.items()}
            for scenario_name, names in case["misleading_facts"].items():
                scenario = ScenarioType(scenario_name)
                for name in names:
                    row, want = rows[(scenario, name)], gold[scenario][name]
                    if row.value is None and want is not None:
                        left_open += 1  # sent as unknown unless the person fills it in, never a reading to trust
                    elif row.value != want:
                        misread += 1
                        if not any(phrase in e.text for e in row.evidence):
                            hidden.append(name)
                    fixed[scenario][name] = want
            shown += not hidden
            misread_cases += misread > misread_before
            fixed_outcome = _decide(pipeline, fixed, extraction.extraction_mode)
            corrected += _matches(case, fixed_outcome)
            if hidden:
                miss["phrase_not_in_evidence"] = hidden
            if not _matches(case, fixed_outcome):
                miss["corrected"] = [fixed_outcome.status, sorted(v["rule"] for v in fixed_outcome.violations)]
        if miss:
            misses.append({"id": case["id"], **miss})

    n = len(cases)
    report = {
        "cases": n,
        "verdict_machine": _ratio(verdict_machine, n),
        "facts": _ratio(fact_hits, fact_total),
        "stated_facts": _ratio(stated_hits, stated_total),
        "facts_filled_not_stated": filled,
        "verdict_gold": _ratio(verdict_gold, n),
        "misses": misses,
    }
    if unusual:
        report |= {
            "evidence_shown": _ratio(shown, n),
            "corrected_verdict": _ratio(corrected, n),
            "area_added": area_added,
            "misleading_rows_misread": misread,
            "cases_with_a_misread_row": misread_cases,
            "misleading_rows_left_open": left_open,
        }
    return report


def _line(label: str, r: dict) -> str:
    return f"{label}: {r['hit']}/{r['total']} = {r['rate']:.3f}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("keyword", "llm"), default="keyword")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    logging.disable(logging.WARNING)
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
    if args.mode == "llm" and not key:
        print("NOT RUN: LLM mode needs GEMINI_API_KEY or GOOGLE_API_KEY in the process environment.")
        return 2
    settings = Settings(
        _env_file=None,
        gemini_api_key=key if args.mode == "llm" else "",
        trustagent_llm_extraction=args.mode == "llm",
        database_url="sqlite+aiosqlite:///:memory:",
    )
    pipeline = AuditPipeline(settings)
    report = {
        "mode": args.mode,
        **{name: evaluate(load_cases(path), pipeline, unusual=name == "unusual") for name, path in SETS.items()},
    }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    for name in SETS:
        r = report[name]
        print(f"{name}: mode={args.mode} cases={r['cases']}")
        print("  " + _line("(a) verdict on machine facts", r["verdict_machine"]))
        print("  " + _line("(b) facts matching gold_facts", r["facts"]), end="")
        print(
            f"  [stated facts read right {r['stated_facts']['hit']}/{r['stated_facts']['total']}, "
            f"facts filled that the text does not state {r['facts_filled_not_stated']}]"
        )
        print("  " + _line("(c) verdict on gold_facts", r["verdict_gold"]))
        if name == "unusual":
            print(
                "  " + _line("evidence: misleading phrase shown on every row it can mislead", r["evidence_shown"]),
                f"(cases with a row read wrong {r['cases_with_a_misread_row']}, rows read wrong "
                f"{r['misleading_rows_misread']}, left empty (unknown) "
                f"{r['misleading_rows_left_open']}; area added by hand in {r['area_added']})",
            )
            print("  " + _line("corrected: right verdict after correcting those rows", r["corrected_verdict"]))
        for miss in r["misses"]:
            print("  MISS", json.dumps(miss, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
