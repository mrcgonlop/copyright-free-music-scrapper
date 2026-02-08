@echo off
cd /d "%~dp0.."
set /p GENRE="Enter genre to download (e.g. Jazz, Rock, Soundtrack): "
python -m src.cli download --genre "%GENRE%"
pause
