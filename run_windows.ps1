$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

if (Test-Path ".env") {
    Get-Content ".env" | Where-Object {
        $_ -and -not $_.StartsWith("#") -and $_ -match "="
    } | ForEach-Object {
        $key, $value = $_.Split("=", 2)
        [Environment]::SetEnvironmentVariable($key.Trim(), $value.Trim().Trim('"').Trim("'"), "Process")
    }
}

if (-not $env:BROKER_PROVIDER) { $env:BROKER_PROVIDER = "mt5" }
if ($env:BROKER_PROVIDER -ne "mt5") {
    throw "Set BROKER_PROVIDER=mt5 in .env."
}
if (-not $env:MT5_LOGIN -or -not $env:MT5_PASSWORD -or -not $env:MT5_SERVER) {
    throw "MT5_LOGIN, MT5_PASSWORD, and MT5_SERVER must be set."
}

python -c "import MetaTrader5" 2>$null
if ($LASTEXITCODE -ne 0) {
    throw "MetaTrader5 package is unavailable. Install it with: python -m pip install MetaTrader5"
}

Write-Host "Starting native MT5 dry-run smoke cycle..."
python -m src.main --once
