<#
.SYNOPSIS
    Restart the Alexa server (e.g. after editing .env). The auto-start supervisor brings it
    back within a few seconds. Without auto-start, run .\scripts\start.ps1 instead.
#>
$listener = Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if (-not $listener) { Write-Host "Alexa is not running." -ForegroundColor Yellow; return }
& taskkill.exe /F /PID $listener.OwningProcess | Out-Null
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 2
    try {
        $status = Invoke-RestMethod "http://127.0.0.1:8000/api/ai/status" -TimeoutSec 5
        Write-Host "Alexa is back. Brain: $($status.provider) / $($status.model)" -ForegroundColor Green
        if ($status.error) { Write-Host $status.error -ForegroundColor Yellow }
        return
    } catch {}
}
Write-Host "Alexa did not come back. Check data\logs\alexa.log" -ForegroundColor Red
