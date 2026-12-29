; Built with Inno Setup. Install per user so the updater can write without admin rights.
[Setup]
AppId={{A8F02656-A622-4D02-9CAB-851691B47EB4}
AppName=Terres Perdues
AppVersion={#Version}
AppPublisher=Terres Perdues
AppPublisherURL=https://github.com/Terres-Perdues/Client-Terres-Perdues
DefaultDirName={localappdata}\Terres Perdues
DefaultGroupName=Terres Perdues
PrivilegesRequired=lowest
OutputBaseFilename=01-Installer-Terres-Perdues
SetupIconFile=TerresPerdues.ico
UninstallDisplayIcon={app}\Terres Perdues - Lanceur.exe
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
DisableProgramGroupPage=yes
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "Créer un raccourci sur le Bureau"; GroupDescription: "Raccourcis supplémentaires :"

[Files]
Source: "{#LauncherExe}"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#GameSource}\*"; DestDir: "{app}\Game"; Excludes: "settings.json,CUO\settings.json,ClassicUO\settings.json,Uo.cfg,Uomax.cfg,Uoreg.cfg,Uoupg.cfg"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#GameSource}\settings.json"; DestDir: "{app}\Game"; Flags: onlyifdoesntexist uninsneveruninstall
Source: "{#GameSource}\CUO\settings.json"; DestDir: "{app}\Game\CUO"; Flags: onlyifdoesntexist uninsneveruninstall skipifsourcedoesntexist
Source: "{#GameSource}\ClassicUO\settings.json"; DestDir: "{app}\Game\ClassicUO"; Flags: onlyifdoesntexist uninsneveruninstall skipifsourcedoesntexist
Source: "{#GameSource}\Uo.cfg"; DestDir: "{app}\Game"; Flags: onlyifdoesntexist uninsneveruninstall skipifsourcedoesntexist
Source: "{#GameSource}\Uomax.cfg"; DestDir: "{app}\Game"; Flags: onlyifdoesntexist uninsneveruninstall skipifsourcedoesntexist
Source: "{#GameSource}\Uoreg.cfg"; DestDir: "{app}\Game"; Flags: onlyifdoesntexist uninsneveruninstall skipifsourcedoesntexist
Source: "{#GameSource}\Uoupg.cfg"; DestDir: "{app}\Game"; Flags: onlyifdoesntexist uninsneveruninstall skipifsourcedoesntexist

[Icons]
Name: "{group}\Jouer à Terres Perdues"; Filename: "{app}\Terres Perdues - Lanceur.exe"; WorkingDir: "{app}"
Name: "{userdesktop}\Terres Perdues"; Filename: "{app}\Terres Perdues - Lanceur.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\Terres Perdues - Lanceur.exe"; Description: "Lancer Terres Perdues"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: files; Name: "{app}\launcher.log"

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep = usPostUninstall) and not UninstallSilent then
    if MsgBox('Supprimer également les fichiers restants, mises à jour et profils locaux du jeu ?', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
    begin
      DelTree(ExpandConstant('{app}\Game'), True, True, True);
      DelTree(ExpandConstant('{app}\Game.previous'), True, True, True);
    end;
end;
