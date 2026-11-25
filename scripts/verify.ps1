# Whole check set: backend lint and tests, frontend lint, type check and production build.
# Usage: powershell -NoProfile -File scripts/verify.ps1   (from the repository root)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$failed = @()

function Invoke-Check($name, [scriptblock]$command) {
    Write-Host "== $name"
    & $command
    if ($LASTEXITCODE -ne 0) { $script:failed += $name }
}

Invoke-Check "ruff" { uv run ruff check . }
Invoke-Check "pytest" { uv run pytest -q -p no:warnings }
Invoke-Check "frontend lint" { npm --prefix frontend run lint --silent }
Invoke-Check "frontend build (type check + bundle)" { npm --prefix frontend run build --silent }

if ($failed.Count -gt 0) {
    Write-Host "FAILED: $($failed -join ', ')"
    exit 1
}
Write-Host "All checks passed"
