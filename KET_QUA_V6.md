# Kết quả xây dựng và kiểm thử EnglishHub V6

Ngày hoàn tất: 2026-12-30  
Thư mục dự án: `e:\Project\DATTHT\elearning-v6` (nhánh cục bộ `feat/v6`, phân nhánh từ `origin/main` commit `5a5299e` — **chưa đẩy lên GitHub**).

## 1. Phạm vi tích hợp V6 (V5 + PR #11–#19 theo phương án đề xuất, giữ PR #15)

| Nguồn | Nội dung tích hợp | Trạng thái xử lý xung đột |
|---|---|---|
| **V5** | 4 Unit học liệu SGK (320 câu hỏi, 4 dạng tương tác `mcq`/`true_false`/`fill_blank`/`matching`, 148 mục từ vựng kèm IPA & trọng âm) | Giữ nguyên, tương thích hoàn toàn với ngân hàng đề độc lập |
| **V5** | Công nhận tự luyện đạt ≥ 8/10 làm lượt đầu tiên (`accept_practice`, `credited_from_id`, `credit_candidates`) | Giữ nguyên cho bài từ thư viện Unit; chặn gọn (HTTP 422) nếu bật trên bài tự soạn độc lập (`lesson_id=None`) |
| **V5** | Email phụ huynh 3 bước (không cần tài khoản phụ huynh), gỡ bỏ hoàn toàn kiểm tra đầu vào (`/placement`), tài khoản phụ huynh cũ (`/parent`, `/teacher/parents`) và huy hiệu (`/badges`, `cefr`) | Giữ nguyên mô hình 3 vai trò đăng nhập (Học sinh, Giáo viên, Quản trị) |
| **V5** | Dừng âm thanh/video/TTS ngay khi rời trang (`pauseOnExit` + `Nav.tsx`), gỡ `cacheComponents`/`partialPrefetching` sửa dứt điểm `Cannot close a CLOSED writable stream` | Áp dụng cho cả route mới `/assignments/[id]/practice` (đã bỏ `export const instant = false`) |
| **PR #11** | Giáo viên tự soạn câu hỏi độc lập (`lesson_id=None`), tải file nghe riêng (`/api/teacher/classes/{id}/assignment-audio`) & phát an toàn (`/api/assignments/{id}/audio`), trang làm bài `/assignments/[id]/practice` | Gộp thành giao diện **2 nguồn bài tập** trong `composer.tsx`: *Từ thư viện Unit* và *Tự soạn bài tập* |
| **PR #12** | Nhập câu hỏi hàng loạt từ tệp `.txt` (`questionImport.ts`, `AuthoredQuestions.tsx`) | Giữ nguyên và kiểm thử E2E trực tiếp trên trình duyệt |
| **PR #13** | 5 loại bài giao (`practice`, `listening`, `reading`, `writing`, `speaking`), `QUIZ_KINDS = ("practice", "listening", "reading")` | Đồng bộ tại `models/work.py`, `services/assignments.py`, `services/report.py`, `lib/assignments.ts`, `assignments/page.tsx`, `teacher/classes/assignments.tsx` |
| **PR #14** | Hiển thị học liệu theo đúng loại bài giao (Nghe → chỉ audio, Đọc → chỉ đoạn đọc, Trắc nghiệm → theo kỹ năng câu hỏi) | Giữ nguyên trong `services/practice.py`, `composer.tsx` và `PracticeView.tsx` |
| **PR #15 (Giữ theo yêu cầu)** | **Khoá xem lại bài & đáp án của bài được giao cho tới khi dùng hết lượt làm** (`Assignment.review_after_last_attempt`) | Đã đóng lỗ hổng lộ `wrong_question_ids`, chặn xem lén qua tự luyện & `retry-check` khi bài giao cùng bài học còn lượt, và áp dụng đồng nhất cho cả lượt công nhận từ tự luyện (còn lượt → vẫn khoá review; hết lượt → mở đầy đủ) |
| **PR #16** | Bắt buộc nhập lại mật khẩu khớp (`password_confirmation`) khi đăng ký học sinh | Áp dụng tại `/api/auth/register`, `/auth/register`, `frontend/app/register/page.tsx` (không khôi phục đăng ký phụ huynh cũ) |
| **PR #17** | Vòng tròn tiến độ `ProgressRing` trên trang `/units` | Gộp sạch lên thẻ Unit của V5 (chỉ dùng 1 chỉ báo tiến độ, bỏ thanh tiến độ trùng lặp) |
| **PR #18, #19** | Biểu mẫu mời phụ huynh cũ và huỷ liên kết tài khoản phụ huynh cũ | **Loại bỏ** theo kiến trúc V5 (giữ tương thích cột/service `legacy_approved` trong migration `0005` để không gãy dữ liệu lịch sử) |

## 2. Chuỗi Migration cơ sở dữ liệu (1 nhánh tuyến tính duy nhất)

```text
0001_initial_schema → ... → 0010_teacher_questions (origin/main)
  → 0011_v4_curriculum_family (idempotent: học liệu V4 + bảng liên hệ gia đình & báo cáo tháng)
  → 0012_practice_credit (idempotent: submissions.practice_materials, submissions.credited_from_id)
```

Kiểm chứng bằng `python scripts/check_candidate_migrations.py`:
- Nâng cấp lịch sử `0004_practice_content → 0012_practice_credit` (và chạy lặp idempotent lần 2): **PASS**
- Nâng cấp trực tiếp từ `origin/main` (`0010_teacher_questions → 0012_practice_credit`): **PASS**
- Cài mới SQLite sạch lên `0012_practice_credit`: **PASS**

## 3. Kết quả kiểm thử tự động đã đo thực tế

| Hạng mục kiểm thử | Lệnh thực thi | Kết quả | Bằng chứng |
|---|---|---|---|
| Backend pytest + Coverage (NFR ≥ 80%) | `python -m pytest --cov=app --cov-fail-under=80 -q` | **241 passed, 0 failed, 1 skipped** · Coverage **81.06%** | `evidence/pytest.log` |
| Migration Alembic (3 kịch bản) | `python scripts/check_candidate_migrations.py` | **3/3 PASS** (`head = 0012_practice_credit`) | Log terminal |
| Giới hạn kích thước tệp NFR5 (≤ 500 dòng) | Quét `app/**/*.py` | **0 tệp > 500 dòng** | Log terminal |
| Frontend Unit Tests (i18n + TXT import) | `npm --prefix frontend run test:messages` | **8/8 PASS** (6 `messages` + 2 `questionImport`) | Log terminal |
| TypeScript Typecheck | `npx tsc --noEmit` | **0 lỗi** | Log terminal |
| Hallmark Anti-Slop Gate | `sloplint.mjs --genre editorial --scope app frontend` | **0 FAIL, 0 REFLEX** (4 WARN nhẹ trên 56 tệp) | Log terminal |
| Chạy thử `next dev` thực tế trên Chromium | `check_next_dev_v6.py` | **0** lỗi stream (`Cannot close a CLOSED writable stream`), **0** `pageerror`/hydration, `AUDIO_PAUSED_AFTER_DEV_NAV=true` | Log terminal |
| Build production Next.js | `npm --prefix frontend run build` | **31/31 route PASS** (kèm `/assignments/[id]/practice`) | Log terminal |
| Chromium E2E — Đa ngôn ngữ, PR #15/#16/#17 | `local_acceptance.py --only both` | **8/8 PASS** | `evidence/browser.log` |
| Chromium E2E — Hồi quy V3 & Mobile 360px | `local_acceptance.py --only v3` | **4/4 PASS** | `evidence/v3-ui.log` |
| Chromium E2E — V4/V5/V6 (4 dạng bài, IPA, gia đình 3 bước, dừng audio, công nhận tự luyện, tự soạn TXT + PR #15) | `local_acceptance.py --only v4` | **4/4 PASS** | `evidence/v4-e2e.log` |
| HTTP UAT toàn hệ thống | `scripts/run_uat.py` (qua `local_acceptance.py`) | **40/40 PASS** | `evidence/http-uat.log`, `evidence/uat.md` |

Tổng cộng: **241** backend tests + **8** frontend unit tests + **16** Chromium E2E tests + **40** HTTP UAT checks đều **PASS** (0 lỗi).
