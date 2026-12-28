; Inno Setup: makes DevFlow-Setup-<version>.exe from dist\DevFlow (packaging\devflow.spec).
; packaging\build_setup.ps1 runs both.
;
; Installs for the current user, without administrator rights: the programs in
; %LOCALAPPDATA%\Programs\DevFlow, the `devflow` command on the user's PATH, shortcuts in
; the Start menu and on the desktop. The user's data is in %LOCALAPPDATA%\DevFlow and is
; never touched, not even by the uninstaller.
;
; Where DevFlow is installed already it says so, asks nothing and updates it. An open
; DevFlow is asked to end first. DevFlow itself copies its database before it changes it.

#define Dist "..\dist\DevFlow"
#define Version GetStringFileInfo(Dist + "\DevFlow.exe", PRODUCT_VERSION)

[Setup]
AppId={{6E0B6C0B-5B1F-4C0E-9B55-0E6E2B6C9D4F}
AppName=DevFlow
AppVersion={#Version}
AppVerName=DevFlow {#Version}
AppPublisher=DevFlow contributors
VersionInfoVersion={#GetVersionNumbersString(Dist + "\DevFlow.exe")}
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
; The same folder as the ZIP installation, which this setup replaces.
DefaultDirName={autopf}\DevFlow
DisableDirPage=yes
DisableProgramGroupPage=yes
; src\devflow\frozen.py creates it in every DevFlow program.
AppMutex=DevFlowRunning
ChangesEnvironment=yes
SetupIconFile=devflow.ico
UninstallDisplayIcon={app}\DevFlow.exe
UninstallDisplayName=DevFlow
WizardStyle=modern
; Earlier versions of Inno Setup read only .bmp files here.
#if Ver >= EncodeVer(6, 6, 0)
WizardSmallImageFile=wizard.png
#endif
Compression=lzma2/max
SolidCompression=yes
ShowLanguageDialog=auto
OutputDir=..\dist
OutputBaseFilename=DevFlow-Setup-{#Version}

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "it"; MessagesFile: "compiler:Languages\Italian.isl"

[Messages]
; Shown for a DevFlow this setup cannot close by itself: 1.0.0, or programs it still runs.
en.SetupAppRunningError=DevFlow is open.%n%nClose its window, then click OK. If it is working on a task, it finishes that first and then closes by itself: wait for it, or click Cancel and update later.%n%nIf this message comes back with no DevFlow window open, end "DevFlow" and "devflow-cli" in the Task Manager.
it.SetupAppRunningError=DevFlow è aperto.%n%nChiudi la sua finestra, poi premi OK. Se sta lavorando a un'attività, prima la finisce e poi si chiude da solo: aspetta, oppure premi Annulla e aggiorna più tardi.%n%nSe questo messaggio torna senza finestre di DevFlow aperte, chiudi "DevFlow" e "devflow-cli" da Gestione attività.
en.UninstallAppRunningError=DevFlow is open.%n%nClose its window, then click OK. If it is working on a task, it finishes that first and then closes by itself.
it.UninstallAppRunningError=DevFlow è aperto.%n%nChiudi la sua finestra, poi premi OK. Se sta lavorando a un'attività, prima la finisce e poi si chiude da solo.

[CustomMessages]
en.Installed=DevFlow is already installed
it.Installed=DevFlow è già installato
en.UpdateText=DevFlow %1 is installed. Setup updates it to %2.%n%nChats, projects, skills and settings stay.
it.UpdateText=DevFlow %1 è installato. Il setup lo aggiorna alla %2.%n%nChat, progetti, skill e impostazioni restano.
en.RepairText=DevFlow %1 is installed already. Setup replaces it with this build of %2, which brings the latest corrections and repairs missing or damaged files.%n%nChats, projects, skills and settings stay.
it.RepairText=DevFlow %1 è già installato. Il setup lo sostituisce con questa build della %2: porta le ultime correzioni e ripara i file mancanti o danneggiati.%n%nChat, progetti, skill e impostazioni restano.
en.OlderText=DevFlow %1 is installed. Setup puts the older version %2 in its place.%n%nChats, projects, skills and settings stay, but the older version may be unable to open them.
it.OlderText=DevFlow %1 è installato. Il setup mette al suo posto la versione %2, più vecchia.%n%nChat, progetti, skill e impostazioni restano, ma la versione più vecchia potrebbe non riuscire ad aprirli.
en.OlderQuestion=DevFlow %1 is installed. It is newer than this setup, which has version %2.%n%nAn older version may be unable to open your chats and projects.%n%nGo back to %2 anyway?
it.OlderQuestion=DevFlow %1 è installato. È più recente di questo setup, che ha la versione %2.%n%nUna versione più vecchia potrebbe non riuscire ad aprire le tue chat e i progetti.%n%nTornare comunque alla %2?
en.UpdateButton=&Update
it.UpdateButton=&Aggiorna
en.RepairButton=&Update
it.RepairButton=&Aggiorna
en.OpenTitle=DevFlow is open
it.OpenTitle=DevFlow è aperto
en.OpenText=It has to be closed for the update. Setup can do that: it takes a few seconds and nothing is lost.
it.OpenText=Per l'aggiornamento va chiuso. Può farlo il setup: bastano pochi secondi e non perdi niente.
en.CloseButton=Close DevFlow
it.CloseButton=Chiudi DevFlow
en.BusyTitle=DevFlow is working on a task
it.BusyTitle=DevFlow sta lavorando a un'attività
en.BusyText=The update would cut it short. Wait until the task is done and then click Try again, or cancel and update later.
it.BusyText=L'aggiornamento la interromperebbe. Aspetta che finisca e poi premi Riprova, oppure annulla e aggiorna più tardi.
en.RetryButton=Try again
it.RetryButton=Riprova
en.StillOpen=DevFlow is open again. Close its window, then click Back and try again.
it.StillOpen=DevFlow è di nuovo aperto. Chiudi la sua finestra, poi premi Indietro e riprova.
en.StartDevFlow=Start DevFlow
it.StartDevFlow=Avvia DevFlow
en.DataKept=DevFlow was removed. Your chats, projects and settings are still in this folder:%n%n%1%n%nDelete it yourself if you no longer want them.
it.DataKept=DevFlow è stato rimosso. Le tue chat, i progetti e le impostazioni sono ancora in questa cartella:%n%n%1%n%nSe non ti servono più, eliminala tu.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"

[InstallDelete]
; Files of an earlier version that this one no longer has.
Type: filesandordirs; Name: "{app}\_internal"
; What the ZIP installation put here.
Type: filesandordirs; Name: "{app}\venv"
Type: files; Name: "{app}\uninstall.ps1"

[Files]
Source: "{#Dist}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "devflow.cmd"; DestDir: "{app}\bin"; Flags: ignoreversion
Source: "..\examples\*"; DestDir: "{app}\examples"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{autoprograms}\DevFlow"; Filename: "{app}\DevFlow.exe"; WorkingDir: "{%USERPROFILE}"
Name: "{autodesktop}\DevFlow"; Filename: "{app}\DevFlow.exe"; WorkingDir: "{%USERPROFILE}"; Tasks: desktopicon

[Run]
Filename: "{app}\DevFlow.exe"; Description: "{cm:StartDevFlow}"; WorkingDir: "{%USERPROFILE}"; Flags: nowait postinstall skipifsilent

[Code]
const
  EnvironmentKey = 'Environment';
  Mutex = 'DevFlowRunning';
  Busy = 20;  { what devflow-cli app --close ends with while a task runs: desktop.py }

var
  Installed, InstalledFolder: String;  { both empty: there is no DevFlow yet }

{ The version that is installed, from Windows' list of programs or from the files of the
  ZIP installation. }
procedure FindInstalled;
var
  Key: String;
  Found: TFindRec;
begin
  Key := 'Software\Microsoft\Windows\CurrentVersion\Uninstall\'
    + ExpandConstant('{#emit SetupSetting("AppId")}_is1');
  if RegQueryStringValue(HKCU, Key, 'DisplayVersion', Installed)
    and RegQueryStringValue(HKCU, Key, 'Inno Setup: App Path', InstalledFolder)
    and FileExists(AddBackslash(InstalledFolder) + 'DevFlow.exe') then
    exit;
  Installed := '';
  InstalledFolder := '';
  if FindFirst(ExpandConstant('{autopf}\DevFlow\venv\Lib\site-packages\devflow-*.dist-info'), Found) then
  begin
    Installed := Copy(Found.Name, 9, Length(Found.Name) - 18);
    InstalledFolder := ExpandConstant('{autopf}\DevFlow');
    FindClose(Found);
  end;
end;

{ False also for a version that is not all numbers: 1.0.0rc3 came before every release. }
function InstalledIsAtLeast(const Version: String): Boolean;
var
  Present, Wanted: Int64;
begin
  Result := StrToVersion(Installed, Present) and StrToVersion(Version, Wanted)
    and (ComparePackedVersion(Present, Wanted) >= 0);
end;

function InstalledIsNewer: Boolean;
begin
  Result := (Installed <> '{#Version}') and InstalledIsAtLeast('{#Version}');
end;

function OnCommandLine(const Switch: String): Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    Result := Result or (CompareText(ParamStr(I), Switch) = 0);
end;

{ Asks an open DevFlow to end, the way closing its window does. False: the user would
  rather not. A silent setup does it only with /CLOSEAPPLICATIONS. }
function CloseDevFlow: Boolean;
var
  Code, Waited: Integer;
begin
  Result := True;
  { 1.0.0 cannot be asked. For it, and when DevFlow does not answer, the message about
    AppMutex tells the user what to do. }
  if not CheckForMutexes(Mutex) or not InstalledIsAtLeast('1.1.0') then
    exit;
  if not OnCommandLine('/CLOSEAPPLICATIONS')
    and (SuppressibleTaskDialogMsgBox(CustomMessage('OpenTitle'), CustomMessage('OpenText'),
      mbInformation, MB_OKCANCEL, [CustomMessage('CloseButton'), SetupMessage(msgButtonCancel)],
      0, IDCANCEL) <> IDOK) then
  begin
    Result := False;
    exit;
  end;
  repeat
    if not Exec(AddBackslash(InstalledFolder) + 'devflow-cli.exe', 'app --close', '', SW_HIDE,
      ewWaitUntilTerminated, Code) then
      exit;
    Log(Format('DevFlow was asked to end: %d', [Code]));
    if Code = Busy then
      Result := SuppressibleTaskDialogMsgBox(CustomMessage('BusyTitle'), CustomMessage('BusyText'),
        mbInformation, MB_RETRYCANCEL, [CustomMessage('RetryButton'), SetupMessage(msgButtonCancel)],
        0, IDCANCEL) = IDRETRY;
  until (Code <> Busy) or not Result;
  { The program ends a moment after it has let go of its data. }
  Waited := 0;
  while Result and (Code = 0) and CheckForMutexes(Mutex) and (Waited < 50) do
  begin
    Sleep(100);
    Waited := Waited + 1;
  end;
end;

function InitializeSetup: Boolean;
begin
  FindInstalled;
  Log('Installed: ' + Installed + ' in ' + InstalledFolder);
  Result := not InstalledIsNewer
    or (SuppressibleMsgBox(FmtMessage(CustomMessage('OlderQuestion'), [Installed, '{#Version}']),
      mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES);
  if Result then
    Result := CloseDevFlow;
end;

{ An update asks nothing: the desktop icon stays as the user has it now. }
function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := (PageID = wpSelectTasks) and (Installed <> '');
  if not Result then
    exit;
  if FileExists(ExpandConstant('{autodesktop}\DevFlow.lnk')) then
    WizardSelectTasks('desktopicon')
  else
    WizardSelectTasks('!desktopicon');
end;

procedure CurPageChanged(CurPageID: Integer);
var
  Kind: String;
begin
  if (CurPageID <> wpReady) or (Installed = '') then
    exit;
  if Installed = '{#Version}' then
    Kind := 'Repair'
  else if InstalledIsNewer then
    Kind := 'Older'
  else
    Kind := 'Update';
  WizardForm.PageNameLabel.Caption := CustomMessage('Installed');
  WizardForm.PageDescriptionLabel.Caption := '';
  WizardForm.ReadyMemo.Visible := False;
  WizardForm.ReadyLabel.Caption :=
    FmtMessage(CustomMessage(Kind + 'Text'), [Installed, '{#Version}']);
  WizardForm.AdjustLabelHeight(WizardForm.ReadyLabel);
  if Kind <> 'Older' then
    WizardForm.NextButton.Caption := CustomMessage(Kind + 'Button');
end;

{ DevFlow may have been opened again while the setup waited. }
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if not CloseDevFlow or CheckForMutexes(Mutex) then
    Result := CustomMessage('StillOpen');
end;

{ The position of Folder in Path, where entries are separated by semicolons; 0: absent. }
function FindEntry(const Path, Folder: String): Integer;
begin
  Result := Pos(';' + Lowercase(Folder) + ';', ';' + Lowercase(Path) + ';');
end;

{ The user's PATH as it is stored; False when it exists but cannot be read. }
function ReadUserPath(var Path: String): Boolean;
begin
  Path := '';
  Result := RegQueryStringValue(HKCU, EnvironmentKey, 'Path', Path)
    or not RegValueExists(HKCU, EnvironmentKey, 'Path');
end;

procedure AddToPath(const Folder: String);
var
  Path: String;
begin
  if not ReadUserPath(Path) or (FindEntry(Path, Folder) > 0) then
    exit;
  if (Path <> '') and (Path[Length(Path)] <> ';') then
    Path := Path + ';';
  if not RegWriteExpandStringValue(HKCU, EnvironmentKey, 'Path', Path + Folder) then
    Log('The user PATH could not be changed');
end;

procedure RemoveFromPath(const Folder: String);
var
  Path: String;
  Start: Integer;
begin
  if not ReadUserPath(Path) then
    exit;
  Start := FindEntry(Path, Folder);
  if Start = 0 then
    exit;
  { With the semicolon before it or, for the first entry, the one after it. }
  if Start = 1 then
    Delete(Path, 1, Length(Folder) + 1)
  else
    Delete(Path, Start - 1, Length(Folder) + 1);
  RegWriteExpandStringValue(HKCU, EnvironmentKey, 'Path', Path);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
    AddToPath(ExpandConstant('{app}\bin'));
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    RemoveFromPath(ExpandConstant('{app}\bin'));
  if (CurUninstallStep = usPostUninstall) and not UninstallSilent then
    MsgBox(FmtMessage(CustomMessage('DataKept'), [ExpandConstant('{localappdata}\DevFlow')]),
      mbInformation, MB_OK);
end;
