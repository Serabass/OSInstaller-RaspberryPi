# Run ISO builder: (1) direct to builder, (2) via Raspberry Pi API.
# From repo root: .\.prox-server\run-build-iso-tests.ps1
# Use -ViaIronOnly to skip direct build (faster, only Pi flow).

param(
    [string]$BuilderUrl = "http://localhost:8081",
    [string]$RpiUrl = "http://192.168.88.251",
    [string]$RaspberryIp = "192.168.88.251",
    [string]$BuilderUrlForRpi = "http://192.168.88.3:8081",
    [switch]$ViaIronOnly
)

$ErrorActionPreference = "Stop"
$payload = @{
    raspberry_ip    = $RaspberryIp
    proxmox_version = "9.1"
    fqdn            = "pve.local"
} | ConvertTo-Json

function Wait-BuilderDone {
    param([string]$JobId, [string]$Base, [int]$TimeoutSec = 900)
    $deadline = [datetime]::UtcNow.AddSeconds($TimeoutSec)
    while ([datetime]::UtcNow -lt $deadline) {
        try {
            $status = Invoke-RestMethod -Uri "$Base/api/build-iso/status/$JobId" -Method GET -TimeoutSec 15
            if ($status.status -eq "done") { return $true }
            if ($status.status -eq "error") { throw "Build failed: $($status.error)" }
        } catch {
            if ($_.Exception.Message -match "Build failed") { throw }
        }
        Start-Sleep -Seconds 5
    }
    throw "Build timed out after $TimeoutSec s"
}

# --- 1) Direct: host -> builder -> save to host ---
if (-not $ViaIronOnly) {
Write-Host "`n[1] Direct build (host -> builder -> file)" -ForegroundColor Cyan
$sw1 = [System.Diagnostics.Stopwatch]::StartNew()
try {
    $start = Invoke-RestMethod -Uri "$($BuilderUrl.TrimEnd('/'))/api/build-iso" -Method POST -Body $payload -ContentType "application/json" -TimeoutSec 60
    $jobId = $start.job_id
    if (-not $jobId) { throw "No job_id" }
    Write-Host "  job_id: $jobId, waiting for build..."
    $null = Wait-BuilderDone -JobId $jobId -Base $BuilderUrl.TrimEnd('/')
    $outFile = Join-Path $env:TEMP "proxmox-ve_9.1-1-direct-$jobId.iso"
    Write-Host "  Downloading ISO to $outFile ..."
    Invoke-WebRequest -Uri "$($BuilderUrl.TrimEnd('/'))/api/build-iso/result/$jobId" -Method GET -OutFile $outFile -UseBasicParsing -TimeoutSec 900
    $sw1.Stop()
    Write-Host "  Done. Saved to $outFile" -ForegroundColor Green
    Write-Host "  Direct build elapsed: $($sw1.Elapsed.ToString('mm\:ss\.fff'))" -ForegroundColor Yellow
} catch {
    $sw1.Stop()
    Write-Host "  Error: $_" -ForegroundColor Red
}
} else {
    Write-Host "`n[1] Direct build skipped (-ViaIronOnly)" -ForegroundColor Gray
}

# --- 2) Via iron: host -> Pi start -> wait builder -> Pi fetch result ---
Write-Host "`n[2] Via iron (host -> Pi API -> builder -> Pi saves ISO)" -ForegroundColor Cyan
$sw2 = [System.Diagnostics.Stopwatch]::StartNew()
try {
    $piPayload = @{
        builder_url      = $BuilderUrlForRpi
        proxmox_version  = "9.1"
        raspberry_ip     = $RaspberryIp
        fqdn             = "pve.local"
    } | ConvertTo-Json
    $piStart = Invoke-RestMethod -Uri "$($RpiUrl.TrimEnd('/'))/api/fetch-iso-from-builder" -Method POST -Body $piPayload -ContentType "application/json" -TimeoutSec 60
    $jobId = $piStart.job_id
    $builderBase = $piStart.builder_http_url
    if (-not $jobId -or -not $builderBase) { throw "Pi did not return job_id or builder_http_url" }
    Write-Host "  job_id: $jobId, waiting for build..."
    $null = Wait-BuilderDone -JobId $jobId -Base $builderBase
    Write-Host "  Build done, asking Pi to fetch result..."
    $resultPayload = @{
        job_id           = $jobId
        builder_http_url  = $builderBase
        proxmox_version  = "9.1"
        fqdn             = "pve.local"
    } | ConvertTo-Json
    $fetch = Invoke-RestMethod -Uri "$($RpiUrl.TrimEnd('/'))/api/fetch-iso-from-builder/result" -Method POST -Body $resultPayload -ContentType "application/json" -TimeoutSec 900
    $sw2.Stop()
    if ($fetch.ok) {
        Write-Host "  Done. Pi saved: $($fetch.path)" -ForegroundColor Green
    } else {
        Write-Host "  Pi returned: $($fetch | ConvertTo-Json -Compress)" -ForegroundColor Red
    }
    Write-Host "  Via iron elapsed: $($sw2.Elapsed.ToString('mm\:ss\.fff'))" -ForegroundColor Yellow
} catch {
    $sw2.Stop()
    Write-Host "  Error: $_" -ForegroundColor Red
}

Write-Host ""
