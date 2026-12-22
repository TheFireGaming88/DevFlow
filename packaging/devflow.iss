; Inno Setup: makes DevFlow-Setup-<version>.exe from dist\DevFlow (packaging\devflow.spec).
; packaging\build_setup.ps1 runs both.
;
; Installs for the current user, without administrator rights: the programs in
; %LOCALAPPDATA%\Programs\DevFlow, the `devflow` command on the user's PATH, shortcuts in
; the Start menu and on the desktop. The user's data is in %LOCALAPPDATA%\DevFlow and is
; never touched, not even by the uninstaller.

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

[CustomMessages]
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
