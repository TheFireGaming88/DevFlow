# Installs DevFlow-Setup as a user would, uses it, updates it and removes it. Then it
# installs the published 1.0.0, makes data with it and updates that, and does the same with
# the published 1.1.0 and a task that hangs. Needs Python for the work with Claude Code.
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
$version = [regex]::Match((Split-Path $Setup -Leaf), "\d+\.\d+\.\d+\w*").Value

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

# The browser process that shows DevFlow's window, once it is there.
function Wait-Window([string]$dataFolder, $desk) {
    $log = Join-Path $dataFolder "logs\devflow.log"
    foreach ($attempt in 1..60) {
        $line = Select-String -Path $log -Pattern "the window is open in process (\d+)" -ErrorAction SilentlyContinue |
            Select-Object -Last 1
        if ($line) { return [int]$line.Matches[0].Groups[1].Value }
        if ($desk.HasExited) { break }
        Start-Sleep -Seconds 1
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

# The installed program at work with the real Claude Code: see test_installed.py.
function Test-Work([string]$part, [string]$folder) {
    $ErrorActionPreference = "Continue"
    & python (Join-Path $PSScriptRoot "test_installed.py") $part $folder $program 2>&1 | ForEach-Object { "$_" } | Write-Host
    return $LASTEXITCODE -eq 0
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

& python (Join-Path $PSScriptRoot "test_media.py") (Join-Path $work "media") $cli | Write-Host
Assert ($LASTEXITCODE -eq 0) "it draws a picture and a video with sound"
Assert (Test-Work "work" (Join-Path $work "at work")) "it works with Claude Code and two applications, and stops"
$hangs = Join-Path $work "hangs"
Assert ((Test-Work "stuck" $hangs) -and (Test-Work "after" $hangs)) "a copy of the files that never ends holds nothing up"

$broken = Join-Path $work "broken"
New-Item -ItemType Directory $broken | Out-Null
Set-Content (Join-Path $broken "config.toml") -Value "this is not toml" -Encoding ASCII
$failed = Start-Process $program -ArgumentList "--home `"$broken`"" -Wait -PassThru
$said = Get-Content (Join-Path $broken "logs\desktop.log") -Raw -Encoding UTF8
Write-Host $said
Assert (($failed.ExitCode -eq 2) -and ($said -match "config.toml")) "a start that fails says why"

# --- update ------------------------------------------------------------------------------
# Another build of the same version is replaced too: its files go, those of this setup come.
$page = Get-ChildItem (Join-Path $app "_internal") -Recurse -Filter "i18n.js" | Select-Object -First 1 -ExpandProperty FullName
$pageHash = (Get-FileHash $page).Hash
Set-Content $page "an earlier build"
(Get-Item $page).LastWriteTime = (Get-Date).AddDays(2)
$leftover = Join-Path $app "_internal\earlier-build.txt"
Set-Content $leftover "an earlier build"
$settingsFile = Join-Path $userData "config.toml"
$settingsHash = (Get-FileHash $settingsFile).Hash
Assert ((Invoke-Setup $Setup "update") -eq 0) "the setup program updates an installation"
Assert ([bool](Select-String -Path (Join-Path $work "update.log") -Pattern "Installed: $([regex]::Escape($version)) in ")) "it saw that the same version was there"
Assert (((Get-FileHash $page).Hash -eq $pageHash) -and -not (Test-Path $leftover)) "an earlier build of the same version is replaced"
Assert ((Get-FileHash $settingsFile).Hash -eq $settingsHash) "the settings stay"
Assert ((Invoke-Cli @("--version")) -match "^devflow \d") "the updated program answers"
$pathNow = [Environment]::GetEnvironmentVariable("Path", "User")
Assert (@(($pathNow -split ";") | Where-Object { $_ -eq $bin }).Count -eq 1) "PATH has the folder once"
Assert (Test-Path $desktop) "the desktop icon is still there"

# --- the real window -----------------------------------------------------------------------
$env:DEVFLOW_NO_WINDOW = ""
$desk = Start-Process $program -ArgumentList "--port $port" -PassThru
Assert ($null -ne (Wait-Chat)) "DevFlow.exe serves the chat again"
$window = Wait-Window $testHome $desk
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

# --- the published 1.0.0, updated by this setup -----------------------------------------------
# With the data where a user has it.
$env:DEVFLOW_HOME = ""
$env:DEVFLOW_NO_WINDOW = "1"
Remove-Item -Recurse -Force $userData
$published = Join-Path $work "DevFlow-Setup-1.0.0.exe"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$ProgressPreference = "SilentlyContinue"  # drawing it makes the download very slow
Invoke-WebRequest "https://github.com/TheFireGaming88/DevFlow/releases/download/v1.0.0/DevFlow-Setup-1.0.0.exe" `
    -OutFile $published -UseBasicParsing
Assert ((Get-FileHash $published -Algorithm SHA256).Hash -eq "4e4f8e5e712bbc21626e07ddbb36ae2877537d6e8a823672d8e91cd750dde23d") "this is the published 1.0.0"
Assert ((Invoke-Setup $published "published" @("/MERGETASKS=`"!desktopicon`"")) -eq 0) "1.0.0 is installed, without a desktop icon"
Assert ((Invoke-Cli @("--version")) -eq "devflow 1.0.0") "it answers"

# "database: ... (schema v17)"; init also brings the data up to date.
function Get-Schema {
    if ((Invoke-Cli @("init")) -match "schema v(\d+)") { return [int]$Matches[1] }
    return 0
}
$schemaBefore = Get-Schema
$game = Join-Path $work "game"
New-Item -ItemType Directory $game | Out-Null
Invoke-Cli @("project", "add", "game", "--path", $game, "--instructions", "Use Luau") | Out-Null
$conversation = (Invoke-Cli @("chat", "new", "--project", "game", "--title", "My game", "--json") | ConvertFrom-Json).id
# Nobody is signed in to Claude Code, so the task fails; the message and the task stay.
Invoke-Cli @("chat", "send", $conversation, "Add a save system") | Out-Null
Invoke-Cli @("task", "submit", "Write the notes", "--project", "game") | Out-Null
# 1.0.0 gives up when GitHub is busy, and keeps the files it has: later versions go on by themselves.
foreach ($attempt in 1..8) {
    $said = Invoke-Cli @("skill", "install", "anthropics/skills@skills/skill-creator", "--yes")
    if ($said -notmatch "answered (429|5\d\d)") { break }
    Start-Sleep -Seconds 15
}
$config = Join-Path $userData "config.toml"
$text = [IO.File]::ReadAllText($config).Replace("port = 8765", "port = $port").Replace("max_parallel = 2 ", "max_parallel = 3 ")
[IO.File]::WriteAllText($config, $text)
$settings = (Get-FileHash $config).Hash

$kept = @(
    @("the project", @("project", "show", "game", "--json"), "Use Luau"),
    @("the conversation", @("chat", "list", "--json"), $conversation),
    @("its messages", @("chat", "show", $conversation), "Add a save system"),
    @("the tasks", @("task", "list"), "Write the notes"),
    @("the skill", @("skill", "list", "--json"), '"skill-creator"')
)
function Assert-Kept([string]$when) {
    foreach ($item in $kept) { Assert ((Invoke-Cli $item[1]).Contains($item[2])) "$($item[0]): $when" }
}
Assert-Kept "made with 1.0.0"

$client = @{ "X-DevFlow-Client" = "test" }
Start-Process $program | Out-Null
Assert ($null -ne (Wait-Chat)) "1.0.0 uses the changed port"
Invoke-RestMethod "http://127.0.0.1:$port/api/preferences" -Method Put -ContentType "application/json" `
    -Headers $client -Body '{"theme":"dark","language":"it"}' | Out-Null
# 1.0.0 cannot be asked to close: with a window, the setup asks the user to do it.
Assert ((Invoke-Setup $Setup "published-running" @("/CLOSEAPPLICATIONS")) -ne 0) "an open 1.0.0 is not replaced"
Assert ($null -ne (Wait-Chat 5)) "and goes on"
Stop-DevFlow

Assert ((Invoke-Setup $Setup "published-update") -eq 0) "the setup updates 1.0.0"
Assert ([bool](Select-String -Path (Join-Path $work "published-update.log") -Pattern "Installed: 1\.0\.0 in ")) "it saw which version was there"
Assert ((Invoke-Cli @("--version")) -eq "devflow $version") "the program is $version"
Assert ((Get-FileHash $config).Hash -eq $settings) "the setup does not touch config.toml"
Assert (-not (Test-Path $desktop)) "there is still no desktop icon"
Assert (Test-Path $startMenu) "the Start menu has DevFlow"
$uninstall = "Software\Microsoft\Windows\CurrentVersion\Uninstall"
$entries = @(Get-ItemProperty "HKCU:\$uninstall\*", "HKLM:\$uninstall\*", "HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*" -ErrorAction SilentlyContinue |
    Where-Object { $_.DisplayName -like "DevFlow*" })
Assert (($entries.Count -eq 1) -and ($entries[0].DisplayVersion -eq $version)) "Windows lists DevFlow once, as $version"

# The first start brings the data up to date, after copying it.
$env:DEVFLOW_NO_WINDOW = ""
$desk = Start-Process $program -PassThru
Assert ($null -ne (Wait-Chat)) "the updated DevFlow uses the changed port"
$status = Invoke-RestMethod "http://127.0.0.1:$port/api/status"
Assert (($status.home -eq $userData) -and ($status.execution.max_parallel -eq 3)) "the changed settings are used"
Assert ($status.permission_mode -eq "auto") "auto mode is on after the update"
$text = [IO.File]::ReadAllText($config)
Assert ($text.Contains("port = $port") -and $text.Contains("max_parallel = 3 ") -and -not $text.Contains("timeout_seconds = 1800")) "config.toml has no time limit and keeps what was changed"
Assert ((Get-FileHash (Join-Path $userData "backups\config-1.0.toml")).Hash -eq $settings) "the old config.toml is kept beside it"
$chats = (Invoke-WebRequest "http://127.0.0.1:$port/api/conversations" -UseBasicParsing).Content
Assert ($chats.Contains($conversation)) "the page has the conversation"
$preferences = Invoke-RestMethod "http://127.0.0.1:$port/api/preferences"
Assert (($preferences.theme -eq "dark") -and ($preferences.language -eq "it")) "theme and language are kept"
Assert-Kept "still there"
$schema = Get-Schema
$copies = @(Get-ChildItem (Join-Path $userData "backups") -Filter "devflow-before-*.db" -ErrorAction SilentlyContinue)
Write-Host "schema $schemaBefore -> $schema, copies: $($copies.Name)"
if ($schema -gt $schemaBefore) {
    Assert (($copies.Count -eq 1) -and ($copies[0].Name -eq "devflow-before-$version.db")) "there is a copy of the database from before"
    $restored = Join-Path $work "restored"
    New-Item -ItemType Directory $restored | Out-Null
    Copy-Item $copies[0].FullName (Join-Path $restored "devflow.db")
    Invoke-Cli @("--home", $restored, "init") | Out-Null
    Assert ((Invoke-Cli @("--home", $restored, "chat", "show", $conversation)).Contains("Add a save system")) "and it has the messages"
} else {
    Assert ($copies.Count -eq 0) "the database did not change, so there is no copy"
}

# An open DevFlow with its real window: left alone, unless the setup may close it.
$window = Wait-Window $userData $desk
Assert ($null -ne $window) "the updated DevFlow opens its window"
Assert ((Invoke-Setup $Setup "open-refused") -ne 0) "a silent setup does not close DevFlow by itself"
Assert (-not $desk.HasExited) "DevFlow goes on"
Assert ((Invoke-Setup $Setup "open-closed" @("/CLOSEAPPLICATIONS")) -eq 0) "allowed to, it closes DevFlow and goes on"
Assert ([bool](Select-String -Path (Join-Path $work "open-closed.log") -Pattern "DevFlow was asked to end: 0")) "DevFlow ended by itself"
Assert ($desk.HasExited -and -not (Get-Process -Id $window -ErrorAction SilentlyContinue)) "with its window"
Assert-Kept "after that too"

# A newer version is not replaced without asking, and nobody can answer here.
$entry = $entries[0].PSPath
Set-ItemProperty $entry -Name DisplayVersion -Value "99.0.0"
Assert ((Invoke-Setup $Setup "older") -ne 0) "the setup does not go back to an older version by itself"
Set-ItemProperty $entry -Name DisplayVersion -Value $version
Assert ((Invoke-Setup (Join-Path $app "unins000.exe") "uninstall-updated") -eq 0) "the updated DevFlow is removed"
Start-Sleep -Seconds 2
Assert (-not ((Test-Path $program) -or (Test-Path (Join-Path $app "_internal")))) "nothing of either version is left"
Assert (Test-Path (Join-Path $userData "devflow.db")) "and the data is kept"

# --- the published 1.1.0 with a task that hangs, updated by this setup ---------------------------
$published = Join-Path $work "DevFlow-Setup-1.1.0.exe"
Invoke-WebRequest "https://github.com/TheFireGaming88/DevFlow/releases/download/v1.1.0/DevFlow-Setup-1.1.0.exe" `
    -OutFile $published -UseBasicParsing
Assert ((Get-FileHash $published -Algorithm SHA256).Hash -eq "d2ce422abefbfae908926c59a60c9c5b349eec5da24bafff91e6b6261506cb0c") "this is the published 1.1.0"
Assert ((Invoke-Setup $published "published-1.1.0") -eq 0) "1.1.0 is installed"
Assert ((Invoke-Cli @("--version")) -eq "devflow 1.1.0") "it answers"
$hung = Join-Path $work "hung in 1.1.0"
Assert (Test-Work "stuck" $hung) "a task hangs in it, and it is closed"
Assert ((Invoke-Setup $Setup "update-1.1.0") -eq 0) "the setup updates 1.1.0"
Assert ((Invoke-Cli @("--version")) -eq "devflow $version") "the program is $version"
Assert (Test-Work "after" $hung) "the hung task can be stopped and its conversation goes on"
Assert ((Invoke-Setup (Join-Path $app "unins000.exe") "uninstall-1.1.0") -eq 0) "and it is removed"

# What the ZIP installation leaves on the disk is recognized and replaced as well.
New-Item -ItemType Directory (Join-Path $app "venv\Lib\site-packages\devflow-1.0.0.dist-info") | Out-Null
Assert ((Invoke-Setup $Setup "zip-update") -eq 0) "the setup updates a ZIP installation"
Assert ([bool](Select-String -Path (Join-Path $work "zip-update.log") -Pattern "Installed: 1\.0\.0 in ")) "it saw which version was there"
Assert ((Test-Path $program) -and -not (Test-Path (Join-Path $app "venv"))) "the new files replace the old ones"
Assert ((Invoke-Setup (Join-Path $app "unins000.exe") "uninstall-zip") -eq 0) "and are removed"

# --- a folder with a space and an accent -----------------------------------------------------
$elsewhere = Join-Path $work ("Programmi " + [char]0xE0)
Assert ((Invoke-Setup $Setup "elsewhere" @("/DIR=`"$elsewhere`"")) -eq 0) "it installs in another folder"
$cli = Join-Path $elsewhere "devflow-cli.exe"
Assert ((Invoke-Cli @("--version")) -match "^devflow \d") "it runs from there"
Assert ((Invoke-Setup (Join-Path $elsewhere "unins000.exe") "uninstall-elsewhere") -eq 0) "and is removed"
Show-Logs
exit 0
