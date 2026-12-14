# Architecture

TrustAgent is one FastAPI process with a Next.js front end. The backend does all the work; the front end shows the fact table, collects the person's answers and forwards requests.

A check takes two calls. `POST /api/v1/facts/extract` runs steps 1 to 5 below and returns the redacted text and the fact table: each fact's value, status (stated, not stated, uncertain), source, the spans of the text it was read from, whether a rule uses it (`used_by_rules`) and whether the verdict cannot be reached without it (`needs_answer`, from Z3's missing facts on the machine values). The table is stored per tenant (`fact_extractions`) for `EXTRACTION_TTL_MINUTES`. `POST /api/v1/facts/verify` takes the person's values for that table, once: every fact a rule uses must be sent, a fact left out counts as unknown (never the machine value), and values are type-checked strictly. Steps 6 to 10 then run on the confirmed values, and the log records the machine table, the confirmed values and the rows the person changed. The one-step `POST /api/v1/audit` runs everything on the machine values and maps compliant to `needs_confirmation`.

## A request, step by step

1. **Security middleware** (`Backend/api/security.py`). Checks the `X-API-Key` header against `TRUSTAGENT_API_KEYS` (`tenant:key` pairs) and resolves the tenant, then applies the body-size limit, the per-tenant rate limit and security headers. Unexpected errors return a generic 500 with a request id; the traceback stays in the server log.
2. **Redaction** (`Backend/forensics/privacy.py`). Emails, phone numbers, CCCD/CMND and bank account numbers in the text are replaced with placeholders before anything else reads it. Amounts and head counts are masked first so they survive intact.
3. **Parsing** (`Backend/forensics/semantic/`). `parser.py` detects every scenario the text names (data protection, important data, bonds, tax administration, tax registration, contract penalties), or reads the ones the request names, and extracts facts for each. Each fact keeps its evidence: the clause around the keyword it was read from, plus any part of a clause nothing was read from, attached to the facts read next to it (earlier in the sentence, else the sentence before, else later in the sentence, else the next sentence), because such a part often undoes what came before ("..., nhưng từ tháng 5 đã tắt cả hai"). `money.py` reads amounts ("2 tỷ 500 triệu", "84 500 000 đồng") and head counts. A fact the text does not state stays `None`. Trigger facts (does the activity happen at all?) are `False` when not mentioned, because only what is described gets checked.
4. **Optional LLM proposals** (`Backend/forensics/llm.py` calls Gemini; `_merge` in `Backend/forensics/semantic/parser.py` combines the facts). With `TRUSTAGENT_LLM_EXTRACTION=true` and a Gemini key, Gemini returns facts as JSON in the same schema. The proposal fills only the facts the keyword parser left empty; a fact the two disagree on is dropped. Invalid JSON, an unknown field or any error falls back to keyword mode.
5. **Facts** (`Backend/forensics/facts.py`). One Pydantic model per scenario validates every fact, from either source. Each field's description doubles as the Vietnamese question asked when the fact is missing.
6. **Rules** (`Backend/forensics/rules/catalog.py`). Each check is `trigger -> requirement` over the facts, with a citation and a quote that must appear in a file under `Backend/forensics/rag/legal_data/`. Numbers come from those quotes. Facts that hold by definition (a breached part is worth no more than the whole contract) are axioms.
7. **Decision** (`Backend/forensics/rules/engine.py`). Z3 tests each check against the stated facts: violated if the facts entail the trigger and the negated requirement, satisfied if they entail both, not applicable if they entail the trigger is false, otherwise undetermined with the facts it still needs. A scenario is a violation if any check is violated, needs review if any is undetermined, the facts contradict each other, the solver runs out of time or no check applied, and compliant otherwise. Across scenarios the most severe status wins. Z3 is not thread-safe, so one lock serialises it per process, and each evaluation has one time budget (`Z3_TIMEOUT_MS`).
8. **Guard on LLM facts** (`Backend/forensics/pipeline.py`). When Gemini changed any fact, the scenario is also evaluated on the keyword facts alone. A violation those facts prove always stands. A scenario that comes out compliant only because of Gemini's facts is reported as needs review with a note.
9. **Explanation** (`Backend/forensics/report.py`). Each violation carries the rule's citation and verbatim quote. A fixed Vietnamese template lists violations with citations, missing facts as questions and satisfied checks, and always ends with the decision-support disclaimer. The LLM never writes it.
10. **Audit log** (`Backend/forensics/database/`). The redacted input, the result and its basis (`confirmed` or `machine_read`) are stored per tenant (SQLAlchemy async; SQLite by default, Postgres in Docker). A tenant can only read its own records.

Blocking work (the parser, Z3, Gemini) runs in a worker thread under `REQUEST_TIMEOUT_S`; a slow check returns 504 without holding up other requests.

## Routes

| Route | Purpose |
| --- | --- |
| `GET /health` | liveness and the deployed commit |
| `POST /api/v1/facts/extract` | read the facts of a description, with evidence (step 1) |
| `POST /api/v1/facts/verify` | judge the confirmed facts and log the result (step 2) |
| `POST /api/v1/audit` | one-step check on unconfirmed facts, never `compliant` (for other systems) |
| `GET /api/v1/forensics/audit`, `/audit/{id}` | read the tenant's audit log |

Everything except `/health` needs `X-API-Key`. `/docs` and the OpenAPI schema are off when `APP_ENV=production`. The generated reference is [docs/API.md](docs/API.md).

## Front end

`Frontend/` is a Next.js app with three pages; [DESIGN.md](DESIGN.md) is its design reference. The checker (`app/page.tsx`, `components/check/CheckFlow.tsx`) has three steps: the description; the confirm step, where the redacted text (`DocumentView.tsx`) sits beside one card per fact (`QuestionCard.tsx`), and every value the machine proposes for a fact a rule uses starts unconfirmed, so the result button stays disabled until the person keeps or changes each one; and the result (`ResultView.tsx`), with each rule's outcome, the legal quote, the facts it rests on and the facts the person changed, plus copy, PDF and text exports. The audit log (`app/audit-trail/page.tsx`, `components/history/AuditLog.tsx`) lists only the checks this browser made: their ids live in local storage and are loaded by id, at most 100 a request, and the list filters by outcome, area and text and exports to Excel, PDF and text. The rules page (`app/quy-dinh/page.tsx`) lists every rule with its quote. "Hỏi TrustAgent" (`components/ask/AskPanel.tsx`) answers in the browser from the rule list and the current result, with no model call. `Frontend/scripts/ui-e2e.mjs` drives all of it in a browser as part of the frontend e2e gate. The browser only talks to its own origin. `Frontend/proxy.ts` puts every page behind basic auth except `/healthz` and static assets (or none when `PUBLIC_TRIAL=true`), and `Frontend/app/api/v1/[...path]/route.ts` forwards five routes (`facts/extract`, `facts/verify`, `rules`, the audit records by id and one record) to `BACKEND_URL`, adding `BACKEND_API_KEY` on the server. It accepts a POST only from the same origin and as JSON, caps the body at 32 KB, drops unknown query parameters and allows 20 writes a minute per client address (`UI_WRITES_PER_MINUTE`, `lib/proxy-rules.ts`).

## Legacy flow

`Backend/legacy/` holds an older XML e-invoice check and a keyword lookup over the legal texts (`Backend/forensics/rag/retriever.py`). Its routes (`/api/v1/kiem-tra/upload`, `/api/v1/tra-cuu-luat`) are mounted only when `ENABLE_LEGACY_DOCUMENT_FLOW=true`.

## Deployment

`render.yaml` is a Render Blueprint with two free web services, `trustagent-api` and `trustagent-web`, deployed from `main`. No TrustAgent service runs on Render at the moment. Secrets and the API's public URL (`BACKEND_URL` of the web service) are set in the Render dashboard, not in the file; the UI refuses to start in production when `BACKEND_URL` is missing or is plain http to a public host. On the free plan the SQLite audit log is wiped on every redeploy or restart.
