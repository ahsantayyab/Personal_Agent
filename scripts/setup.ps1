<#
.SYNOPSIS
    One-time (and safe to re-run) development setup for Alexa SNA.

.DESCRIPTION
    - Checks Python and Node.js are installed
    - Creates backend\.venv and installs backend dependencies
    - Installs frontend npm packages
    - Creates .env from .env.example if it does not exist (never overwrites)

    Uses `python -m pip` because Windows Smart App Control may block pip.exe.

.EXAMPLE
    .\scripts\setup.ps1
#>
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

function Invoke-Checked {
    param([string]$Description, [scriptblock]$Command)
    Write-Host "==> $Description" -ForegroundColor Cyan
    & $Command
    if ($LASTEXITCODE -ne 0) { throw "Failed: $Description (exit code $LASTEXITCODE)" }
}

foreach ($tool in "python", "node", "npm") {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        throw "$tool was not found on PATH. See README.md > Prerequisites."
    }
}
Write-Host "Python: $(python --version)   Node: $(node --version)"

# --- Backend ---
Push-Location (Join-Path $Root "backend")
try {
    if (-not (Test-Path ".venv")) {
        Invoke-Checked "Creating Python virtual environment" { python -m venv .venv }
    }
    $py = ".\.venv\Scripts\python.exe"
    Invoke-Checked "Upgrading pip" { & $py -m pip install --disable-pip-version-check -q --upgrade pip }
    Invoke-Checked "Installing backend dependencies" { & $py -m pip install --disable-pip-version-check -q -e ".[dev]" }
}
finally { Pop-Location }

# --- Frontend ---
Push-Location (Join-Path $Root "frontend")
try {
    Invoke-Checked "Installing frontend dependencies" { npm install --no-fund --no-audit }
}
finally { Pop-Location }

# --- Configuration ---
$envFile = Join-Path $Root ".env"
if (-not (Test-Path $envFile)) {
    Copy-Item (Join-Path $Root ".env.example") $envFile
    Write-Host "Created .env from .env.example - review it before going further." -ForegroundColor Yellow
}
else {
    Write-Host ".env already exists - left unchanged."
}

Write-Host "`nSetup complete. Start developing with: .\scripts\dev.ps1" -ForegroundColor Green
