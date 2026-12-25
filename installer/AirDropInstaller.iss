; The setup file people download. The workflow in .github builds it. By hand, with Inno Setup 6.7 or newer:
;   scripts\build_exe.ps1 -CleanOutput, then ISCC.exe installer\AirDropInstaller.iss
; It uses the same folder and the same entry in Installed apps as scripts\install.ps1, so the two update each other.
#define AppName "AirDrop"
#define AppVersion ReadIni(SourcePath + "\..\config\config.ini", "info", "version")
#define AppUrl "https://github.com/vinitgirdhar/Airdrop"

[Setup]
AppId={{A23B84A0-4FBE-4459-9F5B-9576AF9794D3}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=vinitgirdhar
AppPublisherURL={#AppUrl}
VersionInfoVersion={#AppVersion}
UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\{#AppName}.exe
; For the current user only, so nobody needs an administrator.
PrivilegesRequired=lowest
DefaultDirName={autopf}\{#AppName}
DisableDirPage=yes
DisableProgramGroupPage=yes
MinVersion=10.0
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=..\static\icon.ico
WizardStyle=modern dynamic windows11
WizardSmallImageFile=..\static\touch-icon-clear.png
OutputDir=..\dist\installer
OutputBaseFilename=AirDrop-Setup
SolidCompression=yes
; Windows remembers icons by their path. This makes it look again, so an update shows the new one.
ChangesAssociations=yes

[InstallDelete]
; An update leaves nothing of the version before.
Type: filesandordirs; Name: "{app}\_internal"
Type: files; Name: "{app}\install.ps1"

[Files]
Source: "..\dist\AirDrop\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
; The window is drawn by WebView2, which Windows 11 has and some Windows 10 PCs do not.
Source: "https://go.microsoft.com/fwlink/p/?LinkId=2124703"; DestDir: "{tmp}"; DestName: "WebView2.exe"; ExternalSize: 2_000_000; Flags: external download ignoreversion; Check: NeedsWebView2

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppName}.exe"; WorkingDir: "{app}"; Comment: "Send files and text between this PC and your iPhone"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppName}.exe"; WorkingDir: "{app}"; Comment: "Send files and text between this PC and your iPhone"

[Registry]
; The app adds this one itself, when it is set to start with Windows.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueName: "{#AppName}"; Flags: dontcreatekey uninsdeletevalue

[Run]
Filename: "{tmp}\WebView2.exe"; Parameters: "/silent /install"; StatusMsg: "Installing the WebView2 Runtime from Microsoft..."; Check: NeedsWebView2
Filename: "{app}\{#AppName}.exe"; Description: "Open {#AppName}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM {#AppName}.exe"; Flags: runhidden; RunOnceId: "StopApp"

[Code]
function NeedsWebView2: Boolean;
var
  Key, Version: String;
begin
  Key := 'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  if not RegQueryStringValue(HKLM32, Key, 'pv', Version) then
    RegQueryStringValue(HKCU, Key, 'pv', Version);
  Result := (Version = '') or (Version = '0.0.0.0');
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ExitCode: Integer;
begin
  // The app waits in the tray, and only hides its window when it is asked to close.
  // AirDrop Plus, which this one grew from, would keep the port to itself.
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM {#AppName}.exe /IM AirDropPlus.exe', '', SW_HIDE, ewWaitUntilTerminated, ExitCode);
end;
