# Bảo mật

TrustAgent đang ở giai đoạn thử nghiệm: dùng riêng cho một vài doanh nghiệp, hoặc mở bản dùng thử công khai không cần tài khoản trên Vercel. Tài liệu này ghi những gì hệ thống đã chặn, những gì chưa chặn, và cách giữ bí mật khi chạy hoặc đóng góp.

## Báo lỗ hổng

Đừng mở issue công khai. Hãy gửi báo cáo riêng qua mục Security, nút "Report a vulnerability" của repo trên GitHub, kèm các bước tái hiện. Tác giả: Đoàn Hoàng Việt.

## Hệ thống đã làm gì

### Xác thực và tách dữ liệu theo khách hàng

- Mỗi khách hàng (tenant) có một hoặc nhiều API key, khai trong `TRUSTAGENT_API_KEYS` dạng `tenant:key`. Key được so bằng `hmac.compare_digest`.
- Khi `APP_ENV=production`, ứng dụng không khởi động nếu chưa có key. Ở máy cá nhân, muốn chạy không key phải bật rõ `ALLOW_INSECURE_DEV=true`, và cờ này bị từ chối trong production.
- Ở production, mọi route đều cần key, trừ `/health`; `/docs` và `/openapi.json` trả 404. Khi `APP_ENV=development`, hai trang tài liệu này mở không cần key.
- Một địa chỉ gửi key sai quá `FAILED_KEY_LIMIT_PER_MINUTE` lần (mặc định 10) trong một phút thì bị trả 429 kèm `Retry-After` đến hết phút, kể cả khi lần sau gửi key đúng. Địa chỉ là địa chỉ kết nối, hoặc mục thứ `TRUSTED_PROXY_HOPS` tính từ phải trong `X-Forwarded-For` khi biến này lớn hơn 0 (Vercel ghi đè header này bằng đúng địa chỉ người gọi, nên trên Vercel đặt 1). Đặt số này lớn hơn số proxy thật thì client tự ghi địa chỉ giả để né khóa. Nhiều người dùng chung một NAT bị khóa cùng nhau. Key vẫn phải dài và ngẫu nhiên (lệnh tạo key ở cuối tài liệu cho 43 ký tự).
- Bảng dữ kiện của bước 1 (`POST /api/v1/facts/extract`) được lưu kèm tenant, chỉ gồm văn bản đã ẩn thông tin, hết hạn sau `EXTRACTION_TTL_MINUTES` (mặc định 30 phút) và chỉ xác nhận được một lần. `extraction_id` của tenant khác, đã hết hạn hay không tồn tại đều nhận 404; bảng đã dùng nhận 409. Bảng hết hạn bị xóa khi lưu bảng mới.
- Mỗi bản ghi audit lưu tenant. Truy vấn danh sách và truy vấn theo id đều lọc theo tenant của key, nên tenant này đọc id của tenant khác sẽ nhận 404.

### Dữ liệu người dùng nhập

- Trước khi lưu, ghi log hay gửi cho mô hình ngôn ngữ, đoạn mô tả đi qua `redact_pii()`. Hàm này thay email, số tài khoản ngân hàng (từ 8 chữ số, đứng sau "STK", "TK" hoặc "tài khoản", có thể cách vài chữ như "tài khoản số", "STK là"), số thẻ thanh toán 13 đến 19 chữ số, số CMND (sau chữ "CMND"), số hộ chiếu (sau chữ "hộ chiếu"), số CCCD 12 chữ số, số điện thoại di động và cố định ở các cách viết thường gặp bằng `[EMAIL]`, `[ACCOUNT]`, `[CARD]`, `[ID]`, `[PHONE]`. Tên người đứng sau "Ông", "Bà", "Anh", "Chị", "Khách hàng", "Họ (và) tên" (một đến bốn chữ viết hoa chữ đầu hoặc viết hoa toàn bộ, trên cùng dòng) thành `[NAME]`; chữ viết tắt chức danh ngay sau nhãn như "VIP", "IT", "HR" được giữ, tên đứng sau nó vẫn bị che. Tên nước và "Bà Rịa" được giữ vì quy tắc chuyển dữ liệu ra nước ngoài cần đọc chúng. Tên không có nhãn đứng trước thì không được che. Mọi dãy còn lại từ 9 chữ số trở lên (mã số thuế cá nhân, số tài khoản viết không kèm từ khóa) cũng thành `[ID]`, trừ số viết theo kiểu hàng nghìn như `1.000.000.000`. Trước khi thay, hàm che tạm mọi số tiền và số lượng người mà quy tắc đọc (`200.000.000,00 đồng`, `30 tr`, `150.000 khách hàng`), nên việc ẩn thông tin không làm đổi các con số đó và cũng không để một số định danh mượn chữ số của chúng. Số có chữ 0 đứng đầu như `0912345678 đồng` không được coi là số tiền. Chữ số toàn chiều rộng (`０９１２…`) chưa được nhận ra.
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

- Trình duyệt không giữ API key. Trình duyệt gọi `/api/v1/...` của chính máy chủ Next.js; route handler phía server thêm key từ `BACKEND_API_KEY` rồi chuyển tiếp. Route này chỉ cho qua năm đường dẫn mà giao diện dùng: đọc dữ kiện (`facts/extract`), xác nhận dữ kiện (`facts/verify`), danh sách quy định (`rules`), đọc các bản ghi audit theo mã (`forensics/audit?ids=...`, tối đa 100 mã) và xem một bản ghi. Danh sách audit không có `ids` bị trả 404, nên người dùng giao diện chỉ xem được những lần kiểm tra trình duyệt của họ đã lưu mã; mọi tham số truy vấn khác bị bỏ hoặc bị từ chối. Mỗi địa chỉ chỉ gửi được 20 lần kiểm tra mỗi phút qua route này (`UI_WRITES_PER_MINUTE`, địa chỉ lấy từ mục cuối của `X-Forwarded-For`), vượt thì nhận 429.
- Mọi trang và route `/api/v1/...` của giao diện nằm sau basic auth (`BASIC_AUTH_USER`, `BASIC_AUTH_PASSWORD`). Không cần đăng nhập: `/healthz` (cho nền tảng hosting kiểm tra), `/favicon.ico`, `/_next/image` và file JS, CSS tĩnh trong `/_next/static/`. Các file tĩnh không chứa key, và `scripts/verify.py` kiểm tra điều đó; `/_next/image` vẫn phải qua basic auth khi tải ảnh từ trang của TrustAgent. Khi chạy `next start` mà thiếu hai biến này, trang trả 503 thay vì mở cửa. Đặt `PUBLIC_TRIAL=true` thì bỏ basic auth để mở bản dùng thử công khai; key API vẫn chỉ ở máy chủ, và giới hạn theo địa chỉ ở trên vẫn áp dụng.
- Trình duyệt tự gửi thông tin basic auth kể cả khi một trang web khác gửi form tới TrustAgent. Vì vậy route chuyển tiếp chỉ nhận request ghi có `Content-Type: application/json`, và từ chối request có `Sec-Fetch-Site` khác `same-origin` hoặc có `Origin` của tên miền khác. Phép so `Origin` dùng header `Host`, nên nếu đặt reverse proxy phía trước thì proxy phải giữ nguyên `Host`. Thân request quá 32 KB bị trả 413 ngay khi đọc tới giới hạn.
- Không trang nào được lưu ở cache dùng chung: trang web và mọi phản hồi API đều có `Cache-Control: no-store`.
- `scripts/verify.py` build giao diện với key giả rồi tìm key đó trong mọi file trình duyệt tải về; tìm thấy là bước kiểm tra thất bại. Sau đó nó chạy giao diện thật trước một API thật (chế độ production) và thử basic auth, các trường hợp chặn ở trên, route ngoài danh sách, rồi đi hết hai bước qua route chuyển tiếp: đọc dữ kiện, sửa dòng đọc sai, xác nhận, gửi lại bảng đã dùng (409) và đọc bản ghi trong nhật ký.

### Header, CORS, triển khai

- API và giao diện đều gửi `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`. API gửi thêm `Content-Security-Policy: default-src 'none'` (trừ trang tài liệu ở môi trường phát triển). Giao diện chưa có Content-Security-Policy.
- CORS tắt nếu `CORS_ORIGINS` để trống. Giao diện đi kèm gọi API từ phía server nên không cần CORS.
- Docker: container chạy bằng user không phải root, mật khẩu Postgres lấy từ `.env`, cổng 5432 không mở ra ngoài, các cổng còn lại chỉ gắn vào 127.0.0.1.

## Threat model cho pilot và bản dùng thử

Pilot dành cho vài doanh nghiệp nhỏ, mỗi nơi vài người dùng, dữ liệu là mô tả nghiệp vụ ngắn có thể chứa thông tin nhạy cảm. Bản dùng thử công khai (`PUBLIC_TRIAL=true`) mở giao diện cho bất kỳ ai, và mọi người dùng giao diện đi qua cùng một key.

Mô hình này chặn được:

- người ngoài gọi API không có key;
- khách hàng này đọc audit của khách hàng khác qua API;
- API key lọt vào trình duyệt hoặc mã nguồn trang web;
- thông tin định danh phổ biến (email, số điện thoại, CCCD, CMND, số tài khoản) bị lưu nguyên văn hoặc gửi nguyên văn cho Gemini;
- request quá lớn, gọi dồn dập từ một key, hoặc một lần kiểm tra chạy mãi;
- trang web lạ lợi dụng phiên basic auth của người dùng để ghi vào audit;
- dò key bằng cách thử liên tục từ một địa chỉ;
- một kết luận tuân thủ dựa trên dữ kiện chưa ai xác nhận: kiểm tra một bước không bao giờ trả `compliant`, và bước xác nhận coi dữ kiện không gửi là chưa rõ chứ không lấy giá trị máy đọc;
- lộ chi tiết nội bộ qua thông báo lỗi hay trang tài liệu API.

Mô hình này chưa chặn được, và người dùng pilot cần biết trước:

- **Không có SSO hay phân quyền.** Ai giữ key của một tenant thì đọc được toàn bộ audit của tenant đó. Basic auth của giao diện là một tài khoản dùng chung, và mọi người qua được basic auth đều dùng chung key của giao diện.
- **Không mã hóa dữ liệu lưu trữ.** SQLite hoặc Postgres lưu văn bản đã ẩn thông tin định danh, nhưng không mã hóa. Ai đọc được file cơ sở dữ liệu thì đọc được nội dung.
- **Ẩn thông tin chỉ dựa vào mẫu regex.** Tên người không có nhãn đứng trước, địa chỉ, tên công ty và số định danh viết theo kiểu lạ vẫn có thể lọt qua.
- **Gemini là bên thứ ba.** Khi đặt `GEMINI_API_KEY` và bật `TRUSTAGENT_LLM_EXTRACTION=true`, văn bản đã ẩn thông tin được gửi tới Google. Mặc định cờ này tắt.
- **Gemini chỉ đề xuất dữ kiện.** Dữ kiện Gemini trả về chỉ điền vào chỗ bộ trích từ khóa để trống. Hai bên nói khác nhau thì dữ kiện đó bị bỏ và hệ thống hỏi lại người dùng. Một vi phạm mà riêng dữ kiện từ khóa đã chứng minh thì luôn được giữ, và một văn bản chỉ được kết luận tuân thủ khi riêng dữ kiện từ khóa cũng dẫn tới kết luận đó, nên câu lệnh chèn vào mô tả không thể biến vi phạm thành tuân thủ hay cần xem xét. Nó vẫn có thể khiến kết quả thành cần xem xét hoặc nêu một vi phạm, và chi tiết vi phạm luôn hiện ra để người dùng kiểm tra. Chốt chặn so với dữ kiện từ khóa chỉ áp dụng cho kiểm tra một bước. Ở luồng hai bước, một giá trị Gemini đề xuất (dòng ghi "Nguồn: mô hình ngôn ngữ") mà người dùng bấm giữ được tính là dữ kiện đã xác nhận và có thể dẫn tới tuân thủ: khi đó người xác nhận là chốt chặn.
- **Rate limit và khóa key sai nằm trong bộ nhớ của từng tiến trình.** Chạy N worker thì giới hạn thực tế là N lần con số cấu hình, và bộ đếm về 0 khi khởi động lại. Trên Vercel mỗi instance function đếm riêng và Vercel tự bật thêm instance khi đông người, nên giới hạn theo địa chỉ của giao diện chỉ giữ được nhờ luật rate limit trong firewall của Vercel (`docs/DEPLOY.md`). Khóa theo địa chỉ nên những người dùng chung một NAT bị khóa cùng nhau khi một người gửi sai key nhiều lần.
- **Người xác nhận có thể không đọc.** Bảng dữ kiện hiện đoạn chữ của từng giá trị, nhưng người bấm xác nhận mọi dòng mà không đọc sẽ nhận kết luận của máy, và bản ghi vẫn ghi là đã xác nhận.
- **Hết thời gian không dừng hẳn công việc.** Khi một lần kiểm tra quá 30 giây, người dùng nhận 504 ngay và không có bản ghi audit, nhưng luồng gọi Gemini hoặc Z3 vẫn chạy nốt cho tới khi xong hoặc chạm giới hạn riêng của nó. Các lần giải Z3 xếp hàng chờ nhau trong một tiến trình.
- **Bản dùng thử dùng chung một tenant.** Ai có mã của một bản ghi đều mở được bản ghi đó qua giao diện, kể cả khi mã do người khác gửi cho. Mã là UUID ngẫu nhiên nên không đoán được, nhưng gửi mã cho ai là cho người đó đọc.
- **Nhật ký của bản dùng thử nằm trên gói miễn phí của Neon.** Repo không có bước sao lưu. Hết hạn mức tháng thì Neon tạm dừng cơ sở dữ liệu tới kỳ sau, và trong lúc đó API trả lỗi cho mọi lần kiểm tra. Đây không phải nơi lưu trữ lâu dài.
- **Tách tenant ở tầng ứng dụng.** Mọi tenant dùng chung một cơ sở dữ liệu; một lỗi trong mã truy vấn có thể làm lộ dữ liệu chéo. `tests/test_security.py` kiểm tra điều này cho các route đọc audit.
- **Không ghi lại ai đã đọc audit.** Đổi key phải sửa biến môi trường rồi khởi động lại.

Kết quả của TrustAgent là thông tin hỗ trợ quyết định cho kế toán hoặc luật sư, không phải ý kiến pháp lý.

## Giữ bí mật khi chạy và đóng góp

- `.env` và `Frontend/.env.local` không bao giờ được commit. Biến mới phải được thêm vào `.env.example` hoặc `Frontend/.env.local.example`, để trống giá trị; test `tests/test_structure.py` báo lỗi nếu thiếu.
- Tạo key hoặc mật khẩu bằng `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
- Trên Vercel, đặt các biến bí mật trong Settings, Environment Variables của từng project. Repo không chứa giá trị nào, kể cả địa chỉ của hai project.
- Không commit file cơ sở dữ liệu, thư mục `chroma_db/` hay dữ liệu thật của khách hàng. `scripts/verify.py` quét các file được theo dõi để tìm key, khóa riêng và dấu xung đột merge.
- GitHub Actions chạy cùng bước quét đó và gitleaks (quét các commit của mỗi pull request và mỗi lần push lên main); một trong hai thấy secret là CI đỏ. `pip-audit` và `npm audit` chỉ báo, không chặn merge.
