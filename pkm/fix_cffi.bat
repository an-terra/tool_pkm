@echo off
REM Chay khi pip bao loi build cffi / wheel
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Chay setup.bat truoc de tao .venv
  pause
  exit /b 1
)
call .venv\Scripts\activate.bat
echo === Cap nhat pip / setuptools / wheel ===
python -m pip install --upgrade pip setuptools wheel
echo.
echo === Cai cffi (uu tien ban wheel) ===
python -m pip install "cffi>=1.15" --only-binary :all:
if errorlevel 1 python -m pip install "cffi>=1.15"
echo.
echo === Cai lai dependencies ===
pip install -r requirements.txt
echo.
pause
