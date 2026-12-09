; Instalador do LaunchPC (Inno Setup 6) - instala só para o usuário atual, sem pedir administrador.
; Compile a partir da raiz do repositório:  iscc installer\instalador.iss
#define AppNome "LaunchPC"
#define AppExe "LaunchPC.exe"
#ifndef AppVersao
  #define AppVersao "1.0.0"
#endif

[Setup]
AppId={{B6E5C0B2-6C1D-4F55-9C57-5A2A0A8D6E11}
AppName={#AppNome}
AppVersion={#AppVersao}
AppPublisher=Hierlys
DefaultDirName={localappdata}\Programs\LauncherControle
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
OutputDir=..\Output
OutputBaseFilename=Instalar_LaunchPC
SetupIconFile=..\assets\icon.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayName={#AppNome}
UninstallDisplayIcon={app}\{#AppExe}
CloseApplications=no

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "startup"; Description: "Iniciar com o Windows (em segundo plano)"; Flags: checkedonce
Name: "desktopicon"; Description: "Criar atalho na Área de Trabalho (Ctrl+Alt+J abre o launcher)"; Flags: checkedonce

[InstallDelete]
; limpa o nome antigo (versões anteriores se chamavam "Launcher do Controle")
Type: files; Name: "{app}\LauncherControle.exe"
Type: files; Name: "{userstartup}\Launcher do Controle.lnk"
Type: files; Name: "{autodesktop}\Launcher do Controle.lnk"
Type: files; Name: "{autoprograms}\Launcher do Controle.lnk"

[Files]
Source: "..\dist\LaunchPC\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppNome}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"
Name: "{autodesktop}\{#AppNome}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Tasks: desktopicon
Name: "{userstartup}\{#AppNome}"; Filename: "{app}\{#AppExe}"; Parameters: "--oculto"; WorkingDir: "{app}"; Tasks: startup

[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -WindowStyle Hidden -Command ""$w=New-Object -ComObject WScript.Shell; $l=$w.CreateShortcut([Environment]::GetFolderPath('Desktop')+'\{#AppNome}.lnk'); $l.Hotkey='CTRL+ALT+J'; $l.Save()"""; Flags: runhidden; Tasks: desktopicon
Filename: "{app}\{#AppExe}"; Description: "Abrir o LaunchPC agora"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/f /im {#AppExe}"; Flags: runhidden; RunOnceId: "FecharLauncher"

[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  R: Integer;
begin
  { fecha o launcher (nome novo e antigo) para poder atualizar os arquivos }
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/f /im {#AppExe}', '', SW_HIDE, ewWaitUntilTerminated, R);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/f /im LauncherControle.exe', '', SW_HIDE, ewWaitUntilTerminated, R);
  Result := '';
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Antigo, Destino: String;
  R: Integer;
begin
  { traz jogos, capas e configurações de uma instalação antiga em C:\Launcher (só na primeira vez) }
  if CurStep = ssPostInstall then
  begin
    Antigo := 'C:\Launcher';
    Destino := ExpandConstant('{app}');
    if DirExists(Antigo) and (not FileExists(Destino + '\jogos.json')) and FileExists(Antigo + '\jogos.json') then
      Exec(ExpandConstant('{cmd}'),
        '/C copy /y "' + Antigo + '\jogos.json" "' + Destino + '\" >nul 2>&1 & ' +
        'copy /y "' + Antigo + '\config.json" "' + Destino + '\" >nul 2>&1 & ' +
        'xcopy "' + Antigo + '\capas" "' + Destino + '\capas\" /e /i /y /q >nul 2>&1',
        '', SW_HIDE, ewWaitUntilTerminated, R);
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    if SuppressibleMsgBox('Apagar também sua lista de jogos, capas, backups e configurações?',
         mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
      DelTree(ExpandConstant('{app}'), True, True, True);
end;
