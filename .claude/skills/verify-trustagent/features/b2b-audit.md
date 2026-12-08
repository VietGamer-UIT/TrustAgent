# B2B audit

An integrating system sends a description and receives the same result as forensics verify; the check is stored in the caller's audit log.

## Sub-features

- `b2b-result` the response has the same fields and status as forensics verify.
- `b2b-stored` the check appears in the tenant's audit log.

## How to get to it (user POV)

- `POST /api/v1/audit` with `{"description": "..."}` and the tenant's `X-API-Key`. There is no UI entry point.

## Driving it with control.py

Preconditions: a healthy run.

- **Result.** Body `{"description":"Phát hành trái phiếu riêng lẻ 100 tỷ, chưa kiểm toán báo cáo tài chính"}`. Run `C call POST /api/v1/audit --json-file bond.json --save b2b-result`. 200, `status` `violation`, `violations[0].rule` `BOND-AUDITED-FS`.
- **Stored.** Run `C call GET /api/v1/forensics/audit --save b2b-stored`. 200, the newest item has the same `id` as the result's `audit_id`.

## Gotchas

- The field is `description` here and `user_input` on forensics verify; the wrong name returns 422.
