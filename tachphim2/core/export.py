"""Xuất MỘT file PDF: trang tổng hợp (duyệt) + trang bố trí khung hàng ngang + phim 1:1 từng khung từng size.
Tùy chọn: TIFF chưa tram từng khung cho RIP (cùng hệ tọa độ, cùng khổ, cùng dấu canh)."""
from __future__ import annotations

import io
import os
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pymupdf as fitz
from PIL import Image, ImageDraw

from .color import rgb2hex
from .models import ROLES, STATUS
from .separate import Result, simulate

MM = 72 / 25.4


def _asset(name):
    base = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent.parent))
    p = base / 'assets' / name
    if not p.exists():
        p = Path(__file__).resolve().parent.parent / 'assets' / name
    return str(p)


def _png(arr, mode=None, dpi=None):
    im = Image.fromarray(arr) if mode is None else Image.fromarray(arr).convert(mode)
    b = io.BytesIO()
    kw = {'dpi': (dpi, dpi)} if dpi else {}
    im.save(b, 'PNG', optimize=False, compress_level=6, **kw)
    return b.getvalue()


def plate_at_size(result: Result, k: int, width_mm: float, ppi: int, workshop):
    """Kênh k dựng lại ở khổ đầu ra (từ dữ liệu sắc độ liên tục, KHÔNG co giãn phim đã tram).
    Trả về ảnh phim: 0 = đen = có mực."""
    ink = result.inks[k]
    ch = result.channels[..., k]
    Wp = int(round(width_mm / 25.4 * ppi))
    Hp = int(round(Wp * ch.shape[0] / ch.shape[1]))
    im = Image.fromarray(ch)
    if result.method == 'spot':
        v = np.array(im.resize((Wp, Hp), Image.BOX if Wp < ch.shape[1] else Image.BILINEAR))
        v = (v >= 128).astype(np.float32)
    else:
        v = np.array(im.resize((Wp, Hp), Image.LANCZOS)).astype(np.float32) / 255
        v = np.clip(v * ink.gain, 0, 1)
        v[v < workshop.min_dot] = 0
        v[v > workshop.max_dot] = 1
    return np.round(255 - v * 255).astype(np.uint8)


def _reg_mark(page, cx, cy, r=4 * MM):
    page.draw_circle((cx, cy), r * 0.55, color=(0, 0, 0), width=0.6)
    page.draw_line((cx - r, cy), (cx + r, cy), color=(0, 0, 0), width=0.6)
    page.draw_line((cx, cy - r), (cx, cy + r), color=(0, 0, 0), width=0.6)


class _Doc:
    def __init__(self):
        self.doc = fitz.open()
        self.font = _asset('DejaVuSans.ttf')
        self.bold = _asset('DejaVuSans-Bold.ttf')

    def page(self, w_mm, h_mm):
        p = self.doc.new_page(width=w_mm * MM, height=h_mm * MM)
        p.insert_font(fontname='vn', fontfile=self.font)
        p.insert_font(fontname='vnb', fontfile=self.bold)
        return p

    @staticmethod
    def text(p, x_mm, y_mm, s, size=9, bold=False, color=(0, 0, 0)):
        p.insert_text((x_mm * MM, y_mm * MM), s, fontname='vnb' if bold else 'vn', fontsize=size, color=color)


def export_pdf(path, result: Result, src, job: dict, sizes, workshop, compare_rows=None,
               progress=None, tiff_dir=None):
    """job: ma_hang, phien_ban, trang_thai, ghi_chu. sizes: list[SizeSpec] đã bật."""
    D = _Doc()
    code = job.get('ma_hang') or 'MAU'
    ver = job.get('phien_ban') or 'v0.1'
    status = job.get('trang_thai') or STATUS[1]
    ppi = workshop.film_ppi if result.method == 'sim' else max(workshop.film_ppi, 600)
    n = len(result.inks)
    tag = 'NÉT ĐẶC (không cần tram)' if result.method == 'spot' else 'CHƯA TRAM (RIP xưởng tram)'

    # ---------------- Trang 1: tổng hợp duyệt (A3 ngang)
    p = D.page(420, 297)
    D.text(p, 12, 14, f'{code}  —  Tách màu {"Spot" if result.method == "spot" else "Simulated Process"} '
           f'{n} khung  —  {ver}', 16, True)
    D.text(p, 12, 21, f'Trạng thái: {status.upper()}. Phim {tag}. Ngày {date.today():%d/%m/%Y}. '
           f'Phần mềm TT Tách Phim 2.0.', 9, color=(0.7, 0, 0))
    meas = all(i.measured for i in result.inks)
    D.text(p, 12, 26, ('Màu mực: ĐÃ ĐO.' if meas else 'Màu mực: ƯỚC LƯỢNG, chưa đo trên vải thật — mô phỏng chỉ để so sánh, '
                       'không thay cho in thử.') + ('  Thông số xưởng: đã nghiệm thu.' if workshop.accepted
                                                    else '  Thông số tram/lưới: ĐỀ XUẤT, chờ xưởng chốt.'), 8)
    from .color import l2u8, s2l
    a = src.alpha[..., None].astype(np.float32)
    orig = l2u8(a * s2l(src.rgb).astype(np.float32) + (1 - a) * s2l(result.fabric).astype(np.float32))
    sim, _ = simulate(result, 900_000)
    simB, _ = simulate(result, 400_000, fabric=(24, 24, 26))
    simW, _ = simulate(result, 400_000, fabric=(244, 244, 242))
    imgs = [(orig, 'Gốc trên vải đã chọn'), (sim, 'Mô phỏng sau in (từ kênh đã tách)'),
            (simB, 'Mô phỏng trên vải đen'), (simW, 'Mô phỏng trên vải trắng')]
    box_w, box_h, x = 96, 120, 12
    for arr, lab in imgs:
        h, w = arr.shape[:2]
        s = min(box_w / w, box_h / h)
        im = Image.fromarray(arr); im.thumbnail((1100, 1100))
        r = fitz.Rect(x * MM, 32 * MM, (x + w * s) * MM, (32 + h * s) * MM)
        p.insert_image(r, stream=_png(np.array(im)))
        D.text(p, x, 32 + box_h + 5, lab, 9)
        x += box_w + 6
    y = 166
    D.text(p, 12, y, 'Thứ tự in và thông số khung', 11, True); y += 6
    cols = [12, 22, 52, 102, 132, 152, 172, 198, 268, 300]
    hdr = ['TT', 'Mã khung', 'Màu mực', 'Vai trò', 'sRGB', 'Phủ TB', 'Đo/ước', 'Tram đề xuất', 'Lưới', 'Ghi chú']
    for cx, hh in zip(cols, hdr):
        D.text(p, cx, y, hh, 8, True)
    art = src.alpha > 0.05
    step = max(1, int(np.sqrt(result.channels.shape[0] * result.channels.shape[1] / 1e6)))
    art_s = art[::step, ::step][:result.channels[::step, ::step].shape[0], :result.channels[::step, ::step].shape[1]] \
        if art.shape == result.channels.shape[:2] else None
    for k, ink in enumerate(result.inks):
        y += 5.2
        chs = result.channels[::step, ::step, k].astype(np.float32) / 255
        cov = float(chs[art_s].mean()) if art_s is not None and art_s.any() else float(chs.mean())
        p.draw_rect(fitz.Rect(52 * MM - 9, (y - 2.6) * MM, 52 * MM - 2, (y + 0.2) * MM),
                    fill=tuple(c / 255 for c in ink.rgb), color=(0, 0, 0), width=0.3)
        screen = 'Nét đặc' if result.method == 'spot' else f'{workshop.lpi:g} lpi, {workshop.dot}, {workshop.angle:g}°'
        row = [str(k + 1), f'{code}-{k + 1:02d}', ink.name, ROLES.get(ink.role, ink.role), rgb2hex(ink.rgb),
               f'{cov * 100:.1f}%', 'Đo' if ink.measured else 'Ước lượng', screen, ink.mesh, ink.note[:60]]
        for cx, v in zip(cols, row):
            D.text(p, cx, y, v, 8)
    y += 9
    st = result.stats
    if st:
        D.text(p, 12, y, f'Mô phỏng (chưa đo kiểm): ΔE00 trung bình {st["de_mean"]:.2f}; P95 {st["de_p95"]:.2f}; '
               f'{st["de_lt3"] * 100:.0f}% điểm ảnh ΔE00<3, {st["de_lt5"] * 100:.0f}% <5.', 9)
        y += 5
    if compare_rows:
        D.text(p, 12, y, 'So sánh phương án (mô phỏng nhanh, độ phân giải thấp): ' + ';  '.join(
            f'{r["n"]} khung ΔE {r["de_mean"]:.2f}' for r in compare_rows), 9)
        y += 5
    D.text(p, 12, y, f'Sizes: ' + ';  '.join(f'{s.name} {s.width_mm:.0f}×{s.width_mm * src.height_mm / src.width_mm:.0f} mm'
                                             for s in sizes), 9)
    y += 5
    D.text(p, 12, y, f'Lót trắng co {workshop.choke_mm:g} mm' + (f'; bù chồng màu {workshop.trap_mm:g} mm' if result.method == 'spot'
                                                                 else f'; điểm <{workshop.min_dot * 100:.0f}% bỏ, >{workshop.max_dot * 100:.0f}% thành đặc')
           + f'; phim {ppi} ppi. Bù dot gain: áp đường cong của xưởng trong RIP. Không co giãn phim đã tram.', 9)
    y += 5
    if job.get('ghi_chu'):
        D.text(p, 12, y, 'Ghi chú: ' + job['ghi_chu'][:180], 9)
        y += 5
    if job.get('phan_tich'):
        y += 3
        D.text(p, 12, y, 'Phân tích mẫu (tự động)', 10, True)
        for line in job['phan_tich'][:9]:
            y += 4.6
            D.text(p, 14, y, '• ' + line[:200], 7.5)
    if progress:
        progress(0.05)

    # ---------------- Trang 2: bố trí các khung theo hàng ngang
    p = D.page(420, 297)
    D.text(p, 12, 14, f'{code} — Bố trí {n} khung theo thứ tự in (đen = có mực)', 14, True)
    cw = (420 - 24 - (n - 1) * 4) / n
    for k, ink in enumerate(result.inks):
        ch = result.channels[..., k]
        im = Image.fromarray(255 - ch); im.thumbnail((700, 700))
        h, w = ch.shape
        s = min(cw / w, 200 / h)
        x0 = 12 + k * (cw + 4)
        p.draw_rect(fitz.Rect(x0 * MM, 30 * MM, (x0 + cw) * MM, (30 + h * s) * MM), color=(0.6, 0.6, 0.6), width=0.4)
        p.insert_image(fitz.Rect(x0 * MM, 30 * MM, (x0 + w * s) * MM, (30 + h * s) * MM), stream=_png(np.array(im)))
        p.draw_rect(fitz.Rect(x0 * MM, (36 + h * s) * MM, (x0 + 6) * MM, (40 + h * s) * MM),
                    fill=tuple(c / 255 for c in ink.rgb), color=(0, 0, 0), width=0.3)
        D.text(p, x0 + 8, 40 + h * s, f'{k + 1}. {ink.name}', 8, True)
        D.text(p, x0, 46 + h * s, ROLES.get(ink.role, ink.role), 7)

    # ---------------- Phim 1:1
    m = workshop.margin_mm
    total = len(sizes) * n
    done = 0
    for sz in sizes:
        hmm = sz.width_mm * result.channels.shape[0] / result.channels.shape[1]
        for k, ink in enumerate(result.inks):
            film = plate_at_size(result, k, sz.width_mm, ppi, workshop)
            p = D.page(sz.width_mm + 2 * m, hmm + 2 * m)
            r = fitz.Rect(m * MM, m * MM, (m + sz.width_mm) * MM, (m + hmm) * MM)
            if result.method == 'spot':
                p.insert_image(r, stream=_png(film, '1', ppi), keep_proportion=False)
            else:
                p.insert_image(r, stream=_png(film, None, ppi), keep_proportion=False)
            W, H = (sz.width_mm + 2 * m) * MM, (hmm + 2 * m) * MM
            for cx, cy in ((W / 2, m * MM / 2), (W / 2, H - m * MM / 2), (m * MM / 2, H / 2), (W - m * MM / 2, H / 2)):
                _reg_mark(p, cx, cy)
            lab = (f'{code} | Size {sz.name} {sz.width_mm:.0f}×{hmm:.0f} mm | Khung {k + 1}/{n} {ink.name} | '
                   f'{tag} | {ver} | {status}')
            D.text(p, m + 8, m / 2 - 2.5, lab, 7)
            if tiff_dir:
                os.makedirs(tiff_dir, exist_ok=True)
                canvas = np.full((int(round((hmm + 2 * m) / 25.4 * ppi)), int(round((sz.width_mm + 2 * m) / 25.4 * ppi))),
                                 255, np.uint8)
                off = int(round(m / 25.4 * ppi))
                canvas[off:off + film.shape[0], off:off + film.shape[1]] = film
                cim = Image.fromarray(canvas)
                d = ImageDraw.Draw(cim)
                rr = int(4 / 25.4 * ppi)
                for cx, cy in ((cim.width // 2, off // 2), (cim.width // 2, cim.height - off // 2),
                               (off // 2, cim.height // 2), (cim.width - off // 2, cim.height // 2)):
                    d.ellipse([cx - rr * .55, cy - rr * .55, cx + rr * .55, cy + rr * .55], outline=0, width=2)
                    d.line([cx - rr, cy, cx + rr, cy], fill=0, width=2); d.line([cx, cy - rr, cx, cy + rr], fill=0, width=2)
                kind = 'NET-DAC' if result.method == 'spot' else 'CHUA-TRAM'
                fn = f'{code}_{sz.name}_{k + 1:02d}_{_ascii(ink.name)}_{kind}_{ver}.tif'
                (cim.convert('1') if result.method == 'spot' else cim).save(
                    os.path.join(tiff_dir, fn), compression='group4' if result.method == 'spot' else 'tiff_lzw',
                    dpi=(ppi, ppi))
            done += 1
            if progress:
                progress(0.05 + 0.93 * done / total)
    D.doc.set_metadata({'title': f'{code} {ver}', 'creator': 'TT Tach Phim 2.0', 'subject': status})
    D.doc.save(path, deflate=True, garbage=3)
    D.doc.close()
    if progress:
        progress(1.0)
    return path


def _ascii(s):
    import unicodedata
    s = s.replace('đ', 'd').replace('Đ', 'D')
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode()
    return ''.join(c if c.isalnum() else '' for c in s.title())
