"""Mở file mẫu: PDF (ảnh nhúng hoặc vùng khoanh), PNG, JPG, TIFF, PSD (ảnh gộp).
Ảnh có ICC được chuyển về sRGB bằng LittleCMS (Pillow ImageCms)."""
from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms

Image.MAX_IMAGE_PIXELS = None
MM_PER_PT = 25.4 / 72


@dataclass
class Source:
    path: str
    rgb: np.ndarray            # HxWx3 uint8 sRGB
    alpha: np.ndarray          # HxW float32 0..1 (1 = có hình)
    width_mm: float
    kind: str = 'image'        # image | pdf-image | pdf-vector
    note: str = ''
    page_preview: np.ndarray | None = None   # ảnh trang PDF để khoanh vùng
    page_size_mm: tuple = (0, 0)
    region_mm: tuple | None = None           # x0,y0,x1,y1 trên trang
    candidates: list = field(default_factory=list)
    bg_rgb: tuple | None = None               # màu nền tham khảo đã bỏ (PDF vector)

    @property
    def height_mm(self):
        return self.width_mm * self.rgb.shape[0] / self.rgb.shape[1]

    @property
    def ppi(self):
        return self.rgb.shape[1] / (self.width_mm / 25.4)


def _to_srgb(im: Image.Image) -> Image.Image:
    icc = im.info.get('icc_profile')
    if icc:
        try:
            src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
            dst = ImageCms.createProfile('sRGB')
            mode = 'RGBA' if im.mode in ('RGBA', 'LA', 'PA') else 'RGB'
            if im.mode == 'CMYK':
                return ImageCms.profileToProfile(im, src, dst, outputMode='RGB')
            return ImageCms.profileToProfile(im.convert(mode), src, dst, outputMode=mode)
        except Exception:
            pass
    return im


def open_image(path: str) -> Source:
    im = Image.open(path)
    im.load()
    dpi = im.info.get('dpi', (300, 300))[0] or 300
    if dpi < 30:
        dpi = 300
    im = _to_srgb(im)
    has_a = im.mode in ('RGBA', 'LA', 'PA') or (im.mode == 'P' and 'transparency' in im.info)
    rgba = np.array(im.convert('RGBA'))
    alpha = rgba[..., 3].astype(np.float32) / 255 if has_a else np.ones(rgba.shape[:2], np.float32)
    w_mm = rgba.shape[1] / dpi * 25.4
    return Source(path, rgba[..., :3].copy(), alpha, w_mm, 'image',
                  f'Ảnh {rgba.shape[1]}×{rgba.shape[0]} px, {dpi:.0f} ppi trong file')


def _pdf():
    import pymupdf
    return pymupdf


def pdf_page_info(path: str, page_index: int = 0):
    fitz = _pdf()
    doc = fitz.open(path)
    page = doc[page_index]
    pix = page.get_pixmap(dpi=72)
    prev = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, pix.n)[..., :3].copy()
    cands = []
    for img in page.get_images(full=True):
        xref, smask, w, h = img[0], img[1], img[2], img[3]
        if w * h < 400 * 400:
            continue
        rects = page.get_image_rects(xref)
        if not rects:
            continue
        r = rects[0]
        cands.append(dict(xref=xref, smask=smask, w=w, h=h,
                          rect_mm=(r.x0 * MM_PER_PT, r.y0 * MM_PER_PT, r.x1 * MM_PER_PT, r.y1 * MM_PER_PT)))
    cands.sort(key=lambda c: -c['w'] * c['h'])
    size = (page.rect.width * MM_PER_PT, page.rect.height * MM_PER_PT)
    doc.close()
    return prev, size, cands


def open_pdf_image(path: str, cand: dict, page_index: int = 0) -> Source:
    """Lấy ảnh nhúng nguyên độ phân giải (kèm kênh alpha nếu có)."""
    fitz = _pdf()
    doc = fitz.open(path)
    pix = fitz.Pixmap(doc, cand['xref'])
    if pix.colorspace and pix.colorspace.n != 3:
        pix = fitz.Pixmap(fitz.csRGB, pix)
    arr = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, pix.n)
    rgb = arr[..., :3].copy()
    alpha = np.ones(rgb.shape[:2], np.float32)
    if pix.alpha:
        alpha = arr[..., 3].astype(np.float32) / 255
    elif cand.get('smask'):
        m = fitz.Pixmap(doc, cand['smask'])
        a = np.frombuffer(m.samples, np.uint8).reshape(m.h, m.w, m.n)[..., 0]
        if a.shape != alpha.shape:
            a = np.array(Image.fromarray(a).resize(alpha.shape[::-1], Image.BILINEAR))
        alpha = a.astype(np.float32) / 255
    r = cand['rect_mm']
    prev, size, cands = pdf_page_info(path, page_index)
    doc.close()
    return Source(path, rgb, alpha, r[2] - r[0], 'pdf-image',
                  f'Ảnh nhúng trong PDF {rgb.shape[1]}×{rgb.shape[0]} px'
                  + (', có kênh trong suốt' if alpha.min() < 0.99 else ''),
                  prev, size, r, cands)


def open_pdf_region(path: str, region_mm, dpi: int = 600, page_index: int = 0,
                    drop_background: bool = True) -> Source:
    """Dựng vùng khoanh trên trang PDF (hình vector) ở dpi cho trước.
    Màu chiếm nhiều nhất ở viền vùng được coi là nền tham khảo và bỏ đi (alpha=0)."""
    fitz = _pdf()
    doc = fitz.open(path)
    page = doc[page_index]
    x0, y0, x1, y1 = region_mm
    clip = fitz.Rect(x0 / MM_PER_PT, y0 / MM_PER_PT, x1 / MM_PER_PT, y1 / MM_PER_PT)
    pix = page.get_pixmap(dpi=dpi, clip=clip, alpha=False)
    rgb = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, pix.n)[..., :3].copy()
    alpha = np.ones(rgb.shape[:2], np.float32)
    bg_rgb = None
    note = f'Vùng vector dựng ở {dpi} dpi'
    if drop_background:
        border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
        q = (border // 8).astype(np.int32)
        key = q[:, 0] * 1024 + q[:, 1] * 32 + q[:, 2]
        vals, cnt = np.unique(key, return_counts=True)
        if cnt.max() > 0.6 * len(border):
            sel = border[key == vals[cnt.argmax()]]
            bg = np.median(sel, 0)
            from .color import rgb2lab
            d = np.linalg.norm(rgb2lab(rgb.astype(np.float32)) - rgb2lab(bg), axis=-1)
            alpha = np.clip((d - 4) / 10, 0, 1).astype(np.float32)
            bg_rgb = tuple(int(v) for v in bg)
            note += f'; đã bỏ nền tham khảo #{int(bg[0]):02X}{int(bg[1]):02X}{int(bg[2]):02X}'
    # cắt sát hình (biên vùng có mực), giữ đúng tỷ lệ mm
    ys, xs = np.nonzero(alpha > 0.05)
    if len(xs):
        mm_px = 25.4 / dpi
        rgb = rgb[ys.min():ys.max() + 1, xs.min():xs.max() + 1].copy()
        alpha = alpha[ys.min():ys.max() + 1, xs.min():xs.max() + 1].copy()
        x0, y0 = x0 + xs.min() * mm_px, y0 + ys.min() * mm_px
        x1, y1 = x0 + rgb.shape[1] * mm_px, y0 + rgb.shape[0] * mm_px
    prev, size, cands = pdf_page_info(path, page_index)
    doc.close()
    return Source(path, rgb, alpha, x1 - x0, 'pdf-vector', note, prev, size,
                  (float(x0), float(y0), float(x1), float(y1)), cands, bg_rgb)


def auto_region(path: str, page_index: int = 0):
    """Đoán vùng hình trên tờ tài liệu: khối có màu lớn nhất (bỏ chữ đen nhỏ, khung bảng)."""
    import cv2
    fitz = _pdf()
    doc = fitz.open(path)
    page = doc[page_index]
    dpi = 50
    pix = page.get_pixmap(dpi=dpi)
    a = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, pix.n)[..., :3].astype(np.int16)
    sat = a.max(-1) - a.min(-1)
    ink = (sat > 25) | (a.mean(-1) < 200)
    ink = cv2.morphologyEx(ink.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    ink = cv2.dilate(ink, np.ones((5, 5), np.uint8))
    n, cc, st, _ = cv2.connectedComponentsWithStats(ink)
    doc.close()
    if n <= 1:
        return None
    i = 1 + int(np.argmax(st[1:, 4]))
    x, y, w, h = st[i, :4]
    k = 25.4 / dpi
    # Nếu khối lớn nhất là một tấm nền màu phẳng (nền tham khảo), lấy hình bên trong nó
    sub = a[y:y + h, x:x + w]
    q = (sub // 8).reshape(-1, 3)
    key = q[:, 0] * 1024 + q[:, 1] * 32 + q[:, 2]
    vals, cnt = np.unique(key, return_counts=True)
    if cnt.max() > 0.45 * len(key):
        ground = np.median(sub.reshape(-1, 3)[key == vals[cnt.argmax()]], 0)
        diff = (np.abs(sub - ground).max(-1) > 24).astype(np.uint8)
        diff = cv2.morphologyEx(diff, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
        n2, cc2, st2, _ = cv2.connectedComponentsWithStats(cv2.dilate(diff, np.ones((7, 7), np.uint8)))
        keep = []
        for j in range(1, n2):
            xx, yy, ww, hh, ar = st2[j]
            touches = xx <= 1 or yy <= 1 or xx + ww >= w - 1 or yy + hh >= h - 1
            if not touches and ar > 30:
                keep.append((xx, yy, xx + ww, yy + hh))
        if keep:
            kk = np.array(keep)
            bx0, by0 = kk[:, 0].min(), kk[:, 1].min()
            bx1, by1 = kk[:, 2].max(), kk[:, 3].max()
            pad = 4
            return ((x + max(bx0 - pad, 0)) * k, (y + max(by0 - pad, 0)) * k,
                    (x + min(bx1 + pad, w)) * k, (y + min(by1 + pad, h)) * k)
    return (x * k, y * k, (x + w) * k, (y + h) * k)


def open_any(path: str) -> Source:
    ext = Path(path).suffix.lower()
    if ext == '.pdf':
        prev, size, cands = pdf_page_info(path)
        if cands and cands[0]['w'] * cands[0]['h'] > 1200 * 1200:
            return open_pdf_image(path, cands[0])
        reg = auto_region(path) or (0, 0, size[0], size[1])
        return open_pdf_region(path, reg)
    return open_image(path)
