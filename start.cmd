@echo off
rem Starts the whole site in its own window. See documentation/operations.md.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo SPANDANAM is not set up yet. Follow "Set up" in documentation\operations.md first.
  pause
  exit /b 1
)
start "SPANDANAM" ".venv\Scripts\python.exe" scripts\start_site.py
