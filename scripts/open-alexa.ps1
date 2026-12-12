<#
.SYNOPSIS
    Open Alexa as a desktop app: its own Microsoft Edge window (no tabs, no address bar).

    Uses a separate Edge profile in data\edge-profile so that:
      - the microphone permission is remembered for Alexa only,
      - Alexa can speak without a click first (autoplay allowed for this window only),
      - listening keeps running when the window is in the background.
#>
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$EdgeProfile = Join-Path $Root "data\edge-profile"
$Url = "http://127.0.0.1:8000/#/chat"

# Only one launcher at a time (clicking the shortcut several times must not open several windows).
$mutex = New-Object System.Threading.Mutex($false, "Local\AlexaSNA-open")
if (-not $mutex.WaitOne(0)) { exit 0 }

function Get-AlexaWindow {
    Get-CimInstance Win32_Process -Filter "Name='msedge.exe'" |
        Where-Object { $_.CommandLine -like "*$EdgeProfile*" -and $_.CommandLine -like "*--app=*" } |
        ForEach-Object { Get-Process -Id $_.ProcessId -ErrorAction SilentlyContinue } |
        Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
}

$edge = @(
    (Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe" -ErrorAction SilentlyContinue).'(default)',
    "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
    "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe"
) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $edge) { throw "Microsoft Edge was not found." }

# Wait (up to 60 s) for the Alexa server, e.g. right after login.
for ($i = 0; $i -lt 30; $i++) {
    try { Invoke-WebRequest "http://127.0.0.1:8000/api/health" -UseBasicParsing -TimeoutSec 2 | Out-Null; break }
    catch { Start-Sleep -Seconds 2 }
}

# Already open: bring it to the front instead of opening a second window.
$open = Get-AlexaWindow
if ($open) {
    (New-Object -ComObject WScript.Shell).AppActivate($open.Id) | Out-Null
    exit 0
}

New-Item -ItemType Directory -Force $EdgeProfile | Out-Null
Start-Process $edge -ArgumentList @(
    "--app=$Url",
    "--user-data-dir=`"$EdgeProfile`"",
    "--no-first-run",
    "--no-default-browser-check",
    "--autoplay-policy=no-user-gesture-required",
    "--disable-background-timer-throttling",
    "--disable-renderer-backgrounding",
    "--disable-backgrounding-occluded-windows",
    "--window-size=460,820"
)
