@echo off
cd /d "%~dp0.."
python -m src.cli download --all
pause
