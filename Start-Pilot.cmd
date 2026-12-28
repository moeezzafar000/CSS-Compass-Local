@echo off
setlocal
cd /d "%~dp0"
title CSS Compass
"backend\.venv\Scripts\python.exe" -B -u launcher\start.py
if errorlevel 1 pause
