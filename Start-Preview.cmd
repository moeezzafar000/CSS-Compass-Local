@echo off
setlocal
cd /d "%~dp0"
title The Aspirant - Isolated preview
if not defined ASPIRANT_PYTHON set "ASPIRANT_PYTHON=backend\.venv\Scripts\python.exe"
"%ASPIRANT_PYTHON%" -B -u launcher\start.py --isolated
if errorlevel 1 pause
