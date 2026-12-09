# Fact confirmation (two-step check)

A user submits a Vietnamese description, gets back the facts the machine read with the words each came from, confirms or corrects them, and gets one of four statuses on the confirmed facts: `violation` with cited rules and the verbatim legal quote, `compliant`, `needs_review` with the facts still missing, or `out_of_scope`. Only this flow can answer `compliant`. The input is stored with personal identifiers replaced.

## Sub-features

- `facts-extract` `POST /api/v1/facts/extract` returns `extraction_id`, `redacted_text` and per scenario a fact table: `value`, `status`, `source`, `evidence` (spans of `redacted_text`), `used_by_rules`, `needs_answer`.
- `facts-misread` a misleading phrase is the evidence of the row it misleads ("mã hóa đã bị xóa" on `has_security_measures`, value `true`).
- `facts-correct` correcting that row in `POST /api/v1/facts/verify` gives `violation`, `facts_confirmed: true`, and `changed_facts` naming the row.
- `facts-compliant` a fully described, rule-abiding activity confirmed as read gives `compliant`.
- `facts-unknown` a fact sent as `null` is unknown: `needs_review` with its question, never the machine value. A fact with `used_by_rules` left out returns 422 naming it.
- `facts-once` the same `extraction_id` a second time returns 409; another tenant's returns 404.
- `facts-redaction` the stored `user_input` carries `[PHONE]`, `[NAME]` and the other placeholders.

## How to get to it (user POV)

- The UI home page: "Đọc dữ kiện", the fact table, "Xem kết luận".
- `POST /api/v1/facts/extract` with `{"description": "..."}`, then `POST /api/v1/facts/verify` with `{"extraction_id": "...", "facts": {"<scenario>": {"<fact>": value}}}`.

## Driving it with control.py

Preconditions: a healthy run; body files written as UTF-8.

- **Extract.** Body `{"description":"Hệ thống chấm công lưu vân tay 2.000 nhân viên, mã hóa đã bị xóa từ tháng trước, có phân quyền truy cập. Liên hệ ông Nguyễn Văn A qua số 0900000000."}`. Run `C call POST /api/v1/facts/extract --json-file erased.json --save facts-extract`. 200; scenario `vn_data_protection`; `has_security_measures` has `value` true and an `evidence[].text` containing "mã hóa đã bị xóa"; `redacted_text` holds `[NAME]` and `[PHONE]`.
- **Correct.** From the saved response, write a verify body with the `extraction_id` and every fact whose `used_by_rules` is true at its `value`, except `has_security_measures: false`. Run `C call POST /api/v1/facts/verify --json-file correct.json --save facts-correct`. 200, `status` `violation`, `facts_confirmed` true, `violations[0].rule` `DP-SECURITY` with a non-empty `quote`, `changed_facts` = that one row.
- **Once.** Send the same body again: 409. Send it as `--tenant beta`: 404.
- **Unknown.** Extract again; send the used facts with `has_security_measures: null`. 200, `status` `needs_review`, `missing_facts` names `has_security_measures`. The same body with the fact left out: 422 "Chưa xác nhận: …", and the sheet is not used up.
- **Compliant.** Extract `{"description":"Công ty phát hành trái phiếu riêng lẻ, báo cáo tài chính năm trước đã kiểm toán, chỉ bán cho nhà đầu tư chứng khoán chuyên nghiệp, công bố kết quả chào bán sau 7 ngày."}` and confirm every used fact as read. 200, `status` `compliant`, `changed_facts` empty.
- **Stored.** Run `C call GET /api/v1/forensics/audit/<audit_id> --save facts-stored` with the correct step's `audit_id`. 200, `basis` `confirmed`, `changed_facts` as returned, `user_input` without the name or number.

## Gotchas

- Values are strict: `"true"` or `1` for a yes/no fact returns 422 and does not use up the sheet.
- Every fact with `used_by_rules` must be sent (null is allowed); unknown fact names or extra fields return 422.
- A sheet expires after `EXTRACTION_TTL_MINUTES` (30): 404.
- Every response ends its `explanation` with the decision-support disclaimer.
