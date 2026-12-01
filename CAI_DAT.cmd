@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo Cai Python 3.12 64-bit tu python.org, sau do chay lai CAI_DAT.cmd.
  pause
  exit /b 1
)
py -3.12 -m venv ".venv"
if errorlevel 1 goto error
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto error
echo Cai dat xong. Chay KHOI_DONG.cmd.
pause
exit /b 0
:error
echo Cai dat chua xong. Kiem tra Python 3.12, ket noi va dong loi ben tren.
pause
exit /b 1
