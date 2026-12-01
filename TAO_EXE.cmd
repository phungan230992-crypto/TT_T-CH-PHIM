@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Chay CAI_DAT.cmd truoc.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pip install "pyinstaller>=6,<7" || exit /b 1
".venv\Scripts\python.exe" -m PyInstaller --onefile --clean --name TT_Khung_Bang --add-data "index.html;." --add-data "quy_trinh.md;." --add-data "Bai_hoc_mau.md;." app.py || exit /b 1
echo EXE o dist\TT_Khung_Bang.exe. Dat ANTHROPIC_API_KEY tren may chu neu goi Claude.
pause
