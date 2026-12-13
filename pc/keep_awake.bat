@echo off
rem Run once on the worker PC. The PC then never sleeps or hibernates while plugged in; the screen may still turn off.
powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0
powercfg /change monitor-timeout-ac 15
echo Done. This PC will stay awake while plugged in.
echo Also check Settings ^> Windows Update ^> Active hours, so restarts do not happen in the daytime.
pause
