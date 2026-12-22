# Bước 06 · Kiểm thử giao diện Việt–Anh

Phạm vi là giao diện và thông báo hệ thống trên Next.js cho khách, học sinh, giáo viên, phụ huynh và quản trị. Bài học, câu hỏi và lời giải được kiểm tra để bảo đảm vẫn giữ nội dung gốc.

## Kế hoạch và ca kiểm thử

| Ca | Cấp độ | Thao tác và kết quả mong đợi | Kết quả ghi nhận |
| --- | --- | --- | --- |
| 1 | Unit | Tra bản dịch ở hai ngôn ngữ, truyền tham số và đọc lựa chọn không hợp lệ. Giá trị không hợp lệ về tiếng Việt. | Đạt, 4 kiểm thử trong `npm run test:messages`. |
| 2 | Tích hợp | Gửi sai mật khẩu, sau đó đổi ngôn ngữ khi lỗi đang hiển thị. Thông báo từ FastAPI đổi theo giao diện. | Đạt trong Playwright với API thật. Nhóm pytest API, luyện tập và thông báo đạt 17 ca trên SQLite thử. |
| 3 | Hệ thống | Chọn English, đăng nhập, chuyển trang, tải lại và đăng xuất. Trình duyệt giữ lựa chọn. Trình duyệt mới dùng tiếng Việt. | Đạt trong Playwright, gồm cả ca trình duyệt mới. |
| 4 | Hệ thống | Chọn đáp án luyện tập rồi đổi ngôn ngữ. Học sinh giữ đáp án đã chọn và đọc cùng nội dung câu hỏi. | Đạt trong Playwright với dữ liệu mẫu. |
| 5 | Hệ thống | Mở thông báo đã lưu và đổi ngôn ngữ. Tiêu đề và nội dung thông báo hệ thống đổi theo giao diện. Tên bài do người dùng nhập giữ nguyên. | Thông báo huy hiệu đạt trong Playwright. Tên bài đã được xác minh qua Unit Test. |
| 6 | Hệ thống | Kiểm tra màn hình chính của bốn vai trò và bộ chọn trên màn hình rộng 390 px. | Đã kiểm tra tiêu đề trên trang học sinh, lớp giáo viên, báo cáo phụ huynh và tài khoản quản trị. Bộ chọn vừa vùng hiển thị ở 390 px. |
| 7 | UAT | Đại diện người dùng thực hiện ca 3–6 trên máy tính và điện thoại rồi ghi nhận kết quả. | Chờ người nghiệm thu thực hiện. |

## Chạy lại khi phát triển

- `npm run test:messages` trong thư mục `frontend` chạy Unit Test.
- Để chạy System Test, đặt `DATABASE_URL` trỏ đến cơ sở dữ liệu thử rồi chạy `python -m app.demo_data` ở thư mục gốc. Tạo thông báo tuần bằng `EMAIL_OUT_DIR="$(mktemp -d)" python -c 'from app.jobs.weekly_email import run_weekly; run_weekly(send=False)'`. Chạy API ở cổng `8010` với cùng cơ sở dữ liệu thử và Next.js ở cổng `3000`. Trong `frontend`, chạy `npx playwright install chromium` một lần rồi chạy `npm run test:language`. GitHub Actions tự chuẩn bị dữ liệu thử.
- Bản dựng production và kiểm tra kiểu đã đạt. Khi dựng trong sandbox Windows, dùng bản sao kiểm thử với cấu hình Next.js chạy worker bằng luồng để thay cho tiến trình con. Cấu hình ứng dụng trong repo dùng quy trình build hiện có.
- Lần chạy `npm.cmd run test:language` trong PowerShell ngoài sandbox đạt 4/4 ca Playwright. Bộ test đã được thêm vào CI và kết quả CI đang chờ.

## Báo cáo lỗi và kiểm tra lại

| Hiện tượng | Cách tái hiện | Kết quả mong đợi | Mức độ | Kết quả kiểm tra lại |
| --- | --- | --- | --- | --- |
| Thanh tiêu đề trình duyệt vẫn là tiếng Việt sau khi tải lại chế độ English. | Chọn English rồi tải lại một trang. | Tên tab và thuộc tính ngôn ngữ của trang dùng tiếng Anh. | Thấp. Nội dung chính đã chuyển ngôn ngữ. | Đã sửa và xác minh tên tab chuyển thành **Learn English Online — Group 05**, với thuộc tính ngôn ngữ `en`. |

Với lỗi mới, ghi kèm trình duyệt, phiên bản ứng dụng, kết quả thực tế, mức ảnh hưởng và mức ưu tiên. Sau khi sửa, chạy lại ca lỗi và các luồng liên quan.

## Biên bản UAT

| Vai trò | Luồng cần nghiệm thu | Trạng thái |
| --- | --- | --- |
| Học sinh | Chọn ngôn ngữ trước khi đăng nhập, mở lộ trình và đổi ngôn ngữ khi đang làm bài. | Chờ nghiệm thu |
| Giáo viên | Xem danh sách lớp, hồ sơ bài nộp và các nhãn chấm điểm ở cả hai ngôn ngữ. | Chờ nghiệm thu |
| Phụ huynh | Xem liên kết với con, báo cáo và thông báo ở cả hai ngôn ngữ. | Chờ nghiệm thu |
| Quản trị | Xem trang tài khoản, nội dung và thông báo kiểm tra dữ liệu ở cả hai ngôn ngữ. | Chờ nghiệm thu |

Người nghiệm thu ghi ngày, thiết bị, kết quả đạt hoặc chưa đạt và nhận xét sau khi thử từng luồng.
