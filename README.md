# TrustAgent

TrustAgent checks a short Vietnamese description of a business activity against a small set of Vietnamese legal rules and says whether it breaks one of them. A parser pulls the facts out of the text, and the Z3 solver decides. The language model, when it is switched on, only extracts facts; it never gives the verdict.

Author: Đoàn Hoàng Việt

## What it covers

Six rules, each tied to a legal text stored in `Backend/forensics/rag/legal_data/`:

- personal data protection under Decree 356/2025 (sensitive data, cross-border transfer filing, breach notice)
- important data handling under Decree 165/2025
- corporate bond issuance (audited financial statements, disclosure)
- tax administration (late payment)
- tax registration deadlines
- contract penalty cap of 8% under Article 301 of the 2005 Commercial Law

Anything outside these scenarios comes back as unknown. The result is decision support for an accountant or lawyer, not legal advice.

## Run it locally

Python 3.11 and Node 20.

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt -r requirements-dev.txt   # Windows: .venv\Scripts\pip
cp .env.example .env   # then set ALLOW_INSECURE_DEV=true, or put tenant:key pairs in TRUSTAGENT_API_KEYS
cd Backend && ../.venv/bin/uvicorn main:app --reload --port 8000
```

```bash
cd Frontend
npm ci
cp .env.local.example .env.local
npm run dev   # http://localhost:3000; its server forwards /api/v1/* to BACKEND_URL with BACKEND_API_KEY
```

Or the whole stack with Docker (set `POSTGRES_PASSWORD`, `TRUSTAGENT_API_KEYS`, `FRONTEND_API_KEY` and `BASIC_AUTH_*` in `.env` first):

```bash
docker compose up --build
```

## Check the repo

```bash
python scripts/verify.py
```

It runs ruff, pytest, the golden-case evaluation, a clean-venv smoke test of the API, `pip check`, a scan of tracked files for secrets and conflict markers, `docker compose build` and the frontend build. Steps whose tool is missing are reported as SKIPPED.

## Layout

```text
Backend/
  main.py            app entry point (uvicorn main:app)
  api/               FastAPI routes and request/response schemas
  forensics/         parser, legal thresholds, Z3 rules, audit log storage
  legacy/            old invoice upload flow, mounted only if ENABLE_LEGACY_DOCUMENT_FLOW=true
Frontend/            Next.js UI: compliance check and audit log
scripts/             verify.py, eval_golden.py, update_skills_lock.py
tests/
```

More detail in [ARCHITECTURE.md](ARCHITECTURE.md). Security notes in [SECURITY.md](SECURITY.md).
