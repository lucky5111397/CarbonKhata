# Known Issues &amp; Technical Debt Ledger

This document tracks issues inherited from the upstream EcoSpot foundation (`6b467b26d28e60f88a42dd53ec7153c52ee3def4`) plus Phase 1 fixes and current remediation status across `CALC-01..06`, `BUG-01..08`, `SEC-01..02`, `DEBT-01..03`, and `TEST-01`.

> **Verification Honesty**: Code changes marked **Implemented fix, untested** have been written in source files but have **not** been executed under `pytest`, `npm run lint`, `tsc`, `npm run build`, live AI providers, or browser QA in this session.

---

## Previously Verified in Phase 1

| ID | Area | Issue | Resolution |
| :--- | :--- | :--- | :--- |
| FIX-01 | `backend/requirements.txt` | `pypdf` imported but missing from `requirements.txt`. | Added `pypdf` and `python-dotenv` (now expanded with SQLAlchemy, Alembic, psycopg, argon2-cffi, httpx, Pillow, pypdfium2, defusedxml). |
| FIX-02 | `backend/app/main.py` | CORS combined `allow_origins=["*"]` with `allow_credentials=True`. | Uses `CORS_ORIGINS` env var; disables `allow_credentials` if `*` is supplied. |
| FIX-03 | `backend/run.py`, `backend/app/main.py` | `.env` files were not loaded automatically. | Loads `backend/.env` via `python-dotenv` and `app/config.py`. |
| FIX-04 | `frontend/src/services/api.ts`, `render.yaml` | Render `fromService.property: host` returns a bare hostname without `https://` or `/api`. | Normalized in `api.ts`; `autoDeploy: false` preserved in `render.yaml`. |
| FIX-05 | `frontend/package-lock.json` | Critical/high npm advisories in upstream lockfile. | Non-breaking `npm audit fix` resolved critical/high items; see `SEC-01` below for moderate transitive advisories. |

---

## Calculation Issues (`CALC-01` – `CALC-06`)

| ID | Status | Files | Summary |
| :--- | :--- | :--- | :--- |
| **CALC-01** | Implemented fix, untested | `backend/app/services/bill_extractor.py`, `frontend/src/services/api.ts`, `frontend/src/types/audit.ts` | Removed all hardcoded fabricated bill defaults (`27600`, `440`, `18500`, `2400`, `1500`, `145687.50`, `"Surat Texweave Dyeing Mill Pvt Ltd"`, `"HT-29481/09-08"`, `"August 2026"`). Missing fields return `None` with explicit `review_status`; explicit `0` is preserved. |
| **CALC-02** | Implemented fix, untested | `backend/app/services/circular_recommender.py` | Removed the artificial `max(60000.0, annual_savings)` floor and `25000.0` fallback baseline. Added `Decimal`-safe `evaluate_upgrade_options(...)` with payback, simple return, NPV, guarded single-sign-change IRR, baseline-kWh cap, and heuristic budget portfolio labeled non-optimal. |
| **CALC-03** | Implemented fix, untested | `frontend/src/services/api.ts` | Removed `clientSideAuditFallback` and all mismatched browser-side calculation fallbacks (`0.81`, `34.5`, hardcoded waste factor, divergent Pareto cutoff/stage splits). API failures now surface explicit unavailable/retry states (`ErrorState`). |
| **CALC-04** | Implemented fix, untested | `backend/app/services/factor_registry.py`, `emission_engine.py`, `quick_estimator.py` | Mapped `softened_water`, `boiler_softened_feedwater`, `treated_water`, and `water` aliases to `process_water` (`0.0003 kg CO2e/kg`) instead of falling back to `general: 1.50`. Strict ledger calculation (`resolve_factor`) never falls back silently to `general` or `0`. |
| **CALC-05** | Implemented fix, untested | `backend/app/services/factor_registry.py`, `emission_engine.py`, `quick_estimator.py` | Normalized `recycled` to `recycled_offsite` (`0.09 kg CO2e/kg`) and credited both cleanly in `compute_circularity_index()`. Checked `recycled_polyester` before `polyester`. |
| **CALC-06** | Implemented fix, untested *(verification caveat remains)* | `backend/app/services/factor_registry.py`, `scenario_simulator.py`, `frontend/src/components/{MetricCards,SankeyFlow,ComplianceReport}.tsx` | Replaced hardcoded `0.81` in `scenario_simulator.py` and UI components with resolved `grid_region` / explicit factor snapshots. Separated illustrative `Demo v1` from `Reference Preset v1`. **Remaining caveat**: `Reference Preset v1` keeps `source_url=None` and documents the upstream code-vs-README discrepancy (`natural_gas`: `2.05` vs `2.75`, `biomass`: `0.08` vs `0.05`) pending verification against primary published sources. |

---

## Functional &amp; UI Bugs (`BUG-01` – `BUG-08`)

| ID | Status | Files | Summary |
| :--- | :--- | :--- | :--- |
| **BUG-01** | Implemented fix, untested | `backend/app/services/bill_extractor.py` | Restricted `billing_period` extraction to single-line matching so newlines are no longer captured and truncated. |
| **BUG-02** | Implemented fix, untested | `backend/app/services/bill_extractor.py`, `frontend/src/components/DocumentReview.tsx`, `AuditWizard.tsx`, `src/locales/{en,hi}.json` | Replaced mismatched badge string checks with honest canonical `extraction_source` tags (`amd_tokenlab_vision`, `amd_tokenlab_text`, `gemini_vision`, `gemini_text`, `pypdf_local_rules`, `plain_text_local_rules`, `manual_required`). |
| **BUG-03** | Implemented fix, untested | `backend/app/services/document_storage.py`, `bill_extractor.py`, `ai_provider.py` | Added bounded scanned-PDF rendering (`pypdfium2`, max 5 pages, max 1600px PNG) and opt-in vision calls via `ai_provider` (AMD Token Lab / Gemini). When `local_only` or unconfigured, returns `manual_required` instead of decoding binary bytes as text. |
| **BUG-04** | Implemented fix, untested | `backend/app/services/chat_engine.py` | Fixed non-existent `audit_input.boiler_fuel_type` lookup by inspecting `audit_input.stages`. |
| **BUG-05** | Implemented fix, untested | `backend/app/services/tariff_service.py` | Added `decompose_electricity_bill(...)` separating `energy_rate_per_kwh`, `variable_rate_per_kwh`, and `all_in_effective_rate_per_kwh` (fixed demand, fuel surcharge, duty/tax, rebates) with zero-kWh guard and component reconciliation notes. |
| **BUG-06** | Implemented fix, untested | `frontend/src/components/ComplianceReport.tsx`, `frontend/src/services/pdfGenerator.ts` | Removed hardcoded `12 September 2026` and `-09` suffix. Reports now separate **Reporting Period** from **Generated On** date dynamically. |
| **BUG-07** | Implemented fix, untested | `frontend/src/services/csvParser.ts`, `backend/app/services/ledger_service.py` | Replaced naive `split(',')` with RFC-4180 CSV parsing (quoted commas, escaped quotes, UTF-8 BOM, CRLF/LF, Indian number formats), preserved `treatment_method`, added negative/malformed row errors, and added `sanitizeCsvCell()` formula neutralization. |
| **BUG-08** | Implemented fix, untested | `backend/app/routers/chat.py`, `backend/app/services/ai_provider.py` | Removed hardcoded `"vision_ocr": "Standard Heuristic Parser"` and Ollama status strings. `GET /api/chat/status` performs zero model calls and reports honest per-provider states (`connected_last_request`, `configured`, `temporarily_unavailable`, `manual_mode`). |

---

## Security Issues (`SEC-01` – `SEC-02`)

| ID | Status | Files | Summary |
| :--- | :--- | :--- | :--- |
| **SEC-01** | Open (deferred) | `frontend/package-lock.json` | Moderate transitive npm advisories inherited from `vite-plugin-pwa` → `workbox-build` (`glob`/`minimatch`). Deferred to avoid forcing breaking major upgrades; re-check after running `npm audit` during verification. |
| **SEC-02** | Implemented fix, untested | `backend/app/services/document_storage.py`, `ai_provider.py`, `backend/app/routers/documents.py`, `audit.py` | Enforced 15 MiB size limit, declared MIME + magic-byte validation (`%PDF-`, PNG, JPEG, UTF-8 text/CSV), executable/HTML/SVG/archive/XML rejection, 20-page PDF cap, encrypted PDF detection, 8000×8000 / 40M-pixel Pillow cap, UUID private storage outside `frontend/public`, path-traversal guards, `X-Content-Type-Options: nosniff` + `Cache-Control: no-store, private`, and PII/secret redaction (`redact_sensitive_text`) before any consented cloud AI call. |

---

## Technical Debt (`DEBT-01` – `DEBT-03`)

| ID | Status | Files | Summary |
| :--- | :--- | :--- | :--- |
| **DEBT-01** | Partially addressed / preserved | `frontend/src/App.css`, `frontend/src/assets/*`, `frontend/public/icons.svg`, `backend/app/services/{audit,recommendation,simulator}_engine.py` | Legacy Python re-export wrappers are intentionally preserved for backward compatibility with existing tests/imports; unused starter assets remain low-priority cleanup items. |
| **DEBT-02** | Implemented partial refactor, untested | `frontend/src/components/AuditWizard.tsx` | Kept legacy Quick Setup, 4 Gujarat presets, and Advanced Stage Editor inside `AuditWizard.tsx`, while new ledger, document review, and TallyPrime import workflows live in dedicated modular components (`RecordsLedger.tsx`, `DocumentReview.tsx`, `TallyImportView.tsx`). Further splitting of `AuditWizard.tsx` remains optional maintenance. |
| **DEBT-03** | Implemented fix, untested | `backend/app/services/chat_engine.py`, `frontend/src/services/api.ts` | Removed hardcoded demonstration figures (`INR 11.2 Lakhs`, `~77 tonnes/year`, `202.6 tCO2e/month`) from chat replies and API fallbacks. |

---

## Legacy Test (`TEST-01`)

| ID | Status | Files | Summary |
| :--- | :--- | :--- | :--- |
| **TEST-01** | **Expected failure (preserved intentionally)** | `backend/tests/test_bill_extractor.py` (lines 57–58, 67), `backend/app/services/bill_extractor.py` | **Legacy offline extraction test preserved unchanged.** The old test asserts `result.confidence_score &gt;= 0.90` and `len(result.suggested_stages) == 4` for the offline DGVCL fixture. CarbonKhata's honest extractor **no longer fabricates `0.90` confidence scores** (`confidence_score=None`) or placeholder stage splits (`suggested_stages=[]`). When `pytest` is run later, this test is expected to fail until the test suite is updated to match the non-fabricating contract. |

---

## Static Audit Alignment Notes (Updated, Untested)

Mismatches reported in `@be-api` (#24) and `@integrator` static audit (#30) have been updated in source code (**still untested at runtime**):
1. `frontend/src/services/api.ts`: bidirectional contract adapters added across `auth` (`acceptInvitation`), `orgs`, `ledger`, `documents` (`confirmDocument`), `planning`, `reports` (including safe stringification of `factor_versions`/`inclusions_summary`/`exclusions_summary`), and `chat` (`.status` → `.state` / `.ok` → `.reachable`).
2. `backend/app/services/demo_seed.py`: `compute_demo_duplicate_key(...)` delegates to `ledger_service.build_duplicate_identity_key(...)`.
3. `backend/app/models/schemas.py` &amp; `backend/app/routers/auth.py`: added `electricity_tariff_inr` and `available_budget_inr` to `OrgSummary` (redacted to `None` for `buyer_reviewer`).
4. `backend/app/routers/ledger.py` &amp; `documents.py`: sibling conflict re-checks on editing excluded/duplicate records and confirming conflicting doc lines; ASCII filename allowlist on `Content-Disposition`.
5. `frontend/src/components/RecordsLedger.tsx`: fixed `downloadCsvFile` 3-arg signature calls and `review_status` (`'approved'` / `'conflict'`).
6. `frontend/src/components/{RecommendationCards,WhatIfSimulator,ComplianceReport}.tsx` &amp; `frontend/src/data/presetAudits.ts`: owner-only gating on `/api/planning/*`, `'active'`/`'approved'` buyer relationship statuses, and removed stale preset labels.
7. `.gitignore`: verified `backend/.data/` and `.env*` are ignored.
8. `frontend/src/services/pdfGenerator.ts`: standard Helvetica PDF fonts lack Devanagari glyph coverage; Hindi report PDFs should use browser Print-to-PDF (`@media print` light stylesheet) until an embedded Unicode Devanagari font is added if needed.
