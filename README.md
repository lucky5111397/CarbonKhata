<div align="center">

<img src="docs/brand/carbonkhata-logo-light.png" alt="CarbonKhata Logo" width="520" />

# CarbonKhata

### Carbon Accounting &amp; Financial Decision-Support Platform for MSME Suppliers

**Team AUTOBOT** — Build to Lead Challenge 2026–27 (BIMTECH × Reskilll) · Track: *Sustainability &amp; Climate*

[![Status](https://img.shields.io/badge/Phase_1-Setup_%26_Rebrand_Complete-005F4B.svg?style=for-the-badge)](docs/CHANGELOG.md)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.168-00876C.svg?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![React 19](https://img.shields.io/badge/React-19.3-102A43.svg?style=for-the-badge&logo=react&logoColor=61DAFB)](https://react.dev)
[![TypeScript](https://img.shields.io/badge/TypeScript-6.0-3178C6.svg?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![License](https://img.shields.io/badge/License-MIT-005F4B.svg?style=for-the-badge)](LICENSE)

</div>

---

## Project Overview

**CarbonKhata** is a software-only carbon accounting and financial decision-support platform designed for Indian MSME suppliers. It builds upon the open-source [EcoSpot](https://github.com/sizwinz/EcoSpot) foundation (`MIT` License, commit `6b467b26d28e60f88a42dd53ec7153c52ee3def4`) and is being developed by **Team AUTOBOT** to help small and medium manufacturers respond to enterprise buyer emissions requests with auditable, financially grounded reduction plans.

> **Current Phase**: **Phase 1 — Cloning, Rebranding, Brand Identity &amp; Local Environment Setup.**  
> No new CarbonKhata-specific product features have been implemented yet; see *Planned CarbonKhata Features* below.

---

## Official Problem Statement

- **Hackathon**: Build to Lead Challenge 2026–27 (`BIMTECH × Reskilll`)
- **Track**: Sustainability &amp; Climate
- **Problem Statement**: *Emissions tracking for MSME suppliers*
- **Description**: Large companies increasingly ask their suppliers to report emissions. Build a solution that estimates an MSME's carbon footprint from electricity bills, fuel use, and purchase records, and recommends the reductions with the best return.

---

## Proposed Solution

CarbonKhata turns routine supplier documents (electricity bills, fuel invoices, and purchase records) into:
1. A structured **Scope 1, Scope 2, and relevant Scope 3** emissions ledger (*Khata*),
2. Automated data-quality checks (duplicate and conflicting record detection — *planned*),
3. **ROI-ranked reduction pathways** showing capital cost, annual savings, and payback period, and
4. **Supplier-approved reports** exportable for enterprise buyers.

The platform is **100% software-based** — no IoT hardware, physical sensors, Arduino, or Raspberry Pi required.

---

## Current vs. Planned Functionality

### Existing Working Functionality (Inherited from EcoSpot Foundation)
- Five-tab React dashboard: **Overview**, **Hotspots (Pareto 80/20)**, **Flow Inspector**, **Solutions**, and **What-If Simulator**.
- Four calibrated Gujarat SME sample presets (Textile, Metal Foundry, Chemical/Pharma, Food &amp; Dairy).
- Scope 1 / 2 / 3 emissions calculation and Pareto hotspot ranking (`emission_engine.py`).
- Sector-matched decarbonization recommendations with search, filter, sort, grid/table views (`circular_recommender.py`, `RecommendationCards.tsx`).
- Interactive What-If simulator with solar offset, scrap blend, and thermal recovery sliders (`scenario_simulator.py`).
- 30-second Quick Setup wizard &amp; advanced process-stage editor (`quick_estimator.py`, `AuditWizard.tsx`).
- Digital PDF / TXT utility bill &amp; coal challan text extraction (`pypdf` + optional Ollama/Gemini + regex fallback).
- Client-side PDF (jsPDF + AutoTable), JSON manifest, and CSV exports.
- Contextual AI chat assistant (optional local Ollama `qwen3:8b` → optional Gemini `2.5-flash` → deterministic policy rules).
- Progressive Web App (PWA) install prompt and offline static asset caching.

### Planned CarbonKhata-Specific Functionality (Phase 2 — Not Yet Implemented)
- MSME supplier onboarding &amp; profile management
- AI-assisted invoice extraction for electricity, fuel, and purchase records
- Duplicate invoice detection &amp; conflicting-record identification
- Version-controlled emission factor registry (shared across backend &amp; frontend)
- Budget-constrained recommendation engine with NPV / ROI / payback analysis
- Supplier-controlled, enterprise-buyer-ready report workflows
- Historical emissions dashboard &amp; enterprise buyer dashboard
- Role-based access control (RBAC) &amp; database persistence
- Production deployment

---

## Technology Stack

| Layer | Technologies (Verified Installed Versions) |
| :--- | :--- |
| **Frontend** | React `19.3.0`, TypeScript `6.0.3`, Vite `8.4.5`, Tailwind CSS `3.4.17`, Radix UI Primitives, Recharts `3.10.1`, Lucide React `1.45.0`, jsPDF `4.2.1`, jsPDF-AutoTable `5.0.8`, react-markdown `10.1.0`, vite-plugin-pwa `1.3.0`, oxlint `1.82.0` |
| **Backend** | Python `3.12.10`, FastAPI `0.168.4`, Uvicorn `0.58.0`, Pydantic `2.14.4`, python-multipart `0.0.37`, pypdf `7.4.2`, python-dotenv `1.2.4`, pytest `9.2.0` |
| **Optional AI** | Local Ollama (`qwen3:8b` via `OLLAMA_BASE_URL`) or Google Gemini REST API (`gemini-2.5-flash` via `GEMINI_API_KEY`) |
| **Runtime** | Node.js `v24.17.0` / npm `11.13.0` (LTS v18+ supported), Python `3.12` (3.11+ compatible) |

---

## System Architecture

```mermaid
flowchart LR
    Browser["React 19 + Vite PWA\n(http://localhost:5173)"]
    API["FastAPI Backend\n(http://127.0.0.1:8000)"]
    Engines["Calculation Engines\n(Emissions, Recommender,\nSimulator, Quick Estimator,\nBill Parser, GERC Tariffs)"]
    Ollama["Optional: Local Ollama\n(qwen3:8b @ :11434)"]
    Gemini["Optional: Gemini REST API\n(gemini-2.5-flash)"]
    Rules["Deterministic Fallback\n(Regex & Policy Rules)"]

    Browser -- "JSON / Multipart HTTP" --> API
    API --> Engines
    Engines -. "Primary AI" .-> Ollama
    Engines -. "Secondary AI" .-> Gemini
    Engines --> Rules
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for sequence and bill-processing diagrams.

---

## Project Folder Structure

```text
CarbonKhata/
├── backend/
│   ├── app/
│   │   ├── main.py                      # FastAPI entrypoint, .env loading, CORS
│   │   ├── models/                      # Pydantic schemas & 4 in-memory presets
│   │   ├── routers/                     # audit, recommend, simulate, chat
│   │   └── services/                    # emission, recommender, simulator, bill, tariff, chat
│   ├── tests/                           # 17 pytest unit tests
│   ├── .env.example                     # Backend environment template
│   ├── requirements.txt                 # Python dependencies (incl. pypdf, python-dotenv)
│   └── run.py                           # Local Uvicorn launcher
├── frontend/
│   ├── public/                          # CarbonKhata SVG/PNG/ICO/PWA icons, photos, samples
│   ├── src/
│   │   ├── components/                  # Dashboard, Wizard, Report, Chat, UI primitives
│   │   ├── data/presetAudits.ts         # Frontend mirror of sample presets
│   │   ├── services/                    # api.ts, csvParser.ts, pdfGenerator.ts
│   │   └── types/                       # audit.ts, chat.ts
│   ├── .env.example                     # Frontend environment template
│   ├── package.json                     # carbonkhata-frontend v1.0.0
│   └── vite.config.ts                   # Vite + PWA manifest configuration
├── sample_data/
│   ├── anand_dairy_audit.csv
│   ├── ankleshwar_chemical_audit.csv
│   ├── rajkot_foundry_audit.csv
│   └── surat_textile_audit.csv
├── docs/
│   ├── brand/                           # Light/dark wordmarks & transparent PNG mark
│   ├── ARCHITECTURE.md                  # Architecture & Mermaid diagrams
│   ├── CHANGELOG.md                     # Change log
│   ├── CODEBASE_AUDIT.md                # Full upstream codebase audit
│   ├── ENVIRONMENT_VARIABLES.md         # Env var reference
│   ├── KNOWN_ISSUES.md                  # Fixed & Phase 2 deferred issues
│   ├── LOCAL_SETUP.md                   # Detailed setup & troubleshooting
│   └── UPSTREAM_README.md               # Archived original EcoSpot README
├── setup.bat / setup.ps1                # One-command Windows setup
├── start.bat / start.ps1                # One-command Windows launcher
├── render.yaml                          # Blueprint reference (autoDeploy: false)
├── THIRD_PARTY_NOTICES.md               # Upstream attribution & MIT notice
└── LICENSE                              # Original MIT License preserved
```

---

## Local Installation &amp; Quick Start (Windows)

```bat
:: 1. First-time setup (checks Python/Node, creates venv, installs deps, creates .env files)
setup.bat

:: 2. Start both FastAPI backend and Vite frontend
start.bat
```

Or using PowerShell:
```powershell
.\setup.ps1
.\start.ps1
```

Manual setup steps for Windows, macOS, and Linux are documented in [docs/LOCAL_SETUP.md](docs/LOCAL_SETUP.md).

### Local Service URLs
- **Frontend Application**: http://localhost:5173 (also http://127.0.0.1:5173)
- **Backend API**: http://127.0.0.1:8000
- **Health Check**: http://127.0.0.1:8000/health
- **Interactive Swagger Docs**: http://127.0.0.1:8000/docs

---

## Environment Variables

Copy `.env.example` to `.env` inside `backend/` and `frontend/` (automated by `setup.bat`). No paid API key is required for local startup. Full details: [docs/ENVIRONMENT_VARIABLES.md](docs/ENVIRONMENT_VARIABLES.md).

- **Frontend (`frontend/.env`)**: `VITE_API_URL=http://127.0.0.1:8000/api`
- **Backend (`backend/.env`)**: `HOST`, `PORT`, `CORS_ORIGINS`, `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, optional `GEMINI_API_KEY` / `GOOGLE_API_KEY`

---

## API Documentation

Interactive OpenAPI/Swagger documentation is served at `http://127.0.0.1:8000/docs`. Key routes:

| Method | Route | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Service health check (`carbonkhata-api`) |
| `POST` | `/api/audit/calculate` | Compute Scope 1–3 emissions, Pareto hotspots, circularity |
| `POST` | `/api/audit/quick-estimate` | Calibrated stage model from bills &amp; monthly spend |
| `POST` | `/api/audit/parse-bill` | Extract electricity bill / fuel challan fields |
| `GET` | `/api/audit/tariffs` | GERC industrial tariff schedules (`HTP-I`, `LTMD`) |
| `GET` | `/api/audit/presets` | List sample facility presets |
| `GET` | `/api/audit/presets/{key}` | Fetch a sample facility preset |
| `POST` | `/api/recommend/generate` | Generate ranked circular recommendations |
| `POST` | `/api/simulate/scenario` | Run sensitivity &amp; intervention simulations |
| `POST` | `/api/chat` | Contextual advisory chat |
| `GET` | `/api/chat/status` | Report active AI provider |

---

## Testing Instructions

```powershell
# Backend tests (pytest)
cd backend
.\venv\Scripts\python.exe -m pytest tests/ -v

# Frontend lint & production build
cd frontend
npm run lint
npm run build
```

> **Note**: Upstream test `tests/test_bill_extractor.py::test_dgvcl_bill_parsing` expects `confidence_score >= 0.90`, whereas deterministic regex fallback returns `0.85`. See [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md).

---

## Troubleshooting

See [docs/LOCAL_SETUP.md#troubleshooting](docs/LOCAL_SETUP.md#troubleshooting) for Python alias issues, port conflicts, `localhost` vs `127.0.0.1`, AI fallback badges, and PowerShell execution policy notes.

---

## Team AUTOBOT

- **Lucky Gupta** — Team Leader
- **Prince Pandey** — Team Member
- **Aaditya Prajapati** — Team Member

---

## Open-Source Acknowledgements

CarbonKhata is built on the open-source [EcoSpot](https://github.com/sizwinz/EcoSpot) repository (upstream commit `6b467b26d28e60f88a42dd53ec7153c52ee3def4`), originally created by the **EcoSpot Team (HackOut'26 DA-IICT)**. Team AUTOBOT does not claim authorship of the upstream EcoSpot codebase. Complete commit history, copyright notice, and license terms are preserved in [LICENSE](LICENSE), [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), and [docs/UPSTREAM_README.md](docs/UPSTREAM_README.md).

---

## License

MIT License — see [LICENSE](LICENSE).
