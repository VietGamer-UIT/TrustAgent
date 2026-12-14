# Handoff

Cập nhật: 2026-12-09 ICT. Ghi đè mỗi phiên; lịch sử nằm trong git.

## Trạng thái
- `main` ở `7af22d9` (PR #3: người dùng xác nhận dữ kiện trước khi Z3 kết luận). `python scripts/verify.py` trên `main`: PASS; Docker SKIPPED vì máy dev chưa cài Docker.
- Luồng mới: `POST /api/v1/facts/extract` đề xuất dữ kiện kèm đoạn chữ làm căn cứ, người dùng xác nhận hoặc sửa từng dòng trên giao diện, `POST /api/v1/facts/verify` cho Z3 kết luận trên dữ kiện đã xác nhận. `POST /api/v1/audit` (một bước) không bao giờ trả tuân thủ.
- 531 test PASS. Eval keyword (`scripts/eval_golden.py`), ngưỡng ở `EVAL_GATES` trong `scripts/verify.py`:

  | Bộ | (a) máy tự kết luận | (b) dữ kiện đúng | (c) Z3 trên gold_facts | Đoạn chữ hiện đúng | Sửa xong ra đúng |
  |---|---|---|---|---|---|
  | Ca vàng (50) | 47/50 | 302/316 | 50/50 | | |
  | Cách viết lạ (28) | 4/28 | 188/215 | 28/28 | 28/28 | 28/28 |

- Chưa có service TrustAgent nào trên Render. Tên service cũ trên Render nay thuộc một app khác, nên repo không ghi địa chỉ Render cố định: `render.yaml` để `BACKEND_URL` cho Việt tự điền, `scripts/smoke_prod.py` bắt buộc truyền URL, và một test cấu trúc chặn địa chỉ `*.onrender.com` cố định.

## Gate
| Gate | Kết quả | Bằng chứng |
| --- | --- | --- |
| verify.py trên main | PASS | mọi bước PASS trừ docker SKIPPED (chưa cài) |
| CI trên main | PASS | run 48281769891, commit `7af22d9` |
| verify-trustagent trên main | PASS | 17/17 bước trên instance production-mode tạm (hai bước, 409/404, null, lưu và che dữ liệu, b2b, proxy) |
| Production smoke | NOT RUN | chưa có bản deploy |

## Chờ Việt
1. Khi muốn deploy: Render Dashboard, New, Blueprint, chọn repo này để Render đọc `render.yaml`.
2. Đặt biến cho `trustagent-api`: `TRUSTAGENT_API_KEYS` (dạng `tenant:key,tenant:key`); `GEMINI_API_KEY` chỉ khi bật LLM.
3. Đặt biến cho `trustagent-web`: `BACKEND_URL` (URL https công khai Render cấp cho `trustagent-api`, xem ở trang service), `BACKEND_API_KEY` (một key trong `TRUSTAGENT_API_KEYS`). `render.yaml` đặt sẵn `PUBLIC_TRIAL=true` (dùng thử công khai, không cần tài khoản) nên `BASIC_AUTH_USER`, `BASIC_AUTH_PASSWORD` để trống được; muốn khóa trang bằng mật khẩu thì đặt `PUBLIC_TRIAL=false` và điền hai biến này.
4. Tạo key bằng `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
5. Sau khi deploy xong: `python scripts/smoke_prod.py <URL của trustagent-api> --commit <sha của main>`. Muốn thử cả lần gọi có key thì đặt `TRUSTAGENT_PROD_SMOKE_KEY` trong shell trước khi chạy.
6. Xác nhận proxy của Render thêm đúng một địa chỉ vào `X-Forwarded-For`. `render.yaml` đặt `TRUSTED_PROXY_HOPS=1`; nếu Render thêm nhiều hơn một hop thì giới hạn key sai sẽ đếm theo địa chỉ của proxy thay vì người gọi.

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
