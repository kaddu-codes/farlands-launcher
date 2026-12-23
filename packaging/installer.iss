; Inno Setup: installs for the current user, so it needs no administrator rights.
; iscc /DAppVersion=1.0.0 packaging\installer.iss
[Setup]
AppId={{6B0F3C1E-7C55-4B0E-9C53-FA41A5D50F1A}
AppName=Farlands Launcher
AppVersion={#AppVersion}
AppPublisher=Kaddu
AppPublisherURL=https://github.com/kaddu-codes/farlands-launcher
AppSupportURL=https://github.com/kaddu-codes/farlands-launcher/issues
AppComments=NOT AN OFFICIAL MINECRAFT PRODUCT. NOT APPROVED BY OR ASSOCIATED WITH MOJANG OR MICROSOFT.
DefaultDirName={autopf}\Farlands Launcher
DefaultGroupName=Farlands Launcher
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
LicenseFile=..\LICENSE
SetupIconFile=farlands.ico
UninstallDisplayIcon={app}\farlands.exe
OutputDir=..\dist
OutputBaseFilename=Farlands_Launcher-{#AppVersion}-Windows-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: desktopicon; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[InstallDelete]
; An update must not leave old program files behind.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\build\windows\farlands\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Farlands Launcher"; Filename: "{app}\farlands.exe"; AppUserModelID: "io.farlands.Launcher"
Name: "{autodesktop}\Farlands Launcher"; Filename: "{app}\farlands.exe"; AppUserModelID: "io.farlands.Launcher"; Tasks: desktopicon

[Run]
Filename: "{app}\farlands.exe"; Description: "{cm:LaunchProgram,Farlands Launcher}"; Flags: nowait postinstall skipifsilent
