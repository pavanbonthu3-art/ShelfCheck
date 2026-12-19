@echo off
setlocal
cd /d "%~dp0.."
if not exist "FULL_CODE\reports\inventory.json" (
 echo Preparing the dashboard from your project data...
 set "PY=python"
 if exist ".venv312\Scripts\python.exe" set "PY=.venv312\Scripts\python.exe"
 if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
 call :build
 if errorlevel 1 goto failed
)
where py >nul 2>&1
if errorlevel 1 (
 python FULL_CODE\server.py --open
) else (
 py FULL_CODE\server.py --open
)
if errorlevel 1 goto failed
exit /b
:build
"%PY%" FULL_CODE\dashboard.py
exit /b %errorlevel%
:failed
echo See README.md for setup. If port 8767 is busy, stop the other ShelfCheck 4 window.
pause
