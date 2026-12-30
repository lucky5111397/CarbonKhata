param(
    [ValidateRange(1, 65535)]
    [int]$BackendPort = 8000,
    [ValidateRange(1, 65535)]
    [int]$FrontendPort = 5173,
    [switch]$Hidden
)

$ErrorActionPreference = "Stop"

$RootDir = $PSScriptRoot
$BackendDir = Join-Path -Path $RootDir -ChildPath "backend"
$FrontendDir = Join-Path -Path $RootDir -ChildPath "frontend"
$VenvPython = Join-Path -Path $BackendDir -ChildPath "venv\Scripts\python.exe"
$RunPy = Join-Path -Path $BackendDir -ChildPath "run.py"
$ViteBin = Join-Path -Path $FrontendDir -ChildPath "node_modules\.bin\vite.cmd"
$BackendEnv = Join-Path -Path $BackendDir -ChildPath ".env"
$FrontendEnv = Join-Path -Path $FrontendDir -ChildPath ".env"

Write-Host "==================================================================" -ForegroundColor DarkGreen
Write-Host "  CarbonKhata - Local Development Runner" -ForegroundColor Cyan
Write-Host "  MSME Carbon Accounting & Decision Support (Team AUTOBOT)" -ForegroundColor Gray
Write-Host "==================================================================" -ForegroundColor DarkGreen

# Verify setup prerequisites
if (-not (Test-Path -LiteralPath $VenvPython)) {
    Write-Host "[ERROR] Python virtual environment not found at: $VenvPython" -ForegroundColor Red
    Write-Host "        Run setup.bat or .\setup.ps1 first." -ForegroundColor Red
    exit 1
}

if (-not (Test-Path -LiteralPath $ViteBin)) {
    Write-Host "[ERROR] Frontend dependencies not found at: $FrontendDir\node_modules" -ForegroundColor Red
    Write-Host "        Run setup.bat or .\setup.ps1 first." -ForegroundColor Red
    exit 1
}

if (-not (Test-Path -LiteralPath $BackendEnv)) {
    Write-Host "[WARN] backend\.env not found. Defaults will apply; run .\setup.ps1 to copy backend\.env.example." -ForegroundColor Yellow
}

if (-not (Test-Path -LiteralPath $FrontendEnv)) {
    Write-Host "[WARN] frontend\.env not found. Defaults will apply; run .\setup.ps1 to copy frontend\.env.example." -ForegroundColor Yellow
}

$NpmCmd = Get-Command npm.cmd -ErrorAction SilentlyContinue
if (-not $NpmCmd) {
    $NpmCmd = Get-Command npm -ErrorAction SilentlyContinue
}
if (-not $NpmCmd) {
    Write-Host "[ERROR] npm was not found in PATH." -ForegroundColor Red
    exit 1
}

function Test-PortInUse {
    param([int]$Port)
    try {
        $listeners = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
        if ($listeners) { return $true }
    } catch {}
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $iar = $client.BeginConnect("127.0.0.1", $Port, $null, $null)
        $connected = $iar.AsyncWaitHandle.WaitOne(250, $false)
        if ($connected) {
            try { $client.EndConnect($iar) } catch {}
            return $true
        }
        return $false
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}

if (Test-PortInUse -Port $BackendPort) {
    Write-Host "[ERROR] Port $BackendPort is already in use. Stop the existing process before starting CarbonKhata backend." -ForegroundColor Red
    exit 1
}

if (Test-Path -LiteralPath $FrontendDir) {
    if (Test-PortInUse -Port $FrontendPort) {
        Write-Host "[ERROR] Port $FrontendPort is already in use. Stop the existing process before starting CarbonKhata frontend." -ForegroundColor Red
        exit 1
    }
}

# Build safe single-quoted commands that handle spaces in paths
$EscapedBackendDir = $BackendDir.Replace("'", "''")
$EscapedVenvPython = $VenvPython.Replace("'", "''")
$EscapedRunPy = $RunPy.Replace("'", "''")
$EscapedFrontendDir = $FrontendDir.Replace("'", "''")
$EscapedNpm = $NpmCmd.Source.Replace("'", "''")
$WindowStyle = if ($Hidden) { "Hidden" } else { "Normal" }
$BackendPortOverride = if ($PSBoundParameters.ContainsKey("BackendPort")) { "`$env:PORT = '$BackendPort'; " } else { "" }

Write-Host "`n[1/2] Launching CarbonKhata Backend API (FastAPI)..." -ForegroundColor Yellow
$BackendCmd = "Set-Location -LiteralPath '$EscapedBackendDir'; `$host.UI.RawUI.WindowTitle = 'CarbonKhata Backend (FastAPI)'; ${BackendPortOverride}& '$EscapedVenvPython' '$EscapedRunPy'"
$BackendProc = Start-Process -FilePath "powershell.exe" -ArgumentList @("-NoExit", "-NoProfile", "-Command", $BackendCmd) -PassThru -WindowStyle $WindowStyle
if (-not $BackendProc) {
    Write-Host "[ERROR] Failed to launch backend terminal window." -ForegroundColor Red
    exit 1
}

Start-Sleep -Seconds 2

Write-Host "[2/2] Launching CarbonKhata Frontend App (Vite + React)..." -ForegroundColor Yellow
$FrontendCmd = "Set-Location -LiteralPath '$EscapedFrontendDir'; `$host.UI.RawUI.WindowTitle = 'CarbonKhata Frontend (Vite)'; & '$EscapedNpm' run dev -- --port $FrontendPort --strictPort"
$FrontendProc = Start-Process -FilePath "powershell.exe" -ArgumentList @("-NoExit", "-NoProfile", "-Command", $FrontendCmd) -PassThru -WindowStyle $WindowStyle
if (-not $FrontendProc) {
    Write-Host "[ERROR] Failed to launch frontend terminal window." -ForegroundColor Red
    exit 1
}

Write-Host "`nBoth servers are starting in separate windows:" -ForegroundColor Green
Write-Host "  Frontend App:     http://127.0.0.1:$FrontendPort" -ForegroundColor Cyan
Write-Host "  Backend API:      http://127.0.0.1:$BackendPort" -ForegroundColor Cyan
Write-Host "  Health Endpoint:  http://127.0.0.1:$BackendPort/health" -ForegroundColor Cyan
Write-Host "  Swagger API Docs: http://127.0.0.1:$BackendPort/docs" -ForegroundColor Cyan
Write-Host "`nNotes:" -ForegroundColor Yellow
Write-Host "  - AMD Token Lab (AMD_TOKENLAB_API_KEY) and Gemini (GEMINI_API_KEY) are optional." -ForegroundColor Gray
Write-Host "    Without configured keys, CarbonKhata runs in manual/local mode." -ForegroundColor Gray
Write-Host "  - First time using persistent storage? Initialize the database manually first:" -ForegroundColor Gray
Write-Host "    Set-Location -LiteralPath '$EscapedBackendDir'; & '$EscapedVenvPython' scripts\init_db.py" -ForegroundColor Gray
Write-Host "  - Wait a few seconds for Vite and Uvicorn to finish booting." -ForegroundColor Gray
exit 0
