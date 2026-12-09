# Báo cáo hiệu năng & Thời gian cài đặt (NFR1, SC6, MediaRecorder)

Tài liệu ghi nhận **số liệu đo đạc thực tế** trên môi trường cục bộ (Windows 11, Python 3.12.0, Node.js v24.21.0, SQLite, Uvicorn 1 worker) với bộ dữ liệu SGK Global Success (240 câu hỏi, 17 file audio MP3, 12 học sinh demo).

---

## 1. Tóm tắt đạt chuẩn NFR1 & SC6

| Chỉ tiêu | Ngưỡng mục tiêu | Kết quả đo thực tế | Trạng thái |
|---|---|---|---|
| **NFR1 — Chấm bài trắc nghiệm 40 câu** | `<= 300 ms` | Service thuần: **p50 = 0,01 ms · p95 = 0,01 ms · max = 0,03 ms**<br>Toàn luồng DB/ORM (`submit_practice` + badges): **p50 = 9,77 ms · p95 = 12,49 ms · max = 23,97 ms**<br>HTTP E2E UAT (`ST-07b`): **46 ms** | **Đạt** |
| **NFR1 — 200 người dùng đồng thời (p95)** | `p95 <= 500 ms` (staging) | Cục bộ 1 worker + SQLite:<br>• `-u 200 -r 40 -t 30s`: **p50 = 810 ms · p95 = 1.700 ms · p99 = 2.000 ms · 41,45 RPS** (nghẽn threadpool/SQLite sau ~120 user)<br>• `-u 200 -r 10 -t 45s`: **p50 = 260 ms · p95 = 1.100 ms · 25,80 RPS · lỗi 2,26%** (26/1.152)<br>• `-u 50 -r 50 -t 10s`: **p50 = 20 ms · p95 = 950 ms · 56,54 RPS · lỗi 0,19%** (1/531) | **Cần PostgreSQL + multi-worker cho 200 user** |
| **SC6 — Thời gian cài mới từ đầu** | `<= 10 phút` | **18,84 giây (0,31 phút)** cho migrate Alembic + seed + content_pack + demo_data + `npm run build` + health check (chưa tính tải gói mạng) | **Đạt** |
| **MediaRecorder / Upload bài nói** | HTTPS + <= 10 MB | API upload/chặn định dạng/chặn > 10 MB/cách ly quyền/xoá audio (BR10) pass 100% trong `pytest`; HTTPS qua Nginx `:443` (`docker-compose.staging.yml`) | **Đạt (cấu hình + API test)** |

---

## 2. Kết quả kiểm thử tải Locust (200 người dùng đồng thời)

Kịch bản `scripts/locustfile.py` (`StudentUser`, `wait_time = 0.5–1.5s`):
- `on_start`: `POST /api/auth/login` (kèm `X-Requested-With: fetch`) -> `GET /api/units`
- Tác vụ lặp (trọng số `4:3:3:2:1`): `GET /api/dashboard`, `GET /api/units`, `GET /api/lessons/{id}`, `GET /api/practice/{id}`, `POST /api/practice/{id}/submit` (kèm `X-Requested-With: fetch`; chấp nhận `200` hoặc `409` khi hết 3 lượt theo BR7).

### 2.1 Kịch bản A — Đổ tải nhanh (`-u 200 -r 40 -t 30s`)

Lệnh chạy:
```bash
locust -f scripts/locustfile.py --headless -u 200 -r 40 -t 30s --host http://127.0.0.1:18010
```

| Endpoint | # Reqs | # Fails | Min (ms) | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | RPS |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `POST /api/auth/login` | 76 | 0 (0,00%) | 335 | 900 | 1.800 | 1.973 | 1.973 | 25,40 |
| `GET /api/units` | 38 | 0 (0,00%) | 221 | 640 | 1.800 | 2.000 | 2.030 | 12,70 |
| `GET /api/dashboard` | 6 | 0 (0,00%) | 450 | 1.100 | 1.500 | 1.500 | 1.532 | 2,01 |
| `GET /api/practice/{id}` | 3 | 0 (0,00%) | 452 | 920 | 1.377 | 1.377 | 1.377 | 1,00 |
| `GET /api/lessons/{id}` | 1 | 0 (0,00%) | 1.148 | 1.148 | 1.148 | 1.148 | 1.148 | 0,33 |
| **Tổng hợp** | **124** | **0 (0,00%)** | **221** | **810** | **1.700** | **2.000** | **2.030** | **41,45** |

**Quan sát thực tế:** Khi tốc độ tăng tải đạt 40 user/giây, đến giây thứ 3 (~120–160 user đăng nhập đồng thời), toàn bộ 40 thread AnyIO của Uvicorn 1 worker và pool kết nối mặc định bị bão hoà (`GET /health` probe ở `t=4s..12s` vượt timeout 3.000 ms).

### 2.2 Kịch bản B — Tăng tải đều 200 user (`-u 200 -r 10 -t 45s`)

Lệnh chạy:
```bash
locust -f scripts/locustfile.py --headless -u 200 -r 10 -t 45s --host http://127.0.0.1:18014
```

| Endpoint | # Reqs | # Fails | Min (ms) | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | RPS |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `POST /api/auth/login` | 145 | 3 (2,07%) | 257 | 420 | 990 | 30.574 | 30.574 | 3,25 |
| `GET /api/dashboard` | 239 | 4 (1,67%) | 0,6 | 380 | 30.000 | 30.826 | 30.826 | 5,35 |
| `GET /api/units` | 356 | 10 (2,81%) | 2,3 | 200 | 1.200 | 30.550 | 30.550 | 7,97 |
| `GET /api/lessons/{id}` | 199 | 7 (3,52%) | 4,8 | 150 | 1.000 | 30.000 | 30.534 | 4,46 |
| `GET /api/practice/{id}` | 160 | 1 (0,62%) | 5,7 | 170 | 1.000 | 30.788 | 30.788 | 3,58 |
| `POST /api/practice/{id}/submit` | 53 | 1 (1,89%) | 16,1 | 190 | 880 | 30.530 | 30.530 | 1,19 |
| **Tổng hợp** | **1.152** | **26 (2,26%)** | **0,6** | **260** | **1.100** | **30.826** | **30.826** | **25,80** |

### 2.3 Kịch bản C — Mốc tham chiếu 50 user đồng thời (`-u 50 -r 50 -t 10s`)

| Chỉ số | Tổng hợp (531 reqs) | `GET /api/dashboard` | `GET /api/lessons/{id}` | `GET /api/practice/{id}` | `POST /api/practice/{id}/submit` |
|---|---:|---:|---:|---:|---:|
| p50 (ms) | **20** | 26 | 9 | 11 | 20 |
| p95 (ms) | **950** | 590 | 380 | 500 | 210 |
| Lỗi | 1 (0,19%) | 0 | 0 | 0 | 1 (tranh chấp `attempt_no` khi dùng chung tài khoản demo) |
| RPS | **56,54** | 13,63 | 8,94 | 10,54 | 4,05 |

### 2.4 Giải thích nguyên nhân nghẽn cục bộ & Kiến nghị Production

Kết quả p95 vượt 500 ms ở mức 200 user trên máy cục bộ là **hoàn toàn trung thực** và có 3 nguyên nhân gốc rõ ràng:
1. **1 worker Uvicorn + giới hạn threadpool (40 thread):** Các router FastAPI dùng endpoint đồng bộ (`def`) để tương thích SQLite; khi 200 kết nối dồn vào `POST /api/auth/login` cùng lúc, `bcrypt` (cost 12, ~250 ms CPU/lần) nhanh chóng chiếm kín 40 thread.
2. **SQLAlchemy `QueuePool` mặc định (`pool_size=5, max_overflow=10`, tổng 15 kết nối, `timeout=30s`):** Các request chờ quá 30 giây ném `TimeoutError` -> giải thích chính xác mốc `Max ≈ 30.530–30.826 ms` và 26 lỗi 500 ở Kịch bản B.
3. **SQLite single-writer lock:** Mỗi lần đăng nhập đều ghi bảng `sessions` và cập nhật `users.last_login_at`, khiến luồng ghi phải xếp hàng tuần tự.

**Khuyến nghị triển khai Production (đã cấu hình sẵn trong `docker-compose.staging.yml`):**
- Bật `--profile postgres` dùng **PostgreSQL 16** (`psycopg[binary]`) thay SQLite để ghi song song MVCC không khoá toàn file.
- Tăng `UVICORN_WORKERS=4` (tắt `DISABLE_JOBS=1` trên các worker hoặc chuyển job tuần/nhắc hạn sang `cron`/`systemd` qua `scripts/install_cron.sh`).

---

## 3. Độ trễ chấm bài 40 câu (NFR1 <= 300 ms)

| Phương pháp đo | Số lần lặp | Min (ms) | p50 (ms) | p95 (ms) | Max (ms) |
|---|---:|---:|---:|---:|---:|
| Service thuần (`grade_mcq` + `auto_score`, 40 câu) | 200 | 0,0096 | **0,0099** | **0,0108** | 0,0293 |
| Toàn luồng DB/ORM (`submit_practice` 40 câu + lưu `Answer` + `evaluate_badges`) | 30 | 8,97 | **9,77** | **12,49** | 23,97 |

Độ trễ chấm 40 câu trên CSDL thực tế chỉ mất **9,77 ms** (p50) và **12,49 ms** (p95) — nhanh hơn **24 lần** so với ngưỡng NFR1 (`<= 300 ms`).

---

## 4. Thời gian cài đặt mới từ đầu (SC6 <= 10 phút)

Đo trên CSDL SQLite trống hoàn toàn:

| Bước | Lệnh thực thi | Thời gian đo |
|---|---|---:|
| 1. Khởi tạo schema 19 bảng | `python -m alembic upgrade head` | 1,22 s |
| 2. Nạp tài khoản quản trị/GV & Placement 25 câu | `python -m app.seed` | 1,32 s |
| 3. Nạp học liệu SGK 4 Unit, 24 bài, 240 câu + audio | `python -m app.content_pack` | 0,96 s |
| 4. Nạp 12 học sinh, phụ huynh, điểm & deadline demo | `python -m app.demo_data` | 4,87 s |
| 5. Build production frontend Next.js 16 (32 route) | `cd frontend && npm run build` | 8,54 s |
| 6. Khởi động Uvicorn & kiểm `/health` `200 OK` | `uvicorn app.main:app` + `GET /health` | 1,95 s |
| **Tổng cộng** | *(chưa gồm thời gian tải mạng `pip install` / `npm ci`)* | **18,84 s (0,31 phút)** |

Ngay cả khi cộng thêm thời gian tải gói `pip install -r requirements.txt` và `npm ci` trên kết nối mạng phổ thông (~1–3 phút), tổng thời gian cài đặt hoàn toàn nằm trong ngưỡng **SC6 <= 10 phút**.

---

## 5. Kiểm chứng MediaRecorder HTTPS & Tải tệp ghi âm

- **Bắt buộc HTTPS (`MediaRecorder`):** Trình duyệt chỉ cấp `navigator.mediaDevices.getUserMedia()` và `MediaRecorder` trong *secure context* (`https://` hoặc `localhost`). Cấu hình `nginx/nginx.conf` (SSL `:443`, chuyển hướng `:80 -> :443`, `client_max_body_size 210m`) kết hợp `docker-compose.staging.yml` (`NEXT_PUBLIC_API_URL=""` same-origin) đảm bảo cookie phiên và `MediaRecorder` hoạt động cùng origin HTTPS không lỗi mixed-content. Với thử nghiệm LAN không dùng Docker, dùng `python scripts/run_https.py`.
- **Fallback tải tệp & bảo vệ BR10 (đã kiểm chứng tự động trong `pytest`):**
  - `POST /api/speaking/{lesson_id}/upload` & `/speaking/{lesson_id}/upload`: chấp nhận `.webm/.ogg/.mp3/.m4a/.wav`, chặn file `> 10 MB` (`422`), chặn định dạng lạ như `.exe` (`422`).
  - Phân quyền NFR3: chỉ học sinh chính chủ và giáo viên lớp đó nghe được audio (`200`); quản trị, học sinh khác, giáo viên lớp khác bị chặn (`403`).
  - BR10 tự xoá: học sinh xoá audio qua `DELETE /api/speaking/submissions/{id}/audio` (`200`, ghi audit `audio_delete`, ẩn `<audio>` thay bằng thông báo chính sách lưu trữ) và job `purge_old_audio()` xoá file quá hạn `150` ngày.