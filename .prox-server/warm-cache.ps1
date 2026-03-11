# Warm Proxmox ISO cache by calling builder /api/warm-cache.
# Default: only latest version (9.1) for faster runs. Optional: -Versions "9.1,9.0" to warm multiple.
# Run from repo root: .\.prox-server\warm-cache.ps1

param(
    [string]$BuilderUrl = "http://localhost:8081",
    [int]$TimeoutSec = 7200,
    [string]$Versions = ""
)

$ErrorActionPreference = "Stop"
$url = "$($BuilderUrl.TrimEnd('/'))/api/warm-cache"
if ($Versions) { $url += "?versions=" + [uri]::EscapeDataString($Versions) }
Write-Host "Warming cache (timeout ${TimeoutSec}s): $url" -ForegroundColor Cyan
try {
    $r = Invoke-WebRequest -Uri $url -Method GET -TimeoutSec $TimeoutSec -UseBasicParsing
    $json = $r.Content | ConvertFrom-Json
    Write-Host "Status: $($json.status)" -ForegroundColor Green
    foreach ($res in $json.results) {
        $v = $res.version
        $s = $res.status
        if ($s -eq "ok") { Write-Host "  $v : OK" -ForegroundColor Green }
        else { Write-Host "  $v : $s - $($res.detail)" -ForegroundColor Red }
    }
} catch {
    Write-Host "Error: $_" -ForegroundColor Red
    exit 1
}
