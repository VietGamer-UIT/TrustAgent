"""Load test: many people running the two-step check at the same time.

Each simulated person does what the web UI does for one check: load the rule list, send a description to
/api/v1/facts/extract, confirm the facts with /api/v1/facts/verify, then open the log entry. All of them start
within --ramp seconds, so with the defaults 1,000 checks are in flight together.

    python scripts/load_test.py https://trustagent-api.example.vercel.app --users 1000
    python scripts/load_test.py https://trustagent.example.vercel.app --users 50     # through the web UI

The API needs a key: put it in LOAD_TEST_API_KEY (never on the command line). Without that variable the script
talks to the web UI's proxy, which adds the key itself and lets each address send UI_WRITES_PER_MINUTE checks a
minute; one machine is one address, so raise that limit for the test or point the script at the API.
The API limits each tenant to RATE_LIMIT_PER_MINUTE requests a minute; give the load-test tenant room for the run.

Prints latency percentiles per step and the status codes seen, and exits 1 when more than --max-error-rate of the
checks failed or the p95 of a full check is above --max-p95-ms.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import statistics
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from urllib.parse import urlencode

import httpx

# Made-up descriptions; no real company, person or number.
DESCRIPTIONS = [
    "Công ty phát hành trái phiếu 100 tỷ đồng cho nhà đầu tư cá nhân, báo cáo tài chính năm trước chưa được kiểm toán.",
    "Ứng dụng thu thập số điện thoại và vị trí của khách hàng mà không xin đồng ý, dữ liệu lưu không mã hóa.",
    "Doanh nghiệp mới thành lập 20 ngày nhưng chưa đăng ký thuế và chưa có mã số thuế.",
    "Hợp đồng mua bán hàng hóa thỏa thuận phạt vi phạm 15% giá trị phần nghĩa vụ bị vi phạm.",
]
STEPS = ("rules", "extract", "verify", "log", "check")


@dataclass
class Results:
    latency: dict[str, list[float]] = field(default_factory=lambda: defaultdict(list))
    status: Counter[str] = field(default_factory=Counter)
    errors: Counter[str] = field(default_factory=Counter)
    checks_ok: int = 0
    checks_failed: int = 0


async def _call(client: httpx.AsyncClient, results: Results, step: str, method: str, path: str, body=None):
    started = time.perf_counter()
    try:
        response = await client.request(method, path, json=body)
    except httpx.HTTPError as exc:
        results.errors[f"{step}: {type(exc).__name__}"] += 1
        return None
    results.latency[step].append((time.perf_counter() - started) * 1000)
    results.status[f"{step} {response.status_code}"] += 1
    return response if response.status_code == 200 else None


async def one_check(client: httpx.AsyncClient, results: Results) -> None:
    started = time.perf_counter()
    ok = await _call(client, results, "rules", "GET", "/api/v1/rules") is not None
    extracted = await _call(
        client, results, "extract", "POST", "/api/v1/facts/extract", {"description": random.choice(DESCRIPTIONS)}
    )
    verdict = None
    if extracted is not None:
        sheet = extracted.json()
        facts = {
            s["scenario"]: {f["name"]: f["value"] for f in s["facts"] if f["used_by_rules"]} for s in sheet["scenarios"]
        }
        verdict = await _call(
            client,
            results,
            "verify",
            "POST",
            "/api/v1/facts/verify",
            {"extraction_id": sheet["extraction_id"], "facts": facts},
        )
    if verdict is not None:
        ids = urlencode({"ids": verdict.json()["audit_id"]})
        ok = await _call(client, results, "log", "GET", f"/api/v1/forensics/audit?{ids}") is not None and ok
    if ok and verdict is not None:
        results.checks_ok += 1
        results.latency["check"].append((time.perf_counter() - started) * 1000)
    else:
        results.checks_failed += 1


def _percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


async def run(args: argparse.Namespace) -> Results:
    key = os.environ.get("LOAD_TEST_API_KEY", "")
    # Without a key this is the web UI: its proxy accepts writes only from its own origin.
    headers = {"X-API-Key": key} if key else {"Origin": args.base.rstrip("/")}
    limits = httpx.Limits(max_connections=args.users, max_keepalive_connections=args.users)
    results = Results()
    async with httpx.AsyncClient(base_url=args.base, headers=headers, timeout=args.timeout, limits=limits) as client:

        async def person(i: int) -> None:
            await asyncio.sleep(args.ramp * i / max(args.users, 1))
            for _ in range(args.rounds):
                await one_check(client, results)

        started = time.perf_counter()
        await asyncio.gather(*(person(i) for i in range(args.users)))
        results.latency["_wall"].append(time.perf_counter() - started)
    return results


def report(results: Results, args: argparse.Namespace) -> dict:
    wall = results.latency.pop("_wall")[0]
    total = results.checks_ok + results.checks_failed
    summary = {
        "users": args.users,
        "rounds": args.rounds,
        "ramp_s": args.ramp,
        "checks_ok": results.checks_ok,
        "checks_failed": results.checks_failed,
        "error_rate": round(results.checks_failed / total, 4) if total else 1.0,
        "wall_s": round(wall, 1),
        "checks_per_s": round(results.checks_ok / wall, 1) if wall else 0,
        "latency_ms": {
            step: {
                "p50": round(statistics.median(v)),
                "p95": round(_percentile(v, 0.95)),
                "p99": round(_percentile(v, 0.99)),
                "max": round(max(v)),
            }
            for step in STEPS
            if (v := results.latency.get(step))
        },
        "status": dict(sorted(results.status.items())),
        "network_errors": dict(results.errors),
    }
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("base", help="https URL of the API or of the web UI")
    parser.add_argument("--users", type=int, default=1000)
    parser.add_argument("--rounds", type=int, default=1, help="checks per person")
    parser.add_argument("--ramp", type=float, default=10.0, help="seconds over which the people start")
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--max-error-rate", type=float, default=0.01)
    parser.add_argument("--max-p95-ms", type=float, default=0, help="0 = no latency gate")
    args = parser.parse_args()

    summary = report(asyncio.run(run(args)), args)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    p95 = summary["latency_ms"].get("check", {}).get("p95", float("inf"))
    too_slow = args.max_p95_ms > 0 and p95 > args.max_p95_ms
    return 1 if summary["error_rate"] > args.max_error_rate or too_slow else 0


if __name__ == "__main__":
    sys.exit(main())
