@echo off
setlocal
cd /d "%~dp0"
"backend\.venv\Scripts\python.exe" -B launcher\check.py
set "rc=%errorlevel%"
if /i not "%~1"=="--quiet" pause
exit /b %rc%
