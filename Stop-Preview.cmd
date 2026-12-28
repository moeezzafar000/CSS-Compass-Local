@echo off
cd /d "%~dp0"
if exist runtime\qa\active echo stop>runtime\qa\stop.request
