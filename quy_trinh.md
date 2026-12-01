---
name: tach-phim-in-lua
description: >-
  Tách màu chuyên nghiệp và kiểm tra phim chụp khung cho in lụa trên vải. Dùng khi nhận mẫu in, kiểm tra bản duyệt, tách kênh mực, giữ sắc độ, đo kích thước hình in, xử lý tram, kiểm tra file RIP, phim dương hoặc lập phiếu giao phòng Khung Bảng. Nhận cả yêu cầu đối chiếu file mẫu IN FIM.
---

# Tách phim in lụa

## 1. Kiểm tra mẫu và thông số lệnh

- Đọc file gốc và bản duyệt đúng phiên bản. Dùng PDF đối chiếu để so bố cục, trang phim, nhãn và thông số thể hiện. Ưu tiên vector, kênh spot và dữ liệu gốc. Nếu nguồn chỉ là ảnh chụp hoặc ảnh phẳng, ghi rõ phần màu, kích thước và tách kênh đang ước tính.
- Xác định mã mẫu, kích thước hình in ngang × cao (mm), màu và chất liệu nền vải, hệ mực, mẫu màu được duyệt, giới hạn lưới và máy RIP. Tiếp tục các mục có dữ liệu. Chỉ hỏi thông tin thiếu ảnh hưởng đến quyết định cần chốt.
- Đo biên hình in riêng với khổ PDF, dấu canh và nhãn. Kiểm tra các trang cùng tỷ lệ, cùng gốc tọa độ. Xác nhận tỷ lệ 1:1 và đo thước chuẩn trên phim thử theo hai trục nếu có điều kiện kiểm tra đầu ra thực tế.

## 2. Lập và đối chiếu phương án tách

- Chọn màu pha cho vùng màu riêng, hoặc cân nhắc CMYK hay giả lập màu pha cho mẫu nhiều sắc độ tùy nền vải, hệ mực và khả năng xưởng. Xác định từng kênh sẽ dùng cho khung nào, vai trò, vùng in đặc hoặc tram, màu mực và thứ tự in dự kiến.
- Cân nhắc trắng lót và trắng phủ theo màu vải và độ che phủ. Kiểm tra chồng mí, thu biên lớp lót, chừa âm bản, cạnh nhỏ và chữ nhỏ. Chỉ áp dụng thông số đã được xưởng xác nhận hoặc ghi rõ giá trị đề xuất cần thử.
- Tái tổ hợp các kênh trên nền vải mô phỏng và so với bản duyệt. Rà chi tiết, hướng chữ, nét âm, vùng chuyển tông, vùng chồng màu và viền lót. Giữ thông tin sắc độ của kênh trước khi RIP. Kiểm tra việc tạo tram chỉ diễn ra một lần và ở bước đã thống nhất với người vận hành.
- Với tram, ghi LPI, góc từng kênh, dạng điểm và trạng thái đã tram hay chờ RIP. Đối chiếu thông số với lưới, hướng lưới, giới hạn giữ điểm, cấu hình RIP và nguy cơ moiré. Với mẫu ghi “TRAM 50 – GÓC 20”, kiểm tra đơn vị và phạm vi áp dụng trên lệnh hoặc cài đặt RIP. Không lấy nhãn của một mẫu làm mặc định cho mẫu khác.

## 3. Chuẩn bị ba đầu ra theo yêu cầu

| Đầu ra | Nội dung |
| --- | --- |
| Bản duyệt | Hình tổng hợp trên màu nền vải dự kiến, bảng màu/tên mực, kích thước hình in, mã và phiên bản. Thể hiện sắc độ để người duyệt đối chiếu. |
| File tách đưa vào RIP | Kênh riêng theo từng khung, có tên và thứ tự rõ, giữ vector hoặc sắc độ theo quy trình đã chốt, dấu canh cùng tọa độ. Chốt định dạng theo máy RIP. |
| File xuất phim chụp khung | Từng phim theo khung, đúng tỷ lệ, dấu canh, chiều đặt mặt ghi và cực tính theo quy trình chụp của xưởng. Phim dương dùng vùng cản sáng theo quy trình xưởng, sắc độ sau tram thể hiện bằng diện tích điểm. |

- Tắt tự co giãn khi xuất 1:1 và kiểm tra kích thước sau RIP. So lần lượt từng kênh sau xuất để phát hiện thiếu trang, đổi tỷ lệ, mất dấu canh, đảo hình, lỗi cực tính, mất điểm sáng hoặc bít điểm tối. Xác nhận độ đen cản sáng và khả năng giữ điểm trên phim hoặc bản chụp thử nếu có mẫu vật lý.
- Dùng tên file có mã mẫu, phiên bản, loại đầu ra và mã kênh khi xuất file riêng. Nếu xuất nhiều trang, lập bảng ánh xạ trang ↔ khung ↔ mực.
- Chỉ tạo file khi có công cụ phù hợp và quyền truy cập dữ liệu. Nếu chưa truy cập được RIP, ghi rõ file nào đã tạo, thông số nào đã đo và bước nào cần người vận hành xác nhận. Chỉ đánh dấu phim dùng được để chụp khung khi các kiểm tra đầu ra cần thiết đã hoàn tất.

## 4. Trả kết quả cho phòng Khung Bảng

- Mở đầu bằng kết luận theo đầu ra đã kiểm tra, dùng “Đạt kiểm tra file”, “Cần sửa” hoặc “Chờ xác nhận”. Nêu ngay vấn đề có thể làm sai phim.
- Khi lập phiếu giao, ghi mã mẫu và phiên bản, hình in ngang × cao, nền vải, danh sách khung và thứ tự in, kênh đặc/tram, LPI/góc/dạng điểm từng kênh nếu áp dụng, thông số lưới theo lệnh, chiều/cực tính phim và kết quả kiểm tra. Đánh dấu từng mục “Đã đo”, “Theo lệnh”, “Đề xuất” hoặc “Chưa xác nhận” nếu dễ nhầm giữa thông số thực tế và thông số dự kiến.
