Write-Host "==========================================================" -ForegroundColor Green
Write-Host "   EcoSpot - HackOut'26 DA-IICT Runner                    " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Green

Write-Host "`n[1/2] Starting FastAPI Backend on http://127.0.0.1:8000..." -ForegroundColor Yellow
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd backend; .\venv\Scripts\python run.py"

Start-Sleep -Seconds 2

Write-Host "[2/2] Starting Vite Frontend on http://localhost:5173..." -ForegroundColor Yellow
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd frontend; npm run dev"

Write-Host "`nBoth services launched in separate windows!" -ForegroundColor Green
Write-Host "Backend API Docs: http://127.0.0.1:8000/docs" -ForegroundColor Cyan
Write-Host "Frontend App:     http://localhost:5173" -ForegroundColor Cyan
