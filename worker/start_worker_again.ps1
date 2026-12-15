# Turns the background worker back on (enables its scheduled task and starts it).
$TaskName = "InvitationVideoWorker"
schtasks /Change /TN $TaskName /ENABLE | Out-Null
schtasks /Run /TN $TaskName | Out-Null
Write-Host "Worker started. In about 30 seconds logs\worker.log should show activity." -ForegroundColor Green
Read-Host "Press Enter to close"
