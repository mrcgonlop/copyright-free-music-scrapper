@echo off
cd /d "%~dp0.."
echo Opening web UI at http://127.0.0.1:8000
start http://127.0.0.1:8000
python -m src.cli serve
