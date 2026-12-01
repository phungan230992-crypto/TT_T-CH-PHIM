"""Nhật ký thời gian và lỗi. Không bao giờ ghi API key."""
from __future__ import annotations

import datetime as _dt
import os
import re

_KEY_RE = re.compile(r"sk-ant-[A-Za-z0-9_\-]+")


def log_path() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.local/share")
    d = os.path.join(base, "TTKhungBang")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "nhat_ky.txt")


def log(msg: str) -> None:
    msg = _KEY_RE.sub("sk-ant-***", str(msg))
    try:
        with open(log_path(), "a", encoding="utf-8") as f:
            f.write(f"{_dt.datetime.now():%Y-%m-%d %H:%M:%S}  {msg}\n")
    except OSError:
        pass
