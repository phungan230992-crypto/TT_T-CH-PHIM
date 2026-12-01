"""So 4 bảng NGA2265A 3T do phần mềm tách với bản RIP tham chiếu (K liên tục)."""
import sys, time
import numpy as np, pymupdf as fitz
sys.path.insert(0, __import__('os').path.join(__import__('os').path.dirname(__file__), '..'))
from ttkhungbang import separation as S, pdftools as T
from ttkhungbang.models import Plan, Plate
import os
SAMPLES = os.environ.get('TTKB_SAMPLES', os.path.join(os.path.dirname(__file__), '..', 'mau'))
DPI = 150

def nga_plan(dpi=DPI):
    d = fitz.open(f'{SAMPLES}/NGA2265A__tai_lieu.pdf')
    info = S.detect_page(d, 0)
    a = info.art_rect
    plan = Plan(ma_mau='NGA2265A', trang=1, size='3T', rong_mm=209.25, cao_mm=123.23,
                vung_cat_mm=T.rect_pt_to_mm(a), nen=info.ground_hex, kieu_phim='lien_tuc', dpi=dpi)
    plan.bang = [Plate('25 Navy Post BL31104', 1, 'mau', ['#303954']), Plate('40 Galway Blue BL101456', 2, 'mau', ['#1F5B9C']),
                 Plate('73 Tucker Blue BL149587', 3, 'mau', ['#ABC7D8']), Plate('82 Coconut Lime GR31571', 4, 'mau', ['#C8D85E'])]
    return d, info, plan

def rip_plates():
    d = fitz.open(f'{SAMPLES}/NGA2265A_3T_4_bang_RIP.pdf')
    out = []
    for p in d:
        info = p.get_image_info(xrefs=True)[0]
        pix = fitz.Pixmap(d, info['xref'])
        if pix.n != 1:
            pix = fitz.Pixmap(fitz.csGRAY, pix)
        a = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width]
        out.append((p.get_text().split('|')[3].strip(), fitz.Rect(info['bbox']), a))
    return out

if __name__ == '__main__':
    d, info, plan = nga_plan()
    print(info.summary())
    t = time.time(); art = S.render_art(d, plan); plates = S.separate(art); dt = time.time() - t
    print(f'tách {dt:.2f}s, khổ {plan.film_w_mm} x {plan.film_h_mm}')
    for (pl, img), (name, bbox, ref) in zip(plates, rip_plates()):
        print(f'RIP {name}: ảnh {ref.shape[1]}x{ref.shape[0]} px, đặt {bbox.width*T.PT2MM:.2f} x {bbox.height*T.PT2MM:.2f} mm')
        ys = (np.arange(ref.shape[0]) * img.shape[0] / ref.shape[0]).astype(int)
        xs = (np.arange(ref.shape[1]) * img.shape[1] / ref.shape[1]).astype(int)
        m = img[ys][:, xs].astype(float); r = ref.astype(float)
        mine_ink, ref_ink = m < 128, r < 128
        best = (-1, 0, 0)
        for dy in range(-3, 4):
            for dx in range(-3, 4):
                sh = np.roll(np.roll(mine_ink, dy, 0), dx, 1)
                j = (sh & ref_ink).sum() / max((sh | ref_ink).sum(), 1)
                if j > best[0]: best = (j, dy, dx)
        m = np.roll(np.roll(m, best[1], 0), best[2], 1)
        mad = np.abs(m - r).mean()
        print(f'  {pl.ten:28s} IoU(50%) {best[0]:.3f}  lệch dx={best[2]} dy={best[1]}  sai khác mật độ TB {mad/2.55:.1f}%')
        vis = np.stack([m, r, r], 2).astype(np.uint8)
        fitz.Pixmap(fitz.csRGB, vis.shape[1], vis.shape[0], np.ascontiguousarray(vis).tobytes(), 0).save(os.environ.get('TTKB_OUT', '.') + f'/nga_diff_{pl.thu_tu}.png')
