"""Điểm vào cho PyInstaller.

TT_Khung_Bang.exe                       mở giao diện
TT_Khung_Bang.exe --tu-kiem MAU XUAT    tự kiểm với PDF mẫu (không cần key), ghi XUAT/tu_kiem.txt
TT_Khung_Bang.exe --tu-kiem-tong-hop XUAT   tự kiểm với PDF tổng hợp (dùng khi build)
"""
import sys


def _main():
    if len(sys.argv) >= 4 and sys.argv[1] == "--tu-kiem":
        from ttkhungbang.selftest import run
        text = run(sys.argv[2], sys.argv[3])
        try:
            print(text)
        except Exception:  # noqa: BLE001  (bản không có cửa sổ dòng lệnh)
            pass
        return 0 if "ĐẠT kiểm tra tệp" in text else 1
    if len(sys.argv) >= 3 and sys.argv[1] == "--tu-kiem-tong-hop":
        from ttkhungbang.selftest import run_synthetic
        text = run_synthetic(sys.argv[2])
        try:
            print(text)
        except Exception:  # noqa: BLE001
            pass
        return 0 if "ĐẠT kiểm tra tệp" in text else 1
    from ttkhungbang.ui import main_gui
    return main_gui()


if __name__ == "__main__":
    sys.exit(_main())
