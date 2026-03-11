# Start prox-server stack on Windows: nginx cache + builder.
# Builder URL for Raspberry UI: http://<this-pc-ip>:8081 (e.g. http://192.168.88.3:8081)
# Cache (optional): http://<this-pc-ip>:9091/iso/proxmox-ve_9.1-1.iso
$ErrorActionPreference = "Stop"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $scriptDir

$dirs = @(
  "data\cache",
  "data\cache\tmp",
  "data\built",
  "data\base"
)
foreach ($d in $dirs) {
  if (-not (Test-Path $d)) {
    New-Item -ItemType Directory -Path $d -Force | Out-Null
    Write-Host "Created $d"
  }
}

docker compose up -d
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "Builder: http://localhost:8081 (or http://$(hostname):8081)"
Write-Host "Cache:   http://localhost:9091"
