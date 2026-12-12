<#
.SYNOPSIS
    Add AURA to the Desktop and Start menu, and (optionally) open it at every login.

    Creates shortcuts named "AURA" that run scripts\open-aura.ps1 (hidden).
    Remove them with .\scripts\uninstall-desktop-app.ps1

.PARAMETER NoStartup
    Don't open the AURA window automatically at login.
#>
param([switch]$NoStartup)
$ErrorActionPreference = "Stop"
$Script = Join-Path $PSScriptRoot "open-aura.ps1"
$shell = New-Object -ComObject WScript.Shell

$places = @(
    [Environment]::GetFolderPath("Desktop"),
    (Join-Path ([Environment]::GetFolderPath("Programs")) "")
)
if (-not $NoStartup) { $places += [Environment]::GetFolderPath("Startup") }

foreach ($folder in $places) {
    $link = $shell.CreateShortcut((Join-Path $folder "AURA.lnk"))
    $link.TargetPath = "powershell.exe"
    $link.Arguments = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$Script`""
    $link.WorkingDirectory = Split-Path -Parent $PSScriptRoot
    $link.IconLocation = "$env:SystemRoot\System32\SHELL32.dll,138"
    $link.Description = "AURA - your personal assistant"
    $link.WindowStyle = 7  # minimized: no console flash
    $link.Save()
    Write-Host "Created $(Join-Path $folder 'AURA.lnk')"
}
Write-Host "Done. Open AURA from the Desktop or Start menu." -ForegroundColor Green
