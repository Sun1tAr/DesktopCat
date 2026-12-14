#define MyAppName "Mars Desktop Cat"
#define MyAppVersion "0.4.0"
[Setup]
AppId=MarsDesktopCat
AppName={#MyAppName}
AppVersion={#MyAppVersion}
DefaultDirName={localappdata}\Programs\Mars
DefaultGroupName=Mars
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=Mars_Setup
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\Mars.exe
CloseApplications=yes
[Files]
Source: "..\dist\Mars\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\Mars"; Filename: "{app}\Mars.exe"
Name: "{autodesktop}\Mars"; Filename: "{app}\Mars.exe"; Tasks: desktopicon
[Tasks]
Name: desktopicon; Description: "Create desktop shortcut"; Flags: unchecked
[Run]
Filename: "{app}\Mars.exe"; Description: "Launch Mars"; Flags: nowait postinstall skipifsilent
