<div align="center">

<img src="frontend/public/CarbonLens.png" alt="CarbonLens AI Logo" width="120" style="border-radius: 24px; margin-bottom: 12px;" />

# CarbonLens AI

### Industrial Decarbonization, Emission Leak-Point Detection & Circularity Platform
**Developed for HackOut'26 at Dhirubhai Ambani Institute of Information and Communication Technology (DA-IICT)**

[![Hackathon](https://img.shields.io/badge/HackOut'26-DA--IICT-059669.svg?style=for-the-badge)](https://hackout.daiict.ac.in/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![React 19](https://img.shields.io/badge/React-19.2-61DAFB.svg?style=for-the-badge&logo=react&logoColor=black)](https://react.dev)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.0+-3178C6.svg?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind-3.4-38B2AC.svg?style=for-the-badge&logo=tailwind-css&logoColor=white)](https://tailwindcss.com)
[![License](https://img.shields.io/badge/License-MIT-slate.svg?style=for-the-badge)](LICENSE)

<br/>

<img src="frontend/public/assets/hero-circular.jpg" alt="CarbonLens Industrial Plant Banner" width="100%" style="border-radius: 16px; margin-top: 16px; border: 1px solid #e2e8f0;" />

<p align="center">
  <b>Transforming industrial utility bills and shop-floor manifests into process-level digital twins, verified Scope 1-3 inventories, and costed circular retrofits.</b>
</p>

</div>

---

## Table of Contents

- [1. Executive Problem Statement](#1-executive-problem-statement)
- [2. Platform Architecture](#2-platform-architecture)
- [3. Key Innovations & Capabilities](#3-key-innovations--capabilities)
- [4. Industrial Sector Demonstration Presets](#4-industrial-sector-demonstration-presets)
- [5. Costed Circular Solutions Engine](#5-costed-circular-solutions-engine)
- [6. Mathematical Formulations & Standards](#6-mathematical-formulations--standards)
- [7. Technology Stack](#7-technology-stack)
- [8. Repository Structure](#8-repository-structure)
- [9. Quick Start Guide](#9-quick-start-guide)
- [10. API Specification](#10-api-specification)
- [11. Automated Verification & Quality Gates](#11-automated-verification--quality-gates)
- [12. Hackathon Evaluation Walkthrough](#12-hackathon-evaluation-walkthrough)
- [13. License & Attribution](#13-license--attribution)

---

## 1. Executive Problem Statement

Small and Medium Enterprises (SMEs) drive 40% of India's manufacturing output and account for over 30% of national industrial greenhouse gas emissions. However, mid-tier plant managers and foundry operators face three structural roadblocks:

1. **The Telemetry Affordability Gap**: Small facilities cannot deploy million-dollar IoT sensor networks or maintain dedicated ESG audit teams.
2. **Aggregated "Black Box" Carbon Calculators**: Generic corporate sustainability tools report high-level footprint numbers without isolating which furnace, boiler, motor, or waste line causes the emissions.
3. **Uncosted Circularity**: Plant owners hesitate to implement sustainability measures without definitive financial evidence: capital expenditure (CapEx), operational expense (OpEx) savings, and payback horizon in months.

**CarbonLens AI** bridges this gap by turning existing utility invoices, fuel bills, and production manifests into a process-level digital twin. It identifies the critical 20% of leak-points responsible for ~80% of plant emissions, evaluates financially modeled circular interventions, simulates operational sensitivity, and compiles audit-ready SEBI BRSR Core Principle 6 and ISO 14064-1 compliance filings.

---

## 2. Platform Architecture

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

## 3. Key Innovations & Capabilities

### A. Pareto 80/20 Emission Leak-Point Identification
* Automatically sorts every manufacturing stage by gross CO2 equivalent output.
* Identifies the vital 20% of equipment cells generating ~80% of factory emissions using cumulative threshold classification.
* Classifies leak severity into Critical, Warning, and Moderate bands with specific root cause diagnostic labels (e.g., direct thermal combustion losses, uninsulated steam lines, low-efficiency induction motors).

### B. Interactive Energy & Material Flow Inspector (Sankey Conversion)
* Maps three-tier industrial thermodynamics: primary inputs (fuel, grid, feedstocks), manufacturing stages, and final streams (useful product, stack losses, effluent).
* **Operational Flow Inspector**: Clicking any diagram node renders live enthalpy metrics, mass balance numbers, and direct shortcuts to pre-screened circular interventions.

### C. What-If Sensitivity Simulation Studio
* Models real-time sensitivity across three continuous variables:
  * **Rooftop Solar PV Offset (0 - 100%)**: Models grid electricity displacement using regional CEA Western grid emissions factors (0.81 kg CO2e/kWh) and commercial tariff savings.
  * **Secondary Circular Scrap Blend (0 - 50%)**: Calculates virgin ore/raw material displacement at 1.25 kg CO2e/kg with localized procurement cost differentials.
  * **Combustion Heat Recovery (0 - 30%)**: Models stack recuperator heat exchangers to reduce Scope 1 fuel consumption.
* Dynamically recalculates avoided emissions, blended payback, one-time retrofit CapEx, annual OpEx savings, and new circularity score.

### D. Grounded AI Decarbonization Adviser
* Conversational assistant grounded in real plant telemetry, fuel consumption rates, and equipment stages.
* Automatically responds to operational queries, critiques equipment inefficiencies, and provides step-by-step guidance for SEBI BRSR Core compliance.
* Interactive action chips allow users to toggle interventions or open compliance reports directly from chat responses.

### E. Enterprise Data Portability & Reporting
* **Bidirectional CSV Engine**: Export full plant operational spreadsheets, edit off-line, and re-import through the Audit Wizard without formatting loss.
* **SEBI BRSR Core Principle 6**: Generates executive printable reports formatted for A4/Letter paper with dedicated print CSS.
* **ISO 14064-1 JSON Manifest**: 1-click export of structured machine-readable audit data for external verification bodies.

---

## 4. Industrial Sector Demonstration Presets

CarbonLens AI includes four calibrated SME factory datasets representing major manufacturing clusters across Gujarat:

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

## 5. Costed Circular Solutions Engine

Every intervention in CarbonLens AI is mapped to equipment stages with localized Indian rupee (INR) capital costs, annual operational savings, payback velocity, and abatement potential:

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
      <td><b>Biomass Fuel Substitution</b></td>
      <td>Convert coal boilers to automated agro-residue pellet burners</td>
      <td>INR 18,50,000</td>
      <td>INR 11,20,000</td>
      <td><b>19.8 months</b></td>
      <td><img src="frontend/public/assets/solution-biomass.jpg" width="100" style="border-radius: 6px;" /></td>
    </tr>
    <tr>
      <td><b>Effluent & Water ZLD</b></td>
      <td>Membrane ultrafiltration and closed-loop RO water recovery</td>
      <td>INR 24,00,000</td>
      <td>INR 14,80,000</td>
      <td><b>19.5 months</b></td>
      <td><img src="frontend/public/assets/solution-water.jpg" width="100" style="border-radius: 6px;" /></td>
    </tr>
    <tr>
      <td><b>Scrap Re-Melting</b></td>
      <td>Briquetting machine for loose machining turnings into furnace charge</td>
      <td>INR 16,00,000</td>
      <td>INR 18,50,000</td>
      <td><b>10.4 months</b></td>
      <td><img src="frontend/public/assets/solution-scrap.jpg" width="100" style="border-radius: 6px;" /></td>
    </tr>
    <tr>
      <td><b>Flue Gas Economizer</b></td>
      <td>Shell-and-tube heat recuperator for boiler feedwater preheating</td>
      <td>INR 7,50,000</td>
      <td>INR 6,80,000</td>
      <td><b>13.2 months</b></td>
      <td><img src="frontend/public/assets/solution-heat.jpg" width="100" style="border-radius: 6px;" /></td>
    </tr>
    <tr>
      <td><b>Fractional Solvent Recovery</b></td>
      <td>Vacuum distillation column for chemical solvent recycling</td>
      <td>INR 28,00,000</td>
      <td>INR 22,40,000</td>
      <td><b>15.0 months</b></td>
      <td><img src="frontend/public/assets/solution-solvent.jpg" width="100" style="border-radius: 6px;" /></td>
    </tr>
    <tr>
      <td><b>IE4 Motors & VFDs</b></td>
      <td>Super-premium efficiency electric motors with variable speed drives</td>
      <td>INR 8,20,000</td>
      <td>INR 5,90,000</td>
      <td><b>16.7 months</b></td>
      <td><img src="frontend/public/assets/solution-vfd.jpg" width="100" style="border-radius: 6px;" /></td>
    </tr>
    <tr>
      <td><b>Captive Rooftop Solar PV</b></td>
      <td>150 kW on-grid solar photovoltaic array for baseline peak offset</td>
      <td>INR 42,00,000</td>
      <td>INR 16,80,000</td>
      <td><b>30.0 months</b></td>
      <td><img src="frontend/public/assets/solution-solar.jpg" width="100" style="border-radius: 6px;" /></td>
    </tr>
    <tr>
      <td><b>Steam Condensate Return</b></td>
      <td>Closed-loop high-pressure condensate recovery system with traps</td>
      <td>INR 6,20,000</td>
      <td>INR 5,40,000</td>
      <td><b>13.8 months</b></td>
      <td><img src="frontend/public/assets/solution-condensate.jpg" width="100" style="border-radius: 6px;" /></td>
    </tr>
  </tbody>
</table>

---

## 6. Mathematical Formulations & Standards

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

---

## 7. Technology Stack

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

---

## 8. Repository Structure

```
.
├── backend/
│   ├── app/
│   │   ├── models/
│   │   │   ├── schemas.py              # Pydantic data schemas (Audit, Sim, Chat, Recommendations)
│   │   │   ├── data_presets.py         # Grounded SME industrial cluster datasets
│   │   │   └── __init__.py             # Clean models exports
│   │   ├── routers/
│   │   │   ├── audit.py                # POST /api/audit/calculate, GET /api/audit/presets
│   │   │   ├── recommend.py            # POST /api/recommend/generate
│   │   │   ├── simulate.py             # POST /api/simulate/scenario
│   │   │   ├── chat.py                 # POST /api/chat
│   │   │   └── __init__.py             # Clean router exports
│   │   ├── services/
│   │   │   ├── emission_engine.py      # GHG accounting & Pareto 80/20 detection
│   │   │   ├── circular_recommender.py # Costed intervention ranking & payback math
│   │   │   ├── scenario_simulator.py   # Multi-variable sensitivity simulation
│   │   │   ├── chat_engine.py          # Grounded AI advisor reasoning engine
│   │   │   └── __init__.py             # Clean service exports
│   │   └── main.py                     # FastAPI application entrypoint & CORS
│   ├── tests/
│   │   ├── test_audit.py               # Calculation accuracy & Pareto validation tests
│   │   └── test_chat.py                # Chat engine integration tests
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
│   │   │   ├── AuditWizard.tsx         # Process stage parameter editor & CSV file ingestion
│   │   │   ├── ComplianceReport.tsx    # SEBI BRSR executive report & JSON manifest exporter
│   │   │   └── ChatAssistant.tsx       # Grounded AI adviser with action chip navigation
│   │   ├── data/presetAudits.ts        # Pre-packaged industrial cluster datasets
│   │   ├── services/
│   │   │   ├── api.ts                  # Centralized HTTP client with resilient fallback engine
│   │   │   └── csvParser.ts            # Bidirectional CSV import and export parser
│   │   └── types/audit.ts              # Core TypeScript interfaces
│   ├── package.json                    # Node dependencies and scripts
│   └── vite.config.ts                  # Vite configuration & PWA setup
│
├── sample_data/
│   ├── chemical_pharma_operational.csv # GIDC Ankleshwar cluster sample
│   ├── food_dairy_operational.csv      # Anand Dairy hub cluster sample
│   ├── steel_foundry_operational.csv   # Rajkot Aji Industrial Area cluster sample
│   └── textile_mill_operational.csv    # Surat Pandesara textile cluster sample
│
├── start.ps1                           # 1-click PowerShell runner
├── start.bat                           # 1-click Windows CMD runner
└── README.md                           # Master documentation
```

---

## 9. Quick Start Guide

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

### Option 2: Manual Terminal Launch

#### Terminal 1: Backend (FastAPI)
```powershell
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
* Interactive API Documentation (Swagger): `http://127.0.0.1:8000/docs`

#### Terminal 2: Frontend (Vite React)
```powershell
cd frontend
npm install
npm run dev
```
* Frontend Dashboard: `http://localhost:5173`

---

## 10. API Specification

### Core Endpoints

| Method | Route | Description | Request Body | Response |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/api/audit/calculate` | Compute Scope 1-3 footprint, Pareto hotspots, and circularity score | `AuditInput` | `AuditResult` |
| `GET` | `/api/audit/presets` | List metadata for all industrial cluster presets | None | `Dict[str, Any]` |
| `GET` | `/api/audit/presets/{key}` | Retrieve raw stages and inputs for a given preset | None | `AuditInput` |
| `POST` | `/api/recommend/generate` | Generate ranked circular solutions with CapEx & ROI | `AuditInput` | `List[CircularIntervention]` |
| `POST` | `/api/simulate/scenario` | Run sensitivity modeling on sliders and packages | `SimulationRequest` | `SimulationResult` |
| `POST` | `/api/chat` | Contextual AI advisory conversation with action chips | `ChatRequest` | `ChatResponse` |
| `GET` | `/health` | Healthcheck and service uptime status | None | `{"status": "healthy"}` |

---

## 11. Automated Verification & Quality Gates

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

---

## 12. Hackathon Evaluation Walkthrough

For judges evaluating CarbonLens AI during HackOut'26:

1. **Step 1: Industrial Preset Selection**
   - Click the preset selector in the top navigation bar.
   - Switch between **Surat Textile Mill**, **Rajkot Foundry**, **Ankleshwar Chemical**, and **Anand Dairy**.
   - Observe how the facility card, photo thumbnail, gross emissions, and Scope 1-3 breakdown dynamically update.
2. **Step 2: Pareto 80/20 Hotspot Discovery**
   - Navigate to the **Hotspots** tab.
   - Review the Pareto chart showing the vital 20% of equipment responsible for ~80% of emissions.
   - Inspect the equipment diagnostic table for leak points, severity levels, and root causes.
3. **Step 3: Sankey Flow Inspection**
   - Navigate to the **Flow** tab.
   - Click on any conversion node (e.g., **Stack Losses** or **Boiler Steam Generation**).
   - Review the detailed **Operational Flow Inspector** card detailing enthalpy and mass balance with a 1-click shortcut to relevant circular solutions.
4. **Step 4: Real-Time What-If Sensitivity Simulation**
   - Navigate to the **Simulator** tab.
   - Move the **Solar PV Offset** slider to 40% and the **Secondary Scrap Blend** slider to 20%.
   - Observe the live recalculation of emissions avoided, circularity index increase, one-time CapEx, and payback period.
   - Click the **Reset** button to restore baseline parameters.
5. **Step 5: Telemetry AI Adviser Interaction**
   - Click the floating **Adviser** button at the bottom right.
   - Select prompt chip **Plant Inefficiencies** or **SEBI BRSR Compliance**.
   - Click the suggested action chip **Generate BRSR Audit PDF** or an intervention shortcut directly from the chat.
6. **Step 6: SEBI BRSR Audit & Data Portability**
   - Open the **Compliance Report** modal.
   - Click **JSON Manifest** to download the structured ISO 14064-1 audit file.
   - Click **Print / Save as PDF** to preview the clean, multi-page print stylesheet.
   - Use the **Export Data** dropdown to download operational CSVs and re-import them via the **Audit Wizard**.

---

## 13. License & Attribution

* **Project**: CarbonLens AI
* **Hackathon**: HackOut'26 at Dhirubhai Ambani Institute of Information and Communication Technology (DA-IICT), Gandhinagar, Gujarat.
* **License**: Open-source under the [MIT License](LICENSE).

<div align="center">
  <sub>CarbonLens AI : Grounded Industrial Decarbonization & Circularity for Indian SMEs</sub>
</div>