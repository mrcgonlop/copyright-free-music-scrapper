@echo off
cd /d "%~dp0.."
echo Installing dependencies...
pip install -e .
pause
