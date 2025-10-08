[Setup]
AppName=MasFlix
AppVersion=3.0
; Install per-utente: niente UAC e niente Program Files
PrivilegesRequired=lowest
DefaultDirName={localappdata}\MasFlix

DefaultGroupName=MasFlix
UninstallDisplayIcon={app}\MasFlix.exe
OutputDir=.
OutputBaseFilename=Setup_MasFlix
SetupIconFile=MasFlix.ico
Compression=lzma
SolidCompression=yes
WizardImageFile=Images\logo.bmp
WizardSmallImageFile=Images\Loghetto.bmp

[Languages]
Name: "italian"; MessagesFile: "compiler:Languages\Italian.isl"

[Files]
Source: "MasFlix.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "MasFlix.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "_internal\*"; DestDir: "{app}\_internal"; Flags: recursesubdirs ignoreversion

[Icons]
; Per-utente: niente {commondesktop} (richiede admin). Usa {userdesktop}.
Name: "{userdesktop}\MasFlix"; Filename: "{app}\MasFlix.exe"; IconFilename: "{app}\MasFlix.ico"
Name: "{group}\MasFlix";      Filename: "{app}\MasFlix.exe"; IconFilename: "{app}\MasFlix.ico"

[Run]
Filename: "{app}\MasFlix.exe"; Description: "Avvia MasFlix"; Flags: nowait postinstall skipifsilent
