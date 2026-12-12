; Windows-installer voor Tapr (Inno Setup 6)
; Bouwen:  python tools\build_windows.py   (of automatisch via GitHub Actions)

#ifndef MyAppVersion
  #define MyAppVersion "0.0.0"
#endif
#define MyAppName "Tapr"
#define MyAppExe "Tapr.exe"
#define MyAppId "JudoxYT.Tapr"

[Setup]
AppId={{8C5B2E4A-7F3D-4B1E-9A6C-2D4F8E1B3A57}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher=Judox
AppPublisherURL=https://github.com/JudoxYT/Tapr
AppSupportURL=https://github.com/JudoxYT/Tapr/issues
AppUpdatesURL=https://github.com/JudoxYT/Tapr/releases
VersionInfoVersion={#MyAppVersion}
VersionInfoDescription=Tapr installer

; Installeert per gebruiker (geen beheerdersrechten nodig), net als Discord en VS Code
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
DisableReadyPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0

; Tapr afsluiten als hij draait (nodig bij updates)
CloseApplications=force
RestartApplications=no

OutputDir=..\dist
OutputBaseFilename=Tapr-Setup-v{#MyAppVersion}
Compression=lzma2/ultra64
SolidCompression=yes
LZMANumBlockThreads=4

WizardStyle=modern
WizardSizePercent=100
SetupIconFile=..\assets\icon.ico
WizardImageFile=..\assets\installer\wizard-large.bmp,..\assets\installer\wizard-large@2x.bmp
WizardSmallImageFile=..\assets\installer\wizard-small.bmp,..\assets\installer\wizard-small@2x.bmp
UninstallDisplayIcon={app}\{#MyAppExe}
UninstallDisplayName={#MyAppName}

[Languages]
Name: "dutch"; MessagesFile: "compiler:Languages\Dutch.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Oude bibliotheken opruimen bij een update
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\Tapr\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; AppUserModelID: "{#MyAppId}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; AppUserModelID: "{#MyAppId}"; Tasks: desktopicon

[Run]
; Na een normale installatie: vinkje "Tapr starten"
Filename: "{app}\{#MyAppExe}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent
; Na een stille update vanuit de app: Tapr meteen weer starten
Filename: "{app}\{#MyAppExe}"; Flags: nowait; Check: WizardSilent

[UninstallDelete]
; ffmpeg en yt-dlp-updates (instellingen in %APPDATA%\Tapr blijven bewaard)
Type: filesandordirs; Name: "{localappdata}\Tapr"
