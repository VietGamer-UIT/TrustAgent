# Handoff

Cập nhật: 2026-12-09 ICT. Ghi đè mỗi phiên; lịch sử nằm trong git.

## Trạng thái
- `refactor/v2` đã merge vào `main` (PR #1, commit `77dc9cb`). CI xanh cả ba job: backend, secrets, frontend.
- `python scripts/verify.py` trên `main`: PASS; Docker SKIPPED vì máy dev chưa cài Docker.
- Eval keyword: 47/50 ca đúng (0,94), ngưỡng CI 0,94. 424 test PASS.
- Production trên Render vẫn chạy bản cũ: sau 15 phút `/health` vẫn trả `{"status":"ok","message":"TxNode API is running"}`. Bản mới chưa lên được vì thiếu bước cấu hình chỉ chủ tài khoản Render làm được (mục Chờ Việt).

## Gate
| Gate | Kết quả | Bằng chứng |
| --- | --- | --- |
| verify.py trên main | PASS | mọi bước PASS trừ docker SKIPPED |
| CI trên PR #1 | PASS | backend, secrets, frontend trên commit `6d3ff52`; cây của `77dc9cb` giống hệt |
| Production smoke | BLOCKED | `python scripts/smoke_prod.py --commit 77dc9cb --wait 900`: `/health` vẫn là app cũ |

## Chờ Việt
1. Trên Render, mở service `trustagent-api`:
   - Nếu service không do Blueprint quản lý: đổi Build Command thành `pip install -r requirements.txt` (file `requirements-render.txt` cũ đã bị xóa) và Start Command thành `cd Backend && uvicorn main:app --host 0.0.0.0 --port $PORT`. Cách gọn hơn là tạo lại bằng New, Blueprint, chọn repo này để Render đọc `render.yaml`.
   - Đặt `TRUSTAGENT_API_KEYS` dạng `tenant:key,tenant:key` (biến cũ `TRUSTAGENT_API_KEY` số ít không còn được đọc). Thiếu biến này thì app từ chối khởi động ở production. Chỉ đặt `GEMINI_API_KEY` khi muốn bật LLM.
   - Xem Logs của lần deploy gần nhất để biết lỗi nằm ở build hay ở lúc khởi động.
2. Service `trustagent-web` (nếu chưa có thì tạo bằng Blueprint): đặt `BACKEND_API_KEY` (một key trong `TRUSTAGENT_API_KEYS`), `BASIC_AUTH_USER`, `BASIC_AUTH_PASSWORD`. Nếu Render đặt tên miền API khác `trustagent-api.onrender.com`, sửa `BACKEND_URL` theo tên thật.
3. Tạo key bằng `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
4. Sau khi deploy xong, chạy `python scripts/smoke_prod.py --commit 77dc9cb`. Muốn thử cả lần gọi có key thì đặt `TRUSTAGENT_PROD_SMOKE_KEY` trong shell trước khi chạy.
5. Schema audit log đã đổi: xóa file SQLite cũ, hoặc `docker compose down -v` nếu dùng Postgres trong Docker.

## Giới hạn đã biết
- Bộ đọc từ khóa vẫn có thể kết luận tuân thủ khi mô tả nói một biện pháp đã ngừng, bị từ chối hay chỉ làm một phần bằng cách viết nó chưa biết. README ghi rõ điều này. Sửa tận gốc cần cách trích dữ kiện khác: đo chế độ Gemini trên bộ ca vàng, hoặc form hỏi có cấu trúc cho các biện pháp bảo vệ.
- Chưa giới hạn số lần thử key sai ở API và mật khẩu basic auth ở giao diện.
- `Frontend/Dockerfile` dùng Node 20, còn CI và Render dùng Node 22.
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
