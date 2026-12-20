#Requires -RunAsAdministrator
param(
    [string]$InstallDir = "C:\Program Files\DARKMATTER\Endpoint",
    [switch]$PurgeLocalData = $false
)

$ErrorActionPreference = "Stop"
$ServiceName = "DarkMatterEndpointService"

$Existing = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
if ($Existing) {
    Stop-Service -Name $ServiceName -Force -ErrorAction SilentlyContinue
    sc.exe delete $ServiceName | Out-Null
    Start-Sleep -Seconds 2
}

$Shortcut = Join-Path $env:ProgramData "Microsoft\Windows\Start Menu\Programs\DARKMATTER Endpoint Agent.lnk"
if (Test-Path $Shortcut) { Remove-Item -Force $Shortcut }

if (Test-Path $InstallDir) { Remove-Item -Recurse -Force $InstallDir }

if ($PurgeLocalData) {
    $AgentData = Join-Path $env:ProgramData "DARKMATTER\Agent"
    if (Test-Path $AgentData) { Remove-Item -Recurse -Force $AgentData }
}

Write-Host "DARKMATTER Endpoint Agent uninstalled."
