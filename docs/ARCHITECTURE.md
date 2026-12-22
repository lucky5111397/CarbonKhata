# CarbonKhata — Current System Architecture

This document describes the **currently implemented** architecture of CarbonKhata (Phase 1 baseline derived from EcoSpot). Planned Phase 2 capabilities (database persistence, RBAC, duplicate invoice detection, supplier-approved buyer reports) are clearly separated below.

---

## 1. High-Level System Architecture

```mermaid
flowchart LR
    subgraph Client["Frontend (React 19 + TypeScript + Vite + PWA)"]
        UI["Dashboard UI\n(Overview, Hotspots, Flow,\nSolutions, Simulator)"]
        Wiz["AuditWizard\n(Quick Setup, Bill OCR,\nMachinery Stages)"]
        Chat["ChatAssistant\n(Markdown + Action Chips)"]
        Rep["ComplianceReport\n(JSON / jsPDF Export)"]
        API["services/api.ts\n(HTTP Client + Fallbacks)"]
        LS[("localStorage\ncarbonkhata_wizard_quick_inputs")]
    end

    subgraph Backend["Backend (FastAPI + Python 3.12)"]
        Main["app/main.py\n(CORS, .env, Routers)"]
        RA["routers/audit.py\n(/api/audit/*)"]
        RR["routers/recommend.py\n(/api/recommend/*)"]
        RS["routers/simulate.py\n(/api/simulate/*)"]
        RC["routers/chat.py\n(/api/chat/*)"]

        EE["emission_engine.py\n(Scope 1-3 + Pareto)"]
        CR["circular_recommender.py\n(CapEx, OPEX, Payback)"]
        SS["scenario_simulator.py\n(Slider Sensitivity)"]
        QE["quick_estimator.py\n(Sector Templates)"]
        BE["bill_extractor.py\n(pypdf + AI + Regex)"]
        TS["tariff_service.py\n(GERC HTP-I / LTMD)"]
        CE["chat_engine.py\n(AI + Expert Rules)"]
        DP[("models/data_presets.py\n(4 In-Memory Presets)")]
    end

    subgraph External["Optional AI Providers"]
        Ollama["Local Ollama\n(qwen3:8b @ :11434)"]
        Gemini["Google Gemini REST API\n(gemini-2.5-flash)"]
    end

    UI --> API
    Wiz --> API
    Wiz <--> LS
    Chat --> API
    Rep --> UI
    API -- "HTTP JSON / multipart" --> Main

    Main --> RA
    Main --> RR
    Main --> RS
    Main --> RC

    RA --> EE
    RA --> QE
    RA --> BE
    RA --> TS
    RA --> DP
    RR --> EE
    RR --> CR
    RS --> EE
    RS --> CR
    RS --> SS
    RC --> CE

    BE -. "1. Optional" .-> Ollama
    BE -. "2. Optional" .-> Gemini
    CE -. "1. Optional" .-> Ollama
    CE -. "2. Optional" .-> Gemini
```

---

## 2. Core Data Flow (Audit → Recommendation → Simulation)

```mermaid
sequenceDiagram
    actor User as MSME User
    participant FE as React Dashboard
    participant API as FastAPI Backend
    participant EE as emission_engine.py
    participant CR as circular_recommender.py
    participant SS as scenario_simulator.py

    User->>FE: Select preset / complete Quick Setup / upload bill
    FE->>API: POST /api/audit/calculate (AuditInput)
    API->>EE: run_audit(audit_input)
    EE-->>API: AuditResult (Scope 1/2/3, Pareto hotspots, Circularity)
    API-->>FE: AuditResult (or clientSideAuditFallback on network failure)

    FE->>API: POST /api/recommend/generate (AuditInput)
    API->>EE: run_audit(audit_input)
    API->>CR: generate_recommendations(audit_input, audit_result)
    CR-->>API: CircularIntervention[] sorted by payback
    API-->>FE: CircularIntervention[]

    User->>FE: Adjust solar / scrap / thermal sliders or toggle upgrades
    FE->>API: POST /api/simulate/scenario (SimulationRequest)
    API->>SS: run_simulation(request)
    SS-->>API: SimulationResult (before/after CO2, CapEx, savings, payback)
    API-->>FE: SimulationResult
```

---

## 3. Bill Extraction & AI Fallback Pipeline

```mermaid
flowchart TD
    Upload["POST /api/audit/parse-bill\n(PDF, TXT, CSV, or Image*)"]
    Extract["Text Extraction\n1. pypdf PdfReader\n2. UTF-8 / Latin-1 decode\n3. Raw ASCII printable fallback"]
    Ollama{"Local Ollama\nreachable?"}
    Gemini{"GEMINI_API_KEY /\nGOOGLE_API_KEY set?"}
    Heuristic["Heuristic Regex Parser\n(_parse_heuristic_gujarat_bill)\nconfidence = 0.85"]
    Out["ParsedBillResponse\n+ missing_data_warnings\n+ suggested_stages"]

    Upload --> Extract
    Extract --> Ollama
    Ollama -- "Valid JSON" --> Out
    Ollama -- "Fail / Unavailable" --> Gemini
    Gemini -- "Valid JSON" --> Out
    Gemini -- "Fail / Unset" --> Heuristic
    Heuristic --> Out
```

> `*` Note: Although the frontend file picker accepts `.png`, `.jpg`, and `.jpeg`, the current backend does not pass image bytes to a vision OCR model or Tesseract; binary images fall back to ASCII extraction. See [KNOWN_ISSUES.md](KNOWN_ISSUES.md).

---

## 4. Storage & Persistence (Current State)

- **No database is used** in Phase 1. Preset facility datasets live in memory (`backend/app/models/data_presets.py` and mirrored in `frontend/src/data/presetAudits.ts`).
- Browser `localStorage` stores only Quick Setup wizard inputs (`carbonkhata_wizard_quick_inputs`).
- Service Worker (`vite-plugin-pwa` / Workbox) precaches static assets and caches Google Fonts.

---

## 5. Planned Phase 2 Architecture Additions (Not Yet Implemented)

- Relational database persistence for MSME suppliers, uploaded bills/invoices, purchase records, and historical emissions.
- Duplicate invoice and conflicting-record detection pipeline.
- Version-controlled emission factor registry (single source of truth shared between backend and frontend).
- Budget-constrained financial optimization engine (Payback, ROI, NPV/IRR).
- Supplier-controlled buyer report snapshots with approval workflow and RBAC.
