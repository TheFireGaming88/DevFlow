# Removes DevFlow's program files, shortcuts and PATH entry. Your data stays in
# %LOCALAPPDATA%\DevFlow; delete that folder yourself if you no longer want it.
param([string]$InstallDir = (Join-Path $env:LOCALAPPDATA "Programs\DevFlow"))
$ErrorActionPreference = "Stop"
$venv = Join-Path $InstallDir "venv"
if (-not (Test-Path (Join-Path $venv "Scripts\devflow.exe"))) {
    Write-Host "DevFlow is not installed in $InstallDir"
    exit 1
}
$devflow = Join-Path $venv "Scripts\devflow.exe"
if (Get-Process -Name "devflow" -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $devflow }) {
    Write-Host "DevFlow is running. Close its window (Ctrl+C), then run this again."
    exit 1
}
foreach ($folder in @([Environment]::GetFolderPath("Programs"), [Environment]::GetFolderPath("Desktop"))) {
    if ($folder) { Remove-Item (Join-Path $folder "DevFlow.lnk") -ErrorAction SilentlyContinue }
}
$bin = Join-Path $InstallDir "bin"
$key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey("Environment", $true)
$path = [string]$key.GetValue("Path", "", "DoNotExpandEnvironmentNames")
$kept = ($path -split ";" | Where-Object { $_ -and $_ -ne $bin }) -join ";"
if ($kept -ne $path) { $key.SetValue("Path", $kept, "ExpandString") }
$key.Close()
# Only what the installer created, never the whole folder blindly.
foreach ($item in @("venv", "bin", "examples", "uninstall.ps1")) {
    $target = Join-Path $InstallDir $item
    if (Test-Path $target) { Remove-Item -Recurse -Force $target }
}
if (-not (Get-ChildItem $InstallDir -Force)) { Remove-Item $InstallDir }
Write-Host "DevFlow was removed. Your data is still in $(Join-Path $env:LOCALAPPDATA 'DevFlow')"
exit 0
