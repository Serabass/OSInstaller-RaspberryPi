# Build image for RPi (linux/arm64), upload and run. Use -UsePoshSSH when SSH key is not set (password auth).
# Run from repo root: .\scripts\build-and-push-rpi.ps1
# With password: .\scripts\build-and-push-rpi.ps1 -UsePoshSSH -SshPassword "a"

param(
    [string]$Rpi = "a@192.168.88.251",
    [string]$ImageTar = "install-appliance.tar",
    [string]$RemotePath = "/tmp",
    [switch]$UsePoshSSH,
    [string]$SshPassword = "a"
)

$ErrorActionPreference = "Stop"
$repoRoot = $PSScriptRoot | Split-Path -Parent
Set-Location $repoRoot

$imageName = "reg.home.local/install-appliance:latest"
if ($Rpi -match '@') { $rpiHost = $Rpi -replace '^[^@]+@', '' } else { $rpiHost = $Rpi }

# Ensure a buildx builder exists that can export to tar (docker-container driver)
$null = docker buildx use rpibuilder 2>$null
if ($LASTEXITCODE -ne 0) {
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
if ($UsePoshSSH) {
    if (-not (Get-Module -ListAvailable -Name Posh-SSH)) { Install-Module Posh-SSH -Scope CurrentUser -Force }
    Import-Module Posh-SSH -ErrorAction Stop
    $cred = [PSCredential]::new("a", (ConvertTo-SecureString $SshPassword -AsPlainText -Force))
    Set-SCPItem -Path $ImageTar -Destination "${RemotePath}/" -ComputerName $rpiHost -Credential $cred -AcceptKey -Force
    if (-not $?) { Remove-Item $ImageTar -Force -ErrorAction SilentlyContinue; Write-Host "scp failed." -ForegroundColor Red; Set-Location $repoRoot; exit 1 }
} else {
    & scp -o StrictHostKeyChecking=no -o ConnectTimeout=600 $ImageTar "${Rpi}:${RemotePath}/"
    if ($LASTEXITCODE -ne 0) { Remove-Item $ImageTar -Force -ErrorAction SilentlyContinue; Write-Host "scp failed." -ForegroundColor Red; Set-Location $repoRoot; exit 1 }
}
Remove-Item $ImageTar -Force -ErrorAction SilentlyContinue

Write-Host "[3/4] Loading image and starting container on RPi..." -ForegroundColor Cyan
$runCmd = "sudo docker load -i ${RemotePath}/$ImageTar && rm -f ${RemotePath}/$ImageTar && sudo docker stop install-appliance 2>/dev/null; sudo docker rm install-appliance 2>/dev/null; sudo mkdir -p /var/lib/install-appliance/isos /var/lib/install-appliance/export && sudo docker run -d --name install-appliance --restart unless-stopped -p 80:8080 -e INSTALL_APPLIANCE_DATA=/data -e INSTALL_APPLIANCE_HOST=0.0.0.0 -e INSTALL_APPLIANCE_PORT=8080 -e INSTALL_APPLIANCE_DOWNLOAD_SSL_VERIFY=0 -e INSTALL_APPLIANCE_HOST_DATA_PATH=/var/lib/install-appliance -e INSTALL_APPLIANCE_GADGET_START=/app/scripts/gadget-start.sh -e INSTALL_APPLIANCE_GADGET_STOP=/app/scripts/gadget-stop.sh -v /var/lib/install-appliance:/data -v /var/lib/install-appliance:/var/lib/install-appliance -v /sys/kernel/config:/sys/kernel/config --privileged $imageName"
if ($UsePoshSSH) { $runCmd = $runCmd -replace "`r","" }
if ($UsePoshSSH) {
    $null = New-SSHSession -ComputerName $rpiHost -Credential $cred -AcceptKey -Force -ErrorAction Stop
    $sessions = Get-SSHSession | Where-Object { $_.Host -eq $rpiHost }
    $sessionId = $sessions[0].SessionId
    $result = Invoke-SSHCommand -SessionId $sessionId -Command $runCmd
    Remove-SSHSession -SessionId $sessionId | Out-Null
    if ($result.ExitStatus -ne 0) { Write-Host "Load/run failed: $($result.Error)" -ForegroundColor Red; Set-Location $repoRoot; exit 1 }
} else {
    & ssh -o StrictHostKeyChecking=no -o ConnectTimeout=600 $Rpi $runCmd
    if ($LASTEXITCODE -ne 0) { Write-Host "Load/run failed." -ForegroundColor Red; Set-Location $repoRoot; exit 1 }
}

Write-Host "[4/4] Done. UI: http://192.168.88.251/" -ForegroundColor Green
Set-Location $repoRoot
