[Setup]
AppName=TestGen AI
AppVersion=2.0.0
AppId=TestGenAI.Windows.Desktop
DefaultDirName={localappdata}\Programs\TestGenAI
DefaultGroupName=TestGen AI
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
OutputDir=releases
OutputBaseFilename=TestGenAI-Setup
SetupIconFile=assets\TestGenAI.ico
UninstallDisplayIcon={app}\TestGenAI.exe
Compression=lzma2
SolidCompression=yes
[Tasks]
Name: desktopicon; Description: "Create a desktop shortcut"
[Files]
Source: "dist\TestGenAI\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
[Icons]
Name: "{group}\TestGen AI"; Filename: "{app}\TestGenAI.exe"
Name: "{autodesktop}\TestGen AI"; Filename: "{app}\TestGenAI.exe"; Tasks: desktopicon
[Run]
Filename: "{app}\TestGenAI.exe"; Description: "Open TestGen AI"; Flags: postinstall nowait skipifsilent
