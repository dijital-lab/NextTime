@echo off
title NextTime
rem Double-click to start. Uses the bundled python\ if present, otherwise a local venv.
cd /d "%~dp0"
if exist python\python.exe (
  python\python.exe nexttime_cdp.py %*
  goto done
)
if not exist .venv\Scripts\python.exe (
  python -m venv .venv || (echo Python 3 not found - install it from python.org & pause & exit /b 1)
)
.venv\Scripts\python.exe -m pip install -q --disable-pip-version-check -r requirements.txt
.venv\Scripts\python.exe nexttime_cdp.py %*
:done
if errorlevel 1 pause
