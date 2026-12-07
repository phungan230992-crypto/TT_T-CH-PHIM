"""Tự kiểm không cần giao diện: TT_Tach_Phim_2.exe --tu-kiem [thư mục xuất] [file mẫu ...]
Không có file mẫu thì dùng hình tổng hợp (không chứa dữ liệu khách hàng)."""
from __future__ import annotations

import os
import sys
import tempfile
import time

import numpy as np
from PIL import Image


def _synthetic(path):
    h, w = 900, 700
    y, x = np.mgrid[0:h, 0:w]
    r = np.hypot(x - 350, y - 420)
    img = np.zeros((h, w, 3), np.float32)
    shade = np.clip(1 - r / 330, 0, 1)
    img[..., 0] = 40 + 200 * shade; img[..., 1] = 70 + 150 * shade ** 1.5; img[..., 2] = 150 + 90 * shade
    img += np.random.default_rng(1).normal(0, 6, img.shape)
    img = np.clip(img, 0, 255)
    img[(np.abs(x - 350) < 220) & (np.abs(y - 120) < 40)] = (240, 200, 40)
    a = ((r < 320) | ((np.abs(x - 350) < 220) & (np.abs(y - 120) < 40))).astype(np.uint8) * 255
    Image.fromarray(np.dstack([img.astype(np.uint8), a])).save(path, dpi=(150, 150))
    flat = np.full((h, w, 3), 255, np.uint8)
    flat[(r < 250)] = (200, 216, 94); flat[(r < 150)] = (31, 91, 156); flat[(np.abs(x - 350) < 200) & (np.abs(y - 80) < 30)] = (46, 57, 83)
    p2 = path.replace('.png', '_spot.png')
    Image.fromarray(np.dstack([flat, ((r < 250) | ((np.abs(x - 350) < 200) & (np.abs(y - 80) < 30))).astype(np.uint8) * 255])).save(p2, dpi=(300, 300))
    return [path, p2]


def main(argv):
    from .core import analyze as A, export as E, loader as LD, separate as S
    from .core.models import FABRICS, SizeSpec, Workshop, default_inks
    import pymupdf
    out = argv[0] if argv else tempfile.mkdtemp(prefix='tt2_')
    os.makedirs(out, exist_ok=True)
    files = argv[1:] or _synthetic(os.path.join(out, 'mau_tong_hop.png'))
    log = []
    ok = True
    for f in files:
        t0 = time.time()
        src = LD.open_any(f)
        fab = FABRICS['Đen']
        an = A.analyze(src, fab)
        ws = Workshop()
        if an.method == 'spot':
            r = S.separate_spot(src, fab, S.spot_inks_from_palette(an.palette, fab, ws, default_inks()), ws)
        else:
            r = S.separate_sim(src, fab, S.choose_sim_inks(src, fab, 6, default_inks(), ws), ws, 'nhanh')
        r.stats, _ = S.evaluate(r, src)
        sizes = [SizeSpec('M', 200.0), SizeSpec('L', 240.0)]
        pdf = os.path.join(out, os.path.splitext(os.path.basename(f))[0] + '_tu_kiem.pdf')
        E.export_pdf(pdf, r, src, dict(ma_hang='TU-KIEM', phien_ban='v0', phan_tich=an.lines), sizes, ws,
                     tiff_dir=os.path.join(out, 'tiff'))
        d = pymupdf.open(pdf)
        n = len(r.inks)
        exp_pages = 2 + n * len(sizes)
        good = d.page_count == exp_pages
        for i, sz in enumerate(sizes):
            pg = d[2 + i * n]
            img = pg.get_images(full=True)[0]
            rect = pg.get_image_rects(img[0])[0]
            wmm = rect.width * 25.4 / 72
            good &= abs(wmm - sz.width_mm) < 0.05
            log.append(f'  size {sz.name}: ngang phim {wmm:.2f} mm (yêu cầu {sz.width_mm:.2f})')
        ok &= good
        log.insert(len(log) - len(sizes), f'{os.path.basename(f)}: {an.method} {n} khung, ΔE00 mô phỏng '
                   f'{r.stats["de_mean"]:.2f}, {d.page_count}/{exp_pages} trang, {time.time() - t0:.1f}s → '
                   f'{"ĐẠT" if good else "LỖI"}')
        d.close()
    log.append('TỔNG: ' + ('ĐẠT' if ok else 'LỖI'))
    txt = '\n'.join(log)
    with open(os.path.join(out, 'tu_kiem.txt'), 'w', encoding='utf-8') as fh:
        fh.write(txt + '\n')
    print(txt)
    return 0 if ok else 1
