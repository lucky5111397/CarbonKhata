<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/brand/carbonkhata-logo-dark.png" />
  <source media="(prefers-color-scheme: light)" srcset="docs/brand/carbonkhata-logo-light.png" />
  <img src="docs/brand/carbonkhata-logo-light.png" alt="CarbonKhata Logo" width="520" />
</picture>

# CarbonKhata

**Measure Carbon. Reduce Costs. Build a Sustainable Future.**

Carbon accounting and financial decision-support platform for MSME suppliers.

[Live Application](https://carbonkhata-j1dd.onrender.com) · [Demo Guide](docs/DEMO_GUIDE.md) · [Architecture](docs/ARCHITECTURE.md) · [API Docs](docs/LOCAL_SETUP.md#local-service-urls)

[![React 19](https://img.shields.io/badge/React-19-102A43?logo=react&logoColor=61DAFB)](https://react.dev)
[![TypeScript](https://img.shields.io/badge/TypeScript-Vite_PWA-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Python_3.12-005F4B?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![PostgreSQL](https://img.shields.io/badge/Database-SQLite_%7C_PostgreSQL-00876C?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-005F4B)](LICENSE)

</div>

---

## Overview

**CarbonKhata** is an open-source, software-only carbon accounting and financial decision-support platform built for micro, small, and medium enterprise (MSME) suppliers. It turns electricity bills, fuel logs, material purchase records, and TallyPrime exports into an evidence-linked Scope 1, 2, and 3 ledger (*Khata*), evaluates budget-constrained reduction opportunities with transparent ROI and payback calculations, and enables supplier-approved buyer reporting under strict role-based access control.

No IoT sensors, hardware kits, or paid AI API keys are required to run core workflows. CarbonKhata is designed to run locally or in self-hosted cloud deployments with deterministic Python `Decimal` calculation engines, explicit data honesty guards, and optional Google Gemini integration for enhanced document parsing and chat.

> **Disclosure Boundary**: CarbonKhata supports internal decision-making and supplier-reported disclosures. Financial returns are estimates based on entered assumptions, emission factors clearly distinguish illustrative sample values from published references, and outputs do not constitute regulatory certification or third-party assurance.

---

## The Problem CarbonKhata Solves

Large enterprises and export buyers increasingly ask MSME suppliers for facility-level emissions disclosures, yet most smaller manufacturers lack dedicated sustainability teams or costly enterprise platforms. Spreadsheets routinely mix rupees with physical units, double-count duplicate bills, fill missing values with guesses, or celebrate falling emissions caused simply by lower factory output.

CarbonKhata addresses these gaps by providing:

- **Honest data ingestion** that keeps unknown values (`null`) distinct from explicit zeros (`0`), flags duplicates and conflicting records before approval, and preserves evidence lineage.
- **Financial clarity alongside carbon math**, comparing reduction measures by net savings, payback, NPV, and guarded IRR so owners can prioritize practical investments.
- **Controlled supplier-to-buyer sharing**, exposing only a strict 20-field allowlist so suppliers never leak electricity tariffs, raw invoices, purchase prices, revenue, or capital budgets.

---

## Key Features

| Category | Capability | Mode |
| :--- | :--- | :--- |
| **Carbon Accounting** | Authoritative Python `Decimal` Scope 1, 2, and 3 calculations, unit normalization, exact `kg CO₂e / unit` intensity, and version-locked `FactorVersion` provenance (25 adoptable published references, 15 audit guidance items, plus isolated `Demo v1` factors) | Live (local) |
| **Document Review & Ingestion** | Private server-side uploads (`15 MiB` cap, magic-byte checks, encrypted PDF rejection, bounded `pypdfium2` rendering), split `invoice_number` / `account_number` fields, local digital PDF/TXT/CSV parsing, and non-fabricating `manual_required` fallback | Live (local) · Cloud AI optional |
| **Optional Cloud AI** | Redacted, consent-gated Google Gemini (`gemini-3.5-flash-lite`) extraction for scanned PDFs/images and enhanced chat responses; runs cleanly with no API key configured | Optional (`GEMINI_API_KEY`) |
| **Records Ledger & Voice Drafts** | Active-vs-excluded records tracking, exact duplicate and conflict resolution, bidirectional `fuel_purchase` ↔ `fuel_consumption` linking, formula-safe CSV export/import, and local English/Hindi/Hinglish voice/transcript drafting (no audio stored, no external API calls) | Live (local) |
| **TallyPrime Integration** | `defusedxml`-protected TallyPrime XML and configurable accounting CSV imports with `needs_physical_quantity` guards on rupee-only rows and credit-note handling | Live (file-based) · Connector config optional |
| **Evidence Quality & Anomalies** | Monotone 0–100 internal self-assessment indicator (`insufficient_information` guarded), coverage breakdowns, lineage drilldown, and 8 non-accusatory anomaly checks (MAD/IQR/zero-spread/gaps/production/intensity) with audited review workflow | Live (local) |
| **Hotspots & Efficiency Trends** | Pareto 80/20 emission hotspot analysis, Scope 1–3 resource and energy flow visualization, rolling baseline forecasts, and two-period signed decomposition bridge (production vs efficiency vs factor effects) | Live (local) |
| **Upgrade Planning & Optimization** | Exact `Decimal` branch-and-bound portfolio optimizer (greedy fallback + independent verifier) across Zero Investment, Fixed Budget, and Buyer Target modes, 6 objectives, dependencies/exclusions/resource caps, and 9 zero-investment operational checklists | Live (local) |
| **Financial Simulator & MSME Financing** | What-if scenario comparisons with NPV/payback/guarded IRR, offline versioned registry of 10 Indian MSME green financing schemes (`verified_active`, `verification_required`, `expired_inactive`), and `Decimal` loan/subsidy simulator supporting `0%` interest | Live (local, illustrative estimates) |
| **Impact Tracking & Buyer Targets** | 8-stage implementation workflow with immutable frozen forecasts, `overlap_group` deduplication, tariff-vs-physical savings separation, and 9-state supplier-controlled buyer reduction target negotiation | Live (local) |
| **Carbon CFO Assistant** | Read-only deterministic assistant answering emissions, evidence, target feasibility, financing, and checklist questions in English, Hindi, and Hinglish using live backend calculations | Live (local) · Cloud AI optional |
| **Carbon Passport & Buyer Sharing** | Lifecycle state machine (`draft` → `approved` → `shared` / `withdrawn`), 20-field server-side allowlist, multi-facility rollup, clarification Q&A, jsPDF/print reports, and verifiable Carbon Passports with pure-Python ISO/IEC 18004 QR SVGs and immediate revocation | Live (local) |
| **Multi-Facility, Auth & Localization** | Multi-organisation and multi-facility RBAC (`owner`, `operator`, `buyer_reviewer`), Argon2id auth, HttpOnly/CSRF cookies, Pearl Light / Obsidian Dark themes, English and Hindi (`en`/`hi`) localization, and installable PWA | Live (local) |
| **Sample Workspace & Presets** | Isolated **Kanpur Metal Works** sandbox (`is_demo_sandbox=True`) plus 4 preserved Gujarat industry quick-estimate presets (Textile, Foundry, Chemical, Food & Dairy) | Illustrative sample data |

---

## Product Screenshots

Captured directly from the running application using the isolated **Kanpur Metal Works** sample workspace (illustrative synthetic data only).

| Overview Dashboard | Records Ledger |
| :---: | :---: |
| ![Overview Dashboard](docs/screenshots/overview-dashboard.png) | ![Records Ledger](docs/screenshots/records-ledger.png) |

| Document Review | Emission Hotspots |
| :---: | :---: |
| ![Document Review](docs/screenshots/document-review.png) | ![Emission Hotspots](docs/screenshots/emission-hotspots.png) |

| Upgrade Planner | Financial & Scenario Simulator |
| :---: | :---: |
| ![Upgrade Planner](docs/screenshots/upgrade-planner.png) | ![Financial Simulator](docs/screenshots/financial-simulator.png) |

| Carbon CFO Assistant | Reports & Carbon Passport |
| :---: | :---: |
| ![Carbon CFO Assistant](docs/screenshots/carbon-cfo.png) | ![Reports and Carbon Passport](docs/screenshots/carbon-passport.png) |

---

## How It Works

1. **Create a workspace or explore the sample**: Start with an empty facility checklist or open the isolated **Kanpur Metal Works** sample sandbox.
2. **Collect evidence**: Upload utility bills, fuel logs, CSVs, or TallyPrime XML exports—or draft records manually / via local voice transcript. Human review is required before committing records to the ledger.
3. **Verify quality & compute emissions**: Duplicate and conflicting entries are flagged, emission factors are version-locked with explicit provenance, and Scope 1/2/3 totals and intensity are calculated with Python `Decimal`.
4. **Prioritize reductions & model financing**: Compare two-period efficiency changes, run the exact optimizer across Zero Investment, Fixed Budget, or Buyer Target modes, simulate scenarios, and evaluate MSME financing options.
5. **Track outcomes & share selectively**: Freeze forecasts during implementation tracking, approve reports through the lifecycle state machine, and share allowlisted summaries or revocable Carbon Passports with buyers.

---

## System Architecture

```mermaid
flowchart LR
    subgraph Client["Frontend (React 19 + TypeScript + Vite PWA)"]
        UI["Supplier & Buyer Views\n(EN/HI, Light/Dark, Carbon CFO)"]
        API_CLIENT["API Client\n(HttpOnly Cookies + CSRF)"]
        SW["Workbox PWA\n(Static Only; /api/* NetworkOnly)"]
    end

    subgraph Backend["Backend (FastAPI + Python 3.12)"]
        MAIN["app/main.py\n(CORS, Security Headers, no-store)"]
        AUTH["Auth, RBAC & Audit\n(Argon2id, 20-Field Allowlist)"]
        ROUTERS["14 API Routers\n(/auth, /orgs, /ledger, /documents,\n/evidence, /factors, /planning,\n/financing, /targets, /reports,\n/audit, /recommend, /simulate, /chat)"]
        ENGINES["Python Decimal Engines\n(Emissions, Quality, Optimizer,\nFinancing, Targets, Passport QR,\nCarbon CFO)"]
    end

    subgraph Storage["Persistence"]
        DB[("SQLAlchemy 2 + Alembic\n32 App Tables + alembic_version\n(SQLite Dev / PostgreSQL Prod)")]
        FILES[("Private Upload Storage\n(UUID Files, Outside public/)")]
    end

    subgraph Optional["Optional External AI"]
        GEMINI["Google Gemini REST API\n(Opt-in Consent Only)"]
    end

    UI --> API_CLIENT
    SW -. "Bypasses Cache" .- API_CLIENT
    API_CLIENT --> MAIN --> AUTH --> ROUTERS --> ENGINES
    ENGINES --> DB
    ROUTERS --> FILES
    ROUTERS -. "Optional gemini_only" .-> GEMINI
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for ingestion, approval, storage, and voice privacy diagrams.

---

## Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 19, TypeScript, Vite, Tailwind CSS 3, shadcn/ui + Radix UI, Recharts, Lucide React, Sonner, jsPDF + jsPDF-AutoTable, `react-markdown`, `vite-plugin-pwa` (Workbox), `oxlint` |
| **Backend** | Python 3.12 (3.11+ compatible), FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2, Alembic, `psycopg[binary]`, `argon2-cffi`, `httpx`, `pypdf`, `pypdfium2`, Pillow, `defusedxml`, `python-dotenv`, `python-multipart` |
| **Database** | Explicit `sqlite_dev` mode (`backend/.data/carbonkhata.db`) for local development; explicit `postgres` mode (`DATABASE_URL`) for production—no silent fallback |
| **Optional AI** | Google Gemini REST API (`gemini-3.5-flash-lite`, `GEMINI_API_KEY`); core platform runs fully offline without any API key |
| **Deployment** | Render Blueprint (`render.yaml`) — FastAPI web service with persistent disk + static frontend site |

---

## Getting Started

### Prerequisites

- **Git** (`2.x`)
- **Python 3.12** recommended (`3.11+` compatible)
- **Node.js LTS** (20/22/24) and **npm**

### Windows (Quick Setup)

```bat
:: 1. Clone the repository
git clone https://github.com/lucky5111397/CarbonKhata.git
cd CarbonKhata

:: 2. Install dependencies and copy missing .env templates (never overwrites existing .env files)
setup.bat

:: 3. Initialize the local database and create an owner account (explicit manual steps)
cd backend
venv\Scripts\python.exe scripts\init_db.py
venv\Scripts\python.exe scripts\create_owner.py --email owner@example.com --name "Owner Name" --org-name "My Works" --facility-name "Main Plant"

:: Optional: seed the isolated Kanpur Metal Works sample workspace
venv\Scripts\python.exe scripts\seed_demo.py --email owner@example.com
cd ..

:: 4. Start backend and frontend
start.bat
```

PowerShell equivalents (`.\setup.ps1` and `.\start.ps1`) are also provided.

### macOS / Linux (Manual Setup)

```bash
git clone https://github.com/lucky5111397/CarbonKhata.git
cd CarbonKhata

# Backend
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp -n .env.example .env
python scripts/init_db.py
python scripts/create_owner.py --email owner@example.com --name "Owner Name" --org-name "My Works" --facility-name "Main Plant"

# Frontend (new terminal)
cd ../frontend
npm ci
cp -n .env.example .env
npm run dev
```

Full setup details and troubleshooting: [docs/LOCAL_SETUP.md](docs/LOCAL_SETUP.md).

---

## Environment Configuration

Backend and frontend configuration are kept strictly separated. Templates are tracked at [`backend/.env.example`](backend/.env.example) and [`frontend/.env.example`](frontend/.env.example).

| File | Key Variables | Notes |
| :--- | :--- | :--- |
| **`frontend/.env`** | `VITE_API_URL` | Public API base URL only (default `http://127.0.0.1:8000/api`). Never place secrets in Vite variables. |
| **`backend/.env`** | `APP_ENV`, `DATABASE_MODE`, `DATABASE_URL`, `PRIVATE_STORAGE_DIR`, `SESSION_SECRET`, `COOKIE_SECURE`, `SESSION_TTL_HOURS`, `CORS_ORIGINS`, `APP_BASE_URL` | Production fails closed if PostgreSQL, HTTPS origins, persistent disk path, secure cookies, or `SESSION_SECRET` are missing. |
| **`backend/.env` (optional)** | `GEMINI_API_KEY`, `GEMINI_MODEL`, `TALLY_CONNECTOR_URL` | Leave blank to run fully offline in local deterministic mode. |

Complete reference: [docs/ENVIRONMENT_VARIABLES.md](docs/ENVIRONMENT_VARIABLES.md).

---

## Local Development

Once started, local services run at:

- **Frontend Application**: `http://127.0.0.1:5173`
- **Backend API**: `http://127.0.0.1:8000`
- **Health Check**: `http://127.0.0.1:8000/health`
- **Interactive OpenAPI Docs**: `http://127.0.0.1:8000/docs`

Sample input files for testing local bill parsing and imports live in `frontend/public/samples/` and `docs/samples/`.

---

## Testing

All automated tests run offline against disposable SQLite databases with no external API keys required:

```bash
# Backend tests (use disposable DB + GEMINI_API_KEY=" " so .env keys are ignored)
cd backend
pytest tests -q --tb=short

# Alembic migration check on a disposable DB
alembic upgrade head && alembic check

# Frontend lint, type checks, and production build
cd ../frontend
npm run lint
npx tsc -p tsconfig.app.json --noEmit
npx tsc -p tsconfig.node.json --noEmit
npm run build
```

See [docs/TESTING.md](docs/TESTING.md) for OS-specific environment commands and Playwright E2E scripts under `frontend/tests/`.

---

## API Documentation

FastAPI serves live OpenAPI documentation at `/docs` and ReDoc at `/redoc`. The 14 API routers mounted under `/api` cover:

| Prefix | Purpose |
| :--- | :--- |
| `/api/auth` | Sign up, sign in, logout, CSRF token, session context, preferences, demo sandbox |
| `/api/orgs` | Organisation, facilities, reporting periods, members, invitations, buyer relationships, audit events |
| `/api/ledger` | Activity records, revisions, duplicate/conflict resolution, calculations, CSV/Tally import, local voice parsing |
| `/api/documents` | Private upload, local/Gemini extraction, confirmation, authenticated download, deletion |
| `/api/evidence` | Coverage ratios, 0–100 self-assessment indicator, lineage drilldown, anomaly alerts and reviews |
| `/api/factors` | Factor registry, audit guidance, reference adoption, owner approval |
| `/api/planning` | Upgrade options, exact optimizer, operational checklists, scenarios, implementations, trends/comparisons |
| `/api/financing` | MSME scheme registry, matching, `Decimal` loan/subsidy simulator, saved financing scenarios |
| `/api/targets` | Buyer reduction target lifecycle, feasibility evaluation, counterproposal previews, revisions |
| `/api/reports` | Report lifecycle, 20-field buyer preview/feed/rollup, access grants, exports, clarifications, Carbon Passports & QR verify |
| `/api/audit`, `/api/recommend`, `/api/simulate`, `/api/chat` | Quick-estimate presets, tariff decomposition, legacy simulations, deterministic Carbon CFO / optional Gemini chat |

---

## Security & Privacy

- **Authentication & Sessions**: Argon2id password hashing, HttpOnly `SameSite=Lax` `ck_session` cookies (SHA-256 token hashes stored at rest), and double-submit `ck_csrf` protection.
- **Buyer Data Boundary**: Server-side 20-field allowlist plus recursive forbidden-key filtering on buyer feeds, rollups, exports, Carbon Passports, and buyer-mode chat.
- **File & XML Protection**: `15 MiB` upload cap, magic-byte validation, encrypted PDF rejection, bounded image rendering, private UUID storage, `Cache-Control: no-store, private`, and `defusedxml` parsing for TallyPrime XML.
- **Voice Privacy**: Zero raw audio uploaded or stored (`audio` fields rejected with HTTP `422`), explicit consent gating, and deterministic local transcript parsing.
- **Optional AI Redaction**: Sensitive identifiers (keys, tax, bank, and contact details) are redacted before any consented Google Gemini call, and document text is framed as untrusted data.
- **PWA Safety**: Workbox caches static assets only; `/api/*` and private routes are strictly `NetworkOnly`.

To report a vulnerability, see [SECURITY.md](SECURITY.md).

---

## Documentation

| Document | Contents |
| :--- | :--- |
| [docs/DEMO_GUIDE.md](docs/DEMO_GUIDE.md) | Step-by-step walkthrough using the sample workspace |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Component, ingestion, lifecycle, schema, and privacy architecture |
| [docs/LOCAL_SETUP.md](docs/LOCAL_SETUP.md) | Cross-platform setup, DB init, owner creation, TallyPrime import, troubleshooting |
| [docs/ENVIRONMENT_VARIABLES.md](docs/ENVIRONMENT_VARIABLES.md) | Full frontend/backend variable reference and Render deployment notes |
| [docs/EMISSION_FACTOR_SOURCES.md](docs/EMISSION_FACTOR_SOURCES.md) | Emission factor provenance tiers, 25 published references, 15 guidance items |
| [docs/EVIDENCE_SCORING.md](docs/EVIDENCE_SCORING.md) | 0–100 self-assessment formula, monotonicity proof, coverage, and 8 anomaly rules |
| [docs/OPTIMIZATION_METHODOLOGY.md](docs/OPTIMIZATION_METHODOLOGY.md) | Exact branch-and-bound solver, 6 objectives, constraints, verifier, and 9 checklists |
| [docs/FINANCING_SOURCES.md](docs/FINANCING_SOURCES.md) | Indian MSME green financing registry and `Decimal` cash-flow simulator |
| [docs/TESTING.md](docs/TESTING.md) | Automated backend, migration, frontend, E2E, and security verification guide |
| [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) | Known limitations, deferred dependency advisories, and resolved defects |
| [docs/CHANGELOG.md](docs/CHANGELOG.md) | Project change history |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Contribution guidelines and pull request workflow |
| [SECURITY.md](SECURITY.md) | Vulnerability reporting policy and security model |
| [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) | Detailed upstream attribution, modifications, and dependency licenses |

---

## Roadmap

- Upgrade `vite-plugin-pwa` / `workbox-build` when a non-breaking release resolves moderate transitive `glob` / `minimatch` advisories.
- Embed a Devanagari-capable font option for direct Hindi `jsPDF` exports (currently supported via browser Print-to-PDF).
- Expand published emission factor coverage and supplier EPD import templates across additional MSME manufacturing clusters.
- Modularize legacy `AuditWizard.tsx` presets and stage editor into smaller components.
- Add automated PostgreSQL integration testing in CI alongside SQLite.

