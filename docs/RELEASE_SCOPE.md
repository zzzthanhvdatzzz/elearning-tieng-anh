# Đối chiếu đặc tả • bản ứng viên cục bộ Nhóm 05

Căn cứ: Word do chủ dự án chỉ định tại E:\Project\DATTHT\Nhom05_DATHHT.docx (đọc tại chỗ; không đi kèm gói bàn giao); repo main ở commit 402bc7783861d3f1e3c6fda0f2ff821769530196. BUILD_PLAN.md, báo cáo UAT và log trong repo là tài liệu lịch sử, không phải kết quả của bản này. Gói bằng chứng bên ngoài source chứa mã băm và log lần chạy thực tế. Không triển khai hoặc gửi dữ liệu ngoài máy.

| Mã | Điểm đối chiếu | Nơi kiểm | Phạm vi / điều kiện |
|---|---|---|---|
| F1 / US1 | Đăng ký bằng email + mã lớp, cookie phiên, đăng nhập/đăng xuất | `routers/auth.py`, `routers/api.py`; `test_auth`, `test_api`; UAT ST-01/02. | Đã thử trên tài khoản giả; không dùng tài khoản trường. |
| F2 / US2 | Quản trị tài khoản, vai trò chính/phụ, khoá phiên và nhật ký | `services/security.py`, `services/audit.py`, `test_account`, `test_admin`, `test_r1_gaps`. | Phân biệt nhật ký quản trị với lịch sử mọi lần đăng nhập; không xác nhận lịch sử cơ sở thật. |
| F3 / US3 | Học sinh tạo mã, phụ huynh nhập mã, GV duyệt; huỷ thì hết quyền | `parent_invitations`, `api_parent_invitations`, migration 0005; `test_parent_consent`, `test_parent`; UAT PH/Chromium. | Mã một lần 24h gắn đúng tài khoản; không có mã/đã thu hồi/hết hạn không được đọc. Giữ liên kết cũ đã duyệt khi còn đủ điều kiện truy cập trường học. Yêu cầu cũ chưa duyệt cần mã mới. |
| F4 / US4 | 25 câu + bài viết, điểm thành phần và xác nhận CEFR | `services/placement.py`, `services/scoring.py`, `test_placement`, `test_r1_gaps`, kiểm thử trình duyệt. | Có F4 trong Word hiện tại. Đã kiểm hai khoá kỳ độc lập và chuyển lớp trong cùng kỳ; lịch/mốc thực của trường vẫn cần chủ hệ thống đặt. |
| F5 / US5 | Lộ trình theo lớp, đánh dấu xong, gợi ý theo kỹ năng | `services/learning.py`, `test_learning`, `test_class_revision`. | Ưu tiên kỹ năng có điểm thấp nhất còn bài chưa học, hoà điểm có thứ tự ổn định; không có điểm dùng thứ tự chương trình. |
| F6 / US6 | Nghe/đọc, transcript, tiến độ phần bài | `services/learning.py`, `LessonView.tsx`, `templates/lesson.html`, migration 0006; `test_class_revision`, `test_content_pack`. | Ước tính giây khi tab hiển thị theo phần ở giữa màn hình, không suy đoán mức chú ý. Không bịa phân bổ thời gian cũ; máy thật cần xác nhận. |
| F7 / US7 | Thu âm/tải file, nghe trước, nộp | `services/speaking.py`, `services/storage.py`, `test_speaking`, `test_cloud_storage`. | Quyền mic Chrome Android và chất lượng âm học cần người thử trên thiết bị thật. |
| F8 / US8 | Viết, đếm từ, lưu nháp, chốt bài | `services/writing.py`, `frontend/app/writing`, `test_writing`, `test_assignment_identity`. | Phân biệt autosave ở trình duyệt với bản nộp server. |
| F9 / US9 | Câu luyện, chấm điểm, giải thích | `services/practice.py`, `test_practice`, `test_scoring`, UAT ST-07/08. | Tập câu được giao, điểm và đáp án sau nộp dùng cùng thứ tự; thời gian cục bộ không phải tải 200 người dùng. |
| F10 / US10 | Tạo lớp, mã tham gia, ghi danh theo danh sách | `services/classes.py`, `api_class_revision.py`, `test_classes`, `test_class_revision`. | Đã thử 22 email giả; dòng lỗi trả số dòng; quay lại lớp cũ giữ đúng bản ghi. |
| F11 / US11 | Giao cả bài hoặc chọn câu, hạn VN, lượt làm, thông báo | `services/assignments.py`, `api_class_revision.py`, `QuestionPicker`, `test_assignment_identity`, `test_class_revision`. | Gia hạn trần lượt của **cả lớp** (không tự thay hạn nộp/điểm), kiểm ở máy chủ. |
| F12 / US12 | Rubric 4 tiêu chí, nhận xét, trả bài | `services/grading.py`, `test_grade_notify`, `test_speaking_grading`; UAT GV-05/06. | Chỉ giáo viên phụ trách. UAT mô phỏng không chứng minh giáo viên thật chấm trong 72h. |
| F13 / US13 | Báo cáo cá nhân, thời gian theo tuần, điểm kỹ năng | `services/report.py`, `test_report`, `test_weekly_reporting`, `test_class_revision`. | Điểm phần nói tính đúng loại, lấy kỹ năng thấp nhất theo điểm thay vì chữ cái. |
| F14 / US14 | Báo cáo lớp từng bài, học sinh cần hỗ trợ, CSV/email tuần | `services/report.py`, `jobs/weekly_email.py`, `test_export_backup`, `test_smtp`, `test_class_revision`. | Lớp không có HS: % không xác định; SMTP giả và ghi email cục bộ, không gửi thật. |
| F15 / US15 | Quản trị Unit/bài/câu hỏi, import lỗi theo dòng | `services/admin_content.py`, `routers/api_admin_content.py`, `test_admin`, `test_r1_gaps`; workbook mẫu trong repo. | Mẫu 10 cột: giữ 8 cột cũ, thêm lesson_code và qtype tuỳ chọn (không đổi định dạng legacy). Kiểm thử HTTP 240 câu giả + 2 dòng sai dưới 30s trên SQLite cục bộ; không thay cho thời gian trên máy nghiệm thu. |

**Sau audit RC2:** xem [nhật ký xử lý audit và giới hạn còn lại](AUDIT_RESPONSE.md). Không lấy kết luận audit RC2 xác nhận bản sửa sau audit.

## Quy tắc nghiệp vụ

- BR1: một vai trò chính + quyền bổ sung; email duy nhất, các ca tài khoản/quản trị.
- BR2: một lớp tiếng Anh đang hoạt động trong phạm vi demo, chặn ghi danh trùng. Không coi đó là chứng minh khoá theo nhiều môn/nhiều học kỳ đồng thời.
- BR3/BR9: đồng ý từ học sinh + đúng phụ huynh + GV hiện phụ trách; `test_parent_consent.py`. Liên kết đã duyệt trước nâng cấp giữ quyền theo kiểm tra lớp và tài khoản hiện tại. Huỷ không thu hồi email đã gửi ra khỏi hệ thống.
- BR4: chặn nộp lại theo học sinh và khoá kỳ (kể cả chuyển lớp); GV mở lại có lý do. Hạ tầng đặt SCHOOL_TERM theo học kỳ đã phê duyệt, ví dụ 2026-HK1. Để trống hoặc có bài cũ chưa phân kỳ: bảo thủ, không tự mở lượt mới. Trường phải đối soát hồ sơ cũ, không tự quy đổi theo ngày giả định.
- BR5/BR6/BR8: `services/scoring.py`, `tests/test_scoring.py` kiểm thang 10, 0,7/0,3 khi có đủ 2 phần, phạt muộn. Điểm trắc nghiệm thuần/viết thuần dùng thành phần phù hợp.
- BR7: HS hết lượt bị chặn; GV lớp tăng **tổng** lượt của bài, lặp cùng giá trị không cấp dư; không áp dụng cho placement.
- BR10: dịch vụ lưu loại/dung lượng/tuổi và HS xoá sớm. Lịch dọn trên hạ tầng thật cần xác minh và bảo đảm cả bucket/backup theo chính sách trường.

## Kiểm chứng phi chức năng / điều kiện ký bàn giao

| Mã | Bằng chứng hợp lệ ở đây | Cổng còn mở |
|---|---|---|
| NFR1 / SC2 | HTTP UAT đo trả kết quả cục bộ, kiểm logic chấm | Staging PostgreSQL: 200 người dùng, 10 phút, p95 trang học ≤500ms, chấm 40 câu ≤300ms; không ngoại suy SQLite localhost. |
| NFR2 | health + migration DB tạm, backup/restore trên fixture | Uptime ≥99,5% 7h–21h, diễn tập RTO ≤4h và giám sát vận hành. |
| NFR3 | Phân quyền/chấp thuận, cookie, bcrypt, CSRF và kiểm định luồng ứng dụng | Cấu hình TLS, secret, quyền bucket/backup và bảo mật hạ tầng độc lập; không pentest production. |
| NFR4 | Chromium (bao gồm viewport di động mô phỏng) và kiểm thử tác vụ | WCAG 2.1 AA, bề ngang 360px, số bước và 4 thiết bị theo phụ lục; chưa đủ bằng chứng ký xác nhận. |
| NFR5 / SC6 | Ngưỡng coverage, module backend ≤500 dòng, build TypeScript và cài theo lock | Cài từ máy sạch có bấm giờ ≤10 phút, Docker/Linux CI (cron cần POSIX). |
| NFR6 | Chromium headless có phiên mới, UI VI/EN, một số viewport | Hai phiên bản gần nhất của Chrome/Edge/Firefox, Chrome Android và Safari iOS theo đặc tả. |
| NFR7 | Snapshot/khôi phục SQLite bằng fixture; audio ≤10MB, luật dọn | Backup Postgres + object storage, diễn tập RPO 24h / RTO 4h, thời hạn giữ dữ liệu do trường xác nhận. |
| SC1/3/4 | Không tạo chỉ số từ dữ liệu giả | Hai tuần thực địa: ≥80% HS hoàn thành, chấm ≤72h, ≥60% PH mở email; cần trường/PH cho phép. |
| SC5 | Hồi quy, UAT, mã và bằng chứng đóng băng | Chỉ ký “0 lỗi mức 1” sau audit độc lập đúng hash + xử lý phát hiện, không dùng kết quả cũ thay thế. |

## Cài và kiểm tra riêng (không dùng CSDL thật)

Python 3.12; Node theo workflow hoặc bản Node 24 đã thử. Tạo venv mới, cài requirements; `npm --prefix frontend ci --ignore-scripts`. Cài browser Chromium tương ứng Playwright nếu máy chưa sẵn. Dùng `DATABASE_URL` trỏ tới SQLite MỚI trước khi chạy `python -m alembic upgrade head`; nếu kiểm tra dữ liệu mẫu, dùng `python -m app.demo_data` **chỉ với DB trống riêng**. Không dùng credential demo ngoài localhost.

1. `python -m pytest -q --cov=app --cov-fail-under=80` (POSIX cron riêng; không bật job thật).
2. Build Next với `NEXT_TELEMETRY_DISABLED=1`, `BACKEND_URL=http://127.0.0.1:18765`, `npm --prefix frontend run build`; chạy `npm --prefix frontend run test:messages`.
3. `python scripts/local_acceptance.py --out <thư_mục_bằng_chứng_mới>`: hai bộ dữ liệu giả tách riêng cho Chromium và HTTP UAT, cổng 18765/18766 để trống. App/Chrome không dùng hồ sơ trình duyệt của người dùng. Không gửi SMTP, không kết nối S3.
4. `python scripts/check_candidate_migrations.py`: dựng DB cũ giả rồi nâng nhiều lần; xác nhận quyền của liên kết cũ đã duyệt, giữ điểm và phân loại bài tự luyện lịch sử; dựng lại từ trống. Dùng migration Alembic, không “stamp head” thay cho nâng cấp.
5. Khi cắt sang môi trường thực, **chưa được phép**: phải backup, diễn tập khôi phục, kiểm tài khoản/SMTP/bucket, quy định học kỳ và thiết bị/tải; chỉ kích hoạt sau phê duyệt của chủ hệ thống. Việc đã có khuôn dự án không thay cho đồng ý xử lý hồ sơ trẻ em.
