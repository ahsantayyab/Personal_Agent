<#
.SYNOPSIS
    Make Alexa start automatically when you log in to Windows and keep it running 24/7.

    Creates a Windows Scheduled Task "Alexa SNA" for YOUR user only (no admin needed):
      - starts at logon, hidden (no window)
      - runs scripts\run-forever.ps1, which restarts Alexa if it crashes
      - keeps running on battery, no time limit
    Remove it any time with .\scripts\uninstall-autostart.ps1

    Note: reminders can't fire while the laptop is asleep or shut down.
    Missed reminders are shown as soon as it wakes up.

.PARAMETER StartNow
    Start it immediately instead of asking.
#>
param([switch]$StartNow)
$ErrorActionPreference = "Stop"
$TaskName = "Alexa SNA"
$Script = Join-Path $PSScriptRoot "run-forever.ps1"
$Root = Split-Path -Parent $PSScriptRoot

if (-not (Test-Path (Join-Path $Root "backend\.venv\Scripts\python.exe"))) {
    throw "Backend not set up yet. Run .\scripts\setup.ps1 first."
}

$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$Script`"" `
    -WorkingDirectory $Root
$trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
# Safety net: every 5 minutes Windows starts the supervisor again if it ever died.
# While it runs, these starts are ignored (MultipleInstances IgnoreNew).
$watch = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) `
    -RepetitionInterval (New-TimeSpan -Minutes 5) -RepetitionDuration (New-TimeSpan -Days 3650)
$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -StartWhenAvailable -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) `
    -MultipleInstances IgnoreNew
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger @($trigger, $watch) `
    -Settings $settings -Principal $principal `
    -Description "Runs Alexa SNA (local assistant) in the background and keeps reminders working." -Force | Out-Null

Write-Host "Installed. Alexa will start automatically at every login." -ForegroundColor Green
if (-not $StartNow) { $StartNow = (Read-Host "Start it now? (y/n)") -match '^(y|yes|haan|ha)$' }
if ($StartNow) {
    Start-ScheduledTask -TaskName $TaskName
    Write-Host "Started. Open http://127.0.0.1:8000 in a few seconds." -ForegroundColor Green
}
