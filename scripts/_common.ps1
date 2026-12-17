# Shared PowerShell 5.1 helpers for Pacific startup scripts.

function Ensure-PacificGoPath {
    $candidates = @(
        "C:\Program Files\Go\bin",
        (Join-Path $env:USERPROFILE "go\bin")
    )
    foreach ($dir in $candidates) {
        if ((Test-Path $dir) -and -not ($env:PATH -split ";" | Where-Object { $_ -eq $dir })) {
            $env:PATH = "$dir;$env:PATH"
        }
    }
}

function Ensure-PacificEnv {
    param(
        [Parameter(Mandatory = $true)][string]$RootDir,
        [Parameter(Mandatory = $true)][string]$Provider
    )

    $envPath = Join-Path $RootDir ".env"
    $examplePath = Join-Path $RootDir ".env.example"

    if (-not (Test-Path $envPath)) {
        if (Test-Path $examplePath) {
            Copy-Item $examplePath $envPath
            Write-Host "[Pacific] Created .env from .env.example." -ForegroundColor Yellow
        }
    }

    if ($Provider -eq "google_genai") {
        $hasKey = $false
        if ($env:GEMINI_API_KEY -and $env:GEMINI_API_KEY.Trim() -ne "") {
            $hasKey = $true
        } elseif (Test-Path $envPath) {
            $keyLine = Get-Content $envPath | Where-Object { $_ -match '^\s*GEMINI_API_KEY\s*=' } | Select-Object -First 1
            if ($keyLine) {
                $val = ($keyLine -split '=', 2)[1].Trim().Trim('"').Trim("'")
                if ($val -and $val -ne "your_google_ai_studio_api_key_here") {
                    $hasKey = $true
                }
            }
        }
        if (-not $hasKey) {
            Write-Host "[Pacific] WARNING: GEMINI_API_KEY is not configured in .env or environment." -ForegroundColor Yellow
            Write-Host "          Fill GEMINI_API_KEY in .env or pass -Provider demo for offline testing." -ForegroundColor Yellow
        }
    }
}

function Prepare-PacificDatabase {
    param(
        [Parameter(Mandatory = $true)][string]$RootDir,
        [Parameter(Mandatory = $true)][ValidateSet("auto", "postgres", "sqlite")][string]$DbMode
    )

    $backendDir = Join-Path $RootDir "backend"

    if ($DbMode -eq "auto") {
        $dockerCmdAuto = Get-Command docker -ErrorAction SilentlyContinue
        $dockerRunning = $false
        if ($dockerCmdAuto) {
            $prevPrefAuto = $ErrorActionPreference
            $ErrorActionPreference = "Continue"
            $null = & docker info --format '{{.ServerVersion}}' 2>&1
            $dockerRunning = ($LASTEXITCODE -eq 0)
            $ErrorActionPreference = $prevPrefAuto
        }
        if ($dockerRunning) {
            $DbMode = "postgres"
        } else {
            Write-Host "[Pacific] Docker Desktop is not running; automatically falling back to local SQLite (.pacific_data/pacific.db)." -ForegroundColor Yellow
            $DbMode = "sqlite"
        }
    }

    if ($DbMode -eq "sqlite") {
        $dataDir = Join-Path $RootDir ".pacific_data"
        New-Item -ItemType Directory -Force -Path $dataDir | Out-Null
        $dbPath = (Join-Path $dataDir "pacific.db") -replace '\\', '/'
        Write-Host "[Pacific] Using local SQLite database: $dbPath" -ForegroundColor Cyan
        return "sqlite+aiosqlite:///$dbPath"
    }

    # PostgreSQL 17 via Docker Compose
    $dockerCmd = Get-Command docker -ErrorAction SilentlyContinue
    if (-not $dockerCmd) {
        throw "Docker CLI not found. Install Docker Desktop or pass -DbMode sqlite."
    }

    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    $null = & docker info --format '{{.ServerVersion}}' 2>&1
    $dockerExit = $LASTEXITCODE
    $ErrorActionPreference = $prevPref
    if ($dockerExit -ne 0) {
        throw "Docker daemon is not running. Start Docker Desktop first, or run with -DbMode sqlite."
    }

    Write-Host "[Pacific] Starting PostgreSQL 17 (pgvector) container..." -ForegroundColor Cyan
    Push-Location $RootDir
    try {
        & docker compose up -d
        if ($LASTEXITCODE -ne 0) {
            throw "docker compose up -d failed with exit code $LASTEXITCODE."
        }
    } finally {
        Pop-Location
    }

    $ready = $false
    for ($i = 0; $i -lt 30; $i++) {
        $prevPref2 = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        $null = & docker exec pacific-postgres pg_isready -U pacific -d pacific 2>&1
        $pgExit = $LASTEXITCODE
        $ErrorActionPreference = $prevPref2
        if ($pgExit -eq 0) {
            $ready = $true
            break
        }
        Start-Sleep -Seconds 1
    }
    if (-not $ready) {
        throw "PostgreSQL container 'pacific-postgres' did not become ready within 30s."
    }

    Write-Host "[Pacific] Running Alembic migrations against PostgreSQL 17..." -ForegroundColor Cyan
    Push-Location $backendDir
    try {
        & uv run alembic upgrade head
        if ($LASTEXITCODE -ne 0) {
            throw "alembic upgrade head failed with exit code $LASTEXITCODE."
        }
    } finally {
        Pop-Location
    }

    return "postgresql+asyncpg://pacific:pacific@127.0.0.1:5432/pacific"
}

function Ensure-PacificBackendDeps {
    param([Parameter(Mandatory = $true)][string]$BackendDir)

    $uvCmd = Get-Command uv -ErrorAction SilentlyContinue
    if (-not $uvCmd) {
        throw "'uv' CLI not found on PATH."
    }

    $venvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
    if (-not (Test-Path $venvPython)) {
        Write-Host "[Pacific] Installing backend Python 3.12 dependencies via uv..." -ForegroundColor Cyan
        Push-Location $BackendDir
        try {
            & uv sync --python 3.12
            if ($LASTEXITCODE -ne 0) {
                throw "uv sync --python 3.12 failed with exit code $LASTEXITCODE."
            }
        } finally {
            Pop-Location
        }
    }
}

function Ensure-PacificWebDeps {
    param([Parameter(Mandatory = $true)][string]$WebDir)

    $pnpmCmd = Get-Command pnpm -ErrorAction SilentlyContinue
    if (-not $pnpmCmd) {
        throw "'pnpm' CLI not found on PATH."
    }

    $nodeModules = Join-Path $WebDir "node_modules"
    if (-not (Test-Path $nodeModules)) {
        Write-Host "[Pacific] Installing web frontend dependencies via pnpm..." -ForegroundColor Cyan
        Push-Location $WebDir
        try {
            & pnpm install
            if ($LASTEXITCODE -ne 0) {
                throw "pnpm install failed with exit code $LASTEXITCODE."
            }
        } finally {
            Pop-Location
        }
    }
}

function Test-HttpOk {
    param([Parameter(Mandatory = $true)][string]$Url)
    try {
        $resp = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2
        return ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 400)
    } catch {
        return $false
    }
}

function Wait-PacificHttpOk {
    param(
        [Parameter(Mandatory = $true)][string]$Url,
        [int]$TimeoutSec = 45,
        [System.Diagnostics.Process]$Process = $null,
        [string]$ErrLogPath = ""
    )

    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        if ($Process -ne $null -and $Process.HasExited) {
            if ($ErrLogPath -and (Test-Path $ErrLogPath)) {
                Get-Content $ErrLogPath -Tail 30 | Write-Host -ForegroundColor Red
            }
            throw "Process exited early (code $($Process.ExitCode)) before $Url became ready."
        }
        if (Test-HttpOk -Url $Url) {
            return $true
        }
        Start-Sleep -Milliseconds 500
    }
    if ($ErrLogPath -and (Test-Path $ErrLogPath)) {
        Get-Content $ErrLogPath -Tail 30 | Write-Host -ForegroundColor Red
    }
    throw "Timed out after ${TimeoutSec}s waiting for $Url."
}

function Start-PacificBackend {
    param(
        [Parameter(Mandatory = $true)][string]$RootDir,
        [Parameter(Mandatory = $true)][string]$DbUrl,
        [Parameter(Mandatory = $true)][string]$Provider,
        [int]$Port = 8000
    )

    $healthUrl = "http://127.0.0.1:$Port/api/health"
    if (Test-HttpOk -Url $healthUrl) {
        Write-Host "[Pacific] Reusing already-running backend at http://127.0.0.1:$Port" -ForegroundColor Green
        return $null
    }

    $backendDir = Join-Path $RootDir "backend"
    $logDir = Join-Path $RootDir ".pacific_data\logs"
    New-Item -ItemType Directory -Force -Path $logDir | Out-Null
    $outLog = Join-Path $logDir "backend.out.log"
    $errLog = Join-Path $logDir "backend.err.log"

    $env:PACIFIC_DATABASE_URL = $DbUrl
    $env:PACIFIC_MODEL_PROVIDER = $Provider
    $env:PACIFIC_ASR_PROVIDER = $Provider
    $env:PACIFIC_STORAGE_DIR = (Join-Path $RootDir ".pacific_data")

    Write-Host "[Pacific] Starting FastAPI backend on http://127.0.0.1:$Port (provider=$Provider)..." -ForegroundColor Cyan
    $proc = Start-Process -FilePath "uv" `
        -ArgumentList @("run", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "$Port") `
        -WorkingDirectory $backendDir `
        -RedirectStandardOutput $outLog `
        -RedirectStandardError $errLog `
        -WindowStyle Hidden `
        -PassThru

    Wait-PacificHttpOk -Url $healthUrl -TimeoutSec 45 -Process $proc -ErrLogPath $errLog | Out-Null
    Write-Host "[Pacific] Backend ready: $healthUrl" -ForegroundColor Green
    return $proc
}

function Start-PacificVite {
    param(
        [Parameter(Mandatory = $true)][string]$RootDir,
        [int]$Port = 5173
    )

    $webUrl = "http://localhost:$Port"
    if (Test-HttpOk -Url $webUrl) {
        Write-Host "[Pacific] Reusing already-running Vite server at $webUrl" -ForegroundColor Green
        return $null
    }

    $webDir = Join-Path $RootDir "apps\web"
    $logDir = Join-Path $RootDir ".pacific_data\logs"
    New-Item -ItemType Directory -Force -Path $logDir | Out-Null
    $outLog = Join-Path $logDir "vite.out.log"
    $errLog = Join-Path $logDir "vite.err.log"

    $pnpmExe = (Get-Command pnpm.cmd -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source
    if (-not $pnpmExe) {
        $pnpmExe = "pnpm"
    }
    Write-Host "[Pacific] Starting Vite dev server on $webUrl..." -ForegroundColor Cyan
    $proc = Start-Process -FilePath $pnpmExe `
        -ArgumentList @("dev", "--host", "localhost", "--port", "$Port", "--strictPort") `
        -WorkingDirectory $webDir `
        -RedirectStandardOutput $outLog `
        -RedirectStandardError $errLog `
        -WindowStyle Hidden `
        -PassThru

    Wait-PacificHttpOk -Url $webUrl -TimeoutSec 45 -Process $proc -ErrLogPath $errLog | Out-Null
    Write-Host "[Pacific] Web UI ready: $webUrl" -ForegroundColor Green
    return $proc
}

function Stop-PacificProcessTree {
    param([System.Diagnostics.Process]$Process)

    if ($null -eq $Process) {
        return
    }
    try {
        if (-not $Process.HasExited) {
            & taskkill /F /T /PID $Process.Id 2>&1 | Out-Null
        }
    } catch {
        # Process already exited
    }
}
