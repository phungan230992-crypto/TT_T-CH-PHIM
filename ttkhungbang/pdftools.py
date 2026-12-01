"""Đọc PDF: dựng ảnh, đo màu vector thật, tìm vùng hình, loại đối tượng chú thích (mũi tên, đường dẫn)."""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np
import pymupdf as fitz

from .models import rgb_to_hex

MM = 72.0 / 25.4          # point / mm
PT2MM = 25.4 / 72.0


def open_pdf(path: str) -> fitz.Document:
    return fitz.open(path)


def rect_mm_to_pt(r_mm) -> fitz.Rect:
    return fitz.Rect(*(v * MM for v in r_mm))


def rect_pt_to_mm(r: fitz.Rect) -> list[float]:
    return [round(v * PT2MM, 3) for v in (r.x0, r.y0, r.x1, r.y1)]


def pix_to_array(pix: fitz.Pixmap) -> np.ndarray:
    a = np.frombuffer(pix.samples, dtype=np.uint8)
    a = a.reshape(pix.height, pix.stride)[:, : pix.width * pix.n].reshape(pix.height, pix.width, pix.n)
    return np.ascontiguousarray(a)


def render_rgb(page: fitz.Page, clip: fitz.Rect, sx: float, sy: float | None = None) -> np.ndarray:
    sy = sx if sy is None else sy
    pix = page.get_pixmap(matrix=fitz.Matrix(sx, sy), clip=clip, alpha=False, colorspace=fitz.csRGB)
    return pix_to_array(pix)[:, :, :3]


def color_to_hex(c) -> str | None:
    if c is None:
        return None
    c = list(c)
    if len(c) == 1:
        return rgb_to_hex((c[0] * 255,) * 3)
    if len(c) == 3:
        return rgb_to_hex([x * 255 for x in c])
    if len(c) == 4:
        C, M, Y, K = c
        return rgb_to_hex([255 * (1 - C) * (1 - K), 255 * (1 - M) * (1 - K), 255 * (1 - Y) * (1 - K)])
    return None


# ---------------------------------------------------------------- vùng hình

def find_ground_rect(page: fitz.Page) -> fitz.Rect | None:
    """Hình chữ nhật tô màu lớn nhất (thường là nền vải mô phỏng)."""
    best = None
    for d in page.get_drawings():
        if d.get("fill") is None or d["type"] not in ("f", "fs"):
            continue
        r = fitz.Rect(d["rect"])
        if len(d["items"]) == 1 and d["items"][0][0] == "re" or _is_rect_path(d):
            if r.width * r.height > (best.width * best.height if best else 0) and \
                    not (r.width >= page.rect.width * 0.99 and r.height >= page.rect.height * 0.99):
                best = r
    if best and best.width * best.height > 0.08 * page.rect.width * page.rect.height:
        return best
    return None


def _is_rect_path(d) -> bool:
    items = d.get("items", [])
    return 3 <= len(items) <= 5 and all(it[0] == "l" for it in items) and abs(
        fitz.Rect(d["rect"]).width) > 0


def measure_art_bbox_raster(page: fitz.Page, container: fitz.Rect, ground_hex: str | None,
                            exclude: list[fitz.Rect] | None = None, dpi: float = 200, thr: float = 30) -> fitz.Rect | None:
    """Biên hình in đo trên ảnh dựng: điểm ảnh khác màu nền trong khung chứa (bỏ vùng loại trừ)."""
    s = dpi / 72
    img = render_rgb(page, container, s).astype(np.int16)
    if ground_hex:
        g = np.array(_hex_rgb(ground_hex), np.int16)
    else:
        g = np.array([255, 255, 255], np.int16)
    mask = np.abs(img - g).max(axis=2) > thr
    for e in exclude or []:
        r = (e & container)
        if r.is_empty:
            continue
        x0 = int((r.x0 - container.x0) * s) - 1; x1 = int((r.x1 - container.x0) * s) + 2
        y0 = int((r.y0 - container.y0) * s) - 1; y1 = int((r.y1 - container.y0) * s) + 2
        mask[max(0, y0):y1, max(0, x0):x1] = False
    # bỏ một hàng/cột viền (khử răng cưa mép nền)
    bw = max(2, int(round(0.6 / 25.4 * dpi)))  # bỏ viền 0,6 mm (nét viền/khử răng cưa của nền)
    mask[:bw, :] = mask[-bw:, :] = False
    mask[:, :bw] = mask[:, -bw:] = False
    ys = np.where(mask.any(axis=1))[0]
    xs = np.where(mask.any(axis=0))[0]
    if len(xs) == 0:
        return None
    return fitz.Rect(container.x0 + xs[0] / s, container.y0 + ys[0] / s,
                     container.x0 + (xs[-1] + 1) / s, container.y0 + (ys[-1] + 1) / s)


def measure_art_bbox(page: fitz.Page, container: fitz.Rect, removed: set[int] | None = None) -> fitz.Rect | None:
    """Biên hình in = hợp các đối tượng vector/ảnh nằm trọn trong khung chứa (không tính nền và chú thích)."""
    u = fitz.Rect()
    removed = removed or set()
    for d in page.get_drawings():
        r = fitz.Rect(d["rect"])
        if d.get("seqno") in removed:
            continue
        if r.width >= container.width * 0.98 and r.height >= container.height * 0.98:
            continue  # chính là nền
        if r.is_empty or not (r in container):
            continue
        if d.get("fill") is None and d.get("color") is None:
            continue
        u |= r
    for info in page.get_image_info():
        r = fitz.Rect(info["bbox"]) & container
        if not r.is_empty and r.width < container.width * 0.98:
            u |= r
    return None if u.is_empty else u


# ---------------------------------------------------------------- màu đo được

def measure_colors(page: fitz.Page, clip: fitz.Rect, max_raster: int = 12) -> list[dict]:
    """Màu thật trong PDF: [{hex, nguon: vector|anh, ty_le (% diện tích trên ảnh dựng)}]."""
    found: dict[str, dict] = {}
    for d in page.get_drawings():
        r = fitz.Rect(d["rect"])
        if not (r in clip or (r.intersects(clip) and r.width >= clip.width * 0.98)):
            continue
        for key in ("fill", "color"):
            h = color_to_hex(d.get(key))
            if h:
                found.setdefault(h, {"hex": h, "nguon": "vector", "ty_le": 0.0})
    scale = min(1.0, 900.0 / max(clip.width, clip.height, 1))
    img = render_rgb(page, clip, scale).reshape(-1, 3).astype(np.int32)
    total = float(img.shape[0])
    q = img >> 3
    keys = (q[:, 0] << 10) | (q[:, 1] << 5) | q[:, 2]
    uniq, inv, counts = np.unique(keys, return_inverse=True, return_counts=True)
    order = np.argsort(-counts)
    picked: list[np.ndarray] = []
    vec = {h: np.array(_hex_rgb(h), float) for h in found}
    for idx in order[:300]:
        share = counts[idx] / total
        if share < 0.003:
            break
        mean = img[inv == idx].mean(axis=0)
        near = min(((np.linalg.norm(v - mean), h) for h, v in vec.items()), default=(999, None))
        if near[0] < 10:
            found[near[1]]["ty_le"] = round(found[near[1]]["ty_le"] + share * 100, 2)
            continue
        if any(np.linalg.norm(mean - p) < 20 for p in picked) or len(picked) >= max_raster:
            continue
        picked.append(mean)
        h = rgb_to_hex(mean)
        found.setdefault(h, {"hex": h, "nguon": "anh", "ty_le": round(share * 100, 2)})
    return sorted(found.values(), key=lambda v: (v["nguon"] != "vector", -v["ty_le"]))


def _hex_rgb(h: str):
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def text_summary(doc: fitz.Document, max_chars: int = 6000) -> str:
    parts = []
    for i, page in enumerate(doc):
        t = page.get_text("text").strip()
        parts.append(f"--- Trang {i + 1} ({page.rect.width * PT2MM:.1f} x {page.rect.height * PT2MM:.1f} mm) ---\n"
                     + (t or "(không có chữ trích được — chữ có thể đã chuyển thành nét)"))
    return "\n".join(parts)[:max_chars]


def pdf_bytes_for_claude(doc: fitz.Document, page_index: int = 0) -> bytes:
    data = doc.tobytes(garbage=0)
    if len(data) < 24 * 1024 * 1024 and doc.page_count <= 100:
        return data
    sub = fitz.open()
    sub.insert_pdf(doc, from_page=page_index, to_page=page_index)
    return sub.tobytes(garbage=3, deflate=True)


# ---------------------------------------------------------------- loại chú thích

_TOKEN = re.compile(
    rb"(?P<ws>[\s\x00]+)|(?P<cmt>%[^\r\n]*)|(?P<str>\()|(?P<hex><(?!<)[0-9A-Fa-f\s]*>)"
    rb"|(?P<dict><<|>>)|(?P<arr>[\[\]])|(?P<name>/[^\s/\[\]()<>{}%]*)"
    rb"|(?P<num>[+-]?(?:\d+\.?\d*|\.\d+))|(?P<op>[A-Za-z'\"*][A-Za-z0-9'\"*]*)|(?P<other>.)", re.S)

_PAINT = {b"S", b"s", b"f", b"F", b"f*", b"B", b"B*", b"b", b"b*"}


def _read_string(buf: bytes, i: int) -> int:
    depth, n = 0, len(buf)
    while i < n:
        c = buf[i]
        if c == 0x5C:  # backslash
            i += 2
            continue
        if c == 0x28:
            depth += 1
        elif c == 0x29:
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return n


def _mul(a, b):
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3],
            a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
            a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])


@dataclass
class PaintOp:
    start: int
    end: int
    op: bytes
    bbox: fitz.Rect  # toạ độ trang (gốc trên-trái, point)
    ends: tuple = ()  # điểm đầu và cuối của đường vẽ


def scan_paint_ops(stream: bytes, page_h: float) -> list[PaintOp]:
    """Đọc luồng nội dung cấp trang, trả các lệnh tô/vẽ kèm biên của đường vẽ."""
    ops: list[PaintOp] = []
    ctm = (1, 0, 0, 1, 0, 0)
    stack = []
    operands: list = []
    pts: list[tuple[float, float]] = []
    i, n = 0, len(stream)
    while i < n:
        m = _TOKEN.match(stream, i)
        if not m:
            break
        kind = m.lastgroup
        if kind == "str":
            i = _read_string(stream, i)
            operands.append(None)
            continue
        i = m.end()
        if kind in ("ws", "cmt"):
            continue
        tok = m.group(kind)
        if kind == "num":
            operands.append(float(tok))
            continue
        if kind != "op":
            operands.append(None)
            continue
        if tok == b"BI":  # ảnh nội tuyến: bỏ qua tới EI
            j = stream.find(b"EI", i)
            while j != -1 and not (j + 2 >= n or stream[j + 2:j + 3].isspace()):
                j = stream.find(b"EI", j + 2)
            i = n if j == -1 else j + 2
            operands = []
            continue

        def tp(x, y):
            X = ctm[0] * x + ctm[2] * y + ctm[4]
            Y = ctm[1] * x + ctm[3] * y + ctm[5]
            return X, page_h - Y

        nums = [v for v in operands if isinstance(v, float)]
        if tok == b"q":
            stack.append(ctm)
        elif tok == b"Q":
            ctm = stack.pop() if stack else (1, 0, 0, 1, 0, 0)
        elif tok == b"cm" and len(nums) >= 6:
            ctm = _mul(tuple(nums[-6:]), ctm)
        elif tok in (b"m", b"l") and len(nums) >= 2:
            pts.append(tp(*nums[-2:]))
        elif tok == b"c" and len(nums) >= 6:
            pts += [tp(*nums[-6:-4]), tp(*nums[-4:-2]), tp(*nums[-2:])]
        elif tok in (b"v", b"y") and len(nums) >= 4:
            pts += [tp(*nums[-4:-2]), tp(*nums[-2:])]
        elif tok == b"re" and len(nums) >= 4:
            x, y, w, h = nums[-4:]
            pts += [tp(x, y), tp(x + w, y + h)]
        elif tok in _PAINT or tok == b"n":
            if tok in _PAINT and pts:
                xs = [p[0] for p in pts]
                ys = [p[1] for p in pts]
                ops.append(PaintOp(m.start(), m.end(), tok, fitz.Rect(min(xs), min(ys), max(xs), max(ys)),
                                   (pts[0], pts[-1])))
            pts = []
        operands = []
    return ops


def remove_annotations(doc: fitz.Document, page_index: int, frame: fitz.Rect,
                       extra_rects: list[fitz.Rect] | None = None, tol: float = 0.5) -> tuple[fitz.Document, list]:
    """Tạo bản sao PDF đã bỏ các nét chú thích (mũi tên, đường dẫn) cắt ngang biên vùng hình.

    Một đối tượng bị bỏ khi biên của nó vừa nằm trong vừa vượt ra ngoài khung hình mà không phủ cả khung
    (nền vải phủ cả khung nên được giữ), hoặc nằm trọn trong vùng loại trừ người dùng vẽ.
    Trả về (bản sao, danh sách đối tượng đã bỏ).
    """
    out = fitz.open()
    out.insert_pdf(doc, from_page=page_index, to_page=page_index)
    page = out[0]
    page.clean_contents()  # gộp thành một luồng
    xref = page.get_contents()[0]
    stream = out.xref_stream(xref)
    ph = page.mediabox.height
    extra_rects = extra_rects or []
    big = fitz.Rect(frame.x0 - tol, frame.y0 - tol, frame.x1 + tol, frame.y1 + tol)
    small = fitz.Rect(frame.x0 + tol, frame.y0 + tol, frame.x1 - tol, frame.y1 - tol)
    cut = []
    all_ops = scan_paint_ops(stream, ph)
    for op in all_ops:
        r = fitz.Rect(op.bbox)
        if r.width < 1 or r.height < 1:  # đường thẳng: bơm biên để xét giao
            r = fitz.Rect(r.x0 - 0.5, r.y0 - 0.5, r.x1 + 0.5, r.y1 + 0.5)
        covers = r.x0 <= small.x0 and r.y0 <= small.y0 and r.x1 >= small.x1 and r.y1 >= small.y1
        inside = r.intersects(small)
        outside = not (r in big)
        if (inside and outside and not covers) or any(r in e for e in extra_rects):
            cut.append(op)
    # Đầu mũi tên: hình nhỏ chạm điểm cuối (nằm trong khung) của nét chú thích vừa bỏ
    tips = [fitz.Point(*e) for op in cut for e in op.ends if fitz.Point(*e) in big]
    if tips:
        for op in all_ops:
            if op in cut:
                continue
            r = op.bbox
            if max(r.width, r.height) > 25:
                continue
            rr = fitz.Rect(r.x0 - 3, r.y0 - 3, r.x1 + 3, r.y1 + 3)
            if any(t in rr for t in tips):
                cut.append(op)
        cut.sort(key=lambda o: o.start)
    if cut:
        parts, last = [], 0
        for op in cut:
            parts.append(stream[last:op.start])
            parts.append(b"n")
            last = op.end
        parts.append(stream[last:])
        out.update_stream(xref, b"".join(parts))
    return out, cut
