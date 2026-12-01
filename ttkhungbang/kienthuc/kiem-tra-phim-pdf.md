# Kiểm tra PDF và phim trước khi duyệt

1. Ghép đúng mã mẫu, phiên bản và size. Đọc toàn bộ trang liên quan, kể cả nhãn, thông tin kích thước và số thứ tự bảng. Một trang PDF dàn phim có thể chứa nhiều bảng.
2. Đếm bảng theo size. Đối chiếu từng tên và chức năng, gồm màu in, Clear, lót trắng, vùng trừ và thứ tự theo phim duyệt. Nếu thiếu hoặc dư bảng, ghi rõ tên.
3. Render các trang hoặc vùng từng bảng để so hình. Căn theo dấu canh hoặc điểm cố định, kiểm tra tại tỷ lệ như nhau. Đối chiếu lỗ âm, biên nét, vùng giao giữa màu và dấu canh. So kỹ mép để tìm mũi tên, khung hoặc chữ chú thích từ trang tài liệu bị đưa nhầm vào phim.
4. Kiểm riêng khổ danh nghĩa, kích thước hình thực, kích thước trang phim và phần bù nếu có. Dùng cùng quy ước đo trên bản mới và bản duyệt. Đo vùng hình sau khi loại dấu canh và nhãn. Xác nhận độ phân giải, đường tram và góc khi có thông số nguồn.
5. Nếu PDF xuất đen K, kiểm số kênh và dữ liệu thực trong PDF khi có công cụ. Mã RGB hoặc màu vải mô phỏng chỉ là dữ liệu tham chiếu khi chưa xác minh màu nguồn. Không suy ra mô hình chồng mực, Clear hay lót trắng từ ảnh phẳng.
6. Kết luận theo mức có thể xác minh: khớp để đối chiếu, bản thử còn sai khác, hoặc thiếu đầu vào để kiểm. Một file mở được và có đủ trang chỉ xác nhận việc xuất tệp. FPD có định dạng riêng cần mẫu thật và phần mềm nguồn để thử đọc/ghi.

## GAC026619

- Phim thợ dàn một trang gồm hai size, mỗi size sáu bảng theo nhãn: Clear, lót trắng trừ đen, A, C, D, B.
- Nhãn Small ghi 339 × 368 mm (+4,8; +5,2). Nhãn Big ghi 405 × 440 mm (+5,5; +6). Đọc các giá trị cộng là thông tin trên phim, xác nhận quy ước đo trước khi tái tạo phần bù.
- Bản thử Small phát sinh từ trang tài liệu có bốn bảng A/C/D/B, ghi khổ 339 × 368 mm và 300 ppi. So trực quan thấy bảng C còn đầu mũi tên chú thích ở mép phải. Bản thử thiếu Clear, lót trắng trừ đen và chưa xác nhận phần bù, nên chưa đạt để đưa vào sản xuất.
