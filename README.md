# CarbonLens AI

### Industrial Decarbonization, Emission Leak-Point Detection & Circularity Platform
**Built for HackOut'26 at Dhirubhai Ambani Institute of Information and Communication Technology (DA-IICT), Gandhinagar**

---

## 1. Executive Summary

Small and Medium Enterprises (SMEs) account for roughly 40% of India's manufacturing output and over 30% of industrial greenhouse gas emissions. However, mid-tier plant managers and foundry operators rarely have dedicated ESG teams or budgets for complex IoT telemetry hardware. Traditional carbon accounting tools produce high-level aggregate numbers without localizing which specific boiler, bath, motor, or effluent discharge is responsible, making it difficult to evaluate the financial return of circular retrofits.

**CarbonLens AI** delivers an operational digital twin tailored for industrial manufacturing clusters (such as Gujarat's textile, chemical, and precision casting belts). It converts standard utility bills, fuel manifests, and production metrics into:
1. **GHG Scope 1, 2, and 3 Accounting**: Automated calculations using Central Electricity Authority (CEA) regional grid emission factors and standard GHG Protocol metrics.
2. **Pareto 80/20 Hotspot Diagnostics**: Pinpoints the vital 20% of machines generating ~80% of total plant emissions.
3. **Dynamic Material & Energy Flow Inspector**: An interactive conversion model detailing enthalpy, fuel mass, electricity draw, and flue gas losses with immediate solution routing.
4. **Costed Circular Solutions**: Pre-engineered interventions with verified CapEx, annual OpEx savings, and payback periods in months.
5. **What-If Sensitivity Simulation Studio**: Real-time modeling of solar PV substitution, circular scrap blending, and combustion heat recuperation.
6. **AI Decarbonization Adviser**: Grounded LLM advisory engine providing plant-specific operational critiques and SEBI BRSR compliance guidance.
7. **Audit-Ready Reporting & Data Portability**: 1-click printable SEBI BRSR Core (Principle 6) / ISO 14064-1 audit reports, machine-readable JSON manifests, and bidirectional operational CSV import/export.

---

## 2. System Architecture

```
+---------------------------------------------------------------------------------------------------------+
|                                        CarbonLens AI Architecture                                       |
+---------------------------------------------------------------------------------------------------------+
|                                                                                                         |
|   +------------------------------------+             +----------------------------------------------+   |
|   |         React 19 Frontend          |             |             FastAPI Backend                  |   |
|   |  - Vite, Tailwind CSS, Radix UI    |             |  - Python 3.11+, Pydantic v2                 |   |
|   |  - Recharts Pareto Analytics       | <=== HTTP ===> |  - Scope 1-3 Emission Engine                |   |
|   |  - Sankey Material/Energy Flow     |             |  - Marginal Abatement Cost Engine            |   |
|   |  - Real-Time Simulation Sliders    |             |  - Scenario Simulator & Sensitivity Analysis  |   |
|   |  - Telemetry AI Chat Assistant     |             |  - Telemetry Context AI Adviser              |   |
|   +------------------------------------+             +----------------------------------------------+   |
|                     |                                                       |                           |
|                     v                                                       v                           |
|   +------------------------------------+             +----------------------------------------------+   |
|   |          Data Portability          |             |              Compliance Standards            |   |
|   |  - Bidirectional Operational CSV   |             |  - SEBI BRSR Core (Principle 6)              |   |
|   |  - BRSR GHG Inventory CSV Export   |             |  - ISO 14064-1:2018 Specification            |   |
|   |  - ISO 14064 JSON Audit Manifest   |             |  - CEA West Grid Baseline (0.81 kg CO2/kWh)  |   |
|   +------------------------------------+             +----------------------------------------------+   |
|                                                                                                         |
+---------------------------------------------------------------------------------------------------------+
```

---

## 3. Technology Stack

### Frontend Application
* **Framework**: React 19 with TypeScript and Vite 8
* **Styling & UI**: Tailwind CSS, Radix UI primitives, Lucide Icons
* **Data Visualization**: Recharts (Responsive Composed Pareto Charts, Interactive Sankey conversion flow)
* **Markdown Engine**: AST-based `react-markdown` with customized executive styling
* **Progressive Web App**: `vite-plugin-pwa` with offline caching and service workers

### Backend Calculation Engine
* **Framework**: FastAPI (Asynchronous Python)
* **Data Validation**: Pydantic v2 schemas
* **Server**: Uvicorn with reload support
* **Test Suite**: Pytest with automated unit and integration tests

---

## 4. Repository Structure

```
.
├── backend/
│   ├── app/
│   │   ├── models/
│   │   │   ├── schemas.py              # Pydantic data schemas (Audit, Sim, Chat, Recommendations)
│   │   │   └── data_presets.py         # Grounded SME industrial cluster datasets
│   │   ├── routers/
│   │   │   ├── audit.py                # POST /api/audit/calculate, GET /api/audit/presets
│   │   │   ├── recommend.py            # POST /api/recommend/generate
│   │   │   ├── simulate.py             # POST /api/simulate/scenario
│   │   │   └── chat.py                 # POST /api/chat
│   │   ├── services/
│   │   │   ├── emission_engine.py      # GHG accounting & Pareto 80/20 detection
│   │   │   ├── circular_recommender.py # Costed intervention ranking & payback math
│   │   │   ├── scenario_simulator.py   # Multi-variable sensitivity simulation
│   │   │   └── chat_engine.py          # Grounded AI advisor reasoning engine
│   │   └── main.py                     # FastAPI application entrypoint & middleware
│   ├── tests/
│   │   ├── test_audit.py               # Calculation accuracy & Pareto validation tests
│   │   └── test_chat.py                # Chat engine integration tests
│   ├── requirements.txt
│   └── run.py
│
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── Navbar.tsx              # Facility presets, import wizard, and CSV export
│   │   │   ├── BottomNav.tsx           # Mobile navigation with active indicator
│   │   │   ├── MetricCards.tsx         # Executive KPI summary & sector photography
│   │   │   ├── HotspotAnalyzer.tsx     # Recharts Pareto 80/20 chart & diagnostic table
│   │   │   ├── SankeyFlow.tsx          # Material/energy conversion & Operational Flow Inspector
│   │   │   ├── RecommendationCards.tsx # Ranked circular intervention catalog
│   │   │   ├── WhatIfSimulator.tsx     # Sensitivity sliders & before/after comparison
│   │   │   ├── AuditWizard.tsx         # Process stage parameter editor & CSV file ingestion
│   │   │   ├── ComplianceReport.tsx    # SEBI BRSR executive report & JSON manifest exporter
│   │   │   └── ChatAssistant.tsx       # Grounded AI adviser with action chip navigation
│   │   ├── data/presetAudits.ts        # Pre-packaged industrial cluster datasets
│   │   ├── services/
│   │   │   ├── api.ts                  # Centralized HTTP client with resilient fallback engine
│   │   │   └── csvParser.ts            # Bidirectional CSV import and export parser
│   │   └── types/audit.ts              # Core TypeScript interfaces
│   ├── package.json
│   └── vite.config.ts
│
├── sample_data/
│   ├── chemical_pharma_operational.csv # GIDC Ankleshwar cluster sample
│   ├── food_dairy_operational.csv      # Anand Dairy hub cluster sample
│   ├── steel_foundry_operational.csv   # Rajkot Aji Industrial Area cluster sample
│   └── textile_mill_operational.csv    # Surat Pandesara textile cluster sample
│
├── start.ps1                           # 1-click PowerShell runner
├── start.bat                           # 1-click Windows CMD runner
└── README.md
```

---

## 5. Quick Start Guide

### Prerequisites
* **Node.js**: v18.0 or higher
* **Python**: v3.11 or higher
* **Package Managers**: `npm` and `pip`

### Option 1: 1-Click Launch (Windows)

Launch both services simultaneously using the PowerShell script:
```powershell
.\start.ps1
```
or double-click `start.bat`.

### Option 2: Manual Setup

#### 1. Backend Service (FastAPI)
```bash
cd backend
python -m venv venv

# Windows:
.\venv\Scripts\activate
# macOS/Linux:
# source venv/bin/activate

pip install -r requirements.txt
python run.py
```
* Backend API: `http://127.0.0.1:8000`
* Swagger API Documentation: `http://127.0.0.1:8000/docs`

#### 2. Frontend Application (Vite + React)
```bash
cd frontend
npm install
npm run dev
```
* Dashboard URL: `http://localhost:5173`

---

## 6. Pre-Packaged Industrial Presets

Four real-world industrial SME manufacturing templates from Gujarat's manufacturing corridor are bundled for demonstration:

| Industry Sector | Facility Name | Cluster Location | Primary Hotspot Driver | Baseline Circularity |
| :--- | :--- | :--- | :--- | :--- |
| **Textile Dyeing** | Surat Texweave Dyeing Mill | Pandesara GIDC, Surat | Coal-fired steam boiler combustion | 34.5 / 100 |
| **Steel & Foundry** | Rajkot Precision Casting Works | Aji Industrial Area, Rajkot | Induction melting furnace grid draw | 42.0 / 100 |
| **Chemical & Pharma** | Ankleshwar Pharma Intermediates | GIDC Ankleshwar, Bharuch | Distillation boiler & steam leaks | 28.0 / 100 |
| **Food & Dairy** | Anand Dairy & Nutrition Processing | Anand Hub, Anand | Multi-stage spray drying evaporator | 38.5 / 100 |

---

## 7. API Reference

### Audit Endpoints
* `POST /api/audit/calculate`: Computes Scope 1-3 footprint, identifies Pareto hotspots, and scores circularity.
* `GET /api/audit/presets`: Lists metadata for all pre-packaged industrial cluster presets.
* `GET /api/audit/presets/{preset_key}`: Returns the complete input specification for a preset.

### Recommendation Endpoints
* `POST /api/recommend/generate`: Evaluates plant audit and returns ranked circular interventions with CapEx, OpEx savings, and payback period.

### Simulation Endpoints
* `POST /api/simulate/scenario`: Runs dynamic sensitivity analysis across active intervention packages, solar offset, scrap blend, and thermal recuperation.

### AI Advisory Endpoints
* `POST /api/chat`: Grounded LLM advisory reasoning over facility operational telemetry and emission hotspots.

---

## 8. Verification & Testing

### Running Backend Unit Tests
```bash
cd backend
pytest tests/ -v
```
Verification covers:
* Scope 1 direct combustion calculations across coal, furnace oil, natural gas, diesel, and biomass.
* Scope 2 electricity draw calculations aligned with the CEA Western regional grid emission factor (0.81 kg CO2e/kWh).
* Scope 3 raw material extraction and waste stream emission multipliers.
* Pareto 80/20 algorithm ranking and cumulative threshold classification.
* Scenario simulation sensitivity equations and payback calculations.

### Running Frontend Build & Lint Checks
```bash
cd frontend
npm run build
```
Production build compiles without warnings, generating optimized static assets with Workbox PWA caching.

---

## 9. License & Attribution

Developed for **HackOut'26** at Dhirubhai Ambani Institute of Information and Communication Technology (DA-IICT), Gandhinagar.
Protected under the MIT License.