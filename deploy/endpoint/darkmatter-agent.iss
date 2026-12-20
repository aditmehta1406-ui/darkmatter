; Inno Setup Script for DARKMATTER Endpoint Agent (Windows Service + Desktop App)
; Compile with ISCC.exe after running deploy\endpoint\build-endpoint-dist.ps1

[Setup]
AppName=DARKMATTER Endpoint Agent
AppVersion=1.0.0
AppPublisher=DARKMATTER Governance
DefaultDirName={autopf}\DARKMATTER\Endpoint
DefaultGroupName=DARKMATTER Endpoint Agent
OutputDir=..\..\dist\installer
OutputBaseFilename=DarkMatterEndpointSetup-1.0.0-win64
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64compatible

[Files]
Source: "..\..\dist\endpoint-package\service\*"; DestDir: "{app}\service"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\..\dist\endpoint-package\desktop\*"; DestDir: "{app}\desktop"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\..\dist\endpoint-package\darkmatter-root-ca.cer"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist

[Icons]
Name: "{group}\DARKMATTER Endpoint Agent"; Filename: "{app}\desktop\DarkMatter.Endpoint.Desktop.exe"
Name: "{commondesktop}\DARKMATTER Endpoint Agent"; Filename: "{app}\desktop\DarkMatter.Endpoint.Desktop.exe"

[Run]
Filename: "certutil.exe"; Parameters: "-addstore -f Root ""{app}\darkmatter-root-ca.cer"""; Flags: runhidden; Check: FileExists(ExpandConstant('{app}\darkmatter-root-ca.cer'))
Filename: "sc.exe"; Parameters: "create DarkMatterEndpointService binPath= ""{app}\service\DarkMatter.Endpoint.Service.exe"" start= auto DisplayName= ""DARKMATTER Endpoint Monitoring Service"""; Flags: runhidden
Filename: "sc.exe"; Parameters: "failure DarkMatterEndpointService reset= 86400 actions= restart/5000/restart/15000/restart/30000"; Flags: runhidden
Filename: "sc.exe"; Parameters: "start DarkMatterEndpointService"; Flags: runhidden
Filename: "{app}\desktop\DarkMatter.Endpoint.Desktop.exe"; Description: "Launch DARKMATTER Endpoint Agent"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "sc.exe"; Parameters: "stop DarkMatterEndpointService"; Flags: runhidden
Filename: "sc.exe"; Parameters: "delete DarkMatterEndpointService"; Flags: runhidden
