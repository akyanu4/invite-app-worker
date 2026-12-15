# Stops the background worker AND keeps it from starting again (disables its scheduled task).
$TaskName = "InvitationVideoWorker"
schtasks /End /TN $TaskName | Out-Null
schtasks /Change /TN $TaskName /DISABLE | Out-Null
Get-CimInstance Win32_Process -Filter "name='python.exe'" |
    Where-Object { $_.CommandLine -like '*worker.py*' } |
    ForEach-Object { Write-Host "Stopping worker (PID $($_.ProcessId))"; Stop-Process -Id $_.ProcessId -Force }
Write-Host "Worker stopped and disabled. Run start_worker_again.bat to turn it back on." -ForegroundColor Yellow
Read-Host "Press Enter to close"
