@echo off
cd /d "%~dp0.."
python -m src.cli scrape --source jamendo
pause
