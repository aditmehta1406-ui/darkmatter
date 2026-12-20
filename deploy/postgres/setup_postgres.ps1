param(
    [string]$PgHost = "localhost",
    [int]$PgPort = 5432,
    [string]$SuperUser = "postgres",
    [string]$DbName = "darkmatter",
    [string]$DbUser = "darkmatter",
    [string]$DbPassword = ""
)

$ErrorActionPreference = "Stop"
if (-not $DbPassword) {
    $Secure = Read-Host "Enter password to assign to PostgreSQL role '$DbUser'" -AsSecureString
    $BSTR = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($Secure)
    $DbPassword = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($BSTR)
}

if ([string]::IsNullOrWhiteSpace($DbPassword)) {
    throw "Database password cannot be empty."
}

$SqlCreateRole = "DO `$`$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '$DbUser') THEN CREATE ROLE $DbUser WITH LOGIN PASSWORD '$DbPassword'; END IF; END `$`$;"
psql -h $PgHost -p $PgPort -U $SuperUser -d postgres -c $SqlCreateRole

$Exists = psql -h $PgHost -p $PgPort -U $SuperUser -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='$DbName';"
if ($Exists -ne "1") {
    psql -h $PgHost -p $PgPort -U $SuperUser -d postgres -c "CREATE DATABASE $DbName OWNER $DbUser;"
}

Write-Host "PostgreSQL database '$DbName' and role '$DbUser' are ready."
Write-Host "Set in .env:"
Write-Host "DARKMATTER_DATABASE_URL=postgresql+psycopg://${DbUser}:<your-password>@${PgHost}:${PgPort}/${DbName}"
