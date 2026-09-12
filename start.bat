@echo off
echo Starting CarbonLens AI for HackOut'26...
start "CarbonLens Backend (FastAPI)" cmd /k "cd backend && .\venv\Scripts\python run.py"
timeout /t 2 /nobreak >nul
start "CarbonLens Frontend (Vite React)" cmd /k "cd frontend && npm run dev"
echo Both services launched! Frontend will be available at http://localhost:5173
