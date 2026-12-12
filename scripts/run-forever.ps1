<#
.SYNOPSIS
    Keep Alexa running: start the server and restart it if it ever stops.
    Used by the auto-start task (install-autostart.ps1). You can also run it by hand.

    Output goes to data\logs\alexa.log (rotated at 5 MB). Secrets are redacted by Alexa's logger.
#>
$ErrorActionPreference = "Stop"
# A Ctrl+C sent to the hidden console (it also reaches uvicorn) must not kill the supervisor itself.
try { [Console]::TreatControlCAsInput = $true } catch { }
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root "backend"
$Python = Join-Path $Backend ".venv\Scripts\python.exe"
$LogDir = Join-Path $Root "data\logs"
$Log = Join-Path $LogDir "alexa.log"
New-Item -ItemType Directory -Force $LogDir | Out-Null

function Write-Log([string]$Message) {
    $line = "{0:yyyy-MM-dd HH:mm:ss} [supervisor] {1}" -f (Get-Date), $Message
    Add-Content -Path $Log -Value $line -Encoding utf8
}

# Build the frontend once if it was never built.
if (-not (Test-Path (Join-Path $Root "frontend\dist\index.html"))) {
    Write-Log "frontend\dist missing - building"
    Push-Location (Join-Path $Root "frontend")
    try { npm run build *>> $Log } finally { Pop-Location }
}

$delay = 5
while ($true) {
    # Another copy already running (e.g. you started it by hand)? Wait instead of fighting for the port.
    $busy = Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
    if ($busy) { Start-Sleep -Seconds 30; continue }

    if ((Test-Path $Log) -and (Get-Item $Log).Length -gt 5MB) {
        Move-Item $Log "$Log.old" -Force
    }

    Write-Log "starting Alexa"
    $code = "?"
    $started = Get-Date
    Push-Location $Backend
    try {
        # Let cmd.exe do the redirect: in Windows PowerShell 5.1 a native program's stderr
        # (uvicorn logs there) would otherwise become a terminating error.
        # Start-Process gives it its own hidden console: a Ctrl+C that ends the server (or a
        # crash) can then never reach and kill this supervisor.
        $server = Start-Process -FilePath "cmd.exe" -WorkingDirectory $Backend -WindowStyle Hidden -PassThru -Wait `
            -ArgumentList "/d /c `"`"$Python`" -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 >> `"$Log`" 2>&1`""
        $code = $server.ExitCode
    } catch {
        Write-Log "launch error: $($_.Exception.Message)"
    } finally { Pop-Location }
    Write-Log "Alexa stopped (exit code $code) - restarting in $delay s"

    # Back off if it keeps crashing right away; reset after a healthy run.
    if (((Get-Date) - $started).TotalMinutes -gt 5) { $delay = 5 } else { $delay = [Math]::Min($delay * 2, 300) }
    Start-Sleep -Seconds $delay
}
