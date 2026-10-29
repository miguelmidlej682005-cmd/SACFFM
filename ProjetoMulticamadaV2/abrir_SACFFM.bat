@echo off
cd /d "%~dp0"
python analisador.py
if errorlevel 1 pause
