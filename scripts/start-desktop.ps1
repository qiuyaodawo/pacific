param(
    [ValidateSet("dev", "build")][string]$Mode = "dev",
    [ValidateSet("auto", "postgres", "sqlite")][string]$DbMode = "auto",
    [ValidateSet("google_genai", "demo")][string]$Provider = "google_genai",
    [int]$BackendPort = 8000,
    [int]$WebPort = 5173,
    [switch]$BuildOnly
)

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "_common.ps1")

Ensure-PacificGoPath

if (-not (Get-Command go -ErrorAction SilentlyContinue)) {
    throw "'go' CLI not found. Install Go 1.27+ first."
}
if (-not (Get-Command mygo -ErrorAction SilentlyContinue)) {
    throw "'mygo' CLI not found. Install via: go install github.com/egoist/mygo/cmd/mygo@latest"
}

$backendDir = Join-Path $RootDir "backend"
$webDir = Join-Path $RootDir "apps\web"
$desktopDir = Join-Path $RootDir "apps\desktop-mygo"

$backendProc = $null
$viteProc = $null

try {
    Ensure-PacificWebDeps -WebDir $webDir

    Write-Host "[Pacific] Generating MyGo TypeScript bindings..." -ForegroundColor Cyan
    Push-Location $desktopDir
    try {
        & mygo generate
        if ($LASTEXITCODE -ne 0) {
            throw "mygo generate failed with exit code $LASTEXITCODE."
        }
    } finally {
        Pop-Location
    }

    if ($Mode -eq "build") {
        Write-Host "[Pacific] Building Web frontend bundle..." -ForegroundColor Cyan
        Push-Location $webDir
        try {
            & pnpm build
            if ($LASTEXITCODE -ne 0) {
                throw "pnpm build failed with exit code $LASTEXITCODE."
            }
        } finally {
            Pop-Location
        }

        Write-Host "[Pacific] Building MyGo desktop executable..." -ForegroundColor Cyan
        Push-Location $desktopDir
        try {
            & mygo build -skip-installer -skip-build-command
            if ($LASTEXITCODE -ne 0) {
                throw "mygo build failed with exit code $LASTEXITCODE."
            }
        } finally {
            Pop-Location
        }

        $exe = Get-ChildItem -Path (Join-Path $desktopDir "build") -Filter "*.exe" -Recurse | Select-Object -First 1
        if (-not $exe) {
            throw "MyGo build succeeded but no .exe artifact was found under apps/desktop-mygo/build/."
        }
        Write-Host "[Pacific] Built desktop executable: $($exe.FullName)" -ForegroundColor Green

        if ($BuildOnly) {
            return
        }

        Ensure-PacificEnv -RootDir $RootDir -Provider $Provider
        Ensure-PacificBackendDeps -BackendDir $backendDir
        $dbUrl = Prepare-PacificDatabase -RootDir $RootDir -DbMode $DbMode
        $backendProc = Start-PacificBackend -RootDir $RootDir -DbUrl $dbUrl -Provider $Provider -Port $BackendPort

        Write-Host "[Pacific] Launching Pacific Desktop..." -ForegroundColor Green
        $appProc = Start-Process -FilePath $exe.FullName -WorkingDirectory $exe.DirectoryName -PassThru
        $appProc.WaitForExit()
        return
    }

    # Mode = dev
    Ensure-PacificEnv -RootDir $RootDir -Provider $Provider
    Ensure-PacificBackendDeps -BackendDir $backendDir
    $dbUrl = Prepare-PacificDatabase -RootDir $RootDir -DbMode $DbMode

    $backendProc = Start-PacificBackend -RootDir $RootDir -DbUrl $dbUrl -Provider $Provider -Port $BackendPort
    $viteProc = Start-PacificVite -RootDir $RootDir -Port $WebPort

    Write-Host ""
    Write-Host "========================================" -ForegroundColor DarkCyan
    Write-Host " Launching Pacific MyGo Desktop (dev)" -ForegroundColor Green
    Write-Host "   Frontend : http://localhost:$WebPort"
    Write-Host "   Backend  : http://127.0.0.1:$BackendPort"
    Write-Host "   DB Mode  : $DbMode | Provider: $Provider"
    Write-Host " Close the desktop window or press q to stop."
    Write-Host "========================================" -ForegroundColor DarkCyan
    Write-Host ""

    Push-Location $desktopDir
    try {
        & mygo dev -skip-dev-command
        if ($LASTEXITCODE -ne 0) {
            throw "mygo dev exited with code $LASTEXITCODE."
        }
    } finally {
        Pop-Location
    }
} finally {
    Write-Host "[Pacific] Stopping Desktop & Backend services..." -ForegroundColor Yellow
    Stop-PacificProcessTree -Process $viteProc
    Stop-PacificProcessTree -Process $backendProc
}
