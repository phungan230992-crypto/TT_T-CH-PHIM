---
name: tt-tach-phim
description: Phân tích PDF mẫu in lụa, lập phương án tách phim theo size và đối chiếu từng bảng với phim đã duyệt của xưởng.
---

# Phân tích tài liệu và kiểm tra phim

1. Phân loại đầu vào thành tài liệu kỹ thuật, ảnh phẳng, PDF nguồn vector/spot hoặc phim đã tách. Ghi mã mẫu, trang, size và nguồn của từng thông số.
2. Đọc [quy trình tách phim](references/quy_trinh.md) trước khi đề xuất thông số. Tra [bài học mẫu](references/Bai_hoc_mau.md) khi gặp mẫu đã có hoặc khi cần đối chiếu cách xử lý. Dùng [ví dụ thông số](references/VI_DU.md) để kiểm lại các giá trị theo mẫu và phiên bản file.
3. Tách riêng thông số đọc được, thông số đề xuất và dữ liệu còn thiếu. Chỉ trả phương án có thể nạp khi đã xác minh vùng cắt, kích thước và màu nguồn. Khi thiếu thông số, trả các size đọc được và liệt kê phần cần xác nhận. Giữ schema JSON mà ứng dụng yêu cầu.
4. Khi kiểm bản xuất, dùng [quy trình kiểm PDF và phim](references/kiem-tra-phim-pdf.md). Ghi kết quả theo từng bảng và nêu điểm cản trở việc duyệt. Chỉ mô tả các phép kiểm đã thực hiện.
