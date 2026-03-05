; =============================================================================
; Email Attachment Processor — Inno Setup Installer Script
; =============================================================================
; Prerequisites: Build the .exe first with build.bat
; Then compile this with Inno Setup: https://jrsoftware.org/isinfo.php
;   iscc installer.iss
; =============================================================================

[Setup]
AppName=Email Attachment Processor
AppVersion=1.0.0
AppPublisher=Faitality
DefaultDirName={autopf}\EmailProcessor
DefaultGroupName=Email Processor
UninstallDisplayIcon={app}\EmailProcessor.exe
OutputDir=installer_output
OutputBaseFilename=EmailProcessor_Setup
Compression=lzma2
SolidCompression=yes
SetupIconFile=
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Files]
Source: "dist\EmailProcessor.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Email Processor"; Filename: "{app}\EmailProcessor.exe"
Name: "{autodesktop}\Email Processor"; Filename: "{app}\EmailProcessor.exe"; Tasks: desktopicon
Name: "{userstartup}\Email Processor"; Filename: "{app}\EmailProcessor.exe"; Tasks: startupicon

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional shortcuts:"
Name: "startupicon"; Description: "Start with &Windows"; GroupDescription: "Additional shortcuts:"

[Run]
Filename: "{app}\EmailProcessor.exe"; Description: "Launch Email Processor"; Flags: nowait postinstall skipifsilent
