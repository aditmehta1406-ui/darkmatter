#Requires -RunAsAdministrator
param(
    [string]$InstallDir = "C:\Program Files\DARKMATTER\Endpoint",
    [string]$RootCaPath = ""
)

$ErrorActionPreference = "Stop"
$ServiceName = "DarkMatterEndpointService"
$PackageRoot = $PSScriptRoot
$ServiceSrc = Join-Path $PackageRoot "service"
$DesktopSrc = Join-Path $PackageRoot "desktop"

if (-not (Test-Path $ServiceSrc) -or -not (Test-Path $DesktopSrc)) {
    throw "Missing 'service' or 'desktop' folder alongside install-endpoint.ps1. Run build-endpoint-dist.ps1 first."
}

# Stop existing service if upgrading
$Existing = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
if ($Existing) {
    Write-Host "Stopping existing $ServiceName for upgrade..."
    Stop-Service -Name $ServiceName -Force -ErrorAction SilentlyContinue
    sc.exe delete $ServiceName | Out-Null
    Start-Sleep -Seconds 2
}

# Optional Root CA trust import for local HTTPS
if (-not $RootCaPath) {
    $DefaultCa = Join-Path $PackageRoot "darkmatter-root-ca.cer"
    if (Test-Path $DefaultCa) { $RootCaPath = $DefaultCa }
}
if ($RootCaPath -and (Test-Path $RootCaPath)) {
    Write-Host "Importing DARKMATTER Local Root CA into Trusted Root Certification Authorities..."
    Import-Certificate -FilePath $RootCaPath -CertStoreLocation "Cert:\LocalMachine\Root" | Out-Null
}

# Copy binaries
$TargetService = Join-Path $InstallDir "service"
$TargetDesktop = Join-Path $InstallDir "desktop"
New-Item -ItemType Directory -Force -Path $TargetService, $TargetDesktop | Out-Null
Copy-Item -Path "$ServiceSrc\*" -Destination $TargetService -Recurse -Force
Copy-Item -Path "$DesktopSrc\*" -Destination $TargetDesktop -Recurse -Force

$ServiceExe = Join-Path $TargetService "DarkMatter.Endpoint.Service.exe"
$DesktopExe = Join-Path $TargetDesktop "DarkMatter.Endpoint.Desktop.exe"

Write-Host "Installing Windows Service $ServiceName..."
sc.exe create $ServiceName binPath= "`"$ServiceExe`"" start= auto DisplayName= "DARKMATTER Endpoint Monitoring Service" | Out-Null
sc.exe description $ServiceName "Collects authorized DARKMATTER endpoint metadata telemetry and syncs securely with the local DARKMATTER server." | Out-Null
sc.exe failure $ServiceName reset= 86400 actions= restart/5000/restart/15000/restart/30000 | Out-Null
Start-Service -Name $ServiceName

# Create Start Menu shortcut for desktop application
$StartMenu = Join-Path $env:ProgramData "Microsoft\Windows\Start Menu\Programs"
$Shell = New-Object -ComObject WScript.Shell
$Shortcut = $Shell.CreateShortcut((Join-Path $StartMenu "DARKMATTER Endpoint Agent.lnk"))
$Shortcut.TargetPath = $DesktopExe
$Shortcut.WorkingDirectory = $TargetDesktop
$Shortcut.Save()

Write-Host "DARKMATTER Endpoint Service and Desktop App installed successfully."
Write-Host "Launch 'DARKMATTER Endpoint Agent' from the Start Menu to complete enrollment."
