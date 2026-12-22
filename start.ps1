$ErrorActionPreference = "Stop"

$RootDir = $PSScriptRoot
$BackendDir = Join-Path $RootDir "backend"
$FrontendDir = Join-Path $RootDir "frontend"
$VenvPython = Join-Path $BackendDir "venv\Scripts\python.exe"
$RunPy = Join-Path $BackendDir "run.py"
$ViteBin = Join-Path $FrontendDir "node_modules\.bin\vite.cmd"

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

$BackendPort = 8000
$FrontendPort = 5173
$BackendBusy = Test-PortInUse -Port $BackendPort
$FrontendBusy = Test-PortInUse -Port $FrontendPort

if ($BackendBusy) {
    Write-Host "[ERROR] Port $BackendPort is already in use. Stop the existing process before starting CarbonKhata backend." -ForegroundColor Red
    exit 1
}

if ($FrontendBusy) {
    Write-Host "[ERROR] Port $FrontendPort is already in use. Stop the existing process before starting CarbonKhata frontend." -ForegroundColor Red
    exit 1
}

# Build safe single-quoted commands that handle spaces in paths
$EscapedBackendDir = $BackendDir.Replace("'", "''")
$EscapedVenvPython = $VenvPython.Replace("'", "''")
$EscapedRunPy = $RunPy.Replace("'", "''")
$EscapedFrontendDir = $FrontendDir.Replace("'", "''")
$EscapedNpm = $NpmCmd.Source.Replace("'", "''")

Write-Host "`n[1/2] Launching CarbonKhata Backend API (FastAPI)..." -ForegroundColor Yellow
$BackendCmd = "Set-Location -LiteralPath '$EscapedBackendDir'; `$host.UI.RawUI.WindowTitle = 'CarbonKhata Backend (FastAPI)'; & '$EscapedVenvPython' '$EscapedRunPy'"
$BackendProc = Start-Process -FilePath "powershell.exe" -ArgumentList @("-NoExit", "-NoProfile", "-Command", $BackendCmd) -PassThru
if (-not $BackendProc) {
    Write-Host "[ERROR] Failed to launch backend terminal window." -ForegroundColor Red
    exit 1
}

Start-Sleep -Seconds 2

Write-Host "[2/2] Launching CarbonKhata Frontend App (Vite + React)..." -ForegroundColor Yellow
$FrontendCmd = "Set-Location -LiteralPath '$EscapedFrontendDir'; `$host.UI.RawUI.WindowTitle = 'CarbonKhata Frontend (Vite)'; & '$EscapedNpm' run dev"
$FrontendProc = Start-Process -FilePath "powershell.exe" -ArgumentList @("-NoExit", "-NoProfile", "-Command", $FrontendCmd) -PassThru
if (-not $FrontendProc) {
    Write-Host "[ERROR] Failed to launch frontend terminal window." -ForegroundColor Red
    exit 1
}

Write-Host "`nBoth servers are starting in separate windows:" -ForegroundColor Green
Write-Host "  Frontend App:     http://localhost:$FrontendPort (also http://127.0.0.1:$FrontendPort)" -ForegroundColor Cyan
Write-Host "  Backend API:      http://127.0.0.1:$BackendPort" -ForegroundColor Cyan
Write-Host "  Health Endpoint:  http://127.0.0.1:$BackendPort/health" -ForegroundColor Cyan
Write-Host "  Swagger API Docs: http://127.0.0.1:$BackendPort/docs" -ForegroundColor Cyan
Write-Host "`nNote: Wait a few seconds for Vite and Uvicorn to finish booting." -ForegroundColor Gray
exit 0
