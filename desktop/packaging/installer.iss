; Inno Setup script for MacroDeck.
;
; Build the app first, then compile this:
;   powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
;   iscc packaging\installer.iss
;
; Produces dist\installer\MacroDeck-Setup-0.1.0.exe
;
; Inno Setup 6 is required: https://jrsoftware.org/isdl.php

#define AppName "MacroDeck"
; Overridden by the build scripts with /DAppVersion=<VERSION>, so the installer
; version always matches the app. The fallback only applies to a manual iscc run.
#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif
#define AppPublisher "MacroDeck"
#define AppExe "MacroDeck.exe"

; Stable across releases so upgrades replace rather than stack.
#define AppId "{{8F3C1D42-7A6B-4E19-9C2D-5B0E7A4F1C83}"

[Setup]
AppId={#AppId}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
; Per-user install: no UAC prompt, no admin rights, no Program Files.
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
DisableReadyPage=yes
OutputDir=..\dist\installer
OutputBaseFilename={#AppName}-Setup-{#AppVersion}
SetupIconFile=MacroDeck.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
; lowest = install for the current user only, so Windows never asks for
; administrator approval. This is the whole point: double-click, Next, done.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=commandline
MinVersion=10.0

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
; The PyInstaller COLLECT output is a folder, so copy it whole.
Source: "..\dist\MacroDeck\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; GPLv3 requires the licence text to travel with the binary.
Source: "..\..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\THIRD-PARTY-NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\LICENSES\*"; DestDir: "{app}\LICENSES"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[Code]
// HIDMaestro provides the virtual gamepad on Windows. Without it the app still
// runs and the deck still works, but controller output is unavailable, so warn
// rather than block the install. Checked per-user and machine-wide because it
// can be installed either way.
function HidMaestroInRoot(Root: Integer): Boolean;
var
  Names: TArrayOfString;
  I: Integer;
begin
  Result := False;
  if RegGetSubkeyNames(Root, 'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall', Names) then
    for I := 0 to GetArrayLength(Names) - 1 do
      if Pos('HIDMaestro', Names[I]) > 0 then
      begin
        Result := True;
        Exit;
      end;
end;

function HidMaestroPresent(): Boolean;
begin
  Result := HidMaestroInRoot(HKCU) or HidMaestroInRoot(HKLM);
end;

procedure InitializeWizard();
begin
  if not HidMaestroPresent() then
    MsgBox('HIDMaestro was not detected.' + #13#10#13#10 +
           'MacroDeck will install and run normally, but virtual gamepad output ' +
           'needs HIDMaestro. See docs\README.md for the download link.',
           mbInformation, MB_OK);
end;
