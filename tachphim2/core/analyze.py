"""Phân tích mẫu tự động (chạy trên máy, không cần mạng).
Đưa ra: loại hình (màu phẳng hay ảnh chuyển tông), phương pháp đề xuất, số khung đề xuất và lý do."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .color import de2000, rgb2lab, s2l, lin2lab


@dataclass
class Analysis:
    method: str                 # 'spot' | 'sim'
    screens: int
    palette: list               # spot: list[(rgb, tỷ lệ)]
    lines: list = field(default_factory=list)   # các dòng báo cáo
    flat_share: float = 0.0
    dark_fabric: bool = True


def _small(src, max_px=700_000):
    h, w = src.rgb.shape[:2]
    s = max(1, int(np.ceil(np.sqrt(h * w / max_px))))
    return src.rgb[::s, ::s], src.alpha[::s, ::s]


def flat_palette(rgb, alpha, max_colors=12, merge_de=7.0):
    """Tìm các màu phẳng: lượng tử hóa, gộp màu gần nhau theo ΔE00, bỏ màu viền khử răng cưa."""
    px = rgb[alpha > 0.9].reshape(-1, 3)
    if len(px) == 0:
        return [], 0.0
    q = (px // 6).astype(np.int32)
    key = q[:, 0] * 4096 + q[:, 1] * 64 + q[:, 2]
    vals, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    order = np.argsort(-cnt)
    centers, weights = [], []
    for i in order[:400]:
        c = px[inv == i].mean(0)
        lab = rgb2lab(c)
        for j, (cc, _) in enumerate(centers):
            if de2000(rgb2lab(cc), lab) < merge_de:
                weights[j] += cnt[i]
                break
        else:
            centers.append((c, 0)); weights.append(cnt[i])
    pal = sorted(zip([c for c, _ in centers], weights), key=lambda t: -t[1])
    total = len(px)
    pal = [(tuple(int(v) for v in c), w / total) for c, w in pal if w / total > 0.004][:max_colors]
    # tỷ lệ điểm ảnh nằm sát (ΔE<6) một màu trong bảng = độ "phẳng"
    sample = px[:: max(1, len(px) // 60000)].astype(np.float64)
    if pal:
        L = rgb2lab(sample)
        d = np.min([de2000(L, rgb2lab(np.array(c, float))) for c, _ in pal], axis=0)
        flat = float((d < 6).mean())
    else:
        flat = 0.0
    # ảnh chuyển tông có rất nhiều mức màu; hình màu phẳng tập trung vào vài mức (cộng viền khử răng cưa)
    c = np.sort(cnt)[::-1].cumsum() / cnt.sum()
    n95 = int(np.searchsorted(c, 0.95)) + 1
    if n95 > 60:
        flat = min(flat, 0.5)
    return pal, flat


def analyze(src, fabric_rgb, print_width_mm: float | None = None) -> Analysis:
    rgb, alpha = _small(src)
    lines = []
    pal, flat = flat_palette(rgb, alpha)
    fab_L = float(rgb2lab(np.array(fabric_rgb, float))[0])
    dark = fab_L < 60
    m = alpha > 0.5
    lab = lin2lab(s2l(rgb[m].astype(np.float64))) if m.any() else np.zeros((1, 3))
    L = lab[:, 0]; C = np.hypot(lab[:, 1], lab[:, 2])
    w_mm = print_width_mm or src.width_mm
    ppi = src.rgb.shape[1] / (w_mm / 25.4)
    cover = float((src.alpha > 0.5).mean())

    lines.append(f'Kích thước hình gốc: {src.width_mm:.1f} × {src.height_mm:.1f} mm; '
                 f'{src.rgb.shape[1]}×{src.rgb.shape[0]} px.')
    q = 'đủ' if ppi >= 200 else ('tạm được' if ppi >= 150 else 'THẤP, chi tiết nhỏ sẽ mờ')
    lines.append(f'Độ phân giải tại khổ in {w_mm:.0f} mm: {ppi:.0f} ppi ({q}).')
    lines.append(f'Vùng có hình chiếm {cover * 100:.0f}% khung; có kênh trong suốt: '
                 f'{"có" if src.alpha.min() < 0.99 else "không"}.')
    sh, mid, hi = (L < 30).mean(), ((L >= 30) & (L < 70)).mean(), (L >= 70).mean()
    lines.append(f'Phân bố sắc độ: tối {sh * 100:.0f}% · trung gian {mid * 100:.0f}% · sáng {hi * 100:.0f}%; '
                 f'tương phản (độ lệch L*) {L.std():.0f}.')
    lines.append(f'Độ bão hòa trung bình C* {C.mean():.0f}; '
                 f'{"gần như đơn sắc/xám" if C.mean() < 12 else "nhiều màu"}.')
    lines.append(f'Vải {"tối" if dark else "sáng"} (L* {fab_L:.0f}): '
                 f'{"cần lót trắng dưới các màu sáng" if dark else "không cần lót trắng, có thể tận dụng màu vải"}.')

    if flat > 0.93 and len(pal) <= 10:
        method = 'spot'
        n = len(pal) + (1 if dark and any(rgb2lab(np.array(c, float))[0] > 45 for c, _ in pal) else 0)
        lines.append(f'Hình MÀU PHẲNG: {flat * 100:.0f}% điểm ảnh khớp {len(pal)} màu. '
                     f'Đề xuất TÁCH SPOT, {n} khung (gồm lót nếu vải tối), phim nét đặc, có bù chồng màu.')
    else:
        method = 'sim'
        if C.mean() < 12:
            n = 6 if dark else 4
        elif C.std() > 25 or L.std() > 22:
            n = 8 if dark else 6
        else:
            n = 6
        lines.append(f'Hình CHUYỂN TÔNG ({flat * 100:.0f}% điểm ảnh là màu phẳng). Đề xuất SIMULATED PROCESS, '
                     f'{n} khung. Nên bấm "So sánh phương án" để xem 4/6/8/10/12 khung trước khi chốt.')
    lines.append('Không mặc định tăng khung là tốt hơn: thêm khung tăng chi phí, thời gian chỉnh máy '
                 'và nguy cơ lệch chồng màu.')
    return Analysis(method, n, pal, lines, flat, dark)
