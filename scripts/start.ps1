<#
.SYNOPSIS
    Run Alexa SNA the way it runs day to day: one process, built frontend served by FastAPI.

.PARAMETER Build
    Rebuild the frontend before starting (needed after frontend changes).

.EXAMPLE
    .\scripts\start.ps1 -Build
    Then open http://127.0.0.1:8000
#>
param([switch]$Build)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Frontend = Join-Path $Root "frontend"

if ($Build -or -not (Test-Path (Join-Path $Frontend "dist\index.html"))) {
    Write-Host "Building frontend ..." -ForegroundColor Cyan
    Push-Location $Frontend
    try {
        npm run build
        if ($LASTEXITCODE -ne 0) { throw "Frontend build failed." }
    }
    finally { Pop-Location }
}

Push-Location (Join-Path $Root "backend")
try {
    Write-Host "Alexa running at http://127.0.0.1:8000 (Ctrl+C to stop)" -ForegroundColor Green
    .\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
}
finally { Pop-Location }
