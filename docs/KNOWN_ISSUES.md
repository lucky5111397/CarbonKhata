# Known Issues & Technical Debt Ledger

This document tracks verified issues inherited from the upstream EcoSpot foundation (`6b467b26d28e60f88a42dd53ec7153c52ee3def4`) plus issues fixed during Phase 1 setup. Per Phase 1 rules, **scientific formulas and business logic were NOT silently altered** — calculation/logic issues are documented here for Phase 2.

---

## Fixed in Phase 1

| ID | Area | Issue | Resolution |
| :--- | :--- | :--- | :--- |
| FIX-01 | `backend/requirements.txt` | `pypdf` was imported in `bill_extractor.py` but missing from `requirements.txt`. | Added `pypdf>=5.0.0` and `python-dotenv>=1.0.0` (verified installed). |
| FIX-02 | `backend/app/main.py` | CORS used `allow_origins=["*"]` with `allow_credentials=True` (invalid CORS combination / overly permissive). | Configured `CORS_ORIGINS` env var defaulting to local dev origins; disables `allow_credentials` if `*` is explicitly set. |
| FIX-03 | `backend/run.py`, `backend/app/main.py` | `.env` files were not loaded automatically. | Added `python-dotenv` `load_dotenv()`. |
| FIX-04 | `frontend/src/services/api.ts`, `render.yaml` | Render `fromService.property: host` returns a bare hostname without `https://` or `/api`. | Added `resolveApiBaseUrl()` to prepend `https://` (or `http://` for localhost) and append `/api`; disabled `autoDeploy` in `render.yaml`. |
| FIX-05 | `frontend/package-lock.json` | 14 npm vulnerabilities (including 2 critical: `vite`, `cross-spawn`; 3 high: `brace-expansion`, `dompurify`, `source-map-js`). | Ran non-breaking `npm audit fix` (no `--force`), resolving all critical and high issues. See SEC-01 for the 4 remaining moderate transitive advisories. |

---

## Open — High Priority (Deferred to Phase 2)

### CALC-01: Electricity Bill Parser Inserts Hardcoded Default Values
- **Files**: `backend/app/services/bill_extractor.py` (lines 277–342, 378), `frontend/src/services/api.ts` (lines 326–365)
- **Finding**: When regex matching fails on a non-fuel document, backend defaults `kwh = 27600.0`, `kva = 440.0`, `consumer_name = "Surat Texweave Dyeing Mill Pvt Ltd"`, `consumer_no = "HT-29481/09-08"`, `billing_period = "August 2026"`, fuel fallbacks (`coal = 18500`, `natural_gas = 2400`, `diesel = 1500`), and `total_bill_amount_inr = 145687.50` for fuel challans. The frontend fallback always injects `fuel_type: 'coal'`, `18500 kg` coal, and `2400 m³` natural gas even on electricity-only bills.
- **Impact**: Unrecognized or incomplete uploads silently produce fabricated utility metrics instead of flagging missing fields.

### CALC-02: Recommendation Engine Artificial ₹60,000 Savings Floor
- **File**: `backend/app/services/circular_recommender.py` (line 345)
- **Finding**: `annual_savings = max(60000.0, annual_savings)` imposes an artificial minimum annual saving regardless of actual plant size or baseline emissions. Also `annual_savings_factor` in `INTERVENTION_TEMPLATES` is defined but unused, and missing stage breakdown falls back to `baseline_co2 = 25000.0`.
- **Impact**: Small MSMEs receive overstated ROI and artificially shortened payback periods.

### CALC-03: Frontend Fallback Calculations Diverge from Backend Engine
- **Files**: `frontend/src/services/api.ts` vs `backend/app/services/emission_engine.py`, `scenario_simulator.py`, `quick_estimator.py`
- **Findings**:
  - `clientSideAuditFallback` hardcodes `gridFactor = 0.81` instead of using `audit.grid_region`.
  - Material factors omit `recycled_polyester`, `caustic_soda`, `scrap_steel`, `virgin_aluminium`, `recycled_aluminium`, `process_water`, `milk_raw`, `packaging_cardboard`. Substring matching (`name.includes('polyester')`) misclassifies `recycled_polyester` as `4.3` instead of `1.4`.
  - Waste factor is hardcoded to `0.45` instead of treatment-specific backend values (`landfill: 1.15`, `incinerated: 1.85`, `vented: 0.95`, `recycled_offsite: 0.09`).
  - `circularity_index` is hardcoded to `34.5`.
  - Pareto cutoff uses `cumulative <= 80` instead of backend `prev_cumulative < 80.0`.
  - `simulateScenario` fallback omits the 95% reduction cap.
  - `generateQuickEstimate` fallback uses different stage splits (`0.2/0.5/0.2/0.1`) and names than backend.

### CALC-04: Water Treated as `general` Material (`1.50 kg CO2e/kg`) in Quick Estimator
- **Files**: `backend/app/services/quick_estimator.py` + `backend/app/services/emission_engine.py`
- **Finding**: `quick_estimator.py` emits `"Softened Water"` / `"Boiler Softened Feedwater"` and `data_presets.py` uses `"treated_water"`, whereas `MATERIAL_EMISSION_FACTORS` only matches `"process_water"` (`0.0003`). Unmatched names fall back to `"general": 1.50`, inflating Scope 3 emissions by orders of magnitude (e.g., 45,000 kg water → 67.5 tCO2e!).
- **Impact**: Major Scope 3 accuracy bug for textile/food quick-estimated and preset audits.

### CALC-05: Treatment Method String Mismatch (`recycled` vs `recycled_offsite`)
- **Files**: `backend/app/services/quick_estimator.py`, `backend/app/services/emission_engine.py`
- **Finding**: `quick_estimator.py` sets `treatment_method: "recycled"`, while `WASTE_EMISSION_FACTORS` and `compute_circularity_index()` only recognize `"recycled_offsite"`. Recycled streams are billed `0.40` instead of `0.09` and excluded from circularity credit.

### CALC-06: Emission Factor Discrepancies & Unversioned Constants
- **Files**: `backend/app/services/emission_engine.py`, `docs/UPSTREAM_README.md`, `backend/app/services/scenario_simulator.py`
- **Findings**:
  - `natural_gas` is `2.05` in code vs `2.75` in upstream README.
  - `biomass` is `0.08` in code vs `0.05` in upstream README.
  - `scenario_simulator.py` line 32 hardcodes `0.81` for solar offset instead of using `GRID_EMISSION_FACTORS[grid_region]`.
  - Frontend UI (`MetricCards.tsx`, `SankeyFlow.tsx`, `ComplianceReport.tsx`) hardcodes `0.81 kg CO2/unit` and `Central Electricity Authority (West)` regardless of selected `grid_region`.

### TEST-01: Upstream Failing Bill Extractor Test
- **Files**: `backend/tests/test_bill_extractor.py` (line 58), `backend/app/services/bill_extractor.py` (line 381)
- **Finding**: Test asserts `result.confidence_score >= 0.90`, but deterministic heuristic fallback returns `0.85`. Test was **preserved intact** (not weakened) and currently fails when Ollama/Gemini are unavailable.

---

## Open — Medium Priority

| ID | File(s) | Description |
| :--- | :--- | :--- |
| BUG-01 | `backend/app/services/bill_extractor.py` | `billing_period` regex captures across newlines and truncates at 18 chars (`"August 2026\nContra"` in test output). |
| BUG-02 | `backend/app/services/bill_extractor.py`, `frontend/src/components/AuditWizard.tsx` | Extraction source badge checks exact strings (`'ollama_qwen3_8b'`, `'pypdf_stream'`, `'gemini_multimodal'`), whereas backend emits `'ollama_qwen3 (plain_text)'`, `'heuristic_regex (pypdf_pdf_stream)'`, `'gemini_multimodal (plain_text)'` — badge always falls through to `DISCOM Heuristic Parser`. |
| BUG-03 | `backend/app/services/bill_extractor.py` | Accepted image uploads (`.png`, `.jpg`, `.jpeg`) are not sent to OCR/vision models; raw ASCII fallback produces unusable text. |
| BUG-04 | `backend/app/services/chat_engine.py` (line 156) | Checks `hasattr(request.audit_input, 'boiler_fuel_type')` which does not exist on `AuditInput`. |
| BUG-05 | `backend/app/services/tariff_service.py` | `effective_rate_per_kwh` divides total bill (including fixed demand charges) by kWh, producing `12.81` on the sample DGVCL bill instead of documented `8.42`. |
| BUG-06 | `frontend/src/components/ComplianceReport.tsx`, `frontend/src/services/pdfGenerator.ts` | Report audit date is hardcoded to `12 September 2026` with ref suffix `-09`. |
| BUG-07 | `frontend/src/services/csvParser.ts` | Uses naive `split(',')` (breaks on quoted commas) and drops `treatment_method` on import/export; no validation for negative values or malformed rows. |
| BUG-08 | `backend/app/routers/chat.py` | `get_ai_status()` hardcodes `"vision_ocr": "Standard Heuristic Parser"` even when Ollama/Gemini are configured. |
| SEC-01 | `frontend/package-lock.json` | 4 moderate transitive npm advisories remain in `vite-plugin-pwa@1.3.0 -> workbox-build -> glob/minimatch`. Resolving requires downgrading `vite-plugin-pwa` to `1.1.0` or upgrading to `2.0.0` (deferred to avoid breaking major change). |
| SEC-02 | `backend/app/routers/audit.py` | `/api/audit/parse-bill` lacks upload file-size limits, content-type/magic-byte validation, and PII redaction before sending bill text to external LLMs. |
| DEBT-01 | `frontend/src/App.css`, `frontend/src/assets/*`, `frontend/public/icons.svg`, `backend/app/services/{audit,recommendation,simulator}_engine.py` | Unused Vite starter files and unused Python re-export wrappers. |
| DEBT-02 | `frontend/src/components/AuditWizard.tsx` | Large monolithic component (1,898 lines) combining Quick Setup, Bill OCR, and Advanced Stage Editor. |
| DEBT-03 | `backend/app/services/chat_engine.py`, `frontend/src/services/api.ts` | Hardcoded demonstration numbers (`INR 11.2 Lakhs`, `~77 tonnes/year`, `202.6 tCO2e/month`) inside heuristic chat replies. |
