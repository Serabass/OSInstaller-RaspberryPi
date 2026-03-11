# Run Install Appliance API locally (e.g. on dev machine or RPi)
# Port 80 may require admin on Windows; use PORT=8080 for non-admin.
# On RPi: install deps, set INSTALL_APPLIANCE_DATA, then: python -m uvicorn install_appliance.main:app --host 0.0.0.0 --port 80

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$dataRoot = if ($env:INSTALL_APPLIANCE_DATA) { $env:INSTALL_APPLIANCE_DATA } else { Join-Path $root "data" }
$port = if ($env:INSTALL_APPLIANCE_PORT) { $env:INSTALL_APPLIANCE_PORT } else { "8080" }

New-Item -ItemType Directory -Force -Path (Join-Path $dataRoot "isos"), (Join-Path $dataRoot "profiles"), (Join-Path $dataRoot "export"), (Join-Path $dataRoot "cache") | Out-Null
$env:INSTALL_APPLIANCE_DATA = $dataRoot
$env:INSTALL_APPLIANCE_PORT = $port
$env:PYTHONPATH = (Join-Path $root "src")
Set-Location $root
Write-Host "Data root: $dataRoot, Port: $port"
python -m uvicorn install_appliance.main:app --host 0.0.0.0 --port $port
