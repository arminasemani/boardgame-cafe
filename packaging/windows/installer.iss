; Boardgame Cafe Manager offline Windows installer (Inno Setup 6+).
; Build this through build.ps1; it stages every runtime dependency first.

#define AppName "Boardgame Cafe Manager"
#define AppVersion "1.4.1"
#define AppPublisher "Boardgame Cafe"
#define AppId "{{E7E57D2A-5B4E-4CE9-A32B-2B0173D0DD0D}"

[Setup]
AppId={#AppId}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\Boardgame Cafe Manager
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\assets\boardgame-cafe.ico
SetupIconFile=assets\boardgame-cafe.ico
Compression=lzma2/ultra64
SolidCompression=yes
OutputDir=output
OutputBaseFilename=BoardgameCafeManager-Setup-{#AppVersion}
ArchitecturesInstallIn64BitMode=x64
WizardStyle=modern
PrivilegesRequired=admin

[Files]
Source: "staging\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\Start Boardgame Cafe.cmd"; IconFilename: "{app}\assets\boardgame-cafe.ico"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\Start Boardgame Cafe.cmd"; IconFilename: "{app}\assets\boardgame-cafe.ico"; Tasks: desktopicon

[Run]
Filename: "netsh"; Parameters: "advfirewall firewall delete rule name=""Boardgame Cafe POS (Port 3000)"""; Flags: runhidden; StatusMsg: "Configuring Windows Firewall for LAN POS..."
Filename: "netsh"; Parameters: "advfirewall firewall add rule name=""Boardgame Cafe POS (Port 3000)"" dir=in action=allow protocol=TCP localport=3000"; Flags: runhidden; StatusMsg: "Allowing TCP port 3000 for LAN POS..."
Filename: "{app}\Start Boardgame Cafe.cmd"; Description: "{cm:LaunchProgram,Boardgame Cafe Manager}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "netsh"; Parameters: "advfirewall firewall delete rule name=""Boardgame Cafe POS (Port 3000)"""; Flags: runhidden
