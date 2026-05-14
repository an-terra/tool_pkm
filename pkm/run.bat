@echo off
REM ====== Wrapper de chay tool ======
setlocal
cd /d "%~dp0"

if not exist .venv\Scripts\python.exe (
    echo [LOI] Chua co virtual environment. Hay chay setup.bat truoc.
    exit /b 1
)

.venv\Scripts\python.exe main.py %*
