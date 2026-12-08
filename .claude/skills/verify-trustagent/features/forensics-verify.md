# Forensics verify

A user submits a Vietnamese description and gets back one of four statuses: `violation` with cited rules, `compliant`, `needs_review` with the facts still missing, or `out_of_scope`. The input is stored with personal identifiers replaced.

## Sub-features

- `verify-violation` a description that breaks a rule returns `violation` with `rule` and `legal_reference`.
- `verify-needs-review` missing facts return `needs_review` and one question per missing fact.
- `verify-compliant` a fully described, rule-abiding activity returns `compliant`.
- `verify-out-of-scope` unrelated text returns `out_of_scope`.
- `verify-redaction` the stored `user_input` carries `[PHONE]`, `[ID]`, `[EMAIL]`, `[ACCOUNT]` instead of the identifiers.

## How to get to it (user POV)

- The "Kiểm chứng ngay" button on the UI home page.
- `POST /api/v1/forensics/verify` with `{"user_input": "..."}`.

## Driving it with control.py

Preconditions: a healthy run; body files written as UTF-8.

- **Violation.** Body `{"user_input":"Doanh nghiệp chậm nộp thuế 10 ngày, liên hệ 0912345678"}`. Run `C call POST /api/v1/forensics/verify --json-file late.json --save verify-violation`. 200, `status` `violation`, `violations[0].rule` `TAX-LATE-PAYMENT`, `legal_reference` names Điều 26 Nghị định 252/2026/NĐ-CP.
- **Needs review.** Body `{"user_input":"Hợp đồng mua bán trị giá 500 triệu, phạt vi phạm 30 triệu"}`. 200, `status` `needs_review`, `missing_facts[0].fact` `breached_value_vnd` with a Vietnamese question.
- **Compliant.** Body `{"user_input":"Hệ thống chấm công bằng vân tay nhân viên, có phân quyền truy cập và mã hóa AES-256"}`. 200, `status` `compliant`, `violations` empty.
- **Out of scope.** Body `{"user_input":"Công ty muốn mở rộng sang Hàn Quốc"}`. 200, `status` `out_of_scope`.
- **Stored and redacted.** Take `audit_id` from the violation step. Run `C call GET /api/v1/forensics/audit/<audit_id> --save verify-stored`. 200, `user_input` ends with `liên hệ [PHONE]`.

## Gotchas

- Every response ends its `explanation` with the decision-support disclaimer; a missing disclaimer is a failure.
- `confidence` is the share of needed facts found, not a probability of being right.
- Inputs over 2000 characters return 422 before any check runs.
