"""Mô hình dữ liệu: phương án tách phim, bảng phim, size."""
from __future__ import annotations

import copy
from dataclasses import asdict, dataclass, field
from typing import Any

# mau: tách theo màu nguồn đo trong PDF
# tat_ca: mọi vùng có mực (Clear phủ toàn hình) — trừ các bảng ghi trong tru_bang
# lot_trang: như tat_ca nhưng dùng cho lót trắng (ví dụ "lót trắng trừ đen": tru_bang = ["B"])
CHE_DO = {"mau": "Theo màu nguồn", "tat_ca": "Toàn bộ vùng mực (Clear)", "lot_trang": "Lót trắng (toàn bộ trừ bảng)"}


def hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = (h or "").strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        raise ValueError(f"Mã màu không hợp lệ: {h!r}")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgb_to_hex(rgb) -> str:
    r, g, b = (max(0, min(255, int(round(float(x))))) for x in list(rgb)[:3])
    return f"#{r:02X}{g:02X}{b:02X}"


def color_dist(a: str, b: str) -> float:
    x, y = hex_to_rgb(a), hex_to_rgb(b)
    return sum((p - q) ** 2 for p, q in zip(x, y)) ** 0.5


@dataclass
class SizeOption:
    ten: str
    rong_mm: float
    cao_mm: float
    bu_ngang_mm: float = 0.0
    bu_doc_mm: float = 0.0
    nguon: str = ""

    @staticmethod
    def from_dict(d: dict) -> "SizeOption":
        return SizeOption(ten=str(d.get("ten", "")), rong_mm=float(d.get("rong_mm", 0) or 0),
                          cao_mm=float(d.get("cao_mm", 0) or 0), bu_ngang_mm=float(d.get("bu_ngang_mm", 0) or 0),
                          bu_doc_mm=float(d.get("bu_doc_mm", 0) or 0), nguon=str(d.get("nguon", "") or ""))


@dataclass
class Plate:
    ten: str
    thu_tu: int = 1
    che_do: str = "mau"
    mau_nguon: list[str] = field(default_factory=list)
    dung_sai: int = 40
    tru_bang: list[str] = field(default_factory=list)
    bu_mm: float = 0.0           # nở (+) / co (-) mép, mm. Mặc định 0, không tự thêm.
    can_cu: str = ""
    ghi_chu: str = ""

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "Plate":
        return Plate(
            ten=str(d.get("ten", "")).strip() or "Bảng",
            thu_tu=int(d.get("thu_tu", 1) or 1),
            che_do=str(d.get("che_do", "mau") or "mau"),
            mau_nguon=[str(x).strip().upper() for x in d.get("mau_nguon", []) or [] if str(x).strip()],
            dung_sai=int(d.get("dung_sai", 40) or 40),
            tru_bang=[str(x) for x in d.get("tru_bang", []) or []],
            bu_mm=float(d.get("bu_mm", 0) or 0),
            can_cu=str(d.get("can_cu", "") or ""),
            ghi_chu=str(d.get("ghi_chu", "") or ""),
        )


@dataclass
class Plan:
    ma_mau: str = ""
    trang: int = 1                       # 1-based
    size: str = ""
    rong_mm: float = 0.0                 # khổ hình in danh nghĩa
    cao_mm: float = 0.0
    bu_ngang_mm: float = 0.0             # phần bù khổ phim (phóng phim, giữ tỷ lệ). Mặc định 0.
    bu_doc_mm: float = 0.0
    vung_cat_mm: list[float] = field(default_factory=list)   # [x0,y0,x1,y1] mm từ góc trên-trái trang
    vung_cat_nguon: str = ""             # "đo tự động", "người dùng chọn", "Claude đề xuất"...
    vung_loai_tru_mm: list[list[float]] = field(default_factory=list)
    loai_chu_thich: bool = True          # bỏ mũi tên/đường chú thích cắt ngang biên nền
    nen: str = "#FFFFFF"
    kieu_phim: str = "lien_tuc"          # lien_tuc: K liên tục cho RIP; net: đen trắng 1 bit
    dpi: int = 300
    sizes: list[SizeOption] = field(default_factory=list)
    bang: list[Plate] = field(default_factory=list)
    can_xac_nhan: list[str] = field(default_factory=list)

    def clone(self) -> "Plan":
        return copy.deepcopy(self)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "Plan":
        return Plan(
            ma_mau=str(d.get("ma_mau", "") or ""),
            trang=int(d.get("trang", 1) or 1),
            size=str(d.get("size", "") or ""),
            rong_mm=float(d.get("rong_mm", 0) or 0),
            cao_mm=float(d.get("cao_mm", 0) or 0),
            bu_ngang_mm=float(d.get("bu_ngang_mm", 0) or 0),
            bu_doc_mm=float(d.get("bu_doc_mm", 0) or 0),
            vung_cat_mm=[float(x) for x in (d.get("vung_cat_mm") or [])],
            vung_cat_nguon=str(d.get("vung_cat_nguon", "") or ""),
            vung_loai_tru_mm=[[float(x) for x in r] for r in (d.get("vung_loai_tru_mm") or [])],
            loai_chu_thich=bool(d.get("loai_chu_thich", True)),
            nen=str(d.get("nen", "#FFFFFF") or "#FFFFFF"),
            kieu_phim=str(d.get("kieu_phim", "lien_tuc") or "lien_tuc"),
            dpi=int(d.get("dpi", 300) or 300),
            sizes=[SizeOption.from_dict(s) for s in d.get("sizes", []) or []],
            bang=[Plate.from_dict(b) for b in d.get("bang", []) or []],
            can_xac_nhan=[str(x) for x in d.get("can_xac_nhan", []) or []],
        )

    def plates_sorted(self) -> list[Plate]:
        return sorted(self.bang, key=lambda b: b.thu_tu)

    @property
    def film_w_mm(self) -> float:
        return self.rong_mm + self.bu_ngang_mm

    @property
    def film_h_mm(self) -> float:
        return self.cao_mm + self.bu_doc_mm
