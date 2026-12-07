# TT Tách Phim 2.0 — hướng dẫn nhanh

Chạy hoàn toàn trên máy, không cần Internet, không cần API key.

## 3 bước
1. **① Mở mẫu** (Ctrl+O) hoặc kéo thả file vào cửa sổ: PDF, PNG, JPG, TIFF, PSD.
   - PDF tài liệu khách: phần mềm tự lấy ảnh nhúng (kèm nền trong suốt) hoặc tự khoanh vùng hình và bỏ nền tham khảo.
     Sai vùng: bấm **Khoanh lại vùng hình trên trang PDF** rồi kéo chuột.
   - Chọn **Màu vải**. Phần mềm tự phân tích, đề xuất **phương pháp** (Spot / Simulated Process) và **số khung**.
2. **② Tách màu** (F5). Xem tab **Trước / Sau**.
   - Cột phải: bật/tắt khung, bấm ô màu để đổi màu mực, kéo thanh sắc độ, ▲▼ đổi thứ tự in.
   - Chuột phải lên ảnh gốc → thêm mực theo màu tại điểm đó → **Tách lại với bộ mực này**.
   - **So sánh phương án**: tính nhanh 4/6/8/10/12 khung. Nhấp đúp một dòng để tách theo số khung đó.
   - Ctrl+Z hoàn tác, Ctrl+Y làm lại. Lăn chuột để zoom, nhấp đúp để xem 100%.
3. **③ Xuất PDF** (Ctrl+E): tick size cần xuất và nhập chiều ngang (mm hoặc cm).
   Ra **một file PDF**: trang duyệt tổng hợp, trang bố trí khung hàng ngang, rồi phim 1:1 từng khung từng size
   (dấu canh 4 cạnh, nhãn mã hàng/size/khung/phiên bản/trạng thái).
   - Sim Process: phim **CHƯA TRAM** (8-bit) để RIP của xưởng tram. Không tram hai lần, không co giãn phim đã tram.
   - Spot: phim nét đặc 1-bit.
   - Tick **Kèm thư mục TIFF** nếu RIP cần TIFF từng khung.

## Thư viện xưởng
Nhập LPI, góc, hình điểm, lưới, co lót, bù chồng màu, độ phân giải phim, và **màu mực đo thật** (tick "Đã đo").
Khi xưởng đã in thử và chốt, tick **Đã nghiệm thu**. Có thể trỏ tới một file thư viện chung trên mạng nội bộ
để mọi máy dùng cùng thông số.

## Phân loại kết quả
Bản mô phỏng → Bản kỹ thuật chờ kiểm tra → Bản đủ điều kiện in thử → Bản đã được xưởng nghiệm thu sản xuất.
ΔE00 trên màn hình là **mô phỏng** với mực ước lượng; chỉ dùng để so sánh, không thay cho in thử.

## Lưu dự án
Ctrl+S lưu file `.ttp` (gồm ảnh gốc, các khung và thông số), mở lại được trên máy khác.

## Tự kiểm
`TT_Tach_Phim_2.exe --tu-kiem <thư mục xuất> [file mẫu ...]` → kết quả trong `tu_kiem.txt`.
Nhật ký lỗi: `%APPDATA%\TTTachPhim2\nhat_ky.txt`.
