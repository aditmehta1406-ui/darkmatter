param(
    [int]$Port = 8443,
    [string]$BindHost = "0.0.0.0"
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$CertPath = Join-Path $RepoRoot "deploy\certs\out\darkmatter-server.crt"
$KeyPath = Join-Path $RepoRoot "deploy\certs\out\darkmatter-server.key"

if (-not (Test-Path $CertPath) -or -not (Test-Path $KeyPath)) {
    throw "TLS certificate not found at $CertPath. Run deploy\certs\generate-local-certs.ps1 first."
}

$FrontendDist = Join-Path $RepoRoot "frontend\dist\index.html"
if (-not (Test-Path $FrontendDist)) {
    Write-Host "Building frontend production bundle..."
    Push-Location (Join-Path $RepoRoot "frontend")
    npm run build
    Pop-Location
}

$PythonExe = Join-Path $RepoRoot "backend\.venv\Scripts\python.exe"
Push-Location (Join-Path $RepoRoot "backend")
Write-Host "Starting DARKMATTER HTTPS Server on https://${BindHost}:${Port}"
& $PythonExe -m uvicorn app.main:app --host $BindHost --port $Port --ssl-certfile $CertPath --ssl-keyfile $KeyPath
Pop-Location
