# Hướng dẫn sử dụng EnglishHub

Hệ thống học tiếng Anh trực tuyến cho học sinh THCS & THPT (chuẩn SGK **Global Success Lớp 8 & Lớp 10**) — Nhóm 05.
Tài liệu này viết cho **người dùng cuối**: học sinh, giáo viên, phụ huynh, quản trị.

---

## 0. Chuẩn bị để chạy thử

```bash
python -m alembic upgrade head
python -m app.seed
python -m app.content_pack
python -m app.demo_data
bash scripts/dev.sh          # mở backend (cổng 8010) và giao diện Next.js (cổng 3000)
```

Mở trình duyệt: **http://localhost:3000** (hoặc **https://localhost** nếu chạy bản Staging HTTPS với Nginx + Docker).

**Tài khoản demo** (mật khẩu chung: `matkhau123`)

| Vai trò | Email |
|---|---|
| Quản trị | `admin@truong.edu.vn` |
| Giáo viên | `gv.an@truong.edu.vn` |
| Học sinh lớp 8A1 | `an.nm@truong.edu.vn` (và 7 bạn lớp 8A1) |
| Học sinh lớp 10A1 | `tung.nt@truong.edu.vn` (và 3 bạn lớp 10A1) |
| Phụ huynh | `phuhuynh.demo@truong.edu.vn` |

Mã lớp demo: **8A1X21** (Lớp 8A1), **8A2X22** (Lớp 8A2), **10A1X2** (Lớp 10A1).

Học liệu có sẵn: **4 Unit** (Lớp 8: *Leisure Time*, *Life in the Countryside*; Lớp 10: *Family Life*, *Humans and the Environment*), **24 bài học**, **240 câu hỏi** kèm **17 file audio MP3** bản ngữ.

---

## 1. HỌC SINH

### 1.1 Đăng ký tài khoản
1. Vào **/register** -> chọn tab **Học sinh**
2. Nhập họ tên, email, mật khẩu (>= 8 ký tự)
3. Nhập **mã lớp 6 ký tự** do giáo viên cấp (ví dụ `8A1X21` hoặc `10A1X2`)
4. Bấm **Tạo tài khoản học sinh** -> hệ thống chuyển thẳng tới trang **/placement**

### 1.2 Kiểm tra trình độ đầu vào (`/placement`)
- Gồm **25 câu trắc nghiệm** (10 Ngữ pháp, 8 Đọc hiểu, 7 Nghe có trình phát audio) + **1 bài viết ngắn**.
- Trắc nghiệm chấm ngay; bài viết chờ giáo viên chấm để xếp trình độ **A1–B2**.
- **Mặc định chỉ làm 1 lần trong học kỳ (BR4).** Nếu gặp sự cố (ví dụ lỗi âm thanh), hãy báo giáo viên để được **mở lại lượt làm bài** (khi mở lại, hệ thống hiển thị lý do giáo viên ghi).

### 1.3 Trang tổng quan (`/dashboard`)
- Ô tổng hợp: bài đã hoàn thành · phút đã học · bài cần làm · **video đã xem xong**
- **Bài tiếp theo** -> nút **Học ngay**
- **Việc cần làm**: bài được giao, hạn nộp, số lượt còn lại (hệ thống tự gửi **thông báo nhắc trước 24 giờ** nếu bạn chưa nộp)
- **Huy hiệu học tập**: hiển thị các huy hiệu đã đạt (*Hoàn thành bài đầu tiên*, *Hoàn thành kiểm tra đầu vào*, *Hoàn thành 5 bài học*, *Đạt điểm >= 8.0*)
- Chuông góc phải: thông báo mới (tự cập nhật mỗi 30 giây)

### 1.4 Học bài & Xem video bài giảng (`/units`, `/lesson/[id]`)
1. Menu **Lộ trình** -> chọn Unit -> chọn bài học (có thể nghe file audio MP3 và xem transcript nếu là bài nghe/giao tiếp).
2. Nếu bài có **video bài giảng tải lên**:
   - **Không tua vượt chỗ đã xem**: thanh tua tự đưa về vị trí hợp lệ.
   - **Phải xem >= 80% thời lượng** và trả lời đúng **câu hỏi kiểm tra ở mốc 50%** thì mới tính hoàn thành video.
   - Video nhúng từ YouTube/Drive xem được nhưng không tính hoàn thành 80%.

### 1.5 Luyện tập, Bài viết, Bài nói
- **Luyện tập (`/practice/[id]`):** 10 câu/bài, trả điểm ngay, giới hạn số lượt theo bài giao (BR7), nộp muộn trừ 10%/ngày, quá 3 ngày = 0 điểm (BR8).
- **Bài viết (`/writing/[id]`):** tối thiểu 20 từ, có đếm từ trực tiếp; xem điểm & nhận xét 4 tiêu chí sau khi giáo viên chấm.
- **Bài nói (`/speaking/[id]`):**
  - Chọn **Ghi âm trực tiếp** (yêu cầu truy cập qua **HTTPS**) hoặc **Tải tệp lên** (`.webm`, `.ogg`, `.mp3`, `.m4a`, `.wav`, tối đa **10 MB**).
  - Chỉ bạn và giáo viên lớp bạn nghe được bản ghi.
  - Theo chính sách lưu trữ **BR10**, bạn có thể bấm **Xoá bản ghi âm của tôi** bất kỳ lúc nào (hoặc hệ thống tự dọn sau 150 ngày).

### 1.6 Báo cáo & Đổi mật khẩu
- Menu **Báo cáo** (`/reports/student/[id]`): điểm theo kỹ năng, kỹ năng yếu nhất, tiến độ video, huy hiệu đạt được, biểu đồ 6 tuần.
- Menu **Mật khẩu** (`/settings/password`): đổi xong mọi thiết bị khác tự động đăng xuất.

---

## 2. GIÁO VIÊN

### 2.1 Tạo lớp & Giao bài (`/teacher/classes`)
- Tạo lớp mới để sinh **mã lớp 6 ký tự**, thêm học sinh chưa có lớp (BR2).
- Vào **Quản lý** lớp -> giao bài (Trắc nghiệm / Viết / Nói), đặt **hạn nộp** và **số lượt làm tối đa**. Hệ thống tự nhắc học sinh chưa nộp trước hạn 24 giờ.

### 2.2 Chấm bài đầu vào (`/teacher/placement`)
- Mở danh sách bài đầu vào chờ chấm (có thể bật **"Hiện cả bài đã chấm"** để rà lại).
- Chấm bài viết theo 4 tiêu chí (0–2,5 điểm/tiêu chí), tuỳ chọn điều chỉnh CEFR ±1 bậc (bắt buộc nhập nhận xét nếu điểm viết < 5,0).
- Có nút **Mở lại bài đầu vào** (nhập lý do >= 10 ký tự): chọn **Mở lại để học sinh làm lại** (`retake`) hoặc **Mở để chấm lại** (`regrade`).

### 2.3 Chấm bài viết (`/teacher/writing`) & Bài nói (`/teacher/speaking`)
- Chấm rubric 4 tiêu chí (bắt buộc nhận xét nếu tổng < 5,0).
- Mỗi bài chỉ chấm một lần; nếu cần sửa điểm phải dùng **Mở lại để chấm lại** kèm lý do >= 10 ký tự (ghi vào nhật ký kiểm toán).

### 2.4 Gắn video bài giảng (`/teacher/videos`) & Duyệt phụ huynh (`/teacher/parents`)
- Dán link YouTube/Drive hoặc tải video (<= 200 MB) cho bài học thuộc khối mình dạy.
- Duyệt/từ chối yêu cầu liên kết phụ huynh của học sinh trong lớp mình (BR3/BR9).
- Huỷ liên kết đã duyệt của học sinh trong lớp mình tại mục **Phụ huynh → Liên kết đã duyệt**.
- Xuất **bảng điểm lớp (.xlsx)** hoặc **.csv** trong trang báo cáo lớp.

---

## 3. PHỤ HUYNH

1. Đăng ký tại **/register** -> tab **Phụ huynh** -> chuyển tới **/parent**.
2. Nhờ học sinh tạo mã mời cho email đã đăng ký của phụ huynh. Nhập mã rồi gửi yêu cầu liên kết để giáo viên duyệt (BR3).
3. Sau khi được duyệt, xem báo cáo học tập chi tiết của con tại **/parent/report/[id]** và nhận email tổng kết hằng tuần vào **07:00 sáng thứ Hai**.
4. Nếu cần huỷ, liên hệ giáo viên phụ trách hoặc quản trị viên.

---

## 4. QUẢN TRỊ

| Chức năng | Đường dẫn | Mô tả |
|---|---|---|
| Quản lý tài khoản | **/admin/users** | Tìm kiếm, lọc vai trò, phân trang; xem **Đăng nhập cuối (`last_login_at`)**; tạo tài khoản; khoá/mở khoá; **đặt lại mật khẩu**; cấp **vai trò bổ sung (BR1)** |
| Liên kết phụ huynh | **/teacher/parents** | Xem và huỷ liên kết phụ huynh đã duyệt |
| Quản trị nội dung (F15) | **/admin/content** | Thêm/sửa/xoá **Unit, Bài học, Câu hỏi** (hệ thống tự chặn **409** nếu nội dung đã có dữ liệu bài làm/bài giao tham chiếu) |
| Import câu hỏi Excel | **/admin/import** | Nhập hàng loạt câu hỏi `.xlsx` cho bài học; có nút **Tải báo cáo lỗi (.csv)** nếu file có dòng không hợp lệ |
| Nhật ký hoạt động | **/admin/audit** | Theo dõi ai khoá tài khoản, đặt lại mật khẩu, đổi vai trò, duyệt phụ huynh, chấm/mở lại bài, sửa nội dung, xoá audio |

> **Bảo mật NFR3:** Quản trị viên **không nghe được** file ghi âm bài nói của học sinh — chỉ chính chủ và giáo viên lớp đó được phép truy cập.

---

## 5. Xử lý sự cố nhanh

| Mã lỗi | Nghĩa | Việc cần làm |
|---|---|---|
| 401 | Chưa đăng nhập / phiên hết hạn (8 giờ) | Đăng nhập lại |
| 403 | Không có quyền (khác khối, khác lớp, chưa duyệt) | Kiểm tra vai trò / lớp |
| 404 | Không tìm thấy hoặc backend chạy bản cũ | Chạy `python scripts/check_backend.py` |
| 409 | Hết lượt (BR7), đã làm đầu vào (BR4), chưa qua mốc 50% video, hoặc nội dung đang được tham chiếu (F15) | Xem thông báo chi tiết trên màn hình |
| 422 | Dữ liệu nhập chưa đúng (thiếu tiêu chí, lý do < 10 ký tự, file > 10 MB) | Đọc thông báo lỗi và sửa lại |

---

## 6. Giới hạn hiện tại (nói rõ để không hứa quá)

1. **Chấm nói tự động bằng AI (ASR):** chưa tích hợp — giáo viên nghe và chấm thủ công theo rubric 4 tiêu chí.
2. **Ứng dụng di động riêng:** chưa có app native — sử dụng qua trình duyệt trên điện thoại (cần **HTTPS** để bật micro `MediaRecorder`).
3. **Xuất PDF:** hiện xuất trực tiếp **Excel (`.xlsx`)** và **CSV (`.csv`)**; PDF dùng chức năng In của trình duyệt.
