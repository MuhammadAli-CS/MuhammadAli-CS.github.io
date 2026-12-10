@echo off
cd /d "%~dp0"
python autofill.py jobs.csv %*
pause
