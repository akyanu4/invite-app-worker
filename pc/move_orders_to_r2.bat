@echo off
cd /d "%~dp0"
call .venv\Scripts\activate
python move_orders_to_r2.py --today
pause
