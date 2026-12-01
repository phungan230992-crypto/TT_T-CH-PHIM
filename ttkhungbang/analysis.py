"""Kiểm tra kết quả Claude trả về và tự điền phương án đầu tiên đạt kiểm tra."""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import Plan, Plate, SizeOption, color_dist

VEC_TOL = 6.0     # mã hex phải trùng màu vector đo được (sai số làm tròn)
IMG_TOL = 14.0    # màu đo trên ảnh dựng


@dataclass
class CheckResult:
    plan: Plan
    phuong_an_dat: int | None          # chỉ số phương án đã nạp (None = chưa có phương án đạt)
    loi_theo_phuong_an: list[list[str]] = field(default_factory=list)
    thieu: list[str] = field(default_factory=list)   # ô còn thiếu khi chưa có phương án đạt


def _color_ok(h: str, measured: list[dict]) -> bool:
    for c in measured:
        tol = VEC_TOL if c.get("nguon") == "vector" else IMG_TOL
        try:
            if color_dist(h, c["hex"]) <= tol:
                return True
        except ValueError:
            return False
    return False


def check_plates(plates: list[dict], measured: list[dict]) -> tuple[list[Plate], list[str]]:
    errs: list[str] = []
    out: list[Plate] = []
    names = [str(p.get("ten", "")) for p in plates]
    for d in plates:
        p = Plate.from_dict(d)
        p.bu_mm = 0.0
        if p.che_do == "mau":
            bad = [h for h in p.mau_nguon if not _color_ok(h, measured)]
            if not p.mau_nguon:
                errs.append(f"Bảng {p.ten}: thiếu màu nguồn.")
            if bad:
                errs.append(f"Bảng {p.ten}: màu {', '.join(bad)} không có trong PDF (không dùng).")
                p.mau_nguon = [h for h in p.mau_nguon if h not in bad]
        elif p.che_do in ("tat_ca", "lot_trang"):
            if not p.can_cu.strip():
                errs.append(f"Bảng {p.ten}: {p.che_do} không có căn cứ trong tài liệu.")
            for t in p.tru_bang:
                if t not in names:
                    errs.append(f"Bảng {p.ten}: bảng trừ '{t}' không có trong phương án.")
        else:
            errs.append(f"Bảng {p.ten}: loại '{p.che_do}' phần mềm chưa tách được, cần xác nhận.")
        out.append(p)
    if len(set(names)) != len(names):
        errs.append("Tên bảng bị trùng.")
    return out, errs


def build_plan(result: dict, measured: list[dict], art_rect_mm: list[float] | None, nen_do: str | None,
               base: Plan | None = None) -> CheckResult:
    plan = (base or Plan()).clone()
    plan.ma_mau = result.get("ma_mau") or plan.ma_mau
    plan.trang = int(result.get("trang") or plan.trang or 1)
    plan.sizes = [SizeOption.from_dict(s) for s in result.get("sizes", [])]
    plan.can_xac_nhan = [str(x) for x in result.get("can_xac_nhan", [])]
    # nền: chỉ nhận màu đo được
    nen = result.get("nen") or ""
    if nen_do:
        plan.nen = nen_do
    elif nen and _color_ok(nen, measured):
        plan.nen = nen
    if art_rect_mm:
        plan.vung_cat_mm = list(art_rect_mm)
        plan.vung_cat_nguon = "đo tự động trên PDF"

    sizes = {s.ten.strip().lower(): s for s in plan.sizes}
    all_errs: list[list[str]] = []
    chosen = None
    for i, pa in enumerate(result.get("phuong_an", [])):
        errs = []
        s = sizes.get(str(pa.get("size", "")).strip().lower())
        if s is None:
            errs.append(f"Size '{pa.get('size')}' không có trong danh sách size đọc được.")
        elif s.rong_mm <= 0 or s.cao_mm <= 0:
            errs.append(f"Size {s.ten}: thiếu kích thước.")
        elif not s.nguon.strip():
            errs.append(f"Size {s.ten}: không ghi nguồn trong PDF.")
        if not art_rect_mm:
            errs.append("Chưa đo được vùng hình in.")
        plates, perr = check_plates(pa.get("bang", []), measured)
        errs += perr
        if not plates:
            errs.append("Phương án không có bảng nào.")
        all_errs.append(errs)
        if not errs and chosen is None:
            chosen = i
            plan.size, plan.rong_mm, plan.cao_mm = s.ten, s.rong_mm, s.cao_mm
            plan.bu_ngang_mm, plan.bu_doc_mm = s.bu_ngang_mm, s.bu_doc_mm
            plan.bang = plates
    res = CheckResult(plan, chosen, all_errs)
    if chosen is None:
        # Chỉ điền phần xác minh được
        ok_sizes = [s for s in plan.sizes if s.rong_mm > 0 and s.cao_mm > 0 and s.nguon.strip()]
        if ok_sizes:
            s = ok_sizes[0]
            plan.size, plan.rong_mm, plan.cao_mm = s.ten, s.rong_mm, s.cao_mm
            plan.bu_ngang_mm, plan.bu_doc_mm = s.bu_ngang_mm, s.bu_doc_mm
        else:
            res.thieu.append("Kích thước (Rộng/Cao mm)")
        if not art_rect_mm:
            res.thieu.append("Vùng hình in")
        pas = result.get("phuong_an", [])
        if pas:
            plates, perr = check_plates(pas[0].get("bang", []), measured)
            plan.bang = plates   # giữ tên bảng, màu chưa đạt đã bị bỏ
            for e in perr:
                res.thieu.append(e)
        else:
            res.thieu.append("Danh sách bảng phim")
        plan.can_xac_nhan = res.thieu + plan.can_xac_nhan
    return res


def apply_proposal(current: Plan, de_xuat: dict, measured: list[dict]) -> tuple[Plan, list[str], list[str]]:
    """Trả (phương án mới, danh sách thay đổi, lỗi kiểm tra). Không ghi đè vùng hình, trang, mã mẫu."""
    new = current.clone()
    new.size = str(de_xuat.get("size") or current.size)
    new.rong_mm = round(float(de_xuat.get("rong_mm") or current.rong_mm), 3)
    new.cao_mm = round(float(de_xuat.get("cao_mm") or current.cao_mm), 3)
    new.bu_ngang_mm = float(de_xuat.get("bu_ngang_mm", current.bu_ngang_mm) or 0)
    new.bu_doc_mm = float(de_xuat.get("bu_doc_mm", current.bu_doc_mm) or 0)
    nen = str(de_xuat.get("nen") or current.nen)
    errs = []
    if nen.upper() != current.nen.upper():
        if _color_ok(nen, measured):
            new.nen = nen
        else:
            errs.append(f"Nền {nen} không có trong PDF, giữ {current.nen}.")
    plates, perr = check_plates(de_xuat.get("bang", []), measured)
    # giữ các thông số người dùng đã chỉnh (dung sai, bù mép, căn cứ) của bảng trùng tên
    old = {p.ten: p for p in current.bang}
    for p in plates:
        if p.ten in old:
            p.dung_sai = old[p.ten].dung_sai
            p.bu_mm = old[p.ten].bu_mm
            if not p.can_cu and old[p.ten].can_cu:
                p.can_cu = old[p.ten].can_cu
    perr = [e for e in perr if "không có căn cứ" not in e or not any(
        p.can_cu for p in plates if p.ten in e)]
    new.bang = plates if plates else current.bang
    errs += perr
    return new, diff_plans(current, new), errs


def diff_plans(a: Plan, b: Plan) -> list[str]:
    ch = []
    for f, lab in (("size", "Size"), ("rong_mm", "Rộng mm"), ("cao_mm", "Cao mm"), ("bu_ngang_mm", "Bù ngang mm"),
                   ("bu_doc_mm", "Bù dọc mm"), ("nen", "Nền"), ("vung_cat_mm", "Vùng hình")):
        if getattr(a, f) != getattr(b, f):
            ch.append(f"{lab}: {getattr(a, f)} → {getattr(b, f)}")
    an = [(p.ten, p.che_do, tuple(p.mau_nguon), tuple(p.tru_bang), p.thu_tu) for p in a.plates_sorted()]
    bn = [(p.ten, p.che_do, tuple(p.mau_nguon), tuple(p.tru_bang), p.thu_tu) for p in b.plates_sorted()]
    if an != bn:
        ch.append(f"Bảng: {len(an)} → {len(bn)} bảng: " + "; ".join(
            f"{t[4]}. {t[0]} [{t[1]}{' ' + ','.join(t[2]) if t[2] else ''}{' trừ ' + ','.join(t[3]) if t[3] else ''}]"
            for t in bn))
    return ch
