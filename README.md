# TT Khung Bảng — phần mềm tách phim PDF in lụa (Windows x64)

Ứng dụng desktop (PySide6 + PyMuPDF + Claude API): mở PDF mẫu, tự đo vùng hình và màu thật, bỏ mũi tên chú thích,
Claude (Kĩ Thuật AI) phân tích và tự điền phương án, xem trước từng bảng phim, xuất PDF phim đúng khổ có dấu canh.

- Tải bản build: mục **Releases** (ZIP chứa `TT_Khung_Bang.exe`), hoặc artifact của workflow *Build Windows EXE*.
- Hướng dẫn dùng: [HUONG_DAN.md](HUONG_DAN.md). Kết quả nghiệm thu: [KET_QUA_NGHIEM_THU.md](KET_QUA_NGHIEM_THU.md).
- Build tại máy: `build.bat`. PDF mẫu của công ty không nằm trong kho này (đặt vào thư mục `mau/`, đã bị `.gitignore` loại).
- Bản cũ (giao diện web `app.py`) có ở commit `2930ffb` để quay lại khi cần.
