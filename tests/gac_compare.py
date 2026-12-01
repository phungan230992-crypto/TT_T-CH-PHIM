"""So các bảng phim do phần mềm tách với phim thợ GAC026619 (size small)."""
import sys, time, json
import numpy as np, pymupdf as fitz
sys.path.insert(0, __import__('os').path.join(__import__('os').path.dirname(__file__), '..'))
from ttkhungbang import separation as S, pdftools as T
from ttkhungbang.models import Plan, Plate

import os
SAMPLES = os.environ.get('TTKB_SAMPLES', os.path.join(os.path.dirname(__file__), '..', 'mau'))
DPI = 100

def gac_plan(size='small'):
    d = fitz.open(f'{SAMPLES}/GAC026619__TAI_LIEU.pdf')
    info = S.detect_page(d, 0)
    W, H, bw, bh = (339, 368, 4.8, 5.2) if size == 'small' else (405, 440, 5.5, 6)
    plan = Plan(ma_mau='GAC026619', trang=1, size=f'{size} size', rong_mm=W, cao_mm=H, bu_ngang_mm=bw, bu_doc_mm=bh,
                vung_cat_mm=T.rect_pt_to_mm(info.art_rect), nen=info.ground_hex, kieu_phim='net', dpi=DPI)
    plan.bang = [Plate('CLEAR', 1, 'tat_ca'), Plate('LÓT TRẮNG TRỪ ĐEN', 2, 'lot_trang', tru_bang=['MÀU B']),
                 Plate('MÀU A', 3, 'mau', ['#E5EAEA']), Plate('MÀU C', 4, 'mau', ['#DD3527']),
                 Plate('MÀU D', 5, 'mau', ['#5086C5']), Plate('MÀU B', 6, 'mau', ['#171A1D'])]
    return d, info, plan

def fim_plates(row):
    """Cắt từng bảng trên phim thợ: khung = biên bảng CLEAR, các cột cách nhau 700 mm."""
    d = fitz.open(f'{SAMPLES}/GAC026619__FIM.pdf'); p = d[0]
    s = DPI / 72
    y0 = (41 if row == 0 else 624) * T.MM
    x0 = (86 if row == 0 else 53) * T.MM
    def gray(clip):
        pix = p.get_pixmap(matrix=fitz.Matrix(s, s), clip=clip, colorspace=fitz.csGRAY)
        return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width]
    # biên bảng Clear (bỏ dấu canh trên ~14mm và nhãn dưới)
    clip = fitz.Rect(x0 - 5 * T.MM, y0 + 20 * T.MM, x0 + 420 * T.MM, y0 + (405 if row == 0 else 480) * T.MM)
    g = gray(clip) < 128
    ys, xs = np.where(g.any(1))[0], np.where(g.any(0))[0]
    frame = fitz.Rect(clip.x0 + xs[0] / s, clip.y0 + ys[0] / s, clip.x0 + (xs[-1] + 1) / s, clip.y0 + (ys[-1] + 1) / s)
    # vị trí nhãn "k/6" trên từng bảng cho biết độ lệch giữa các bảng
    marks = {}
    for b in p.get_text('blocks'):
        t = b[4].strip()
        if t.endswith('/6') and (b[1] < 1000) == (row == 0):
            marks[int(t[0])] = b[0]
    out = []
    for k in range(6):
        dx = marks[k + 1] - marks[1]
        fr = frame + (dx, 0, dx, 0)
        out.append(gray(fr) < 128)
    return frame, out

def iou(a, b):
    h, w = min(a.shape[0], b.shape[0]), min(a.shape[1], b.shape[1])
    a, b = a[:h, :w], b[:h, :w]
    inter = (a & b).sum(); uni = (a | b).sum()
    return inter / max(uni, 1), (a & ~b).sum() / max(a.sum(), 1), (b & ~a).sum() / max(b.sum(), 1)

if __name__ == '__main__':
    size = sys.argv[1] if len(sys.argv) > 1 else 'small'
    d, info, plan = gac_plan(size)
    t = time.time(); art = S.render_art(d, plan); plates = S.separate(art); dt = time.time() - t
    frame, ref = fim_plates(0 if size == 'small' else 1)
    print(f'Khung phim thợ (bảng CLEAR): {frame.width*T.PT2MM:.1f} x {frame.height*T.PT2MM:.1f} mm; '
          f'phim tách: {plan.film_w_mm:.1f} x {plan.film_h_mm:.1f} mm; tách {dt:.1f}s')
    res = {}
    for (pl, img), r in zip(plates, ref):
        mine = img < 128
        # đưa về cùng lưới điểm ảnh của phim thợ
        ys = (np.arange(r.shape[0]) * mine.shape[0] / r.shape[0]).astype(int)
        xs = (np.arange(r.shape[1]) * mine.shape[1] / r.shape[1]).astype(int)
        m2 = mine[ys][:, xs]
        # dò độ lệch nhỏ (±4 điểm ảnh = ±1 mm) do vị trí cắt bảng trên phim thợ chỉ ước theo nhãn
        best = (-1, 0, 0)
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                sh = np.roll(np.roll(m2, dy, 0), dx, 1)
                jj = iou(sh, r)[0]
                if jj > best[0]:
                    best = (jj, dy, dx)
        m2 = np.roll(np.roll(m2, best[1], 0), best[2], 1)
        j, extra, missing = iou(m2, r)
        # sai khác thật: điểm lệch xa hơn 2 điểm ảnh (0,5 mm) so với bản kia
        def grow(a, k=2):
            o = a.copy()
            for yy in range(-k, k + 1):
                for xx in range(-k, k + 1):
                    o |= np.roll(np.roll(a, yy, 0), xx, 1)
            return o
        far_extra = (m2 & ~grow(r)).sum() / max(m2.sum(), 1)
        far_miss = (r & ~grow(m2)).sum() / max(r.sum(), 1)
        print(f'   lệch dò được dx={best[2]} dy={best[1]} px; sai khác ngoài 0,5 mm: thừa {far_extra*100:.2f}%  thiếu {far_miss*100:.2f}%')
        res[pl.ten] = (j, extra, missing)
        print(f'{pl.ten:20s} IoU {j:6.3f}   thừa {extra*100:5.1f}%   thiếu {missing*100:5.1f}%')
        vis = np.full(r.shape + (3,), 255, np.uint8)
        vis[r & m2] = (0, 0, 0); vis[m2 & ~r] = (230, 0, 0); vis[r & ~m2] = (0, 120, 255)
        fitz.Pixmap(fitz.csRGB, vis.shape[1], vis.shape[0], vis.tobytes(), 0).save(os.environ.get('TTKB_OUT', '.') + f'/diff_{size}_{pl.thu_tu}.png')
