@echo off
REM Turns the background worker back on (needs Administrator).
powershell -NoProfile -Command "Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','%~dp0start_worker_again.ps1'"
