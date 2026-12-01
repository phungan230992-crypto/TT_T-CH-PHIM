# TT Khung Bảng 1.0 — hướng dẫn ngắn

## Cài trên một máy Windows x64
1. Chép **TT_Khung_Bang.exe** vào một thư mục bất kỳ (ví dụ `D:\TTKhungBang`). Không cần cài thêm gì.
2. Bấm đúp để mở. Lần đầu Windows SmartScreen có thể hỏi: chọn *More info → Run anyway*.
3. Mỗi lần mở sẽ hiện ô **Kết nối Claude**:
   - Dán API key vào ô ẩn → **Kiểm tra kết nối** (gửi thử một yêu cầu POST /v1/messages bằng đúng model đã chọn).
   - Báo xanh → **Vào phần mềm**. Báo đỏ → đọc lỗi (sai key 401, không có quyền model 403, sai tên model 404, hết hạn mức 429, mất mạng/tường lửa).
   - Không có key → **Dùng offline**: vẫn xem PDF, nhập thông số tay, tách và xuất phim.
   - Key chỉ nằm trong bộ nhớ khi phần mềm chạy; không lưu, không ghi log, không có trong EXE.
4. Máy cần mở được `https://api.anthropic.com` (cổng 443) khi dùng Claude.

## Làm việc
1. **Mở PDF** → ảnh gốc hiện ngay; phần mềm tự đo vùng hình (khung xanh), màu thật trong PDF và bỏ các mũi tên/đường chú thích cắt ngang biên nền.
2. (Tuỳ chọn) **Phim tham chiếu**: mở phim thợ/RIP đã duyệt để Claude đọc nhãn bảng (Clear, lót trắng…) và phần bù.
3. **Phân tích (Claude)** → tự điền phương án đầu tiên qua kiểm tra. Ô thiếu tô đỏ, liệt kê ở *Mục cần xác nhận*. Danh sách **Size** để đổi size.
4. Chat góp ý, ví dụ "đổi khổ ngang xuống 200 mm, giữ tỷ lệ" → **Áp dụng đề xuất** (xem thay đổi trước khi cập nhật).
5. **Xem trước phim** → ảnh phim bên phải; chọn bảng bằng ◀ ▶ hoặc danh sách.
6. **Xuất PDF** → mỗi bảng một trang, đúng thứ tự, tên, khổ phim (khổ thiết kế + phần bù), dấu canh giữa 4 cạnh. Phần mềm tự mở lại tệp vừa xuất để kiểm số trang, tên, khổ và dấu canh.
7. Kéo chuột trên ảnh gốc: *Chọn vùng hình* (đo lại biên trong vùng khoanh) hoặc *Thêm vùng loại trừ*.

Kiểu phim: *K liên tục cho RIP* (giữ sắc độ, như bản RIP NGA2265A) hoặc *Nét 1 bit* (như phim thợ GAC026619).

## Tự kiểm không cần key
```
TT_Khung_Bang.exe --tu-kiem <thư mục có PDF mẫu> <thư mục xuất>
```
Thư mục mẫu: `GAC026619__TAI_LIEU.pdf`, `NGA2265A__tai_lieu.pdf`. Kết quả ở `<thư mục xuất>\tu_kiem.txt`.

## Build lại EXE từ mã nguồn (Windows)
Cài Python 3.12 64-bit từ python.org, rồi trong thư mục mã nguồn chạy:
```
build.bat
```
EXE mới ở `dist\TT_Khung_Bang.exe`; bản cũ chuyển vào `dist\ban_cu\` để quay lại khi cần.
Nhật ký thời gian/lỗi (không có key): `%LOCALAPPDATA%\TTKhungBang\nhat_ky.txt`.
