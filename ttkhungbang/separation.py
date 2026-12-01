"""Tách bảng phim từ PDF và xuất PDF phim."""
from __future__ import annotations

import os
import sys
import unicodedata
from dataclasses import dataclass, field

import numpy as np
import pymupdf as fitz

from . import pdftools as T
from .models import Plan, Plate, hex_to_rgb

MM = T.MM
BG = -2
NONE = -1


class SeparationError(Exception):
    pass


# ---------------------------------------------------------------- dò tự động

@dataclass
class PageInfo:
    page_index: int
    ground: fitz.Rect | None
    ground_hex: str | None
    art_rect: fitz.Rect | None        # point, đã bỏ chú thích
    removed: int
    colors: list[dict] = field(default_factory=list)

    def summary(self) -> str:
        s = []
        if self.ground:
            s.append(f"Nền mô phỏng {self.ground_hex} tại (mm) {T.rect_pt_to_mm(self.ground)}")
        if self.art_rect:
            a = self.art_rect
            s.append(f"Vùng hình đo được (mm, gốc trên-trái): {T.rect_pt_to_mm(a)} — khổ "
                     f"{a.width * T.PT2MM:.2f} x {a.height * T.PT2MM:.2f} mm")
        s.append(f"Đã bỏ {self.removed} nét chú thích cắt ngang biên nền (mũi tên, đường dẫn).")
        return "\n".join(s)


def detect_page(doc: fitz.Document, page_index: int) -> PageInfo:
    page = doc[page_index]
    ground = T.find_ground_rect(page)
    ghex = None
    if ground:
        for d in page.get_drawings():
            if d.get("fill") is not None and fitz.Rect(d["rect"]) == ground:
                ghex = T.color_to_hex(d["fill"])
                break
    frame = ground or page.rect
    clean, cut = T.remove_annotations(doc, page_index, frame) if ground else (None, [])
    src = clean[0] if clean else page
    ex = [o.bbox for o in cut if o.bbox.width * o.bbox.height > 100]
    art = None
    if ground:
        ras = T.measure_art_bbox_raster(src, frame, ghex, ex, dpi=300)
        vec = T.measure_art_bbox(src, ground)
        # biên vector chính xác tuyệt đối khi khớp với biên đo trên ảnh (sai < 1 mm); nếu không dùng biên ảnh
        if vec is not None and ras is not None and max(abs(a - b) for a, b in zip(vec, ras)) < 1 * T.MM:
            art = vec
        else:
            art = ras
    colors = T.measure_colors(src, art or frame) if True else []
    return PageInfo(page_index, ground, ghex, art, len(cut), colors)


# ---------------------------------------------------------------- dựng ảnh

@dataclass
class RenderedArt:
    rgb: np.ndarray
    dpi: float
    plan: Plan
    px_per_mm_x: float
    px_per_mm_y: float


def _clean_page(doc: fitz.Document, plan: Plan) -> tuple[fitz.Page, fitz.Document | None]:
    page = doc[plan.trang - 1]
    if not plan.loai_chu_thich and not plan.vung_loai_tru_mm:
        return page, None
    ground = T.find_ground_rect(page)
    frame = ground or (T.rect_mm_to_pt(plan.vung_cat_mm) if plan.vung_cat_mm else page.rect)
    extra = [T.rect_mm_to_pt(r) for r in plan.vung_loai_tru_mm]
    if not plan.loai_chu_thich:
        frame = fitz.Rect(-1e6, -1e6, 1e6, 1e6)  # không gì cắt ngang khung này
    clean, _ = T.remove_annotations(doc, plan.trang - 1, frame, extra)
    return clean[0], clean


def render_art(doc: fitz.Document, plan: Plan, dpi: float | None = None) -> RenderedArt:
    dpi = float(dpi or plan.dpi or 300)
    if plan.rong_mm <= 0 or plan.cao_mm <= 0:
        raise SeparationError("Chưa có kích thước in (rộng/cao mm).")
    if not (1 <= plan.trang <= doc.page_count):
        raise SeparationError(f"Trang {plan.trang} không có trong PDF (PDF có {doc.page_count} trang).")
    if len(plan.vung_cat_mm) != 4:
        raise SeparationError("Chưa có vùng hình in (vùng cắt).")
    page, keep = _clean_page(doc, plan)
    clip = T.rect_mm_to_pt(plan.vung_cat_mm)
    if clip.width < 1 or clip.height < 1:
        raise SeparationError("Vùng cắt quá nhỏ.")
    px_w = max(1, round(plan.film_w_mm / 25.4 * dpi))
    px_h = max(1, round(plan.film_h_mm / 25.4 * dpi))
    rgb = T.render_rgb(page, clip, px_w / clip.width, px_h / clip.height)
    rgb = np.ascontiguousarray(rgb[:px_h, :px_w])
    # vùng loại trừ dạng ảnh (không phải vector): tô màu nền
    if plan.vung_loai_tru_mm:
        bg = np.array(hex_to_rgb(plan.nen or "#FFFFFF"), np.uint8)
        sx, sy = px_w / clip.width, px_h / clip.height
        rgb = rgb.copy()
        for rmm in plan.vung_loai_tru_mm:
            r = T.rect_mm_to_pt(rmm) & clip
            if r.is_empty:
                continue
            rgb[max(0, int((r.y0 - clip.y0) * sy)):int(np.ceil((r.y1 - clip.y0) * sy)),
                max(0, int((r.x0 - clip.x0) * sx)):int(np.ceil((r.x1 - clip.x0) * sx))] = bg
    del keep
    return RenderedArt(rgb, dpi, plan, px_w / plan.film_w_mm, px_h / plan.film_h_mm)


# ---------------------------------------------------------------- tách

def validate_for_separation(plan: Plan) -> list[str]:
    errs = []
    names = [p.ten for p in plan.bang]
    if not plan.bang:
        errs.append("Chưa có bảng phim nào.")
    if len(set(names)) != len(names):
        errs.append("Tên bảng bị trùng.")
    for p in plan.bang:
        if p.che_do not in ("mau", "tat_ca", "lot_trang"):
            errs.append(f"Bảng {p.ten}: chế độ '{p.che_do}' chưa hỗ trợ.")
        if p.che_do == "mau":
            if not p.mau_nguon:
                errs.append(f"Bảng {p.ten}: chưa có màu nguồn.")
            for h in p.mau_nguon:
                try:
                    hex_to_rgb(h)
                except ValueError as e:
                    errs.append(f"Bảng {p.ten}: {e}")
        for t in p.tru_bang:
            if t not in names:
                errs.append(f"Bảng {p.ten}: bảng trừ '{t}' không có trong danh sách.")
    try:
        hex_to_rgb(plan.nen or "#FFFFFF")
    except ValueError as e:
        errs.append(f"Nền: {e}")
    return errs


def classify(rgb: np.ndarray, plan: Plan, bg_tol: float = 22.0) -> tuple[np.ndarray, np.ndarray]:
    """Phân loại một lần cho mọi bảng.

    Mỗi điểm ảnh được xem là pha giữa màu nền và một màu mực: p = nền + a·(mực − nền).
    Trả về (nhãn int16, mật độ float32 0-1). Nhãn = chỉ số bảng, BG = nền, NONE = có mực lạ.
    """
    cols, owners, tols = [], [], []
    for i, p in enumerate(plan.bang):
        if p.che_do != "mau":
            continue
        for h in p.mau_nguon:
            cols.append(hex_to_rgb(h)); owners.append(i); tols.append(float(p.dung_sai))
    b = np.array(hex_to_rgb(plan.nen or "#FFFFFF"), np.float32)
    H, W, _ = rgb.shape
    labels = np.full((H, W), BG, np.int16)
    dens = np.zeros((H, W), np.float32)
    if not cols:
        diff = np.abs(rgb.astype(np.float32) - b).max(axis=2)
        labels[diff > bg_tol] = NONE
        dens[diff > bg_tol] = 1.0
        return labels, dens
    C = np.array(cols, np.float32)
    D = C - b                               # K x 3
    DD = np.maximum((D * D).sum(1), 1e-6)   # K
    O = np.array(owners, np.int16)
    TOL = np.array(tols, np.float32)
    step = max(1, 1_500_000 // max(W, 1))
    for y in range(0, H, step):
        P = rgb[y:y + step].reshape(-1, 3).astype(np.float32)
        PB = P - b
        a = np.clip((PB @ D.T) / DD, 0.0, 1.0)                  # N x K
        rec = a[:, :, None] * D[None, :, :]                     # N x K x 3
        res = np.sqrt(((PB[:, None, :] - rec) ** 2).sum(2))     # N x K
        # ưu tiên màu khớp sát, khi gần bằng thì chọn màu có mật độ lớn hơn
        j = np.argmin(res - a * 0.5, axis=1)
        idx = np.arange(P.shape[0])
        rj, aj = res[idx, j], a[idx, j]
        # khoảng cách thẳng tới màu gần nhất (cho điểm pha giữa hai mực, ví dụ mép đen/trắng)
        dist = np.sqrt(((P[:, None, :] - C[None, :, :]) ** 2).sum(2))
        k = dist.argmin(1)
        dk = dist[idx, k]
        bgd = np.sqrt((PB ** 2).sum(1))
        lab = np.full(P.shape[0], NONE, np.int16)
        den = np.ones(P.shape[0], np.float32)
        ok = rj <= TOL[j]
        lab[ok] = O[j[ok]]
        den[ok] = aj[ok]
        near = (~ok) & (dk <= TOL[k] * 1.5)
        lab[near] = O[k[near]]
        is_bg = (bgd <= bg_tol) | ((lab >= 0) & (den < 0.08))
        lab[is_bg] = BG
        den[is_bg] = 0.0
        labels[y:y + step] = lab.reshape(-1, W)
        dens[y:y + step] = den.reshape(-1, W)
    return labels, dens


def _morph(mask: np.ndarray, r_px: int) -> np.ndarray:
    if r_px == 0:
        return mask
    grow = r_px > 0
    r = abs(r_px)
    src = mask if grow else ~mask
    out = src.copy()
    H, W = src.shape
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy > r * r or (dx == 0 and dy == 0):
                continue
            ys0, ys1 = max(0, -dy), min(H, H - dy)
            xs0, xs1 = max(0, -dx), min(W, W - dx)
            out[ys0 + dy:ys1 + dy, xs0 + dx:xs1 + dx] |= src[ys0:ys1, xs0:xs1]
    return out if grow else ~out


def plate_density(labels: np.ndarray, dens: np.ndarray, plan: Plan, idx: int, px_per_mm: float) -> np.ndarray:
    p = plan.bang[idx]
    if p.che_do == "mau":
        d = np.where(labels == idx, dens, 0.0).astype(np.float32)
    elif p.che_do in ("tat_ca", "lot_trang"):
        d = np.where(labels != BG, np.maximum(dens, (labels == NONE).astype(np.float32)), 0.0).astype(np.float32)
        names = {b.ten: i for i, b in enumerate(plan.bang)}
        for t in p.tru_bang:
            j = names.get(t)
            if j is None:
                continue
            if plan.bang[j].che_do == "mau":
                d[labels == j] = 0.0
    else:
        raise SeparationError(f"Chế độ '{p.che_do}' chưa hỗ trợ.")
    r_px = int(round(p.bu_mm * px_per_mm))
    if r_px:
        m = _morph(d >= 0.5, r_px)
        d = np.where(m, np.maximum(d, 1.0 if r_px > 0 else 0.0), 0.0).astype(np.float32) if r_px > 0 else np.where(m, d, 0.0)
    return d


def to_film(d: np.ndarray, kieu: str) -> np.ndarray:
    """Mật độ -> ảnh xám phim (0 = mực/đen, 255 = trong)."""
    if kieu == "net":
        return np.where(d >= 0.5, 0, 255).astype(np.uint8)
    return np.clip(255.0 * (1.0 - d) + 0.5, 0, 255).astype(np.uint8)


def separate(art: RenderedArt) -> list[tuple[Plate, np.ndarray]]:
    plan = art.plan
    errs = validate_for_separation(plan)
    if errs:
        raise SeparationError("\n".join(errs))
    labels, dens = classify(art.rgb, plan)
    order = sorted(range(len(plan.bang)), key=lambda i: plan.bang[i].thu_tu)
    ppm = (art.px_per_mm_x + art.px_per_mm_y) / 2
    return [(plan.bang[i], to_film(plate_density(labels, dens, plan, i, ppm), plan.kieu_phim)) for i in order]


def separate_naive(art: RenderedArt) -> list[tuple[Plate, np.ndarray]]:
    """Bản chưa tối ưu (phân loại lại cho từng bảng) — chỉ để kiểm tra kết quả tối ưu giữ nguyên."""
    plan = art.plan
    out = []
    ppm = (art.px_per_mm_x + art.px_per_mm_y) / 2
    for i in sorted(range(len(plan.bang)), key=lambda i: plan.bang[i].thu_tu):
        labels, dens = classify(art.rgb, plan)
        out.append((plan.bang[i], to_film(plate_density(labels, dens, plan, i, ppm), plan.kieu_phim)))
    return out


# ---------------------------------------------------------------- xuất PDF

def _find_font() -> str | None:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    windir = os.environ.get("WINDIR", r"C:\Windows")
    cands = [os.path.join(base, "fonts", "DejaVuSans.ttf"),
             os.path.join(windir, "Fonts", "arial.ttf"), os.path.join(windir, "Fonts", "tahoma.ttf"),
             "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans.ttf"]
    for c in cands:
        if os.path.exists(c):
            return c
    return None


def _ascii(s: str) -> str:
    s = s.replace("đ", "d").replace("Đ", "D")
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def _reg_mark(page: fitz.Page, cx: float, cy: float, r: float = 3 * MM):
    sh = page.new_shape()
    sh.draw_circle(fitz.Point(cx, cy), r * 0.55)
    sh.draw_line(fitz.Point(cx - r, cy), fitz.Point(cx + r, cy))
    sh.draw_line(fitz.Point(cx, cy - r), fitz.Point(cx, cy + r))
    sh.finish(color=(0, 0, 0), width=0.5)
    sh.commit()


MARK_OFFSET_MM = 8.0


def export_pdf(path: str, plan: Plan, plates: list[tuple[Plate, np.ndarray]], margin_mm: float = 15.0) -> None:
    """Mỗi bảng một trang. Vùng phim đúng khổ (rộng + bù) x (cao + bù) mm, dấu canh giữa 4 cạnh."""
    if not plates:
        raise SeparationError("Không có bảng phim để xuất.")
    out = fitz.open()
    font = _find_font()
    W, H = plan.film_w_mm * MM, plan.film_h_mm * MM
    m = margin_mm * MM
    n = len(plates)
    toc = []
    bu = f"(+{plan.bu_ngang_mm:g},+{plan.bu_doc_mm:g})" if (plan.bu_ngang_mm or plan.bu_doc_mm) else ""
    for k, (plate, gray) in enumerate(plates, 1):
        page = out.new_page(width=W + 2 * m, height=H + 2 * m + 8 * MM)
        art = fitz.Rect(m, m, m + W, m + H)
        pix = fitz.Pixmap(fitz.csGRAY, gray.shape[1], gray.shape[0], np.ascontiguousarray(gray).tobytes(), 0)
        page.insert_image(art, pixmap=pix, keep_proportion=False)
        off = MARK_OFFSET_MM * MM
        for cx, cy in ((art.x0 + W / 2, art.y0 - off), (art.x0 + W / 2, art.y1 + off),
                       (art.x0 - off, art.y0 + H / 2), (art.x1 + off, art.y0 + H / 2)):
            _reg_mark(page, cx, cy)
        sh = page.new_shape()
        L, g = 5 * MM, 2 * MM
        for (x, y, sx, sy) in ((art.x0, art.y0, -1, -1), (art.x1, art.y0, 1, -1),
                               (art.x0, art.y1, -1, 1), (art.x1, art.y1, 1, 1)):
            sh.draw_line(fitz.Point(x + sx * g, y), fitz.Point(x + sx * (g + L), y))
            sh.draw_line(fitz.Point(x, y + sy * g), fitz.Point(x, y + sy * (g + L)))
        sh.finish(color=(0, 0, 0), width=0.3)
        sh.commit()
        line1 = f"{k}/{n}  {plate.ten}"
        line2 = (f"{plan.ma_mau}  |  SIZE: {plan.size or '-'}  |  W: {plan.rong_mm:g}mm x H: {plan.cao_mm:g}mm{bu}  |  "
                 f"{'K liên tục cho RIP' if plan.kieu_phim == 'lien_tuc' else 'Nét 1 bit'}  |  {plan.dpi} dpi")
        y = H + 2 * m + 1 * MM
        if font:
            page.insert_font(fontname="vn", fontfile=font)
            page.insert_text(fitz.Point(m, y), line1, fontname="vn", fontsize=10)
            page.insert_text(fitz.Point(m, y + 4.5 * MM), line2, fontname="vn", fontsize=7)
        else:
            page.insert_text(fitz.Point(m, y), _ascii(line1), fontname="helv", fontsize=10)
            page.insert_text(fitz.Point(m, y + 4.5 * MM), _ascii(line2), fontname="helv", fontsize=7)
        toc.append([1, f"{k}/{n} {plate.ten}", k])
    out.set_toc(toc)
    out.set_metadata({"title": f"{plan.ma_mau} {plan.size} - {n} bang phim", "creator": "TT Khung Bang",
                      "subject": " | ".join(p.ten for p, _ in plates)})
    out.save(path, garbage=3, deflate=True)
    out.close()
