param(
    [ValidateSet("auto", "postgres", "sqlite")][string]$DbMode = "auto",
    [ValidateSet("google_genai", "demo")][string]$Provider = "google_genai",
    [int]$BackendPort = 8000,
    [int]$WebPort = 5173,
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "_common.ps1")

$backendProc = $null
$viteProc = $null

try {
    Ensure-PacificEnv -RootDir $RootDir -Provider $Provider
    $backendDir = Join-Path $RootDir "backend"
    $webDir = Join-Path $RootDir "apps\web"

    Ensure-PacificBackendDeps -BackendDir $backendDir
    Ensure-PacificWebDeps -WebDir $webDir
    $dbUrl = Prepare-PacificDatabase -RootDir $RootDir -DbMode $DbMode

    $backendProc = Start-PacificBackend -RootDir $RootDir -DbUrl $dbUrl -Provider $Provider -Port $BackendPort
    $viteProc = Start-PacificVite -RootDir $RootDir -Port $WebPort

    $webUrl = "http://localhost:$WebPort"
    Write-Host ""
    Write-Host "========================================" -ForegroundColor DarkCyan
    Write-Host " Pacific Web Workbench is running" -ForegroundColor Green
    Write-Host "   Web UI   : $webUrl"
    Write-Host "   API      : http://127.0.0.1:$BackendPort/api/health"
    Write-Host "   API Docs : http://127.0.0.1:$BackendPort/docs"
    Write-Host "   DB Mode  : $DbMode | Provider: $Provider"
    Write-Host " Press Ctrl+C to stop all services."
    Write-Host "========================================" -ForegroundColor DarkCyan
    Write-Host ""

    if (-not $NoBrowser) {
        Start-Process $webUrl | Out-Null
    }

    while ($true) {
        if ($backendProc -ne $null -and $backendProc.HasExited) {
            throw "Backend process exited unexpectedly (code $($backendProc.ExitCode)). Check .pacific_data/logs/backend.err.log"
        }
        if ($viteProc -ne $null -and $viteProc.HasExited) {
            throw "Vite dev server exited unexpectedly (code $($viteProc.ExitCode)). Check .pacific_data/logs/vite.err.log"
        }
        Start-Sleep -Seconds 1
    }
} finally {
    Write-Host "[Pacific] Stopping Web Workbench services..." -ForegroundColor Yellow
    Stop-PacificProcessTree -Process $viteProc
    Stop-PacificProcessTree -Process $backendProc
}
