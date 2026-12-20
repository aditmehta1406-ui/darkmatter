param(
    [switch]$FrameworkDependent
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$OutRoot = Join-Path $RepoRoot "dist\endpoint-package"
$ServiceOut = Join-Path $OutRoot "service"
$DesktopOut = Join-Path $OutRoot "desktop"

if (Test-Path $OutRoot) { Remove-Item -Recurse -Force $OutRoot }
New-Item -ItemType Directory -Force -Path $ServiceOut, $DesktopOut | Out-Null

$ScFlag = if ($FrameworkDependent) { "--no-self-contained" } else { "--self-contained" }

Write-Host "Publishing DarkMatter.Endpoint.Service (win-x64)..."
dotnet publish (Join-Path $RepoRoot "endpoint-agent\DarkMatter.Endpoint.Service\DarkMatter.Endpoint.Service.csproj") `
    -c Release -r win-x64 $ScFlag -p:PublishSingleFile=false -o $ServiceOut
if ($LASTEXITCODE -ne 0) { throw "Service publish failed." }

Write-Host "Publishing DarkMatter.Endpoint.Desktop (win-x64)..."
dotnet publish (Join-Path $RepoRoot "endpoint-agent\DarkMatter.Endpoint.Desktop\DarkMatter.Endpoint.Desktop.csproj") `
    -c Release -r win-x64 $ScFlag -p:PublishSingleFile=false -o $DesktopOut
if ($LASTEXITCODE -ne 0) { throw "Desktop publish failed." }

Copy-Item (Join-Path $PSScriptRoot "install-endpoint.ps1") $OutRoot
Copy-Item (Join-Path $PSScriptRoot "uninstall-endpoint.ps1") $OutRoot
$CaCert = Join-Path $RepoRoot "deploy\certs\out\darkmatter-root-ca.cer"
if (Test-Path $CaCert) { Copy-Item $CaCert $OutRoot }

Write-Host "Endpoint installer package created at: $OutRoot"
