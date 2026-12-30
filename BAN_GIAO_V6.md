# Hướng dẫn bàn giao & kiểm tra EnglishHub V6 (cục bộ)

Bản **V6** nằm độc lập tại `e:\Project\DATTHT\elearning-v6` (nhánh git cục bộ `feat/v6`, chưa đẩy lên GitHub để kiểm tra trước). Các bản cũ (`elearning-tieng-anh`, V3, V4, V5) được giữ nguyên vẹn.

## 1. Khởi chạy nhanh để kiểm tra giao diện

Nhấp đúp tệp `start-web.cmd` trong thư mục `elearning-v6` (hoặc chạy trong CMD/PowerShell):

```powershell
cd e:\Project\DATTHT\elearning-v6
.\start-web.cmd
```

Script tự động:
1. Tạo/nâng cấp CSDL cục bộ `data\demo-v6.db` lên phiên bản migration `0012_practice_credit` và nạp dữ liệu mẫu (chỉ seed lần đầu).
2. Khởi chạy Backend FastAPI tại `http://127.0.0.1:8015` và Frontend Next.js (bản build ổn định) tại `http://127.0.0.1:3015`.
3. Mở trình duyệt tại `http://127.0.0.1:3015`.

### Tài khoản demo (mật khẩu chung: `matkhau123`)
- **Giáo viên:** `gv.an@truong.edu.vn`
- **Học sinh:** `an.nm@truong.edu.vn`
- **Quản trị viên:** `admin@truong.edu.vn`
- **Phụ huynh:** không cần tài khoản đăng nhập; xác nhận nhận báo cáo tháng qua liên kết email.

## 2. Gợi ý các luồng kiểm tra nhanh cho bản V6

1. **Đăng ký học sinh có xác nhận mật khẩu (PR #16):** mở `/register` → kiểm tra không còn tab *Phụ huynh*, nhập mật khẩu không khớp bị báo lỗi và khoá nút tạo tài khoản; nhập khớp + mã lớp `8A1X21` vào thẳng `/dashboard`.
2. **Lộ trình & Vòng tròn tiến độ + Từ vựng IPA (PR #17 + V5):** đăng nhập học sinh → mở `/units` (kiểm tra vòng tròn `ProgressRing`) → bấm *Mở tổng quan Unit* → mở mục *Từ vựng trọng tâm* để xem phiên âm IPA/trọng âm và nghe phát âm.
3. **Dừng audio khi rời trang (V5):** mở bài học có file nghe, bấm phát, rồi chuyển sang `/units` hoặc `/assignments` → âm thanh dừng ngay lập tức.
4. **Giáo viên giao bài 2 nguồn + Nhập tệp TXT (PR #11–#14 + V5):** đăng nhập giáo viên → mở lớp `8A1X21` → tab *Giao bài*:
   - Chế độ **Từ thư viện Unit**: lọc Unit/kỹ năng, xem số học sinh đạt tự luyện ≥ 8/10 và bật *Công nhận tự luyện từ 8/10*.
   - Chế độ **Tự soạn bài tập**: chọn loại *Trắc nghiệm* / *Nghe* (tải file nghe) / *Đọc* (nhập đoạn đọc) → bấm *Tải file câu hỏi* (`.txt`) hoặc thêm tay → *Xem trước* → *Giao bài cho lớp*.
5. **Khoá xem đáp án bài được giao cho đến khi hết lượt (PR #15):** học sinh làm lượt 1 của bài giao có 2 lượt → trang kết quả chỉ hiển thị điểm và thông báo *"Em có thể xem lại bài đã nộp sau khi dùng hết lượt làm bài."* (ẩn toàn bộ danh sách câu hỏi/đáp án). Sau khi hoàn thành lượt cuối (hết lượt) → trang kết quả mở khoá xem lại đầy đủ kèm giải thích.

## 3. Lệnh kiểm thử lại cục bộ (khi cần)

```powershell
cd e:\Project\DATTHT\elearning-v6
python scripts\check_candidate_migrations.py
python -m pytest --cov=app --cov-fail-under=80 -q
npm --prefix frontend run test:messages
python scripts\local_acceptance.py --out evidence --only both
python scripts\local_acceptance.py --out evidence --only v3
python scripts\local_acceptance.py --out evidence --only v4
```

## 4. Lưu ý trước khi đẩy lên GitHub

- Hiện toàn bộ thay đổi đã được commit gọn trên nhánh cục bộ `feat/v6` và **chưa push**.
- Sau khi bạn kiểm tra xong và đồng ý, có thể đẩy nhánh và mở Pull Request lên `origin/main` bằng lệnh `git push -u origin feat/v6`.
