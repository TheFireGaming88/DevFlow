# Builds the Windows setup program: dist\DevFlow (PyInstaller), then
# dist\DevFlow-Setup-<version>.exe (Inno Setup) and its SHA-256.
#
#   py -m pip install ".[web,keyring,windows-setup]"
#   packaging\build_setup.ps1
#
# -InstallInno installs Inno Setup with Chocolatey when it is missing (used in CI).
param([string]$Python = "python", [switch]$InstallInno)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Find-Inno {
    $command = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    foreach ($base in @(${env:ProgramFiles(x86)}, $env:ProgramFiles, "$env:LOCALAPPDATA\Programs")) {
        foreach ($version in 7, 6) {
            $exe = Join-Path $base "Inno Setup $version\ISCC.exe"
            if (Test-Path $exe) { return $exe }
        }
    }
    return $null
}

# Programs that write progress to stderr must not stop the script.
$ErrorActionPreference = "Continue"
& $Python -m PyInstaller --noconfirm --distpath dist --workpath build packaging\devflow.spec
if ($LASTEXITCODE -ne 0) { Write-Host "PyInstaller failed ($LASTEXITCODE)"; exit 1 }
Get-ChildItem dist\DevFlow | Format-Table Name, Length

$inno = Find-Inno
if (-not $inno -and $InstallInno) {
    Write-Host "Inno Setup is not here: installing it"
    choco install innosetup --yes --no-progress
    $inno = Find-Inno
}
if (-not $inno) {
    Write-Host "Inno Setup 6.3 or newer is needed: https://jrsoftware.org/isdl.php"
    exit 1
}
Write-Host "Inno Setup: $inno $((Get-Item $inno).VersionInfo.ProductVersion)"
& $inno /Qp packaging\devflow.iss
if ($LASTEXITCODE -ne 0) { Write-Host "Inno Setup failed ($LASTEXITCODE)"; exit 1 }
foreach ($setup in Get-ChildItem dist -Filter "DevFlow-Setup-*.exe") {
    $hash = (Get-FileHash $setup.FullName -Algorithm SHA256).Hash.ToLower()
    Set-Content -Path "$($setup.FullName).sha256" -Value "$hash  $($setup.Name)" -Encoding ASCII
    Write-Host "$($setup.FullName) ($([math]::Round($setup.Length / 1MB, 1)) MB)`nsha256 $hash"
}
exit 0
