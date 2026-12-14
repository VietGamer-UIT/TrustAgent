"""Smoke-test a deployed TrustAgent API.

Usage: python scripts/smoke_prod.py BASE_URL [--wait SECONDS] [--commit SHA]
  BASE_URL  the API's public URL, as the hosting dashboard shows it (required; there is no default)
  --wait    keep retrying /health this long first (a new deploy takes a while to go live); default 180
  --commit  also wait until /health reports this commit (first 7 characters), i.e. the new deploy is live

Checks /health is 200 with this app's JSON body, a protected route without a key or with a wrong key is
401, and /docs and /openapi.json are 404. If TRUSTAGENT_PROD_SMOKE_KEY
is set in the environment, also posts one audit with it; otherwise that check is NOT RUN.
Exit code 0 only if every check that ran passed.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

SAMPLE = "Doanh nghiệp chậm nộp thuế 10 ngày"


def call(method: str, url: str, body: dict | None = None, key: str | None = None) -> tuple[int, bytes]:
    """Status and body; status 0 when the server cannot be reached or times out."""
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"} if data else {}
    if key:
        headers["X-API-Key"] = key
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
    except OSError:  # URLError, timeouts, refused connections
        return 0, b""  # unreachable: the caller reports status 0


def as_json(body: bytes) -> dict:
    try:
        value = json.loads(body)
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def is_trustagent_health(status: int, body: bytes) -> bool:
    data = as_json(body)
    return status == 200 and data.get("status") == "ok" and "version" in data and "commit" in data


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke-test a deployed TrustAgent API.")
    parser.add_argument("base_url", help="public URL of the deployed API, e.g. https://<service>.example.com")
    parser.add_argument("--wait", type=int, default=180)
    parser.add_argument("--commit", default=None)
    opts = parser.parse_args()
    base = opts.base_url.rstrip("/")
    wait = opts.wait
    if opts.commit and len(opts.commit) < 7:
        parser.error("--commit needs at least 7 characters")
    commit = opts.commit[:7] if opts.commit else None

    deadline = time.monotonic() + wait
    health = 0
    while True:
        health, body = call("GET", f"{base}/health")
        ours = is_trustagent_health(health, body)
        live = ours and (commit is None or as_json(body).get("commit") == commit)
        if live or time.monotonic() > deadline:
            break
        time.sleep(10)

    results: list[tuple[str, str, str]] = [("GET /health", "PASS" if ours else "FAIL", f"{health} {body[:80]!r}")]
    if commit and ours:
        deployed = as_json(body).get("commit")
        results.append(("deployed commit", "PASS" if deployed == commit else "FAIL", f"{deployed} vs {commit}"))
    if ours:
        no_key, _ = call("POST", f"{base}/api/v1/audit", {"description": SAMPLE})
        results.append(("POST /api/v1/audit without key", "PASS" if no_key == 401 else "FAIL", str(no_key)))
        docs, _ = call("GET", f"{base}/docs")
        results.append(("GET /docs", "PASS" if docs == 404 else "FAIL", str(docs)))
        schema, _ = call("GET", f"{base}/openapi.json")
        results.append(("GET /openapi.json", "PASS" if schema == 404 else "FAIL", str(schema)))
        wrong, _ = call("POST", f"{base}/api/v1/audit", {"description": SAMPLE}, key="wrong-key-for-smoke-test")
        results.append(("POST /api/v1/audit with a wrong key", "PASS" if wrong == 401 else "FAIL", str(wrong)))
        key = os.environ.get("TRUSTAGENT_PROD_SMOKE_KEY")
        if key:
            status, body = call("POST", f"{base}/api/v1/audit", {"description": SAMPLE}, key=key)
            verdict = as_json(body).get("status") if status == 200 else None
            results.append(
                ("POST /api/v1/audit with key", "PASS" if verdict == "violation" else "FAIL", f"{status} {verdict}")
            )
        else:
            results.append(("POST /api/v1/audit with key", "NOT RUN", "TRUSTAGENT_PROD_SMOKE_KEY not set"))

    for name, outcome, detail in results:
        print(f"{outcome:8} {name}  ({detail})")
    return 1 if any(outcome == "FAIL" for _, outcome, _ in results) else 0


if __name__ == "__main__":
    sys.exit(main())
