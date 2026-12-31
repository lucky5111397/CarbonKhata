# CarbonKhata — Local Setup Guide

Step-by-step instructions for setting up, initializing, configuring, and running CarbonKhata locally. Core features operate offline with no cloud API keys required.

---

## Prerequisites

- **Git** (`2.x`)
- **Python 3.12** recommended (`3.11+` compatible; on Windows, avoid the Microsoft Store `WindowsApps\python.exe` alias)
- **Node.js LTS** (20/22/24) and **npm**
- **Optional**:
  - A **Google Gemini API key** (`GEMINI_API_KEY`) for optional consented cloud extraction and chat
  - TallyPrime XML or CSV export files if testing accounting imports

---

## 1. Install Dependencies & Create `.env` Files

### Windows (Automated Scripts)

From the repository root:

```bat
setup.bat
```

Or in PowerShell:

```powershell
.\setup.ps1
```

Both scripts verify prerequisites, create `backend\venv`, install `backend\requirements.txt`, run `npm ci` inside `frontend\`, and copy `*.env.example` → `*.env` **only if missing** (never overwriting existing `.env` files, never resetting or seeding databases, and never making external AI calls). Pass `-Force` to `.\setup.ps1 -Force` to force reinstalling dependencies.

### macOS / Linux (Manual Setup)

```bash
# Backend
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp -n .env.example .env

# Frontend
cd ../frontend
npm ci
cp -n .env.example .env
```

---

## 2. Configure Environment Files

- **`frontend/.env`**: contains only `VITE_API_URL=http://127.0.0.1:8000/api`. Never add backend secrets or API keys here.
- **`backend/.env`**: defaults to local SQLite development (`APP_ENV=development`, `DATABASE_MODE=sqlite_dev`, `COOKIE_SECURE=false`), storing the local DB at `backend/.data/carbonkhata.db` and private uploads at `backend/.data/private_uploads`.
- To enable optional Google Gemini features, set `GEMINI_API_KEY` directly in `backend/.env` (never commit it). Leave it blank to run strictly in local deterministic mode.

See [ENVIRONMENT_VARIABLES.md](ENVIRONMENT_VARIABLES.md) for the complete reference.

---

## 3. Initialize the Database (Manual Step)

Run migrations explicitly from `backend/`:

```powershell
# Windows PowerShell
cd backend
.\venv\Scripts\python.exe scripts\init_db.py
# (or: .\venv\Scripts\alembic.exe upgrade head)
```

```bash
# macOS / Linux
cd backend
./venv/bin/python scripts/init_db.py
```

This applies migrations through `0004_gemini_only_consent` (32 application tables + `alembic_version`). With `DATABASE_MODE=postgres`, it targets `DATABASE_URL`. Always back up an existing database and test migrations on a disposable copy before upgrading.

---

## 4. Create the First Owner Account

CarbonKhata has **no default passwords**. Create an owner account via CLI (password is prompted securely with Argon2id hashing):

```powershell
cd backend
.\venv\Scripts\python.exe scripts\create_owner.py --email owner@example.com --name "Owner Name" --org-name "My Works" --facility-name "Main Plant"
```

Optional flags: `--language en|hi`, `--password-stdin`.

---

## 5. Optionally Seed the Sample Workspace

To explore the isolated **Kanpur Metal Works Sample** sandbox (`is_demo_sandbox=True`, illustrative `Demo v1` factors, repeated record `S-17`, tariff `₹8.00/kWh`, budget `₹1,00,000`, and sample upgrades):

```powershell
cd backend
.\venv\Scripts\python.exe scripts\seed_demo.py --email owner@example.com
# Add --reset to wipe and re-seed only that user's isolated demo sandbox
```

You can also click **Explore Kanpur Metal Works Sample** inside the UI after signing in.

---

## 6. Optional AI Connectivity Diagnostic

`GET /api/chat/status` and application startup perform **zero** live AI calls. If you configured `GEMINI_API_KEY`, test it manually:

```powershell
cd backend
.\venv\Scripts\python.exe scripts\diagnose_ai.py
```

Only safe status fields (no keys or raw error payloads) are printed.

---

## 7. Run Backend & Frontend

### Windows

```bat
start.bat
```

Or `.\start.ps1` (supports `-BackendPort`, `-FrontendPort`, and `-Hidden`).

### Manual (Any OS)

```bash
# Terminal 1 — Backend
cd backend
./venv/bin/python run.py      # Windows: .\venv\Scripts\python.exe run.py

# Terminal 2 — Frontend
cd frontend
npm run dev
```

### Local Service URLs

- **Frontend App**: `http://127.0.0.1:5173` (keeps `ck_session` / `ck_csrf` cookies same-site with `http://127.0.0.1:8000`)
- **Backend API**: `http://127.0.0.1:8000`
- **Health Check**: `http://127.0.0.1:8000/health`
- **Interactive OpenAPI Docs**: `http://127.0.0.1:8000/docs`

---

## 8. TallyPrime XML / Accounting CSV Import

1. In TallyPrime, open **Display More Reports → Day Book** (or **Voucher Register**), select your reporting period, choose **Export (Alt+E)**, and export **XML (Data Interchange)** or **CSV/Excel**.
2. In CarbonKhata, open **Tally Import** and upload the exported file. XML is parsed safely via `defusedxml` (DTD/XXE disabled, bounded to 10 MiB / 5,000 rows).
3. Review the reconciliation preview before committing. Rupee-only rows are flagged `needs_physical_quantity` rather than fabricating physical quantities; duplicates, conflicts, and credit notes are flagged explicitly.
4. `TALLY_CONNECTOR_URL` stores an optional loopback-only read-only endpoint configuration and is never auto-probed.

---

## 9. Troubleshooting

| Symptom | Cause | Resolution |
| :--- | :--- | :--- |
| `Python 3.12 was not found` | Microsoft Store alias stub (`WindowsApps\python.exe`) | Install Python 3.12 from python.org and place it ahead of `WindowsApps` in `PATH`. |
| `Port 8000` or `5173 is already in use` | Another process is bound to that port | Stop the process or pass `-BackendPort` / `-FrontendPort` and update `VITE_API_URL`, `APP_BASE_URL`, and `CORS_ORIGINS`. |
| `ConfigurationError` in production | Missing or unsafe production variable | Check the variable named in the error against [ENVIRONMENT_VARIABLES.md](ENVIRONMENT_VARIABLES.md). |
| `Manual mode` in AI status | `GEMINI_API_KEY` is unset | Expected; all core accounting, planning, financing, Carbon CFO, and QR features work locally. |
| Scanned PDF/image shows `manual_required` | Consent is `local_only` or Gemini is unconfigured | Expected; binary images are never decoded as text. Enable consent or enter fields manually. |
| Devanagari glyphs missing in jsPDF | Standard Helvetica PDF font lacks Devanagari glyphs | Use browser **Print to PDF** (`@media print`) for full Hindi rendering. |
| PowerShell blocks `.\setup.ps1` | Script execution policy | Run `setup.bat` or `powershell.exe -ExecutionPolicy Bypass -File .\setup.ps1`. |

For automated tests and CI checks, see [TESTING.md](TESTING.md).
