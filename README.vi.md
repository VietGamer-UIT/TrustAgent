# TrustAgent

TrustAgent giúp doanh nghiệp nhỏ kiểm tra nhanh một hoạt động có vi phạm quy định nào đã được mã hóa hay không. Bạn mô tả hoạt động bằng vài câu tiếng Việt, ví dụ một điều khoản phạt trong hợp đồng, một đợt chào bán trái phiếu hay một sự cố lộ dữ liệu khách hàng. TrustAgent trả về một trong bốn kết luận: vi phạm, tuân thủ, cần xem xét thêm hoặc ngoài phạm vi. Mỗi vi phạm ghi rõ điều, khoản, văn bản làm căn cứ. Khi thiếu thông tin, hệ thống không đoán mà liệt kê câu hỏi cần bạn trả lời.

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

Trước tiên hệ thống xóa các thông tin định danh như email, số điện thoại, CCCD, số tài khoản, và tên người đứng sau "Ông", "Bà", "Anh", "Chị", "Khách hàng", "Họ tên" khỏi mô tả. Sau đó bộ đọc từ khóa nhận ra lĩnh vực và lấy ra các dữ kiện: số tiền, số ngày, có hay chưa có một biện pháp nào đó. Bộ giải logic Z3 đối chiếu dữ kiện với từng quy tắc. Nếu dữ kiện chứng minh được vi phạm thì kết luận vi phạm; nếu chưa đủ để chứng minh điều gì thì kết luận cần xem xét thêm và hỏi lại phần còn thiếu.

Có thể bật Gemini để đọc những câu viết lạ. Gemini chỉ được điền những dữ kiện bộ đọc từ khóa để trống, và phải trích đúng nguyên văn đoạn chữ làm căn cứ; trích không khớp thì dữ kiện bị đánh dấu không chắc. Mặc định Gemini tắt.

## Dùng thử

Cần Python 3.11; giao diện web cần Node 20.9 trở lên.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt -r requirements-dev.txt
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

Giao diện web có hai trang, kiểm tra và nhật ký kiểm tra:

```powershell
cd Frontend; npm ci; $env:BACKEND_URL="http://127.0.0.1:8000"; $env:BACKEND_API_KEY="<khóa>"; npm run dev
```

Mở http://localhost:3000. Khóa API chỉ nằm ở máy chủ Next.js, trình duyệt không nhận được.

Muốn chạy cả hệ thống bằng Docker, điền `POSTGRES_PASSWORD`, `TRUSTAGENT_API_KEYS`, `FRONTEND_API_KEY` (một trong các khóa ở trên), `BASIC_AUTH_USER` và `BASIC_AUTH_PASSWORD` vào `.env`, rồi chạy `docker compose up --build`. Giao diện ở cổng 3000, có mật khẩu.

Danh sách đầy đủ các API nằm ở [docs/API.md](docs/API.md).

## Độ chính xác khi đọc mô tả

Tôi tự viết 50 ca thử trong `tests/fixtures/golden_cases.jsonl`; các ca này chưa được luật sư rà soát. Một ca chỉ tính là đúng khi đúng cả lĩnh vực, kết luận và danh sách quy tắc bị vi phạm. Ở chế độ từ khóa (mặc định), TrustAgent đúng 47/50 ca (0,94). Ba ca sai đều là cách nói khẩu ngữ mà bộ đọc từ khóa không nhận ra, nên bị xếp ngoài phạm vi. Chế độ Gemini chưa được đo.

## Giới hạn

- Kết quả chỉ đúng đến mức các quy tắc đã mã hóa đúng. Một số điều khoản mới được mã hóa một phần; những chỗ này đánh dấu `TODO(legal-review)` trong `Backend/forensics/rules/catalog.py`.
- Kết luận tuân thủ nghĩa là mô tả không vi phạm quy tắc nào trong 16 quy tắc đã kiểm tra. Nó không bảo đảm hoạt động tuân thủ pháp luật Việt Nam và không phải ý kiến pháp lý. Hãy nhờ kế toán hoặc luật sư xác nhận trước khi quyết định.
- Văn bản pháp luật trong hệ thống là bản sao năm 2026. Khi nghị định được sửa đổi hoặc thay thế, phải cập nhật văn bản và quy tắc bằng tay.
- Bộ đọc từ khóa chỉ hiểu một số cách viết nhất định. Dữ kiện còn thiếu thì nó hỏi lại, nên nhiều mô tả nhận kết luận cần xem xét thêm. Nhưng nếu mô tả nói một biện pháp đã ngừng, bị từ chối hay chỉ làm một phần bằng cách viết nó không biết ("mã hóa đã bị xóa", "đăng ký thuế bị bác"), hoặc nêu mức phạt lặp lại hay người mua theo cách lạ, hệ thống vẫn có thể coi như biện pháp đang có và kết luận tuân thủ. Hãy hiểu tuân thủ là "không thấy vi phạm trong những câu hệ thống đọc được" và nhờ người đọc lại mô tả trước khi dựa vào kết quả.

Ghi chú bảo mật: [SECURITY.md](SECURITY.md).
