# TrustAgent

TrustAgent reads a short Vietnamese description of a business activity, such as a contract clause, a bond offering or a data breach, and checks it against 16 rules taken from Vietnamese laws and decrees. The machine reads the facts and shows the words each one came from, a person confirms or corrects them, and the Z3 solver decides on the confirmed facts. Each answer is one of four statuses: violation, compliant, needs review (with the questions that would settle it) or out of scope. Every violation quotes the sentence of the law it comes from. A language model can be switched on to help read the text, but it never decides.

![The confirm step: the description with the words the machine relied on highlighted, beside one question per fact; the machine guessed "yes" for "security measures applied?" from "mã hóa đã bị xóa từ tháng trước", and every guess waits for the person to keep or change it](docs/screenshots/04-erased-before-desktop.png)

Try it: https://trustagent-vn.vercel.app

The site is in Vietnamese. On a first visit, pick one of the examples under the text box (the contract penalty one is the shortest), answer the questions on the fact review step and read the conclusion. One check takes about two minutes. Please don't paste real company or client details: the trial needs no sign-in, and the description (with emails, phone numbers, ID and bank account numbers removed) is stored in the log. The Góp ý (feedback) button on the result page opens a short form for reporting a misread fact or anything unclear.

Author: Đoàn Hoàng Việt. Tiếng Việt: [README.vi.md](README.vi.md).

## What it checks

| Area | Legal text in the repo | Rules |
| --- | --- | --- |
| Personal data protection | Decree 356/2025/NĐ-CP | access control and security measures for sensitive data, 60-day filing after a cross-border transfer, national-security assessment above the Form 09 thresholds, 72-hour notice to data subjects and 5-year records when location or biometric data leaks |
| Important and core data | Decree 165/2025/NĐ-CP | impact assessment before a cross-border transfer, approval before core data leaves the country |
| Private corporate bonds | Decree 200/2026/NĐ-CP | audited prior-year statements, eligible investors for plain and for convertible bonds, results disclosed within 10 days |
| Tax administration | Decree 252/2026/NĐ-CP | late payment interest starts the day after the deadline |
| Tax registration | Circular 90/2026/TT-BTC, Decree 252/2026/NĐ-CP | foreign suppliers must register unless all revenue is withheld, 10-working-day deadline for direct first registration |
| Contract penalties | Article 301, Commercial Law 2005 | penalty capped at 8% of the breached obligation |

The texts live in `Backend/forensics/rag/legal_data/`. A test fails if a rule quotes a sentence that is not in its file. Parts of these laws that are not modelled are marked `TODO(legal-review)` in `Backend/forensics/rules/catalog.py`.

## How it decides

```mermaid
flowchart LR
    A[Vietnamese text] --> B[PII redaction]
    B --> C[Keyword parser]
    B -. optional .-> D[Gemini proposes facts]
    C --> E[Fact table with evidence]
    D -. fills gaps only .-> E
    E --> P[Person confirms or corrects]
    P --> F[Z3: entailment per rule]
    F --> G[Vietnamese template + legal quotes]
    G --> H[(Audit log)]
```

The parser finds every area the text mentions, pulls out amounts, day counts and yes/no facts, and records the words each fact was read from. A fact the text does not state stays empty. The person sees each fact next to those words, answers the questions the verdict depends on, and fixes rows the parser misread. For each rule, Z3 checks whether the confirmed facts prove a violation, prove compliance, or leave the question open; an open question becomes a needs-review answer that lists the missing facts. When several areas apply, the most severe status wins. Details are in [ARCHITECTURE.md](ARCHITECTURE.md).

Why the person is in the loop: a keyword reader sees "mã hóa" in "mã hóa đã bị xóa từ tháng trước" and reads encryption as in place. On its own that gives a compliant answer for a system whose encryption was removed. In the fact table the row shows exactly those words, the person changes it to "Không", and Z3 reports the violation.

## Run it

You need Python 3.12. The web UI needs Node 20.9 or later (CI and Docker use 22).

Locally, with a development key setup:

```bash
python -m venv .venv
.venv/bin/python -m pip install -r Backend/requirements.txt -r requirements-dev.txt   # Windows: .venv\Scripts\python
cp .env.example .env    # set TRUSTAGENT_API_KEYS=demo:<a long random key>
cd Backend && ../.venv/bin/python -m uvicorn main:app --port 8000
```

Generate a key with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Then call the API with the key in the `X-API-Key` header:

```bash
printf '%s' '{"description": "Hợp đồng cung cấp dịch vụ phần mềm trị giá 500 triệu VNĐ. Điều khoản phạt vi phạm được ghi là 60 triệu VNĐ."}' > body.json
curl -s http://127.0.0.1:8000/api/v1/audit \
  -H "X-API-Key: <your key>" -H "Content-Type: application/json" --data-binary @body.json
```

The body goes through a file because some Windows shells mangle UTF-8 in command-line arguments.

The answer (shortened):

```json
{
  "scenario": "vn_contract_penalty",
  "status": "violation",
  "violations": [
    {
      "rule": "CONTRACT-PENALTY-CAP",
      "detail": "Mức phạt 60.000.000 đồng vượt 8% giá trị phần nghĩa vụ bị vi phạm (hợp đồng trị giá 500.000.000 đồng, nên phần bị vi phạm không thể lớn hơn). Ngoại lệ của Điều 266 Luật Thương mại không được xét.",
      "legal_reference": "Điều 301 Luật Thương mại 2005"
    }
  ],
  "missing_facts": [],
  "extraction_mode": "keyword",
  "confidence": 1.0
}
```

That call is the one-step check. Nobody has looked at the facts the parser read, so it never answers `compliant`: a text with no violation found comes back as `needs_confirmation`, with `facts_confirmed: false` and the fact table (value, status, source and the words each value was read from) in `scenarios`. A one-step violation is reported as such, since the facts that prove it are on the table for anyone to check.

A `compliant` verdict needs two calls. `POST /api/v1/facts/extract` returns the redacted text, the fact table and an `extraction_id`. A person checks the table, fixes what the parser misread, and sends every fact the rules use back to `POST /api/v1/facts/verify` (`null` where the answer is unknown). Z3 decides on those values, and the answer lists the rows the person changed. The server keeps the fact table, not the original text, for 30 minutes (`EXTRACTION_TTL_MINUTES`), and each `extraction_id` can be confirmed once.

The web UI runs from `Frontend/`. It has the three steps (description, fact table, verdict) and the audit log, where each record says whether its facts were confirmed and which rows the person changed:

```bash
cd Frontend && npm ci
BACKEND_URL=http://127.0.0.1:8000 BACKEND_API_KEY=<your key> npm run dev    # http://localhost:3000
```

The browser never sees the key: the Next.js server adds it when it forwards the five routes the UI uses (`facts/extract`, `facts/verify`, the rule list, audit records by id and one audit record) to the backend. The UI has three pages: the check, the audit log of this browser's checks, and the rules it checks against. Its design is in [DESIGN.md](DESIGN.md). `python scripts/screenshots.py --channel msedge` rebuilds the UI, runs it against a fresh API and saves the main states at 1440 px and 375 px to `docs/screenshots/`.

With Docker, fill `POSTGRES_PASSWORD`, `TRUSTAGENT_API_KEYS`, `FRONTEND_API_KEY` (one of those keys) and `BASIC_AUTH_USER` / `BASIC_AUTH_PASSWORD` in `.env`, then run `docker compose up --build`. The UI is on port 3000 behind basic auth.

The full API reference is [docs/API.md](docs/API.md), generated from the OpenAPI schema.

## Put it online

Both halves run on Vercel's free Hobby plan, as two Vercel projects built from this repo: one with Root Directory `Backend` for the API and one with `Frontend` for the web UI. Vercel functions keep no files between requests, so the audit log lives in a free Neon Postgres database. On Vercel the API refuses to start with SQLite. The steps, the variables each project needs and what happens when a free limit runs out are in [docs/DEPLOY.md](docs/DEPLOY.md), in Vietnamese.

`scripts/load_test.py` runs the two-step check for many people at once (rule list, extract, verify, log entry) and prints latency percentiles and status codes. On 15 December 2026 I ran it from one home computer against the deployed site at https://trustagent-vn.vercel.app (web UI, API and Neon Postgres all on free plans), with 1,000 people started within 10 seconds and the UI's per-address write limit raised for the run. All 1,000 checks finished with status 200 and no network error, in 88.8 seconds overall (11.3 checks a second). A full check took 65.8 seconds at the median and 82.6 seconds at the 95th percentile. Every request came from that one computer and went through the UI's proxy, so these times include the client's own limits, and I have not measured how the rest of the wait splits between Vercel and the database. For comparison, one API process on a 4-core machine with a local Postgres finished 997 of the 1,000 checks (3 lost their connection on the client side) with a median of 27.5 seconds.

## How well it reads Vietnamese

`tests/fixtures/golden_cases.jsonl` holds 50 cases I wrote by hand, each with the facts a careful reader would take from it (`gold_facts`). `tests/fixtures/unusual_phrasing.jsonl` holds 28 more, written to mislead the reader: a safeguard described as removed, refused, partial or undone in the next sentence. None of them has been reviewed by a lawyer. `python scripts/eval_golden.py` reports three numbers for each set:

| | Golden (50) | Unusual phrasing (28) |
| --- | --- | --- |
| (a) verdict on the facts the machine read, no person involved | 47/50 | 4/28 |
| (b) facts read the same as `gold_facts` | 302/316 (0.956) | 188/215 (0.874) |
| (c) verdict when the confirmed facts are right (`gold_facts`) | 50/50 | 28/28 |

(a) is what a one-step answer would get, and the unusual set shows why one-step answers are never `compliant`. (c) checks the rules themselves: with correct facts every case gets its expected verdict. For the unusual set the evaluation also checks the step in between: in all 28 cases, every row the misleading words made the machine read wrongly shows those words as its evidence, and correcting the misread rows gives the expected verdict (28/28). A row the machine left empty is not counted as misread: it goes as unknown unless the person fills it in, which can lead to needs review but never to a wrong compliant or violation. `scripts/verify.py` fails if any of these numbers drops.

In the default keyword mode, 47 of 50 are correct on (a) (0.94), and CI fails if that drops below 0.94. Per area:

| Area | Correct |
| --- | --- |
| Personal data protection | 10/10 |
| Important and core data | 6/6 |
| Private corporate bonds | 7/8 |
| Tax administration | 6/7 |
| Tax registration | 7/7 |
| Contract penalties | 7/8 |
| Out of scope | 4/4 |

The three misses are informal paraphrases that the keyword parser does not recognise: two come back out of scope, and one (para-02) is read as tax management but left at needs review. The Gemini mode has not been measured.

## Limitations

- An answer is only as correct as the encoded rules. TrustAgent covers 16 rules from six legal areas, and some articles are encoded only in part (see `TODO(legal-review)`).
- A compliant answer means none of the checked rules is broken by what the text states. It does not mean the activity complies with Vietnamese law, and it is not legal advice.
- The legal texts are copies made in 2026. When a decree is amended or replaced, the file and the rules must be updated by hand.
- The keyword parser reads a fixed set of phrasings and can read a safeguard as in place when the text says it was removed. The fact table shows the words behind each value so a person can catch this, but only if they read it: the UI makes the person click each proposed value, but a person who clicks through without reading gets the machine's verdict. The evidence rule shows a qualifying clause with the facts read in the same sentence or the one next to it, and a sentence that opens with a contrast ("Tuy vậy") or points back ("đó", "này") with the nearest earlier facts; any other reference further back ("Biện pháp đầu tiên đã bị gỡ bỏ" two sentences after the measure) is not linked to that row.
- Names are redacted only after a label (Ông, Bà, Anh, Chị, Khách hàng, Họ tên). A name written without one stays in the stored text.
- Ten wrong API keys within a minute (`FAILED_KEY_LIMIT_PER_MINUTE`) lock out that client address until the minute has passed. Behind one shared NAT or proxy, one client's mistakes lock out everyone at that address. Set `TRUSTED_PROXY_HOPS` to the number of proxies in front of the API so the real client address is used.
- There are no database migrations. An audit log created by an older version is refused at start with a message naming the missing columns; the only path today is to delete it (`docker compose down -v`) and lose its records.

## Check the repo

```bash
python scripts/verify.py
```

This runs ruff, pytest, the golden evaluation, a smoke test of the API in a clean virtualenv, `pip check`, a scan of tracked files for secrets, the Docker build, the frontend build and an end-to-end test of the UI: basic auth, the proxy guards, and the two-step check through the proxy against a running API. A step whose tool is missing is reported as SKIPPED with the reason. On pushes to main and on every pull request, GitHub Actions runs ruff, pytest, the golden evaluation and the scan, builds the frontend, and runs gitleaks; `pip-audit` and `npm audit` report without failing the build.

Security notes are in [SECURITY.md](SECURITY.md).
