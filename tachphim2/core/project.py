"""Lưu / mở dự án (.ttp = zip: project.json + nguon.npz + kenh.npz). Mở lại được kể cả khi file gốc đã chuyển chỗ."""
from __future__ import annotations

import io
import json
import zipfile
from dataclasses import asdict

import numpy as np

from .loader import Source
from .models import Ink, SizeSpec
from .separate import Result


def save(path, src: Source, result: Result | None, state: dict):
    d = dict(state)
    d['sizes'] = [asdict(s) for s in state.get('sizes', [])]
    d['source'] = dict(path=src.path, width_mm=src.width_mm, kind=src.kind, note=src.note,
                       region_mm=src.region_mm, bg_rgb=src.bg_rgb)
    if result is not None:
        d['result'] = dict(method=result.method, inks=[asdict(i) for i in result.inks], width_mm=result.width_mm,
                           fabric=list(result.fabric), stats=result.stats)
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('project.json', json.dumps(d, ensure_ascii=False, indent=1, default=float))
        b = io.BytesIO(); np.savez_compressed(b, rgb=src.rgb, alpha=src.alpha); z.writestr('nguon.npz', b.getvalue())
        if result is not None:
            b = io.BytesIO(); np.savez_compressed(b, ch=result.channels); z.writestr('kenh.npz', b.getvalue())


def load(path):
    with zipfile.ZipFile(path) as z:
        d = json.loads(z.read('project.json').decode('utf-8'))
        n = np.load(io.BytesIO(z.read('nguon.npz')))
        s = d['source']
        src = Source(s['path'], n['rgb'], n['alpha'], s['width_mm'], s['kind'], s['note'],
                     region_mm=tuple(s['region_mm']) if s.get('region_mm') else None,
                     bg_rgb=tuple(s['bg_rgb']) if s.get('bg_rgb') else None)
        result = None
        if 'result' in d and 'kenh.npz' in z.namelist():
            r = d['result']
            ch = np.load(io.BytesIO(z.read('kenh.npz')))['ch']
            result = Result(r['method'], [Ink.from_dict(i) for i in r['inks']], ch, r['width_mm'],
                            tuple(r['fabric']), r.get('stats', {}))
    d['sizes'] = [SizeSpec(**x) for x in d.get('sizes', [])]
    return src, result, d
