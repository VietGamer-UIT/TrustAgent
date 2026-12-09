"""Single entry point for "is the repo shippable?". Exit code 0 only if no step failed.

Usage: python scripts/verify.py [--fast | --frontend-only]
  --fast           skip the clean-venv smoke test, docker and frontend steps (for quick local loops).
  --frontend-only  only build the frontend, scan the client bundle and run the UI end-to-end test (CI).

A step whose tool is missing prints "SKIPPED: <reason>" in the summary instead of passing silently.
"""

from __future__ import annotations

import base64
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
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable

# Keyword-mode golden accuracy, (a) the verdict on machine facts, may not drop below this: the value measured when
# the 50-case set was written (47/50; the 3 misses are untuned informal paraphrases). Raise it when accuracy improves.
GOLDEN_MIN_ACCURACY = 0.94
# Every gate of scripts/eval_golden.py (keyword mode), "set.number": floor. Floors below 1.0 are the values measured
# when they were set; raise them when results improve, never lower them. (c) verdict_gold is 1.0: a miss there is a
# fault in a rule, not in the reader.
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
            created = run([uv, "venv", "--quiet", "--python", "3.11", str(venv)]) == 0
        else:
            created = run([PY, "-m", "venv", str(venv)]) == 0
        vpy = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        if not created or not vpy.exists():
            record("smoke", "FAIL", "could not create venv")
            record("pip check", "NOT RUN", "no clean venv")
            return
        if uv:
            installed = run([uv, "pip", "install", "--quiet", "--python", str(vpy), "-r", "requirements.txt"]) == 0
            check = [uv, "pip", "check", "--python", str(vpy)]
        else:
            run([str(vpy), "-m", "pip", "install", "--quiet", "--upgrade", "pip"])
            installed = run([str(vpy), "-m", "pip", "install", "--quiet", "-r", "requirements.txt"]) == 0
            check = [str(vpy), "-m", "pip", "check"]
        if not installed:
            record("smoke", "FAIL", "pip install failed")
            record("pip check", "NOT RUN", "install failed")
            return
        record("pip check", "PASS" if run(check) == 0 else "FAIL")

        port = _free_port()
        smoke_key = secrets.token_urlsafe(24)
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith(("TRUSTAGENT_", "GEMINI_", "GOOGLE_", "DATABASE_", "APP_ENV"))
        }
        env.update(
            DATABASE_URL=f"sqlite+aiosqlite:///{(Path(tmp) / 'smoke.db').as_posix()}",
            # Production mode: proves the app starts with keys and enforces them.
            APP_ENV="production",
            TRUSTAGENT_API_KEYS=f"smoke:{smoke_key}",
            # Explicit values win over the shell and a local .env: no Gemini call, and the shipped auth,
            # routes and limits (a developer's ALLOW_INSECURE_DEV=true would stop a production start).
            TRUSTAGENT_LLM_EXTRACTION="false",
            ALLOW_INSECURE_DEV="false",
            ENABLE_LEGACY_DOCUMENT_FLOW="false",
            RATE_LIMIT_PER_MINUTE="60",
            MAX_REQUEST_BYTES="65536",
            REQUEST_TIMEOUT_S="30",
            Z3_TIMEOUT_MS="5000",
            PYTHONPATH="",
        )
        log = open(Path(tmp) / "server.log", "w+", encoding="utf-8")  # noqa: SIM115
        server = subprocess.Popen(
            [str(vpy), "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(port)],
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
                record("smoke", "FAIL", "server did not answer /health")
                return
            payload = json.dumps({"user_input": "Phát hành trái phiếu 100 tỷ, chưa kiểm toán BCTC"}).encode()
            url = f"{base}/api/v1/forensics/verify"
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
            record("smoke", "PASS" if ok else "FAIL", f"verify={body_status}/{verdict} no-key={no_key} docs={docs}")
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
            if results[-1] != ("smoke", "PASS"):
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
    units = run([node, "--no-warnings", "--experimental-strip-types", "scripts/check-backend-url.mjs"], cwd=fe)
    record("frontend unit checks", "PASS" if units == 0 else "FAIL")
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
    """Start the built UI (no backend behind it) and probe basic auth, CSRF guards and caching."""
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    password += "-mật-khẩu"  # non-ASCII on purpose
    env = {
        **os.environ,
        "PORT": str(port),
        "BACKEND_URL": "http://127.0.0.1:9",
        "BACKEND_API_KEY": "verify-unused-key-0000",
        "BASIC_AUTH_USER": "verify",
        "BASIC_AUTH_PASSWORD": password,
    }
    token = base64.b64encode(f"verify:{password}".encode()).decode()
    auth = {"Authorization": f"Basic {token}"}
    verify_url = f"{base}/api/v1/forensics/verify"
    body = json.dumps({"user_input": "Hợp đồng trị giá 500 triệu, phạt 60 triệu"}).encode()
    as_json = {**auth, "Content-Type": "application/json"}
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
            "text/plain POST -> 415": _request("POST", verify_url, body, {**auth, "Content-Type": "text/plain"})[0]
            == 415,
            "cross-site POST -> 403": _request("POST", verify_url, body, {**as_json, "Sec-Fetch-Site": "cross-site"})[0]
            == 403,
            "foreign Origin POST -> 403": _request(
                "POST", verify_url, body, {**as_json, "Origin": "https://evil.example"}
            )[0]
            == 403,
            "same-origin POST reaches backend (502)": _request(
                "POST", verify_url, body, {**as_json, "Origin": base, "Sec-Fetch-Site": "same-origin"}
            )[0]
            == 502,
            "unlisted route -> 404": _request("POST", f"{base}/api/v1/audit", body, as_json)[0] == 404,
            "oversized POST -> 413": _request("POST", verify_url, b'{"user_input":"' + b"a" * 40_000 + b'"}', as_json)[
                0
            ]
            == 413,
        }
    finally:
        _stop_tree(proc)
    failed = [name for name, ok in {**refusals, **checks}.items() if not ok]
    record("frontend e2e", "FAIL" if failed else "PASS", "; ".join(failed))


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
