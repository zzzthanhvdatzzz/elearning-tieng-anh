# Cập nhật kiến trúc & chức năng — đồng bộ Chương 3 & 5–8

Tài liệu này ghi **kiến trúc và chức năng thực tế hiện tại** của `EnglishHub`, dùng để đối chiếu và đồng bộ báo cáo Chương 3 cũng như các chương triển khai, kiểm thử (Bước 5–8).

## 1. Kiến trúc hệ thống thực tế

| Hạng mục | Bản thiết kế đầu | Thực tế đang chạy |
|---|---|---|
| Giao diện | Jinja2 server-side | **Next.js 16.4.6 (App Router, React 19, TypeScript, 32 route)**; FastAPI cung cấp **JSON API `/api/*`** (~138 route OpenAPI). Router HTML Jinja2 vẫn giữ làm fallback/tham chiếu |
| Số bảng CSDL | 16 bảng | **19 bảng**: bổ sung `sessions`, `audit_logs`, `video_progress`; bảng `users` thêm `extra_roles` (BR1) và `last_login_at`; bảng `lessons` thêm các cột video; bảng `submissions` thêm `text_content`, `audio_path`, `cefr_proposed`, `graded_by` |
| Migration CSDL | `create_all` | **Alembic** (`alembic.ini`, `alembic/env.py`, `0001_initial_schema.py`) hỗ trợ cả SQLite (`render_as_batch=True`) và PostgreSQL (`psycopg`), kèm `scripts/migrate_db.py` cho CSDL SQLite cũ |
| Bảo mật API | CSRF form | **CSRF double-submit cho HTML** + **header `X-Requested-With: fetch`** cho `/api/*` + CORS allowlist + kiểm soát quyền `has_role(user, ...)` (BR1) |
| Triển khai HTTPS | Một tiến trình | **Docker Compose Staging** (`docker-compose.staging.yml` + `nginx/nginx.conf`): Nginx SSL `:443` (`client_max_body_size 210m`), proxy prefix `^/(api/\|audio/\|static/\|docs\|redoc\|openapi\.json\|health)` -> `api:8000` và `/` -> `web:3000` với `NEXT_PUBLIC_API_URL=""` same-origin; hỗ trợ profile `postgres` |
| CI & Chuẩn mã nguồn | Thủ công | **`.github/workflows/ci.yml`**: tự động kiểm tra mọi file `app/*.py <= 500` dòng (NFR5), `pytest --cov-fail-under=80` (đạt **84.13%**, **188 test**; lớn nhất `app/routers/api_teacher.py` 440 dòng, `app/services/admin_content.py` 425 dòng), và `npm run build` |
| Học liệu & Media | Mẫu tối thiểu | **240 câu hỏi** biên soạn từ SGK **Global Success Lớp 8 & 10** (`app/data/sgk_content.json` + `app/content_pack.py`) + **17 file audio MP3** (`app/static/audio/*.mp3`) + ảnh tự lưu nội bộ |

## 2. Chức năng đã hoàn thiện & bổ sung so với bản thiết kế ban đầu

- **Kiểm tra đầu vào (F4/S3) & Mở lại có lý do (BR4) trên Next.js:**
  - Học sinh mới đăng ký chuyển thẳng tới `/placement`, làm 25 câu (Ngữ pháp 10, Đọc 8, Nghe 7 kèm audio `placement-listening.mp3`) + 1 bài viết.
  - Giáo viên chấm tại `/teacher/placement` & `/teacher/placement/[id]` (4 tiêu chí rubric, điều chỉnh CEFR ±1, bắt buộc nhận xét khi viết < 5,0) và có thể **mở lại lượt làm bài (`retake`) hoặc mở để chấm lại (`regrade`)** với lý do `>= 10` ký tự ghi vào `audit_logs`.
- **Quản trị tài khoản (`/admin/users`) & BR1 đa vai trò:**
  - Hiển thị cột **Đăng nhập cuối (`last_login_at`)**, đặt lại mật khẩu trực tiếp (`POST /api/admin/users/{id}/reset-password`, thu hồi phiên cũ), cấp vai trò bổ sung (`extra_roles` qua `POST /api/admin/users/{id}/roles` + `has_role()`), và sửa `toggle` truyền `actor=user` để `audit_logs` ghi đúng quản trị viên thao tác.
- **Quản trị nội dung F15 (`/admin/content` & `/admin/import`):**
  - API CRUD đầy đủ cho Unit, Bài học, Câu hỏi (`/api/admin/units*`, `/api/admin/lessons*`, `/api/admin/questions*`, kèm `PUT /admin/lessons/{id}`).
  - Chặn xoá bằng **HTTP 409 Conflict** nếu câu hỏi/bài học đang được tham chiếu ở `answers`, `assignments`, `assignment_questions` hoặc `video_progress`.
  - Màn hình `/admin/import` bổ sung nút **Tải báo cáo lỗi (.csv)** (UTF-8 BOM) khi file Excel có dòng sai.
- **Quản lý lưu trữ Audio BR10:**
  - Học sinh tự xoá bản ghi âm bài nói của mình trước hạn (`DELETE /api/speaking/submissions/{id}/audio`, ghi audit `audio_delete`).
  - Job định kỳ `app/jobs/weekly_email.py` gọi `storage.purge_old_audio(db, days=150)` để tự động xoá file quá hạn một học kỳ.
- **Nhắc hạn nộp trước 24h & Báo cáo tuần:**
  - `remind_deadlines()` trong `app/jobs/weekly_email.py` kiểm tra bài giao có `deadline` trong vòng 24 giờ tới, gửi thông báo idempotent cho học sinh chưa nộp; chạy trong background thread (mỗi 10 phút) và qua cron `0 * * * * ... --reminders` trong `scripts/install_cron.sh`.
- **Huy hiệu học tập (`badges`, `student_badges`):**
  - `app/services/badges.py` tự động xét và trao 4 huy hiệu (`first_lesson`, `placement_done`, `five_lessons`, `high_score`) khi học bài, làm trắc nghiệm hoặc được chấm đầu vào; hiển thị trên `/dashboard` và `/reports/student/[id]`.
- **Video bài giảng chống tua 2 lớp & Checkpoint 50%:**
  - Hỗ trợ link YouTube/Drive hoặc tải video (<= 200 MB, phát qua HTTP Range request).
  - Video tải lên áp dụng chặn tua client + xác thực heartbeat 10s/nhịp phía server (tối đa +20s), yêu cầu xem >= 80% thời lượng và vượt qua câu hỏi kiểm tra ở mốc 50% (`video_progress`).
- **Thông báo, Nhật ký kiểm toán, Xuất Excel & Sao lưu:**
  - Chuông thông báo `/notifications` cập nhật 30 giây/lần; `/admin/audit` ghi nhận mọi thao tác nhạy cảm (không lưu nội dung bài làm gốc); xuất bảng điểm lớp `.xlsx`/`.csv`; `scripts/backup_db.py` dùng `sqlite3.backup`.

## 3. Quy tắc nghiệp vụ đã cài trong code

| Mã | Nội dung | Nơi cài |
|---|---|---|
| BR1 | Mỗi tài khoản 1 vai trò chính + danh sách `extra_roles` bổ sung; chặn trùng email (`409`/`422`) | `services/security.py`, `routers/api_misc.py` |
| BR2 | Một học sinh chỉ thuộc một lớp đang hoạt động | `services/classes.py` |
| BR3 | Phụ huynh chỉ xem dữ liệu con sau khi giáo viên duyệt | `services/parent.py` |
| BR4 | Kiểm tra đầu vào làm 1 lần/học kỳ; giáo viên có thể mở lại có lý do >= 10 ký tự | `services/placement.py`, `routers/api_placement.py` |
| BR5 | Điểm trắc nghiệm = 10 × số đúng / tổng, làm tròn 1 chữ số | `services/scoring.py` |
| BR6 | Điểm cuối = 0,7 × tự động + 0,3 × giáo viên | `services/scoring.py`, `services/grading.py` |
| BR7 | Hết lượt làm bài thì chặn bằng **409** ở server | `services/practice.py` |
| BR8 | Nộp muộn trừ 10%/ngày, làm tròn LÊN, quá 3 ngày = 0 | `services/scoring.py` |
| BR9 | Giáo viên chỉ duyệt phụ huynh & chấm bài của học sinh lớp mình | `services/parent.py`, `services/grading.py` |
| BR10 | Học sinh tự xoá audio trước hạn; job dọn audio quá 150 ngày | `services/speaking.py`, `services/storage.py`, `jobs/weekly_email.py` |

## 4. Cấu hình gửi email thật cho phụ huynh

Job `app/jobs/weekly_email.py` chạy hằng tuần (và nhắc hạn 24h mỗi 10 phút / theo cron). Mặc định ghi `.eml` vào `data/out/weekly/`. Muốn gửi qua SMTP thật:

```bash
export SMTP_HOST=smtp.gmail.com
export SMTP_PORT=587
export SMTP_USER=<email>
export SMTP_PASS=<mật khẩu ứng dụng 16 ký tự>
export SMTP_FROM="EnglishHub <email>"
```

## 5. Phạm vi CHƯA làm (nói rõ để không hứa quá)

1. **Chấm nói tự động bằng AI (ASR):** chưa triển khai (cần dịch vụ nhận dạng giọng nói và bộ chấm phát âm chuyên biệt); ghi là hướng phát triển.
2. **Xuất PDF trực tiếp từ server:** hiện hỗ trợ xuất Excel (`.xlsx`) và CSV (`.csv`); PDF dùng chức năng In của trình duyệt.
3. **UAT trực tiếp với giáo viên/học sinh tại trường & đo tải trên cụm PostgreSQL thật:** mới hoàn thành UAT tự động 39/39 kịch bản và đo hiệu năng Locust trên máy cục bộ (`docs/PERF_REPORT.md`).

## 6. Lệnh vận hành nhanh

```bash
python -m alembic upgrade head                 # khởi tạo/nâng cấp CSDL 19 bảng
python -m app.seed && python -m app.content_pack && python -m app.demo_data
python scripts/check_backend.py                # kiểm tra 138 route & 19/19 bảng
python -m pytest --cov=app --cov-report=term-missing --cov-fail-under=80
bash scripts/install_cron.sh                   # cài 3 lịch cron (tuần, nhắc hạn, backup)
```