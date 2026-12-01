# TT Khung Bảng 1.0 — kết quả nghiệm thu (01/12/2026)

## Mức xác minh
| Bước | Trạng thái |
|---|---|
| Lõi tách phim, xuất PDF, tự kiểm tệp xuất | **Đã chạy thật** trên mẫu thật của xưởng (môi trường Linux của Claude, cùng mã nguồn và cùng bản đóng gói PyInstaller dạng một tệp) |
| Giao diện: màn hình key, offline, mở PDF, xem phim, đổi size, chat → Áp dụng, xuất | **Đã chạy thật** giao diện ở chế độ không màn hình; **câu trả lời Claude là MÔ PHỎNG** |
| Gọi Claude thật: kiểm tra kết nối, phân tích PDF, chat | **Chưa chạy** — cần API key, anh nhập trên máy Windows |
| EXE Windows x64 | **Chưa build/chạy trên Windows** — máy Windows chưa kết nối; dùng `build.bat` |

## GAC026619 — đối chiếu với phim thợ `GAC026619__FIM.pdf`
- Vùng hình đo tự động trên PDF tài liệu (vector): 123,01 × 133,44 mm; đã bỏ 10 nét chú thích (5 đường mũi tên + 5 đầu mũi tên) theo đối tượng vector. Chữ "Together" ở bảng C giữ nguyên.
- Khổ thiết kế: small 339 × 368 mm, big 405 × 440 mm (đọc trên tài liệu và nhãn phim).
- Khổ phim có bù: small 343,8 × 373,2 mm (+4,8; +5,2), big 410,5 × 446,0 mm (+5,5; +6). Phim thợ đo được (bảng CLEAR, bỏ dấu canh và nhãn): 343,7 × 373,1 và 410,2 × 445,8 mm → phần bù trên phim thợ là **phóng toàn phim giữ tỷ lệ (~101,4%)**, không phải nở mép. Phần bù chỉ lấy từ nhãn của chính mã này, không áp sang mẫu khác.
- Thứ tự và tên: 1/6 CLEAR, 2/6 LÓT TRẮNG TRỪ ĐEN, 3/6 MÀU A, 4/6 MÀU C, 5/6 MÀU D, 6/6 MÀU B — khớp nhãn phim thợ.
- So từng bảng (100 dpi, sau khi căn theo khung bảng CLEAR):

| Bảng | Small IoU | Big IoU | Sai khác xa hơn 0,5 mm |
|---|---|---|---|
| CLEAR | 0,974 | 0,976 | 0,00% |
| LÓT TRẮNG TRỪ ĐEN | 0,956 | 0,963 | ≤0,06% |
| MÀU A | 0,947 | 0,952 | ≤0,15% |
| MÀU C | 0,969 | 0,975 | ≤0,01% |
| MÀU D | 0,939 | 0,948 | 0,00% |
| MÀU B | 0,949 | 0,962 | ≤0,03% |

  Phần chênh còn lại nằm ở mép nét (< 0,5 mm). Bảng A thiếu đều ~5% điểm mép, bảng D thừa ~5% → phim thợ có thể đã chỉnh bù mép riêng từng màu; cần thợ xác nhận mức bù mép trước khi tái tạo.
- Dấu canh: 4 dấu, tâm cách mép vùng phim 8 mm, giữa mỗi cạnh — kiểm lại trên tệp xuất đạt 4/4 mọi trang. Vị trí dấu canh **khác bố cục phim thợ** (thợ đặt dấu trên/dưới kèm nhãn); cần xưởng chốt quy ước dấu canh nếu phải trùng khung chụp.
- **Kết luận: "Bản thử đã đối chiếu, chờ xác nhận"** — đủ 6 bảng mỗi size, khớp hình trong 0,5 mm và khớp khổ phim. Chưa báo đạt sản xuất vì còn: mức bù mép từng màu, quy ước dấu canh, và đo phim in thử thực tế.

## NGA2265A 3T — đối chiếu với `NGA2265A_3T_4_bang_RIP.pdf`
- Vùng hình đo: [35,306; 162,062; 244,602; 285,337] mm (VI_DU: 35,306; 162,094; 244,560; 285,327 → lệch ≤ 0,04 mm).
- 4 bảng: 25 Navy Post BL31104 #303954, 40 Galway Blue BL101456 #1F5B9C, 73 Tucker Blue BL149587 #ABC7D8, 82 Coconut Lime GR31571 #C8D85E (màu đo trên vector PDF, không suy từ tên).
- So với RIP (K liên tục): IoU 0,963 / 0,983 / 0,980 / 0,983; sai khác mật độ trung bình 0,9% / 2,2% / 0,4% / 2,3%.
- Đổi ngang 200 mm giữ tỷ lệ: cao = 200 × 123,23 / 209,25 = 117,78 mm. Xuất 4 trang, tên đúng, vùng phim 200,00 × 117,78 mm, dấu canh 4/4.
- Thứ tự trang theo tài liệu; thứ tự chạy mực chốt theo lệnh sản xuất.

## Thời gian đo (Linux, CPU đám mây; Windows sẽ khác)
| Bước | NGA2265A | GAC026619 small | GAC026619 big |
|---|---|---|---|
| Mở PDF + ảnh gốc | 0,12–0,23 s | 0,04–0,08 s | 0,01 s |
| Đo vùng hình + màu | 1,0–1,5 s | 0,4–0,7 s | 0,4 s |
| Chờ Claude | chưa đo (cần key thật) | chưa đo | — |
| Xem trước phim (100 dpi) | 0,3 s | 1,0–1,7 s | 1,5 s |
| Xuất PDF (300 dpi) + tự kiểm | 2,2–2,9 s | 9,8–16 s | 13,5 s |

Tối ưu: phân loại màu một lần cho mọi bảng (thay vì mỗi bảng một lần) và xem trước ở 100 dpi. Kết quả bản tối ưu trùng từng điểm ảnh với bản chưa tối ưu (`separate_naive`).
