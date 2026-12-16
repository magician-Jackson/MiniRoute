@echo off
cd /d "%~dp0"
python -X utf8 panel.py
if errorlevel 1 pause
