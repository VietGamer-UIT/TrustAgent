# Handoff

Cập nhật: 2026-12-14 ICT. Ghi đè mỗi phiên; lịch sử nằm trong git.

## Trạng thái
- `main` ở `9d8d681`. Hai PR đang mở, đều chờ Việt duyệt: PR #5 (giao diện mới theo `DESIGN.md`) và PR #6 (deploy miễn phí lên Vercel và Neon). PR #6 tách nhánh từ PR #5 nên chứa toàn bộ thay đổi của PR #5.
- Luồng chính: `POST /api/v1/facts/extract` đề xuất dữ kiện kèm đoạn chữ làm căn cứ, người dùng xác nhận hoặc sửa từng dòng trên giao diện, `POST /api/v1/facts/verify` cho Z3 kết luận trên dữ kiện đã xác nhận. `POST /api/v1/audit` (một bước) không bao giờ trả tuân thủ.
- PR #6 bỏ `render.yaml`. API và giao diện chạy thành hai project Vercel (Root Directory `Backend` và `Frontend`, region `sin1`), nhật ký nằm trên Postgres của Neon. Trên Vercel API không chịu chạy với SQLite. Các bước ở `docs/DEPLOY.md`.
- Python lên 3.12; phụ thuộc của API ở `Backend/requirements.txt`, biên dịch bằng `uv pip compile ... --universal` cho mọi hệ điều hành.
- 545 test PASS, 2 test Postgres SKIPPED khi không có `TEST_DATABASE_URL` (CI chạy chúng với một Postgres 16). Eval keyword (`scripts/eval_golden.py`), ngưỡng ở `EVAL_GATES` trong `scripts/verify.py`:

  | Bộ | (a) máy tự kết luận | (b) dữ kiện đúng | (c) Z3 trên gold_facts | Đoạn chữ hiện đúng | Sửa xong ra đúng |
  |---|---|---|---|---|---|
  | Ca vàng (50) | 47/50 | 302/316 | 50/50 | | |
  | Cách viết lạ (28) | 4/28 | 188/215 | 28/28 | 28/28 | 28/28 |

- Thử tải ở máy phát triển (một tiến trình API, máy 4 lõi, Postgres cùng máy, 1.000 người bắt đầu trong 10 giây): 997/1.000 lần kiểm tra xong, 3 lần mất kết nối phía client, máy chủ không ghi lỗi, trung vị 27,5 giây cho một lần kiểm tra vì xếp hàng sau một tiến trình. Chưa đo trên Vercel.

## Gate
| Gate | Kết quả | Bằng chứng |
| --- | --- | --- |
| verify.py trên nhánh PR #6 | PASS | mọi bước PASS trừ docker SKIPPED (máy không có Docker) và e2e giao diện (máy không có trình duyệt; CI chạy bước này) |
| Test Postgres | PASS | `tests/test_postgres.py` với Postgres 16 ở máy và trong CI |
| Production smoke | NOT RUN | chưa có bản deploy |

## Chờ Việt
1. Duyệt và gộp PR #6. Gộp PR #6 là đủ vì nó đã chứa PR #5; sau đó đóng PR #5.
2. Deploy theo `docs/DEPLOY.md`: tạo Neon ở Singapore, hai project Vercel, bật Analytics và luật rate limit trong firewall của project giao diện.
3. Sau khi deploy: `python scripts/smoke_prod.py <URL API> --commit <sha>`, rồi thử tải bằng `scripts/load_test.py` với một tenant `loadtest` tạm.

## Giới hạn đã biết
- Người xác nhận có thể bấm mọi dòng mà không đọc; khi đó kết luận vẫn là của máy, và bản ghi vẫn ghi là đã xác nhận. Mỗi dòng hiện đoạn chữ làm căn cứ và nguồn (bộ đọc từ khóa hay mô hình ngôn ngữ) để giảm rủi ro này.
- Dòng máy để trống được gửi là chưa rõ, nên chỉ dẫn tới cần xem xét thêm; người dùng phải tự điền nếu muốn kết luận chắc.
- Tên viết hoa toàn bộ trong văn bản viết hoa toàn bộ, đứng sau nhãn viết hoa ("ÔNG NGUYỄN VĂN AN"), không được che: không phân biệt được với chữ thường bằng hình thức.
- Ở luồng hai bước, chốt chặn so với dữ kiện từ khóa không áp dụng: một giá trị Gemini đề xuất mà người dùng giữ được tính là đã xác nhận. Chế độ LLM tắt mặc định.
- Chưa giới hạn số lần thử mật khẩu basic auth ở giao diện (API đã giới hạn key sai theo địa chỉ).
- Nhật ký trên giao diện chỉ nhớ mã các lần kiểm tra trong trình duyệt đã làm; xóa dữ liệu trình duyệt là mất danh sách (bản ghi vẫn còn ở API).
- "1,000" ở ô phần trăm được đọc là 1 (dấu phẩy là dấu thập phân theo vi-VN).
- Ba ca vàng máy tự kết luận sai là cách diễn đạt thân mật bộ đọc từ khóa chưa nhận ra (para-02, para-03, para-04).
- Chưa chạy: Docker build, eval chế độ Gemini (không có key).

## Việc tiếp theo chạy được ngay
1. Đo chế độ Gemini trên hai bộ eval khi có key (`GEMINI_API_KEY`, `TRUSTAGENT_LLM_EXTRACTION=true`, rồi `python scripts/eval_golden.py`).
2. Thêm cách viết lạ mới vào `tests/fixtures/unusual_phrasing.jsonl` khi gặp ở pilot; gate sẽ đòi đoạn chữ gây hiểu sai hiện ở dòng đọc sai.
3. Ghi lại ai đã đọc audit, và đổi key không cần khởi động lại (SECURITY.md).

## TODO(legal-review)
Lấy danh sách mới nhất bằng `git grep -n "TODO(legal-review)"`. Hiện có (đều trong `Backend/forensics/rules/catalog.py`):
- Nghị định 356/2025: các yêu cầu về sự đồng ý của chủ thể dữ liệu chưa được mã hóa.
- Ngưỡng 100.000 và 10.000 chủ thể lấy từ Mẫu số 09, không từ một điều khoản; cần luật sư xác nhận mẫu này tạo nghĩa vụ.
- Nghị định 200/2026: chào bán của công ty đại chúng (Điều 16) chưa mô hình hóa; tư cách nhà đầu tư chiến lược (điểm e khoản 1 Điều 9) lấy theo mô tả, không kiểm tra.
- Mức tiền chậm nộp thuế (Luật Quản lý thuế) chưa có trong `legal_data`, nên không tính số tiền.
- Đăng ký thuế theo cơ chế một cửa liên thông (khoản 2 Điều 6 Nghị định 252/2026) theo thời hạn đăng ký doanh nghiệp, chưa có trong `legal_data`.
- Ngoại lệ Điều 266 Luật Thương mại chưa có trong `legal_data`.
