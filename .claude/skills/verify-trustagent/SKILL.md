---
name: verify-trustagent
description: Drive a disposable TrustAgent instance over real HTTP (FastAPI backend in production mode, optionally the Next.js UI behind basic auth) to prove user-visible behavior with saved request/response evidence. Use after changing the API, auth, redaction, the rule engine or the frontend proxy, or before claiming a feature works.
---

# Verify TrustAgent

The helper is `.claude/skills/verify-trustagent/control.py`; run it with the project's Python from the repo root. Examples use PowerShell. Git Bash rewrites arguments that start with `/` into Windows paths: there, set `MSYS_NO_PATHCONV=1` for the call (or write `api/v1/...` without the slash).

## Launch
```powershell
python .claude/skills/verify-trustagent/control.py launch             # backend only
python .claude/skills/verify-trustagent/control.py launch --frontend  # plus the UI (needs npm; builds Frontend/.next once)
```
Backend starts with `APP_ENV=production`, two tenants `acme` and `beta` with fresh random keys, an empty SQLite DB in the run dir, LLM off. The UI uses the `acme` key and a generated basic-auth login. Ready means the command printed `run <id>` and the URLs; it waits for `/health` (and `/healthz`) itself. Each run gets free ports and its own directory under `%TEMP%\trustagent-verify\<run id>\`, so runs never share state.

## Doctor
```powershell
python .claude/skills/verify-trustagent/control.py doctor
```
Read-only. Requires `/health` 200, `/docs` 404 (production mode), an authenticated list call 200, and `/healthz` 200 when the UI runs. Prints `HEALTHY` or `NOT HEALTHY`; run it first whenever anything looks off. Logs: `api.log`, `ui.log` in the run dir.

## Drive
```powershell
python .claude/skills/verify-trustagent/control.py call METHOD PATH [--tenant acme|beta|none|wrong] [--json TEXT | --json-file FILE] [--via api|ui] [--ui-auth ok|none] [--header "Name: value"] [--save NAME]
```
`--via api` calls the backend with the tenant's `X-API-Key`; `--via ui` calls the Next.js server (pages and `/api/v1/*` proxy) with or without basic auth. Put Vietnamese bodies in a UTF-8 file and pass `--json-file`; inline JSON through a Windows shell can arrive mangled (400). Recipes per feature: [features/README.md](features/README.md).

## Evidence
`--save NAME` writes `evidence/NAME.json` in the run dir: method, URL, request headers (key and basic auth shown as `<redacted>`), body, status, response headers and body. A proof drives the real user path (HTTP, never internal functions), records the action and the resulting state, and checks side effects with a second read (for example the stored audit row after a verify). Use invented identifiers only (`0900000000`, `000000000000`), never real ones.

## Cleanup
```powershell
python .claude/skills/verify-trustagent/control.py stop
```
Kills only the process trees this run started (pids in `state.json`), deletes the DB and `state.json` (which holds the generated keys), and keeps `evidence/` and the logs. `--run <id>` targets an older run; the default is the newest run that has not been stopped (a failed launch cleans up after itself).
