#define MyAppName "音阶"
#define MyAppVersion "1.1.0"
#define MyAppPublisher "Zihe Liu"
#define MyAppExeName "音阶.exe"

[Setup]
AppId={{A72F3E90-57C1-4C68-A315-79E1A30B5D12}}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={userprograms}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=dist
OutputBaseFilename=音阶-1.1.0-安装版
SetupIconFile=assets\app.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
WizardSizePercent=110
MinVersion=10.0
InfoAfterFile=THIRD_PARTY_NOTICES.txt
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "chinesesimplified"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加任务："

[Files]
Source: "dist\音阶-portable\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "THIRD_PARTY_NOTICES.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "SOURCE.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "licenses\*"; DestDir: "{app}\licenses"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "立即运行音阶"; Flags: nowait postinstall skipifsilent

[Code]
function IsAppInstalled(): Boolean;
var
  UninstallKey, UninstallString: String;
begin
  Result := False;
  UninstallKey := 'Software\Microsoft\Windows\CurrentVersion\Uninstall\' + Chr(123) + 'A72F3E90-57C1-4C68-A315-79E1A30B5D12' + Chr(125) + '_is1';
  if RegQueryStringValue(HKEY_LOCAL_MACHINE, UninstallKey, 'UninstallString', UninstallString) then
    Result := True
  else if RegQueryStringValue(HKEY_CURRENT_USER, UninstallKey, 'UninstallString', UninstallString) then
    Result := True;
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
  if IsAppInstalled() then
    MsgBox('检测到已安装旧版音阶。安装会替换同名文件；如需彻底清理，请先卸载旧版。', mbInformation, MB_OK);
end;
