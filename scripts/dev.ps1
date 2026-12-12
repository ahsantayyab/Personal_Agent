<#
.SYNOPSIS
    Run Alexa SNA in development mode.

.DESCRIPTION
    Opens the FastAPI backend (auto-reload, port 8000) in a separate PowerShell window,
    then runs the Vite dev server (port 5173) in this window.
    Open http://localhost:5173 in your browser. Press Ctrl+C here to stop the frontend;
    close the other window (or Ctrl+C in it) to stop the backend.

.EXAMPLE
    .\scripts\dev.ps1
#>
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"

if (-not (Test-Path (Join-Path $Backend ".venv\Scripts\python.exe"))) {
    throw "Backend environment missing. Run .\scripts\setup.ps1 first."
}
if (-not (Test-Path (Join-Path $Frontend "node_modules"))) {
    throw "Frontend packages missing. Run .\scripts\setup.ps1 first."
}

# --reload-dir keeps the file watcher away from .venv (thousands of files).
$backendCommand = '.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --reload ' +
    '--reload-dir app --reload-dir migrations --host 127.0.0.1 --port 8000'

Write-Host "Starting backend in a new window (http://127.0.0.1:8000) ..." -ForegroundColor Cyan
Start-Process powershell -WorkingDirectory $Backend -ArgumentList @(
    "-NoExit", "-NoProfile", "-Command",
    "`$Host.UI.RawUI.WindowTitle = 'Alexa backend'; $backendCommand"
)

Write-Host "Starting frontend (http://localhost:5173) ..." -ForegroundColor Cyan
Push-Location $Frontend
try { npm run dev }
finally { Pop-Location }
