# Build via remote BuildKit (no load on this machine). Push to Docker Hub with registry cache.
# Run from repo root: .\scripts\bake-remote.ps1 [dockerhub-rpi|dockerhub|dockerhub-first]
# Remote BuildKit: BUILDKIT_HOST or -BuildKitHost (default 192.168.88.100:32375).

param(
    [string]$BuildKitHost = $env:BUILDKIT_HOST,
    [string]$Target = "dockerhub-rpi"
)

$ErrorActionPreference = "Stop"
$repoRoot = $PSScriptRoot | Split-Path -Parent
Set-Location $repoRoot

if (-not $BuildKitHost) { $BuildKitHost = "192.168.88.100:32375" }

$builderName = "remote-buildkit"
$endpoint = "tcp://$BuildKitHost"

Write-Host "Using remote BuildKit at $endpoint" -ForegroundColor Cyan
$existing = docker buildx ls --format "{{.Name}}" 2>$null | Select-String -Pattern "^${builderName}$"
if (-not $existing) {
    Write-Host "Creating builder '$builderName'..." -ForegroundColor Gray
    docker buildx create --name $builderName --driver remote $endpoint --use
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Failed to connect to $endpoint. Is BuildKit running there?" -ForegroundColor Red
        exit 1
    }
} else {
    docker buildx use $builderName
}

Write-Host "Building target: $Target (--push)" -ForegroundColor Cyan
docker buildx bake -f docker-bake.hcl $Target --push
$exitCode = $LASTEXITCODE
Set-Location $repoRoot
exit $exitCode
