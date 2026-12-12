<#
.SYNOPSIS
    Remove the AURA Desktop / Start menu / Startup shortcuts. Your data is not touched.
#>
$folders = @(
    [Environment]::GetFolderPath("Desktop"),
    [Environment]::GetFolderPath("Programs"),
    [Environment]::GetFolderPath("Startup")
)
foreach ($folder in $folders) {
    $path = Join-Path $folder "AURA.lnk"
    if (Test-Path $path) { Remove-Item $path; Write-Host "Removed $path" }
}
