# Đưa TrustAgent lên mạng miễn phí

Bản dùng thử công khai gồm ba phần, đều dùng gói miễn phí: API và giao diện là hai project trên Vercel lấy từ cùng repo này, còn nhật ký kiểm tra nằm trong một cơ sở dữ liệu Postgres trên Neon. Cả ba đặt ở Singapore cho gần người dùng Việt Nam.

Function của Vercel không giữ file giữa các request, nên API không chạy với SQLite trên Vercel. Khi thấy biến `VERCEL=1` mà `DATABASE_URL` vẫn trỏ tới SQLite, API dừng ngay lúc khởi động và báo cần Postgres.

## Trước khi bắt đầu

Cần một tài khoản GitHub có quyền đọc repo, một tài khoản Vercel và một tài khoản Neon. Đăng ký Vercel bằng GitHub thì bước chọn repo đỡ phải cấp quyền thêm.

Tạo hai chuỗi ngẫu nhiên trên máy mình, một cho key của giao diện và một cho key thử tải:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Đừng dán các chuỗi này vào issue, commit hay tin nhắn công khai.

## 1. Tạo cơ sở dữ liệu trên Neon

1. Trên Neon, tạo project mới, chọn region AWS Asia Pacific (Singapore) và Postgres bản mới nhất.
2. Mở Connect, bật Connection pooling, rồi chép connection string. Chuỗi đúng có chữ `-pooler` trong tên máy, dạng `postgresql://<user>:<mật khẩu>@<tên>-pooler.<vùng>.aws.neon.tech/neondb?sslmode=require&channel_binding=require`.

Dán nguyên chuỗi này, không cần sửa. API tự đổi nó sang dạng asyncpg đọc được (`sslmode` thành `ssl`, bỏ `channel_binding`). Bảng được tạo ở lần khởi động đầu tiên.

## 2. Project API trên Vercel

1. Trên Vercel chọn Add New, Project, rồi Import repo `TrustAgent`.
2. Ở Root Directory chọn `Backend`. Vercel nhận ra FastAPI và dùng Python 3.12 theo `Backend/.python-version`. Đặt tên project, ví dụ `trustagent-api`.
3. Mở Environment Variables và thêm:

   | Biến | Giá trị |
   | --- | --- |
   | `APP_ENV` | `production` |
   | `TRUSTAGENT_API_KEYS` | `web:<key giao diện>` |
   | `DATABASE_URL` | connection string của Neon ở bước 1 |
   | `TRUSTED_PROXY_HOPS` | `1` |
   | `RATE_LIMIT_PER_MINUTE` | `5000` |
   | `TRUSTAGENT_LLM_EXTRACTION` | `false` |

4. Bấm Deploy. Xong thì mở `https://<tên project>.vercel.app/health`. Kết quả phải có `"status": "ok"` và mã commit vừa deploy.

`RATE_LIMIT_PER_MINUTE` là số request mỗi phút của một tenant, mà mọi người dùng giao diện đi chung tenant `web`. Một lần kiểm tra trên giao diện gọi API khoảng bốn lần, nên 1.000 người trong một phút cần khoảng 4.000. Chặn lạm dụng theo từng người là việc của giao diện và firewall ở bước 4.

`Backend/vercel.json` đặt region `sin1` và cho mỗi request chạy tối đa 60 giây. Thời hạn của chính một lần kiểm tra vẫn là `REQUEST_TIMEOUT_S` (30 giây).

## 3. Project giao diện trên Vercel

1. Add New, Project, Import lại cùng repo `TrustAgent`.
2. Ở Root Directory chọn `Frontend`. Vercel nhận ra Next.js. Đặt tên project, ví dụ `trustagent`.
3. Thêm biến môi trường:

   | Biến | Giá trị |
   | --- | --- |
   | `BACKEND_URL` | `https://<tên project API>.vercel.app` |
   | `BACKEND_API_KEY` | key giao diện, đúng chuỗi sau `web:` ở bước 2 |
   | `PUBLIC_TRIAL` | `true` |
   | `NEXT_TELEMETRY_DISABLED` | `1` |

4. Bấm Deploy, rồi mở địa chỉ của project và chạy thử một lần kiểm tra hai bước.

`BACKEND_URL` phải là địa chỉ production của project API (dạng `<tên project>.vercel.app`, xem ở Settings, Domains), không phải địa chỉ riêng của một lần deploy. Địa chỉ riêng đổi sau mỗi lần deploy và có thể bị Vercel bắt đăng nhập.

Key chỉ nằm ở máy chủ Next.js. Trình duyệt gọi `/api/v1/...` của chính giao diện, và route này thêm key rồi chuyển tiếp năm đường dẫn mà giao diện dùng. Muốn khóa trang bằng mật khẩu thay vì mở công khai thì đặt `PUBLIC_TRIAL=false` cùng `BASIC_AUTH_USER` và `BASIC_AUTH_PASSWORD`.

## 4. Đo lường và giới hạn theo người dùng

Bật đếm lượt xem: trong project giao diện mở tab Analytics và bấm Enable. Giao diện chỉ gắn script đếm khi chạy trên Vercel, nên chạy ở máy cá nhân không gửi gì đi. Thời gian phản hồi và lỗi của từng function xem ở tab Observability và Logs của mỗi project; gói miễn phí chỉ giữ log runtime một giờ.

Thêm luật rate limit: trong project giao diện mở Firewall, tạo luật mới với hai điều kiện Request Path bắt đầu bằng `/api/v1` và Method là `POST`. Hành động là Rate Limit, cửa sổ cố định 60 giây, 20 request, tính theo IP, vượt thì trả 429. Lưu rồi Publish.

Cần luật này vì giới hạn 20 lần ghi mỗi phút theo địa chỉ (`UI_WRITES_PER_MINUTE`) được đếm trong bộ nhớ của từng instance function, mà Vercel tự bật thêm instance khi đông người. Luật firewall đếm chung cho mọi instance. Một lần kiểm tra là hai lần ghi, nên mỗi địa chỉ được khoảng 10 lần kiểm tra mỗi phút. Nếu demo cho cả lớp dùng chung một mạng wifi thì cả lớp chung một địa chỉ; hãy nâng cả luật firewall lẫn `UI_WRITES_PER_MINUTE` trước buổi demo.

## 5. Kiểm tra sau khi deploy

Smoke test cho API, chạy từ máy mình:

```bash
python scripts/smoke_prod.py https://<tên project API>.vercel.app --commit <7 ký tự đầu của commit đã deploy>
```

Script kiểm tra `/health` và mã commit, kiểm tra API trả 401 khi thiếu key hoặc sai key, và `/docs` bị ẩn. Muốn thử thêm một lần gọi có key thì đặt `TRUSTAGENT_PROD_SMOKE_KEY` trong shell trước khi chạy.

Thử tải với 1.000 người cùng lúc:

1. Trong project API, sửa `TRUSTAGENT_API_KEYS` thành `web:<key giao diện>,loadtest:<key thử tải>` rồi Redeploy.
2. Chạy:

   ```bash
   LOAD_TEST_API_KEY=<key thử tải> python scripts/load_test.py https://<tên project API>.vercel.app --users 1000 --ramp 10
   ```

3. Xong thì xóa phần `loadtest:...` khỏi `TRUSTAGENT_API_KEYS` và Redeploy.

Mỗi người ảo làm đúng những gì giao diện làm cho một lần kiểm tra: tải danh sách quy định, đọc dữ kiện, xác nhận, mở bản ghi. Script in thời gian phản hồi theo phân vị cho từng bước, số mã trạng thái và tỉ lệ lỗi, và trả mã thoát 1 khi quá 1% lần kiểm tra thất bại. Chạy từ máy mình thì toàn bộ request đi từ một địa chỉ, nên nếu nhắm vào giao diện thì phải tạm nâng giới hạn ghi của giao diện như dưới đây.

Cũng có thể chạy qua giao diện mà không cần key: tạm đặt `UI_WRITES_PER_MINUTE=100000` trong project giao diện và Redeploy, chạy script với địa chỉ giao diện, xong đặt lại 20 và Redeploy.

Kết quả trên Vercel ngày 15/12/2026, chạy qua giao diện từ một máy ở nhà, 1.000 người bắt đầu trong 10 giây: cả 1.000 lần kiểm tra xong với mã 200, không lỗi mạng, hết 88,8 giây (11,3 lần mỗi giây). Một lần kiểm tra trọn vẹn mất 65,8 giây ở trung vị và 82,6 giây ở phân vị 95. Ở máy phát triển (một tiến trình API trên máy 4 lõi, Postgres cùng máy), cùng bài thử xong 997 trên 1.000 lần, trung vị 27,5 giây và phân vị 95 là 33,3 giây; thời gian CPU trung bình khoảng 35 ms cho một lần kiểm tra.

## Hạn mức miễn phí

Các con số dưới đây lấy từ trang giá của Vercel và Neon ngày 14/12/2026 và có thể đổi.

Gói Hobby của Vercel cho mỗi tháng 1 triệu lần gọi function, 4 giờ CPU đang chạy, 100 GB băng thông và 50.000 sự kiện Web Analytics. Vượt hạn mức thì Vercel có thể tạm dừng tài khoản tới 30 ngày; gói này không tự tính tiền.

Gói Free của Neon cho mỗi project 100 CU-giờ tính toán mỗi tháng và 1 GB lưu trữ. Cơ sở dữ liệu tự ngủ sau 5 phút không có truy vấn và tự dậy khi có request mới, nên request đầu tiên sau lúc yên lặng chậm hơn. Hết hạn mức thì Neon tạm dừng tới kỳ sau, không tính tiền, và trong thời gian đó mọi lần kiểm tra đều báo lỗi.

Ước tính thô cho một lần kiểm tra trên giao diện: khoảng 8 đến 10 lần gọi function ở cả giao diện lẫn API, và khoảng 35 ms CPU ở API. Theo số lần gọi thì 1 triệu đủ khoảng 100.000 lần kiểm tra một tháng; theo CPU thì 4 giờ đủ khoảng 400.000. Với Neon, cái tốn là thời gian cơ sở dữ liệu thức chứ không phải số lần kiểm tra: ở mức nhỏ nhất 0,25 CU, nếu ngày nào cũng có người dùng rải rác suốt 12 tiếng thì mỗi tháng tốn khoảng 90 CU-giờ, sát hạn mức. Các ước tính này chưa được kiểm trên bản deploy thật.

Gói Hobby chỉ dành cho dự án cá nhân, không thương mại. Nếu sau này thu phí hay bán TrustAgent cho doanh nghiệp thì phải chuyển project sang gói Pro của Vercel, gói này có phí.

## Khi có lỗi

API trả 500 ngay lúc khởi động: mở Logs của project API. Thông báo nói thiếu `TRUSTAGENT_API_KEYS` hoặc cần Postgres là do thiếu biến ở bước 2.

Giao diện báo "Không kết nối được máy chủ": `BACKEND_URL` sai, đang trỏ vào địa chỉ riêng của một lần deploy, hoặc `BACKEND_API_KEY` không khớp key trong `TRUSTAGENT_API_KEYS`. Sửa biến thì phải Redeploy project đó mới có hiệu lực.

Request đầu tiên trong ngày chậm vài giây: Neon và function của Vercel đều đang khởi động lại sau lúc yên lặng. Đây là giới hạn của gói miễn phí.
