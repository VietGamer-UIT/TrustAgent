# TrustAgent

TrustAgent giúp doanh nghiệp nhỏ kiểm tra nhanh một hoạt động có vi phạm quy định nào đã được mã hóa hay không. Bạn mô tả hoạt động bằng vài câu tiếng Việt, ví dụ một điều khoản phạt trong hợp đồng, một đợt chào bán trái phiếu hay một sự cố lộ dữ liệu khách hàng. Máy đọc các dữ kiện trong mô tả và chỉ ra đoạn chữ của từng dữ kiện, bạn xác nhận hoặc sửa, rồi bộ giải logic Z3 kết luận trên dữ kiện đã xác nhận. Kết luận là một trong bốn loại: vi phạm, tuân thủ, cần xem xét thêm hoặc ngoài phạm vi. Mỗi vi phạm kèm nguyên văn câu trong văn bản pháp luật làm căn cứ. Khi thiếu thông tin, hệ thống không đoán mà hỏi lại bạn.

![Bước xác nhận: mô tả với những chữ máy dựa vào được tô vàng, bên cạnh mỗi dữ kiện một câu hỏi; máy đoán "Có" cho câu "Đã áp dụng biện pháp bảo mật chưa?" từ đoạn "mã hóa đã bị xóa từ tháng trước", và mọi dự đoán chờ người dùng giữ hoặc sửa](docs/screenshots/04-erased-before-desktop.png)

Dùng thử: https://trustagent-vn.vercel.app

Lần đầu dùng, bấm một ví dụ có sẵn dưới ô mô tả (phạt hợp đồng là ví dụ ngắn nhất), trả lời các câu hỏi ở bước rà dữ kiện rồi xem kết luận. Một lần kiểm tra mất khoảng hai phút. Sau đó bạn có thể thử với một tình huống của chính mình, nhưng đừng dán thông tin thật của công ty hay khách hàng: trang dùng thử không cần đăng nhập, và mô tả (sau khi đã che email, số điện thoại, CCCD, số tài khoản) được lưu vào nhật ký. Nút Góp ý ở trang kết quả mở một form ngắn để báo chỗ đọc sai hoặc khó hiểu.

Tác giả: Đoàn Hoàng Việt. English: [README.md](README.md).

## Kiểm tra được gì

TrustAgent có 16 quy tắc thuộc sáu lĩnh vực:

| Lĩnh vực | Văn bản | Nội dung kiểm tra |
| --- | --- | --- |
| Bảo vệ dữ liệu cá nhân | Nghị định 356/2025/NĐ-CP | phân quyền và biện pháp bảo mật khi xử lý dữ liệu nhạy cảm; nộp hồ sơ trong 60 ngày sau khi chuyển dữ liệu ra nước ngoài; đánh giá an ninh quốc gia khi vượt ngưỡng của Mẫu số 09; báo chủ thể dữ liệu trong 72 giờ và lưu hồ sơ 5 năm khi lộ dữ liệu vị trí hoặc sinh trắc học |
| Dữ liệu quan trọng, dữ liệu cốt lõi | Nghị định 165/2025/NĐ-CP | đánh giá tác động trước khi chuyển ra nước ngoài; có kết quả đánh giá đạt trước khi chuyển dữ liệu cốt lõi |
| Trái phiếu doanh nghiệp riêng lẻ | Nghị định 200/2026/NĐ-CP | báo cáo tài chính năm trước đã kiểm toán; đúng đối tượng nhà đầu tư với trái phiếu thường và trái phiếu chuyển đổi; công bố kết quả chào bán trong 10 ngày |
| Quản lý thuế | Nghị định 252/2026/NĐ-CP | nộp thuế sau hạn thì phát sinh tiền chậm nộp |
| Đăng ký thuế | Thông tư 90/2026/TT-BTC, Nghị định 252/2026/NĐ-CP | nhà cung cấp nước ngoài phải đăng ký thuế, trừ khi toàn bộ doanh thu đã được khấu trừ, nộp thay; thời hạn 10 ngày làm việc khi đăng ký lần đầu trực tiếp với cơ quan thuế |
| Phạt vi phạm hợp đồng | Điều 301 Luật Thương mại 2005 | mức phạt không quá 8% giá trị phần nghĩa vụ bị vi phạm |

Một mô tả có thể chạm nhiều lĩnh vực cùng lúc, chẳng hạn hợp đồng xử lý dữ liệu vân tay có kèm điều khoản phạt. Khi đó TrustAgent kiểm tra từng lĩnh vực và lấy kết luận nặng nhất làm kết luận chung.

## Cách TrustAgent ra kết luận

Trước tiên hệ thống xóa các thông tin định danh như email, số điện thoại, CCCD, số tài khoản, và tên người đứng sau "Ông", "Bà", "Anh", "Chị", "Khách hàng", "Họ tên" khỏi mô tả. Sau đó bộ đọc từ khóa nhận ra lĩnh vực và lấy ra các dữ kiện: số tiền, số ngày, có hay chưa có một biện pháp nào đó. Mỗi dữ kiện hiện bên cạnh đoạn chữ nó được đọc ra. Bạn trả lời các câu hỏi mà kết luận còn phụ thuộc, sửa dòng đọc sai, rồi Z3 đối chiếu dữ kiện đã xác nhận với từng quy tắc. Nếu dữ kiện chứng minh được vi phạm thì kết luận vi phạm; nếu chưa đủ để chứng minh điều gì thì kết luận cần xem xét thêm và hỏi lại phần còn thiếu.

Vì sao cần người xác nhận: bộ đọc từ khóa thấy chữ "mã hóa" trong câu "mã hóa đã bị xóa từ tháng trước" và hiểu là đã mã hóa. Nếu để máy tự kết luận, hệ thống có mã hóa đã bị gỡ vẫn được coi là tuân thủ. Trong bảng dữ kiện, dòng này hiện đúng đoạn chữ đó, bạn đổi thành "Không", và Z3 báo vi phạm.

Có thể bật Gemini để đọc những câu viết lạ. Gemini chỉ được điền những dữ kiện bộ đọc từ khóa để trống, và phải trích đúng nguyên văn đoạn chữ làm căn cứ; trích không khớp thì dữ kiện bị đánh dấu không chắc. Mặc định Gemini tắt.

## Dùng thử

Cần Python 3.12; giao diện web cần Node 20.9 trở lên.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r Backend/requirements.txt -r requirements-dev.txt
copy .env.example .env
```

Tạo một khóa API bằng `python -c "import secrets; print(secrets.token_urlsafe(32))"`, rồi ghi vào `.env` dạng `TRUSTAGENT_API_KEYS=congty:<khóa>`. Chạy backend:

```powershell
cd Backend; ..\.venv\Scripts\python -m uvicorn main:app --port 8000
```

Gửi một mô tả kèm khóa trong header `X-API-Key`. Trên Windows nên ghi nội dung JSON vào file UTF-8 để dấu tiếng Việt không bị lỗi:

```powershell
'{"description": "Hợp đồng cung cấp dịch vụ phần mềm trị giá 500 triệu VNĐ. Điều khoản phạt vi phạm được ghi là 60 triệu VNĐ."}' | Out-File -Encoding utf8 body.json
curl.exe -s http://127.0.0.1:8000/api/v1/audit -H "X-API-Key: <khóa>" -H "Content-Type: application/json" --data-binary "@body.json"
```

Kết quả cho ví dụ này là vi phạm theo Điều 301 Luật Thương mại 2005: mức phạt 60 triệu đồng vượt 8% của 500 triệu đồng.

Đây là kiểm tra một bước: chưa ai xem lại các dữ kiện bộ đọc lấy ra, nên kết quả không bao giờ là tuân thủ. Mô tả không thấy vi phạm sẽ nhận `needs_confirmation` (chưa thấy vi phạm, cần xác nhận dữ kiện), kèm `facts_confirmed: false` và bảng dữ kiện trong `scenarios`: giá trị, trạng thái, nguồn và đoạn chữ mà mỗi giá trị được đọc ra.

Muốn có kết luận tuân thủ thì gọi hai bước. `POST /api/v1/facts/extract` trả văn bản đã che, bảng dữ kiện và một `extraction_id`. Người dùng rà bảng, sửa dòng đọc sai, rồi gửi mọi dữ kiện quy tắc cần tới `POST /api/v1/facts/verify` (chưa rõ thì gửi `null`). Z3 kết luận trên các giá trị đó, và kết quả liệt kê những dòng người dùng đã đổi. Máy chủ giữ bảng dữ kiện, không giữ văn bản gốc, trong 30 phút (`EXTRACTION_TTL_MINUTES`); mỗi `extraction_id` chỉ xác nhận được một lần.

Giao diện web có trang kiểm tra ba bước (mô tả, rà dữ kiện, kết luận) và trang nhật ký, nơi mỗi bản ghi cho biết dữ kiện đã được xác nhận chưa và người dùng đã sửa những dòng nào:

```powershell
cd Frontend; npm ci; $env:BACKEND_URL="http://127.0.0.1:8000"; $env:BACKEND_API_KEY="<khóa>"; npm run dev
```

Mở http://localhost:3000. Khóa API chỉ nằm ở máy chủ Next.js, trình duyệt không nhận được. Giao diện có ba trang: kiểm tra, nhật ký các lần kiểm tra trên trình duyệt này, và các quy định đang kiểm. Thiết kế ghi trong [DESIGN.md](DESIGN.md). Lệnh `python scripts/screenshots.py --channel msedge` dựng lại giao diện, chạy với một API mới và lưu ảnh các trạng thái chính ở khổ 1440 px và 375 px vào `docs/screenshots/`.

Muốn chạy cả hệ thống bằng Docker, điền `POSTGRES_PASSWORD`, `TRUSTAGENT_API_KEYS`, `FRONTEND_API_KEY` (một trong các khóa ở trên), `BASIC_AUTH_USER` và `BASIC_AUTH_PASSWORD` vào `.env`, rồi chạy `docker compose up --build`. Giao diện ở cổng 3000, có mật khẩu.

Danh sách đầy đủ các API nằm ở [docs/API.md](docs/API.md).

## Đưa lên mạng

Cả hai phần chạy trên gói Hobby miễn phí của Vercel, thành hai project lấy từ cùng repo này: project có Root Directory `Backend` cho API và project có Root Directory `Frontend` cho giao diện. Function của Vercel không giữ file giữa các request, nên nhật ký nằm trong một cơ sở dữ liệu Postgres miễn phí của Neon; trên Vercel, API không chịu khởi động với SQLite. Các bước làm, biến môi trường của từng project và chuyện gì xảy ra khi hết hạn mức miễn phí nằm ở [docs/DEPLOY.md](docs/DEPLOY.md).

`scripts/load_test.py` cho nhiều người chạy kiểm tra hai bước cùng lúc (tải danh sách quy định, đọc dữ kiện, xác nhận, mở bản ghi) rồi in thời gian phản hồi theo phân vị và các mã trạng thái. Ngày 15/12/2026 tôi chạy script từ một máy tính ở nhà vào bản đã deploy tại https://trustagent-vn.vercel.app (giao diện, API và Neon Postgres đều dùng gói miễn phí), với 1.000 người bắt đầu trong vòng 10 giây và giới hạn ghi theo địa chỉ của giao diện được nâng tạm cho lần chạy. Cả 1.000 lần kiểm tra đều xong với mã 200, không có lỗi mạng, hết 88,8 giây (11,3 lần kiểm tra mỗi giây). Một lần kiểm tra trọn vẹn mất 65,8 giây ở trung vị và 82,6 giây ở phân vị 95. Mọi request đi từ một máy và qua proxy của giao diện, nên thời gian này gồm cả giới hạn của chính máy chạy thử; tôi chưa đo phần chờ còn lại nằm ở Vercel hay ở cơ sở dữ liệu. Để so sánh, một tiến trình API trên máy 4 lõi với Postgres chạy cùng máy xong 997 trên 1.000 lần kiểm tra (3 lần mất kết nối ở phía client), trung vị 27,5 giây.

## Độ chính xác khi đọc mô tả

Tôi tự viết 50 ca thử trong `tests/fixtures/golden_cases.jsonl`, mỗi ca kèm các dữ kiện một người đọc cẩn thận sẽ rút ra (`gold_facts`), và 28 ca trong `tests/fixtures/unusual_phrasing.jsonl` được viết để đánh lừa bộ đọc: biện pháp đã bị gỡ, bị từ chối, chỉ làm một phần, hoặc bị hủy ở câu sau. Các ca này chưa được luật sư rà soát. Lệnh `python scripts/eval_golden.py` in ba con số cho mỗi bộ:

| | Bộ chuẩn (50) | Bộ cách viết lạ (28) |
| --- | --- | --- |
| (a) kết luận trên dữ kiện máy đọc, không có người xác nhận | 47/50 ca (0,94) | 4/28 |
| (b) dữ kiện đọc khớp `gold_facts` | 302/316 (0,956) | 188/215 (0,874) |
| (c) kết luận khi dữ kiện xác nhận là đúng (`gold_facts`) | 50/50 | 28/28 |

(a) là kết quả nếu để máy tự kết luận, và bộ cách viết lạ cho thấy vì sao kiểm tra một bước không bao giờ trả tuân thủ. (c) kiểm chính các quy tắc: dữ kiện đúng thì mọi ca đều ra kết luận như mong đợi. Với bộ cách viết lạ, cả 28 ca đều hiện đoạn chữ gây hiểu sai ở mọi dòng nó làm máy đọc sai, và sửa các dòng đọc sai thì ra đúng kết luận (28/28). Dòng máy để trống không tính là đọc sai: dòng đó được gửi là chưa rõ trừ khi người dùng điền, nên chỉ có thể dẫn tới cần xem xét thêm, không dẫn tới tuân thủ hay vi phạm sai. `scripts/verify.py` báo lỗi nếu bất kỳ con số nào giảm. Chế độ Gemini chưa được đo.

## Giới hạn

- Kết quả chỉ đúng đến mức các quy tắc đã mã hóa đúng. Một số điều khoản mới được mã hóa một phần; những chỗ này đánh dấu `TODO(legal-review)` trong `Backend/forensics/rules/catalog.py`.
- Kết luận tuân thủ nghĩa là mô tả không vi phạm quy tắc nào trong 16 quy tắc đã kiểm tra. Nó không bảo đảm hoạt động tuân thủ pháp luật Việt Nam và không phải ý kiến pháp lý. Hãy nhờ kế toán hoặc luật sư xác nhận trước khi quyết định.
- Văn bản pháp luật trong hệ thống là bản sao năm 2026. Khi nghị định được sửa đổi hoặc thay thế, phải cập nhật văn bản và quy tắc bằng tay.
- Bộ đọc từ khóa chỉ hiểu một số cách viết và có thể đọc một biện pháp là đang có khi mô tả nói nó đã bị gỡ. Bảng dữ kiện hiện đoạn chữ của từng giá trị để người dùng phát hiện, nhưng chỉ khi họ đọc: giao diện bắt bấm xác nhận từng giá trị máy đề xuất, song bấm qua mà không đọc thì kết luận vẫn là kết luận của máy. Một mệnh đề bổ nghĩa được gắn vào dữ kiện đọc trong cùng câu hoặc câu liền kề; câu mở đầu bằng ý đối lập ("Tuy vậy") hoặc chỉ ngược lại ("đó", "này") được gắn vào dữ kiện gần nhất phía trước; câu nhắc lại xa hơn theo cách khác ("Biện pháp đầu tiên đã bị gỡ bỏ" sau hai câu) không được gắn vào dòng đó.
- Tên người chỉ được che khi đứng sau nhãn (Ông, Bà, Anh, Chị, Khách hàng, Họ tên). Tên viết không có nhãn vẫn nằm trong văn bản được lưu.
- Gửi sai khóa API 10 lần trong một phút (`FAILED_KEY_LIMIT_PER_MINUTE`) thì địa chỉ đó bị khóa đến hết phút. Nhiều người dùng chung một NAT hoặc proxy sẽ bị khóa cùng nhau; đặt `TRUSTED_PROXY_HOPS` bằng số proxy đứng trước API để hệ thống dùng đúng địa chỉ của từng người.
- Chưa có cơ chế nâng cấp cơ sở dữ liệu. Nhật ký do phiên bản cũ tạo sẽ bị từ chối khi khởi động, kèm tên các cột còn thiếu; hiện chỉ có cách xóa nó (`docker compose down -v`) và mất các bản ghi cũ.

Ghi chú bảo mật: [SECURITY.md](SECURITY.md).
