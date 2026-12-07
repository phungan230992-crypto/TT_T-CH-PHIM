"""Dữ liệu: mực, vải, thông số xưởng, size, dự án. Lưu JSON để mở lại."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

ROLES = {
    'underbase': 'Trắng lót',
    'highlight': 'Trắng sáng',
    'color': 'Màu',
    'black': 'Đen / bóng tối',
    'spot': 'Màu spot',
}

STATUS = [
    'Bản mô phỏng',
    'Bản kỹ thuật chờ kiểm tra',
    'Bản đủ điều kiện in thử',
    'Bản đã được xưởng nghiệm thu sản xuất',
]


@dataclass
class Ink:
    name: str
    rgb: tuple            # sRGB 0..255 (đo hoặc ước lượng)
    role: str = 'color'
    opacity: float = 0.85  # độ che phủ mô phỏng 0..1
    measured: bool = False  # True = đã đo bằng máy đo màu trên vải thật
    mesh: str = ''
    note: str = ''
    visible: bool = True
    gain: float = 1.0      # nhân sắc độ khi xem và xuất (thanh điều chỉnh)

    @staticmethod
    def from_dict(d):
        d = dict(d); d['rgb'] = tuple(d['rgb'])
        return Ink(**{k: v for k, v in d.items() if k in Ink.__dataclass_fields__})


FABRICS = {
    'Đen': (24, 24, 26),
    'Trắng': (244, 244, 242),
    'Xám Grey Wash': (75, 82, 99),
    'Navy': (32, 38, 62),
    'Đỏ': (150, 24, 32),
}

SIZES_DEFAULT = ['XS', 'S', 'M', 'L', 'XL', 'XXL', 'XXXL']


@dataclass
class Workshop:
    """Thông số xưởng. Mặc định là ĐỀ XUẤT, chưa phải quy chuẩn đã nghiệm thu."""
    lpi: float = 55.0
    angle: float = 22.5
    dot: str = 'Tròn/elip'
    mesh_default: str = '120 T/cm'
    mesh_underbase: str = '48–55 T/cm'
    mesh_highlight: str = '77–90 T/cm'
    film_ppi: int = 300           # độ phân giải ảnh phim chưa tram
    margin_mm: float = 20.0       # lề phim quanh hình
    choke_mm: float = 0.25        # co lớp lót
    trap_mm: float = 0.2          # bù chồng màu spot
    min_dot: float = 0.03         # dưới mức này bỏ (điểm không giữ được)
    max_dot: float = 0.97         # trên mức này thành đặc
    accepted: bool = False        # True khi xưởng đã nghiệm thu bộ thông số này


@dataclass
class SizeSpec:
    name: str
    width_mm: float
    enabled: bool = True


def app_dir() -> Path:
    base = os.environ.get('APPDATA') or os.path.join(Path.home(), '.config')
    p = Path(base) / 'TTTachPhim2'
    p.mkdir(parents=True, exist_ok=True)
    return p


@dataclass
class Library:
    workshop: Workshop = field(default_factory=Workshop)
    inks: list = field(default_factory=list)   # thư viện mực xưởng: list[Ink]

    @staticmethod
    def path() -> Path:
        """Mặc định trên máy; có thể trỏ sang file dùng chung trên mạng nội bộ cho cả xưởng."""
        cfg = app_dir() / 'cau_hinh.json'
        if cfg.exists():
            try:
                p = json.loads(cfg.read_text(encoding='utf-8')).get('library_path')
                if p:
                    return Path(p)
            except Exception:
                pass
        return app_dir() / 'thu_vien_xuong.json'

    @staticmethod
    def set_shared_path(p: str | None):
        cfg = app_dir() / 'cau_hinh.json'
        cfg.write_text(json.dumps({'library_path': p or ''}, ensure_ascii=False), encoding='utf-8')

    @staticmethod
    def load() -> 'Library':
        p = Library.path()
        if p.exists():
            try:
                d = json.loads(p.read_text(encoding='utf-8'))
                return Library(Workshop(**{k: v for k, v in d.get('workshop', {}).items()
                                           if k in Workshop.__dataclass_fields__}),
                               [Ink.from_dict(i) for i in d.get('inks', [])])
            except Exception:
                pass
        return Library(Workshop(), default_inks())

    def save(self):
        d = {'workshop': asdict(self.workshop), 'inks': [asdict(i) for i in self.inks]}
        Library.path().write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding='utf-8')


def default_inks():
    """Mực cơ bản (ƯỚC LƯỢNG, chưa đo). Xưởng thay bằng số đo thật trong Thư viện."""
    return [
        Ink('Trắng lót', (238, 238, 236), 'underbase', 0.80),
        Ink('Trắng sáng', (250, 250, 250), 'highlight', 0.85),
        Ink('Đen', (28, 28, 32), 'black', 0.92),
        Ink('Đỏ', (200, 30, 45), 'color', 0.85),
        Ink('Vàng', (245, 205, 30), 'color', 0.85),
        Ink('Cyan', (0, 150, 210), 'color', 0.85),
        Ink('Xanh dương', (30, 60, 160), 'color', 0.88),
        Ink('Xám', (120, 120, 125), 'color', 0.88),
    ]
