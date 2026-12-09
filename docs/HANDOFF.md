# Handoff

Cập nhật: 2026-12-09 ICT. Ghi đè mỗi phiên; lịch sử nằm trong git.

## Trạng thái
- `main` ở `6ce9d41`, CI xanh. `python scripts/verify.py` trên `main`: PASS; Docker SKIPPED vì máy dev chưa cài Docker.
- Eval keyword: 47/50 ca đúng (0,94), ngưỡng CI 0,94. 424 test PASS.
- Chưa có service TrustAgent nào trên Render: Việt đã xóa service cũ. Địa chỉ `https://trustagent-api.onrender.com` hiện thuộc một app khác (trả `{"status":"ok","message":"TxNode API is running"}`, chuỗi không có trong lịch sử repo). Repo không còn ghi địa chỉ này ở đâu: `render.yaml` để `BACKEND_URL` cho Việt tự điền, `scripts/smoke_prod.py` bắt buộc truyền URL, và một test cấu trúc chặn địa chỉ `*.onrender.com` cố định.

## Gate
| Gate | Kết quả | Bằng chứng |
| --- | --- | --- |
| verify.py trên main | PASS | mọi bước PASS trừ docker SKIPPED |
| CI trên main | PASS | commit `6ce9d41` |
| Production smoke | NOT RUN | chưa có bản deploy |

## Chờ Việt
1. Khi muốn deploy: Render Dashboard, New, Blueprint, chọn repo này để Render đọc `render.yaml`.
2. Đặt biến cho `trustagent-api`: `TRUSTAGENT_API_KEYS` (dạng `tenant:key,tenant:key`); `GEMINI_API_KEY` chỉ khi bật LLM.
3. Đặt biến cho `trustagent-web`: `BACKEND_URL` (URL https công khai Render cấp cho `trustagent-api`, xem ở trang service), `BACKEND_API_KEY` (một key trong `TRUSTAGENT_API_KEYS`), `BASIC_AUTH_USER`, `BASIC_AUTH_PASSWORD`.
4. Tạo key bằng `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
5. Sau khi deploy xong: `python scripts/smoke_prod.py <URL của trustagent-api> --commit <sha của main>`. Muốn thử cả lần gọi có key thì đặt `TRUSTAGENT_PROD_SMOKE_KEY` trong shell trước khi chạy.

## Giới hạn đã biết
- Bộ đọc từ khóa vẫn có thể kết luận tuân thủ khi mô tả nói một biện pháp đã ngừng, bị từ chối hay chỉ làm một phần bằng cách viết nó chưa biết. README ghi rõ điều này. Sửa tận gốc cần cách trích dữ kiện khác: đo chế độ Gemini trên bộ ca vàng, hoặc form hỏi có cấu trúc cho các biện pháp bảo vệ.
- Chưa giới hạn số lần thử key sai ở API và mật khẩu basic auth ở giao diện.
- "hai tuần" chưa được đọc thành số ngày chậm nộp.
- Chưa chạy: Docker build, eval chế độ Gemini (không có key).

## TODO(legal-review)
Lấy danh sách mới nhất bằng `git grep -n "TODO(legal-review)"`. Hiện có:
- Nghị định 356/2025: các yêu cầu về sự đồng ý của chủ thể dữ liệu chưa được mã hóa.
- Ngưỡng 100.000 và 10.000 chủ thể lấy từ Mẫu số 09, không từ một điều khoản; cần luật sư xác nhận mẫu này tạo nghĩa vụ.
- Nghị định 200/2026: chào bán của công ty đại chúng (Điều 16) chưa mô hình hóa; tư cách nhà đầu tư chiến lược (điểm e khoản 1 Điều 9) lấy theo mô tả, không kiểm tra.
- Mức tiền chậm nộp thuế (Luật Quản lý thuế) chưa có trong `legal_data`, nên không tính số tiền.
- Đăng ký thuế theo cơ chế một cửa liên thông (khoản 2 Điều 6 Nghị định 252/2026) theo thời hạn đăng ký doanh nghiệp, chưa có trong `legal_data`.
- Ngoại lệ Điều 266 Luật Thương mại chưa có trong `legal_data`.
