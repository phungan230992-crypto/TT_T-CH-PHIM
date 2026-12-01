"""Kiểm thử toàn luồng giao diện (chạy không màn hình) với Claude MÔ PHỎNG.

Dữ liệu Claude ở đây là câu trả lời giả lập theo đúng lược đồ; bước gọi Claude thật phải chạy trên máy có key.
Chạy:  QT_QPA_PLATFORM=offscreen python tests/test_ui_flow.py <thư mục xuất>
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from ttkhungbang import ui  # noqa: E402

SAMPLES = os.environ.get("TTKB_SAMPLES", os.path.join(os.path.dirname(__file__), "..", "mau"))
OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/ttkb_out"
os.makedirs(OUT, exist_ok=True)


class FakeService:
    """Thay Claude thật: trả JSON theo lược đồ phần mềm yêu cầu."""
    model = "mo-phong"
    last_content = []

    def __init__(self, analysis, chat_reply):
        self.analysis, self.chat_reply = analysis, chat_reply

    def analyze(self, *a, **k):
        time.sleep(0.2)
        return self.analysis

    def _structured(self, system, messages, schema, effort="high", label=""):
        # lượt chat: tính lại cạnh còn lại theo thông số hiện tại gửi kèm (như Claude được dặn)
        txt = messages[-1]["content"][-1]["text"]
        cur = json.loads(txt.split("THÔNG SỐ HIỆN TẠI:\n", 1)[1].split("\nMàu đo được", 1)[0])
        return self.chat_reply(cur)


def wait(app, win, timeout=300):
    t = time.time()
    while win._jobs and time.time() - t < timeout:
        app.processEvents(); time.sleep(0.02)
    app.processEvents()
    assert not win._jobs, "Hết thời gian chờ"


def nga_analysis():
    return {
        "ma_mau": "NGA2265A", "trang": 1, "nen": "#6491BC",
        "sizes": [{"ten": "3T", "rong_mm": 209.25, "cao_mm": 123.23, "bu_ngang_mm": 0, "bu_doc_mm": 0,
                   "nguon": "Artwork 209.25 x 123.23 mm | 100% (phim RIP)"}],
        "phuong_an": [{"ten_phuong_an": "4 màu theo lệnh RGB", "size": "3T", "bang": [
            {"ten": "25 Navy Post BL31104", "thu_tu": 1, "che_do": "mau", "mau_nguon": ["#303954"], "tru_bang": [], "can_cu": "COLORS: 25 Navy Post BL31104", "ghi_chu": ""},
            {"ten": "40 Galway Blue BL101456", "thu_tu": 2, "che_do": "mau", "mau_nguon": ["#1F5B9C"], "tru_bang": [], "can_cu": "COLORS: 40 Galway Blue", "ghi_chu": ""},
            {"ten": "73 Tucker Blue BL149587", "thu_tu": 3, "che_do": "mau", "mau_nguon": ["#ABC7D8"], "tru_bang": [], "can_cu": "COLORS: 73 Tucker Blue", "ghi_chu": ""},
            {"ten": "82 Coconut Lime GR31571", "thu_tu": 4, "che_do": "mau", "mau_nguon": ["#C8D85E"], "tru_bang": [], "can_cu": "COLORS: 82 Coconut Lime", "ghi_chu": ""}]}],
        "can_xac_nhan": ["Thứ tự chạy mực theo lệnh sản xuất (thứ tự trên là thứ tự trang)."],
        "tom_tat": "NGA2265A 3T: 4 màu plastisol, GRAPHIC ART FILE @ 100%. Khổ hình 209,25 x 123,23 mm."}


def resize_reply(cur):
    w, h = cur["rong_mm"], cur["cao_mm"]
    nh = round(200 * h / w, 2)
    bang = [{k: p[k] for k in ("ten", "thu_tu", "che_do", "mau_nguon", "tru_bang", "can_cu", "ghi_chu")} for p in cur["bang"]]
    return {"tra_loi": f"Ngang 200 mm, giữ tỷ lệ: cao = 200 x {h} / {w} = {nh} mm.", "co_de_xuat": True,
            "de_xuat": {"size": cur["size"], "rong_mm": 200, "cao_mm": nh, "bu_ngang_mm": cur["bu_ngang_mm"],
                        "bu_doc_mm": cur["bu_doc_mm"], "nen": cur["nen"], "bang": bang},
            "giai_thich_thay_doi": [f"Rộng {w} → 200 mm", f"Cao {h} → {nh} mm (giữ tỷ lệ)"]}


def gac_analysis():
    cc = "Phim thợ: 1/6 CLEAR, 2/6 LÓT TRẮNG TRỪ ĐEN"
    return {
        "ma_mau": "GAC026619", "trang": 1, "nen": "#F6BAD3",
        "sizes": [{"ten": "small size", "rong_mm": 339, "cao_mm": 368, "bu_ngang_mm": 4.8, "bu_doc_mm": 5.2, "nguon": "W: 339mm x H: 368mm(+4.8,+5.2)"},
                  {"ten": "big size", "rong_mm": 405, "cao_mm": 440, "bu_ngang_mm": 5.5, "bu_doc_mm": 6, "nguon": "W: 405mm x H: 440mm(+5.5,+6)"}],
        "phuong_an": [{"ten_phuong_an": "6 bảng theo phim thợ", "size": "small size", "bang": [
            {"ten": "CLEAR", "thu_tu": 1, "che_do": "tat_ca", "mau_nguon": [], "tru_bang": [], "can_cu": cc, "ghi_chu": ""},
            {"ten": "LÓT TRẮNG TRỪ ĐEN", "thu_tu": 2, "che_do": "lot_trang", "mau_nguon": [], "tru_bang": ["MÀU B"], "can_cu": cc, "ghi_chu": ""},
            {"ten": "MÀU A", "thu_tu": 3, "che_do": "mau", "mau_nguon": ["#E5EAEA"], "tru_bang": [], "can_cu": "A = GJ White-01", "ghi_chu": ""},
            {"ten": "MÀU C", "thu_tu": 4, "che_do": "mau", "mau_nguon": ["#DD3527"], "tru_bang": [], "can_cu": "C = 18-1561 TCX", "ghi_chu": ""},
            {"ten": "MÀU D", "thu_tu": 5, "che_do": "mau", "mau_nguon": ["#5086C5"], "tru_bang": [], "can_cu": "D = 17-4041 TCX", "ghi_chu": ""},
            {"ten": "MÀU B", "thu_tu": 6, "che_do": "mau", "mau_nguon": ["#171A1D"], "tru_bang": [], "can_cu": "B = GJ Black-01", "ghi_chu": ""}]},
            {"ten_phuong_an": "6 bảng big", "size": "big size", "bang": []}],
        "can_xac_nhan": ["Mức bù mép giữa các màu chưa ghi trên phim."],
        "tom_tat": "GAC026619: 2 size, 6 bảng mỗi size theo phim thợ."}


def screenshot(win, name):
    win.grab().save(os.path.join(OUT, name))


def main():
    app = QApplication.instance() or QApplication(sys.argv)
    ui.theme.apply(app)
    report = {}

    # 1) Màn hình key: bỏ trống key
    dlg = ui.KeyDialog()
    dlg.test()
    report["key_trong"] = dlg.status.text()
    assert "Chưa nhập API key" in dlg.status.text()
    assert dlg.key.echoMode() == ui.QLineEdit.Password
    dlg.go_offline()
    assert dlg.offline and dlg.service is None
    report["offline"] = "Dùng offline: vào phần mềm không cần key"

    # 2) Offline: tách bằng thông số nhập tay
    win = ui.MainWindow(None); win.resize(1600, 950); win.show()
    t = time.time(); win.open_pdf(f"{SAMPLES}/NGA2265A__tai_lieu.pdf"); wait(app, win)
    assert not win.a_analyze.isEnabled()
    win.sp_w.setValue(209.25); win.ck_ratio.setChecked(False); win.sp_h.setValue(123.23)
    win.read_form()
    from ttkhungbang.models import Plate
    win.plan.bang = [Plate("NAVY", 1, "mau", ["#303954"])]
    win.fill_form(); win.preview(); wait(app, win)
    assert len(win.films) == 1
    report["offline_tach"] = "1 bảng nhập tay, xem trước được"
    win.close()

    # 3) NGA2265A với Claude mô phỏng
    win = ui.MainWindow(FakeService(nga_analysis(), resize_reply)); win.resize(1600, 950); win.show()
    win.open_pdf(f"{SAMPLES}/NGA2265A__tai_lieu.pdf"); wait(app, win)
    win.open_ref(f"{SAMPLES}/NGA2265A_3T_4_bang_RIP.pdf")
    screenshot(win, "nga_1_mo_pdf.png")
    win.analyze(); wait(app, win)
    p = win.plan
    assert len(p.bang) == 4 and p.rong_mm == 209.25, (len(p.bang), p.rong_mm)
    report["nga_phan_tich"] = {"so_bang": len(p.bang), "kho": [p.rong_mm, p.cao_mm], "vung_cat_mm": p.vung_cat_mm}
    win.chat_in.setText("Đổi khổ ngang xuống 200 mm, giữ tỷ lệ"); win.send_chat(); wait(app, win)
    assert win.pending_proposal
    win.apply_proposal(auto_confirm=True)
    assert abs(win.plan.rong_mm - 200) < 1e-6 and abs(win.plan.cao_mm - 117.78) < 0.01, (win.plan.rong_mm, win.plan.cao_mm)
    assert len(win.plan.bang) == 4
    win.preview(); wait(app, win)
    for i in range(4):
        win.show_film(i); app.processEvents(); screenshot(win, f"nga_2_phim_{i + 1}.png")
    win.export(os.path.join(OUT, "NGA2265A_3T_200mm_4_bang.pdf"), quiet=True); wait(app, win)
    report["nga_xuat"] = win.last_export
    report["nga_thoi_gian"] = win.timings
    assert win.last_export["dat"] and win.last_export["so_trang"] == 4
    win.col_result.btn.setChecked(True); app.processEvents(); screenshot(win, "nga_3_ket_qua.png")
    win.close()

    # 4) GAC026619 small với Claude mô phỏng
    win = ui.MainWindow(FakeService(gac_analysis(), resize_reply)); win.resize(1600, 950); win.show()
    win.open_pdf(f"{SAMPLES}/GAC026619__TAI_LIEU.pdf"); wait(app, win)
    win.open_ref(f"{SAMPLES}/GAC026619__FIM.pdf")
    win.analyze(); wait(app, win)
    p = win.plan
    assert [b.ten for b in p.plates_sorted()] == ["CLEAR", "LÓT TRẮNG TRỪ ĐEN", "MÀU A", "MÀU C", "MÀU D", "MÀU B"]
    assert (p.rong_mm, p.cao_mm, p.bu_ngang_mm, p.bu_doc_mm) == (339, 368, 4.8, 5.2)
    win.cb_kieu.setCurrentIndex(1)  # phim thợ là nét
    win.preview(); wait(app, win)
    for i in range(6):
        win.show_film(i); app.processEvents(); screenshot(win, f"gac_small_phim_{i + 1}.png")
    win.export(os.path.join(OUT, "GAC026619_small_6_bang.pdf"), quiet=True); wait(app, win)
    report["gac_small_xuat"] = win.last_export
    report["gac_small_thoi_gian"] = win.timings
    assert win.last_export["dat"] and win.last_export["so_trang"] == 6
    # đổi sang size big bằng danh sách size
    win.cb_size.setCurrentIndex(1); app.processEvents()
    assert (win.plan.rong_mm, win.plan.cao_mm) == (405, 440)
    win.export(os.path.join(OUT, "GAC026619_big_6_bang.pdf"), quiet=True); wait(app, win)
    report["gac_big_xuat"] = win.last_export
    assert win.last_export["dat"]
    win.close()

    with open(os.path.join(OUT, "ket_qua_ui.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2, default=str)
    print(json.dumps(report, ensure_ascii=False, indent=1, default=str))
    print("TẤT CẢ BƯỚC GIAO DIỆN ĐẠT")


if __name__ == "__main__":
    main()
