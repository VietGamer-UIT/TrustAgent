"""Score the pipeline against tests/fixtures/golden_cases.jsonl.

Usage: python scripts/eval_golden.py [--mode keyword|llm] [--min ACCURACY] [--json]

A case counts as correct only if scenario, status and the set of violated rules all match.
Keyword mode (default) is deterministic and free. LLM mode runs only when GEMINI_API_KEY or GOOGLE_API_KEY
is already in this process's environment; it never reads .env. Each LLM-mode run makes one Gemini call per case.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "Backend")]

from forensics.config import Settings  # noqa: E402
from forensics.pipeline import AuditPipeline  # noqa: E402

CASES = ROOT / "tests" / "fixtures" / "golden_cases.jsonl"


def load_cases(path: Path = CASES) -> list[dict]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [case for case in map(json.loads, filter(None, lines)) if "_comment" not in case]


def evaluate(cases: list[dict], pipeline: AuditPipeline) -> dict:
    by_scenario: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    by_status: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    scenario_ok = status_ok = correct = 0
    misses = []
    for case in cases:
        out = pipeline.run(case["text"])
        rules = sorted(v["rule"] for v in out.violations)
        s_ok = out.scenario == case["expected_scenario"]
        st_ok = out.status == case["expected_status"]
        ok = s_ok and st_ok and rules == sorted(case["expected_rules"])
        scenario_ok += s_ok
        status_ok += st_ok
        correct += ok
        for bucket, key in ((by_scenario, case["expected_scenario"]), (by_status, case["expected_status"])):
            bucket[key][0] += ok
            bucket[key][1] += 1
        if not ok:
            misses.append({"id": case["id"], "got": [out.scenario, out.status, rules], "mode": out.extraction_mode})
    n = len(cases)
    return {
        "cases": n,
        "accuracy": round(correct / n, 3),
        "scenario_accuracy": round(scenario_ok / n, 3),
        "status_accuracy": round(status_ok / n, 3),
        "by_scenario": {k: f"{c}/{t}" for k, (c, t) in sorted(by_scenario.items())},
        "by_status": {k: f"{c}/{t}" for k, (c, t) in sorted(by_status.items())},
        "misses": misses,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("keyword", "llm"), default="keyword")
    parser.add_argument("--min", type=float, default=None, help="fail if accuracy is below this")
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
    report = {"mode": args.mode, **evaluate(load_cases(), AuditPipeline(settings))}

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"mode={report['mode']} cases={report['cases']} accuracy={report['accuracy']:.3f}")
        print(f"scenario_accuracy={report['scenario_accuracy']:.3f} status_accuracy={report['status_accuracy']:.3f}")
        print("by scenario:", report["by_scenario"])
        print("by status:  ", report["by_status"])
        for miss in report["misses"]:
            print("MISS", miss["id"], miss["got"])
    if args.min is not None and report["accuracy"] < args.min:
        print(f"FAIL: accuracy {report['accuracy']:.3f} < {args.min:.3f}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
