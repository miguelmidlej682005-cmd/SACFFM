; Instalador do SACFFM (Inno Setup 6.4 ou mais novo).
; Normalmente chamado pelo build.ps1, que passa os caminhos:
;   ISCC.exe /DDistDir=...\dist\SACFFM /DAssetsDir=...\build_assets SACFFM.iss
; Para assinar o instalador e o desinstalador, defina uma ferramenta de
; assinatura "assinar" no Inno (Tools > Configure Sign Tools) e passe /DAssinar.

#define MyAppName "SACFFM"
#ifndef MyAppVersion
  #define MyAppVersion "1.0.1"
#endif
#define MyAppPublisher "LPP - ITA (Miguel Midlej Cardoso Ferreira)"
#define MyAppExeName "SACFFM.exe"
#ifndef DistDir
  #define DistDir "dist\SACFFM"
#endif
#ifndef AssetsDir
  #define AssetsDir "build_assets"
#endif
#ifndef OutDir
  #define OutDir "saida"
#endif

[Setup]
; Mesmo AppId do instalador antigo: instalar por cima atualiza em vez de duplicar.
AppId={{6DDD0288-4E9D-46EC-9731-001F4EDA8B80}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppCopyright=Copyright (c) 2026 Miguel Midlej Cardoso Ferreira - Licenca MIT
VersionInfoVersion={#MyAppVersion}
VersionInfoDescription=Instalador do {#MyAppName}
; Instala so para o usuario atual, sem pedir administrador (a maioria dos
; computadores de laboratorio bloqueia o UAC). O usuario pode escolher
; "todos os usuarios" na primeira tela se tiver permissao.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName} {#MyAppVersion}
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#OutDir}
OutputBaseFilename=SACFFM_{#MyAppVersion}_instalador
SetupIconFile={#AssetsDir}\sacffm.ico
WizardImageFile={#AssetsDir}\wizard_grande.bmp,{#AssetsDir}\wizard_grande_2x.bmp
WizardSmallImageFile={#AssetsDir}\wizard_pequena.bmp,{#AssetsDir}\wizard_pequena_2x.bmp
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
CloseApplications=yes
#ifdef Assinar
SignTool=assinar
SignedUninstaller=yes
#endif

[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#DistDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "LEIA-ME_instalador.txt"; DestDir: "{app}"; Flags: ignoreversion isreadme

[InstallDelete]
; limpa restos de uma versao anterior (o instalador antigo usava main.exe)
Type: files; Name: "{app}\main.exe"
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
