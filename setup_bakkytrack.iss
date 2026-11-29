#define MyAppName "BakkyTrack"
#define MyAppVersion "2.5.8"
#ifndef MyBuildDir
  #define MyBuildDir "dist\BakkyTrack"
#endif
#ifndef MyOutputDir
  #define MyOutputDir "."
#endif
#define MyAppPublisher "Bakky"
#define MyAppURL "https://github.com/bakky"
#define MyAppExeName "BakkyTrack.exe"

[Setup]
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir={#MyOutputDir}
OutputBaseFilename=Setup_BakkyTrack_v{#MyAppVersion}
SetupIconFile=logo.ico
UninstallDisplayIcon={app}\logo.ico
Compression=lzma2/max
SolidCompression=yes
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "german"; MessagesFile: "compiler:Languages\German.isl"
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: checkedonce

[Files]
; Main executable and PyInstaller runtime, including the compiled Qt catalogs.
Source: "{#MyBuildDir}\BakkyTrack.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#MyBuildDir}\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs

; The application also loads these resources from its installation directory.
Source: "all rank\*"; DestDir: "{app}\all rank"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "Playlist\*"; DestDir: "{app}\Playlist"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "themes\*"; DestDir: "{app}\themes"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "overlays\*"; DestDir: "{app}\overlays"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "gamepad\*"; DestDir: "{app}\gamepad"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "logo.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "logo.png"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"
Name: "{group}\{cm:UninstallProgram,BakkyTrack}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,BakkyTrack}"; Flags: nowait postinstall skipifsilent
