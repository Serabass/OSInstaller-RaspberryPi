# Upload to RPi as single tarball (fast), optionally build+run.
# Run from repo root: .\scripts\upload-to-rpi.ps1 [-Build]
# Requires: OpenSSH (ssh, scp). Use SSH key auth.

param(
    [switch]$Build,
    [string]$Rpi = "a@192.168.88.251",
    [string]$Proj = "/home/a/install-appliance-src"
)

$ErrorActionPreference = "Stop"
$repoRoot = $PSScriptRoot | Split-Path -Parent
Set-Location $repoRoot

$staging = Join-Path $env:TEMP "rpi-upload-$(Get-Random)"
$archive = "rpi-upload.tar.gz"

Write-Host "[upload] Staging (no node_modules, no __pycache__)..." -ForegroundColor Cyan
New-Item -ItemType Directory -Path $staging -Force | Out-Null

$null = robocopy "frontend" "$staging\frontend" /E /XD node_modules /NFL /NDL /NJH /NJS /NC /NS
$null = robocopy "src" "$staging\src" /E /XD __pycache__ /NFL /NDL /NJH /NJS /NC /NS
$null = robocopy "config" "$staging\config" /E /NFL /NDL /NJH /NJS /NC /NS
$null = robocopy "scripts" "$staging\scripts" /E /NFL /NDL /NJH /NJS /NC /NS

foreach ($f in @("requirements.txt", "pyproject.toml", "Dockerfile", "docker-compose.raspberry.yml")) {
    if (Test-Path $f) { Copy-Item $f -Destination $staging\ -Force }
}
if (Test-Path ".dockerignore") { Copy-Item ".dockerignore" -Destination $staging\ -Force }

Write-Host "  Creating $archive..."
Push-Location $staging
& tar -czf "$repoRoot\$archive" .
Pop-Location
Remove-Item -Recurse -Force $staging -ErrorAction SilentlyContinue

$sizeMb = [math]::Round((Get-Item "$repoRoot\$archive").Length / 1MB, 2)
Write-Host "  Sending $archive ($sizeMb MB) to $Rpi..." -ForegroundColor Cyan
& scp -o StrictHostKeyChecking=no -o ConnectTimeout=600 "$repoRoot\$archive" "${Rpi}:${Proj}/"
$scpOk = $LASTEXITCODE -eq 0
Remove-Item "$repoRoot\$archive" -Force -ErrorAction SilentlyContinue

if (-not $scpOk) {
    Write-Host "scp failed." -ForegroundColor Yellow
    Set-Location $repoRoot
    exit 1
}

Write-Host "  Extracting on RPi..." -ForegroundColor Cyan
& ssh -o StrictHostKeyChecking=no -o ConnectTimeout=600 $Rpi "cd $Proj && tar xzf $archive && rm -f $archive"
if ($LASTEXITCODE -ne 0) {
    Write-Host "Extract failed." -ForegroundColor Yellow
    Set-Location $repoRoot
    exit 1
}

Write-Host "[upload] Done." -ForegroundColor Green

if ($Build) {
    Write-Host "[build] Building and starting container on RPi..." -ForegroundColor Cyan
    $cmd = "sudo docker stop install-appliance 2>/dev/null; sudo docker rm install-appliance 2>/dev/null; cd $Proj && sudo docker build -t reg.home.local/install-appliance:latest . && sudo mkdir -p /var/lib/install-appliance/isos /var/lib/install-appliance/export && sudo docker run -d --name install-appliance --restart unless-stopped -p 80:8080 -e INSTALL_APPLIANCE_DATA=/data -e INSTALL_APPLIANCE_HOST=0.0.0.0 -e INSTALL_APPLIANCE_PORT=8080 -e INSTALL_APPLIANCE_DOWNLOAD_SSL_VERIFY=0 -e INSTALL_APPLIANCE_HOST_DATA_PATH=/var/lib/install-appliance -e INSTALL_APPLIANCE_GADGET_START=/app/scripts/gadget-start.sh -e INSTALL_APPLIANCE_GADGET_STOP=/app/scripts/gadget-stop.sh -v /var/lib/install-appliance:/data -v /var/lib/install-appliance:/var/lib/install-appliance -v /sys/kernel/config:/sys/kernel/config --privileged reg.home.local/install-appliance:latest"
    & ssh -o StrictHostKeyChecking=no -o ConnectTimeout=600 $Rpi $cmd
    if ($LASTEXITCODE -eq 0) { Write-Host "Done. UI: http://192.168.88.251/" -ForegroundColor Green }
} else {
    Write-Host "To build and run on RPi: .\scripts\upload-to-rpi.ps1 -Build" -ForegroundColor Gray
}

Set-Location $repoRoot
