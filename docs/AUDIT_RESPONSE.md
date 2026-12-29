# Nhật ký xử lý audit độc lập RC2 → bản sau audit

Nguồn audit duy nhất cho RC2: [Codex audit](codex://threads/01a2b333-77d7-78e0-b3fe-20bb1bb4c3ca?hostId=local). RC2: `1cfd168816f77d85df75c0a9ba661a9e219924d6` / tree `83168f1030c77d7f48088a59c4cc2d2584cc7f14`. Auditor kết luận đủ điều kiện cho demo cô lập, không đạt ký nghiệm thu đầy đủ. Mọi sửa ở đây do Dot thực hiện, không dùng thêm Codex. Không coi kết luận audit RC2 là chứng nhận code mới.

| Mã phát hiện | Sửa / bằng chứng | Giới hạn còn lại |
|---|---|---|
| P1-01 BR9 | `services/ownership.py` chia sẻ kiểm lớp của chính assignment + enrollment đang hoạt động. Hàng đợi viết/nói/placement, chi tiết, audio, báo cáo JSON/Jinja đều kiểm. Báo cáo GV chỉ lấy dữ liệu bài và giây ghi ở lớp đó. Test `test_audit_followup.py` chuyển lớp. | Video học liệu dùng chung theo khối, không phải hồ sơ HS; VideoProgress cũ chưa gắn lớp nên không đưa vào report GV có scope. |
| P1-02 BR3 | Duyệt chỉ bool thật; `parent.current_school/valid_approval` thống nhất quyền PH, HS, GV đang hoạt động và GV duyệt đang phụ trách. Tuần, inbox và dashboard áp chung. Rời lớp chuyển lại chờ duyệt, khóa tài khoản loại khỏi báo cáo. | Không thu hồi email đã gửi; chuyển lớp ngoài nghiệp vụ app cần xét lại và duyệt, không mở quyền thủ công. |
| P1-03 kiểu bài | Queue viết chỉ viết, nói chỉ nói, placement chỉ placement; service/router không dùng chấm kiểu khác. | Hồi quy thông thường, không kiểm thử xâm nhập. |
| P1-04 học kỳ | Lọc queue theo SCHOOL_TERM, grade/reopen cũ phải từ chối; không cập nhật CEFR của trường hợp cũ. Hồ sơ không có term không tự suy diễn. | Lịch trường do chủ hệ thống phê duyệt và phân kỳ dữ liệu cũ. |
| P2-05 F2 | Bảng login_history chỉ lưu user_id + thời điểm login thành công; admin xem tối đa 20 lần trong 90 ngày. Dọn trên lần login và job tuần. | Không tự khôi phục đăng nhập lịch sử trước migration; không ghi IP, thiết bị, mã phiên hoặc mật khẩu; không tuyên bố audit mọi lần thất bại. |
| P2-06 | Xóa toàn bộ cặp ParentLink và mã mời còn tồn tại, kể cả legacy duplicate; test duplicate unlink. | DB thật không được mở. |
| P2-07 | Mọi câu của từng phần trong mẫu số, kể cả không trả lời. API/server từ chối bài viết trống. | Câu chưa có snapshot là phiên bản lịch sử không thể chứng thực. |
| P2-08 | Điểm kỹ năng từ câu cụ thể của snapshot (late penalty), không gán tất cả vào skill bài học; gợi ý lấy kỹ năng điểm thấp. | Đề lịch sử không có snapshot: fallback hạn chế; không suy diễn điểm phần không có đáp án/bằng chứng. |
| P2-09 | Tổng bài nộp là COUNT, không giới hạn 12 dòng gần đây. Báo cáo lớp đếm bài nộp kể cả chờ chấm, điểm chỉ graded. StudyEvent lưu class_id, không lấy phút lịch sử toàn tài khoản. | Giờ cũ không đủ căn cứ chia lớp được giữ ở báo cáo cá nhân, không tự đổ sang lớp mới. |
| P2-10 | Mở lại xóa final/teacher/CEFR tạm và rubric; aggregate chỉ graded, không tính status reopened. | Lịch sử và weekly vẫn có nhiều lần chấm hợp lệ; chưa chọn chính sách gộp lần tốt nhất/last attempt nếu Word không định nghĩa. |
| P2-11 | Sự kiện tiến độ gắn id một lần; trùng id cập nhật tổng đúng một lần, UI retry giữ nguyên payload/id. | Legacy request thiếu ID chỉ tương thích cộng dồn; chưa cam kết lưu offline qua đóng tab/crash hoặc exactly-once giữa nhiều thiết bị. |
| P2-12 | Bài nộp mới lưu nội dung, lựa chọn, giải thích, đáp án, kỹ năng của câu ngay lúc chấm; review dùng snapshot. Placement mới cũng lưu snapshot. | Dữ liệu trước upgrade không có bản gốc; tuyệt đối không chứng nhận câu lịch sử từ nội dung cập nhật. |
| P2-13 | Giới hạn đọc 5MB + reject 413 ở JSON import endpoint; giữ giá trị số 0 không xem là ô trống. | Chưa chạy import tải đồng thời staging. |
| P2-14 | Xóa thất bại trả lỗi, giữ audio reference, dọn thất bại có count + cảnh báo; retry được. | Không thử bucket thật hay lỗi quyền filesystem ngoài fixture. |
| BR1/BR2 concurrent | Validate email ở server cho cả API/Jinja/admin; mô hình unique index cho active student, migration lịch sử xung đột chuyển review hết, không tự chọn lớp. PostgreSQL/SQLite serialize placement creation theo Class và nộp theo User. | Chưa stress concurrent PostgreSQL; SQL cục bộ không chứng minh tính năng tải production. Một môn English, đổi kỳ theo cấu hình trường. |
| UAT mô tả | `local_acceptance.py` fixture loopback, không đụng DB cũ; cập nhật mô tả script tránh hướng dẫn xóa DB. | SC1/3/4/5/6 và NFR thực địa vẫn cần phê duyệt và kiểm độc lập tiếp. |

## Kế hoạch migration và rollback (không chạy tự động trên dữ liệu thật)

- 0008_audit_controls thêm bảng login_history, study_events và question_snapshot nullable; giữ đầy đủ các dòng ghi danh bị mâu thuẫn chuyển status review. Không tự gán lesson/class/học kỳ dữ liệu cũ. Một lớp active cho mỗi HS trong MVP tiếng Anh; khi xác minh danh sách thì chọn lớp thật bằng quy trình chủ trường duyệt.
- Trước cutover: thử migration trên bản backup riêng được phép, kiểm khoá BR2, báo cáo/consent. Giữ backup chỉ truy cập nội bộ. Nếu lỗi: dừng dịch vụ, rollback bằng khôi phục snapshot + đúng phiên bản code trước cutover. Không downgrade trực tiếp DB vận hành để làm mất login_history hoặc study_events; tuyệt đối không tự bật lại quyền PH lịch sử.
- RC2 đã audit giữ nguyên. Bản mới đáp ứng các hồi quy cục bộ ghi trong manifest/log, nhưng chưa audit lại, chưa ký SC5 và chưa triển khai.
