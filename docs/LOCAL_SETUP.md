# CarbonKhata — Local Development Setup Guide

This guide covers setting up and running **CarbonKhata** locally on Windows (recommended for this workspace) as well as manually on macOS/Linux.

---

## Prerequisites

- **Git** (`2.x` recommended)
- **Node.js** LTS (`v18+`; verified on this machine with `v24.17.0` and `npm 11.13.0`)
- **Python** `3.12` recommended (`3.11+` compatible; verified on this machine with `Python 3.12.10`)
- **Optional**: Local [Ollama](https://ollama.com/) (`qwen3:8b`) or a Google Gemini API key (`GEMINI_API_KEY`). **Neither is required** for local startup or deterministic emission calculations.

---

## Option 1: Automated Windows Setup (Recommended)

### Using Windows CMD
Double-click `setup.bat` or run from the repository root:
```bat
setup.bat
```

### Using PowerShell
```powershell
.\setup.ps1
```

What the setup scripts do (safely and idempotently):
1. Verify Python 3.12 (or 3.11+), Node.js, and npm are available.
2. Create `backend\venv` only if it does not already exist.
3. Install Python dependencies from `backend\requirements.txt` (skips reinstalling when the requirements hash matches and all imports succeed).
4. Install frontend packages using `npm ci` (skips reinstalling when `frontend\node_modules` and `package-lock.json` hash match).
5. Copy `backend\.env.example` → `backend\.env` and `frontend\.env.example` → `frontend\.env` only if those `.env` files do not already exist.

Pass `-Force` to `.\setup.ps1 -Force` to force reinstallation.

### Launching Both Servers
Double-click `start.bat` or run:
```powershell
.\start.ps1
```

The launcher checks that ports `8000` and `5173` are free, opens separate terminal windows for the backend and frontend (safe for folder paths containing spaces), and displays:
- **Frontend App**: `http://localhost:5173` (and `http://127.0.0.1:5173`)
- **Backend API**: `http://127.0.0.1:8000`
- **Health Check**: `http://127.0.0.1:8000/health`
- **Swagger API Docs**: `http://127.0.0.1:8000/docs`

---

## Option 2: Manual Setup

### 1. Backend (FastAPI)

```powershell
cd backend
python -m venv venv

# Windows PowerShell:
.\venv\Scripts\Activate.ps1
# Windows CMD:
# .\venv\Scripts\activate.bat
# macOS / Linux:
# source venv/bin/activate

pip install -r requirements.txt
Copy-Item .env.example .env   # macOS/Linux: cp .env.example .env
python run.py
```

Wait for `Uvicorn running on http://127.0.0.1:8000`.

### 2. Frontend (React + Vite)

```powershell
cd frontend
npm ci
Copy-Item .env.example .env   # macOS/Linux: cp .env.example .env
npm run dev
```

Open `http://localhost:5173` (or `http://127.0.0.1:5173`).

---

## Verification Commands

```powershell
# Backend unit tests
cd backend
.\venv\Scripts\python.exe -m pytest tests/ -v

# Frontend lint & production build
cd frontend
npm run lint
npm run build

# Quick API health probe
curl http://127.0.0.1:8000/health
```

> **Note on known upstream test failure**: `tests/test_bill_extractor.py::test_dgvcl_bill_parsing` currently fails in deterministic fallback mode because `confidence_score` is `0.85` while the test asserts `>= 0.90`. See [KNOWN_ISSUES.md](KNOWN_ISSUES.md) for details.

---

## Troubleshooting

| Symptom | Cause | Resolution |
| :--- | :--- | :--- |
| `Python 3.12 was not found` | Microsoft Store alias stub (`WindowsApps\python.exe`) instead of real Python | Install Python 3.12 from python.org or ensure `LocalAppData\Python\bin` is in `PATH`. |
| `Port 8000 is already in use` | Previous backend process still running | Close the previous backend window or terminate the process listening on port `8000`. |
| `Port 5173 is already in use` | Previous Vite dev server still running | Close the previous frontend window or stop the process listening on port `5173`. |
| `localhost:5173` unreachable in browser | IPv6 resolution or firewall policy | Open `http://127.0.0.1:5173` directly (Vite binds `127.0.0.1:5173`). |
| AI chat shows `Expert System Active` | Neither Ollama (`qwen3:8b`) nor `GEMINI_API_KEY` is configured | Expected behavior! The app uses deterministic policy rules when no LLM provider is running. |
| Bill parser returns `heuristic_regex` | Ollama/Gemini unavailable | Expected fallback. Ensure `pypdf` is installed (included in `backend/requirements.txt`) for digital PDF text extraction. |
| PowerShell blocks `.\setup.ps1` | Windows execution policy | Run `powershell -ExecutionPolicy Bypass -File .\setup.ps1` or use `setup.bat`. |
