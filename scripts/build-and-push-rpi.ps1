# Build image for RPi (linux/arm64) on this machine, save to tar, upload and run on RPi.
# Run from repo root: .\scripts\build-and-push-rpi.ps1
# Requires: Docker (buildx), OpenSSH (scp, ssh).
# If build fails with "output type docker not supported", run: docker buildx create --name rpi --driver docker-container --use

param(
    [string]$Rpi = "a@192.168.88.251",
    [string]$ImageTar = "install-appliance.tar",
    [string]$RemotePath = "/tmp"
)

$ErrorActionPreference = "Stop"
$repoRoot = $PSScriptRoot | Split-Path -Parent
Set-Location $repoRoot

$imageName = "reg.home.local/install-appliance:latest"

# Ensure a buildx builder exists that can export to tar (docker-container driver)
$builder = docker buildx ls --format "{{.Name}}\t{{.Driver}}" 2>$null | Select-String "docker-container" | Select-Object -First 1
if (-not $builder) {
    Write-Host "Creating buildx builder for export (one-time)..." -ForegroundColor Gray
    docker buildx create --name rpibuilder --driver docker-container --use 2>$null
    if ($LASTEXITCODE -ne 0) { docker buildx use default 2>$null }
}

Write-Host "[1/4] Building image for linux/arm64..." -ForegroundColor Cyan
& docker buildx build --platform linux/arm64 -t $imageName -o "type=docker,dest=$ImageTar" .
if ($LASTEXITCODE -ne 0) {
    Write-Host "Build failed." -ForegroundColor Red
    Set-Location $repoRoot
    exit 1
}

$sizeMb = [math]::Round((Get-Item $ImageTar).Length / 1MB, 2)
Write-Host "[2/4] Uploading $ImageTar ($sizeMb MB) to $Rpi..." -ForegroundColor Cyan
& scp -o StrictHostKeyChecking=no -o ConnectTimeout=600 $ImageTar "${Rpi}:${RemotePath}/"
if ($LASTEXITCODE -ne 0) {
    Remove-Item $ImageTar -Force -ErrorAction SilentlyContinue
    Write-Host "scp failed." -ForegroundColor Red
    Set-Location $repoRoot
    exit 1
}
Remove-Item $ImageTar -Force -ErrorAction SilentlyContinue

Write-Host "[3/4] Loading image and starting container on RPi..." -ForegroundColor Cyan
$runCmd = @"
sudo docker load -i ${RemotePath}/$ImageTar && \
rm -f ${RemotePath}/$ImageTar && \
sudo docker stop install-appliance 2>/dev/null; \
sudo docker rm install-appliance 2>/dev/null; \
sudo mkdir -p /var/lib/install-appliance/isos /var/lib/install-appliance/export && \
sudo docker run -d --name install-appliance --restart unless-stopped -p 80:8080 \
  -e INSTALL_APPLIANCE_DATA=/data \
  -e INSTALL_APPLIANCE_HOST=0.0.0.0 \
  -e INSTALL_APPLIANCE_PORT=8080 \
  -e INSTALL_APPLIANCE_DOWNLOAD_SSL_VERIFY=0 \
  -e INSTALL_APPLIANCE_HOST_DATA_PATH=/var/lib/install-appliance \
  -e INSTALL_APPLIANCE_GADGET_START=/app/scripts/gadget-start.sh \
  -e INSTALL_APPLIANCE_GADGET_STOP=/app/scripts/gadget-stop.sh \
  -v /var/lib/install-appliance:/data \
  -v /var/lib/install-appliance:/var/lib/install-appliance \
  -v /sys/kernel/config:/sys/kernel/config \
  --privileged \
  $imageName
"@
& ssh -o StrictHostKeyChecking=no -o ConnectTimeout=600 $Rpi $runCmd
if ($LASTEXITCODE -ne 0) {
    Write-Host "Load/run failed." -ForegroundColor Red
    Set-Location $repoRoot
    exit 1
}

Write-Host "[4/4] Done. UI: http://192.168.88.251/" -ForegroundColor Green
Set-Location $repoRoot
