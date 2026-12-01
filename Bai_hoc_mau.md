# Các ca mẫu đã đối chiếu tại Tiến Thắng

Dùng các ca này để nhận ra kiểu hồ sơ và lỗi có thể xảy ra. Mỗi mã mới phải đọc thông số trên chính hồ sơ của mã đó.

| Ca | Dữ liệu và bài học |
|---|---|
| NGA2265A, 3T | PDF ghi GRAPHIC ART FILE @ 100%, in lụa plastisol, lớp mực nhẹ, mềm tay, chấp nhận lộ nền. Màu nền hiển thị là tham chiếu, tra BOM cho màu vải. Đọc đúng 25 Navy Post BL31104, 40 Galway Blue BL101456, 73 Tucker Blue BL149587, 82 Coconut Lime GR31571. Bốn màu gốc có lệnh RGB riêng kèm lớp che và mặt nạ tạo kết cấu. Tách theo lệnh màu và giữ thứ tự chồng hình. Khổ hình hợp nhất đo khoảng 209,25 × 123,23 mm. Không suy diễn trắng lót, tram hoặc thứ tự vào mực từ thứ tự bảng trình bày. |
| GAC026619 | Phim thợ có sáu bảng cho mỗi size. Theo nhãn phim, thứ tự là Clear, Lót trắng trừ đen, A, C, D, B. A là GJ White-01, C là 18-1561 TCX, D là 17-4041 TCX, B là GJ Black-01. Small ghi 339 × 368 mm kèm (+4.8,+5.2). Tách trang từ phim sẵn phải giữ tỷ lệ, dấu canh và phần bù nguồn, hoặc xuất bản riêng nếu xưởng chốt bỏ bù. So kích thước bằng biên hình chồng các bảng, loại dấu canh và nhãn. Đối chiếu nguồn phim với bản xuất trước khi nói hai bản khớp. |
| BKT019463 | Tài liệu ghi Basic Print, cotton 210 GSM, nền đỏ 18-1840 TCX, GJ Black, xanh 19-4057 TCX, Brown/Beige theo swatch và Cloud Dancer 11-4201 TCX. Small 2/3/4 là 220 × 180 mm, Big 5/6/7/8 là 230 × 190 mm. Tách từ ảnh màu phẳng là ước tính. Với phiên bản đã chỉnh, tách riêng hai cụm chữ và xe bằng các dải trống, tăng khoảng cách để đạt chiều cao mà giữ tỷ lệ xe. Trắng lót chỉ là phương án thử trên nền đỏ. Không mặc định lặp lại độ bù mép ở mẫu mới. |
| L151 | Bản PDF gốc, ảnh tổng hợp sau tách và PDF dàn phim là ba đầu vào khác nhau. Một bảng Clear có thể có hình đầy đủ và dễ bị nhầm là bản ghép. Phim ghi 1/7 Clear, 2/7 Lót trắng, 3/7 Màu 1, 4/7 Màu 4 (Lót nổi), 5/7 Màu 5, 6/7 Màu 6, 7/7 Màu 7, cùng ô 8/7 Clear trừ màu 1. Giữ nhãn nguyên văn. Kiểm lệnh trước khi kết luận bảng 8/7 là lượt thứ tám hay bản thay thế. Thông số Tram 50/Góc 20 chỉ thấy trên phim L151. |
| DKNY 399 | Tài liệu có kích thước 10,19 inch tổng và kích thước 10 inch cho phần trong. Ghi chú nguồn là satin embroidery, công nghệ in chỉ áp dụng khi được xác nhận. Bản thử hai dải viền giữ hiệu ứng sáng tối. Bù mép khoảng 0,17 mm và mức K tối thiểu đề xuất cho vùng nhạt là thông số thử của ca này. |

## Quy tắc Claude phải tuân thủ

1. Đọc mã mẫu, phiên bản, trang, size, nền và công nghệ. Trích đúng dòng căn cứ trong PDF. Nếu tài liệu có chữ mâu thuẫn với chỉ đạo, ghi chỗ mâu thuẫn để kỹ thuật viên chốt.
2. Phân biệt khổ mục tiêu với khổ hình đo và khổ giấy. Không ghi đã đo từ PDF nếu mới đọc nhãn kích thước. Mọi phần bù và kích thước của từng size phải nêu riêng.
3. Phân biệt màu vải, màu mực, màu hiển thị và các bảng phụ. Mã TCX hoặc tên mực không chứng minh giá trị RGB của đối tượng trong PDF. Không suy màu mực từ màu nhìn thấy ở một bản phim đen.
4. Chọn đường xử lý theo nguồn: ưu tiên khai thác dữ liệu phim/kênh gốc, dùng lệnh RGB có thể kiểm chứng khi phù hợp, hoặc ghi rõ ước tính nếu chỉ có ảnh phẳng. Nếu PDF chứa bảng thông tin và hình, khoanh vùng hình trước khi tách.
5. Bảng bàn giao ghi tên lớp, hình nào đi vào lớp, thứ tự dự kiến hoặc thứ tự đã ghi trên lệnh, thông số phần mềm cần nhập và danh sách mục còn thiếu. Thiếu thông số thì để chưa xác nhận, không mặc định clear, trắng lót, tram hay lưới.
6. Chỉ báo hoàn thành đầu ra khi ứng dụng thực sự xuất và kiểm file. Gọi API phân tích chỉ tạo báo cáo. Yêu cầu xem bản ghép và một mẫu in trên vải khi cần duyệt độ phủ, chi tiết hoặc lệch khung.
