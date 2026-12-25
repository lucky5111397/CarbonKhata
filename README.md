<div align="center">

<img src="docs/brand/carbonkhata-logo-light.png" alt="CarbonKhata Logo" width="520" />

# CarbonKhata

### Carbon Accounting &amp; Financial Decision-Support Platform for MSME Suppliers

**Team AUTOBOT** — Build to Lead Challenge 2026–27 (BIMTECH × Reskilll) · Track: *Sustainability &amp; Climate*

[![Status](https://img.shields.io/badge/Status-Implemented%2C_Untested-005F4B.svg?style=for-the-badge)](docs/IMPLEMENTATION_STATUS.md)
[![FastAPI](https://img.shields.io/badge/FastAPI-Python_3.12-00876C.svg?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![React 19](https://img.shields.io/badge/React-19-102A43.svg?style=for-the-badge&logo=react&logoColor=61DAFB)](https://react.dev)
[![TypeScript](https://img.shields.io/badge/TypeScript-Vite_PWA-3178C6.svg?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![License](https://img.shields.io/badge/License-MIT-005F4B.svg?style=for-the-badge)](LICENSE)

</div>

---

## Project Overview

**CarbonKhata** is a software-only carbon accounting and financial decision-support platform designed for Indian MSME suppliers. Built on top of the open-source [EcoSpot](https://github.com/sizwinz/EcoSpot) foundation (`MIT` License, commit `6b467b26d28e60f88a42dd53ec7153c52ee3def4`), it helps small and medium manufacturers turn electricity bills, fuel logs, purchase records, and TallyPrime exports into an auditable Scope 1, 2, and 3 ledger (*Khata*), evaluate budget-constrained reduction measures with transparent ROI/payback math, and share supplier-approved buyer reports under strict role-based access control.

> **Current Status**: **Implemented, untested.** Source code across backend infrastructure, AI provider abstraction, calculation engines, API routers, frontend design system, and application views has been written, but automated tests, lint checks, type checks, production builds, database migrations, live AI provider probes, and browser QA have **not** been executed in this session. See [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md) for the section-by-section ledger and remaining manual steps.

---

## Official Problem Statement

- **Hackathon**: Build to Lead Challenge 2026–27 (`BIMTECH × Reskilll`)
- **Track**: Sustainability &amp; Climate
- **Problem Statement**: *Emissions tracking for MSME suppliers*
- **Description**: Large companies increasingly ask their suppliers to report emissions. Build a solution that estimates an MSME's carbon footprint from electricity bills, fuel use, and purchase records, and recommends the reductions with the best return.

---

## Platform Scope

CarbonKhata is **100% software-based** (no IoT sensors, Arduino, or Raspberry Pi required):

- **Data &amp; Access Foundation**: SQLAlchemy 2.0 + Alembic schema (25 tables for SQLite dev / PostgreSQL prod), Argon2id password hashing, HttpOnly `ck_session` + double-submit `ck_csrf` cookies, org/facility RBAC (`owner`, `operator`, `buyer_reviewer`), optimistic `version` locking, copyable single-use expiring invitations, and secret-free audit logs.
- **Evidence &amp; Ingestion**: Private server-side document storage (15 MiB cap, magic-byte checks, encrypted-PDF detection, bounded image rendering via `pypdfium2`), local-first digital PDF/TXT/CSV parsing, opt-in cloud vision/text extraction (AMD Token Lab `Qwen3.8-27B` primary, Google Gemini `gemini-3.5-flash-lite` optional fallback, with PII/secret redaction and untrusted-data prompt framing), and `defusedxml`-based TallyPrime XML / configurable accounting CSV import.
- **Deterministic Calculation Authority**: Python `Decimal`-only ledger engine separating active unique records from exact duplicates and conflicts, version-locked `FactorVersion` snapshots (`Demo v1` illustrative factors kept strictly separate from `Reference Preset v1`), `fuel_purchase` vs `fuel_consumption` double-count prevention, unit normalization, and GERC bill component decomposition.
- **Investment Planning &amp; Forecasting**: Budget-constrained upgrade evaluator (payback, simple return, NPV, guarded single-sign-change IRR, greedy heuristic portfolio labeled non-optimal, EN/HI explanations), tariff/budget sensitivity simulator, implementation follow-up tracker, consumption-vs-factor bridge decomposition, and rolling baseline forecasts flagged `Insufficient history` below threshold.
- **Supplier-Controlled Buyer Sharing**: Lifecycle state machine (`draft` → `review_required` → `ready_for_approval` → `approved` → `shared`, plus `withdrawn`/`superseded`), immutable `ReportRevision` snapshots, strict 20-field server-side buyer allowlist, multi-facility rollup disclosing missing sites and boundary overlaps, and buyer clarification Q&amp;A threads.
- **Design System &amp; Localization**: shadcn/ui primitives on Pearl Light / Obsidian Dark semantic tokens, English &amp; Hindi (`en`/`hi`) localization, formula-safe CSV exports, lazy-loaded jsPDF internal/buyer reports, and Workbox PWA rules that never cache `/api/*` or private documents.
- **Isolated Sample Workspace**: Repeatable **Kanpur Metal Works** sandbox (`is_demo_sandbox=True`) alongside the four preserved Gujarat industrial presets inherited from EcoSpot (Textile, Foundry, Chemical/Pharma, Food &amp; Dairy).

> **Disclaimer**: Illustrative demo factors and supplier-reported estimates are for internal decision support and demonstration only — they are **not** regulatory compliance filings or external assurance.

---

## Technology Stack

| Layer | Key Technologies |
| :--- | :--- |
| **Frontend** | React 19, TypeScript, Vite, Tailwind CSS 3, shadcn/ui + Radix UI Primitives, Recharts, Lucide React, Sonner, jsPDF + jsPDF-AutoTable, `react-markdown`, `vite-plugin-pwa` (Workbox) |
| **Backend** | Python 3.12 (3.11+ compatible), FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2, Alembic, `psycopg[binary]`, `argon2-cffi`, `httpx`, `pypdf`, `pypdfium2`, Pillow, `defusedxml`, `python-dotenv`, `python-multipart` |
| **Database** | Explicit `sqlite_dev` mode (`backend/.data/carbonkhata.db`) for local development; explicit `postgres` mode (`DATABASE_URL`) for production — zero silent fallback |
| **Optional AI** | Primary: **AMD Token Lab** (`Qwen3.8-27B`, OpenAI-compatible REST endpoint) · Optional fallback: **Google Gemini** (`gemini-3.5-flash-lite` REST API) · Local/manual deterministic mode works with no API keys |

---

## Quick Windows Start

```bat
:: 1. First-time setup (checks Python/Node, creates venv, installs deps, copies missing .env files)
setup.bat

:: 2. Initialize the local database manually (NOT run automatically by setup/start)
cd backend
venv\Scripts\python.exe scripts\init_db.py
venv\Scripts\python.exe scripts\create_owner.py
:: Optional isolated demo workspace:
venv\Scripts\python.exe scripts\seed_demo.py
cd ..

:: 3. Start both FastAPI backend and Vite frontend
start.bat
```

Or in PowerShell:

```powershell
.\setup.ps1
.\start.ps1
```

Both `setup.ps1` and `start.ps1` handle Windows paths with spaces safely, never overwrite existing `.env` files, and never drop or auto-seed databases. Full step-by-step instructions (including TallyPrime export/import, manual AI diagnostics, and verification commands for later) live in [docs/LOCAL_SETUP.md](docs/LOCAL_SETUP.md).

### Local Service URLs

- **Frontend App**: `http://localhost:5173` (or `http://127.0.0.1:5173`)
- **Backend API**: `http://127.0.0.1:8000`
- **Health Check**: `http://127.0.0.1:8000/health`
- **Interactive OpenAPI Docs**: `http://127.0.0.1:8000/docs`

---

## Environment Configuration

- **`frontend/.env`**: contains only `VITE_API_URL=http://127.0.0.1:8000/api`. Never put backend secrets or tokens in Vite env files.
- **`backend/.env`**: configures `APP_ENV`, `DATABASE_MODE`, `DATABASE_URL`, `PRIVATE_STORAGE_DIR`, `SESSION_SECRET`, `COOKIE_SECURE`, `SESSION_TTL_HOURS`, `CORS_ORIGINS`, optional `AMD_TOKENLAB_API_KEY` / `AMD_TOKENLAB_BASE_URL` / `AMD_TOKENLAB_MODEL`, optional `GEMINI_API_KEY` / `GEMINI_MODEL`, and optional read-only `TALLY_CONNECTOR_URL`.

No API keys are required to run CarbonKhata in manual/local mode. Full reference: [docs/ENVIRONMENT_VARIABLES.md](docs/ENVIRONMENT_VARIABLES.md).

---

## Documentation Index

- [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md) — Section 1–12 status ledger, paths, manual steps, and blockers
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — Component, evidence/ingestion, and approval/sharing Mermaid diagrams
- [docs/LOCAL_SETUP.md](docs/LOCAL_SETUP.md) — Windows setup, DB init, owner account, demo seed, AI diagnostics, TallyPrime connector notes
- [docs/ENVIRONMENT_VARIABLES.md](docs/ENVIRONMENT_VARIABLES.md) — Complete backend &amp; frontend environment variable reference
- [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) — Status of `CALC-01..06`, `BUG-01..08`, `SEC-01..02`, `DEBT-01..03`, and `TEST-01`
- [docs/CODEBASE_AUDIT.md](docs/CODEBASE_AUDIT.md) — Historical upstream baseline audit (preserved)
- [docs/UPSTREAM_README.md](docs/UPSTREAM_README.md) — Archived original EcoSpot README (preserved)
- [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) — Open-source attribution and MIT license text

---

## Reference Links

- [AMD Token Lab Documentation](https://tokenlab.amd.com/) — OpenAI-compatible inference platform (`Qwen3.8-27B` primary model configuration)
- [Qwen3.8-27B](https://huggingface.co/Qwen) — Configured primary model ID (`AMD_TOKENLAB_MODEL=Qwen3.8-27B`)
- [Google Gemini API Documentation](https://ai.google.dev/gemini-api/docs) — Optional fallback provider (`gemini-3.5-flash-lite`)
- [shadcn/ui Documentation](https://ui.shadcn.com/) — Accessible component primitives used with Tailwind CSS and Radix UI

---

## Team AUTOBOT

- **Lucky Gupta** — Team Leader
- **Prince Pandey** — Team Member
- **Aaditya Prajapati** — Team Member

---

## Open-Source Acknowledgements

CarbonKhata builds upon the open-source [EcoSpot](https://github.com/sizwinz/EcoSpot) repository (upstream commit `6b467b26d28e60f88a42dd53ec7153c52ee3def4`), originally created by the **EcoSpot Team (HackOut'26 DA-IICT)**. Team AUTOBOT does not claim authorship of the upstream EcoSpot codebase. Complete commit history, copyright notice, and license terms are preserved in [LICENSE](LICENSE), [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), and [docs/UPSTREAM_README.md](docs/UPSTREAM_README.md).

---

## License

MIT License — see [LICENSE](LICENSE).
