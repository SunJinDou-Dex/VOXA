; ============================================================================
;  VOXA – Inno Setup script (Inno Setup 7)
;
;  Two variants (release.bat creates both):
;    Web installer (default):  Installer\Voxa-<version>-Setup.exe
;        contains only the program; setup downloads the selected offline voices from
;        sunjindou.de during installation (SHA-256 checked) and extracts them.
;        tools\voice_packs.py creates the packs in Installer\VoicePacks\v1\ –
;        these files must be available under VoxaDownloadBase on the website.
;    Offline installer (/DOFFLINE):  Installer\Voxa-<version>-Setup-Offline.exe – everything included.
;
;  Setup languages: the 14 VOXA languages. The language dialog is always shown, with the
;  Windows display language preselected; VOXA later starts in the language chosen here.
;  Texts: build\installer_texts.iss and build\license\<code>.txt (tools\installer_texts.py).
;
;  Source:   Release\  (created by release.bat)
;  Version and publisher come from Release\Voxa.exe (VOXA.py → pyinstaller.spec → EXE),
;  so the EXE and the installer always carry the same details.
; ============================================================================

#if Ver < EncodeVer(7, 0, 0)
  #error "Inno Setup 7 is required (https://jrsoftware.org/isdl.php)"
#endif
#define MyAppName      "Voxa"
#define MyAppExeName   "Voxa.exe"
#define MyAppSource    "Release"
#define MyAppExe       AddBackslash(SourcePath) + MyAppSource + "\" + MyAppExeName
#if !FileExists(MyAppExe)
  #error "Release\Voxa.exe is missing – run release.bat first"
#endif
#define MyAppVersion   GetFileProductVersionString(MyAppExe)
#define MyAppPublisher GetFileCompanyString(MyAppExe)
#define MyAppUserModelID "SunJinDou.VOXA"
#define MyAppURL       "https://sunjindou.de"
#define MyAppContact   "info@sunjindou.de"
#ifndef VoxaDownloadBase
  ; address of the voice packs (with / at the end); for tests: ISCC /DVoxaDownloadBase=http://127.0.0.1:8765/
  #define VoxaDownloadBase "https://sunjindou.de/voxa/voices/v1/"
#endif
#define TextsInclude AddBackslash(SourcePath) + "build\installer_texts.iss"
#if !FileExists(TextsInclude)
  #error "build\installer_texts.iss is missing – release.bat creates it (tools\installer_texts.py)"
#endif
#ifndef OFFLINE
  #define PacksInclude AddBackslash(SourcePath) + "build\voice_packs.iss"
  #if !FileExists(PacksInclude)
    #error "build\voice_packs.iss is missing – release.bat creates it (tools\voice_packs.py)"
  #endif
#endif

[Setup]
; Stable application ID – NEVER change it, otherwise a later setup will not find the old installation.
AppId={{3A3AD423-D1AF-4EF8-AC14-DF420AFA3DAA}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppContact={#MyAppContact}
AppCopyright=© 2026 {#MyAppPublisher} – GPL-3.0-or-later
VersionInfoVersion={#MyAppVersion}
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppName} Setup
; Installation without administrator rights (for the current user: %LOCALAPPDATA%\Programs\Voxa).
; Users can choose "for all users" in the dialog – then with administrator rights into Program Files.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DefaultDirName={autopf}\{#MyAppName}
DisableDirPage=no
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
UsePreviousAppDir=yes
; 64-bit Windows 10/11 only (Python 3.14 and ONNX Runtime require it)
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName} {#MyAppVersion}
OutputDir=Installer
#ifdef OFFLINE
OutputBaseFilename=Voxa-{#MyAppVersion}-Setup-Offline
; the voices (ONNX models) hardly compress: fast compression, not solid
Compression=lzma2/fast
SolidCompression=no
#else
OutputBaseFilename=Voxa-{#MyAppVersion}-Setup
Compression=lzma2/max
SolidCompression=yes
; the voice packs are ZIP archives – extracting them needs the full 7-Zip support
ArchiveExtraction=full
#endif
; only needed from 4.2 GB of compressed data (offline variant approx. 3.3 GB)
DiskSpanning=no
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
SetupLogging=yes
; always ask for the setup language; the Windows display language is preselected
ShowLanguageDialog=yes
LanguageDetectionMethod=uilanguage

[Languages]
; the 14 VOXA languages; each with a licence page (short summary in that language + English GPL text)
Name: "en"; MessagesFile: "compiler:Default.isl"; LicenseFile: "build\license\en.txt"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"; LicenseFile: "build\license\de.txt"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"; LicenseFile: "build\license\fr.txt"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"; LicenseFile: "build\license\es.txt"
Name: "it"; MessagesFile: "compiler:Languages\Italian.isl"; LicenseFile: "build\license\it.txt"
Name: "pt"; MessagesFile: "compiler:Languages\Portuguese.isl"; LicenseFile: "build\license\pt.txt"
Name: "nl"; MessagesFile: "compiler:Languages\Dutch.isl"; LicenseFile: "build\license\nl.txt"
Name: "pl"; MessagesFile: "compiler:Languages\Polish.isl"; LicenseFile: "build\license\pl.txt"
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"; LicenseFile: "build\license\ru.txt"
Name: "tr"; MessagesFile: "compiler:Languages\Turkish.isl"; LicenseFile: "build\license\tr.txt"
Name: "zh"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"; LicenseFile: "build\license\zh.txt"
Name: "ja"; MessagesFile: "compiler:Languages\Japanese.isl"; LicenseFile: "build\license\ja.txt"
Name: "ko"; MessagesFile: "compiler:Languages\Korean.isl"; LicenseFile: "build\license\ko.txt"
Name: "ar"; MessagesFile: "compiler:Languages\Arabic.isl"; LicenseFile: "build\license\ar.txt"

#include TextsInclude

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; on updates replace the old Python runtime completely (prevents leftovers of old package versions).
; Only if VOXA is already installed in the chosen folder: a first installation into an existing
; folder (e.g. "Documents") must never delete anything there. The entries for the German folder
; names of the pre-release versions ("Bilder", "stimmen" …) were removed for the same reason.
Type: filesandordirs; Name: "{app}\_internal"; Check: IsVoxaUpdate

[Files]
#ifdef OFFLINE
Source: "{#MyAppSource}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
#else
; program without voices – they come as packs from the internet (see the #include before [Code])
Source: "{#MyAppSource}\*"; DestDir: "{app}"; Excludes: "\voices\*"; Flags: ignoreversion recursesubdirs createallsubdirs
#endif

[Registry]
; VOXA starts in the language chosen in the installer (read once, on the first start)
Root: HKCU; Subkey: "Software\SunJinDou\VOXA"; ValueType: string; ValueName: "Language"; ValueData: "{language}"; Flags: uninsdeletekey

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; AppUserModelID: "{#MyAppUserModelID}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; AppUserModelID: "{#MyAppUserModelID}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; downloaded voice packs in the program folder (the data folder %LOCALAPPDATA%\Voxa stays, see [Code]).
; Only what the packs contain – a "voices" folder with other files that existed before the
; installation is not emptied.
Type: files; Name: "{app}\voices\*.onnx"
Type: files; Name: "{app}\voices\*.onnx.json"
Type: filesandordirs; Name: "{app}\voices\kokoro"
Type: filesandordirs; Name: "{app}\voices\g2pW"
Type: filesandordirs; Name: "{app}\voices\hf-cache"
Type: filesandordirs; Name: "{app}\voices\.packs"
Type: dirifempty; Name: "{app}\voices"

#ifndef OFFLINE
; voice packs: [Types], [Components], [Files] (download), [InstallDelete]
#include PacksInclude
#endif

[Code]
// Note page on the Edge voices (unofficial – private, non-commercial use only), after the voice selection
procedure InitializeWizard;
begin
  CreateOutputMsgPage(wpSelectComponents, CustomMessage('EdgeTitle'), CustomMessage('EdgeSubtitle'),
    CustomMessage('EdgeText'));
end;

// Does the chosen folder already contain VOXA? Only then may setup delete old program parts there.
function IsVoxaUpdate: Boolean;
begin
  Result := FileExists(ExpandConstant('{app}\{#MyAppExeName}'));
end;

// Voice pack already installed? Then do not download it again on updates.
function PackMissing(const Id: String): Boolean;
begin
  Result := not FileExists(ExpandConstant('{app}\voices\.packs\') + Id);
end;

// User data is kept on updates. On uninstall the user is asked (default: keep).
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    DataDir := ExpandConstant('{localappdata}\Voxa');
    if DirExists(DataDir) and (not UninstallSilent) then
      if MsgBox(FmtMessage(CustomMessage('DeleteUserData'), [DataDir]),
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(DataDir, True, True, True);
  end;
end;
