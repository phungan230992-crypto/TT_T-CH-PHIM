@echo off
chcp 65001 >nul
setlocal
REM ================================================================
REM  TT Khung Bang - build mot tep EXE Windows x64 bang mot lenh:
REM      build.bat
REM  Can: Python 3.11-3.13 ban 64-bit (python.org), co mang Internet.
REM  Ban EXE cu duoc giu lai trong dist\ban_cu\ de quay lai khi can.
REM ================================================================
cd /d "%~dp0"

where py >nul 2>nul && (set "PY=py -3") || (set "PY=python")
%PY% -c "import struct,sys; assert struct.calcsize('P')==8, 'Can Python 64-bit'; print('Python', sys.version)" || goto :loi

if not exist .venv (
    echo [1/4] Tao moi truong .venv ...
    %PY% -m venv .venv || goto :loi
)
call .venv\Scripts\activate.bat || goto :loi

echo [2/4] Cai thu vien ...
python -m pip install --upgrade pip >nul
python -m pip install -r requirements.txt || goto :loi

echo [3/4] Giu ban EXE cu ...
if exist dist\TT_Khung_Bang.exe (
    if not exist dist\ban_cu mkdir dist\ban_cu
    for /f %%t in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set "TS=%%t"
    move /y dist\TT_Khung_Bang.exe "dist\ban_cu\TT_Khung_Bang_%TS%.exe" >nul
    echo     Da chuyen ban cu vao dist\ban_cu\TT_Khung_Bang_%TS%.exe
)

echo [4/4] Dong goi EXE ...
pyinstaller --noconfirm --clean tt_khung_bang.spec || goto :loi

echo.
echo XONG: %CD%\dist\TT_Khung_Bang.exe
if exist mau\GAC026619__TAI_LIEU.pdf (
    echo Tu kiem tach phim voi PDF mau trong thu muc mau\ ...
    dist\TT_Khung_Bang.exe --tu-kiem mau kiem_thu_xuat
    type kiem_thu_xuat\tu_kiem.txt
)
exit /b 0

:loi
echo.
echo *** BUILD LOI - xem thong bao phia tren ***
exit /b 1
