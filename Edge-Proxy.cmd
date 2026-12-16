@echo off
cd /d "%~dp0"
python edge_proxy.py
if errorlevel 1 pause
