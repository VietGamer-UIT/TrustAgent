# Architecture

One FastAPI process serves the API. A request goes through four steps, all inside `Backend/forensics/`:

1. **Parse** (`semantic/parser.py`). The keyword parser detects the scenario and pulls out numbers and yes/no facts. Every scenario the text names is checked, and the overall status is the worst one. If `TRUSTAGENT_LLM_EXTRACTION=true` and a Gemini key is set, Gemini proposes facts in the same Pydantic schema; they fill only the facts the keyword parser left empty, a fact the two disagree on is dropped, and a result that only Gemini's facts make compliant becomes needs_review. Any error or invalid JSON falls back to the keyword parser. The response says which one ran (`extraction_mode`).
2. **Thresholds** (`rag/extractor.py`). Legal limits such as day counts are read from the matching text in `rag/legal_data/` with regular expressions. If nothing matches, fixed fallback values are used.
3. **Decide** (`z3_engine/`). Each rule encodes its condition as a Z3 constraint. The solver returns SAT (no violation found), UNSAT (a rule is broken, with the violated rule and its legal reference) or UNKNOWN.
4. **Explain** (`semantic/parser.py`). A Vietnamese template turns the result into text.

`pipeline.py` wires these together. `api/` exposes it:

| Route | Purpose |
|---|---|
| `GET /health` | liveness |
| `POST /api/v1/audit` | B2B check, needs `X-API-Key` |
| `POST /api/v1/forensics/verify` | check used by the web UI |
| `GET /api/v1/forensics/audit`, `/audit/{id}` | read the audit log |

Every check is written to the audit log (`database/`, SQLAlchemy async; SQLite by default, Postgres in Docker).

The Next.js frontend in `Frontend/` has two pages, the checker and the audit log. The browser only calls its own origin; Next.js forwards `/api/v1/*` to the backend.

`Backend/legacy/` keeps the older invoice-upload flow (XML e-invoices checked by a document agent and a tax agent) and a legal text lookup. Its routes are mounted only when `ENABLE_LEGACY_DOCUMENT_FLOW=true`.
