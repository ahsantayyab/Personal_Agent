<#
.SYNOPSIS
    Add Alexa to the Desktop and Start menu, and (optionally) open it at every login.

    Creates shortcuts named "Alexa" that run scripts\open-alexa.ps1 (hidden).
    Remove them with .\scripts\uninstall-desktop-app.ps1

.PARAMETER NoStartup
    Don't open the Alexa window automatically at login.
#>
param([switch]$NoStartup)
$ErrorActionPreference = "Stop"
$Script = Join-Path $PSScriptRoot "open-alexa.ps1"
$shell = New-Object -ComObject WScript.Shell

$places = @(
    [Environment]::GetFolderPath("Desktop"),
    (Join-Path ([Environment]::GetFolderPath("Programs")) "")
)
if (-not $NoStartup) { $places += [Environment]::GetFolderPath("Startup") }

foreach ($folder in $places) {
    $link = $shell.CreateShortcut((Join-Path $folder "Alexa.lnk"))
    $link.TargetPath = "powershell.exe"
    $link.Arguments = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$Script`""
    $link.WorkingDirectory = Split-Path -Parent $PSScriptRoot
    $link.IconLocation = "$env:SystemRoot\System32\SHELL32.dll,138"
    $link.Description = "Alexa - your personal assistant"
    $link.WindowStyle = 7  # minimized: no console flash
    $link.Save()
    Write-Host "Created $(Join-Path $folder 'Alexa.lnk')"
}
Write-Host "Done. Open Alexa from the Desktop or Start menu." -ForegroundColor Green
