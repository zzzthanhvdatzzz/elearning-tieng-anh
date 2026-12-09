# Triển khai hệ thống (FastAPI + Next.js + Nginx HTTPS + Alembic)

## 1. Cách nhanh nhất — Docker Compose (phát triển / demo HTTP)

```bash
docker compose up -d --build
docker compose exec api python -m alembic upgrade head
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
docker compose -f docker-compose.staging.yml up -d --build
docker compose -f docker-compose.staging.yml exec api python -m alembic upgrade head
docker compose -f docker-compose.staging.yml exec api python -m app.seed
docker compose -f docker-compose.staging.yml exec api python -m app.content_pack
```

Truy cập: `https://localhost` (Nginx `:80` tự chuyển hướng sang `:443`).

### 2.3 Chạy Staging HTTPS với PostgreSQL 16 (khuyến nghị cho 200+ người dùng)

1. Bổ sung driver PostgreSQL (`pip install "psycopg[binary]>=3.2"`) khi build ảnh hoặc trong môi trường host:
   ```bash
   pip install "psycopg[binary]"
   ```
2. Khởi chạy profile `postgres` kèm nhiều worker Uvicorn (tắt job nền trong các worker và dùng `cron` gọi job):
   ```bash
   DATABASE_URL="postgresql+psycopg://englishhub:englishhub123@postgres:5432/englishhub" \
   UVICORN_WORKERS=4 DISABLE_JOBS=1 \
   docker compose -f docker-compose.staging.yml --profile postgres up -d --build

   docker compose -f docker-compose.staging.yml exec api python -m alembic upgrade head
   docker compose -f docker-compose.staging.yml exec api python -m app.seed
   docker compose -f docker-compose.staging.yml exec api python -m app.content_pack
   ```

### 2.4 Kiến trúc định tuyến `nginx/nginx.conf`

- `docker-compose.staging.yml` build `web` với `NEXT_PUBLIC_API_URL=""` để trình duyệt gọi API **cùng origin HTTPS** (`/api/...`), tránh hoàn toàn lỗi CORS và mixed-content khi dùng `MediaRecorder`.
- `nginx/nginx.conf` cấu hình `client_max_body_size 210m` (đáp ứng upload video `<= 200 MB` và audio `<= 10 MB`).
- **Chỉ** các prefix backend `^/(api/|audio/|static/|docs|redoc|openapi\.json|health)` được proxy sang `api:8000`; toàn bộ đường dẫn trang (`/` — gồm `/units`, `/placement`, `/teacher/*`, `/admin/*`, `/reports/*`) đi qua `web:3000` để Next.js App Router không bị router HTML dự phòng chiếm quyền.

---

## 3. Migration cơ sở dữ liệu với Alembic

Hệ thống đã tích hợp **Alembic** (`alembic.ini`, `alembic/env.py`, `alembic/versions/0001_initial_schema.py`) quản lý đủ **19 bảng** (gồm `users.extra_roles`, `users.last_login_at`, `sessions`, `audit_logs`, `video_progress`, `badges`, `student_badges`).
- Tự động bật `render_as_batch=True` khi `DATABASE_URL` là SQLite.
- Các lệnh chuẩn:
  ```bash
  python -m alembic upgrade head     # nâng cấp CSDL lên phiên bản mới nhất
  python -m alembic current          # xem revision hiện tại
  python -m alembic history          # xem lịch sử migration
  ```
- Với CSDL SQLite cũ đã tồn tại từ trước khi có Alembic, vẫn có thể dùng `python scripts/migrate_db.py` để bổ sung bảng/cột còn thiếu, hoặc đóng dấu `python -m alembic stamp head` sau khi đồng bộ.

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
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM` | API | Chưa cấu hình thì báo cáo tuần ghi `.eml` vào `data/out/weekly/` |
| `AUDIO_RETENTION_DAYS` | API / Job | Số ngày giữ file ghi âm bài nói trước khi `purge_old_audio()` xoá (mặc định `150` ngày — BR10) |
| `DISABLE_JOBS` | API | `1` để tắt thread nền (bắt buộc khi chạy nhiều worker Uvicorn hoặc khi chạy test) |

---

## 6. Lịch tự động (Cron) & Sao lưu (RPO 24 giờ — NFR7)

```bash
bash scripts/install_cron.sh
```
Script cài 3 tác vụ định kỳ:
- **Thứ Hai 07:00** (`0 7 * * 1`): `python -m app.jobs.weekly_email` — gửi email báo cáo tuần cho phụ huynh và gọi `purge_old_audio()` dọn audio quá 150 ngày (BR10).
- **Hằng giờ** (`0 * * * *`): `python -m app.jobs.weekly_email --reminders` — nhắc hạn nộp bài trước 24h (idempotent).
- **Hằng ngày 02:30** (`30 2 * * *`): `python scripts/backup_db.py --keep 14` — sao lưu CSDL an toàn, giữ 14 bản gần nhất.

---

## 7. Checklist nghiệm thu (dán vào biên bản bàn giao)

```bash
curl -k -s https://<domain>/health                                     # {"status":"ok","db":"ok"}
curl -k -s -o /dev/null -w '%{http_code}\n' https://<domain>/login     # 200
curl -k -s -o /dev/null -w '%{http_code}\n' https://<domain>/placement # 200
curl -k -s https://<domain>/api/units -o /dev/null -w '%{http_code}\n' # 401 (chưa đăng nhập)
curl -k -s -X POST https://<domain>/api/auth/login \
     -H 'Content-Type: application/json' -H 'X-Requested-With: fetch' \
     -d '{"email":"gv.an@truong.edu.vn","password":"matkhau123"}' \
     -o /dev/null -w '%{http_code}\n'                                  # 200
python scripts/check_backend.py                                        # đủ route & 19/19 bảng
```