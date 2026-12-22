# Installs or updates DevFlow for the current Windows user. No administrator rights needed.
#
# What it does: a private Python environment in %LOCALAPPDATA%\Programs\DevFlow, the
# `devflow` command on your user PATH, and Start menu and desktop shortcuts. Your data
# (%LOCALAPPDATA%\DevFlow) is kept by updates and by uninstall.ps1.
param(
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA "Programs\DevFlow"),
    [switch]$NoShortcuts,
    [switch]$NoPath,
    [switch]$Quiet
)
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path

function Stop-Install([string]$message) {
    Write-Host ""
    Write-Host $message -ForegroundColor Red
    exit 1
}

function Invoke-Checked([string]$what, [string]$exe, [string[]]$arguments) {
    # Programs that write progress to stderr must not stop the script.
    $ErrorActionPreference = "Continue"
    & $exe @arguments
    $code = $LASTEXITCODE
    $ErrorActionPreference = "Stop"
    if ($code -ne 0) { Stop-Install "$what failed (exit code $code)." }
}

function Find-Python {
    $test = "import sys, venv; print(sys.executable if sys.version_info >= (3, 11) and sys.maxsize > 2**32 else '')"
    $candidates = @(
        @("py", "-3"), @("python"), @("python3"),
        @((Join-Path $env:LOCALAPPDATA "Programs\Python\Python313\python.exe"))
    )
    foreach ($candidate in $candidates) {
        $exe = $candidate[0]
        if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
        $extra = @($candidate | Select-Object -Skip 1)
        $ErrorActionPreference = "Continue"
        try { $found = & $exe @extra -c $test 2>$null } catch { $found = $null }
        $ErrorActionPreference = "Stop"
        if ($found) { return ([string](@($found)[-1])).Trim() }
    }
    return $null
}

$wheel = Get-ChildItem -Path $here -Filter "devflow-*.whl" | Select-Object -First 1
if (-not $wheel) {
    Stop-Install "The devflow-*.whl file is not next to this script. Extract the whole ZIP first, then run it again."
}

Write-Host "Installing DevFlow from $($wheel.Name)"
$python = Find-Python
if (-not $python -and -not $Quiet -and (Get-Command winget -ErrorAction SilentlyContinue)) {
    $answer = Read-Host "Python 3.11 or newer was not found. Install Python 3.13 now with winget? [y/N]"
    if ($answer -match "^[yYsS]") {
        $ErrorActionPreference = "Continue"
        & winget install --id Python.Python.3.13 --exact --scope user
        $ErrorActionPreference = "Stop"
        $python = Find-Python
    }
}
if (-not $python) {
    Stop-Install "DevFlow needs 64-bit Python 3.11 or newer. Install it from https://www.python.org/downloads/ and run this again."
}
Write-Host "Python: $python"

$venv = Join-Path $InstallDir "venv"
$venvPython = Join-Path $venv "Scripts\python.exe"
$devflow = Join-Path $venv "Scripts\devflow.exe"
$running = Get-Process -Name "devflow" -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $devflow }
if ($running) { Stop-Install "DevFlow is running. Close its window (Ctrl+C), then run this again." }

New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
Invoke-Checked "Creating the Python environment" $python @("-m", "venv", "--upgrade-deps", $venv)
Invoke-Checked "Installing DevFlow" $venvPython @(
    "-m", "pip", "install", "--disable-pip-version-check", "--quiet",
    "--upgrade", "--force-reinstall", "$($wheel.FullName)[web,keyring]"
)

$bin = Join-Path $InstallDir "bin"
New-Item -ItemType Directory -Force -Path $bin | Out-Null
Set-Content -Path (Join-Path $bin "devflow.cmd") -Encoding ASCII -Value "@`"%~dp0..\venv\Scripts\devflow.exe`" %*"
Copy-Item -Force (Join-Path $here "uninstall.ps1") $InstallDir
if (Test-Path (Join-Path $here "examples")) {
    Copy-Item -Recurse -Force (Join-Path $here "examples") $InstallDir
}

if (-not $NoPath) {
    # Read and written unexpanded, so entries such as %USERPROFILE%\bin stay as they are.
    $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey("Environment", $true)
    $path = [string]$key.GetValue("Path", "", "DoNotExpandEnvironmentNames")
    if (($path -split ";") -notcontains $bin) {
        $joined = (@($path.TrimEnd(";"), $bin) | Where-Object { $_ }) -join ";"
        $key.SetValue("Path", $joined, "ExpandString")
        # Setting any variable through .NET tells open programs that PATH changed.
        [Environment]::SetEnvironmentVariable("DEVFLOW_INSTALL_NOTICE", $null, "User")
        Write-Host "Added to your PATH: $bin (new terminals find 'devflow')"
    }
    $key.Close()
}

if (-not $NoShortcuts) {
    $shell = New-Object -ComObject WScript.Shell
    foreach ($folder in @([Environment]::GetFolderPath("Programs"), [Environment]::GetFolderPath("Desktop"))) {
        if (-not $folder) { continue }
        $link = $shell.CreateShortcut((Join-Path $folder "DevFlow.lnk"))
        $link.TargetPath = $devflow
        $link.Arguments = "serve --open"
        $link.WorkingDirectory = $env:USERPROFILE
        $link.Description = "DevFlow chat in your browser"
        $link.Save()
    }
    Write-Host "Shortcuts: DevFlow in the Start menu and on the desktop"
}

Invoke-Checked "Preparing the data folder" $devflow @("init")
Write-Host ""
$ErrorActionPreference = "Continue"
& $devflow doctor
Write-Host ""
Write-Host "DevFlow is installed. Correct what 'doctor' reports above, then start it with the DevFlow shortcut" -ForegroundColor Green
Write-Host "or, in a new terminal, with: devflow serve --open" -ForegroundColor Green
exit 0
