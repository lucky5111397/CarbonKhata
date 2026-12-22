# CarbonKhata — Complete Codebase Audit (Upstream Foundation)

- **Upstream Repository**: https://github.com/sizwinz/EcoSpot
- **Upstream Commit SHA**: `6b467b26d28e60f88a42dd53ec7153c52ee3def4` (`main`, 28 commits from `7babdb8` to `6b467b2`)
- **Original License**: MIT — `Copyright (c) 2026 EcoSpot Team (HackOut'26 DA-IICT)`
- **Audit Date**: 2026-12-22
- **Scope**: Pre-feature technical audit performed during Phase 1 (Cloning, Rebranding & Setup).

---

## 1. Repository & Folder Structure

The repository is a two-tier monorepo with no database layer:

- **`backend/`**: FastAPI (`0.168.4`) + Pydantic (`2.14.4`) + Uvicorn (`0.58.0`) Python API
  - `app/main.py` — FastAPI entrypoint, CORS middleware, router mounting, `/health`, `/`
  - `app/models/schemas.py` — Pydantic request/response contracts (Audit, Simulation, Chat, Bill, Tariff, QuickEstimate)
  - `app/models/data_presets.py` — 4 in-memory Gujarat industrial presets (`textile`, `foundry`, `chemical`, `food_processing`)
  - `app/routers/` — `audit.py`, `recommend.py`, `simulate.py`, `chat.py`
  - `app/services/` — `emission_engine.py`, `circular_recommender.py`, `scenario_simulator.py`, `quick_estimator.py`, `bill_extractor.py`, `tariff_service.py`, `chat_engine.py`, plus 3 re-export wrappers (`audit_engine.py`, `recommendation_engine.py`, `simulator_engine.py`)
  - `tests/` — `test_audit.py`, `test_bill_extractor.py`, `test_chat.py`, `test_quick_estimator.py` (17 tests total)
  - `requirements.txt`, `run.py`, `.env.example`
- **`frontend/`**: React (`19.3.0`) + TypeScript (`6.0.3`) + Vite (`8.4.5`) + Tailwind CSS (`3.4.17`) PWA
  - `src/App.tsx` — Root dashboard controller (5 tabs: `overview`, `pareto`, `flow`, `recommendations`, `simulator`)
  - `src/components/` — `Navbar`, `BottomNav`, `MetricCards`, `HotspotAnalyzer`, `SankeyFlow`, `RecommendationCards`, `WhatIfSimulator`, `AuditWizard`, `ComplianceReport`, `ChatAssistant`, `PWAInstallPrompt`
  - `src/components/ui/` — 9 Radix/CVA UI primitives (`badge`, `button`, `card`, `dialog`, `progress`, `sheet`, `slider`, `tabs`, `tooltip`)
  - `src/services/` — `api.ts` (HTTP client + client-side fallbacks), `csvParser.ts`, `pdfGenerator.ts`
  - `src/data/presetAudits.ts` — Duplicate of backend presets for offline/fallback rendering
  - `src/types/` — `audit.ts`, `chat.ts`
  - `public/assets/` — 14 sector/solution/hero photography assets
  - `public/samples/` — `sample_dgvcl_industrial_electricity_bill.txt`, `sample_steam_coal_delivery_challan.txt`, `sample_industrial_audit_template.csv`
- **`sample_data/`**: `anand_dairy_audit.csv`, `ankleshwar_chemical_audit.csv`, `rajkot_foundry_audit.csv`, `surat_textile_audit.csv` *(Note: upstream README listed incorrect filenames)*
- **`docs/`**: `architecture.png`, `superpowers/plans/2026-09-12-render-deployment.md`, `superpowers/specs/2026-09-12-render-deployment-design.md`
- **Root**: `render.yaml`, `start.bat`, `start.ps1`, `LICENSE`, `README.md`, `.gitignore`

---

## 2. Architecture Summary

- **Frontend Architecture**: Single-page React 19 application managing all state in `App.tsx` via `useState`/`useEffect` (no router, no global store). Talks to FastAPI through `src/services/api.ts`, falling back silently to client-side approximations when the backend is unreachable. Uses `vite-plugin-pwa` (Workbox) for offline asset caching.
- **Backend Architecture**: Stateless FastAPI service. All presets are hardcoded Python objects; there is no database, ORM, session store, or file persistence.
- **Database Configuration**: **None.** No SQLite, PostgreSQL, MongoDB, Redis, or migrations exist.
- **Authentication / Authorization**: **None.** All endpoints are unauthenticated public routes. No RBAC, tenants, or user accounts exist.
- **Third-Party Integrations**: Optional REST calls via stdlib `urllib.request` to:
  1. Local Ollama (`/api/tags`, `/api/chat`, default `qwen3:8b` at `http://localhost:11434`)
  2. Google Gemini REST API (`generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent`)
  - No official `google-genai` SDK is used. No external payment, email, analytics, or storage SDKs are present.

---

## 3. API Endpoint Inventory

| Method | Endpoint | Router | Purpose | Auth |
| :--- | :--- | :--- | :--- | :---: |
| `GET` | `/` | `app/main.py` | Root metadata and endpoint list | None |
| `GET` | `/health` | `app/main.py` | Health probe | None |
| `POST` | `/api/audit/calculate` | `routers/audit.py` | Scope 1–3 emissions, Pareto 80/20 hotspots, circularity index | None |
| `POST` | `/api/audit/quick-estimate` | `routers/audit.py` | Converts monthly utility bill/fuel spend into 4 calibrated stages | None |
| `POST` | `/api/audit/parse-bill` | `routers/audit.py` | Multipart upload parser (PDF/text/CSV; AI + heuristic regex) | None |
| `GET` | `/api/audit/tariffs` | `routers/audit.py` | Returns GERC industrial tariff schedule (`HTP-I` / `LTMD`) | None |
| `GET` | `/api/audit/presets` | `routers/audit.py` | Lists metadata for 4 preset facilities | None |
| `GET` | `/api/audit/presets/{preset_key}` | `routers/audit.py` | Returns full `AuditInput` for a preset | None |
| `POST` | `/api/recommend/generate` | `routers/recommend.py` | Ranks sector-matched circular interventions by payback | None |
| `POST` | `/api/simulate/scenario` | `routers/simulate.py` | Simulates interventions + solar/scrap/thermal sliders | None |
| `POST` | `/api/chat` | `routers/chat.py` | Contextual chat (Ollama → Gemini → deterministic rules) | None |
| `GET` | `/api/chat/status` | `routers/chat.py` | Reports active AI provider and Ollama models | None |

---

## 4. Feature Status Classification

| Feature | Status | Details & File Paths |
| :--- | :---: | :--- |
| Dashboard shell & 5-tab navigation | **Functional** | `App.tsx`, `Navbar.tsx`, `BottomNav.tsx`, `MetricCards.tsx` |
| Scope 1–3 calculation & Pareto 80/20 | **Functional (with caveats)** | `emission_engine.py`, `HotspotAnalyzer.tsx`. Unversioned factors; water matched to `general: 1.50`. |
| Material & energy flow inspector | **Functional (visual 3-tier)** | `SankeyFlow.tsx` renders clickable 3-column card flow (not a mathematical SVG Sankey diagram). |
| Sector presets (4 Gujarat clusters) | **Functional (mock/sample)** | `data_presets.py`, `presetAudits.ts`, `sample_data/*.csv`. |
| Recommendation engine | **Partially valid / Heuristic** | `circular_recommender.py`, `RecommendationCards.tsx` (filtering/sorting/grid/table work; artificial ₹60,000 savings floor and heuristic CapEx/OPEX). |
| What-If scenario simulator | **Functional (heuristic)** | `scenario_simulator.py`, `WhatIfSimulator.tsx` (hardcodes `0.81` for solar offset; arbitrary circularity boosts). |
| Quick 30-second plant setup | **Functional (with data bugs)** | `quick_estimator.py`, `AuditWizard.tsx` (`treatment_method="recycled"` mismatch; softened water charged `1.50 kg CO2e/kg`). |
| CSV import & export | **Partially implemented** | `csvParser.ts` exports operational & BRSR CSVs cleanly; uses naive `split(',')` on import and drops `treatment_method`. Import UI button was removed in upstream commit `b7f2a6d`. |
| Digital PDF bill extraction | **Partially implemented** | `bill_extractor.py` extracts text via `pypdf` (previously undeclared in `requirements.txt`), falls back to regex with hardcoded defaults (`27600` kWh, `440` kVA, `18500` kg coal). |
| Image bill OCR (`.png`, `.jpg`) | **Simulated / Broken** | `AuditWizard.tsx` accepts image files, but `bill_extractor.py` has no vision/OCR payload path — falls back to printable ASCII bytes. |
| PDF report generation | **Functional (with hardcoded metadata)** | `pdfGenerator.ts` (`jsPDF` + `jsPDF-AutoTable`) and `ComplianceReport.tsx` (hardcoded audit date `12 September 2026`, grid region West). |
| AI chat assistant | **Dependent on external services (with fallback)** | `chat_engine.py`, `ChatAssistant.tsx` depend on local Ollama (`qwen3:8b`) or `GEMINI_API_KEY`; falls back cleanly to rule-based responses with some hardcoded figures. |
| GERC tariff schedule | **Static reference data** | `tariff_service.py` hardcodes Gujarat HTP-I / LTMD rates. |
| PWA installation & offline caching | **Functional** | `vite.config.ts`, `PWAInstallPrompt.tsx` (Workbox service worker). |
| Authentication / RBAC / Multi-tenant | **Not implemented** | Absent from upstream repo. |
| Duplicate invoice / conflict detection | **Not implemented** | Planned CarbonKhata Phase 2 feature. |
| Database / historical emissions | **Not implemented** | Planned CarbonKhata Phase 2 feature. |
| Supplier-approved buyer reports | **Not implemented** | Planned CarbonKhata Phase 2 feature. |

---

## 5. Verification of Section 11 Upstream Investigation Items

Every item flagged prior to Phase 1 was verified directly against source code and execution:

1. **Bill parser default `27,600 kWh` — CONFIRMED**
   - `backend/app/services/bill_extractor.py`: line 292 (`kwh = 27600.0`), line 304 (`kva = 440.0`), line 277 (`"Surat Texweave Dyeing Mill Pvt Ltd"`), line 281 (`"HT-29481/09-08"`), line 285 (`"August 2026"`), lines 330–342 (fuel fallbacks `18500`/`2400`/`1500`), line 378 (`145687.50`).
   - `frontend/src/services/api.ts`: fallback `parseUtilityBill` defaults `kwh = 27600`, `fuel_type: isCoal ? 'coal' : 'coal'`, `fuel_consumption_amount: 18500`.
2. **Artificial ₹60,000 minimum annual saving — CONFIRMED**
   - `backend/app/services/circular_recommender.py`: line 345 (`annual_savings = max(60000.0, annual_savings)`). Also `annual_savings_factor` is unused, and unmatched stage defaults `baseline_co2 = 25000.0`.
3. **Frontend fallback emission factor divergence — CONFIRMED**
   - `frontend/src/services/api.ts` (`clientSideAuditFallback`): hardcodes `gridFactor = 0.81` regardless of `grid_region`; omits 8 material factors; matches `polyester` before `recycled_polyester`; hardcodes waste factor to `0.45`; hardcodes `circularity_index: 34.5`; differs on Pareto cutoff (`<= 80` vs `< 80.0`); `simulateScenario` fallback omits 95% reduction cap; `generateQuickEstimate` fallback uses different stage splits.
4. **Undeclared `pypdf` dependency — CONFIRMED (Fixed in Phase 1)**
   - `backend/app/services/bill_extractor.py` line 16 imports `pypdf`, absent from upstream `backend/requirements.txt`. Added `pypdf>=5.0.0` (installed `7.4.2`) and `python-dotenv>=1.0.0` (installed `1.2.4`).
5. **Bill extractor test expects `0.90` vs fallback `0.85` — CONFIRMED (Observed via pytest)**
   - `backend/tests/test_bill_extractor.py` line 58 asserts `confidence_score >= 0.90`; `bill_extractor.py` line 381 returns `0.85`. Baseline `pytest` result: **16 passed, 1 failed**. Test was preserved intact.
6. **AI dependency on Ollama / Gemini — CONFIRMED**
   - `chat_engine.py`, `bill_extractor.py`, `routers/chat.py` require local Ollama (`OLLAMA_BASE_URL`, `OLLAMA_MODEL=qwen3:8b`) or `GEMINI_API_KEY` / `GOOGLE_API_KEY`, falling back gracefully to heuristics.
7. **Permissive CORS configuration — CONFIRMED (Fixed in Phase 1)**
   - Upstream `backend/app/main.py` lines 11–17 combined `allow_origins=["*"]` with `allow_credentials=True`. Updated to env-driven `CORS_ORIGINS` defaulting to localhost dev origins.
8. **Incorrect `render.yaml` API URL assumption — CONFIRMED (Mitigated in Phase 1)**
   - `render.yaml` used `fromService.property: host` (bare hostname without `https://` or `/api`). Updated `frontend/src/services/api.ts` with `resolveApiBaseUrl()` to normalize bare hostnames and missing `/api` suffixes.
9. **Hardcoded demonstration data in outputs — CONFIRMED**
   - Seen in `bill_extractor.py`, `emission_engine.py`, `circular_recommender.py`, `scenario_simulator.py`, `quick_estimator.py`, `chat_engine.py`, `ComplianceReport.tsx`, `pdfGenerator.ts` (`12 September 2026`), `MetricCards.tsx`, `SankeyFlow.tsx` (`0.81 kg CO2/unit`), and `api.ts` (`202.6 tCO2e/month`, `34.5`).

---

## 6. Additional Bugs & Technical Debt Discovered

- **`quick_estimator.py` / `emission_engine.py` water factor bug**: `"Softened Water"` / `"treated_water"` fails to match `"process_water"` (`0.0003`) and defaults to `"general": 1.50 kg CO2e/kg`, inflating Scope 3 emissions massively.
- **`quick_estimator.py` recycling string mismatch**: emits `treatment_method="recycled"` instead of `"recycled_offsite"`.
- **`bill_extractor.py` `billing_period` regex**: spans newlines and truncates (`"August 2026\nContra"`).
- **`AuditWizard.tsx` extraction badge mismatch**: checks exact strings (`'ollama_qwen3_8b'`, `'pypdf_stream'`, `'gemini_multimodal'`) while backend emits parenthesized tags (`'heuristic_regex (plain_text)'`).
- **`chat_engine.py` line 156**: checks non-existent attribute `boiler_fuel_type` on `AuditInput`.
- **`tariff_service.py` effective rate**: sample bill yields `12.81 ₹/kWh` (including fixed demand charges) vs documented `8.42 ₹/kWh`.
- **Emission factor doc/code mismatch**: `natural_gas` is `2.05` in code vs `2.75` in upstream README; `biomass` is `0.08` in code vs `0.05` in upstream README.
- **Security & privacy**: `/api/audit/parse-bill` has no file-size cap, MIME validation, or PII redaction prior to forwarding text to external LLMs; `AuditWizard.tsx` persists inputs to `localStorage`.
- **Unused files**: `frontend/src/App.css`, `frontend/src/assets/hero.png`, `react.svg`, `vite.svg`, `frontend/public/icons.svg`, and backend re-export wrappers `audit_engine.py`, `recommendation_engine.py`, `simulator_engine.py`.
- **Frontend lint**: `oxlint` reports `0 errors, 9 warnings` (unused `err` catch binding, Fast Refresh variant exports, `setState` in effects, `Date.now()` purity warnings in `ChatAssistant.tsx`).
- **npm audit (upstream lockfile)**: 14 vulnerabilities (1 low, 8 moderate, 3 high, 2 critical). Non-breaking `npm audit fix` reduced this to 4 moderate transitive advisories inside `vite-plugin-pwa@1.3.0 -> workbox-build -> glob/minimatch`.
