# TT Khung Bảng — Windows 10/11

## Cài và dùng Claude

1. Giải nén cả thư mục. Cần Python 3.12 64-bit từ https://www.python.org/downloads/ và Internet để tải thư viện lần đầu.
2. Chạy `CAI_DAT.cmd`, sau đó chạy `KHOI_DONG.cmd`. Nhập Developer API key Claude khi được hỏi. Phím Enter chạy tách phim cục bộ. Key nhập qua ô ẩn và chỉ đặt trong tiến trình máy chủ của phiên chạy.
3. Trình duyệt mở tại `http://127.0.0.1:8091`. Giữ cửa sổ máy chủ khi sử dụng. Biến `ANTHROPIC_MODEL` cho phép đổi model được tài khoản cấp quyền. Mặc định `claude-sonnet-4-6`.
4. Khi cần nhiều máy, chạy máy chủ trong LAN riêng. Từ PowerShell, đặt `$env:TT_HOST='0.0.0.0'`, `$env:TT_LAN_TOKEN='chuoi-ngau-nhien-dai'`, rồi chạy `.\KHOI_DONG.cmd`. Máy trạm vào `http://IP-may-chu:8091` và nhập mã LAN ở giao diện. Chỉ mở cổng TCP 8091 cho mạng nội bộ được phép. Đường LAN dùng HTTP, nên dùng mạng tin cậy hoặc đặt sau reverse proxy HTTPS trước khi dùng qua mạng chia sẻ. Không mở cổng ra Internet.

## Nhận diện và tách phim

- Nạp PDF tối đa 25 MB. **Phân tích bằng Claude** gửi PDF tới Anthropic để đọc hình, mã mẫu, size, màu/ký hiệu mực, kỹ thuật, yêu cầu nền và thông tin còn thiếu. **Xem PDF** và **Xuất PDF** xử lý trên máy chủ; hai nút này không gọi Claude. Bản phân tích là đề xuất, kỹ thuật viên chốt các tham số nhập lại trên giao diện.
- Chọn trang, kéo khung quanh hình cần in, nhập chiều ngang và chiều cao mục tiêu. Tọa độ mm tính từ góc trái trên của trang. Dữ liệu xuất giữ tỷ lệ vùng chọn. Nếu tỷ lệ không khớp kích thước yêu cầu, sửa vùng chọn hoặc chốt lại bố cục.
- Nhập tên/mã mực và màu RGB của từng bảng theo thứ tự đã duyệt. Mã RGB ở đây mô tả dữ liệu PDF, không dùng để pha mực. Màu nền lấy từ hình nguồn.
- **Màu RGB gốc** xử lý các lệnh màu PDF RGB nhận diện được, giữ mặt nạ và che khuất khi kết xuất. Kiểm nền trước khi xuất. Chế độ này phù hợp với PDF có màu tác giả rõ như NGA2265A. Kiểu màu spot/CMYK chuyên dụng cần kiểm riêng. **Ảnh phẳng** chỉ ước tính từng điểm ảnh theo các màu chọn và nền, không tự tái tạo lớp mực bị che hoặc màu chồng.
- PDF đầu ra có một trang mỗi bảng, chung dấu canh, dạng K sắc độ liên tục 300/600 ppi. Kích thước ghi trên phim là **khổ vùng hình đã chọn**, vì vùng cắt có thể chứa lề trắng. Chọn sát biên hình và đo lại phim ở 100%. Để chạy nhiều size, xuất lại từng size.
- Kiểm riêng lớp trắng lót, clear, bù mép, thứ tự thực tế, dạng hạt, góc tram và lưới theo lệnh của xưởng. Bản này có thể nhận các bảng màu được file gốc thể hiện. Việc tạo trắng lót, clear, bù mép và tram tự động theo vật tư xưởng chưa có trong bản cài. Kiểm bằng bản duyệt màu và mẫu in trước khi áp dụng.
- `quy_trinh.md` chứa toàn bộ quy trình tách phim được gửi vào Claude mỗi lượt phân tích. Claude cũng nhận các bài đối chiếu và quy tắc kỹ thuật trong `Bai_hoc_mau.md`. Có thể chỉnh hai file để cập nhật quy trình nội bộ. `VI_DU.md` có thông số nhập và hướng dẫn dùng tài liệu mẫu.

Ứng dụng Windows được phân phối qua trình cài CMD, kèm mã nguồn sửa được. Gói này cần Python, không phải bộ cài EXE độc lập. Khi cập nhật, giải nén bản mới vào thư mục riêng, giữ bản cũ để đối chiếu.

Nếu cần tự build EXE, chạy `TAO_EXE.cmd` trên Windows sau khi cài. EXE tạo ở `dist\TT_Khung_Bang.exe`, chạy máy chủ và đọc cấu hình từ biến môi trường. Với EXE, mở trình duyệt bằng URL in trong cửa sổ chạy. Script build EXE chưa được chạy trên Windows trong đợt bàn giao này.

## Chat chỉnh mẫu và file FPD

Khung chat là một phiên riêng cho file đang mở. Khi gửi, máy chủ gửi tài liệu cùng câu hỏi, lịch sử gần đây và thông số đang nhập cho Claude. Đề xuất của Claude được hiển thị để kỹ thuật viên kiểm tra, sửa các trường rồi xuất bản mới. Đổi file sẽ bắt đầu đoạn chat mới. Đoạn chat lưu trong phiên trình duyệt.

FPD chỉ nạp trực tiếp khi dữ liệu bên trong thực sự là PDF. Với FPD định dạng riêng, mở bằng phần mềm nguồn và xuất PDF tỷ lệ 1:1, ưu tiên giữ kênh màu và dữ liệu vector. Cần kiểm trên mẫu FPD thật trước khi cam kết hỗ trợ giải mã định dạng đó.

## Build bằng GitHub Actions

Đưa mã nguồn vào kho riêng của công ty, giữ cấu trúc thư mục. Tài liệu mẫu sản xuất có thể để riêng khỏi repo. Chạy Actions → Build Windows EXE → Run workflow. Tải artifact TT_Khung_Bang_Windows_x64. Build không dùng API key.

**Claude lập lệnh tách** đọc tài liệu và đề xuất bộ thông số theo từng size ở dạng máy đọc được. Chọn size để nạp các trường, kiểm và chỉnh nếu cần, rồi bấm **Xuất PDF bảng tách** để bộ máy xử lý PDF thực hiện. Nếu Claude thiếu dữ liệu, phần mềm hiện mục cần xác nhận. Các file cùng dạng tài liệu vẫn cần đọc kích thước, mã mực, lớp phụ và ghi chú riêng cho từng mã.
