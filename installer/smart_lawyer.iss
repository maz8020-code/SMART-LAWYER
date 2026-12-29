; SMART LAWYER – المحامي الذكي v1.0.0 Windows 64-bit Installer (Inno Setup 6)
#define MyAppName "SMART LAWYER"
#define MyAppVersion "2.1.0"
#define MyAppPublisher "SMART LAWYER Legal Tech"
#define MyAppExeName "SmartLawyerBackend.exe"

[Setup]
AppId={{8F9D4A12-3B61-4E9C-A7F1-5C9012E48B10}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\SMART LAWYER
DefaultGroupName=SMART LAWYER
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
LicenseFile=..\LICENSE
OutputDir=..\dist_installer
OutputBaseFilename=SMART-LAWYER-{#MyAppVersion}-win64-setup
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist_bundle\SmartLawyerBackend\*"; DestDir: "{app}\backend"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\dist_bundle\device-helper\*"; DestDir: "{app}\device-helper"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\documentation\*"; DestDir: "{app}\documentation"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\scripts\run_smart_lawyer.ps1"; DestDir: "{app}\scripts"; Flags: ignoreversion
Source: "..\scripts\enable_office_lan_firewall.ps1"; DestDir: "{app}\scripts"; Flags: ignoreversion
Source: "..\scripts\smart_lawyer_tray_notifier.ps1"; DestDir: "{app}\scripts"; Flags: ignoreversion

[Icons]
Name: "{group}\SMART LAWYER"; Filename: "{app}\backend\{#MyAppExeName}"
Name: "{group}\دليل المستخدم (User Guide)"; Filename: "{app}\documentation\USER_GUIDE_AR.md"
Name: "{autodesktop}\SMART LAWYER"; Filename: "{app}\backend\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\backend\{#MyAppExeName}"; Description: "تشغيل SMART LAWYER – المحامي الذكي"; Flags: nowait postinstall skipifsilent
