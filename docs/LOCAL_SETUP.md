# CarbonKhata — Local Setup Guide (Windows)

Step-by-step guide for initializing, configuring, launching, and later verifying CarbonKhata locally on Windows. All commands are safe for folder paths containing spaces when quoted as shown.

> **Status Note**: Implementation files are in place, but migrations, seed scripts, servers, tests, builds, and live AI probes have **not** been executed yet. Follow these steps when you are ready to run the platform locally.

---

## Prerequisites

- **Git** (`2.x` recommended)
- **Python 3.12** recommended (`3.11+` compatible; avoid the Microsoft Store `WindowsApps\python.exe` stub)
- **Node.js LTS** (20/22/24) and **npm**
- **Optional (not required to start)**:
  - AMD Token Lab API key (`AMD_TOKENLAB_API_KEY`) for primary cloud extraction/chat (`Qwen3.8-27B`)
  - Google Gemini API key (`GEMINI_API_KEY`) for optional fallback (`gemini-3.5-flash-lite`)
  - TallyPrime desktop export (XML or CSV) if testing accounting imports

---

## 1. Install Dependencies &amp; Create `.env` Templates

From the repository root:

```bat
setup.bat
```

Or in PowerShell:

```powershell
.\setup.ps1
```

What `setup.ps1` does (and does **not** do):
- Verifies Python, Node.js, and npm.
- Creates `backend\venv` if missing.
- Installs `backend\requirements.txt` (includes `sqlalchemy`, `alembic`, `psycopg[binary]`, `argon2-cffi`, `httpx`, `Pillow`, `pypdfium2`, `defusedxml`, `fastapi`, `uvicorn`, `pydantic`, `email-validator`, `pypdf`, `python-dotenv`, `python-multipart`, `pytest`).
- Installs frontend dependencies via `npm ci`.
- Copies `backend\.env.example` → `backend\.env` and `frontend\.env.example` → `frontend\.env` **only if they do not already exist** (never overwrites populated `.env` files).
- Does **NOT** run migrations, seed data, drop/reset any database, or call any AI provider.

Pass `-Force` (`.\setup.ps1 -Force`) only when you want to force reinstalling dependencies.

---

## 2. Configure Environment Files (Optional AI Keys)

Inspect `backend\.env` and `frontend\.env`:

- `frontend\.env` should contain **only**:
  ```dotenv
  VITE_API_URL=http://127.0.0.1:8000/api
  ```
  Never place backend API keys or secrets in `frontend\.env`.
- `backend\.env` defaults to local SQLite development (`APP_ENV=development`, `DATABASE_MODE=sqlite_dev`, empty `DATABASE_URL` resolving to `backend\.data\carbonkhata.db`, `PRIVATE_STORAGE_DIR` defaulting to `backend\.data\private_uploads`, auto-persisted dev secret at `backend\.data\.session_secret`).
- To enable cloud AI manually later, paste keys **directly into `backend\.env`** (never commit or share them):
  ```dotenv
  AMD_TOKENLAB_API_KEY=your_key_here
  AMD_TOKENLAB_BASE_URL=https://api.tokenlab.amd.com/v1
  AMD_TOKENLAB_MODEL=Qwen3.8-27B
  GEMINI_API_KEY=your_optional_fallback_key_here
  GEMINI_MODEL=gemini-3.5-flash-lite
  ```
  Leave `AMD_TOKENLAB_API_KEY=` and `GEMINI_API_KEY=` empty to run purely in local/manual mode.

Full variable details: [ENVIRONMENT_VARIABLES.md](ENVIRONMENT_VARIABLES.md).

---

## 3. Initialize the Local Database (Manual Step)

Run migrations explicitly from `backend\` (PowerShell):

```powershell
cd backend
.\venv\Scripts\python.exe scripts\init_db.py
```

Alternatively, run Alembic directly:

```powershell
cd backend
.\venv\Scripts\alembic.exe upgrade head
```

This creates the 25-table schema (`alembic/versions/0001_initial_schema.py`) in `backend\.data\carbonkhata.db` (or in your configured PostgreSQL database when `DATABASE_MODE=postgres` and `DATABASE_URL` is set).

---

## 4. Create the First Owner Account (Manual Step)

CarbonKhata contains **no default production passwords**. Create an owner account explicitly using the required CLI arguments (password is prompted securely without echo):

```powershell
cd backend
.\venv\Scripts\python.exe scripts\create_owner.py --email owner@example.com --name "Owner Name" --org-name "My Works" --facility-name "Main Plant"
```

Optional flags: `--language en|hi`, `--password-stdin`. Passwords are hashed with Argon2id.

---

## 5. Optionally Seed the Kanpur Metal Works Demo Sandbox

To explore the repeatable, isolated sample workspace (**Kanpur Metal Works**, November 2026, illustrative `Demo v1` factors, repeated steel record `S-17`, tariff `₹8.00/kWh`, budget `₹1,00,000`, and 3 demo upgrade options), pass the email of an existing user created in step 4:

```powershell
cd backend
.\venv\Scripts\python.exe scripts\seed_demo.py --email owner@example.com
# Add --reset to wipe and re-seed only that user's isolated demo sandbox:
.\venv\Scripts\python.exe scripts\seed_demo.py --email owner@example.com --reset
```

You can also enter or reset your own isolated demo sandbox from the UI via **Explore Kanpur Metal Works Sample** (`POST /api/auth/demo/enter`) and **Reset Demo** (`POST /api/auth/demo/reset`). Resetting touches **only** `is_demo_sandbox=True` organisations owned by that user.

---

## 6. Optional Manual AI Connectivity Diagnostic

`GET /api/chat/status` and application startup perform **zero** live AI calls. When you have configured `AMD_TOKENLAB_API_KEY` and/or `GEMINI_API_KEY` in `backend\.env`, run the manual diagnostic explicitly:

```powershell
cd backend
.\venv\Scripts\python.exe scripts\diagnose_ai.py
```

The script calls `ai_provider.diagnose_providers()` and reports safe status codes only (no raw keys or exception bodies). Alternatively, an authenticated owner can trigger `POST /api/chat/diagnose` from **Workspace Settings → AI Provider Status**.

---

## 7. Run Backend and Frontend

From the repository root:

```bat
start.bat
```

Or in PowerShell:

```powershell
.\start.ps1
```

This checks ports `8000` and `5173`, launches Uvicorn (`backend\run.py`) and Vite (`npm run dev`) in separate terminals using space-safe single-quoted paths, and prints:

- **Frontend App**: `http://localhost:5173` (or `http://127.0.0.1:5173`)
- **Backend API**: `http://127.0.0.1:8000`
- **Health Check**: `http://127.0.0.1:8000/health`
- **Swagger API Docs**: `http://127.0.0.1:8000/docs`

To run manually in two separate terminals:

```powershell
# Terminal 1 (Backend)
cd backend
.\venv\Scripts\python.exe run.py

# Terminal 2 (Frontend)
cd frontend
npm run dev
```

---

## 8. Connecting TallyPrime XML / Accounting CSV Exports

CarbonKhata supports **file-based** TallyPrime XML and accounting CSV imports through **Records → Tally Import**:

1. **Export from TallyPrime**:
   - Open your company in TallyPrime → **Display More Reports → Day Book** (or **Voucher Register** for Purchase/Expense vouchers) → set the reporting period → **Export (Alt+E)** → choose **XML (Data Interchange)** or **CSV/Excel**.
2. **Import into CarbonKhata**:
   - Upload the exported XML or CSV file in **Tally Import**.
   - XML parsing uses `defusedxml.ElementTree` (DTD, external entities, and XXE disabled; bounded to 10 MiB / 5,000 rows).
   - For CSV files, map columns and optionally save a reusable mapping preset (`tallyprime` or `generic_accounting`).
3. **Review Reconciliation Preview Before Commit**:
   - Physical quantity (`kWh`, `L`, `kg`, `MT`, `m³`) and financial amount (`amount_inr`) are kept strictly separate. Rows with only rupee amounts are flagged **`needs_physical_quantity`** rather than inventing quantities.
   - Credit notes/returns, exact duplicates, and conflicting values are flagged before committing to the ledger.
4. **Optional Read-Only Local Connector Note**:
   - `TALLY_CONNECTOR_URL` in `backend\.env` stores an optional **loopback-only**, read-only endpoint configuration (`TallyConnectorConfig`). CarbonKhata never auto-probes or writes back to TallyPrime.

---

## 9. Verification Commands (For Later Use)

When ready to run tests, static checks, and builds:

```powershell
# Backend unit tests
cd backend
.\venv\Scripts\python.exe -m pytest tests/ -v

# Frontend lint, type check, and production build
cd frontend
npm run lint
npx tsc --noEmit
npm run build
```

> **Known Legacy Test Note (`TEST-01`)**: `backend/tests/test_bill_extractor.py` asserts `confidence_score >= 0.90` and `len(suggested_stages) == 4`. Because CarbonKhata removed fabricated confidence scores (`confidence_score=None`) and placeholder stage allocations (`suggested_stages=[]`), that legacy test is expected to fail until the test itself is updated for the honest contract. See [KNOWN_ISSUES.md](KNOWN_ISSUES.md).

---

## Troubleshooting

| Symptom | Cause | Resolution |
| :--- | :--- | :--- |
| `Python 3.12 was not found` | Microsoft Store alias stub (`WindowsApps\python.exe`) | Install Python 3.12 from python.org and ensure it precedes `WindowsApps` in `PATH`. |
| `Port 8000` or `5173 is already in use` | Prior dev server still running | Close the existing terminal window or stop the listener on that port. |
| `ConfigurationError` in production | Missing `SESSION_SECRET`, `COOKIE_SECURE=false`, or missing PostgreSQL `DATABASE_URL` | Fail-closed behavior; configure required production variables explicitly in the host environment. |
| `Manual mode` shown in AI status | Neither `AMD_TOKENLAB_API_KEY` nor `GEMINI_API_KEY` is configured | Expected; all deterministic accounting, planning, and reporting features work without cloud keys. |
| Scanned PDF/image says `manual_required` | Cloud consent is `local_only`, or no vision-capable provider is configured | Expected; binary images are never decoded as raw text. Enable consent or enter values manually. |
| PowerShell blocks `.\setup.ps1` | Script execution policy | Run `setup.bat` or `powershell.exe -ExecutionPolicy Bypass -File .\setup.ps1`. |
| Devanagari glyphs in jsPDF export | Standard Helvetica PDF font lacks Devanagari glyph coverage | Use the browser's Print-to-PDF workflow (`@media print` light stylesheet) for full Devanagari rendering. |
