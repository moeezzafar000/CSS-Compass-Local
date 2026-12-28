@echo off
cd /d "%~dp0"
if exist "backend\storage\pilot-accounts.txt" (
  start "" notepad.exe "backend\storage\pilot-accounts.txt"
) else (
  echo Please run Start-Pilot first.
  pause
)
