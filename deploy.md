# Triển khai hệ thống (FastAPI + Next.js + Nginx HTTPS + Alembic)

## 1. Cách nhanh nhất — Docker Compose (phát triển / demo HTTP)

```bash
docker compose build
docker compose run --rm api python -m alembic upgrade head
docker compose up -d
docker compose exec api python -m app.seed
docker compose exec api python -m app.content_pack
docker compose exec api python -m app.demo_data
```

| Dịch vụ | Cổng máy host | Ghi chú |
|---|---|---|
| `web` (Next.js 16) | 3000 | giao diện chính cho học sinh/giáo viên/phụ huynh/quản trị (32 route) |
| `api` (FastAPI) | 8010 | API `/api/*`, media `/static/*`, `/audio/*`, `/docs`, `/health` |

**Lưu ý bắt buộc:** `NEXT_PUBLIC_API_URL` được **nhúng vào bundle lúc build**, không đọc được lúc chạy. Đổi địa chỉ API thì phải build lại ảnh `web` (`docker compose build web`).

---

## 2. Triển khai Staging HTTPS (Nginx + Docker + tuỳ chọn PostgreSQL)

### 2.1 Tạo chứng chỉ SSL tự ký (hoặc thay bằng chứng chỉ Let's Encrypt)

```bash
mkdir -p data/certs
openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
  -keyout data/certs/server.key \
  -out data/certs/server.crt \
  -subj "/CN=elearning.local" \
  -addext "subjectAltName=DNS:localhost,DNS:elearning.local,IP:127.0.0.1"
```

*(Hoặc chạy `python scripts/run_https.py` một lần để tự sinh chứng chỉ vào `data/certs/` kèm IP LAN.)*

### 2.2 Chạy Staging HTTPS với SQLite (mặc định)

```bash
docker compose -f docker-compose.staging.yml build
docker compose -f docker-compose.staging.yml run --rm api python -m alembic upgrade head
docker compose -f docker-compose.staging.yml up -d
docker compose -f docker-compose.staging.yml exec api python -m app.seed
docker compose -f docker-compose.staging.yml exec api python -m app.content_pack
```

Truy cập: `https://localhost` (Nginx `:80` tự chuyển hướng sang `:443`).

### 2.3 Chạy Staging HTTPS với PostgreSQL 16 (khuyến nghị cho 200+ người dùng)

Ảnh backend có sẵn driver PostgreSQL và migration. Cấu hình `POSTGRES_PASSWORD`, `DATABASE_URL=postgresql+psycopg://...` trỏ đến máy `postgres`, `UVICORN_WORKERS=4` và `DISABLE_JOBS=1` trong tệp môi trường của Compose. Khi chạy nhiều worker, đặt một lịch riêng để gọi job nền với cùng CSDL và thư mục dữ liệu.

```bash
docker compose -f docker-compose.staging.yml --profile postgres up -d --wait postgres
docker compose -f docker-compose.staging.yml build
docker compose -f docker-compose.staging.yml run --rm api python -m alembic upgrade head
docker compose -f docker-compose.staging.yml --profile postgres up -d
docker compose -f docker-compose.staging.yml exec api python -m app.seed
docker compose -f docker-compose.staging.yml exec api python -m app.content_pack
```

### 2.4 Kiến trúc định tuyến `nginx/nginx.conf`

- `docker-compose.staging.yml` build `web` với `NEXT_PUBLIC_API_URL=""` để trình duyệt gọi API **cùng origin HTTPS** (`/api/...`), tránh hoàn toàn lỗi CORS và mixed-content khi dùng `MediaRecorder`.
- `nginx/nginx.conf` cấu hình `client_max_body_size 210m` (đáp ứng upload video `<= 200 MB` và audio `<= 10 MB`).
- **Chỉ** các prefix backend `^/(api/|audio/|static/|docs|redoc|openapi\.json|health)` được proxy sang `api:8000`; toàn bộ đường dẫn trang (`/` — gồm `/units`, `/placement`, `/teacher/*`, `/admin/*`, `/reports/*`) đi qua `web:3000` để Next.js App Router không bị router HTML dự phòng chiếm quyền.

---

## 3. Migration cơ sở dữ liệu với Alembic

Alembic quản lý **21 bảng**, gồm bộ đếm thời gian học theo ngày và trạng thái gửi báo cáo tuần.
- Tự động bật `render_as_batch=True` khi `DATABASE_URL` là SQLite.
- Các lệnh chuẩn:
  ```bash
  python -m alembic upgrade head     # nâng cấp CSDL lên phiên bản mới nhất
  python -m alembic current          # xem revision hiện tại
  python -m alembic history          # xem lịch sử migration
  ```
- Với CSDL SQLite cũ đã tồn tại từ trước khi có Alembic, vẫn có thể dùng `python scripts/migrate_db.py` để bổ sung bảng/cột còn thiếu, hoặc đóng dấu `python -m alembic stamp head` sau khi đồng bộ.
- Báo cáo tuần dùng tuần ISO đã kết thúc theo giờ Việt Nam. Thời gian theo tuần được tính từ dữ liệu ghi nhận theo ngày sau khi nâng cấp. Tiến độ tích lũy cũ vẫn có trong báo cáo tổng.
- Hạn nộp mới nhập theo giờ Việt Nam rồi được lưu theo UTC. Giáo viên nên kiểm tra các bài giao cũ còn mở vì CSDL trước đây không ghi lại múi giờ nhập. Với bài giao cũ thiếu bài học, dùng nút **Gắn bài học** trên màn quản lý lớp.

---

## 4. Chạy không dùng Docker (máy phát triển)

```bash
# Khởi tạo / cập nhật CSDL và học liệu SGK (4 Unit, 24 bài, 240 câu + 17 MP3)
python -m alembic upgrade head
python -m app.seed
python -m app.content_pack
python -m app.demo_data

# Cửa sổ 1 — Backend
python -m uvicorn app.main:app --port 8010

# Cửa sổ 2 — Frontend Next.js
cd frontend && npm ci && npm run dev        # http://localhost:3000
```

**Test ghi âm trên điện thoại (HTTPS tự ký ngoài Docker):**
```bash
python scripts/run_https.py                  # mở https://<IP-LAN>:8443
```
**Vì sao HTTPS là bắt buộc:** `MediaRecorder` chỉ chạy trong secure context. Trên `http://` qua LAN, trình duyệt khoá micro (`navigator.mediaDevices === undefined`). Phương án dự phòng tải tệp ghi âm lên vẫn luôn khả dụng trên giao diện.

---

## 5. Biến môi trường

| Tên | Dùng ở | Ghi chú |
|---|---|---|
| `DATABASE_URL` | API / Alembic | Mặc định `sqlite:///data/app.db`; đổi sang `postgresql+psycopg://...` khi triển khai nhiều lớp |
| `NEXT_PUBLIC_API_URL` | Web | **Nhúng lúc build**; đặt `""` sau Nginx HTTPS hoặc `http://localhost:8010` khi chạy rời |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM` | API | SMTP với STARTTLS. Trên máy cục bộ, bản sao thư ghi vào `data/out/weekly/` |
| `AUDIO_RETENTION_DAYS` | API / Job | Số ngày giữ file ghi âm bài nói trước khi `purge_old_audio()` xoá (mặc định `150` ngày — BR10) |
| `DISABLE_JOBS` | API | `1` để tắt thread nền (bắt buộc khi chạy nhiều worker Uvicorn hoặc khi chạy test) |

---

## 6. Lịch tự động (Cron) & Sao lưu (RPO 24 giờ — NFR7)

```bash
bash scripts/install_cron.sh
```
Script cài 3 tác vụ định kỳ:
- **Hằng giờ** (`0 * * * *`): `python -m app.jobs.weekly_email` — lập báo cáo tuần từ 07:00 thứ Hai giờ Việt Nam, thử gửi lại thư lỗi và dọn audio quá 150 ngày (BR10).
- **Hằng giờ** (`0 * * * *`): `python -m app.jobs.weekly_email --reminders` — nhắc hạn nộp bài trước 24h (idempotent).
- **Hằng ngày 02:30** (`30 2 * * *`): `python scripts/backup_db.py --keep 14` — sao lưu CSDL an toàn, giữ 14 bản gần nhất.

---

## 7. Frontend trên Vercel và backend Docker

Trong Vercel, import repo GitHub với **Framework Preset** là **Next.js**, **Root Directory** là `frontend` và **Production Branch** là `main`.

- Dùng URL `*.vercel.app` thì đặt `BACKEND_URL` thành origin HTTPS của backend. Next.js chuyển tiếp `/api/*`, `/audio/*`, `/static/*` qua cùng origin với frontend để giữ cookie phiên. Backend dùng biến `SECURE_COOKIES=1`. Kiểm tra giới hạn upload qua proxy với dữ liệu của môi trường triển khai.
- Với hai tên miền con như `hoc.example.org` và `api.example.org`, đặt `NEXT_PUBLIC_API_URL=https://api.example.org`, bỏ cấu hình `BACKEND_URL` và đặt `FRONTEND_ORIGIN=https://hoc.example.org` cùng `SECURE_COOKIES=1` ở backend. Trình duyệt tải video và audio trực tiếp lên backend.
- Gắn ổ đĩa bền vững vào `/app/data` cho audio và video. Với PostgreSQL, đặt `DATABASE_URL` theo địa chỉ của dịch vụ CSDL. Docker image nhận cổng từ biến `PORT`, mặc định là `8000`.

Trên backend mới, chạy `python -m alembic upgrade head` rồi `python -m app.content_pack`. Tạo quản trị viên bằng `python -m app.bootstrap_admin --email <email>`. Lệnh hỏi mật khẩu trực tiếp. Với lệnh khởi tạo không tương tác, dùng secret `BOOTSTRAP_ADMIN_PASSWORD` cho lần khởi tạo và gỡ secret sau khi hoàn tất.

Kiểm tra đăng nhập, tải lại trang, tải lên và nghe lại audio, cùng quyền truy cập theo vai trò qua URL HTTPS của frontend.

## 8. Vercel Hobby với Neon Free

Đặt Root Directory của dự án tại gốc repo. `vercel.json` định tuyến Next.js và FastAPI cùng một tên miền HTTPS, với runtime tại Singapore. Kết nối một dự án Neon Free hỗ trợ Object Storage vào môi trường Production. Kết nối cần cấp `DATABASE_URL`, `AWS_ENDPOINT_URL_S3`, `AWS_REGION`, `AWS_ACCESS_KEY_ID` và `AWS_SECRET_ACCESS_KEY`.

- Thêm `CRON_SECRET` kiểu Secret để Vercel Schedules chạy nhắc hạn nộp và báo cáo tuần mỗi giờ.
- Cho lần triển khai đầu, đặt `BOOTSTRAP_ADMIN_EMAIL` và `BOOTSTRAP_ADMIN_PASSWORD` trong Production. Gỡ hai biến sau khi xác nhận đăng nhập quản trị thành công. Không dùng `app.demo_data` hoặc `app.seed` để tạo tài khoản trên Production.
- Build production tạo bucket riêng tư `uploads`, thêm CORS cho tên miền production, chạy Alembic và khởi tạo học liệu trên cơ sở dữ liệu mới.
- Audio và video tải trực tiếp vào Object Storage. Các đường dẫn mở tệp yêu cầu quyền với bài học hoặc bài nộp và cấp URL tạm thời. Kiểm tra dung lượng còn lại của Neon trước khi sử dụng nhiều video.
- Báo cáo tuần hiển thị trong thông báo. Với Gmail, đặt `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_USER` và `SMTP_FROM` theo địa chỉ Gmail, rồi lưu mật khẩu ứng dụng ở biến Secret `SMTP_PASS`. Đặt `SMTP_EXCLUDE_RECIPIENTS` thành danh sách email mẫu phân tách bằng dấu phẩy để giữ thông báo trong ứng dụng và bỏ gửi thư đến các địa chỉ đó.

## 9. Checklist nghiệm thu (dán vào biên bản bàn giao)

```bash
curl -k -s https://<domain>/health                                     # {"status":"ok","db":"ok"}
curl -k -s -o /dev/null -w '%{http_code}\n' https://<domain>/login     # 200
curl -k -s -o /dev/null -w '%{http_code}\n' https://<domain>/placement # 200
curl -k -s https://<domain>/api/units -o /dev/null -w '%{http_code}\n' # 401 (chưa đăng nhập)
curl -k -s -X POST https://<domain>/api/auth/login \
     -H 'Content-Type: application/json' -H 'X-Requested-With: fetch' \
     -d '{"email":"gv.an@truong.edu.vn","password":"matkhau123"}' \
     -o /dev/null -w '%{http_code}\n'                                  # 200
python scripts/check_backend.py                                        # kiểm tra route và bảng
```
