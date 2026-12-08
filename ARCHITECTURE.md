# Architecture

TrustAgent is one FastAPI process with a Next.js front end. The backend does all the work; the front end only shows results and forwards requests.

## A request, step by step

1. **Security middleware** (`Backend/api/security.py`). Checks the `X-API-Key` header against `TRUSTAGENT_API_KEYS` (`tenant:key` pairs) and resolves the tenant, then applies the body-size limit, the per-tenant rate limit and security headers. Unexpected errors return a generic 500 with a request id; the traceback stays in the server log.
2. **Redaction** (`Backend/forensics/privacy.py`). Emails, phone numbers, CCCD/CMND and bank account numbers in the text are replaced with placeholders before anything else reads it. Amounts and head counts are masked first so they survive intact.
3. **Parsing** (`Backend/forensics/semantic/`). `parser.py` detects every scenario the text names (data protection, important data, bonds, tax administration, tax registration, contract penalties) and extracts facts for each. `money.py` reads amounts ("2 tỷ 500 triệu", "84 500 000 đồng") and head counts. A fact the text does not state stays `None`. Trigger facts (does the activity happen at all?) are `False` when not mentioned, because only what is described gets checked.
4. **Optional LLM proposals** (`Backend/forensics/llm.py` calls Gemini; `_merge` in `Backend/forensics/semantic/parser.py` combines the facts). With `TRUSTAGENT_LLM_EXTRACTION=true` and a Gemini key, Gemini returns facts as JSON in the same schema. The proposal fills only the facts the keyword parser left empty; a fact the two disagree on is dropped. Invalid JSON, an unknown field or any error falls back to keyword mode.
5. **Facts** (`Backend/forensics/facts.py`). One Pydantic model per scenario validates every fact, from either source. Each field's description doubles as the Vietnamese question asked when the fact is missing.
6. **Rules** (`Backend/forensics/rules/catalog.py`). Each check is `trigger -> requirement` over the facts, with a citation and a quote that must appear in a file under `Backend/forensics/rag/legal_data/`. Numbers come from those quotes. Facts that hold by definition (a breached part is worth no more than the whole contract) are axioms.
7. **Decision** (`Backend/forensics/rules/engine.py`). Z3 tests each check against the stated facts: violated if the facts entail the trigger and the negated requirement, satisfied if they entail both, not applicable if they entail the trigger is false, otherwise undetermined with the facts it still needs. A scenario is a violation if any check is violated, needs review if any is undetermined, the facts contradict each other, the solver runs out of time or no check applied, and compliant otherwise. Across scenarios the most severe status wins. Z3 is not thread-safe, so one lock serialises it per process, and each evaluation has one time budget (`Z3_TIMEOUT_MS`).
8. **Guard on LLM facts** (`Backend/forensics/pipeline.py`). When Gemini changed any fact, the scenario is also evaluated on the keyword facts alone. A violation those facts prove always stands. A scenario that comes out compliant only because of Gemini's facts is reported as needs review with a note. A compliant scenario is also reported as needs review when the text holds a word that often marks an exception, a reversal or a partial measure ("ngoại trừ", "đã tắt", "bị từ chối", "mỗi ngày", "bản nháp"); the explanation names the word.
9. **Explanation** (`Backend/forensics/report.py`). A fixed Vietnamese template lists violations with citations, missing facts as questions and satisfied checks, and always ends with the decision-support disclaimer. The LLM never writes it.
10. **Audit log** (`Backend/forensics/database/`). The redacted input and the result are stored per tenant (SQLAlchemy async; SQLite by default, Postgres in Docker). A tenant can only read its own records.

Blocking work (the parser, Z3, Gemini) runs in a worker thread under `REQUEST_TIMEOUT_S`; a slow check returns 504 without holding up other requests.

## Routes

| Route | Purpose |
| --- | --- |
| `GET /health` | liveness and the deployed commit |
| `POST /api/v1/audit` | check one description (for other systems) |
| `POST /api/v1/forensics/verify` | the same check, used by the web UI |
| `GET /api/v1/forensics/audit`, `/audit/{id}` | read the tenant's audit log |

Everything except `/health` needs `X-API-Key`. `/docs` and the OpenAPI schema are off when `APP_ENV=production`. The generated reference is [docs/API.md](docs/API.md).

## Front end

`Frontend/` is a Next.js app with two pages: the checker and the audit log ("Nhật ký kiểm tra"). The browser only talks to its own origin. `Frontend/proxy.ts` puts every page behind basic auth except `/healthz` and static assets, and `Frontend/app/api/v1/[...path]/route.ts` forwards the three routes above to `BACKEND_URL`, adding `BACKEND_API_KEY` on the server. It accepts a POST only from the same origin and as JSON, and caps the body at 32 KB.

## Legacy flow

`Backend/legacy/` holds an older XML e-invoice check and a keyword lookup over the legal texts (`Backend/forensics/rag/retriever.py`). Its routes (`/api/v1/kiem-tra/upload`, `/api/v1/tra-cuu-luat`) are mounted only when `ENABLE_LEGACY_DOCUMENT_FLOW=true`.

## Deployment

`render.yaml` is a Render Blueprint with two free web services, `trustagent-api` and `trustagent-web`, deployed from `main`. Secrets are set in the Render dashboard, not in the file. On the free plan the SQLite audit log is wiped on every redeploy or restart.
