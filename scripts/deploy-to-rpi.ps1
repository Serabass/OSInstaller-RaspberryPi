# Deploy Install Appliance to RPi from Docker Hub (no local build).
# Run from repo root: .\scripts\deploy-to-rpi.ps1
# Uses Posh-SSH for password auth. Install once: Install-Module Posh-SSH -Scope CurrentUser

param(
    [string]$Rpi = "a@192.168.88.251",
    [string]$SshUser = "a",
    [string]$SshPassword = "a",
    [string]$DockerHubUser = "serabass",
    [string]$RemoteDir = "/home/a/install-appliance"
)

$ErrorActionPreference = "Stop"
$repoRoot = $PSScriptRoot | Split-Path -Parent
Set-Location $repoRoot

if ($Rpi -match '@') {
    $rpiHost = $Rpi -replace '^[^@]+@', ''
}
else {
    $rpiHost = $Rpi
}

$securePassword = ConvertTo-SecureString $SshPassword -AsPlainText -Force

if (-not (Get-Module -ListAvailable -Name Posh-SSH)) {
    Write-Host "Installing Posh-SSH module (one-time)..." -ForegroundColor Gray
    Install-Module Posh-SSH -Scope CurrentUser -Force
}
Import-Module Posh-SSH -ErrorAction Stop

Write-Host "1. Checking connectivity to $rpiHost..." -ForegroundColor Cyan
$ping = Test-Connection -ComputerName $rpiHost -Count 1 -Quiet -ErrorAction SilentlyContinue
if (-not $ping) {
    Write-Host "   Ping failed. Is RPi on and reachable?" -ForegroundColor Yellow
}
else {
    Write-Host "   Ping OK" -ForegroundColor Green
}

Write-Host "2. Connecting by SSH ($SshUser@$rpiHost)..." -ForegroundColor Cyan
$cred = [PSCredential]::new($SshUser, $securePassword)
$session = New-SSHSession -ComputerName $rpiHost -Credential $cred -AcceptKey -Force
if (-not $session) {
    Write-Host "SSH session failed." -ForegroundColor Red
    exit 1
}

Write-Host "3. Copying docker-compose (LF) to RPi..." -ForegroundColor Cyan
$null = Invoke-SSHCommand -SessionId $session.SessionId -Command "mkdir -p $RemoteDir"
$composeContent = [System.IO.File]::ReadAllText("$repoRoot\docker-compose.raspberry.hub.yml") -replace "`r`n", "`n" -replace "`r", "`n"
$tmpYml = [System.IO.Path]::GetTempFileName() + ".yml"
[System.IO.File]::WriteAllText($tmpYml, $composeContent)
Set-SCPItem -Path $tmpYml -Destination $RemoteDir -ComputerName $rpiHost -Credential $cred -AcceptKey -Force
$remoteTmpName = [System.IO.Path]::GetFileName($tmpYml)
$null = Invoke-SSHCommand -SessionId $session.SessionId -Command "mv $RemoteDir/$remoteTmpName $RemoteDir/docker-compose.raspberry.hub.yml"
Remove-Item $tmpYml -Force -ErrorAction SilentlyContinue

Write-Host "4. Creating dirs and running deploy on RPi..." -ForegroundColor Cyan
$scriptContent = @"
#!/bin/bash
set -e
sudo mkdir -p /var/lib/install-appliance/isos /var/lib/install-appliance/export
cd $RemoteDir
export DOCKERHUB_USER=$DockerHubUser
sudo docker pull ${DockerHubUser}/install-appliance:latest
sudo docker stop install-appliance 2>/dev/null || true
sudo docker rm install-appliance 2>/dev/null || true
sudo docker run -d --name install-appliance --restart unless-stopped -p 80:8080 \
  -e INSTALL_APPLIANCE_DATA=/data \
  -e INSTALL_APPLIANCE_HOST=0.0.0.0 \
  -e INSTALL_APPLIANCE_PORT=8080 \
  -e INSTALL_APPLIANCE_HOST_DATA_PATH=/var/lib/install-appliance \
  -e INSTALL_APPLIANCE_GADGET_START=/app/scripts/gadget-start.sh \
  -e INSTALL_APPLIANCE_GADGET_STOP=/app/scripts/gadget-stop.sh \
  -v /var/lib/install-appliance:/data \
  -v /var/lib/install-appliance:/var/lib/install-appliance \
  -v /sys/kernel/config:/sys/kernel/config \
  --privileged \
  ${DockerHubUser}/install-appliance:latest
"@
$scriptContent = $scriptContent -replace "`r", ""
$tmpScript = [System.IO.Path]::GetTempFileName() + ".sh"
[System.IO.File]::WriteAllText($tmpScript, $scriptContent)
Set-SCPItem -Path $tmpScript -Destination $RemoteDir -ComputerName $rpiHost -Credential $cred -AcceptKey -Force
$scriptName = [System.IO.Path]::GetFileName($tmpScript)
$null = Invoke-SSHCommand -SessionId $session.SessionId -Command "mv $RemoteDir/$scriptName $RemoteDir/deploy.sh && chmod +x $RemoteDir/deploy.sh"
$result = Invoke-SSHCommand -SessionId $session.SessionId -Command "bash $RemoteDir/deploy.sh"
Remove-Item $tmpScript -Force -ErrorAction SilentlyContinue
Remove-SSHSession -SessionId $session.SessionId | Out-Null
if ($result.ExitStatus -ne 0) {
    Write-Host $result.Error -ForegroundColor Red
    Set-Location $repoRoot
    exit 1
}
if ($result.Output) { Write-Host $result.Output }

Write-Host "Done. UI: http://$rpiHost/" -ForegroundColor Green
Set-Location $repoRoot
