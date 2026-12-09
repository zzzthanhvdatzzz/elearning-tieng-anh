# Báo cáo kiểm thử hệ thống (bản chạy thật — không điền tay)

| Mục | Giá trị |
|---|---|
| Ngày chạy | 09/12/2026 |
| Lệnh kiểm thử & độ phủ | `python -m pytest --cov=app --cov-report=term-missing` |
| Kết quả pytest | **188 passed, 0 failed** (`161,68 giây` / `2 phút 41 giây`) |
| Độ phủ mã nguồn (NFR5) | **84.13%** (`4.019 statements, 638 missed`, vượt ngưỡng `>= 80%`) |
| Môi trường | Python 3.12.0, SQLite, `DISABLE_JOBS=1` (Windows 11) |
| Build giao diện | `cd frontend && npm run build` (Next.js 16.4.6 Turbopack) — thành công trong **8,54s**, **32 route** |
| UAT tự động | `scripts/run_uat.py` — **39/39 PASS** |
| Kiểm route + CSDL | `scripts/check_backend.py` — **138 route** đủ, **19/19 bảng** |
| Migration Alembic | `alembic upgrade head` (`0001_initial_schema`) — tạo đủ **19/19 bảng** (gồm `users.extra_roles`) |
| Đo hiệu năng Locust & NFR1 | Chấm 40 câu: **p50 = 9,77 ms · p95 = 12,49 ms** (DB/ORM); 200 user cục bộ xem `docs/PERF_REPORT.md` |
| Thời gian cài mới (SC6) | **18,84 giây (0,31 phút)** (migrate + seed + content_pack + demo_data + `npm run build` + health) |

## 1. Phân bố test theo nhóm chức năng (188 test)

| File | Số test | Phủ yêu cầu |
|---|---:|---|
| `test_acceptance_e2e.py` | 6 | E2E chấp nhận R1/M1+M2: Placement S3 + BR4 reopen, Admin Users + BR1, BR10 audio self-delete + purge, F15 CRUD + 409 FK guard, Badges + nhắc hạn 24h |
| `test_account.py` | 5 | Tự đổi mật khẩu (huỷ phiên khác), phân trang tài khoản |
| `test_admin.py` | 9 | F2/F15: tạo/khoá/mật khẩu, import Excel bỏ dòng lỗi |
| `test_api.py` | 5 | Lớp JSON cho Next.js: 401, CSRF header, không lộ đáp án |
| `test_assignment_flow.py` | 5 | Bài giao áp dụng thật (hạn + số lượt), BR8 nộp muộn |
| `test_auth.py` | 9 | F1 đăng ký/đăng nhập/phiên, CSRF, 8 giờ, thu hồi phiên |
| `test_classes.py` | 9 | F10/F11: mã lớp 6 ký tự, BR2, giao bài, deadline quá khứ |
| `test_content_pack.py` | 5 | R2 học liệu SGK Global Success: 4 Unit, 24 bài, 240 câu hỏi, cân bằng đáp án A/B/C/D, 17 file MP3 HTTP 200, nâng cấp idempotent giữ nguyên FK/video |
| `test_export_backup.py` | 5 | Xuất Excel bảng điểm, sao lưu/khôi phục CSDL, lọc hàng đợi |
| `test_grade_notify.py` | 2 | Chấm qua API -> học sinh nhận thông báo + thấy điểm; chấm lại bị chặn |
| `test_learning.py` | 9 | F5/F6: lộ trình, chặn bài khối khác, cộng dồn giây, kẹp 100% |
| `test_notify.py` | 4 | Thông báo: giao bài, chấm bài, duyệt phụ huynh, cách ly người dùng |
| `test_parent.py` | 7 | F3: liên kết, duyệt, BR3, huỷ liên kết, job tuần idempotent |
| `test_parent_api.py` | 2 | Hàng đợi duyệt phụ huynh trên API JSON |
| `test_placement.py` | 7 | F4/UC-03: 25 câu, chấm, chờ chấm, BR4, phân quyền giáo viên |
| `test_practice.py` | 8 | F9: chấm ngay, không lộ đáp án, BR7 chặn lượt 4 ở server |
| `test_r1_gaps.py` | 13 | API Placement S3 + BR4 reopen, `actor=user` audit, reset-password, BR1 `extra_roles`, BR10 self-delete & `purge_old_audio`, nhắc hạn 24h, F15 CRUD + `PUT /admin/lessons/{id}` + 409 FK guard, Badges, `check_backend` route parity, `migrate_db` |
| `test_report.py` | 7 | F13/F14: báo cáo học sinh/lớp, CSV, phân quyền |
| `test_scoring.py` | 18 | BR5, BR6, BR8, ngưỡng CEFR, rubric (đơn vị, không cần server) |
| `test_smtp.py` | 3 | Gửi email thật (SMTP giả lập): gọi send_message, lỗi ghi `failed` |
| `test_speaking.py` | 8 | F7: tải file, chặn 10 MB, chặn định dạng, quyền nghe audio (NFR3) |
| `test_speaking_grading.py` | 5 | F7 (nửa còn lại): hàng đợi bài nói, nghe audio, chấm, mở lại bài |
| `test_theme_sync.py` | 4 | CSS Jinja khớp bản Next, không hotlink ảnh ngoài, ảnh tồn tại |
| `test_video.py` | 8 | Video: link YouTube/Drive, tải file, phân quyền khối, xoá |
| `test_video_checkpoint.py` | 5 | Câu hỏi kiểm tra mốc 50%: sai chưa hoàn thành, đúng mới xong, không lộ đáp án |
| `test_video_progress.py` | 7 | Chống tua + chống bắn request liên tục, ngưỡng 80%, cách ly |
| `test_video_report.py` | 5 | Video nối vào dashboard + báo cáo học sinh/phụ huynh |
| `test_writing.py` | 8 | F8 + F12: nháp, đếm từ, rubric, bắt buộc nhận xét khi < 5,0 |
| **Tổng** | **188** | **84.13% statement coverage (`4.019 stmts, 638 missed`)** |

## 2. Kiểm chứng kỹ thuật, hiệu năng & UAT đã chạy thật

| Việc | Cách kiểm | Kết quả thật |
|---|---|---|
| UAT HTTP tự động | `python scripts/run_uat.py` | **39/39 PASS** (`ST-07b`: `46 ms`, `ST-08`: `[200, 200, 409, 409]`, `QT-04`: `added=2, errors=1`) |
| Kiểm route & CSDL | `python scripts/check_backend.py` | **138 route**, đủ toàn bộ endpoint Next.js, **19/19 bảng** |
| Alembic migration | `alembic upgrade head` trên SQLite trắng + `downgrade base` + `upgrade head` | Tạo đủ **19/19 bảng**, gồm `users.extra_roles` & `users.last_login_at` |
| Chấm 40 câu (NFR1) | Benchmark service + DB/ORM `submit_practice` (40 câu) | Service thuần: **p50 = 0,01 ms**; DB/ORM: **p50 = 9,77 ms · p95 = 12,49 ms · max = 23,97 ms** (`<= 300 ms`) |
| Locust 200 user | `locust -f scripts/locustfile.py --headless -u 200 ...` | Xem chi tiết trong `docs/PERF_REPORT.md` (50 user: **p50 = 20 ms, 56,54 RPS**; 200 user cục bộ 1 worker + SQLite: p95 = 1.100–1.700 ms do `QueuePool`/SQLite lock, cần PostgreSQL + multi-worker) |
| Cài mới SC6 | Đo từng bước từ DB trắng + `npm run build` + `/health` | **18,84 s (0,31 phút)** (`<= 10 phút`) |
| CI Workflow | `.github/workflows/ci.yml` | Kiểm tra `app/*.py <= 500` dòng (NFR5), `pytest --cov-fail-under=80`, `npm run build` |
| Audio SGK & Placement | `app/content_pack.py` + `app/static/audio/*.mp3` | **17 file MP3** phục vụ HTTP 200, **240 câu hỏi** chuẩn SGK Global Success 8 & 10 |

## 3. Lỗi thật đã phát hiện và sửa trong quá trình kiểm thử

1. Fixture dùng chung cookie jar -> phiên giáo viên đè học sinh (sửa `client_for`).
2. Route CSV `/{class_id}.csv` bị khớp `int` -> 422; đổi sang `/{id}/export.csv`.
3. `POST /api/teacher/classes` 405 và `/api/auth/register-parent` 404 -> bổ sung endpoint.
4. Hàng đợi duyệt phụ huynh **500** vì dùng `link.created_at` (cột thật là `requested_at`).
5. `_weekly()` lấy mốc 00:00 hôm nay -> hoạt động trong ngày bị loại khỏi tuần hiện tại.
6. Bài giao của giáo viên **không** áp dụng hạn/số lượt (học sinh làm trên assignment tự sinh).
7. Chấm thiếu tiêu chí tự điền **0** -> bài bị trừ điểm âm thầm; nay trả 422 kèm tên tiêu chí.
8. Xuất Excel với tên lớp tiếng Việt -> `UnicodeEncodeError` (header latin-1); sửa theo RFC 5987.
9. Bảng `audit_logs` thiếu trên CSDL cũ -> trang Nhật ký 500 (`create_all` không thêm cột/bảng).
10. Route chết `@app.get("/placement")` trong `app/main.py` che mất router placement thật; `POST /api/admin/users/{id}/toggle` thiếu truyền `actor=user` vào audit log; chấm lại placement gây lỗi trùng `uq_rubric` (đã sửa xoá `RubricScore` cũ trước khi ghi mới).
11. Học liệu `content_pack.py` trước đây sinh lặp câu `"Từ X có nghĩa là gì?"` và sai tên Unit lớp 8 (`Local Environment`, `Shopping`) -> đã biên soạn lại 240 câu hỏi chuẩn SGK Global Success 8 & 10 kèm 17 file MP3.

## 4. CHƯA kiểm thử được trên hạ tầng hiện tại (nói rõ để không nhận là đã làm)

1. **Ghi âm bằng micro trên thiết bị điện thoại thật** — mới kiểm thử đầy đủ API upload/validation/phân quyền/xoá audio (BR10) qua `pytest` và cấu hình HTTPS Nginx (`nginx/nginx.conf` + `docker-compose.staging.yml`).
2. **Đo tải 200 user trên cụm PostgreSQL + multi-worker thật** — máy kiểm thử cục bộ chưa cài Docker/Nginx/PostgreSQL nên chỉ chạy được Locust trên 1 worker + SQLite (`docs/PERF_REPORT.md`).
3. **UAT với giáo viên và học sinh thật tại trường** — mới chạy 39 kịch bản HTTP tự động và 188 test tự động.
4. **Chấm nói tự động bằng AI (ASR)** — chưa triển khai trong phạm vi đồ án, ghi là hướng phát triển.

## 5. Cách tái lập

```bash
python -m alembic upgrade head
python -m app.seed
python -m app.content_pack
python -m app.demo_data
python -m pytest --cov=app --cov-report=term-missing --cov-fail-under=80
cd frontend && npm ci && npm run build
python scripts/check_backend.py
python scripts/run_uat.py
```