# AGENTS.md: TrustAgent

TrustAgent đối chiếu mô tả nghiệp vụ tiếng Việt của doanh nghiệp nhỏ với một số quy định đã mã hóa (dữ liệu cá nhân, dữ liệu quan trọng, trái phiếu riêng lẻ, quản lý thuế, đăng ký thuế, phạt hợp đồng) và trả về vi phạm, tuân thủ, cần xem xét thêm hoặc ngoài phạm vi. Đang ở giai đoạn pilot.

## Cách làm việc
- Đọc `docs/HANDOFF.md` và code liên quan trước khi sửa. Dùng lại pattern có sẵn.
- Mỗi thay đổi một mục đích; refactor tách commit riêng.
- Chỉ dùng API, thư viện, file và lệnh đã kiểm tra là tồn tại.
- Kiểm chứng bằng lệnh thật, báo PASS / FAIL / BLOCKED / NOT RUN kèm bằng chứng.
- Có lệnh hay quy ước mới thì sửa file này trong cùng thay đổi.

## Nguyên tắc kỹ thuật
- LLM chỉ đề xuất dữ kiện. Kết luận do `Backend/forensics/rules/` (Z3) đưa ra, chạy offline được.
- Identifier, log, commit bằng tiếng Anh; thông điệp cho người dùng bằng tiếng Việt.
- Thêm hoặc sửa quy tắc luật: dùng skill `add-legal-rule`.

## Lệnh (chạy từ gốc repo)
```powershell
python -m venv .venv; .venv\Scripts\python -m pip install -r Backend/requirements.txt -r requirements-dev.txt   # Python 3.12
.venv\Scripts\python -m pytest                      # toàn bộ test
.venv\Scripts\python scripts/verify.py              # mọi gate; --fast bỏ smoke, docker, frontend; --frontend-only chỉ giao diện (e2e cần trình duyệt: Edge/Chrome có sẵn hoặc `npx playwright install chromium` trong Frontend)
.venv\Scripts\python scripts/eval_golden.py         # ca vàng + bộ cách viết lạ; ngưỡng ở EVAL_GATES trong verify.py
.venv\Scripts\python scripts/screenshots.py --channel msedge   # chụp lại docs/screenshots (API + UI thật); xem từng ảnh
.venv\Scripts\python scripts/smoke_prod.py <URL công khai của API> --commit <sha>   # smoke bản deploy
.venv\Scripts\python scripts/load_test.py <URL của API> --users 1000   # thử tải; key đặt trong LOAD_TEST_API_KEY, không ghi trên dòng lệnh
```
Chạy backend (dev, không cần key):
```powershell
cd Backend; $env:ALLOW_INSECURE_DEV="true"; ..\.venv\Scripts\python -m uvicorn main:app --reload --port 8000
```
Chạy giao diện (cần backend; key là một key trong `TRUSTAGENT_API_KEYS`, hoặc một chuỗi bất kỳ khi backend chạy `ALLOW_INSECURE_DEV` mà không đặt `TRUSTAGENT_API_KEYS`):
```powershell
cd Frontend; npm ci; $env:BACKEND_URL="http://127.0.0.1:8000"; $env:BACKEND_API_KEY="<key>"; npm run dev
```
Kiểm tra nhanh giao diện, không cần trình duyệt (trong `Frontend`): `node scripts/check-proxy.mjs`, `node scripts/check-style.mjs`, `node scripts/check-ask.mjs <rules.json>`, `node scripts/check-pdf.mjs` (chữ trong file PDF xuất ra đọc lại được); `verify.py` chạy cả bốn. Trước khi sửa thứ người dùng nhìn thấy, đọc `DESIGN.md`.

Biến môi trường: `.env.example` và `Frontend/.env.local.example` (`PUBLIC_TRIAL=true` bỏ basic auth cho bản dùng thử công khai; `UI_WRITES_PER_MINUTE` giới hạn số lần kiểm tra mỗi phút theo địa chỉ; `FEEDBACK_URL` là link form góp ý, đặt thì trang kết quả và chân trang có nút Góp ý dẫn qua `/gop-y`). Docker: `docker compose up --build` sau khi điền `.env`. Deploy: hai project Vercel (Root Directory `Backend` và `Frontend`, cấu hình ở `Backend/vercel.json`, `Frontend/vercel.json`) cùng Postgres của Neon; các bước ở `docs/DEPLOY.md`, chỉ Việt tạo tài khoản và bấm deploy. Không ghi địa chỉ deploy cố định vào repo. Phụ thuộc của API: sửa `Backend/requirements.in` rồi `uv pip compile Backend/requirements.in -o Backend/requirements.txt --python-version 3.12 --universal` (`requirements-dev.txt` dùng cùng cờ). Test Postgres (`tests/test_postgres.py`) chỉ chạy khi có `TEST_DATABASE_URL`; CI đặt biến này.

## Git
- Nhánh `feature/`, `fix/`, `refactor/`, `chore/` + tên ngắn.
- Vào `main` qua PR khi CI xanh. Không force-push, không viết lại lịch sử đã push.

## Ranh giới
Không bao giờ:
- Đọc hoặc commit `.env`, secret, file DB, `chroma_db/`.
- Dùng dữ liệu cá nhân thật (CCCD, SĐT, số tài khoản) kể cả trong test.
- Ghi định danh tài khoản cloud (service ID, email tài khoản, IP) vào repo.
- Bịa ngưỡng, điều khoản, số hiệu văn bản. Không có nguồn trong `Backend/forensics/rag/legal_data/` thì ghi `TODO(legal-review)`.
