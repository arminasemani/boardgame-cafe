# ==============================================================================
# Safe Data-Preserving Updater for Boardgame Café ERP (Windows PowerShell)
# ==============================================================================
# Usage:
#   .\update.ps1
#   .\update.ps1 -Archive "C:\path\to\boardgame-cafe-update.zip"
# ==============================================================================

param(
    [string]$Archive = "",
    [switch]$NoBackup
)

$ErrorActionPreference = "Stop"
$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectDir

$Timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$BackupDir = Join-Path $ProjectDir ".backups\update_$Timestamp"
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null

Write-Host "======================================================================" -ForegroundColor Cyan
Write-Host "  Safe Updater - Boardgame Cafe ERP (Preserves DB, License & Printers)" -ForegroundColor Cyan
Write-Host "======================================================================" -ForegroundColor Cyan

try {
    if (-not $NoBackup) {
        Write-Host "[1/5] Creating pre-update backup in $BackupDir ..."
        if (Test-Path ".env") { Copy-Item ".env" (Join-Path $BackupDir ".env") -Force }
        if (Test-Path "docker-compose.yml") { Copy-Item "docker-compose.yml" (Join-Path $BackupDir "docker-compose.yml") -Force }
        if (Test-Path "backend\.env") { Copy-Item "backend\.env" (Join-Path $BackupDir "backend.env") -Force }

        $sqlOut = Join-Path $BackupDir "boardgame_cafe.sql"
        try {
            docker compose exec -T db pg_dump -U postgres -d boardgame_cafe | Out-File -FilePath $sqlOut -Encoding utf8
            Write-Host "Database backup saved to $sqlOut" -ForegroundColor Green
        } catch {
            Write-Host "Warning: pg_dump skipped (db container may be stopped); Docker volume remains untouched." -ForegroundColor Yellow
        }
    }

    if ($Archive -ne "") {
        if (-not (Test-Path $Archive)) {
            throw "Update archive not found: $Archive"
        }
        Write-Host "[2/5] Extracting update archive safely (preserving .env and backups)..."
        $TempExtract = Join-Path $BackupDir "_extract"
        Expand-Archive -Path $Archive -DestinationPath $TempExtract -Force
        Get-ChildItem -Path $TempExtract -Recurse -File | ForEach-Object {
            $rel = $_.FullName.Substring($TempExtract.Length + 1)
            if ($rel -eq ".env" -or $rel -eq "backend\.env" -or $rel.StartsWith(".backups")) {
                return
            }
            $dest = Join-Path $ProjectDir $rel
            $destDir = Split-Path -Parent $dest
            if (-not (Test-Path $destDir)) { New-Item -ItemType Directory -Force -Path $destDir | Out-Null }
            Copy-Item $_.FullName $dest -Force
        }
        Remove-Item -Recurse -Force $TempExtract
    } else {
        Write-Host "[2/5] Using updated project files in $ProjectDir"
    }

    Write-Host "[3/5] Rebuilding and restarting containers WITHOUT removing database volumes..."
    docker compose up -d db
    docker compose up -d --build backend frontend

    Write-Host "[4/5] Applying database migrations (alembic upgrade head)..."
    docker compose exec -T backend alembic upgrade head

    Write-Host "[5/5] Verifying backend health..."
    $healthy = $false
    for ($i = 0; $i -lt 20; $i++) {
        try {
            $resp = Invoke-WebRequest -Uri "http://127.0.0.1:8000/health" -UseBasicParsing -TimeoutSec 3
            if ($resp.StatusCode -eq 200) { $healthy = $true; break }
        } catch {
            Start-Sleep -Seconds 2
        }
    }
    if (-not $healthy) {
        throw "Backend health check failed at http://127.0.0.1:8000/health"
    }

    Write-Host ""
    Write-Host "Update completed successfully! Database, license, and printer settings were preserved." -ForegroundColor Green
    Write-Host "Pre-update backup: $BackupDir" -ForegroundColor Green
} catch {
    Write-Host ""
    Write-Host "Update failed: $_" -ForegroundColor Red
    Write-Host "Rolling back configuration files..." -ForegroundColor Yellow
    if (Test-Path (Join-Path $BackupDir ".env")) { Copy-Item (Join-Path $BackupDir ".env") ".env" -Force }
    if (Test-Path (Join-Path $BackupDir "docker-compose.yml")) { Copy-Item (Join-Path $BackupDir "docker-compose.yml") "docker-compose.yml" -Force }
    if (Test-Path (Join-Path $BackupDir "backend.env")) { Copy-Item (Join-Path $BackupDir "backend.env") "backend\.env" -Force }
    docker compose up -d --no-build 2>$null
    Write-Host "Rollback complete. Your database and license data were NOT deleted." -ForegroundColor Yellow
    exit 1
}
