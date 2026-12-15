@echo off
cd /d "%~dp0"
call .venv\Scripts\activate
pip install -q boto3
python backup_to_r2.py --dry-run
echo.
echo If the numbers look right, press a key to start copying (it never deletes anything).
pause
python backup_to_r2.py
pause
