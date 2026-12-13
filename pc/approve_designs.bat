@echo off
cd /d "%~dp0"
call .venv\Scripts\activate
python frame_regression.py approve
pause
