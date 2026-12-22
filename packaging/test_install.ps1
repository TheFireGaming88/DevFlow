# Installs the release ZIP as a user would, starts it, updates it and removes it.
# For CI and throwaway machines: it changes the current user's PATH and shortcuts.
param([Parameter(Mandatory = $true)][string]$Zip)
$ErrorActionPreference = "Stop"
function Assert([bool]$condition, [string]$what) {
    if (-not $condition) { Write-Host "FAILED: $what" -ForegroundColor Red; exit 1 }
    Write-Host "ok: $what"
}
# A folder and a data folder with a space, as in C:\Users\Mario Rossi.
$work = Join-Path ([IO.Path]::GetTempPath()) "devflow release test"
if (Test-Path $work) { Remove-Item -Recurse -Force $work }
New-Item -ItemType Directory $work | Out-Null
Expand-Archive -Path $Zip -DestinationPath $work
$folder = (Get-ChildItem $work -Directory | Select-Object -First 1).FullName
$env:LOCALAPPDATA = Join-Path $work "Local App Data"
New-Item -ItemType Directory $env:LOCALAPPDATA | Out-Null
$env:DEVFLOW_NO_PAUSE = "1"
$pathBefore = [Environment]::GetEnvironmentVariable("Path", "User")
$app = Join-Path $env:LOCALAPPDATA "Programs\DevFlow"
$command = Join-Path $app "bin\devflow.cmd"
$desktop = Join-Path ([Environment]::GetFolderPath("Desktop")) "DevFlow.lnk"

& (Join-Path $folder "Install DevFlow.cmd")
Assert ($LASTEXITCODE -eq 0) "the installer finishes"
Assert (Test-Path $command) "the devflow command exists"
Assert (Test-Path $desktop) "the desktop shortcut exists"
$added = [Environment]::GetEnvironmentVariable("Path", "User") -split ";"
Assert ($added -contains (Join-Path $app "bin")) "the command is on the user's PATH"
Assert ((& $command --version) -match "^devflow \d") "devflow --version answers"
Assert (Test-Path (Join-Path $env:LOCALAPPDATA "DevFlow\devflow.db")) "the data folder is ready"

$game = Join-Path $work "My game"
New-Item -ItemType Directory $game | Out-Null
& $command project add game --path $game
Assert ($LASTEXITCODE -eq 0) "a project in a folder with a space is added"
& $command connect roblox-studio --project game
Assert ($LASTEXITCODE -eq 1) "Roblox Studio is configured and reported as not connected"
$entry = (Get-Content (Join-Path $game ".mcp.json") -Raw | ConvertFrom-Json).mcpServers.Roblox_Studio
Assert ($entry.command -eq "cmd.exe") "the documented Studio entry is in .mcp.json"

# What the shortcut starts.
$link = (New-Object -ComObject WScript.Shell).CreateShortcut($desktop)
$server = Start-Process -FilePath $link.TargetPath -ArgumentList "serve --port 8799" -PassThru -WindowStyle Hidden
$page = $null
foreach ($attempt in 1..60) {
    try { $page = Invoke-WebRequest "http://127.0.0.1:8799/" -UseBasicParsing; break } catch { Start-Sleep -Milliseconds 500 }
}
Assert ($page -and $page.Content -match "DevFlow") "the web chat answers"
$checks = Invoke-RestMethod "http://127.0.0.1:8799/api/doctor"
Assert (@($checks | Where-Object { $_.name -eq "data" -and $_.level -eq "ok" }).Count -eq 1) "the setup check runs in the web chat"

& (Join-Path $folder "Install DevFlow.cmd")
Assert ($LASTEXITCODE -ne 0) "an update refuses while DevFlow runs"
taskkill /PID $server.Id /T /F | Out-Null
Start-Sleep -Seconds 2
& (Join-Path $folder "Install DevFlow.cmd")
Assert ($LASTEXITCODE -eq 0) "the same installer updates an installation"
Assert (((& $command project list) -join " ") -match "game") "an update keeps the data"

powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $app "uninstall.ps1")
Assert ($LASTEXITCODE -eq 0) "the uninstaller finishes"
Assert (-not (Test-Path (Join-Path $app "venv"))) "program files are removed"
Assert (-not (Test-Path $desktop)) "the shortcut is removed"
# The installer drops a ";" at the end of PATH, which means nothing.
$pathAfter = [Environment]::GetEnvironmentVariable("Path", "User")
Write-Host "PATH before: $pathBefore`nPATH after:  $pathAfter"
Assert ("$pathAfter".TrimEnd(";") -eq "$pathBefore".TrimEnd(";")) "PATH is as it was"
Assert (Test-Path (Join-Path $env:LOCALAPPDATA "DevFlow\devflow.db")) "the data is kept"
exit 0
