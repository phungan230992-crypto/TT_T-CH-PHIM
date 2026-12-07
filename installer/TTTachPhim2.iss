#define AppVer GetEnv("APP_VERSION")
[Setup]
AppId={{6E7D2C1A-4B3F-4A8E-9F21-5D7A2C9B1E40}}
AppName=TT Tach Phim 2
AppVersion={#AppVer}
AppPublisher=In Tien Thang - Chi nhanh Nam Dinh
DefaultDirName={localappdata}\Programs\TT_Tach_Phim_2
DefaultGroupName=TT Tach Phim 2
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=TT_Tach_Phim_2_Setup_{#AppVer}
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\TT_Tach_Phim_2.exe

[Files]
Source: "..\dist\TT_Tach_Phim_2.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\tachphim2\HUONG_DAN.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\TT Tach Phim 2"; Filename: "{app}\TT_Tach_Phim_2.exe"
Name: "{autodesktop}\TT Tach Phim 2"; Filename: "{app}\TT_Tach_Phim_2.exe"

[Registry]
Root: HKCU; Subkey: "Software\Classes\.ttp"; ValueType: string; ValueData: "TTTachPhim2.Project"; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\TTTachPhim2.Project\shell\open\command"; ValueType: string; ValueData: """{app}\TT_Tach_Phim_2.exe"" ""%1"""; Flags: uninsdeletekey

[Run]
Filename: "{app}\TT_Tach_Phim_2.exe"; Description: "Mo TT Tach Phim 2"; Flags: nowait postinstall skipifsilent
