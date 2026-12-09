# UI proxy

The web UI sits behind one basic-auth login. Its server forwards four API routes (`facts/extract`, `facts/verify`, the audit list, one record) to the backend and adds the API key itself, so the browser never holds it. Writes must come from the UI's own pages.

## Sub-features

- `ui-auth` pages and `/api/v1/*` return 401 without basic auth; `/healthz` stays open.
- `ui-forward` an authenticated same-origin POST reaches the backend and returns its result.
- `ui-cross-site` a foreign `Origin` or `Sec-Fetch-Site: cross-site` returns 403.
- `ui-content-type` a non-JSON write returns 415.
- `ui-size` a body over 32 KB returns 413.
- `ui-allowlist` a route outside the four forwarded ones returns 404, including the removed `/api/v1/forensics/verify`.

## How to get to it (user POV)

- Open the UI URL in a browser and log in; the home page and "Nhật ký kiểm tra" call the proxy.

## Driving it with control.py

Preconditions: a run launched with `--frontend`, doctor `HEALTHY`.

- **Auth.** Run `C call GET / --via ui --ui-auth none --save ui-auth`. 401 with a `WWW-Authenticate: Basic` header. `C call GET /healthz --via ui --ui-auth none` returns 200.
- **Forward.** Run `C call POST /api/v1/facts/extract --via ui --json-file erased.json --save ui-forward`, then the correct step of fact-confirmation with `--via ui`. 200 both; `status` `violation`; a second read through `--via api` lists the record for `acme` with `basis` `confirmed`.
- **Cross-site.** Same call with `--header "Origin: http://evil.example" --save ui-cross-site`. 403.
- **Content type.** Same call with `--header "Content-Type: text/plain" --save ui-content-type`. 415.
- **Size.** A body file of 40 000 characters. 413.
- **Allowlist.** Run `C call POST /api/v1/audit --via ui --json-file bond.json --save ui-allowlist`. 404. The same for `POST /api/v1/forensics/verify`.

## Gotchas

- `scripts/verify.py` already proves the key never reaches browser files; this map covers runtime behavior only.
- The UI build bakes nothing secret, but a stale `Frontend/.next` from another branch serves old pages; delete it and relaunch if pages look wrong.
