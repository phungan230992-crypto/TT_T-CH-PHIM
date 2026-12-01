"""Kiểm giao diện ở chế độ offline với NGA2265A 3T, màn hình 1366x768 phóng đại 125%.

Chạy:  QT_QPA_PLATFORM=offscreen QT_SCALE_FACTOR=1.25 python tests/test_offline_nga.py <thư mục xuất> [PDF bản trước]
- Mở PDF, nhập 4 bảng như lệnh (không dùng Claude), lập lệnh tách, tách, xem từng bảng, xuất PDF RIP.
- Chụp ảnh: màn hình key, màn hình chính khi đã mở mẫu, màn hình kết quả tách.
- Nếu đưa PDF bản trước: so số trang, tên bảng, khổ trang, dấu canh và điểm ảnh từng bảng.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np  # noqa: E402
import pymupdf as fitz  # noqa: E402
from PySide6.QtWidgets import QApplication, QToolButton  # noqa: E402

from ttkhungbang import ui  # noqa: E402
from ttkhungbang.models import Plate  # noqa: E402

SAMPLES = os.environ.get("TTKB_SAMPLES", os.path.join(os.path.dirname(__file__), "..", "mau"))
OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/ttkb_offline"
REF = sys.argv[2] if len(sys.argv) > 2 else ""
os.makedirs(OUT, exist_ok=True)
W, H = 1366, 768                     # điểm ảnh màn hình thật


def wait(app, win, t=600):
    t0 = time.time()
    while (win._jobs or win._busy_timer.isActive()) and time.time() - t0 < t:
        app.processEvents(); time.sleep(0.02)
    app.processEvents()


def shot(w, name):
    w.grab().save(os.path.join(OUT, name))


def visible_ok(win, widgets):
    """Nút nằm trọn trong cửa sổ và không bị cắt chữ."""
    bad = []
    for b in widgets:
        if not b.isVisible():
            bad.append(f"{b.text()}: không hiện"); continue
        tl = b.mapTo(win, b.rect().topLeft()); br = b.mapTo(win, b.rect().bottomRight())
        if tl.x() < 0 or tl.y() < 0 or br.x() > win.width() or br.y() > win.height():
            bad.append(f"{b.text()}: ra ngoài cửa sổ")
        if b.width() < b.sizeHint().width() - 2:
            bad.append(f"{b.text()}: bị cắt chữ ({b.width()} < {b.sizeHint().width()})")
    return bad


def page_signature(path):
    d = fitz.open(path)
    sig = {"so_trang": d.page_count, "toc": [t[1] for t in d.get_toc()], "trang": []}
    for pg in d:
        pix = pg.get_pixmap(dpi=72, colorspace=fitz.csGRAY)
        a = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w)
        lines = sorted((round(p.x, 2), round(p.y, 2)) for dr in pg.get_drawings() for it in dr["items"]
                       if it[0] == "l" for p in it[1:3])
        sig["trang"].append({"kho_pt": [round(pg.rect.width, 2), round(pg.rect.height, 2)], "anh": a,
                             "net_ve": lines, "chu": pg.get_text().strip()})
    return sig


def main():
    app = QApplication.instance() or QApplication(sys.argv)
    ui.theme.apply(app)
    scale = float(os.environ.get("QT_SCALE_FACTOR", "1"))
    lw, lh = int(W / scale), int(H / scale)
    rep = {"man_hinh": f"{W}x{H} điểm ảnh, phóng đại {scale:.0%} → {lw}x{lh} đơn vị giao diện"}

    dlg = ui.KeyDialog(); dlg.resize(560, 10); dlg.show(); app.processEvents()
    shot(dlg, "1_man_hinh_nhap_key.png")
    dlg.test(); assert "Chưa nhập API key" in dlg.status.text()
    dlg.go_offline(); assert dlg.service is None

    # cửa sổ phóng to trên màn hình 1366x768: trừ thanh tác vụ (~40) và thanh tiêu đề (~30)
    win = ui.MainWindow(None); win.resize(lw, lh - 70); win.show(); app.processEvents()
    rep["kich_thuoc_cua_so"] = [win.width(), win.height()]
    assert win.width() <= lw and win.height() <= lh - 70, (win.width(), win.height(), win.minimumSizeHint())
    rep["nut_khi_chua_mo"] = {a.text(): (a.isEnabled(), a.toolTip()) for a in
                              (win.a_open, win.a_analyze, win.a_order, win.a_preview, win.a_export)}
    assert not win.a_export.isEnabled() and "Mở mẫu PDF trước" in win.a_export.toolTip()
    t = time.time(); win.open_pdf(f"{SAMPLES}/NGA2265A__tai_lieu.pdf"); wait(app, win)
    rep["mo_pdf_va_do_giay"] = round(time.time() - t, 2)
    assert "Đang dùng offline" in win.lbl_conn.text()
    assert not win.a_analyze.isEnabled() and "offline" in win.a_analyze.toolTip()
    shot(win, "2_man_hinh_chinh_da_mo_mau.png")

    # nhập như lệnh sản xuất NGA2265A 3T (VI_DU.md)
    win.ed_ma.setText("NGA2265A")
    win.ck_ratio.setChecked(False); win.sp_w.setValue(209.25); win.sp_h.setValue(123.23); win.ck_ratio.setChecked(True)
    win.read_form(); win.plan.size = "3T"
    win.plan.bang = [Plate("25 Navy Post BL31104", 1, "mau", ["#303954"]),
                     Plate("40 Galway Blue BL101456", 2, "mau", ["#1F5B9C"]),
                     Plate("73 Tucker Blue BL149587", 3, "mau", ["#ABC7D8"]),
                     Plate("82 Coconut Lime GR31571", 4, "mau", ["#C8D85E"])]
    win.fill_form()
    assert win.current_step() == 3
    win._quiet_order = True; win.make_order(); assert win.order_snapshot
    assert win.current_step() == 4
    t = time.time(); win.preview(); wait(app, win); rep["tach_bang_giay"] = round(time.time() - t, 2)
    assert len(win.films) == 4 and win.view_mode == "bang"
    names = []
    for i in range(4):
        win.show_film(i); app.processEvents(); names.append(win.lbl_film.text())
        if i == 0:
            shot(win, "3_ket_qua_tach_bang_1.png")
    rep["ten_bang_dang_xem"] = names
    win.set_view_mode("ca_hai"); app.processEvents(); shot(win, "4_song_song_bang_4.png")
    win.zoom(1.25); win.zoom_fit()
    out = os.path.join(OUT, "NGA2265A_3T_4_bang.pdf")
    t = time.time(); win.export(out, quiet=True); wait(app, win); rep["xuat_giay"] = round(time.time() - t, 2)
    assert win.last_export["dat"] and win.last_export["so_trang"] == 4
    assert win.banner.isVisible() and win.btn_folder.isVisible()
    rep["xuat"] = win.last_export
    app.processEvents(); shot(win, "5_da_xuat_pdf.png")

    steps = [b for b in win.findChildren(QToolButton) if b.objectName() == "stepbtn"]
    rep["nut_bi_khuat"] = visible_ok(win, steps + [win.btn_folder, win.btn_ai_show])
    win.toggle_ai(True); app.processEvents(); shot(win, "6_mo_khung_ki_thuat_ai.png")
    assert win.width() <= lw, win.width()
    rep["nut_bi_khuat_khi_mo_ai"] = visible_ok(win, steps + [win.btn_send, win.btn_apply])
    assert win.btn_send.text() == "Gửi Kĩ Thuật AI"

    if REF:
        a, b = page_signature(REF), page_signature(out)
        cmp = {"so_trang": a["so_trang"] == b["so_trang"], "ten_bang": a["toc"] == b["toc"], "trang": []}
        for pa, pb in zip(a["trang"], b["trang"]):
            same = pa["anh"].shape == pb["anh"].shape
            diff = int((np.abs(pa["anh"].astype(int) - pb["anh"].astype(int)) > 0).sum()) if same else -1
            cmp["trang"].append({"kho_pt": pa["kho_pt"] == pb["kho_pt"], "dau_canh_net_ve": pa["net_ve"] == pb["net_ve"],
                                 "chu": pa["chu"] == pb["chu"], "diem_anh_khac": diff})
        cmp["giong_het"] = (cmp["so_trang"] and cmp["ten_bang"] and
                            all(p["kho_pt"] and p["dau_canh_net_ve"] and p["chu"] and p["diem_anh_khac"] == 0
                                for p in cmp["trang"]))
        rep["so_voi_ban_truoc"] = cmp
        assert cmp["giong_het"], cmp
    with open(os.path.join(OUT, "ket_qua_offline.json"), "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=1, default=str)
    print(json.dumps(rep, ensure_ascii=False, indent=1, default=str))
    print("KIỂM OFFLINE NGA2265A: ĐẠT")


if __name__ == "__main__":
    main()
