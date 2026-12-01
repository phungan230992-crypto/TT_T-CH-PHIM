"""Tự kiểm tách phim không cần Claude: TT_Khung_Bang.exe --tu-kiem <thư mục mẫu> <thư mục xuất>

Thư mục mẫu cần: GAC026619__TAI_LIEU.pdf, NGA2265A__tai_lieu.pdf (tuỳ chọn: GAC026619__FIM.pdf).
Ghi các PDF phim và tu_kiem.txt vào thư mục xuất.
"""
from __future__ import annotations

import os
import time

from . import pdftools as T
from . import separation as S
from .models import Plan, Plate


def _nga(d, info):
    p = Plan(ma_mau="NGA2265A", size="3T", rong_mm=209.25, cao_mm=123.23,
             vung_cat_mm=T.rect_pt_to_mm(info.art_rect), vung_cat_nguon="đo tự động", nen=info.ground_hex)
    p.bang = [Plate("25 Navy Post BL31104", 1, "mau", ["#303954"]), Plate("40 Galway Blue BL101456", 2, "mau", ["#1F5B9C"]),
              Plate("73 Tucker Blue BL149587", 3, "mau", ["#ABC7D8"]), Plate("82 Coconut Lime GR31571", 4, "mau", ["#C8D85E"])]
    return p


def _gac(d, info, big=False):
    W, H, bw, bh = (405, 440, 5.5, 6) if big else (339, 368, 4.8, 5.2)
    p = Plan(ma_mau="GAC026619", size="big size" if big else "small size", rong_mm=W, cao_mm=H, bu_ngang_mm=bw,
             bu_doc_mm=bh, vung_cat_mm=T.rect_pt_to_mm(info.art_rect), nen=info.ground_hex, kieu_phim="net")
    p.bang = [Plate("CLEAR", 1, "tat_ca"), Plate("LÓT TRẮNG TRỪ ĐEN", 2, "lot_trang", tru_bang=["MÀU B"]),
              Plate("MÀU A", 3, "mau", ["#E5EAEA"]), Plate("MÀU C", 4, "mau", ["#DD3527"]),
              Plate("MÀU D", 5, "mau", ["#5086C5"]), Plate("MÀU B", 6, "mau", ["#171A1D"])]
    return p


def run(sample_dir: str, out_dir: str) -> str:
    from .ui import verify_export
    os.makedirs(out_dir, exist_ok=True)
    lines = [f"TT Khung Bảng — tự kiểm {time.strftime('%Y-%m-%d %H:%M:%S')}"]
    jobs = [("NGA2265A__tai_lieu.pdf", "NGA2265A_3T_4_bang.pdf", _nga, {}),
            ("NGA2265A__tai_lieu.pdf", "NGA2265A_3T_200mm_4_bang.pdf", _nga, {"w": 200}),
            ("GAC026619__TAI_LIEU.pdf", "GAC026619_small_6_bang.pdf", _gac, {}),
            ("GAC026619__TAI_LIEU.pdf", "GAC026619_big_6_bang.pdf", _gac, {"big": True})]
    all_ok = True
    for src, out, fn, kw in jobs:
        path = os.path.join(sample_dir, src)
        if not os.path.exists(path):
            lines.append(f"BỎ QUA {out}: không có {src}")
            continue
        t0 = time.time(); d = T.open_pdf(path); d[0].get_pixmap(dpi=72); t_open = time.time() - t0
        t0 = time.time(); info = S.detect_page(d, 0); t_det = time.time() - t0
        plan = fn(d, info, **({"big": kw["big"]} if "big" in kw else {}))
        if "w" in kw:  # đổi ngang, giữ tỷ lệ
            plan.cao_mm = round(kw["w"] * plan.cao_mm / plan.rong_mm, 2); plan.rong_mm = kw["w"]
        t0 = time.time(); S.separate(S.render_art(d, plan, 100)); t_prev = time.time() - t0
        t0 = time.time()
        films = S.separate(S.render_art(d, plan))
        S.export_pdf(os.path.join(out_dir, out), plan, films)
        t_exp = time.time() - t0
        rep = verify_export(os.path.join(out_dir, out), plan)
        all_ok &= rep["dat"]
        lines.append(f"\n== {out}: {'ĐẠT' if rep['dat'] else 'KHÔNG ĐẠT'}")
        lines.append(f"   vùng hình đo {T.rect_pt_to_mm(info.art_rect)}; bỏ {info.removed} nét chú thích")
        lines.append(f"   khổ thiết kế {plan.rong_mm:g} x {plan.cao_mm:g} mm; khổ phim có bù {plan.film_w_mm:g} x {plan.film_h_mm:g} mm")
        lines.append(f"   thời gian: mở PDF {t_open:.2f}s, đo vùng {t_det:.2f}s, xem trước {t_prev:.2f}s, xuất {t_exp:.2f}s")
        lines += ["   " + x for x in rep["chi_tiet"]]
    lines.append("\nKẾT LUẬN: " + ("ĐẠT kiểm tra tệp" if all_ok else "CÓ LỖI"))
    text = "\n".join(lines)
    with open(os.path.join(out_dir, "tu_kiem.txt"), "w", encoding="utf-8") as f:
        f.write(text)
    return text


def make_synthetic(path: str) -> None:
    """PDF thử tổng hợp (không chứa dữ liệu công ty): nền hồng, 3 màu, một mũi tên chú thích cắt ngang biên nền."""
    import pymupdf as fitz
    d = fitz.open()
    pg = d.new_page(width=595, height=842)
    pg.draw_rect(fitz.Rect(60, 200, 460, 600), color=None, fill=(0.96, 0.73, 0.83))
    pg.draw_rect(fitz.Rect(100, 240, 300, 320), color=None, fill=(0.09, 0.10, 0.11))        # đen
    pg.draw_circle(fitz.Point(330, 420), 70, color=None, fill=(0.87, 0.21, 0.15))           # đỏ
    pg.draw_rect(fitz.Rect(120, 480, 420, 560), color=None, fill=(0.90, 0.92, 0.92))        # trắng
    pg.draw_line(fitz.Point(395, 420), fitz.Point(540, 420), color=(0.93, 0.11, 0.14), width=1)  # mũi tên
    pg.draw_polyline([fitz.Point(402, 414), fitz.Point(394, 420), fitz.Point(402, 426)], color=None,
                     fill=(0.93, 0.11, 0.14), closePath=True)
    pg.insert_text(fitz.Point(545, 424), "C", fontsize=12)
    d.save(path)


def run_synthetic(out_dir: str) -> str:
    """Tự kiểm không cần mẫu công ty: dùng cho bước kiểm tra khi build."""
    import numpy as np
    from .ui import verify_export
    os.makedirs(out_dir, exist_ok=True)
    src = os.path.join(out_dir, "mau_tong_hop.pdf")
    make_synthetic(src)
    d = T.open_pdf(src)
    info = S.detect_page(d, 0)
    p = Plan(ma_mau="THU", size="M", rong_mm=200, cao_mm=200, bu_ngang_mm=2, bu_doc_mm=2,
             vung_cat_mm=T.rect_pt_to_mm(info.art_rect), nen=info.ground_hex, kieu_phim="net", dpi=150)
    p.bang = [Plate("CLEAR", 1, "tat_ca"), Plate("LÓT TRẮNG TRỪ ĐEN", 2, "lot_trang", tru_bang=["ĐEN"]),
              Plate("ĐỎ", 3, "mau", ["#DE3626"]), Plate("TRẮNG", 4, "mau", ["#E6EBEB"]), Plate("ĐEN", 5, "mau", ["#171A1C"])]
    films = S.separate(S.render_art(d, p))
    red = films[2][1] < 128
    # mũi tên không được dính vào bảng ĐỎ: cột phải của bảng (ngoài hình tròn) phải trống
    arrow_free = not red[:, int(red.shape[1] * 0.97):].any()
    out = os.path.join(out_dir, "mau_tong_hop_5_bang.pdf")
    S.export_pdf(out, p, films)
    rep = verify_export(out, p)
    ok = rep["dat"] and info.removed >= 2 and arrow_free
    text = (f"Tự kiểm tổng hợp: {'ĐẠT kiểm tra tệp' if ok else 'CÓ LỖI'}\n"
            f"bỏ {info.removed} nét chú thích; mũi tên không dính bảng đỏ: {arrow_free}\n" + "\n".join(rep["chi_tiet"]))
    with open(os.path.join(out_dir, "tu_kiem.txt"), "w", encoding="utf-8") as f:
        f.write(text)
    del np
    return text
