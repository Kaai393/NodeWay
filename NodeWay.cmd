@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo First install: run py -3.12 install.py in this folder.
  echo See README.md for requirements and other Python versions.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" nw.py %*
if errorlevel 1 pause
