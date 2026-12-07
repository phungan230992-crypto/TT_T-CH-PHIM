"""Lõi tách màu.

- Simulated Process: mô hình mực (xếp lớp theo thứ tự in, độ che phủ) + tối ưu ngược thành LUT 3D trong Lab
  (giảm thiểu ΔE00 tới màu gốc trên vải), rồi tra LUT cho từng điểm ảnh. Chọn màu mực bằng phân cụm Lab
  chỉ để GỢI Ý; vai trò lót, trắng sáng, đen được gán theo chức năng.
- Spot: phân loại điểm ảnh vào các màu phẳng, làm sạch, bù chồng màu (trap), lót trắng co (choke).

Kênh lưu uint8 (0 = không mực, 255 = 100% mực), giữ nguyên sắc độ liên tục: CHƯA TRAM (RIP xưởng tram).
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

import cv2
import numpy as np
from scipy import ndimage as ndi

from .color import de2000, l2u8, lin2lab, rgb2lab, s2l
from .models import Ink, Workshop


@dataclass
class Result:
    method: str                 # 'sim' | 'spot'
    inks: list                  # list[Ink] theo thứ tự in
    channels: np.ndarray        # HxWxn uint8
    width_mm: float
    fabric: tuple
    stats: dict = field(default_factory=dict)

    @property
    def height_mm(self):
        return self.width_mm * self.channels.shape[0] / self.channels.shape[1]


# ------------------------------------------------------------------ mô hình in (dùng cho tối ưu và mô phỏng)

def forward(t, inks, fabric_rgb, use_view=False):
    """t: (...,n) độ phủ 0..1 -> màu tuyến tính sau khi in lần lượt từng lớp."""
    C = np.broadcast_to(s2l(fabric_rgb), t.shape[:-1] + (3,)).astype(np.float64).copy()
    for k, ink in enumerate(inks):
        if use_view and not ink.visible:
            continue
        cov = t[..., k] * (ink.gain if use_view else 1.0)
        w = (np.clip(cov, 0, 1) * ink.opacity)[..., None]
        C = (1 - w) * C + w * s2l(ink.rgb)
    return C


def simulate(result: Result, max_px=1_000_000, fabric=None, use_view=True):
    """Ảnh mô phỏng sau in (sRGB uint8), tái tổ hợp từ các kênh đã tách (không dùng ảnh gốc)."""
    ch = result.channels
    h, w = ch.shape[:2]
    s = max(1, int(np.ceil(np.sqrt(h * w / max_px))))
    t = ch[::s, ::s].astype(np.float64) / 255
    return l2u8(forward(t, result.inks, fabric or result.fabric, use_view)), s


def target_on_fabric(src, fabric_rgb, step=1):
    a = src.alpha[::step, ::step, None].astype(np.float64)
    return a * s2l(src.rgb[::step, ::step]) + (1 - a) * s2l(fabric_rgb)


def evaluate(result: Result, src, max_px=600_000, use_view=False):
    sim, s = simulate(result, max_px, use_view=use_view)
    tgt = target_on_fabric(src, result.fabric, s)[:sim.shape[0], :sim.shape[1]]
    de = de2000(lin2lab(tgt), lin2lab(s2l(sim)))
    art = src.alpha[::s, ::s][:sim.shape[0], :sim.shape[1]] > 0.05
    d = de[art] if art.any() else de.ravel()
    return dict(de_mean=float(d.mean()), de_p95=float(np.percentile(d, 95)),
                de_lt3=float((d < 3).mean()), de_lt5=float((d < 5).mean())), de


# ------------------------------------------------------------------ chọn mực Sim Process

_HUES = [(20, 'Đỏ'), (50, 'Cam'), (95, 'Vàng'), (160, 'Xanh lá'), (215, 'Xanh ngọc'),
         (290, 'Xanh dương'), (330, 'Tím'), (361, 'Hồng')]


def color_name(rgb):
    L, a, b = rgb2lab(np.array(rgb, float))
    C = np.hypot(a, b)
    if C < 10:
        return 'Xám nhạt' if L > 70 else ('Xám trung' if L > 40 else 'Xám đậm')
    h = np.degrees(np.arctan2(b, a)) % 360
    name = next(n for lim, n in _HUES if h < lim)
    if name in ('Cam', 'Đỏ') and L < 45:
        name = 'Nâu' if name == 'Cam' else 'Đỏ đậm'
    if L > 75 and name not in ('Vàng',):
        name += ' nhạt'
    elif L < 35:
        name += ' đậm'
    return name


def _kmeans_lab(lab, k, iters=25, seed=0, wts=None):
    rng = np.random.default_rng(seed)
    X = lab * np.array([1.0, 1.4, 1.4])
    wts = np.ones(len(X)) if wts is None else wts
    cent = [X[rng.integers(len(X))]]
    for _ in range(1, k):
        d = np.min([((X - c) ** 2).sum(1) for c in cent], 0) * wts
        cent.append(X[np.argmax(d)])
    cent = np.array(cent)
    for _ in range(iters):
        lab_id = np.argmin(((X[:, None] - cent[None]) ** 2).sum(-1), 1)
        for j in range(k):
            if (lab_id == j).any():
                ww = wts[lab_id == j]
                cent[j] = (X[lab_id == j] * ww[:, None]).sum(0) / ww.sum()
    cnt = np.bincount(lab_id, minlength=k)
    return cent / np.array([1.0, 1.4, 1.4]), cnt


def choose_sim_inks(src, fabric_rgb, n, library_inks=(), workshop: Workshop | None = None):
    fab_L = float(rgb2lab(np.array(fabric_rgb, float))[0])
    dark = fab_L < 60
    step = max(1, int(np.sqrt(src.rgb.shape[0] * src.rgb.shape[1] / 150_000)))
    m = src.alpha[::step, ::step] > 0.5
    lab = rgb2lab(src.rgb[::step, ::step][m].astype(np.float64))
    lib = {i.role: i for i in library_inks if i.role in ('underbase', 'highlight', 'black')}
    fixed_front, fixed_back = [], []
    if dark:
        fixed_front.append(replace(lib.get('underbase', Ink('Trắng lót', (238, 238, 236), 'underbase', 0.80))))
    has_dark = (lab[:, 0] < 22).mean() > 0.01 if len(lab) else False
    if fab_L > 25 and has_dark:
        fixed_back.append(replace(lib.get('black', Ink('Đen', (28, 28, 32), 'black', 0.92))))
    if fab_L < 88 and ((lab[:, 0] > 85).mean() > 0.005 if len(lab) else False):
        fixed_back.append(replace(lib.get('highlight', Ink('Trắng sáng', (250, 250, 250), 'highlight', 0.85))))
    k = max(0, n - len(fixed_front) - len(fixed_back))
    if k > 0 and len(lab):
        C = np.hypot(lab[:, 1], lab[:, 2])
        sel = ~((lab[:, 0] < 20) | ((lab[:, 0] > 88) & (C < 8)))
        pool = lab[sel] if sel.sum() > 50 else lab
        Cp = np.hypot(pool[:, 1], pool[:, 2])
        # màu bão hòa diện tích nhỏ (mắt, điểm nhấn) vẫn được tính: trọng số tăng theo độ bão hòa
        cent, cnt = _kmeans_lab(pool, min(k, len(pool)), wts=1 + (Cp / 18) ** 2)
        colors = []
        for c in cent:
            L, a, b = c
            Cc = np.hypot(a, b)
            if Cc > 4:  # đẩy độ bão hòa ra ngoài để mực trộn bao được gam màu của hình
                sc = min(1.25, (Cc + 12) / Cc)
                a, b = a * sc, b * sc
            colors.append((np.clip(L, 22, 92), a, b))
        colors.sort(key=lambda c: -c[0])
        lib_colors = [i for i in library_inks if i.role in ('color', 'spot')]
        from .color import lab2rgb
        inks = []
        for c in colors:
            rgb = lab2rgb(np.array(c))
            best = min(lib_colors, key=lambda i: de2000(rgb2lab(np.array(i.rgb, float)), np.array(c)),
                       default=None)
            if best is not None and de2000(rgb2lab(np.array(best.rgb, float)), np.array(c)) < 8:
                inks.append(replace(best))
            else:
                inks.append(Ink(color_name(rgb), rgb, 'color', 0.85))
    else:
        inks = []
    out = fixed_front + inks + fixed_back
    seen = {}
    for i in out:
        seen[i.name] = seen.get(i.name, 0) + 1
        if seen[i.name] > 1:
            i.name = f'{i.name} {seen[i.name]}'
    ws = workshop or Workshop()
    for i in out:
        if not i.mesh:
            i.mesh = {'underbase': ws.mesh_underbase, 'highlight': ws.mesh_highlight}.get(i.role, ws.mesh_default)
    return out


# ------------------------------------------------------------------ LUT tối ưu ngược

def solve_lut(inks, fabric_rgb, N=17, iters=350, lam=1.5, gam=40.0, progress=None):
    g = np.linspace(0, 255, N)
    R, G, B = np.meshgrid(g, g, g, indexing='ij')
    tgt = np.stack([R, G, B], -1).reshape(-1, 3)
    T = lin2lab(s2l(tgt)); L = T[:, 0]
    n = len(inks)
    roles = [i.role for i in inks]
    t = np.full((len(tgt), n), 0.25)
    for k, r in enumerate(roles):
        if r == 'underbase':
            t[:, k] = np.clip((L - 30) / 40, 0, 1)
        elif r == 'highlight':
            t[:, k] = np.clip((L - 85) / 15, 0, 1)
        elif r == 'black':
            t[:, k] = np.clip((40 - L) / 25, 0, 1)
    w = np.array([{'underbase': 0.6, 'black': 1.0, 'highlight': 1.0}.get(r, 0.5) for r in roles])
    Lk = np.array([60.0 if r == 'underbase' else rgb2lab(np.array(i.rgb, float))[0] for i, r in zip(inks, roles)])
    dL = np.abs(Lk[None, :] - L[:, None]) / 100.0   # điểm tram khác xa sắc độ đích nhìn thành nhiễu
    gm = np.array([0 if r == 'underbase' else 1 for r in roles])

    def loss(t):
        P = lin2lab(forward(t, inks, fabric_rgb))
        return de2000(T, P) ** 2 * 4.0 + lam * (t * w).sum(-1) + gam * (t * (1 - t) * dL * gm).sum(-1)

    lr = 0.03; m = np.zeros_like(t); v = np.zeros_like(t); eps = 1e-3
    for it in range(iters):
        l0 = loss(t); gr = np.empty_like(t)
        for k in range(n):
            tp = t.copy(); tp[:, k] += eps
            gr[:, k] = (loss(tp) - l0) / eps
        m = 0.9 * m + 0.1 * gr; v = 0.999 * v + 0.001 * gr ** 2
        t = np.clip(t - lr * (m / (1 - 0.9 ** (it + 1))) / (np.sqrt(v / (1 - 0.999 ** (it + 1))) + 1e-8), 0, 1)
        if progress and it % 10 == 0:
            progress(it / iters)
    lut = t.reshape(N, N, N, n)
    return np.stack([ndi.gaussian_filter(lut[..., k], 0.6, mode='nearest') for k in range(n)], -1)


def apply_lut(lut, rgb_u8, chunk=1_500_000):
    N = lut.shape[0]
    flat = rgb_u8.reshape(-1, 3)
    out = np.empty((len(flat), lut.shape[-1]), np.float32)
    for s in range(0, len(flat), chunk):
        x = flat[s:s + chunk].astype(np.float32) * ((N - 1) / 255.0)
        coords = x.T
        for k in range(lut.shape[-1]):
            out[s:s + chunk, k] = ndi.map_coordinates(lut[..., k].astype(np.float32), coords, order=1, mode='nearest')
    return out.reshape(rgb_u8.shape[:-1] + (lut.shape[-1],))


def _px_per_mm(src_shape_w, width_mm):
    return src_shape_w / width_mm


def separate_sim(src, fabric_rgb, inks, workshop: Workshop, quality='chuan', progress=None,
                 max_px=20_000_000):
    N, iters = {'nhanh': (13, 200), 'chuan': (17, 350), 'ky': (21, 500)}[quality]
    lut = solve_lut(inks, fabric_rgb, N, iters, progress=(lambda f: progress(0.85 * f)) if progress else None)
    rgb, alpha = src.rgb, src.alpha
    h, w = alpha.shape
    if h * w > max_px:
        s = np.sqrt(max_px / (h * w))
        size = (int(w * s), int(h * s))
        rgb = cv2.resize(rgb, size, interpolation=cv2.INTER_AREA)
        alpha = cv2.resize(alpha, size, interpolation=cv2.INTER_AREA)
    a = alpha[..., None].astype(np.float32)
    tgt = l2u8(a * s2l(rgb).astype(np.float32) + (1 - a) * s2l(fabric_rgb).astype(np.float32))
    ch = apply_lut(lut, tgt)
    if progress:
        progress(0.92)
    art = alpha > 0.02
    ch[~art] = 0
    ppmm = alpha.shape[1] / src.width_mm
    for k, ink in enumerate(inks):
        if ink.role == 'underbase':
            r = max(1, int(round(workshop.choke_mm * ppmm)))
            ub = np.where(art, ch[..., k], 0)
            ch[..., k] = ndi.grey_erosion(ub, size=(2 * r + 1, 2 * r + 1))
    out = np.round(np.clip(ch, 0, 1) * 255).astype(np.uint8)
    res = Result('sim', inks, out, src.width_mm, tuple(fabric_rgb))
    if progress:
        progress(1.0)
    return res


# ------------------------------------------------------------------ Spot

def spot_inks_from_palette(palette, fabric_rgb, workshop: Workshop, library_inks=()):
    fab_L = float(rgb2lab(np.array(fabric_rgb, float))[0])
    inks = []
    for rgb, share in palette:
        lab = rgb2lab(np.array(rgb, float))
        best = min((i for i in library_inks if i.role in ('spot', 'color')),
                   key=lambda i: de2000(rgb2lab(np.array(i.rgb, float)), lab), default=None)
        name = color_name(rgb)
        if best is not None and de2000(rgb2lab(np.array(best.rgb, float)), lab) < 3:
            name = best.name
        inks.append(Ink(name, tuple(rgb), 'spot', 0.95, mesh=workshop.mesh_default))
    inks.sort(key=lambda i: -rgb2lab(np.array(i.rgb, float))[0])   # sáng in trước, tối in sau
    if fab_L < 60 and any(rgb2lab(np.array(i.rgb, float))[0] > 45 for i in inks):
        inks.insert(0, Ink('Trắng lót', (238, 238, 236), 'underbase', 0.80, mesh=workshop.mesh_underbase,
                           note='Chỉ dưới các màu sáng; co biên; flash sau khung'))
    return inks


def _clean(m, minpx):
    n, cc, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=8)
    keep = st[:, 4] >= minpx; keep[0] = False
    m = keep[cc]
    n, cc, st, _ = cv2.connectedComponentsWithStats((~m).astype(np.uint8), connectivity=8)
    small = st[:, 4] < minpx; small[0] = False
    return m | small[cc]


def _disk(r):
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


def separate_spot(src, fabric_rgb, inks, workshop: Workshop, progress=None):
    color_idx = [k for k, i in enumerate(inks) if i.role != 'underbase']
    cols = np.array([rgb2lab(np.array(inks[k].rgb, float)) for k in color_idx])
    h, w = src.alpha.shape
    flat = src.rgb.reshape(-1, 3)
    al = src.alpha.reshape(-1)
    lab_id = np.full(len(flat), 255, np.uint8)
    bg = getattr(src, 'bg_rgb', None)
    # mô hình trộn 2 màu: điểm ảnh viền (khử răng cưa) nằm trên đoạn nối 2 màu; ưu tiên cặp có nền,
    # phạt cặp mực-mực để không sinh viền giả của màu thứ ba
    P = [rgb2lab(np.array(inks[k].rgb, float)) for k in color_idx] + ([rgb2lab(np.array(bg, float))] if bg else [])
    P = np.array(P, np.float32)
    nb = len(color_idx)
    pairs = [(i, j) for i in range(len(P)) for j in range(i + 1, len(P))]
    PEN = 12.0 ** 2
    chunk = 600_000
    for s in range(0, len(flat), chunk):
        L = rgb2lab(flat[s:s + chunk].astype(np.float32)).astype(np.float32)
        d = ((L[:, None, :] - P[None]) ** 2).sum(-1)
        best = d.min(1); idx = np.argmin(d, 1).astype(np.int16)
        for i, j in pairs:
            dv = P[i] - P[j]
            t = np.clip(((L - P[j]) @ dv) / (dv @ dv), 0, 1)
            r = ((L - (P[j] + t[:, None] * dv)) ** 2).sum(1) + (0 if (bg and (i == nb or j == nb)) else PEN)
            upd = r < best
            best[upd] = r[upd]
            idx[upd] = np.where(t[upd] >= 0.5, i, j)
        idx = np.where(idx >= nb, 255, idx).astype(np.uint8)
        idx[al[s:s + chunk] < 0.5] = 255
        lab_id[s:s + chunk] = idx
        if progress:
            progress(0.6 * min(1, (s + chunk) / len(flat)))
    lab_id = cv2.medianBlur(lab_id.reshape(h, w), 3)
    ppmm = w / src.width_mm
    minpx = max(4, int(round((0.15 * ppmm) ** 2)))
    masks = {k: _clean(lab_id == j, minpx) for j, k in enumerate(color_idx)}
    trap = max(1, int(round(workshop.trap_mm * ppmm)))
    ch = np.zeros((h, w, len(inks)), np.uint8)
    for pos, k in enumerate(color_idx):
        later = np.zeros((h, w), bool)
        for k2 in color_idx[pos + 1:]:
            later |= masks[k2]
        m = masks[k] | ((cv2.dilate(masks[k].astype(np.uint8), _disk(trap)) > 0) & later)
        ch[..., k] = m * 255
    for k, ink in enumerate(inks):
        if ink.role == 'underbase':
            light = np.zeros((h, w), bool)
            for k2 in color_idx:
                if rgb2lab(np.array(inks[k2].rgb, float))[0] > 45:
                    light |= masks[k2]
            r = max(1, int(round(workshop.choke_mm * ppmm)))
            ch[..., k] = (cv2.erode(light.astype(np.uint8), _disk(r)) > 0) * 255
    if progress:
        progress(1.0)
    res = Result('spot', inks, ch, src.width_mm, tuple(fabric_rgb))
    return res


# ------------------------------------------------------------------ so sánh phương án số khung

class _Small:
    def __init__(self, src, max_px=250_000):
        h, w = src.alpha.shape
        s = max(1, int(np.ceil(np.sqrt(h * w / max_px))))
        self.rgb = np.ascontiguousarray(src.rgb[::s, ::s]); self.alpha = np.ascontiguousarray(src.alpha[::s, ::s])
        self.width_mm = src.width_mm


def compare_options(src, fabric_rgb, workshop, library_inks, ns=(4, 6, 8, 10, 12), progress=None):
    """Tách nhanh ở độ phân giải thấp cho từng số khung, đo ΔE00 mô phỏng. CHỈ LÀ MÔ PHỎNG."""
    small = _Small(src)
    rows = []
    for i, n in enumerate(ns):
        inks = choose_sim_inks(small, fabric_rgb, n, library_inks, workshop)
        r = separate_sim(small, fabric_rgb, inks, workshop, 'nhanh',
                         progress=(lambda f, i=i: progress((i + f) / len(ns))) if progress else None)
        st, _ = evaluate(r, small)
        rows.append(dict(n=len(inks), names=[x.name for x in inks], **st))
    return rows
