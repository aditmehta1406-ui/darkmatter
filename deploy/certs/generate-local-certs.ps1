param(
    [string]$LanIp = "",
    [string]$Hostname = $env:COMPUTERNAME
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$PythonExe = Join-Path $RepoRoot "backend\.venv\Scripts\python.exe"
$OutDir = Join-Path $PSScriptRoot "out"

if (-not $LanIp) {
    $LanIp = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -ne "127.0.0.1" -and $_.PrefixOrigin -ne "WellKnown" } | Select-Object -First 1 -ExpandProperty IPAddress)
}

$Hosts = @($Hostname)
if ($LanIp) { $Hosts += $LanIp }

Write-Host "Generating local Root CA and TLS certificate for: $($Hosts -join ', ')"
& $PythonExe (Join-Path $PSScriptRoot "generate_certs.py") --out-dir $OutDir --hosts @Hosts
if ($LASTEXITCODE -ne 0) { throw "Certificate generation failed." }

Write-Host ""
Write-Host "Next steps:"
Write-Host "1. On Computer A (Server) & Computer B (Endpoint), import $OutDir\darkmatter-root-ca.cer into Trusted Root Certification Authorities:"
Write-Host "   Import-Certificate -FilePath '$OutDir\darkmatter-root-ca.cer' -CertStoreLocation 'Cert:\LocalMachine\Root'"
Write-Host "2. Or copy the SHA-256 thumbprint from $OutDir\server_thumbprint.txt into the Desktop Agent setup."
