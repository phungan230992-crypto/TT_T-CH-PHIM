"""Gọi Claude API: kiểm tra kết nối, phân tích PDF, chat góp ý.

Khoá API chỉ nằm trong bộ nhớ của đối tượng này. Không ghi log, không in ra.
"""
from __future__ import annotations

import base64
import json
from typing import Any, Callable

import anthropic

DEFAULT_MODEL = "claude-opus-5-5"

# ---------------- Lược đồ JSON (structured outputs) ----------------

def _obj(props: dict, req: list[str] | None = None) -> dict:
    return {"type": "object", "additionalProperties": False, "required": req or list(props), "properties": props}


_STR = {"type": "string"}
_NUM = {"type": "number"}
_STRS = {"type": "array", "items": _STR}
_PLATE = _obj({
    "ten": _STR, "thu_tu": {"type": "integer"},
    "che_do": {"type": "string", "enum": ["mau", "tat_ca", "lot_trang", "khac"]},
    "mau_nguon": _STRS, "tru_bang": _STRS, "can_cu": _STR, "ghi_chu": _STR,
})
_SIZE = _obj({"ten": _STR, "rong_mm": _NUM, "cao_mm": _NUM, "bu_ngang_mm": _NUM, "bu_doc_mm": _NUM, "nguon": _STR})
ANALYSIS_SCHEMA = _obj({
    "ma_mau": _STR, "trang": {"type": "integer"}, "nen": _STR,
    "sizes": {"type": "array", "items": _SIZE},
    "phuong_an": {"type": "array", "items": _obj({"ten_phuong_an": _STR, "size": _STR,
                                                   "bang": {"type": "array", "items": _PLATE}})},
    "can_xac_nhan": _STRS, "tom_tat": _STR,
})
CHAT_SCHEMA = _obj({
    "tra_loi": _STR, "co_de_xuat": {"type": "boolean"},
    "de_xuat": _obj({"size": _STR, "rong_mm": _NUM, "cao_mm": _NUM, "bu_ngang_mm": _NUM, "bu_doc_mm": _NUM,
                     "nen": _STR, "bang": {"type": "array", "items": _PLATE}}),
    "giai_thich_thay_doi": _STRS,
})


def _load_knowledge() -> str:
    import os
    import sys
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    folder = os.path.join(base, "kienthuc") if not hasattr(sys, "_MEIPASS") else os.path.join(base, "ttkhungbang", "kienthuc")
    parts = []
    for name in ("SKILL.md", "quy_trinh.md", "Bai_hoc_mau.md", "VI_DU.md", "kiem-tra-phim-pdf.md"):
        fp = os.path.join(folder, name)
        if os.path.exists(fp):
            with open(fp, encoding="utf-8") as f:
                parts.append(f"<tai_lieu ten=\"{name}\">\n{f.read()}\n</tai_lieu>")
    return "\n\n".join(parts)


KNOWLEDGE = _load_knowledge()

SYSTEM_ANALYZE = """Bạn là kỹ thuật viên chế bản in lụa của xưởng Tiến Thắng. Bạn đọc PDF mẫu in và trả dữ liệu có cấu trúc để phần mềm TT Khung Bảng tự điền phương án tách phim.

Quy tắc bắt buộc:
- Chỉ dùng thông tin có trong tệp được gửi. Mỗi size phải ghi "nguon" là dòng chữ trích đúng trong PDF. Không bịa kích thước.
- Vùng hình in do phần mềm tự đo; bạn KHÔNG trả toạ độ. Nếu thấy vùng đo không hợp lý, ghi vào can_xac_nhan.
- mau_nguon PHẢI là mã hex chép đúng từ danh sách "Màu đo được trong PDF". Tuyệt đối không suy màu từ tên Pantone/TCX hay tên mực. Mỗi màu mực có thể gồm nhiều mã hex đo được. Không ghép được thì để rỗng và ghi vào can_xac_nhan.
- Không tự thêm Clear, lót trắng, tram hoặc phần bù khi tài liệu không ghi. Chỉ thêm khi có căn cứ trong tệp (ví dụ phim thợ ghi "CLEAR", "LÓT TRẮNG TRỪ ĐEN") và chép câu căn cứ vào can_cu. che_do "tat_ca" = toàn bộ vùng có mực (Clear phủ hình); "lot_trang" = toàn bộ vùng có mực trừ các bảng trong tru_bang (tru_bang ghi đúng tên bảng). Loại khác dùng "khac" và ghi vào can_xac_nhan.
- bu_ngang_mm, bu_doc_mm: phần bù khổ phim chỉ khi tệp ghi rõ (ví dụ "W: 339mm x H: 368mm(+4.8,+5.2)" → 4.8 và 5.2); nếu không ghi thì 0.
- Tên bảng giữ nguyên văn nhãn trên phim nếu có (ví dụ "MÀU A"); nếu không, dùng tên mực trong tài liệu.
- Mỗi phương án là một bộ bảng cho một size. Phương án đầu tiên là phương án bạn chắc nhất. Thứ tự bảng theo thứ tự ghi trên phim/lệnh, nếu không có thì theo thứ tự trong tài liệu, và ghi vào can_xac_nhan rằng thứ tự vào mực cần chốt.
- can_xac_nhan liệt kê ngắn mọi điểm chưa chắc hoặc thiếu dữ liệu. tom_tat: 3-6 câu tiếng Việt.

Kiến thức xưởng (tham chiếu, mã mới vẫn phải đọc trên chính hồ sơ của mã đó):
""" + KNOWLEDGE

SYSTEM_CHAT = """Bạn là kỹ thuật viên chế bản in lụa, đang góp ý thông số tách phim trong phần mềm TT Khung Bảng.
Mỗi lượt người dùng gửi kèm THÔNG SỐ HIỆN TẠI (JSON) và danh sách màu đo được. Hãy nhớ các lượt trước.
- tra_loi: ngắn gọn, tiếng Việt.
- Nếu người dùng yêu cầu đổi thông số: co_de_xuat = true, de_xuat là TOÀN BỘ thông số mới (không chỉ phần đổi), liệt kê từng thay đổi trong giai_thich_thay_doi.
- Đổi một cạnh và giữ tỷ lệ: cạnh kia = cạnh mới x (cạnh kia cũ / cạnh cũ), làm tròn 0,01 mm, ghi phép tính. Phần bù giữ nguyên trừ khi người dùng yêu cầu.
- Không đổi gì: co_de_xuat = false, de_xuat chép nguyên thông số hiện tại.
- Không suy màu từ tên Pantone/TCX; mau_nguon chỉ dùng mã hex trong danh sách màu đo được. Không tự thêm Clear, lót trắng, tram, phần bù khi chưa có yêu cầu hay căn cứ."""


class ClaudeError(Exception):
    pass


def _scrub(msg: str, key: str) -> str:
    if key:
        msg = msg.replace(key, "***")
    return msg


class ClaudeService:
    def __init__(self, api_key: str, model: str = DEFAULT_MODEL):
        self._key = api_key.strip()
        self.model = model.strip() or DEFAULT_MODEL
        self.usage_log: list[dict] = []
        self.last_content: list[dict] = []
        self._client = anthropic.Anthropic(api_key=self._key, max_retries=2, timeout=900.0)

    # ---- lỗi rõ ràng, không lộ khoá ----
    def _explain(self, e: Exception) -> ClaudeError:
        if isinstance(e, anthropic.AuthenticationError):
            m = "Khoá API không đúng hoặc đã bị thu hồi (401)."
        elif isinstance(e, anthropic.PermissionDeniedError):
            m = "Khoá API không có quyền dùng model này (403)."
        elif isinstance(e, anthropic.NotFoundError):
            m = f"Không tìm thấy model '{self.model}' (404). Kiểm tra lại tên model."
        elif isinstance(e, anthropic.RateLimitError):
            m = "Vượt giới hạn tốc độ hoặc hết hạn mức (429). Thử lại sau."
        elif isinstance(e, anthropic.BadRequestError):
            m = f"Yêu cầu không hợp lệ (400): {getattr(e, 'message', e)}"
        elif isinstance(e, anthropic.APIStatusError):
            m = f"Máy chủ Claude báo lỗi {e.status_code}: {getattr(e, 'message', e)}"
        elif isinstance(e, anthropic.APIConnectionError):
            m = "Không kết nối được tới api.anthropic.com. Kiểm tra mạng, tường lửa hoặc proxy."
        else:
            m = f"{type(e).__name__}: {e}"
        return ClaudeError(_scrub(m, self._key))

    def test_connection(self) -> str:
        try:
            r = self._client.messages.create(
                model=self.model, max_tokens=64,
                output_config={"effort": "low"},
                messages=[{"role": "user", "content": "Trả lời đúng một chữ: OK"}],
            )
        except Exception as e:  # noqa: BLE001
            raise self._explain(e) from None
        self._count(r, "Kiểm tra kết nối")
        return r.model

    def _count(self, msg, label: str) -> None:
        """Ghi số token thật của lần gọi (chỉ số đếm, không có nội dung hay key)."""
        u = getattr(msg, "usage", None)
        if u is None:
            return
        d = {"buoc": label,
             "vao": int(getattr(u, "input_tokens", 0) or 0),
             "cache_ghi": int(getattr(u, "cache_creation_input_tokens", 0) or 0),
             "cache_doc": int(getattr(u, "cache_read_input_tokens", 0) or 0),
             "ra": int(getattr(u, "output_tokens", 0) or 0)}
        self.usage_log.append(d)

    def _structured(self, system, messages, schema, effort="high", label: str = "") -> dict[str, Any]:
        kwargs = dict(
            model=self.model, max_tokens=32000, system=system, messages=messages,
            thinking={"type": "adaptive"},
            output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
        )
        try:
            # Bật chuyển model dự phòng phía máy chủ khi bị từ chối; nếu tài khoản chưa hỗ trợ thì gọi thường.
            try:
                with self._client.beta.messages.stream(
                    betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs
                ) as s:
                    msg = s.get_final_message()
            except anthropic.BadRequestError as e:
                if "fallback" not in str(e).lower():
                    raise
                with self._client.messages.stream(**kwargs) as s:
                    msg = s.get_final_message()
        except Exception as e:  # noqa: BLE001
            raise self._explain(e) from None
        self._count(msg, label or "Gọi Claude")
        if msg.stop_reason == "refusal":
            raise ClaudeError("Claude từ chối yêu cầu này.")
        if msg.stop_reason == "max_tokens":
            raise ClaudeError("Kết quả quá dài, bị cắt. Thử chọn ít trang hơn.")
        text = "".join(getattr(b, "text", "") for b in msg.content if getattr(b, "type", "") == "text")
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            raise ClaudeError("Claude trả dữ liệu không đọc được.") from None
        # Giữ nguyên các khối trả về (kể cả thinking) để gửi lại ở lượt sau.
        self.last_content = [b.model_dump(exclude_none=True) for b in msg.content]
        return data

    def analyze(self, pdf_bytes: bytes, measured: list[dict], text_hint: str, page_info: str,
                ref_pdf: bytes | None = None, ref_text: str = "") -> dict[str, Any]:
        colors = "\n".join(f"- {c['hex']} ({c['nguon']}, {c['ty_le']}% diện tích vùng hình)" for c in measured)
        content: list[dict] = [
            {"type": "document", "title": "Tài liệu mẫu",
             "source": {"type": "base64", "media_type": "application/pdf",
                        "data": base64.standard_b64encode(pdf_bytes).decode()}},
        ]
        if ref_pdf:
            content.append({"type": "document", "title": "Phim tham chiếu (phim thợ / RIP đã duyệt)",
                            "source": {"type": "base64", "media_type": "application/pdf",
                                       "data": base64.standard_b64encode(ref_pdf).decode()}})
        content[-1]["cache_control"] = {"type": "ephemeral"}
        prompt = (f"{page_info}\n\nMàu đo được trong PDF (chỉ được chọn từ danh sách này):\n{colors}\n\n"
                  f"Chữ trích từ tài liệu:\n{text_hint}\n")
        if ref_pdf:
            prompt += f"\nChữ trích từ phim tham chiếu:\n{ref_text}\n"
        prompt += "\nPhân tích mẫu in lụa này và trả dữ liệu theo lược đồ."
        content.append({"type": "text", "text": prompt})
        return self._structured(SYSTEM_ANALYZE, [{"role": "user", "content": content}], ANALYSIS_SCHEMA, effort="high", label="Phân tích mẫu")


class ChatSession:
    """Chat góp ý có nhớ lượt trước. Lượt đầu gửi kèm PDF (có cache)."""

    def __init__(self, svc: ClaudeService, pdf_bytes: bytes | None, summary: str):
        self.svc = svc
        self.history: list[dict] = []
        first: list[dict] = []
        if pdf_bytes:
            first.append({"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                          "data": base64.standard_b64encode(pdf_bytes).decode()},
                          "cache_control": {"type": "ephemeral"}})
        first.append({"type": "text", "text": "Kết quả phân tích trước đó:\n" + summary})
        self._first = first

    def ask(self, text: str, current_plan: dict, measured: list[dict],
            on_done: Callable[[dict], None] | None = None) -> dict:
        colors = ", ".join(c["hex"] for c in measured)
        content: list[dict] = []
        if not self.history:
            content.extend(self._first)
        content.append({"type": "text", "text":
                        f"THÔNG SỐ HIỆN TẠI:\n{json.dumps(current_plan, ensure_ascii=False)}\n"
                        f"Màu đo được: {colors}\n\nYÊU CẦU: {text}"})
        msgs = self.history + [{"role": "user", "content": content}]
        out = self.svc._structured(SYSTEM_CHAT, msgs, CHAT_SCHEMA, effort="medium", label="Chat Kĩ Thuật AI")
        self.history = msgs + [{"role": "assistant", "content": self.svc.last_content}]
        if on_done:
            on_done(out)
        return out
