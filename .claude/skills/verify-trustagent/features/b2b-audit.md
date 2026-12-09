# B2B audit

An integrating system sends a description and receives a one-step verdict on facts nobody confirmed, with the fact table attached; the check is stored in the caller's audit log with `basis` `machine_read`. It never answers `compliant`.

## Sub-features

- `b2b-result` a violation is reported with rule and quote; `facts_confirmed` and `is_compliant` are false; `scenarios` holds the fact table.
- `b2b-never-compliant` a rule-abiding description returns `needs_confirmation`, not `compliant`.
- `b2b-stored` the check appears in the tenant's audit log.

## How to get to it (user POV)

- `POST /api/v1/audit` with `{"description": "..."}` and the tenant's `X-API-Key`. There is no UI entry point.

## Driving it with control.py

Preconditions: a healthy run.

- **Result.** Body `{"description":"Phát hành trái phiếu riêng lẻ 100 tỷ, chưa kiểm toán báo cáo tài chính"}`. Run `C call POST /api/v1/audit --json-file bond.json --save b2b-result`. 200, `status` `violation`, `violations[0].rule` `BOND-AUDITED-FS`.
- **Never compliant.** Body `{"description":"Công ty phát hành trái phiếu riêng lẻ, báo cáo tài chính năm trước đã kiểm toán, chỉ bán cho nhà đầu tư chứng khoán chuyên nghiệp, công bố kết quả chào bán sau 7 ngày."}`. 200, `status` `needs_confirmation`, `is_compliant` false.
- **Stored.** Run `C call GET /api/v1/forensics/audit --save b2b-stored`. 200, the newest item has the same `id` as the result's `audit_id` and `basis` `machine_read`.

## Gotchas

- The field is `description`; any other name returns 422.
