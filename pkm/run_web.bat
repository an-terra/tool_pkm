@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Chay setup.bat truoc.
  exit /b 1
)
.venv\Scripts\python.exe web_app.py
pause
