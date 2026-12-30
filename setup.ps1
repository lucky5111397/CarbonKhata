param(
    [switch]$Force
)

$ErrorActionPreference = "Stop"

$RootDir = $PSScriptRoot
$BackendDir = Join-Path -Path $RootDir -ChildPath "backend"
$FrontendDir = Join-Path -Path $RootDir -ChildPath "frontend"
$VenvDir = Join-Path -Path $BackendDir -ChildPath "venv"
$VenvPython = Join-Path -Path $VenvDir -ChildPath "Scripts\python.exe"
$RequirementsFile = Join-Path -Path $BackendDir -ChildPath "requirements.txt"
$BackendEnvExample = Join-Path -Path $BackendDir -ChildPath ".env.example"
$BackendEnv = Join-Path -Path $BackendDir -ChildPath ".env"
$FrontendEnvExample = Join-Path -Path $FrontendDir -ChildPath ".env.example"
$FrontendEnv = Join-Path -Path $FrontendDir -ChildPath ".env"
$NodeModulesDir = Join-Path -Path $FrontendDir -ChildPath "node_modules"
$PkgLock = Join-Path -Path $FrontendDir -ChildPath "package-lock.json"

Write-Host "==================================================================" -ForegroundColor DarkGreen
Write-Host "  CarbonKhata - Local Development Setup (PowerShell)" -ForegroundColor Cyan
Write-Host "  Project root: $RootDir" -ForegroundColor Gray
Write-Host "==================================================================" -ForegroundColor DarkGreen

function Find-Python312OrCompatible {
    $candidates = @(
        (Join-Path -Path $env:LOCALAPPDATA -ChildPath "Python\bin\python3.12.exe"),
        (Join-Path -Path $env:LOCALAPPDATA -ChildPath "Python\pythoncore-3.12-64\python.exe"),
        (Join-Path -Path $env:LOCALAPPDATA -ChildPath "Programs\Python\Python312\python.exe"),
        "C:\Program Files\Python312\python.exe",
        "C:\Python312\python.exe"
    )
    foreach ($path in $candidates) {
        if ($path -and (Test-Path -LiteralPath $path)) {
            return $path
        }
    }

    $pyCmd = Get-Command py -ErrorAction SilentlyContinue
    if ($pyCmd) {
        try {
            $ver = & $pyCmd.Source -3.12 -c "import sys; print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0 -and $ver -and (Test-Path -LiteralPath $ver.Trim())) {
                return $ver.Trim()
            }
        } catch {}
    }

    foreach ($name in @("python3.12", "python", "python3")) {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($cmd -and $cmd.Source -notmatch "WindowsApps") {
            try {
                $ok = & $cmd.Source -c "import sys; print(1 if sys.version_info >= (3, 11) else 0)" 2>$null
                if ($LASTEXITCODE -eq 0 -and $ok.Trim() -eq "1") {
                    return $cmd.Source
                }
            } catch {}
        }
    }
    return $null
}

# 1. Check Prerequisites
Write-Host "`n[1/5] Checking prerequisites..." -ForegroundColor Yellow

$PythonExe = Find-Python312OrCompatible
if (-not $PythonExe) {
    Write-Host "[ERROR] Python 3.12 (or 3.11+) was not found." -ForegroundColor Red
    Write-Host "        Install Python 3.12 from https://www.python.org/downloads/ and re-run setup." -ForegroundColor Red
    exit 1
}
$PythonVer = & $PythonExe --version 2>&1
Write-Host "  [OK] Python: $PythonVer ($PythonExe)" -ForegroundColor Green

$NodeCmd = Get-Command node -ErrorAction SilentlyContinue
if (-not $NodeCmd) {
    Write-Host "[ERROR] Node.js was not found in PATH." -ForegroundColor Red
    Write-Host "        Install Node.js LTS (20/22/24) from https://nodejs.org/ and re-run setup." -ForegroundColor Red
    exit 1
}
$NodeVer = & $NodeCmd.Source --version 2>&1
Write-Host "  [OK] Node.js: $NodeVer ($($NodeCmd.Source))" -ForegroundColor Green

$NpmCmd = Get-Command npm.cmd -ErrorAction SilentlyContinue
if (-not $NpmCmd) {
    $NpmCmd = Get-Command npm -ErrorAction SilentlyContinue
}
if (-not $NpmCmd) {
    Write-Host "[ERROR] npm was not found in PATH." -ForegroundColor Red
    exit 1
}
$NpmVer = & $NpmCmd.Source --version 2>&1
Write-Host "  [OK] npm: $NpmVer" -ForegroundColor Green

# 2. Python Virtual Environment
Write-Host "`n[2/5] Preparing Python virtual environment..." -ForegroundColor Yellow
$VenvHasPip = $false
if ((Test-Path -LiteralPath $VenvPython) -and (-not $Force)) {
    try {
        & $VenvPython -m pip --version 2>$null | Out-Null
        $VenvHasPip = ($LASTEXITCODE -eq 0)
    } catch {}
}

if ($VenvHasPip) {
    $VenvVer = & $VenvPython --version 2>&1
    Write-Host "  [SKIP] Existing venv found ($VenvVer) at backend\venv." -ForegroundColor Gray
} else {
    Write-Host "  Creating virtual environment at backend\venv..." -ForegroundColor Cyan
    & $PythonExe -m venv $VenvDir
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $VenvPython)) {
        Write-Host "[ERROR] Failed to create Python virtual environment." -ForegroundColor Red
        exit 1
    }
    Write-Host "  [OK] Virtual environment created." -ForegroundColor Green
}

# 3. Backend Dependencies
Write-Host "`n[3/5] Checking backend dependencies..." -ForegroundColor Yellow
$DepsMarker = Join-Path -Path $VenvDir -ChildPath ".carbonkhata_req_sha256"
$ReqHash = (Get-FileHash -LiteralPath $RequirementsFile -Algorithm SHA256).Hash
$SavedHash = if (Test-Path -LiteralPath $DepsMarker) { (Get-Content -LiteralPath $DepsMarker -Raw).Trim() } else { "" }

$ImportsOk = $false
if (-not $Force -and $ReqHash -eq $SavedHash) {
    & $VenvPython -c "import fastapi, uvicorn, pydantic, email_validator, multipart, pypdf, dotenv, pytest, sqlalchemy, alembic, psycopg, argon2, httpx, PIL, pypdfium2, defusedxml" 2>$null
    $ImportsOk = ($LASTEXITCODE -eq 0)
}

if ($ImportsOk) {
    Write-Host "  [SKIP] Backend dependencies already installed and match requirements.txt." -ForegroundColor Gray
} else {
    Write-Host "  Installing Python packages from backend\requirements.txt..." -ForegroundColor Cyan
    & $VenvPython -m pip install --disable-pip-version-check -r $RequirementsFile
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] Backend dependency installation failed." -ForegroundColor Red
        exit 1
    }
    Set-Content -LiteralPath $DepsMarker -Value $ReqHash -NoNewline
    Write-Host "  [OK] Backend dependencies installed." -ForegroundColor Green
}

# 4. Frontend Dependencies
Write-Host "`n[4/5] Checking frontend dependencies..." -ForegroundColor Yellow
$NpmMarker = Join-Path -Path $NodeModulesDir -ChildPath ".carbonkhata_lock_sha256"
$LockHash = if (Test-Path -LiteralPath $PkgLock) { (Get-FileHash -LiteralPath $PkgLock -Algorithm SHA256).Hash } else { "" }
$SavedLockHash = if (Test-Path -LiteralPath $NpmMarker) { (Get-Content -LiteralPath $NpmMarker -Raw).Trim() } else { "" }

if (-not $Force -and (Test-Path -LiteralPath $NodeModulesDir) -and $LockHash -and ($LockHash -eq $SavedLockHash)) {
    Write-Host "  [SKIP] Frontend dependencies already installed and match package-lock.json." -ForegroundColor Gray
} elseif (-not $Force -and (Test-Path -LiteralPath (Join-Path -Path $NodeModulesDir -ChildPath ".bin\vite.cmd")) -and -not (Test-Path -LiteralPath $NpmMarker)) {
    Write-Host "  [SKIP] Existing frontend\node_modules detected (use -Force to reinstall)." -ForegroundColor Gray
    if ($LockHash) { Set-Content -LiteralPath $NpmMarker -Value $LockHash -NoNewline }
} else {
    Write-Host "  Installing frontend packages with npm ci..." -ForegroundColor Cyan
    Push-Location -LiteralPath $FrontendDir
    try {
        & $NpmCmd.Source ci
        if ($LASTEXITCODE -ne 0) {
            Write-Host "[ERROR] Frontend dependency installation failed." -ForegroundColor Red
            exit 1
        }
    } finally {
        Pop-Location
    }
    if ($LockHash) { Set-Content -LiteralPath $NpmMarker -Value $LockHash -NoNewline }
    Write-Host "  [OK] Frontend dependencies installed." -ForegroundColor Green
}

# 5. Environment Configuration Files (never overwrite existing .env files)
Write-Host "`n[5/5] Checking environment configuration files..." -ForegroundColor Yellow
if (Test-Path -LiteralPath $BackendEnv) {
    Write-Host "  [OK] backend\.env already exists (preserved, not overwritten)." -ForegroundColor Green
} elseif (Test-Path -LiteralPath $BackendEnvExample) {
    Copy-Item -LiteralPath $BackendEnvExample -Destination $BackendEnv
    Write-Host "  [OK] Created backend\.env from backend\.env.example." -ForegroundColor Green
    Write-Host "       Note: AMD_TOKENLAB_API_KEY and GEMINI_API_KEY are optional." -ForegroundColor Gray
    Write-Host "       Without them, CarbonKhata runs in manual/local mode." -ForegroundColor Gray
} else {
    Write-Host "  [WARN] backend\.env.example not found." -ForegroundColor Yellow
}

if (Test-Path -LiteralPath $FrontendEnv) {
    Write-Host "  [OK] frontend\.env already exists (preserved, not overwritten)." -ForegroundColor Green
} elseif (Test-Path -LiteralPath $FrontendEnvExample) {
    Copy-Item -LiteralPath $FrontendEnvExample -Destination $FrontendEnv
    Write-Host "  [OK] Created frontend\.env from frontend\.env.example." -ForegroundColor Green
} else {
    Write-Host "  [WARN] frontend\.env.example not found." -ForegroundColor Yellow
}

$EscapedBackendDir = $BackendDir.Replace("'", "''")
$EscapedVenvPython = $VenvPython.Replace("'", "''")

Write-Host "`n==================================================================" -ForegroundColor DarkGreen
Write-Host "  CarbonKhata setup completed." -ForegroundColor Green
Write-Host "`n  Optional manual database and account commands (NOT run automatically):" -ForegroundColor Yellow
Write-Host "    Set-Location -LiteralPath '$EscapedBackendDir'" -ForegroundColor Gray
Write-Host "    & '$EscapedVenvPython' scripts\init_db.py          # Apply schema migrations" -ForegroundColor Gray
Write-Host "    & '$EscapedVenvPython' scripts\create_owner.py --email owner@example.com --name 'Owner Name' --org-name 'My Works'" -ForegroundColor Gray
Write-Host "    & '$EscapedVenvPython' scripts\seed_demo.py --email owner@example.com  # Optional isolated demo sandbox" -ForegroundColor Gray
Write-Host "    & '$EscapedVenvPython' scripts\diagnose_ai.py      # Optional manual AI key check" -ForegroundColor Gray
Write-Host "`n  This setup script never drops, resets, or auto-seeds any database." -ForegroundColor Gray
Write-Host "  Next step: run .\start.ps1 or double-click start.bat" -ForegroundColor Cyan
Write-Host "  Frontend:  http://127.0.0.1:5173" -ForegroundColor Gray
Write-Host "  Backend:   http://127.0.0.1:8000" -ForegroundColor Gray
Write-Host "  API Docs:  http://127.0.0.1:8000/docs" -ForegroundColor Gray
Write-Host "==================================================================" -ForegroundColor DarkGreen
exit 0
