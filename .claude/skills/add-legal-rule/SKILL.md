---
name: add-legal-rule
description: Checklist for adding or changing a TrustAgent legal rule (a Z3 check in Backend/forensics/rules/catalog.py) with its source text, facts, extraction, golden cases and eval. Use whenever a threshold, article or scenario is added or edited.
---

# Thêm một quy tắc pháp lý

Không có nguồn thì không mã hóa. Thiếu văn bản gốc trong repo thì ghi `TODO(legal-review)` ở chỗ cần quy tắc và dừng.

1. **Văn bản.** Chép nguyên văn điều khoản vào `Backend/forensics/rag/legal_data/<văn bản>.md` (file mới hoặc file sẵn có). Không diễn giải, không thêm ngưỡng tự viết.
2. **Dữ kiện.** Thêm field vào model của lĩnh vực trong `Backend/forensics/facts.py`: kiểu `Optional`, mặc định `None`, `description` tiếng Việt đọc thành câu hỏi (nó thành `missing_facts[].question`). Prompt LLM lấy field từ `FACT_MODELS`, không cần sửa prompt.
3. **Trích từ khóa.** Cập nhật hàm `extract_<lĩnh vực>` trong `Backend/forensics/semantic/parser.py`. Dữ kiện kích hoạt dùng `_mentions` (không nhắc thì `False`); dữ kiện yêu cầu dùng `_stated` (không nhắc thì `None`, có "không/chưa/thiếu" thì `False`). Số tiền qua `find_amounts`, số người qua `find_counts`.
4. **Quy tắc.** Thêm `Check(...)` vào `ScenarioRules` của lĩnh vực trong `Backend/forensics/rules/catalog.py`: `id` duy nhất, `trigger`, `requirement`, `legal_file`, `citation` (điểm, khoản, điều, văn bản), `quote` là đoạn nguyên văn có trong `legal_file`, `violation` là câu tiếng Việt. Ngưỡng là hằng số đặt tên ở đầu file. Ràng buộc luôn đúng giữa các dữ kiện đưa vào `axioms`. Tránh nhân hai biến với nhau (Z3 phi tuyến dễ timeout).
5. **Lĩnh vực mới** (nếu có): thêm vào `ScenarioType` và `FACT_MODELS` (`facts.py`), `_EXTRACTORS` và từ khóa nhận diện (`parser.py`), `RULES` (`catalog.py`), `SCENARIO_LABELS` (`Backend/forensics/report.py` và `Frontend/lib/labels.ts`), và `Area` trong `Backend/api/schemas.py` (để người dùng thêm lĩnh vực bằng tay).
6. **Test.** Trong `tests/test_rules.py`: một ca vi phạm, một ca thiếu dữ kiện ra `needs_review`, một ca phủ định. `test_every_check_quotes_text_that_exists_in_legal_data` tự kiểm `quote`.
7. **Ca vàng.** Thêm 5 đến 8 ca mỗi lĩnh vực vào `tests/fixtures/golden_cases.jsonl` (mỗi dòng `id`, `text`, `expected_scenario`, `expected_status`, `expected_rules`, `gold_facts`), viết trước khi chạy để không chỉnh ca theo code. `gold_facts` là dữ kiện đúng theo nghĩa câu: dữ kiện kích hoạt không nhắc tới thì `false`, dữ kiện khác không nêu thì `null`. Một cách viết dễ làm máy đọc sai thì thêm vào `tests/fixtures/unusual_phrasing.jsonl` kèm `misleading_phrase` và `misleading_facts`.
8. **Chạy.** `python -m pytest`, `python scripts/eval_golden.py`, `python scripts/gen_api_docs.py` nếu schema API đổi, rồi `python scripts/verify.py`. Số nào tăng thì nâng ngưỡng tương ứng ở `EVAL_GATES` (và `GOLDEN_MIN_ACCURACY`) trong `scripts/verify.py` lên đúng số đo được. `verdict_gold` phải là 1.0: thấp hơn là lỗi quy tắc. Chỉ hạ ngưỡng khi có thay đổi có chủ đích, ghi lý do ngay cạnh.
9. **Ghi lại.** Điều chưa mô hình hóa của điều khoản (ngoại lệ, trường hợp khác) ghi `TODO(legal-review)` ngay trên `Check`.
