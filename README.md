<div align="center">

<img src="frontend/public/EcoSpot.png" alt="EcoSpot Logo" width="120" style="border-radius: 24px; margin-bottom: 12px;" />

# EcoSpot

### Industrial Decarbonization, Emission Leak-Point Detection & Circularity Platform
**Developed for HackOut'26 at Dhirubhai Ambani Institute of Information and Communication Technology (DA-IICT)**

[![Hackathon](https://img.shields.io/badge/HackOut'26-DA--IICT-059669.svg?style=for-the-badge)](https://hackout.daiict.ac.in/)
[![Render](https://img.shields.io/badge/Render-Deployed_Live-46E3B7.svg?style=for-the-badge&logo=render&logoColor=white)](https://ecospot-web.onrender.com)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![React 19](https://img.shields.io/badge/React-19.2-61DAFB.svg?style=for-the-badge&logo=react&logoColor=black)](https://react.dev)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.0+-3178C6.svg?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind-3.4-38B2AC.svg?style=for-the-badge&logo=tailwind-css&logoColor=white)](https://tailwindcss.com)
[![License](https://img.shields.io/badge/License-MIT-slate.svg?style=for-the-badge)](LICENSE)

<br/>

> **Live Production Deployment**:
> - **Web Application**: [https://ecospot-web.onrender.com](https://ecospot-web.onrender.com)
> - **Backend API & Swagger Docs**: [https://ecospot-api.onrender.com/docs](https://ecospot-api.onrender.com/docs)
> - **Health Check Probe**: [https://ecospot-api.onrender.com/health](https://ecospot-api.onrender.com/health)

<br/>

<img src="frontend/public/assets/hero-circular.png" alt="EcoSpot Industrial Plant Banner" width="100%" style="border-radius: 16px; margin-top: 16px; border: 1px solid #e2e8f0;" />

<p align="center">
  <b>Transforming industrial utility bills and shop-floor manifests into process-level digital twins, verified Scope 1-3 inventories, and costed circular retrofits.</b>
</p>

</div>

---

## Executive Overview

Small and Medium Factories (SMEs) drive 40% of India's manufacturing output and account for over 30% of industrial greenhouse gas emissions. However, everyday factory owners and plant managers face three big challenges:

1. **High Cost of Monitoring**: Small factories cannot afford expensive IoT sensor systems or high-priced environmental consulting firms.
2. **Confusing "Black Box" Calculators**: Standard carbon calculators only spit out a single high-level number without showing which specific boiler, furnace, motor, or waste pipe is causing the pollution.
3. **No Clear Financial Bottom Line**: Plant owners hesitate to invest in green technology without knowing the practical economics: how much the equipment costs, how much money it saves on monthly bills, and how quickly it pays for itself.

**EcoSpot** solves this by taking simple utility bills, fuel purchases, and production spreadsheets and turning them into an easy-to-understand factory map. It pinpoints the top 20% of machines causing 80% of factory pollution and waste, suggests clean money-saving upgrades with exact setup costs and payback timelines, lets owners test "what-if" scenarios, and automatically compiles official government-ready green audit reports (SEBI BRSR Core and ISO 14064).

---

## Visual Architecture & Data Flow

<p align="center">
  <img src="docs/architecture.png" alt="EcoSpot Architecture - Standards Aligned. Data Ready. AI Powered." width="100%" style="border-radius: 12px; box-shadow: 0 4px 20px rgba(0,0,0,0.08);" />
</p>

---

## Core Capabilities

* **Find the Biggest Smoke & Pollution Points (80/20 Rule)**: Automatically finds which machines and boilers produce the most smoke and waste so factory owners know exactly where to take action first.
* **Visual Factory Energy & Material Flow**: Shows a clear diagram of what comes into the factory (fuel, electricity, raw materials), how machines use it, and what goes out (finished goods, chimney smoke, scrap waste). Clicking any machine reveals where energy and materials are lost, with 1-click upgrade ideas.
* **What-If Savings & Upgrade Simulator**: Interactive sliders let plant owners test upgrades before spending money (like putting up rooftop solar panels, recycling scrap metal, or trapping chimney heat) to instantly see saved money, reduced pollution, and payback time.
* **Factory AI Assistant**: An AI chat helper that understands the factory's exact numbers, answers questions in plain English, and guides owners to cut costs and meet green regulations.
* **Official Reports & Easy Spreadsheet Upload**: Download official green compliance reports (SEBI BRSR Core and ISO 14064) ready for government audits or banks, and easily upload or download simple CSV spreadsheets.

---

## Industrial Sector Demonstration Presets

EcoSpot includes four calibrated SME factory datasets representing major manufacturing clusters across Gujarat:

<table>
  <thead>
    <tr>
      <th width="20%">Sector</th>
      <th width="25%">Facility & Cluster</th>
      <th width="25%">Primary Leak Driver</th>
      <th width="15%">Baseline Circularity</th>
      <th width="15%">Preview</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><b>Textile & Dyeing</b></td>
      <td>Surat Texweave Dyeing Mill<br/><i>Pandesara GIDC, Surat</i></td>
      <td>Coal-fired boiler combustion & unrecovered flue gas</td>
      <td><code>34.5 / 100</code></td>
      <td><img src="frontend/public/assets/sector-textile.jpg" width="120" style="border-radius: 8px;" /></td>
    </tr>
    <tr>
      <td><b>Steel & Foundry</b></td>
      <td>Rajkot Precision Casting Works<br/><i>Aji Industrial Area, Rajkot</i></td>
      <td>Induction melting electrical draw & virgin ingot reliance</td>
      <td><code>42.0 / 100</code></td>
      <td><img src="frontend/public/assets/sector-steel.jpg" width="120" style="border-radius: 8px;" /></td>
    </tr>
    <tr>
      <td><b>Chemical & Pharma</b></td>
      <td>Ankleshwar Pharma Intermediates<br/><i>GIDC Ankleshwar, Bharuch</i></td>
      <td>Batch reactor steam heating & open solvent venting</td>
      <td><code>28.0 / 100</code></td>
      <td><img src="frontend/public/assets/sector-chemical.jpg" width="120" style="border-radius: 8px;" /></td>
    </tr>
    <tr>
      <td><b>Food & Dairy</b></td>
      <td>Anand Dairy & Nutrition Processing<br/><i>Anand Agri Hub, Anand</i></td>
      <td>Multi-effect thermal evaporation & spray drying</td>
      <td><code>38.5 / 100</code></td>
      <td><img src="frontend/public/assets/sector-dairy.jpg" width="120" style="border-radius: 8px;" /></td>
    </tr>
  </tbody>
</table>

---

## Costed Circular Solutions Engine

Every intervention in EcoSpot is mapped to equipment stages with localized Indian rupee (INR) capital costs, annual operational savings, payback velocity, and abatement potential:

<table>
  <thead>
    <tr>
      <th width="15%">Solution</th>
      <th width="25%">Technical Description</th>
      <th width="15%">CapEx (INR)</th>
      <th width="15%">Savings/Yr</th>
      <th width="15%">Payback</th>
      <th width="15%">Visual</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><b>Clean Crop-Waste Pellets (Replace Coal)</b></td>
      <td>Burns clean agricultural crop waste pellets instead of dirty coal to produce boiler steam</td>
      <td>INR 18,50,000</td>
      <td>INR 11,20,000</td>
      <td><b>19.8 months</b></td>
      <td><img src="frontend/public/assets/solution-biomass.jpg" width="100" style="border-radius: 6px;" /></td>
    </tr>
    <tr>
      <td><b>Clean Water & Chemical Filter Recycler</b></td>
      <td>Filters wastewater and recovers valuable chemicals so clean water can be pumped back into production</td>
      <td>INR 24,00,000</td>
      <td>INR 14,80,000</td>
      <td><b>19.5 months</b></td>
      <td><img src="frontend/public/assets/solution-water.jpg" width="100" style="border-radius: 6px;" /></td>
    </tr>
    <tr>
      <td><b>Scrap Metal Crusher & Re-Melter</b></td>
      <td>Crushes loose metal chips and turnings into dense metal pucks to melt directly in the furnace</td>
      <td>INR 16,00,000</td>
      <td>INR 18,50,000</td>
      <td><b>10.4 months</b></td>
      <td><img src="frontend/public/assets/solution-scrap.jpg" width="100" style="border-radius: 6px;" /></td>
    </tr>
    <tr>
      <td><b>Chimney Heat Saver (Boiler Economizer)</b></td>
      <td>Captures escaping hot chimney smoke to preheat water, cutting coal and fuel consumption</td>
      <td>INR 7,50,000</td>
      <td>INR 6,80,000</td>
      <td><b>13.2 months</b></td>
      <td><img src="frontend/public/assets/solution-heat.jpg" width="100" style="border-radius: 6px;" /></td>
    </tr>
    <tr>
      <td><b>Chemical & Solvent Recycler</b></td>
      <td>Distills and boils spent solvent vapors to yield 92% pure reusable liquid solvents</td>
      <td>INR 28,00,000</td>
      <td>INR 22,40,000</td>
      <td><b>15.0 months</b></td>
      <td><img src="frontend/public/assets/solution-solvent.jpg" width="100" style="border-radius: 6px;" /></td>
    </tr>
    <tr>
      <td><b>Smart Energy-Saving Motors & Controllers</b></td>
      <td>Replaces old electric motors with smart variable-speed drives to cut power waste</td>
      <td>INR 8,20,000</td>
      <td>INR 5,90,000</td>
      <td><b>16.7 months</b></td>
      <td><img src="frontend/public/assets/solution-vfd.jpg" width="100" style="border-radius: 6px;" /></td>
    </tr>
    <tr>
      <td><b>Factory Rooftop Solar Panels</b></td>
      <td>150 kW rooftop solar array providing free, clean electricity and cutting grid electric bills</td>
      <td>INR 42,00,000</td>
      <td>INR 16,80,000</td>
      <td><b>30.0 months</b></td>
      <td><img src="frontend/public/assets/solution-solar.jpg" width="100" style="border-radius: 6px;" /></td>
    </tr>
    <tr>
      <td><b>Hot Steam & Water Recycler</b></td>
      <td>Catches boiling condensed steam water from machines and returns it straight back into the boiler</td>
      <td>INR 6,20,000</td>
      <td>INR 5,40,000</td>
      <td><b>13.8 months</b></td>
      <td><img src="frontend/public/assets/solution-condensate.jpg" width="100" style="border-radius: 6px;" /></td>
    </tr>
  </tbody>
</table>

---

## Quick Start Guide

### Prerequisites
* **Node.js**: v18.0 or higher
* **Python**: v3.11 or higher

### Option 1: Live Cloud Deployment (Render)

EcoSpot is deployed live and can also be spun up declaratively via the included `render.yaml` Blueprint:
* **Live Web App**: [https://ecospot-web.onrender.com](https://ecospot-web.onrender.com)
* **Live API & Swagger Docs**: [https://ecospot-api.onrender.com/docs](https://ecospot-api.onrender.com/docs)
* **Health Probe**: [https://ecospot-api.onrender.com/health](https://ecospot-api.onrender.com/health)

To deploy your own instance to Render:
1. Connect your GitHub fork of `https://github.com/sizwinz/EcoSpot.git` to Render as a Blueprint.
2. Render provisions `ecospot-api` (FastAPI Web Service) and `ecospot-web` (React Static Site with SPA rewrites).
3. Optionally set `GEMINI_API_KEY` in environment variables for live multimodal OCR (the platform falls back cleanly to deterministic GERC tariff algorithms if omitted).

### Option 2: 1-Click Launch (Windows Local)

Launch both services simultaneously using the PowerShell script:
```powershell
.\start.ps1
```
or double-click `start.bat`.

Both services will launch in separate terminal windows:
* **Frontend App**: `http://localhost:5173`
* **Backend API**: `http://127.0.0.1:8000`
* **Swagger API Docs**: `http://127.0.0.1:8000/docs`

<details>
<summary><b>Option 3: Manual Terminal Setup (Windows, macOS, Linux) - Click to expand</b></summary>

<br/>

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
* Backend API will run on `http://127.0.0.1:8000`
* Interactive API Documentation will be at `http://127.0.0.1:8000/docs`

#### 2. Frontend Application (Vite + React)
```bash
cd frontend
npm install
npm run dev
```
* Frontend Dashboard will run on `http://localhost:5173`

</details>

---

## Hackathon Evaluation Walkthrough

For judges evaluating EcoSpot during HackOut'26:

1. **Step 1: Choose a Factory Preset**
   - Click the preset selector in the top navigation bar.
   - Switch between **Surat Textile Mill**, **Rajkot Foundry**, **Ankleshwar Chemical**, and **Anand Dairy**.
   - Watch how the factory photo, monthly smoke and carbon emissions, and fuel vs. electricity breakdown update instantly.
2. **Step 2: Find the Biggest Pollution Points (80/20 Rule)**
   - Click the **Hotspots** tab.
   - Look at the chart showing the top 20% of machines causing ~80% of all pollution.
   - Check the table to see why each machine is leaking heat, power, or raw material.
3. **Step 3: Track Where Energy & Materials Flow**
   - Click the **Flow** tab.
   - Click on any machine or waste box (such as **Chimney Heat Loss** or **Boiler Steam Generation**).
   - See an inspection card explaining where energy or materials are lost, plus a 1-click shortcut to clean solutions.
4. **Step 4: Test Upgrades in the What-If Simulator**
   - Click the **Simulator** tab.
   - Slide **Add Rooftop Solar Panels** to 40% and **Reuse Factory Scrap & Waste** to 20%.
   - Watch how much smoke is cut, how much higher the Recycling Score goes, the setup cost, and how fast the investment pays for itself.
   - Click **Reset Simulator** anytime to go back to original numbers.
5. **Step 5: Ask the Factory AI Assistant**
   - Click the floating **AI Assistant** button at the bottom right.
   - Try prompt chips like **Plant Leaks & Waste** or **Fastest Payback Upgrades**.
   - Click action buttons directly inside the chat to test upgrades or open compliance reports.
6. **Step 6: Generate Government-Ready Reports & Export Data**
   - Open the **Audit Report** from the top bar.
   - Click **JSON Manifest** for an instant ISO 14064-1 data export, or click **Print / Save as PDF** to generate an official SEBI BRSR Principle 6 filing.
   - Use the **Export Data** button to download spreadsheet CSVs and upload your own factory data in seconds.

---

## Technical Specifications

<details>
<summary><b>1. Mathematical Formulations & Emission Factors </b></summary>

<br/>

### GHG Scope 1: Direct Combustion
$$\text{Scope 1 (kg CO}_2\text{e)} = \sum_{i=1}^{N} \left( \text{Fuel Amount}_i \times \text{Emission Factor}_i \right)$$

* **Indian Coal (Standard Grade)**: `2.42 kg CO2e / kg`
* **Furnace Oil / HSD**: `3.18 kg CO2e / liter`
* **Natural Gas (Piped / CNG)**: `2.75 kg CO2e / m³`
* **Biomass Pellets / Briquettes**: `0.05 kg CO2e / kg` (Biogenic baseline)

### GHG Scope 2: Indirect Electricity Draw
$$\text{Scope 2 (kg CO}_2\text{e)} = \sum_{i=1}^{N} \left( \text{Electricity kWh}_i \times EF_{\text{CEA Grid}} \right)$$

* **Central Electricity Authority (West Grid)**: `0.81 kg CO2e / kWh` (CO2 Baseline Database v19)

### GHG Scope 3: Upstream Raw Materials & Waste
$$\text{Scope 3 (kg CO}_2\text{e)} = \sum_{j=1}^{M} \left( \text{Mass}_j \times EF_{\text{Material}_j} \right) + \sum_{k=1}^{P} \left( \text{Waste}_k \times EF_{\text{Disposal}_k} \right)$$

### Circularity Index Formulation
$$\text{Circularity Index} = \left( \frac{\text{Mass of Circular Inputs} + \text{Mass of Recovered Waste}}{\text{Total Mass of Operational Throughput}} \right) \times 100$$

</details>

<details>
<summary><b>2. Granular Technology Stack & Standards </b></summary>

<br/>

```
Frontend:
  - React 19.2 (Functional Components & Custom Hooks)
  - TypeScript 5.8 (Strict Type Safety & Schema Contracts)
  - Vite 8.3 (Hot Module Replacement & Production Bundler)
  - Tailwind CSS 3.4 (Custom Industrial Palette & Print Styles)
  - Radix UI Primitives (Dialog, Slider, Tabs, Progress, Tooltip, Sheet)
  - Recharts 3.10 (Composed Pareto 80/20 Charts & Sankey Flow)
  - React-Markdown 10.1 (AST-based Executive Markdown Parser)
  - Vite PWA 1.3 (Workbox Service Worker & Offline Manifest)

Backend:
  - Python 3.11+ / 3.14 (FastAPI Asynchronous Web Engine)
  - Pydantic v2 (Input Sanitization & Output Serialization)
  - Uvicorn (ASGI Production Server)
  - Pytest 9.1 (Unit Testing & Integration Verification)

Data Standards:
  - SEBI Business Responsibility and Sustainability Reporting (BRSR Core Principle 6)
  - ISO 14064-1:2018 Specification for GHG Inventory Quantification
  - Central Electricity Authority (CEA) Baseline Database for Indian Power Sector
```

</details>

<details>
<summary><b>3. Complete Repository Directory Tree </b></summary>

<br/>

```
.
├── backend/
│   ├── app/
│   │   ├── models/
│   │   │   ├── schemas.py              # Pydantic data schemas (Audit, Sim, Chat, Tariffs, QuickEstimate)
│   │   │   ├── data_presets.py         # Grounded SME industrial cluster datasets
│   │   │   └── __init__.py             # Clean models exports
│   │   ├── routers/
│   │   │   ├── audit.py                # POST calculate, quick-estimate, parse-bill, GET tariffs, presets
│   │   │   ├── recommend.py            # POST /api/recommend/generate
│   │   │   ├── simulate.py             # POST /api/simulate/scenario
│   │   │   ├── chat.py                 # POST /api/chat
│   │   │   └── __init__.py             # Clean router exports
│   │   ├── services/
│   │   │   ├── emission_engine.py      # GHG accounting & Pareto 80/20 detection
│   │   │   ├── circular_recommender.py # Costed intervention ranking & payback math
│   │   │   ├── scenario_simulator.py   # Multi-variable sensitivity simulation
│   │   │   ├── chat_engine.py          # Grounded AI advisor reasoning engine
│   │   │   ├── bill_extractor.py       # Multimodal OCR & DISCOM utility bill parser
│   │   │   ├── tariff_service.py       # GERC industrial tariff engine & solar net metering
│   │   │   ├── quick_estimator.py      # 30-second frictionless plant onboarding engine
│   │   │   └── __init__.py             # Clean service exports
│   │   └── main.py                     # FastAPI application entrypoint & CORS
│   ├── tests/
│   │   ├── test_audit.py               # Calculation accuracy & Pareto validation tests
│   │   ├── test_bill_extractor.py      # Utility bill parsing & DISCOM validation tests
│   │   ├── test_chat.py                # Chat engine integration tests
│   │   └── test_quick_estimator.py     # Calibrated plant estimation tests
│   ├── requirements.txt                # Python dependencies
│   └── run.py                          # Local server launcher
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
│   │   │   ├── AuditWizard.tsx         # Multi-channel ingestion (Quick Setup, Bill OCR, CSV)
│   │   │   ├── ComplianceReport.tsx    # SEBI BRSR executive report & JSON manifest exporter
│   │   │   └── ChatAssistant.tsx       # Grounded AI adviser with action chip navigation
│   │   ├── data/presetAudits.ts        # Pre-packaged industrial cluster datasets
│   │   ├── services/
│   │   │   ├── api.ts                  # Centralized HTTP client with dynamic VITE_API_URL & fallback
│   │   │   └── csvParser.ts            # Bidirectional CSV import and export parser
│   │   └── types/audit.ts              # Core TypeScript interfaces
│   ├── .env.example                    # Frontend environment variable configuration
│   ├── package.json                    # Node dependencies and scripts
│   └── vite.config.ts                  # Vite configuration & PWA setup
│
├── sample_data/
│   ├── chemical_pharma_operational.csv # GIDC Ankleshwar cluster sample
│   ├── food_dairy_operational.csv      # Anand Dairy hub cluster sample
│   ├── steel_foundry_operational.csv   # Rajkot Aji Industrial Area cluster sample
│   └── textile_mill_operational.csv    # Surat Pandesara textile cluster sample
│
├── docs/
│   ├── architecture.png                # System architectural blueprint
│   └── superpowers/                    # Specifications and implementation plans
│
├── render.yaml                         # Declarative Render Blueprint for full-stack deployment
├── start.ps1                           # 1-click PowerShell runner
├── start.bat                           # 1-click Windows CMD runner
├── LICENSE                             # MIT Open-Source License
└── README.md                           # Master documentation
```

</details>

<details>
<summary><b>4. REST API Specification & Endpoint Contracts </b></summary>

<br/>

| Method | Route | Description | Request Body | Response |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/api/audit/calculate` | Compute Scope 1-3 footprint, Pareto hotspots, and circularity score | `AuditInput` | `AuditResult` |
| `POST` | `/api/audit/quick-estimate` | Calibrated 30-second plant setup from monthly utility bills & spend | `QuickEstimateRequest` | `AuditInput` |
| `POST` | `/api/audit/parse-bill` | Multimodal utility bill OCR extraction (DGVCL, Torrent Power, PGVCL) | `multipart/form-data` | `ParsedBillResponse` |
| `GET` | `/api/audit/tariffs` | GERC industrial tariff schedule & solar net metering settlement | Query: `category` | `TariffSchedule` |
| `GET` | `/api/audit/presets` | List metadata for all industrial cluster presets | None | `Dict[str, Any]` |
| `GET` | `/api/audit/presets/{key}` | Retrieve raw stages and inputs for a given preset | None | `AuditInput` |
| `POST` | `/api/recommend/generate` | Generate ranked circular solutions with CapEx & ROI | `AuditInput` | `List[CircularIntervention]` |
| `POST` | `/api/simulate/scenario` | Run sensitivity modeling on sliders and packages | `SimulationRequest` | `SimulationResult` |
| `POST` | `/api/chat` | Contextual AI advisory conversation with action chips | `ChatRequest` | `ChatResponse` |
| `GET` | `/health` | Healthcheck and service uptime status | None | `{"status": "healthy"}` |

</details>

<details>
<summary><b>5. Automated Test Suite & Quality Verification </b></summary>

<br/>

### Backend Unit Tests
Execute the test suite using pytest:
```powershell
cd backend
.\venv\Scripts\python -m pytest tests/ -v
```
**Test Coverage Includes**:
* Scope 1 direct fuel emission mathematics (coal, furnace oil, natural gas, biomass).
* Scope 2 grid electricity calculations aligned with the CEA Western regional grid baseline (0.81 kg CO2e/kWh).
* Scope 3 raw material extraction and waste multiplier accounting.
* Pareto 80/20 algorithm ranking and cumulative threshold classification.
* Dynamic sensitivity modeling across solar PV, scrap blend, and thermal recovery sliders.
* Context-aware conversational AI message processing and fallback triggers.

### Frontend Production Build
Compile and bundle the production assets:
```powershell
cd frontend
npm run build
```
Production compilation outputs static assets with zero TypeScript diagnostics, bundling precached service workers for Progressive Web App (PWA) installation.

</details>

---

## License & Attribution

* **Project**: EcoSpot
* **Hackathon**: HackOut'26 at Dhirubhai Ambani Institute of Information and Communication Technology (DA-IICT), Gandhinagar, Gujarat.
* **License**: Open-source under the [MIT License](LICENSE).

<div align="center">
  <sub>EcoSpot : Grounded Industrial Decarbonization & Circularity for Indian SMEs</sub>
</div>