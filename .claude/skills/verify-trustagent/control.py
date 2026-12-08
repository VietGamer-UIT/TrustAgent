"""Launch, inspect, drive and stop a disposable TrustAgent instance for verification.

  python .claude/skills/verify-trustagent/control.py launch [--frontend]
  python .claude/skills/verify-trustagent/control.py doctor [--run ID]
  python .claude/skills/verify-trustagent/control.py call METHOD PATH [--tenant acme|beta|none|wrong]
         [--json TEXT | --json-file FILE] [--via api|ui] [--ui-auth ok|none] [--header K:V] [--save NAME] [--run ID]
  python .claude/skills/verify-trustagent/control.py stop [--run ID]

Every run lives in <tmp>/trustagent-verify/<run id>/: state.json (ports, pids, generated test keys),
its own SQLite DB and logs, and evidence/ (kept after stop).
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RUNS = Path(tempfile.gettempdir()) / "trustagent-verify"
PY = sys.executable


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _spawn(cmd: list[str], cwd: Path, env: dict[str, str], log: Path) -> subprocess.Popen:
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    out = log.open("w", encoding="utf-8")
    proc = subprocess.Popen(
        cmd,
        cwd=cwd,
        env={**os.environ, **env},
        stdout=out,
        stderr=subprocess.STDOUT,
        creationflags=flags,
        start_new_session=os.name != "nt",
    )
    return proc


def _kill(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True)
    else:
        try:
            os.killpg(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass


def _http(method: str, url: str, body: bytes | None = None, headers: dict[str, str] | None = None):
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def _wait(url: str, seconds: int, proc: subprocess.Popen) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end and proc.poll() is None:
        try:
            if _http("GET", url)[0] == 200:
                return True
        except OSError:
            pass
        time.sleep(0.5)
    return False


def _run_dir(run: str | None) -> Path:
    if run:
        return RUNS / run
    runs = sorted((p for p in RUNS.glob("*") if (p / "state.json").exists()), key=lambda p: p.stat().st_mtime)
    if not runs:
        sys.exit("no run found: launch one first")
    return runs[-1]


def _state(run: str | None) -> tuple[Path, dict]:
    d = _run_dir(run)
    return d, json.loads((d / "state.json").read_text(encoding="utf-8"))


def _fail(d: Path, state: dict, what: str, log: Path) -> int:
    """Stop what this launch started and remove the keys, so no half-started run is left behind."""
    for pid in state["pids"]:
        _kill(pid)
    (d / "state.json").unlink(missing_ok=True)
    tail = log.read_text(encoding="utf-8", errors="replace").splitlines()[-15:] if log.exists() else []
    print(f"FAIL {what}; log {log}")
    print("\n".join(tail))
    return 1


def launch(args: argparse.Namespace) -> int:
    run_id = time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)
    d = RUNS / run_id
    (d / "evidence").mkdir(parents=True)
    keys = {"acme": secrets.token_urlsafe(32), "beta": secrets.token_urlsafe(32)}
    api_port = _free_port()
    state: dict = {"run": run_id, "keys": keys, "api": f"http://127.0.0.1:{api_port}", "pids": []}
    env = {
        "APP_ENV": "production",
        "TRUSTAGENT_API_KEYS": ",".join(f"{t}:{k}" for t, k in keys.items()),
        "DATABASE_URL": f"sqlite+aiosqlite:///{(d / 'audit.db').as_posix()}",
        "TRUSTAGENT_LLM_EXTRACTION": "false",
        # The child also reads the root .env; pin what decides auth, routes and limits to the shipped defaults.
        "ALLOW_INSECURE_DEV": "false",
        "ENABLE_LEGACY_DOCUMENT_FLOW": "false",
        "RATE_LIMIT_PER_MINUTE": "60",
        "MAX_REQUEST_BYTES": "65536",
        "REQUEST_TIMEOUT_S": "30",
        "Z3_TIMEOUT_MS": "5000",
    }
    cmd = [PY, "-m", "uvicorn", "main:app", "--port", str(api_port)]
    api = _spawn(cmd, ROOT / "Backend", env, d / "api.log")
    state["pids"].append(api.pid)
    (d / "state.json").write_text(json.dumps(state, indent=2), encoding="utf-8")
    if not _wait(f"{state['api']}/health", 60, api):
        return _fail(d, state, "api did not become healthy", d / "api.log")
    if args.frontend:
        fe = ROOT / "Frontend"
        npm = shutil.which("npm")
        if not npm:
            print("SKIPPED: npm not installed, no frontend")
        else:
            # Always rebuild: a build left from earlier code would verify the wrong proxy.
            with (d / "build.log").open("w", encoding="utf-8") as out:
                built = subprocess.run(
                    [npm, "run", "build"],
                    cwd=fe,
                    env={**os.environ, "BACKEND_URL": state["api"]},
                    stdout=out,
                    stderr=subprocess.STDOUT,
                )
            if built.returncode != 0:
                return _fail(d, state, "frontend build failed", d / "build.log")
            ui_port = _free_port()
            state["ui"] = f"http://127.0.0.1:{ui_port}"
            state["ui_user"], state["ui_password"] = "verify", secrets.token_urlsafe(16)
            fe_env = {
                "PORT": str(ui_port),
                "BACKEND_URL": state["api"],
                "BACKEND_API_KEY": keys["acme"],
                "BASIC_AUTH_USER": state["ui_user"],
                "BASIC_AUTH_PASSWORD": state["ui_password"],
            }
            ui = _spawn([npm, "start"], fe, fe_env, d / "ui.log")
            state["pids"].append(ui.pid)
            (d / "state.json").write_text(json.dumps(state, indent=2), encoding="utf-8")
            if not _wait(f"{state['ui']}/healthz", 90, ui):
                return _fail(d, state, "ui did not become healthy", d / "ui.log")
    print(f"run {run_id}\napi {state['api']}" + (f"\nui  {state['ui']}" if "ui" in state else ""))
    return 0


def doctor(args: argparse.Namespace) -> int:
    d, state = _state(args.run)
    ok = True
    try:
        status, _, body = _http("GET", f"{state['api']}/health")
        print(f"api  {state['api']}/health -> {status} {body.decode()}")
        ok &= status == 200
        status, _, _ = _http("GET", f"{state['api']}/docs")
        print(f"api  /docs -> {status} (production mode expects 404)")
        ok &= status == 404
        status, _, _ = _http(
            "GET", f"{state['api']}/api/v1/forensics/audit", headers={"X-API-Key": state["keys"]["acme"]}
        )
        print(f"api  key acme -> {status}")
        ok &= status == 200
        if "ui" in state:
            status, _, _ = _http("GET", f"{state['ui']}/healthz")
            print(f"ui   {state['ui']}/healthz -> {status}")
            ok &= status == 200
    except OSError as exc:
        print(f"unreachable: {exc}")
        ok = False
    print(f"run dir {d}")
    print("HEALTHY" if ok else "NOT HEALTHY")
    return 0 if ok else 1


def call(args: argparse.Namespace) -> int:
    d, state = _state(args.run)
    if args.via == "ui":
        if "ui" not in state:
            sys.exit("this run has no ui: launch --frontend")
        base, headers = state["ui"], {}
        if args.ui_auth == "ok":
            token = base64.b64encode(f"{state['ui_user']}:{state['ui_password']}".encode()).decode()
            headers["Authorization"] = f"Basic {token}"
    else:
        base, headers = state["api"], {}
        key = {"none": None, "wrong": "wrong-key-for-verification"}.get(args.tenant, state["keys"].get(args.tenant))
        if key:
            headers["X-API-Key"] = key
    body = None
    if args.json_file:
        body = Path(args.json_file).read_bytes()
    elif args.json:
        body = args.json.encode("utf-8")
    if body is not None:
        headers.setdefault("Content-Type", "application/json")
    for h in args.header:
        name, _, value = h.partition(":")
        headers[name.strip()] = value.strip()
    # "api/v1/..." works too: Git Bash rewrites a leading "/api/..." argument into a Windows path.
    path = "/" + args.path.lstrip("/")
    status, resp_headers, resp = _http(args.method.upper(), base + path, body, headers)
    text = resp.decode("utf-8", errors="replace")
    if args.save:  # evidence first, so a console that cannot print it never loses it
        shown = {k: ("<redacted>" if k.lower() in ("x-api-key", "authorization") else v) for k, v in headers.items()}
        record = {
            "request": {
                "method": args.method.upper(),
                "url": base + path,
                "headers": shown,
                "body": body.decode("utf-8") if body else None,
            },
            "response": {"status": status, "headers": resp_headers, "body": text},
        }
        out = d / "evidence" / f"{args.save}.json"
        out.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    print(status)
    print(text)
    if args.save:
        print(f"saved {d / 'evidence' / f'{args.save}.json'}")
    return 0


def stop(args: argparse.Namespace) -> int:
    d, state = _state(args.run)
    for pid in state["pids"]:
        _kill(pid)
    time.sleep(1)
    for name in ("audit.db", "state.json"):
        (d / name).unlink(missing_ok=True)
    print(f"stopped run {state['run']}; evidence kept in {d / 'evidence'}")
    return 0


def main() -> int:
    # Responses are Vietnamese; a cp1252 console or a pipe on Windows would raise UnicodeEncodeError.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("launch")
    s.add_argument("--frontend", action="store_true")
    for name in ("doctor", "stop"):
        sub.add_parser(name).add_argument("--run")
    c = sub.add_parser("call")
    c.add_argument("method")
    c.add_argument("path")
    c.add_argument("--tenant", default="acme")
    c.add_argument("--json")
    c.add_argument("--json-file")
    c.add_argument("--via", choices=("api", "ui"), default="api")
    c.add_argument("--ui-auth", choices=("ok", "none"), default="ok")
    c.add_argument("--header", action="append", default=[])
    c.add_argument("--save")
    c.add_argument("--run")
    args = p.parse_args()
    return {"launch": launch, "doctor": doctor, "call": call, "stop": stop}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
