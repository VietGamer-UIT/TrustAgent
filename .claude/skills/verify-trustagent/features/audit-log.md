# Audit log

A tenant lists, filters and opens its stored checks. It never sees another tenant's checks.

## Sub-features

- `log-list` newest first, with `total`, `limit`, `offset`.
- `log-filter` `?status=violation|compliant|needs_review|out_of_scope` and `?scenario_type=`.
- `log-open` one record by id.
- `log-isolation` another tenant gets an empty list and 404 by id.

## How to get to it (user POV)

- The "Nhật ký kiểm tra" page in the UI, with its status filter.
- `GET /api/v1/forensics/audit` and `GET /api/v1/forensics/audit/{id}`.

## Driving it with control.py

Preconditions: at least one facts verify call made by `acme` in this run (see fact-confirmation).

- **List.** Run `C call GET /api/v1/forensics/audit --save log-list`. 200, `total` equals the number of checks made.
- **Filter.** Run `C call GET "/api/v1/forensics/audit?status=needs_review" --save log-filter`. Every item has `status` `needs_review`.
- **Open.** Run `C call GET /api/v1/forensics/audit/<id> --save log-open`. 200, same `id`, `user_input` redacted.
- **Isolation.** Run `C call GET /api/v1/forensics/audit --tenant beta --save log-beta-list` and `C call GET /api/v1/forensics/audit/<id> --tenant beta --save log-beta-open`. 200 with `total` 0, then 404.

## Gotchas

- An unknown status value returns 422, not an empty list.
