# -*- mode: python ; coding: utf-8 -*-
# Đóng gói một tệp EXE Windows x64:  pyinstaller --noconfirm tt_khung_bang.spec
from PyInstaller.utils.hooks import collect_data_files

datas = [("ttkhungbang/kienthuc", "ttkhungbang/kienthuc"), ("ttkhungbang/fonts", "fonts")]
datas += collect_data_files("anthropic")

a = Analysis(
    ["run_tt_khung_bang.py"],
    pathex=["."],
    datas=datas,
    hiddenimports=["pymupdf", "anthropic"],
    excludes=["tkinter", "matplotlib", "scipy", "pandas", "PySide6.QtWebEngineCore", "PySide6.QtQml",
              "PySide6.QtQuick", "PySide6.Qt3DCore", "PySide6.QtMultimedia"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name="TT_Khung_Bang",
    debug=False, strip=False, upx=False, console=False,
    runtime_tmpdir=None,
)
