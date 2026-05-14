@echo off
REM ====== Script cai dat moi truong va phu thuoc tren Windows ======
setlocal EnableDelayedExpansion

cd /d "%~dp0"

echo.
echo === Cloudflare Email Tool - Setup ===
echo.

REM --- B1: Tim Python — uu tien 3.12 LTS (3.14/3.15 beta thuong khong co wheel cffi) ---
echo [1/4] Dang tim Python tren may...
set "PYEXE="

py -3.12 --version >nul 2>&1
if not errorlevel 1 (
    set "PYEXE=py -3.12"
    echo     Tim thay: Python 3.12 qua py -3.12 ^(khuyen nghi^)
    goto :found_python
)

py -3 --version >nul 2>&1
if not errorlevel 1 (
    set "PYEXE=py -3"
    echo     Tim thay qua: py -3 ^(neu loi cffi, cai Python 3.12 va chay lai setup.bat^)
    goto :found_python
)

REM Thu lenh "python" - phai chay duoc THUC SU
python --version >nul 2>&1
if not errorlevel 1 (
    REM Kiem tra co phai stub Microsoft Store khong
    for /f "delims=" %%i in ('python -c "import sys; print(sys.executable)" 2^>nul') do set "PYPATH=%%i"
    echo !PYPATH! | findstr /i "WindowsApps" >nul
    if errorlevel 1 (
        set "PYEXE=python"
        echo     Tim thay qua: python  ^(!PYPATH!^)
        goto :found_python
    ) else (
        echo     [CANH BAO] python.exe la stub Microsoft Store, khong dung duoc.
    )
)

REM Khong tim thay Python thuc su
echo.
echo [LOI] KHONG TIM THAY PYTHON tren may.
echo.
echo Hay cai Python truoc bang 1 trong 2 cach:
echo.
echo   CACH 1 - winget ^(nhanh nhat^):
echo     winget install Python.Python.3.12 --silent
echo     ^(sau khi cai xong, DONG cua so PowerShell roi MO LAI^)
echo.
echo   CACH 2 - Tai installer:
echo     https://www.python.org/downloads/windows/
echo     -^> Chay file .exe -^> TICK "Add python.exe to PATH" -^> Install Now
echo.
echo Sau khi cai xong, chay lai setup.bat
echo.
pause
exit /b 1

:found_python
echo.
echo [2/4] Tao virtual environment (.venv)...
if exist .venv (
    echo     .venv da ton tai, bo qua.
) else (
    %PYEXE% -m venv .venv
    if errorlevel 1 (
        echo.
        echo [LOI] Khong tao duoc virtual environment.
        echo     Co the thieu module venv. Thu cai lai Python tu python.org
        echo     va dam bao TICK option "tcl/tk and IDLE" + "pip" khi cai dat.
        echo.
        pause
        exit /b 1
    )
    echo     OK
)

echo.
echo [3/4] Cai dat dependencies tu requirements.txt...
call .venv\Scripts\activate.bat
if errorlevel 1 (
    echo [LOI] Khong activate duoc virtual environment.
    pause
    exit /b 1
)

python -m pip install --upgrade pip setuptools wheel
if errorlevel 1 (
    echo [CANH BAO] Khong nang cap duoc pip/setuptools/wheel.
)

echo     Thu cai cffi ban wheel ^(tranh phai bien dich C^)...
python -m pip install "cffi>=1.15" --only-binary :all: 2>nul
if errorlevel 1 (
    echo     Khong co wheel cffi cho phien ban Python nay, thu cai binh thuong...
    python -m pip install "cffi>=1.15"
)

pip install -r requirements.txt
if errorlevel 1 (
    echo.
    echo [LOI] Cai dat dependencies that bai.
    echo.
    echo Neu loi lien quan "cffi" / "build wheel" / "Microsoft Visual C++":
    echo   1) Dung Python 3.12 tu https://www.python.org/downloads/windows/ ^(uninstall Python 3.13/3.14 neu can^)
    echo   2) Cai "Build Tools for Visual Studio" ^>^> Workload "Desktop development with C++"
    echo      https://visualstudio.microsoft.com/visual-cpp-build-tools/
    echo   3) Trong .venv da mo, chay tay:
    echo        python -m pip install --upgrade pip setuptools wheel
    echo        python -m pip install cffi
    echo        pip install -r requirements.txt
    echo.
    echo     Kiem tra ket noi mang. Neu o sau proxy:
    echo         set HTTPS_PROXY=http://your.proxy:port
    echo.
    pause
    exit /b 1
)

echo.
echo [4/4] Kiem tra file .env...
if exist .env (
    echo     .env da ton tai, giu nguyen.
) else (
    copy .env.example .env >nul
    echo     Da tao .env tu .env.example.
    echo     ^>^>^> Hay mo .env va dien:
    echo         CLOUDFLARE_API_TOKEN, CLOUDFLARE_ZONE_ID, DOMAIN, DEFAULT_DESTINATION_EMAIL
)

echo.
echo ===================================
echo   CAI DAT HOAN TAT!
echo ===================================
echo.
echo Buoc tiep theo:
echo     1. notepad .env       ^(dien cau hinh^)
echo     2. run.bat status     ^(kiem tra ket noi^)
echo     3. run.bat random 5   ^(tao 5 email thu^)
echo.
pause
