# Installs DevFlow-Setup as a user would, uses it, updates it and removes it.
# For CI and throwaway machines: it changes the current user's programs and PATH.
# -Output gets screenshots and logs, to look at when something fails.
param(
    [Parameter(Mandatory = $true)][string]$Setup,
    [string]$Output = "setup-test"
)
$ErrorActionPreference = "Stop"
$Setup = (Resolve-Path $Setup).Path
New-Item -ItemType Directory -Force $Output | Out-Null
$Output = (Resolve-Path $Output).Path
$work = Join-Path ([IO.Path]::GetTempPath()) "devflow setup test"
if (Test-Path $work) { Remove-Item -Recurse -Force $work }
New-Item -ItemType Directory $work | Out-Null

$app = Join-Path $env:LOCALAPPDATA "Programs\DevFlow"
$program = Join-Path $app "DevFlow.exe"
$cli = Join-Path $app "devflow-cli.exe"
$bin = Join-Path $app "bin"
$startMenu = Join-Path ([Environment]::GetFolderPath("Programs")) "DevFlow.lnk"
$desktop = Join-Path ([Environment]::GetFolderPath("Desktop")) "DevFlow.lnk"
$userData = Join-Path $env:LOCALAPPDATA "DevFlow"
# A space and an accent, as in C:\Users\Nicolo' Rossi.
$testHome = Join-Path $work ("data " + [char]0xF2)
$port = 8811

function Show-Logs {
    Write-Host "--- processes"
    Get-CimInstance Win32_Process -Filter "Name like '%devflow%' or Name = 'msedge.exe'" |
        Format-Table ProcessId, ParentProcessId, Name, CommandLine -Wrap | Out-String -Width 220 | Write-Host
    foreach ($log in Get-ChildItem $work, $userData -Recurse -Include *.log -ErrorAction SilentlyContinue) {
        if ($log.FullName -match "\\window\\") { continue }
        Write-Host "--- $($log.FullName)"
        Get-Content $log.FullName -Tail 60 -Encoding UTF8 | Write-Host
        Copy-Item $log.FullName (Join-Path $Output $log.Name) -Force -ErrorAction SilentlyContinue
    }
}

function Assert([bool]$condition, [string]$what) {
    if (-not $condition) {
        Write-Host "FAILED: $what" -ForegroundColor Red
        Save-Screen "failed"
        Show-Logs
        exit 1
    }
    Write-Host "ok: $what"
}

function Save-Screen([string]$name) {
    try {
        Add-Type -AssemblyName System.Windows.Forms, System.Drawing
        $area = [System.Windows.Forms.SystemInformation]::VirtualScreen
        $image = New-Object System.Drawing.Bitmap $area.Width, $area.Height
        $graphics = [System.Drawing.Graphics]::FromImage($image)
        $graphics.CopyFromScreen($area.Left, $area.Top, 0, 0, $image.Size)
        $image.Save((Join-Path $Output "$name.png"))
        Write-Host "screenshot: $name.png"
    } catch { Write-Host "no screenshot: $_" }
}

function Invoke-Setup([string]$exe, [string]$name, [string[]]$more = @()) {
    $log = Join-Path $work "$name.log"
    $arguments = @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/LOG=`"$log`"") + $more
    $process = Start-Process $exe -ArgumentList $arguments -Wait -PassThru
    Write-Host "$name ended with exit code $($process.ExitCode)"
    return $process.ExitCode
}

function Wait-Chat([int]$seconds = 60) {
    foreach ($attempt in 1..($seconds * 2)) {
        try { return Invoke-WebRequest "http://127.0.0.1:$port/" -UseBasicParsing -TimeoutSec 5 }
        catch { Start-Sleep -Milliseconds 500 }
    }
    return $null
}

function Stop-DevFlow {
    Get-Process DevFlow, devflow-cli -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Sleep -Seconds 2
}

# Native programs that write to stderr must not stop this script.
function Invoke-Cli([string[]]$arguments) {
    $ErrorActionPreference = "Continue"
    $text = (& $cli @arguments 2>&1 | ForEach-Object { "$_" }) -join "`n"
    Write-Host "> devflow-cli $arguments (exit code $LASTEXITCODE)`n$text"
    return $text
}

Write-Host "Windows $([Environment]::OSVersion.Version), user $env:USERNAME, session $((Get-Process -Id $PID).SessionId)"
$pathBefore = [Environment]::GetEnvironmentVariable("Path", "User")

# --- install -------------------------------------------------------------------------
Assert ((Invoke-Setup $Setup "install") -eq 0) "the setup program finishes"
Get-ChildItem $app | Format-Table Name, Length | Out-String | Write-Host
Assert ((Test-Path $program) -and (Test-Path $cli)) "both programs are installed"
Assert ((Test-Path $startMenu) -and (Test-Path $desktop)) "Start menu and desktop shortcuts exist"
$link = (New-Object -ComObject WScript.Shell).CreateShortcut($desktop)
Assert ($link.TargetPath -eq $program) "the shortcut starts DevFlow.exe"
$pathNow = [Environment]::GetEnvironmentVariable("Path", "User")
Assert (($pathNow -split ";") -contains $bin) "the command is on the user's PATH"
$info = (Get-Item $program).VersionInfo
Write-Host "file version $($info.FileVersion), product $($info.ProductName) $($info.ProductVersion)"

# --- the command line and the MCP servers --------------------------------------------
Assert ((Invoke-Cli @("--version")) -match "^devflow \d") "devflow-cli --version answers"
Assert ((& (Join-Path $bin "devflow.cmd") --version) -match "^devflow \d") "the devflow command answers"
Invoke-Cli @("init") | Out-Null
Assert (Test-Path (Join-Path $userData "devflow.db")) "the data folder is where DevFlow says"
$styles = @("caveman-ultra.md", "ponytail-full.md", "LICENSE-caveman.txt", "LICENSE-ponytail.txt") | Where-Object { Get-ChildItem $app -Recurse -Filter $_ }
Assert (@($styles).Count -eq 4) "caveman and ponytail are installed with their licences"
$env:DEVFLOW_HOME = $testHome
Invoke-Cli @("init") | Out-Null
Invoke-Cli @("doctor") | Out-Null
$doctor = Invoke-Cli @("doctor", "--json") | ConvertFrom-Json
$levels = @{}
foreach ($check in $doctor) { $levels[$check.name] = $check.level }
Assert ($levels["data"] -eq "ok" -and $levels["web chat"] -eq "ok" -and $levels["git"] -eq "ok") "doctor finds data, web chat and git"
$keep = @($doctor | Where-Object { $_.name -eq "secrets" })
if ($keep) { Assert ($keep[0].detail -match "Windows|keyring|Credential") "secrets go to the Windows credential store" }

$requests = Join-Path $work "requests.txt"
Set-Content $requests -Encoding ASCII -Value @(
    '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"test","version":"1"}}}',
    '{"jsonrpc":"2.0","method":"notifications/initialized"}',
    '{"jsonrpc":"2.0","id":2,"method":"tools/list"}'
)
$answers = Join-Path $work "answers.txt"
# Start-Process hands the files over itself: cmd's quoting breaks on these paths.
$server = Start-Process $cli -ArgumentList "mcp-server maya" -PassThru -WindowStyle Hidden `
    -RedirectStandardInput $requests -RedirectStandardOutput $answers
$handle = $server.Handle  # without it Windows PowerShell loses the exit code
Assert ($server.WaitForExit(30000)) "an MCP server ends when its input ends"
$replies = @(Get-Content $answers -Encoding UTF8)
Write-Host ("MCP answers: " + (($replies | ForEach-Object { $_.Substring(0, [Math]::Min(300, $_.Length)) }) -join "`n"))
Assert (($replies.Count -eq 2) -and ($replies[0] -match "protocolVersion") -and ($replies[1] -match '"tools"')) "an MCP server answers over standard input and output"

# --- published skills, from the real sources -----------------------------------------
# The runner has Git and Node.js, as the guide recommends.
$found = Invoke-Cli @("skill", "find", "roblox datastore")
Assert ($found -match "(?m)^[\w.-]+/[\w.-]+@\S+") "the skill search finds published skills"
Assert ($found -notmatch "skills.sh was not searched|skills failed|did not finish") "skills.sh is searched through npx"
Invoke-Cli @("skill", "install", "anthropics/skills@skills/skill-creator", "--yes") | Out-Null
$skills = Invoke-Cli @("skill", "list", "--json")
Assert ($skills -match '"skill-creator"') "a published skill is installed"
$copy = @(Get-ChildItem (Join-Path $testHome "skills") -Recurse -Filter SKILL.md)
Assert (($copy.Count -ge 1) -and ((Get-Content $copy[0].FullName -Raw -Encoding UTF8) -match "name: skill-creator")) "its files are in the data folder"
Invoke-Cli @("skill", "updates") | Out-Null
Assert ($LASTEXITCODE -eq 0) "installed skills are checked for updates"
$fullPath = $env:Path
$env:Path = "$env:SystemRoot\System32;$env:SystemRoot"
$plain = Invoke-Cli @("skill", "show", "anthropics/skills@skills/skill-creator")
$env:Path = $fullPath
# GitHub limits requests without an account, and other machines share this address.
Assert (($plain -notmatch "Traceback") -and ($plain -match "(?m)^source |403|429|limit")) "a skill is read without Git, or the reason is clear"
Invoke-Cli @("skill", "remove", "skill-creator") | Out-Null
Assert ((Invoke-Cli @("skill", "list", "--json")) -notmatch '"skill-creator"') "a skill is removed"

# --- Claude Code, from its official installer, as DevFlow's first screen runs it --------
function Get-ClaudeCheck {
    $checks = Invoke-Cli @("doctor", "--json") | ConvertFrom-Json
    return @($checks | Where-Object { $_.name -eq "Claude Code" })[0]
}
$claude = Get-ClaudeCheck
Assert ($claude.detail -match "not found") "doctor says that Claude Code is missing"
$ErrorActionPreference = "Continue"
& powershell.exe -NoProfile -NoLogo -Command "irm https://claude.ai/install.ps1 | iex" 2>&1 | ForEach-Object { "$_" } | Write-Host
$ErrorActionPreference = "Stop"
# This process still has its old PATH, like a DevFlow that was open meanwhile.
$claude = Get-ClaudeCheck
Assert ($claude.detail -match "^\d+\.\d+\.\d+: ") "DevFlow finds the installed Claude Code at once"
Assert ($claude.detail -match "log|sign") "and says that nobody has signed in"
Assert ($claude.detail -notmatch "flag") "this Claude Code has everything DevFlow uses"
$asked = Invoke-Cli @("run", "hello")
Assert (($asked -match "sign|log ?in") -and ($asked -notmatch "Traceback")) "a request without a sign-in ends with a clear reason"

$picker = Start-Process $cli -ArgumentList "pick-folder" -PassThru -NoNewWindow -RedirectStandardOutput (Join-Path $work "picker.txt")
Start-Sleep -Seconds 8
if ($picker.HasExited) { Write-Host (Get-Content (Join-Path $work "picker.txt") -Raw) }
Save-Screen "folder dialog"
Assert (-not $picker.HasExited) "the folder dialog opens"
Stop-Process -Id $picker.Id -Force

# --- the desktop program without its window -------------------------------------------
$env:DEVFLOW_NO_WINDOW = "1"
Start-Process $program -ArgumentList "--port $port" | Out-Null
$page = Wait-Chat
Assert ($page -and $page.Content -match "DevFlow") "DevFlow.exe serves the chat"
$icon = Invoke-WebRequest "http://127.0.0.1:$port/static/icon.svg" -UseBasicParsing
Assert ($icon.StatusCode -eq 200) "the static files are in the package"
$checks = Invoke-RestMethod "http://127.0.0.1:$port/api/doctor"
Assert (@($checks | Where-Object { $_.name -eq "data" -and $_.level -eq "ok" }).Count -eq 1) "the setup check runs in the desktop program"
# The phone link: its encryption and QR codes are in the package. Nothing is sent.
$pairing = Invoke-RestMethod "http://127.0.0.1:$port/api/mobile/pairing" -Method Post -Headers @{ "X-DevFlow-Client" = "test" }
Assert (($pairing.code.Length -eq 24) -and ($pairing.qr -match "<svg")) "a phone can be connected"
Invoke-RestMethod "http://127.0.0.1:$port/api/mobile/pairing" -Method Delete -Headers @{ "X-DevFlow-Client" = "test" } | Out-Null
# The sign-in button: Anthropic's own program starts in a window. Nobody signs in here.
$opened = Invoke-RestMethod "http://127.0.0.1:$port/api/setup/claude" -Method Post -ContentType "application/json" `
    -Headers @{ "X-DevFlow-Client" = "test" } -Body '{"action":"login"}'
$signIn = $null
foreach ($attempt in 1..30) {
    $signIn = Get-CimInstance Win32_Process -Filter "Name = 'claude.exe'" |
        Where-Object { $_.CommandLine -match "auth\W+login" } | Select-Object -First 1
    if ($signIn) { break }
    Start-Sleep -Seconds 1
}
Start-Sleep -Seconds 4
Save-Screen "sign-in"
Assert ($opened.started -and $signIn) "the sign-in button opens Claude Code's own sign-in"
# Only this window and what it started.
& taskkill.exe /PID $signIn.ParentProcessId /T /F | Out-Null
$second = Start-Process $program -ArgumentList "--port $port" -Wait -PassThru
Assert ($second.ExitCode -eq 0) "a second start finds the running one and ends"
Assert (@(Get-Process DevFlow).Count -eq 1) "only one DevFlow runs"
Assert ((Invoke-Setup $Setup "update-refused") -ne 0) "the setup program refuses while DevFlow runs"
Stop-DevFlow

$broken = Join-Path $work "broken"
New-Item -ItemType Directory $broken | Out-Null
Set-Content (Join-Path $broken "config.toml") -Value "this is not toml" -Encoding ASCII
$failed = Start-Process $program -ArgumentList "--home `"$broken`"" -Wait -PassThru
$said = Get-Content (Join-Path $broken "logs\desktop.log") -Raw -Encoding UTF8
Write-Host $said
Assert (($failed.ExitCode -eq 2) -and ($said -match "config.toml")) "a start that fails says why"

# --- update ------------------------------------------------------------------------------
Assert ((Invoke-Setup $Setup "update") -eq 0) "the setup program updates an installation"
Assert ((Invoke-Cli @("--version")) -match "^devflow \d") "the updated program answers"
$pathNow = [Environment]::GetEnvironmentVariable("Path", "User")
Assert (@(($pathNow -split ";") | Where-Object { $_ -eq $bin }).Count -eq 1) "PATH has the folder once"

# --- the real window -----------------------------------------------------------------------
$env:DEVFLOW_NO_WINDOW = ""
$desk = Start-Process $program -ArgumentList "--port $port" -PassThru
Assert ($null -ne (Wait-Chat)) "DevFlow.exe serves the chat again"
$log = Join-Path $testHome "logs\devflow.log"
$window = $null
foreach ($attempt in 1..60) {
    $line = Select-String -Path $log -Pattern "the window is open in process (\d+)" | Select-Object -Last 1
    if ($line) { $window = [int]$line.Matches[0].Groups[1].Value; break }
    if ($desk.HasExited) { break }
    Start-Sleep -Seconds 1
}
Start-Sleep -Seconds 5
Save-Screen "window"
Assert ($null -ne $window) "DevFlow opens its window"
$browser = Get-Process -Id $window
Write-Host "window of $($browser.Path): '$($browser.MainWindowTitle)'"
$again = Start-Process $program -ArgumentList "--port $port" -PassThru
Assert ($again.WaitForExit(30000)) "a second start hands over to the first"
Start-Sleep -Seconds 3
Save-Screen "second window"
Assert (-not $desk.HasExited) "the first DevFlow goes on"
foreach ($attempt in 1..10) {
    $browser = Get-Process -Id $window -ErrorAction SilentlyContinue
    if (-not $browser -or $browser.MainWindowHandle -eq 0) { break }
    $browser.CloseMainWindow() | Out-Null
    Start-Sleep -Seconds 1
}
Assert ($desk.WaitForExit(40000)) "DevFlow ends after its windows are closed"
Assert (-not (Get-Process DevFlow -ErrorAction SilentlyContinue)) "nothing of DevFlow keeps running"

# --- remove -------------------------------------------------------------------------------
Assert ((Invoke-Setup (Join-Path $app "unins000.exe") "uninstall") -eq 0) "the uninstaller finishes"
Start-Sleep -Seconds 2
Assert (-not (Test-Path $program)) "program files are removed"
if (Test-Path $app) { Get-ChildItem $app -Recurse | Select-Object -First 20 FullName | Out-String | Write-Host }
Assert (-not ((Test-Path $startMenu) -or (Test-Path $desktop))) "shortcuts are removed"
$pathAfter = [Environment]::GetEnvironmentVariable("Path", "User")
Write-Host "PATH before: $pathBefore`nPATH after:  $pathAfter"
Assert ("$pathAfter".TrimEnd(";") -eq "$pathBefore".TrimEnd(";")) "PATH is as it was"
Assert (Test-Path (Join-Path $userData "devflow.db")) "the user's data is kept"

# --- a folder with a space and an accent -----------------------------------------------------
$elsewhere = Join-Path $work ("Programmi " + [char]0xE0)
Assert ((Invoke-Setup $Setup "elsewhere" @("/DIR=`"$elsewhere`"")) -eq 0) "it installs in another folder"
$cli = Join-Path $elsewhere "devflow-cli.exe"
Assert ((Invoke-Cli @("--version")) -match "^devflow \d") "it runs from there"
Assert ((Invoke-Setup (Join-Path $elsewhere "unins000.exe") "uninstall-elsewhere") -eq 0) "and is removed"
Show-Logs
exit 0
