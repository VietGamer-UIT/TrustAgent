# Handoff

Cập nhật: 2026-12-09 ICT. Ghi đè mỗi phiên; lịch sử nằm trong git.

## Trạng thái
- Nhánh `refactor/v2` chưa merge vào `main`. Production trên Render vẫn chạy bản cũ của `main`.
- `python scripts/verify.py`: PASS trên `refactor/v2`; Docker SKIPPED vì máy dev chưa cài Docker.
- Eval keyword: 47/50 ca đúng (0,94), ngưỡng CI 0,94.

## Gate
| Gate | Kết quả | Bằng chứng |
| --- | --- | --- |
| verify.py | PASS | `python scripts/verify.py`, mọi bước PASS trừ docker SKIPPED |
| CI trên main | NOT RUN | workflow `.github/workflows/ci.yml` mới, chưa chạy trên `main` |
| Production smoke | NOT RUN | chờ merge và deploy; `python scripts/smoke_prod.py --commit <sha>` |

## Việc tiếp theo chạy được ngay
1. Mở PR `refactor/v2` vào `main`, chờ CI xanh rồi merge.
2. Sau khi Render deploy xong: `python scripts/smoke_prod.py https://trustagent-api.onrender.com --commit <sha của main>`.

## Chờ Việt
- Đặt secret trên Render cho `trustagent-api`: `TRUSTAGENT_API_KEYS`, `GEMINI_API_KEY` (chỉ khi bật LLM). Cho `trustagent-web`: `BACKEND_API_KEY` (một key trong `TRUSTAGENT_API_KEYS`), `BASIC_AUTH_USER`, `BASIC_AUTH_PASSWORD`. Tạo giá trị bằng `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
- Nếu `trustagent-web` chưa có trên Render: Render Dashboard, New, Blueprint, chọn repo này để Render đọc `render.yaml`.
- Schema audit log đã đổi: xóa file SQLite cũ, hoặc `docker compose down -v` nếu dùng Postgres trong Docker.

## TODO(legal-review)
Lấy danh sách mới nhất bằng `git grep -n "TODO(legal-review)"`. Hiện có:
- Nghị định 356/2025: các yêu cầu về sự đồng ý của chủ thể dữ liệu chưa được mã hóa.
- Ngưỡng 100.000 và 10.000 chủ thể lấy từ Mẫu số 09, không từ một điều khoản; cần luật sư xác nhận mẫu này tạo nghĩa vụ.
- Nghị định 200/2026: chào bán của công ty đại chúng (Điều 16) chưa mô hình hóa; tư cách nhà đầu tư chiến lược (điểm e khoản 1 Điều 9) lấy theo mô tả, không kiểm tra.
- Mức tiền chậm nộp thuế (Luật Quản lý thuế) chưa có trong `legal_data`, nên không tính số tiền.
- Đăng ký thuế theo cơ chế một cửa liên thông (khoản 2 Điều 6 Nghị định 252/2026) theo thời hạn đăng ký doanh nghiệp, chưa có trong `legal_data`.
- Ngoại lệ Điều 266 Luật Thương mại chưa có trong `legal_data`.
