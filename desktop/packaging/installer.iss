; Installateur Windows NEMESIS (Inno Setup 6+).
; Compilation : ISCC.exe packaging\installer.iss  (ou via packaging\build.ps1)
; Sortie : desktop\dist\nemesis-setup-<version>.exe
;
; Installation par utilisateur (aucun droit administrateur requis) dans
; %LOCALAPPDATA%\Programs\NEMESIS. Les données personnelles restent dans
; %LOCALAPPDATA%\NEMESIS et ne sont jamais supprimées par la désinstallation.

#ifndef MyAppVersion
  #define MyAppVersion "1.3.2"
#endif
; Nom et identifiant modifiables pour essayer l'installateur sans toucher à la vraie application.
#ifndef MyAppName
  #define MyAppName "NEMESIS"
#endif
#ifndef MyAppId
  #define MyAppId "{B6D4E3B5-2C6A-4A6F-9F0B-6E8D5A2F7C31}"
#endif
#define MyAppPublisher "Projet NEMESIS (open source AGPL-3.0)"
#define MyAppExeName "NEMESIS.exe"
#define MyAppURL "https://www.gnu.org/licenses/agpl-3.0.html"

[Setup]
AppId={{#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
VersionInfoVersion={#MyAppVersion}
VersionInfoProductName={#MyAppName}
VersionInfoDescription={#MyAppName} — assistant Windows local-first
VersionInfoCompany={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
DisableReadyPage=no
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir=..\dist
OutputBaseFilename=nemesis-setup-{#MyAppVersion}
SetupIconFile=..\assets\nemesis.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
LicenseFile=..\..\LICENSE
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
RestartApplications=no
UsePreviousAppDir=yes
ChangesAssociations=no
SetupLogging=yes

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
french.LaunchApp=Lancer {#MyAppName}
english.LaunchApp=Launch {#MyAppName}
french.AutoStart=Démarrer {#MyAppName} automatiquement à l'ouverture de session
english.AutoStart=Start {#MyAppName} automatically when signing in
french.AutoStartHint=Facultatif — démarre NEMESIS à l'ouverture de ta session Windows (sans droits administrateur). Désactivable à tout moment.
english.AutoStartHint=Optional — starts NEMESIS when you sign in to Windows (no administrator rights required). Can be disabled at any time.
french.DesktopIcon=Créer un raccourci sur le Bureau
english.DesktopIcon=Create a desktop shortcut
french.UserDataNote=Tes données locales (%LOCALAPPDATA%\NEMESIS) ne sont pas supprimées lors de la désinstallation.
english.UserDataNote=Your local data (%LOCALAPPDATA%\NEMESIS) is not removed during uninstallation.

[Tasks]
Name: "desktopicon"; Description: "{cm:DesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: checkedonce
Name: "autostart"; Description: "{cm:AutoStart}"; GroupDescription: "{cm:AutoStartHint}"; Flags: unchecked

[Files]
Source: "..\dist\NEMESIS\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

; L'espace admin s'ouvre depuis les Réglages : l'ancien raccourci séparé est retiré.
[InstallDelete]
Type: files; Name: "{group}\{#MyAppName} ADMIN.lnk"

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Comment: "{#MyAppName} — assistant local-first"
Name: "{group}\Désinstaller {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Comment: "{#MyAppName} — assistant local-first"; Tasks: desktopicon

; Même mécanisme que le réglage « Démarrage automatique » de l'application
; (valeur HKCU\...\Run nommée NEMESIS). Une mise à jour silencieuse n'y touche pas : le choix fait
; dans l'application est gardé. La désinstallation la retire (voir CurUninstallStepChanged).
[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "{#MyAppName}"; ValueData: """{app}\{#MyAppExeName}"" --autostart-start"; Tasks: autostart; Check: not SilentUpdate

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchApp}"; Flags: nowait postinstall skipifsilent
; Mise à jour lancée par NEMESIS 1.2.x. Depuis la 1.3.0, la fenêtre de mise à jour rouvre l'application.
Filename: "{app}\{#MyAppExeName}"; Flags: nowait runasoriginaluser; Check: RelaunchRequested

[Code]
var
  AlreadyInstalled: Boolean;

function InitializeSetup: Boolean;
begin
  AlreadyInstalled := RegKeyExists(HKA, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#MyAppId}_is1');
  Result := True;
end;

function SilentUpdate: Boolean;
begin
  Result := WizardSilent and AlreadyInstalled;
end;

{ Retire le démarrage automatique, même s'il a été activé depuis l'application,
  mais seulement s'il lance bien cette installation. }
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Command: String;
begin
  if CurUninstallStep <> usPostUninstall then
    Exit;
  if RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', '{#MyAppName}', Command)
    and (Pos(Lowercase(ExpandConstant('{app}\')), Lowercase(Command)) > 0) then
    RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', '{#MyAppName}');
end;

function RelaunchRequested: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:RELAUNCH|0}') = '1');
end;

[UninstallDelete]
Type: files; Name: "{app}\*.log"

[Messages]
french.FinishedLabel={#MyAppName} est installé sur ton ordinateur.%n%nTes fichiers, règles et journaux restent stockés localement dans %LOCALAPPDATA%\NEMESIS. Aucun compte ni serveur n'est nécessaire.%n%nClique sur Terminer pour lancer {#MyAppName}.
