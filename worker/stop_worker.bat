@echo off
REM Stops the background worker and disables it (needs Administrator).
powershell -NoProfile -Command "Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','%~dp0stop_worker.ps1'"
