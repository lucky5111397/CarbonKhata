# CarbonKhata — Testing & Verification Guide

This guide documents the automated and manual checks available for contributors and maintainers. All core tests run offline with no paid APIs or production credentials required.

---

## 1. Backend Unit, Integration & Acceptance Tests

Always run backend tests against a **disposable SQLite database** with `GEMINI_API_KEY` set to a single space (in Windows PowerShell, an empty string removes the variable and allows `load_dotenv` to read `backend/.env`).

### Windows PowerShell

```powershell
cd backend
$env:APP_ENV = "test"
$env:DATABASE_MODE = "sqlite_dev"
$env:DATABASE_URL = "sqlite:///$($env:TEMP -replace '\\','/')/ck_test.db"
$env:PRIVATE_STORAGE_DIR = "$env:TEMP\ck_test_uploads"
$env:SESSION_SECRET = "local-test-session-secret-not-for-production"
$env:COOKIE_SECURE = "false"
$env:GEMINI_API_KEY = " "
.\venv\Scripts\python.exe -m pytest tests -q --tb=short
```

### Linux / macOS

```bash
cd backend
APP_ENV=test \
DATABASE_MODE=sqlite_dev \
DATABASE_URL="sqlite:////tmp/ck_test.db" \
PRIVATE_STORAGE_DIR="/tmp/ck_test_uploads" \
SESSION_SECRET="local-test-session-secret-not-for-production" \
COOKIE_SECURE=false \
GEMINI_API_KEY=" " \
pytest tests -q --tb=short
```

### Test Suites (`backend/tests/`)

| File | Coverage |
| :--- | :--- |
| `test_audit.py` | Core Scope 1–3 calculation engine, Pareto hotspots, circularity index |
| `test_bill_extractor.py` | Honest non-fabricating bill parsing, single-line period parsing, split numbers |
| `test_chat.py` | Offline `manual_mode` chat engine and grounded responses |
| `test_quick_estimator.py` | 30-second plant setup estimator and unit alias normalization |
| `test_ai_provider_reliability.py` | Circuit breaker, redaction, refusal handling, and zero-call `/status` |
| `test_deployment_config.py` | Production fail-closed config validation (`APP_ENV`, `DATABASE_MODE`, HTTPS origins) |
| `test_platform_v2.py` | Auth, RBAC, CSRF, ledger duplicates/conflicts, Tally XML XXE protection, buyer allowlist |
| `test_final_integration.py` | End-to-end integration regressions, independent math fixtures, fresh Alembic schema check |
| `test_phase1_acceptance.py` | Evidence scoring monotonicity, anomaly checks, two-period bridge, exact B&B optimizer, factor provenance |
| `test_phase2_acceptance.py` | MSME financing simulator, buyer target negotiation, implementation impact tracking, offline Carbon CFO, Carbon Passport QR verification & revocation |

---

## 2. Database Migration Validation

Test migrations on a **fresh disposable database** before running against any populated database:

```powershell
cd backend
$env:APP_ENV = "test"
$env:DATABASE_MODE = "sqlite_dev"
$env:DATABASE_URL = "sqlite:///$($env:TEMP -replace '\\','/')/ck_migrate_check.db"
$env:PRIVATE_STORAGE_DIR = "$env:TEMP\ck_migrate_uploads"
$env:SESSION_SECRET = "local-migration-check-secret-0123456789"
$env:COOKIE_SECURE = "false"
.\venv\Scripts\alembic.exe upgrade head
.\venv\Scripts\alembic.exe current
.\venv\Scripts\alembic.exe heads
.\venv\Scripts\alembic.exe check
```

To verify PostgreSQL DDL syntax offline without a live server:

```powershell
cd backend
$env:DATABASE_MODE = "postgres"
$env:DATABASE_URL = "postgresql://placeholder:placeholder@127.0.0.1:5432/carbonkhata"
.\venv\Scripts\alembic.exe upgrade head --sql
```

Current migration head: `0004_gemini_only_consent` (32 application tables + `alembic_version`).

---

## 3. Frontend Lint, Type Checks & Production Build

```bash
cd frontend
npm run lint
npx tsc -p tsconfig.app.json --noEmit
npx tsc -p tsconfig.node.json --noEmit
npm run build
```

Verify that `frontend/dist/` contains no backend secrets or API keys before publishing or deploying.

---

## 4. End-to-End Browser Scripts (Optional)

Two synthetic Playwright scripts are included under `frontend/tests/`:

- `frontend/tests/supplier-journey.mjs` — Supplier workflow walkthrough against a disposable test server
- `frontend/tests/passport.e2e.mjs` — Carbon Passport issuance, buyer verification, allowlist, and revocation checks

Both require a running disposable API (`APP_ENV=test`), a local frontend preview, and Playwright installed separately (`CK_E2E_API_URL`, `CK_E2E_APP_URL`, `CK_E2E_PLAYWRIGHT`). Neither touches real data or production environments.

---

## 5. Localization Parity Check

When adding or editing keys in `frontend/src/locales/en.json` or `frontend/src/locales/hi.json`, verify both files contain the exact same key set.

---

## 6. Secret Scanning & Security Checks

If [Gitleaks](https://github.com/gitleaks/gitleaks) is installed:

```bash
gitleaks git --redact --no-banner
gitleaks dir . --redact --no-banner
```

Check frontend dependency advisories without forcing breaking downgrades:

```bash
cd frontend
npm audit
```

See [KNOWN_ISSUES.md](KNOWN_ISSUES.md) for current dependency notes and limitations.
