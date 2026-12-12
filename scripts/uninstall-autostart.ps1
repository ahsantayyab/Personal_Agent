<#
.SYNOPSIS
    Remove Alexa's auto-start task and stop the background copy. Your data is not touched.
#>
$ErrorActionPreference = "Stop"
$TaskName = "Alexa SNA"
$task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if (-not $task) {
    Write-Host "Auto-start is not installed." -ForegroundColor Yellow
    return
}
Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false

# Stopping the task leaves the server (a child process) running; stop it too.
$listener = Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if ($listener) {
    Write-Host "Alexa is still running in the background (PID $($listener.OwningProcess))."
    $answer = Read-Host "Stop it now? (y/n)"
    if ($answer -match '^(y|yes|haan|ha)$') { & taskkill.exe /T /F /PID $listener.OwningProcess | Out-Null }
}
Write-Host "Auto-start removed." -ForegroundColor Green
