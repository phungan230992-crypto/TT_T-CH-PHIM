# Mẫu kiểm tra

## NGA2265A 3T — tái tạo 4 bảng từ dữ liệu RGB của PDF gốc

| Trường | Giá trị |
|---|---|
| File | NGA2265A__tài liệu.pdf |
| Trang | 1 |
| Vùng hình (mm) | 35.306, 162.094333, 244.559667, 285.326667 |
| Khổ ngang và cao (mm) | 209.253667 và 123.23 |
| Màu nền mô phỏng trong PDF | #6491BC |
| Phương pháp | Màu RGB gốc trong PDF, 600 ppi |

Dán các dòng này vào ô từng bảng:

```
25 Navy Post BL31104 | #303954
40 Galway Blue BL101456 | #1F5B9C
73 Tucker Blue BL149587 | #ABC7D8
82 Coconut Lime GR31571 | #C8D85E
```

Đối chiếu với `NGA2265A_3T_4_bang_RIP.pdf`. Thứ tự trên là thứ tự trang theo tài liệu. Chốt thứ tự chạy mực theo lệnh sản xuất.

## Hồ sơ tham chiếu

| Mẫu | File dùng để đối chiếu | Điểm cần kiểm |
|---|---|---|
| BKT019463 | Tài liệu và 10 bảng đúng khổ | Small 220 × 180 mm, Big 230 × 190 mm, tỷ lệ hình xe, trắng lót trên nền đỏ |
| GAC026619 | Tài liệu và phim thợ chính | Hai size, 6 bảng mỗi size, clear/lót trắng, kích thước ghi trên phim và phần bù |
| L151 | Bộ 8 bảng theo thứ tự | Mỗi bảng một chức năng, dấu canh, tram và góc theo mẫu cụ thể |

Các bản phim mẫu được đóng gói để đối chiếu, dùng đúng phiên bản được xưởng duyệt khi sản xuất.
