# Bảo mật

TrustAgent đang ở giai đoạn thử nghiệm với một vài doanh nghiệp nhỏ. Tài liệu này ghi những gì hệ thống đã chặn, những gì chưa chặn, và cách giữ bí mật khi chạy hoặc đóng góp.

## Báo lỗ hổng

Đừng mở issue công khai. Hãy gửi báo cáo riêng qua mục Security, nút "Report a vulnerability" của repo trên GitHub, kèm các bước tái hiện. Tác giả: Đoàn Hoàng Việt.

## Hệ thống đã làm gì

### Xác thực và tách dữ liệu theo khách hàng

- Mỗi khách hàng (tenant) có một hoặc nhiều API key, khai trong `TRUSTAGENT_API_KEYS` dạng `tenant:key`. Key được so bằng `hmac.compare_digest`.
- Khi `APP_ENV=production`, ứng dụng không khởi động nếu chưa có key. Ở máy cá nhân, muốn chạy không key phải bật rõ `ALLOW_INSECURE_DEV=true`, và cờ này bị từ chối trong production.
- Ở production, mọi route đều cần key, trừ `/health`; `/docs` và `/openapi.json` trả 404. Khi `APP_ENV=development`, hai trang tài liệu này mở không cần key.
- Key sai không bị giới hạn số lần thử, nên key phải dài và ngẫu nhiên (lệnh tạo key ở cuối tài liệu cho 43 ký tự).
- Mỗi bản ghi audit lưu tenant. Truy vấn danh sách và truy vấn theo id đều lọc theo tenant của key, nên tenant này đọc id của tenant khác sẽ nhận 404.

### Dữ liệu người dùng nhập

- Trước khi lưu, ghi log hay gửi cho mô hình ngôn ngữ, đoạn mô tả đi qua `redact_pii()`. Hàm này thay email, số tài khoản ngân hàng (từ 8 chữ số, đứng sau "STK", "TK" hoặc "tài khoản", có thể cách vài chữ như "tài khoản số", "STK là"), số thẻ thanh toán 13 đến 19 chữ số, số CMND (sau chữ "CMND"), số hộ chiếu (sau chữ "hộ chiếu"), số CCCD 12 chữ số, số điện thoại di động và cố định ở các cách viết thường gặp bằng `[EMAIL]`, `[ACCOUNT]`, `[CARD]`, `[ID]`, `[PHONE]`. Mọi dãy còn lại từ 9 chữ số trở lên (mã số thuế cá nhân, số tài khoản viết không kèm từ khóa) cũng thành `[ID]`, trừ số viết theo kiểu hàng nghìn như `1.000.000.000`. Trước khi thay, hàm che tạm mọi số tiền và số lượng người mà quy tắc đọc (`200.000.000,00 đồng`, `30 tr`, `150.000 khách hàng`), nên việc ẩn thông tin không làm đổi các con số đó và cũng không để một số định danh mượn chữ số của chúng. Số có chữ 0 đứng đầu như `0912345678 đồng` không được coi là số tiền. Chữ số toàn chiều rộng (`０９１２…`) chưa được nhận ra.
- Log mức INFO không chứa nội dung người dùng nhập.
- Lỗi không lường trước trả về 500 với một câu chung và `request_id`. Traceback chỉ nằm trong log máy chủ ở mức ERROR, và thông điệp lỗi trong đó có thể chứa một phần văn bản đã ẩn thông tin.

### Giới hạn

| Giới hạn | Mặc định | Biến môi trường |
| --- | --- | --- |
| Kích thước request | 64 KB | `MAX_REQUEST_BYTES` |
| File tải lên (luồng cũ) | 1 MB | `UPLOAD_MAX_BYTES` |
| Số request mỗi tenant | 60 mỗi phút | `RATE_LIMIT_PER_MINUTE` |
| Thời gian một lần kiểm tra | 30 giây | `REQUEST_TIMEOUT_S` |
| Gọi Gemini | 20 giây | `LLM_TIMEOUT_S` |
| Bộ giải Z3, cho cả một lần đánh giá | 5 giây | `Z3_TIMEOUT_MS` |

Vượt giới hạn thì nhận 413, 429 (kèm `Retry-After`) hoặc 504. Việc gọi Z3, gọi Gemini và đọc hóa đơn XML ở luồng cũ đều chạy trong luồng riêng dưới thời hạn `REQUEST_TIMEOUT_S`, nên một lần kiểm tra chậm không chặn các request khác. Z3 không an toàn khi nhiều luồng dùng cùng lúc, vì vậy mỗi tiến trình chỉ chạy một lần giải Z3 tại một thời điểm.

Luồng tải chứng từ cũ chỉ bật khi `ENABLE_LEGACY_DOCUMENT_FLOW=true`. Nó chỉ nhận file `.xml` có MIME `application/xml` hoặc `text/xml`, lưu dưới tên do máy chủ sinh trong thư mục tạm và xóa thư mục đó sau khi xử lý xong. Tên file người dùng gửi không bao giờ thành đường dẫn lưu.

### Giao diện web

- Trình duyệt không giữ API key. Trình duyệt gọi `/api/v1/...` của chính máy chủ Next.js; route handler phía server thêm key từ `BACKEND_API_KEY` rồi chuyển tiếp. Route này chỉ cho qua ba đường dẫn mà giao diện dùng: tạo một lần kiểm tra, xem danh sách audit, xem một bản ghi.
- Mọi trang và route `/api/v1/...` của giao diện nằm sau basic auth (`BASIC_AUTH_USER`, `BASIC_AUTH_PASSWORD`). Không cần đăng nhập: `/healthz` (cho nền tảng hosting kiểm tra), `/favicon.ico`, `/_next/image` và file JS, CSS tĩnh trong `/_next/static/`. Các file tĩnh không chứa key, và `scripts/verify.py` kiểm tra điều đó; `/_next/image` vẫn phải qua basic auth khi tải ảnh từ trang của TrustAgent. Khi chạy `next start` mà thiếu hai biến này, trang trả 503 thay vì mở cửa.
- Trình duyệt tự gửi thông tin basic auth kể cả khi một trang web khác gửi form tới TrustAgent. Vì vậy route chuyển tiếp chỉ nhận request ghi có `Content-Type: application/json`, và từ chối request có `Sec-Fetch-Site` khác `same-origin` hoặc có `Origin` của tên miền khác. Phép so `Origin` dùng header `Host`, nên nếu đặt reverse proxy phía trước thì proxy phải giữ nguyên `Host`. Thân request quá 32 KB bị trả 413 ngay khi đọc tới giới hạn.
- Không trang nào được lưu ở cache dùng chung: trang web và mọi phản hồi API đều có `Cache-Control: no-store`.
- `scripts/verify.py` build giao diện với key giả rồi tìm key đó trong mọi file trình duyệt tải về; tìm thấy là bước kiểm tra thất bại. Sau đó nó chạy giao diện thật và thử basic auth, các trường hợp chặn ở trên và route ngoài danh sách.

### Header, CORS, triển khai

- API và giao diện đều gửi `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`. API gửi thêm `Content-Security-Policy: default-src 'none'` (trừ trang tài liệu ở môi trường phát triển). Giao diện chưa có Content-Security-Policy.
- CORS tắt nếu `CORS_ORIGINS` để trống. Giao diện đi kèm gọi API từ phía server nên không cần CORS.
- Docker: container chạy bằng user không phải root, mật khẩu Postgres lấy từ `.env`, cổng 5432 không mở ra ngoài, các cổng còn lại chỉ gắn vào 127.0.0.1.

## Threat model cho pilot

Pilot dành cho vài doanh nghiệp nhỏ, mỗi nơi vài người dùng, dữ liệu là mô tả nghiệp vụ ngắn có thể chứa thông tin nhạy cảm.

Mô hình này chặn được:

- người ngoài gọi API không có key;
- khách hàng này đọc audit của khách hàng khác qua API;
- API key lọt vào trình duyệt hoặc mã nguồn trang web;
- thông tin định danh phổ biến (email, số điện thoại, CCCD, CMND, số tài khoản) bị lưu nguyên văn hoặc gửi nguyên văn cho Gemini;
- request quá lớn, gọi dồn dập từ một key, hoặc một lần kiểm tra chạy mãi;
- trang web lạ lợi dụng phiên basic auth của người dùng để ghi vào audit;
- lộ chi tiết nội bộ qua thông báo lỗi hay trang tài liệu API.

Mô hình này chưa chặn được, và người dùng pilot cần biết trước:

- **Không có SSO hay phân quyền.** Ai giữ key của một tenant thì đọc được toàn bộ audit của tenant đó. Basic auth của giao diện là một tài khoản dùng chung, và mọi người qua được basic auth đều dùng chung key của giao diện.
- **Không mã hóa dữ liệu lưu trữ.** SQLite hoặc Postgres lưu văn bản đã ẩn thông tin định danh, nhưng không mã hóa. Ai đọc được file cơ sở dữ liệu thì đọc được nội dung.
- **Ẩn thông tin chỉ dựa vào mẫu regex.** Tên người, địa chỉ, tên công ty và số định danh viết theo kiểu lạ vẫn có thể lọt qua.
- **Gemini là bên thứ ba.** Khi đặt `GEMINI_API_KEY` và bật `TRUSTAGENT_LLM_EXTRACTION=true`, văn bản đã ẩn thông tin được gửi tới Google. Mặc định cờ này tắt.
- **Gemini chỉ đề xuất dữ kiện.** Dữ kiện Gemini trả về chỉ điền vào chỗ bộ trích từ khóa để trống. Hai bên nói khác nhau thì dữ kiện đó bị bỏ và hệ thống hỏi lại người dùng. Một vi phạm mà riêng dữ kiện từ khóa đã chứng minh thì luôn được giữ, và một văn bản chỉ được kết luận tuân thủ khi riêng dữ kiện từ khóa cũng dẫn tới kết luận đó, nên câu lệnh chèn vào mô tả không thể biến vi phạm thành tuân thủ hay cần xem xét. Nó vẫn có thể khiến kết quả thành cần xem xét hoặc nêu một vi phạm, và chi tiết vi phạm luôn hiện ra để người dùng kiểm tra.
- **Rate limit nằm trong bộ nhớ của từng tiến trình.** Chạy N worker thì giới hạn thực tế là N lần con số cấu hình, và bộ đếm về 0 khi khởi động lại.
- **Hết thời gian không dừng hẳn công việc.** Khi một lần kiểm tra quá 30 giây, người dùng nhận 504 ngay và không có bản ghi audit, nhưng luồng gọi Gemini hoặc Z3 vẫn chạy nốt cho tới khi xong hoặc chạm giới hạn riêng của nó. Các lần giải Z3 xếp hàng chờ nhau trong một tiến trình.
- **SQLite trên gói free của Render mất dữ liệu** mỗi lần deploy lại hoặc khởi động lại. Audit trên bản demo không phải nơi lưu trữ lâu dài.
- **Tách tenant ở tầng ứng dụng.** Mọi tenant dùng chung một cơ sở dữ liệu; một lỗi trong mã truy vấn có thể làm lộ dữ liệu chéo. `tests/test_security.py` kiểm tra điều này cho các route đọc audit.
- **Không ghi lại ai đã đọc audit.** Đổi key phải sửa biến môi trường rồi khởi động lại.

Kết quả của TrustAgent là thông tin hỗ trợ quyết định cho kế toán hoặc luật sư, không phải ý kiến pháp lý.

## Giữ bí mật khi chạy và đóng góp

- `.env` và `Frontend/.env.local` không bao giờ được commit. Biến mới phải được thêm vào `.env.example` hoặc `Frontend/.env.local.example`, để trống giá trị; test `tests/test_structure.py` báo lỗi nếu thiếu.
- Tạo key hoặc mật khẩu bằng `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
- Trên Render, đặt các biến bí mật trong dashboard. `render.yaml` chỉ khai tên của chúng.
- Không commit file cơ sở dữ liệu, thư mục `chroma_db/` hay dữ liệu thật của khách hàng. `scripts/verify.py` quét các file được theo dõi để tìm key, khóa riêng và dấu xung đột merge.
- GitHub Actions chạy cùng bước quét đó và gitleaks (quét các commit của mỗi pull request và mỗi lần push lên main); một trong hai thấy secret là CI đỏ. `pip-audit` và `npm audit` chỉ báo, không chặn merge.
