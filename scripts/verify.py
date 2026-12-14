"""Single entry point for "is the repo shippable?". Exit code 0 only if no step failed.

Usage: python scripts/verify.py [--fast | --frontend-only]
  --fast           skip the clean-venv smoke test, docker and frontend steps (for quick local loops).
  --frontend-only  only build the frontend, scan the client bundle and run the UI end-to-end test (CI).

A step whose tool is missing prints "SKIPPED: <reason>" in the summary instead of passing silently.
"""

from __future__ import annotations

import base64
import contextlib
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable

# Keyword-mode golden accuracy, (a) the verdict on machine facts, may not drop below this: the value measured when
# the 50-case set was written (47/50; the 3 misses are untuned informal paraphrases). Raise it when accuracy improves.
GOLDEN_MIN_ACCURACY = 0.94
# Every gate of scripts/eval_golden.py (keyword mode), "set.number": floor. Floors below 1.0 are the values measured
# when they were set; raise them when results improve. Lower one only for a deliberate change, with the reason next
# to it (as for unusual.verdict_machine). (c) verdict_gold is 1.0: a miss there is a fault in a rule, not in the reader.
EVAL_GATES = {
    "golden.verdict_machine": GOLDEN_MIN_ACCURACY,
    "golden.facts": 0.956,
    "golden.stated_facts": 0.936,
    "golden.verdict_gold": 1.0,
    "unusual.verdict_machine": 0.143,  # 0.179 before step D removed the doubt word list (u-dp-07 now confirmed by the person)
    "unusual.facts": 0.874,
    "unusual.stated_facts": 0.846,
    "unusual.verdict_gold": 1.0,
    "unusual.evidence_shown": 1.0,
    "unusual.corrected_verdict": 1.0,
}

SECRET_PATTERNS = {
    "Google API key": re.compile(r"AIza[0-9A-Za-z_\-]{35}"),
    "AWS access key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "GitHub token": re.compile(r"gh[pousr]_[0-9A-Za-z]{36}"),
    "Slack token": re.compile(r"xox[baprs]-[0-9A-Za-z-]{10,}"),
    "private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "OpenAI-style key": re.compile(r"\bsk-[A-Za-z0-9]{32,}"),
}
CONFLICT = re.compile(r"^(<{7}|>{7})( |$)|^={7}$", re.M)
TRAILING_WS = re.compile(r"[ \t]+$", re.M)
# Vendored third-party files are pinned by sha256 in skills-lock.json, so we do not rewrite them.
WHITESPACE_EXEMPT = (".claude/skills/",)

results: list[tuple[str, str]] = []


def run(cmd: list[str], cwd: Path = ROOT, env: dict | None = None, timeout: int = 900) -> int:
    print(f"$ {' '.join(cmd)}", flush=True)
    return subprocess.run(cmd, cwd=cwd, env=env, timeout=timeout).returncode


def record(name: str, outcome: str, note: str = "") -> None:
    results.append((name, outcome))
    print(f"--> {name}: {outcome}{(' ' + note) if note else ''}\n", flush=True)


def step_ruff() -> None:
    ok = run([PY, "-m", "ruff", "check", "."]) == 0
    ok = run([PY, "-m", "ruff", "format", "--check", "."]) == 0 and ok
    record("ruff", "PASS" if ok else "FAIL")


def step_pytest() -> None:
    record("pytest", "PASS" if run([PY, "-m", "pytest"]) == 0 else "FAIL")


def step_golden() -> None:
    script = ROOT / "scripts" / "eval_golden.py"
    run([PY, str(script), "--mode", "keyword"])  # the readable report, misses included
    out = subprocess.run([PY, str(script), "--mode", "keyword", "--json"], cwd=ROOT, capture_output=True, timeout=900)
    try:
        report = json.loads(out.stdout)
        below = [
            f"{gate} {rate:.3f} < {floor:.3f}"
            for gate, floor in EVAL_GATES.items()
            if (rate := report[gate.split(".")[0]][gate.split(".")[1]]["rate"]) < floor
        ]
    except (ValueError, KeyError) as exc:
        record("golden eval", "FAIL", f"no report ({type(exc).__name__})")
        return
    record("golden eval", "FAIL" if below else "PASS", "; ".join(below))


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _request(method: str, url: str, body: bytes | None = None, headers: dict | None = None):
    """(status, response headers, body) without raising on 4xx/5xx."""
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.headers, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers, exc.read()


def _http(method: str, url: str, body: bytes | None = None, key: str | None = None) -> tuple[int, bytes]:
    headers = {"Content-Type": "application/json", **({"X-API-Key": key} if key else {})}
    status, _, data = _request(method, url, body, headers)
    return status, data


def step_smoke_and_pip_check() -> None:
    """Install only runtime requirements into a fresh venv, start the app, hit it over HTTP."""
    uv = shutil.which("uv")
    with tempfile.TemporaryDirectory(prefix="ta-smoke-", ignore_cleanup_errors=True) as tmp:
        venv = Path(tmp) / "venv"
        if uv:
            created = run([uv, "venv", "--quiet", "--python", "3.12", str(venv)]) == 0
        else:
            created = run([PY, "-m", "venv", str(venv)]) == 0
        vpy = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        if not created or not vpy.exists():
            record("smoke", "FAIL", "could not create venv")
            record("pip check", "NOT RUN", "no clean venv")
            return
        if uv:
            installed = (
                run([uv, "pip", "install", "--quiet", "--python", str(vpy), "-r", "Backend/requirements.txt"]) == 0
            )
            check = [uv, "pip", "check", "--python", str(vpy)]
        else:
            run([str(vpy), "-m", "pip", "install", "--quiet", "--upgrade", "pip"])
            installed = run([str(vpy), "-m", "pip", "install", "--quiet", "-r", "Backend/requirements.txt"]) == 0
            check = [str(vpy), "-m", "pip", "check"]
        if not installed:
            record("smoke", "FAIL", "pip install failed")
            record("pip check", "NOT RUN", "install failed")
            return
        record("pip check", "PASS" if run(check) == 0 else "FAIL")

        smoke_key = secrets.token_urlsafe(24)
        with _api_server(str(vpy), Path(tmp), smoke_key, "smoke") as base:
            if base is None:
                return
            payload = json.dumps({"description": "Phát hành trái phiếu 100 tỷ, chưa kiểm toán BCTC"}).encode()
            url = f"{base}/api/v1/audit"
            try:
                no_key, _ = _http("POST", url, payload)
                body_status, body = _http("POST", url, payload, key=smoke_key)
                docs, _ = _http("GET", f"{base}/docs")
            except OSError as exc:
                record("smoke", "FAIL", f"request failed: {exc}")
                return
            try:
                verdict = json.loads(body).get("status")
            except ValueError:
                verdict = None
            ok = body_status == 200 and verdict == "violation" and no_key == 401 and docs == 404
            record("smoke", "PASS" if ok else "FAIL", f"audit={body_status}/{verdict} no-key={no_key} docs={docs}")


@contextlib.contextmanager
def _api_server(python: str, tmp: Path, key: str, step: str, rate_limit: int = 60):
    """Run the API in production mode on a free port; yields its base URL, or None (step recorded FAIL)."""
    port = _free_port()
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("TRUSTAGENT_", "GEMINI_", "GOOGLE_", "DATABASE_", "APP_ENV"))
    }
    env.update(
        DATABASE_URL=f"sqlite+aiosqlite:///{(tmp / f'{step}.db').as_posix()}",
        # Production mode: proves the app starts with keys and enforces them.
        APP_ENV="production",
        TRUSTAGENT_API_KEYS=f"verify:{key}",
        # Explicit values win over the shell and a local .env: no Gemini call, and the shipped auth,
        # routes and limits (a developer's ALLOW_INSECURE_DEV=true would stop a production start).
        TRUSTAGENT_LLM_EXTRACTION="false",
        ALLOW_INSECURE_DEV="false",
        ENABLE_LEGACY_DOCUMENT_FLOW="false",
        RATE_LIMIT_PER_MINUTE=str(rate_limit),
        MAX_REQUEST_BYTES="65536",
        REQUEST_TIMEOUT_S="30",
        Z3_TIMEOUT_MS="5000",
        PYTHONPATH="",
    )
    log = open(tmp / f"{step}-server.log", "w+", encoding="utf-8")  # noqa: SIM115
    server = subprocess.Popen(
        [python, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=ROOT / "Backend",
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        status = 0
        for _ in range(60):
            try:
                status, _ = _http("GET", f"{base}/health")
                break
            except OSError:
                time.sleep(0.5)
        if status != 200:
            record(step, "FAIL", "API did not answer /health")
            yield None
        else:
            yield base
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
        if results and results[-1][0] == step and results[-1][1] != "PASS":
            log.seek(0)
            print(log.read()[-3000:])
        log.close()


def step_scan() -> None:
    files = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    problems: list[str] = []
    for rel in filter(None, files.decode("utf-8").split("\0")):
        path = ROOT / rel
        if not path.is_file():
            continue
        data = path.read_bytes()
        if b"\0" in data[:8000]:
            continue
        # Normalise CRLF so a Windows checkout sees the same trailing whitespace as Linux CI.
        text = data.decode("utf-8", errors="replace").replace("\r\n", "\n")
        for name, pattern in SECRET_PATTERNS.items():
            if pattern.search(text):
                problems.append(f"{rel}: possible {name}")
        if CONFLICT.search(text):
            problems.append(f"{rel}: conflict marker")
        if not rel.startswith(WHITESPACE_EXEMPT) and TRAILING_WS.search(text):
            line = text[: TRAILING_WS.search(text).start()].count("\n") + 1
            problems.append(f"{rel}:{line}: trailing whitespace")
    for p in problems:
        print(p)
    record("scan tracked files", "FAIL" if problems else "PASS", f"{len(problems)} problem(s)")


def step_docker() -> None:
    docker = shutil.which("docker")
    if not docker:
        record("docker compose build", "SKIPPED", "SKIPPED: docker not installed")
        return
    if subprocess.run([docker, "info"], capture_output=True).returncode != 0:
        record("docker compose build", "SKIPPED", "SKIPPED: docker daemon not running")
        return
    env = {**os.environ, "POSTGRES_PASSWORD": os.environ.get("POSTGRES_PASSWORD", "verify-only")}
    record("docker compose build", "PASS" if run([docker, "compose", "build"], env=env) == 0 else "FAIL")


def step_frontend() -> None:
    npm = shutil.which("npm")
    if not npm:
        record("frontend build", "SKIPPED", "SKIPPED: npm not installed")
        return
    fe = ROOT / "Frontend"
    # Build with sentinel server-only secrets, then prove none of them reached anything the browser receives.
    sentinels = {name: f"sentinel-{secrets.token_hex(16)}" for name in ("BACKEND_API_KEY", "BASIC_AUTH_PASSWORD")}
    env = {**os.environ, **sentinels, "BACKEND_URL": "http://127.0.0.1:9", "BASIC_AUTH_USER": "verify"}
    ok = run([npm, "ci", "--no-audit", "--no-fund"], cwd=fe) == 0 and run([npm, "run", "build"], cwd=fe, env=env) == 0
    record("frontend build", "PASS" if ok else "FAIL")
    node = shutil.which("node") or "node"
    rules_json = Path(tempfile.mkdtemp(prefix="ta-rules-")) / "rules.json"  # what GET /api/v1/rules serves
    dumped = run(
        [
            sys.executable,
            "-c",
            "import asyncio, sys; from api.rules import list_rules; "
            "open(sys.argv[1], 'w', encoding='utf-8').write(asyncio.run(list_rules()).model_dump_json())",
            str(rules_json),
        ],
        cwd=ROOT / "Backend",
    )
    checks = [
        ["check-backend-url.mjs"],
        ["check-labels.mjs"],
        ["check-proxy.mjs"],
        ["check-style.mjs"],
        ["check-pdf.mjs"],
    ]
    checks.append(["check-ask.mjs", str(rules_json)])
    units = [dumped] + [
        run([node, "--no-warnings", "--experimental-strip-types", f"scripts/{check[0]}", *check[1:]], cwd=fe)
        for check in checks
    ]
    shutil.rmtree(rules_json.parent, ignore_errors=True)
    record("frontend unit checks", "PASS" if not any(units) else "FAIL")
    if not ok:
        record("client bundle has no secrets", "FAIL", "build failed, nothing to scan")
        return
    leaks = sorted(
        f"{name} in {path.relative_to(fe)}"
        for path in _browser_files(fe / ".next")
        for name, value in sentinels.items()
        if value.encode() in path.read_bytes()
    )
    record("client bundle has no secrets", "FAIL" if leaks else "PASS", "; ".join(leaks))
    _frontend_e2e(npm, fe, sentinels["BASIC_AUTH_PASSWORD"])


def _frontend_e2e(npm: str, fe: Path, password: str) -> None:
    """Start the built UI in front of a real API and probe basic auth, CSRF guards, caching and the two-step flow."""
    with tempfile.TemporaryDirectory(prefix="ta-ui-", ignore_cleanup_errors=True) as tmp:
        key = secrets.token_urlsafe(24)
        # The browser test checks often in a few minutes; the API's per-key limit is tested in its own step.
        with _api_server(sys.executable, Path(tmp), key, "frontend e2e", rate_limit=1000) as api:
            if api is not None:
                _frontend_e2e_against(npm, fe, password, api, key)


def _frontend_e2e_against(npm: str, fe: Path, password: str, api: str, key: str) -> None:
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    password += "-mật-khẩu"  # non-ASCII on purpose
    env = {
        **os.environ,
        "PORT": str(port),
        "BACKEND_URL": api,
        "BACKEND_API_KEY": key,
        "BASIC_AUTH_USER": "verify",
        "BASIC_AUTH_PASSWORD": password,
        "UI_WRITES_PER_MINUTE": "1000",
    }
    token = base64.b64encode(f"verify:{password}".encode()).decode()
    auth = {"Authorization": f"Basic {token}"}
    extract_url = f"{base}/api/v1/facts/extract"
    body = json.dumps({"description": UI_ERASED}).encode()
    as_json = {**auth, "Content-Type": "application/json"}
    same_site = {**as_json, "Origin": base, "Sec-Fetch-Site": "same-origin"}
    refusals = {
        # Empty, not absent: Next.js would fill an absent variable from a local Frontend/.env* file.
        "refuses to start without BACKEND_URL": _refuses_to_start(npm, fe, {**env, "BACKEND_URL": ""}),
        "refuses to start without BACKEND_API_KEY": _refuses_to_start(npm, fe, {**env, "BACKEND_API_KEY": ""}),
        "refuses to start with http to a public host": _refuses_to_start(
            npm, fe, {**env, "BACKEND_URL": "http://api.example.com"}
        ),
    }
    proc = subprocess.Popen([npm, "start"], cwd=fe, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if not _wait_for(f"{base}/healthz"):
            record("frontend e2e", "FAIL", "next start did not answer /healthz")
            return
        checks = {
            "no auth -> 401": _request("GET", base + "/")[0] == 401,
            "lookalike static path needs auth": _request("GET", base + "/_next/staticfoo")[0] == 401,
            "healthz open": _request("GET", base + "/healthz")[0] == 200,
            "wrong password -> 401": _request("GET", base + "/", headers={"Authorization": "Basic dmVyaWZ5Ong="})[0]
            == 401,
            "auth (UTF-8 password) -> 200": _request("GET", base + "/", headers=auth)[0] == 200,
            "lowercase scheme -> 200": _request("GET", base + "/", headers={"Authorization": f"basic {token}"})[0]
            == 200,
            "pages not cacheable": "no-store"
            in (_request("GET", base + "/", headers=auth)[1].get("Cache-Control") or ""),
            "text/plain POST -> 415": _request("POST", extract_url, body, {**auth, "Content-Type": "text/plain"})[0]
            == 415,
            "cross-site POST -> 403": _request("POST", extract_url, body, {**as_json, "Sec-Fetch-Site": "cross-site"})[
                0
            ]
            == 403,
            "foreign Origin POST -> 403": _request(
                "POST", extract_url, body, {**as_json, "Origin": "https://evil.example"}
            )[0]
            == 403,
            "unlisted route -> 404": _request("POST", f"{base}/api/v1/audit", body, same_site)[0] == 404,
            "log list without ids -> 404": _request("GET", f"{base}/api/v1/forensics/audit?limit=5", headers=auth)[0]
            == 404,
            "rule list via proxy -> 200": _request("GET", f"{base}/api/v1/rules", headers=auth)[0] == 200,
            "old one-step UI route -> 404": _request(
                "POST", f"{base}/api/v1/forensics/verify", json.dumps({"user_input": UI_ERASED}).encode(), same_site
            )[0]
            == 404,
            "oversized POST -> 413": _request(
                "POST", extract_url, b'{"description":"' + b"a" * 40_000 + b'"}', as_json
            )[0]
            == 413,
            **_two_step_through_proxy(base, body, same_site),
            "real UI in a browser (scripts/ui-e2e.mjs)": _ui_in_browser(fe, base, password),
        }
    finally:
        _stop_tree(proc)
    checks.update(_public_trial(npm, fe, env, body))
    failed = [name for name, ok in {**refusals, **checks}.items() if not ok]
    record("frontend e2e", "FAIL" if failed else "PASS", "; ".join(failed))


def _public_trial(npm: str, fe: Path, env: dict, body: bytes) -> dict[str, bool]:
    """PUBLIC_TRIAL=true with no basic auth: pages open to everyone, every proxy guard still on."""
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    trial_env = {**env, "PORT": str(port), "PUBLIC_TRIAL": "true", "BASIC_AUTH_USER": "", "BASIC_AUTH_PASSWORD": ""}
    proc = subprocess.Popen([npm, "start"], cwd=fe, env=trial_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if not _wait_for(f"{base}/healthz"):
            return {"public trial: next start answers": False}
        url = f"{base}/api/v1/facts/extract"
        as_json = {"Content-Type": "application/json"}
        return {
            "public trial: page open without auth": _request("GET", base + "/")[0] == 200,
            "public trial: same-origin check works": _request(
                "POST", url, body, {**as_json, "Origin": base, "Sec-Fetch-Site": "same-origin"}
            )[0]
            == 200,
            "public trial: cross-site POST -> 403": _request(
                "POST", url, body, {**as_json, "Sec-Fetch-Site": "cross-site"}
            )[0]
            == 403,
            "public trial: log list without ids -> 404": _request("GET", f"{base}/api/v1/forensics/audit?limit=5")[0]
            == 404,
        }
    finally:
        _stop_tree(proc)


def _ui_in_browser(fe: Path, base: str, password: str) -> bool:
    """Drive the React page itself (Playwright): when it lets a verdict through and what the verdict shows."""
    env = {**os.environ, "UI_BASE": base, "UI_USER": "verify", "UI_PASSWORD": password}
    try:
        run = subprocess.run(
            ["node", "scripts/ui-e2e.mjs"],
            cwd=fe,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=600,
        )
    except subprocess.TimeoutExpired:
        print("    ui-e2e: no result within 10 minutes")
        return False
    for line in (run.stdout + run.stderr).splitlines():
        if line.startswith(("FAIL", "no browser", "Error")):
            print("    ui-e2e: " + line.encode("ascii", "backslashreplace").decode())  # any console encoding
    return run.returncode == 0


# The UI's own example of a misread safeguard: the keyword reader sees "mã hóa" and says encrypted.
UI_ERASED = "Hệ thống chấm công lưu vân tay 2.000 nhân viên, mã hóa đã bị xóa từ tháng trước, có phân quyền truy cập."


def _two_step_through_proxy(base: str, body: bytes, headers: dict) -> dict[str, bool]:
    """Extract, correct the misread row, verify, reuse the sheet, read the log: all via the UI's proxy."""
    status, _, raw = _request("POST", f"{base}/api/v1/facts/extract", body, headers)
    if status != 200:
        return {f"extract via proxy -> 200 (got {status})": False}
    sheet = json.loads(raw)
    rows = {f["name"]: f for s in sheet["scenarios"] for f in s["facts"]}
    misread = rows.get("has_security_measures", {})
    confirmed = {
        s["scenario"]: {f["name"]: f["value"] for f in s["facts"] if f["used_by_rules"]} for s in sheet["scenarios"]
    }
    confirmed.setdefault("vn_data_protection", {})["has_security_measures"] = False
    payload = json.dumps({"extraction_id": sheet["extraction_id"], "facts": confirmed}).encode()
    status, _, raw = _request("POST", f"{base}/api/v1/facts/verify", payload, headers)
    verdict = json.loads(raw) if status == 200 else {}
    again = _request("POST", f"{base}/api/v1/facts/verify", payload, headers)[0]
    ids = urllib.parse.urlencode({"ids": verdict.get("audit_id", "")})
    status_log, _, raw_log = _request("GET", f"{base}/api/v1/forensics/audit?{ids}", headers=headers)
    logged = json.loads(raw_log)["items"] if status_log == 200 else []
    return {
        "extract shows the misleading words as evidence": misread.get("value") is True
        and any("mã hóa đã bị xóa" in e["text"] for e in misread.get("evidence", [])),
        "corrected row -> violation, confirmed": verdict.get("status") == "violation"
        and verdict.get("facts_confirmed") is True
        and [c["fact"] for c in verdict.get("changed_facts", [])] == ["has_security_measures"],
        "violation quotes the law": all(v.get("quote") for v in verdict.get("violations", [])),
        "a used sheet -> 409": again == 409,
        "log via proxy shows the confirmed record": any(
            r["id"] == verdict.get("audit_id") and r["basis"] == "confirmed" for r in logged
        ),
    }


def _refuses_to_start(npm: str, fe: Path, env: dict[str, str]) -> bool:
    """True when `next start` stops on its own with the BACKEND_URL refusal, instead of serving."""
    proc = subprocess.Popen([npm, "start"], cwd=fe, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        output, _ = proc.communicate(timeout=60)
        return proc.returncode != 0 and b"TrustAgent UI not started: BACKEND_" in output
    except subprocess.TimeoutExpired:
        return False
    finally:
        if proc.poll() is None:
            _stop_tree(proc)


def _stop_tree(proc: subprocess.Popen) -> None:
    """Stop npm and the `next start` it spawned; on Windows terminating npm.cmd alone orphans node."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
    else:
        proc.terminate()
    try:
        proc.wait(timeout=20)
    except subprocess.TimeoutExpired:
        proc.kill()


def _wait_for(url: str, seconds: int = 60) -> bool:
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            if _request("GET", url)[0] == 200:
                return True
        except OSError:
            pass
        time.sleep(0.5)
    return False


def _browser_files(next_dir: Path):
    """Everything the browser can download: static chunks plus prerendered HTML/RSC payloads."""
    yield from (p for p in (next_dir / "static").rglob("*") if p.is_file())
    for pattern in ("*.html", "*.rsc", "*.body"):
        yield from (next_dir / "server" / "app").rglob(pattern)


def main() -> int:
    fast = "--fast" in sys.argv
    if "--frontend-only" in sys.argv:
        step_frontend()
        return _summary()
    step_ruff()
    step_pytest()
    step_golden()
    if fast:
        record("smoke", "SKIPPED", "SKIPPED: --fast")
        record("pip check", "SKIPPED", "SKIPPED: --fast")
    else:
        step_smoke_and_pip_check()
    step_scan()
    if fast:
        record("docker compose build", "SKIPPED", "SKIPPED: --fast")
        record("frontend build", "SKIPPED", "SKIPPED: --fast")
    else:
        step_docker()
        step_frontend()
    return _summary()


def _summary() -> int:
    print("== verify summary ==")
    for name, outcome in results:
        print(f"{outcome:8} {name}")
    failed = [n for n, o in results if o not in ("PASS", "SKIPPED")]
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
