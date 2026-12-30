# Known Issues & Technical Debt Ledger

This document tracks issues inherited from the upstream EcoSpot foundation (`6b467b26d28e60f88a42dd53ec7153c52ee3def4`) plus Phase 1 fixes, current remediation status across `CALC-01..06`, `BUG-01..08`, `SEC-01..02`, `DEBT-01..03`, and `TEST-01`, and verified authoritative emission factor publications.

> **Verification Honesty (2026-12-30)**:
> - **VERIFIED (Phase 1 QA green, `#86/#89/#90/#91`)**: Migration `0002_phase1_evidence_planning` (26 app tables + `alembic_version` = **27 tables**, 4/4 disposable proofs, live DB `659456` bytes read-only `ok`/`fk []`/exact row counts matching `#67`), isolated `alembic upgrade head`/`current`/`heads` (`0002_phase1_evidence_planning (head)`), full `pytest tests -q --tb=short` (**`42 passed, 8 warnings in 35.04s`**, exit `0`, incl. `test_phase1_acceptance.py` and QA fixes `#89`/`#90`/`#91`), frontend `oxlint` (`0` errors, **`55`** warnings), `tsc` app/node (exit `0`), EN/HI parity (**`710`/`710`**). Prior pre-Phase-1 checks passed `IMPORT_OK 17`, PowerShell AST (`0` errors), and read-only `npm audit`. See [TEST_REPORT.md](TEST_REPORT.md).
> - **NOT RUN / PENDING**: Phase 1 live browser E2E visual QA is **`PARTIAL / PENDING INTERACTIVE RE-TEST`** (initial `8011`/`5174` API journey verified key flows; full interactive UI click-through + `390×844` screenshots pending after server restart removed Playwright MCP tool). `npm run build` not run in Phase 1 (prior 2026-12-25/26 build passed with `46` precached PWA entries). Live PostgreSQL migration and live AMD Token Lab / Gemini API probes remain pending. Existing `backend/.env` keys are preserved untouched (values never printed); `backend/.env.example` keeps all API keys empty.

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
| **CALC-01** | **VERIFIED** (backend pytest; browser QA pending) | `backend/app/services/bill_extractor.py`, `frontend/src/services/api.ts`, `frontend/src/types/audit.ts` | Removed all hardcoded fabricated bill defaults (`27600`, `440`, `18500`, `2400`, `1500`, `145687.50`, `"Surat Texweave Dyeing Mill Pvt Ltd"`, `"HT-29481/09-08"`, `"August 2026"`). Missing fields return `None` with explicit `review_status`; explicit `0` is preserved. |
| **CALC-02** | **VERIFIED** (`pytest` + `final-qa` Section 6 math) | `backend/app/services/circular_recommender.py`, `frontend/src/services/api.ts` | Removed artificial `max(60000.0, annual_savings)` floor and `25000.0` fallback baseline. Verified `Decimal`-safe `evaluate_upgrade_options(...)`: `₹9600 / 60 kWh/mo / ₹8 / ₹960` → gross `₹5760`, net `₹4800`, payback `24 mo`, return `50%`; tariff `₹10` → net `₹6240`, payback `~18.4615 mo` (display `18.5`). Fixed `discount_rate_pct / 100` (`0.5%` → `0.005`, `1%` → `0.01`), `blended_payback_months`, negative-savings/over-budget exclusions, and non-demo tariff requirement (HTTP 422). |
| **CALC-03** | **VERIFIED** (static audit + `tsc`) | `frontend/src/services/api.ts` | Removed `clientSideAuditFallback` and all mismatched browser-side calculation fallbacks (`0.81`, `34.5`, `|| 8` / `?? 8` tariff fallbacks, hardcoded waste factor, divergent Pareto cutoff/stage splits). API failures surface explicit unavailable/retry states (`ErrorState`). |
| **CALC-04** | **VERIFIED** (`pytest`) | `backend/app/services/factor_registry.py`, `emission_engine.py`, `quick_estimator.py` | Mapped `softened_water`, `boiler_softened_feedwater`, `treated_water`, and `water` aliases to `process_water` (`0.0003 kg CO2e/kg`) instead of falling back to `general: 1.50`. Strict ledger calculation (`resolve_factor`) never falls back silently to `general` or `0`; draft/retired factors cannot shadow approved factors. |
| **CALC-05** | **VERIFIED** (`pytest`) | `backend/app/services/factor_registry.py`, `emission_engine.py`, `quick_estimator.py` | Normalized `recycled` to `recycled_offsite` (`0.09 kg CO2e/kg`) and credited both cleanly in `compute_circularity_index()`. Checked `recycled_polyester` before `polyester`. *(See authoritative research flag below: `0.09` is ~19× higher than DESNZ 2025 transport+sorting recycling proxy.)* |
| **CALC-06** | **VERIFIED** (code & `#73` audit) · **Owner factor adoption pending** | `backend/app/services/factor_registry.py`, `backend/app/routers/factors.py`, `scenario_simulator.py`, `frontend/src/components/{MetricCards,SankeyFlow,ComplianceReport}.tsx` | Replaced hardcoded `0.81` with resolved `grid_region` / explicit snapshots. Non-demo orgs block illustrative/unverified factors at both engine (`is_partial=True`, `missing_factors`) and report-transition (`409`). **`#73` audit complete**: **25** optional adoptable `VERIFIED_PUBLISHED_REFERENCE_FACTORS` (`reference_unverified` until owner adopts via `POST /api/factors/adopt-reference` & approves) + **15** `FACTOR_AUDIT_GUIDANCE` items. Corrected natural gas (`2.06672` vs DEFRA 2022 `2.01574` vs stoichiometric CH₄ `2.75`), LPG mass (`2.93936` vs CO₂-only `2.93518`), and biomass (`0.05519` CH₄+N₂O + `1.67718` biogenic CO₂ memo). Full table: [EMISSION_FACTOR_SOURCES.md](EMISSION_FACTOR_SOURCES.md). |

---

## Authoritative Emission Factor Audit Summary (`CALC-06`)

The complete, canonical audit — **25** adoptable entries in `VERIFIED_PUBLISHED_REFERENCE_FACTORS`, **15** `FACTOR_AUDIT_GUIDANCE` items, **31** normalized legacy `REFERENCE_PRESET_FACTORS`, exact verbatim URLs only, `foreign_proxy_uk` scoping, EPD caveats, `needs_verification` items, and `POST /api/factors/adopt-reference` workflow — lives in **[EMISSION_FACTOR_SOURCES.md](EMISSION_FACTOR_SOURCES.md)**.

Key resolved corrections from `#73` (superseding earlier `#46` notes):
- **CEA India CO₂ Baseline**: [`https://cea.nic.in/cdm-co2-baseline-database`](https://cea.nic.in/cdm-co2-baseline-database) — single synchronized national grid (`v22.0`: `0.675`, `v22.0 CM`: `0.705`, `v21.0`: `0.710`, `v20.0`: `0.727` with `0.716` secondary-source caveat, `tCO₂/MWh`, CO₂-only).
- **UK DESNZ 2025**: [`https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2025`](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2025) — **natural gas** corrected from DEFRA/BEIS 2022 `2.01574` → **`2.06672 kg CO₂e/m³`** (legacy doc `2.75 kg CO₂/kg` = stoichiometric pure CH₄ mass basis); **LPG mass** corrected from CO₂-only `2.93518` → **`2.93936 kg CO₂e/kg`**; **biomass wood pellets** Scope 1 CH₄+N₂O = **`0.05519 kg CO₂e/kg`** + memo **`biogenic_co2_memo_per_unit = 1.67718 kg CO₂/kg`**.
- **India Green Steel Taxonomy** (threshold guidance only): [`https://steel.gov.in`](https://steel.gov.in) (`<2.2 tCO₂e/tfs`; 5-star `<=1.6`, 4-star `>1.6–2.0`, 3-star `>2.0–2.2`, NISST).
- **No verbatim deep URL** (`source_url=None`): worldsteel 2025 steel route benchmarks (`2.65`/`0.76`/`1.67`/`2.17`), IAI aluminium range, LCA literature items, and `needs_verification` entries (`caustic_soda`, `reactive_dye`, `organic_solvents`, `waste_vented`, high-COD industrial effluent).

---

## Functional & UI Bugs (`BUG-01` – `BUG-08`)

| ID | Status | Files | Summary |
| :--- | :--- | :--- | :--- |
| **BUG-01** | **VERIFIED** (`pytest`) | `backend/app/services/bill_extractor.py` | Restricted `billing_period` extraction to single-line matching so newlines are no longer captured and truncated. |
| **BUG-02** | **VERIFIED** (`pytest` + `tsc`) | `backend/app/services/bill_extractor.py`, `frontend/src/components/DocumentReview.tsx`, `AuditWizard.tsx`, `src/locales/{en,hi}.json` | Replaced mismatched badge string checks with honest canonical `extraction_source` tags (`amd_tokenlab_vision`, `amd_tokenlab_text`, `gemini_vision`, `gemini_text`, `pypdf_local_rules`, `plain_text_local_rules`, `manual_required`). |
| **BUG-03** | **IMPLEMENTED BUT UNTESTED** (live vision needs keys) | `backend/app/services/document_storage.py`, `bill_extractor.py`, `ai_provider.py` | Added bounded scanned-PDF rendering (`pypdfium2`, max 5 pages, max 1600px PNG) and opt-in vision calls via `ai_provider` (AMD Token Lab / Gemini). `local_only` / unconfigured returns `manual_required` (verified offline; live vision **PENDING EXTERNAL CONFIGURATION**). |
| **BUG-04** | **VERIFIED** (`pytest`) | `backend/app/services/chat_engine.py` | Fixed non-existent `audit_input.boiler_fuel_type` lookup by inspecting `audit_input.stages`. |
| **BUG-05** | **VERIFIED** (`pytest`) | `backend/app/services/tariff_service.py` | Added `decompose_electricity_bill(...)` separating `energy_rate_per_kwh`, `variable_rate_per_kwh`, and `all_in_effective_rate_per_kwh` (fixed demand, fuel surcharge, duty/tax, rebates) with zero-kWh guard and component reconciliation notes. |
| **BUG-06** | **IMPLEMENTED BUT UNTESTED** (browser PDF QA pending) | `frontend/src/components/ComplianceReport.tsx`, `frontend/src/services/pdfGenerator.ts` | Removed hardcoded `12 September 2026` and `-09` suffix. Reports separate **Reporting Period** from **Generated On** date dynamically; draft buyer PDFs carry `DRAFT - NOT APPROVED`. |
| **BUG-07** | **VERIFIED** (`pytest` + `tsc`) | `frontend/src/services/csvParser.ts`, `backend/app/services/ledger_service.py`, `backend/app/routers/ledger.py` | RFC-4180 CSV parsing, preserved `treatment_method`, `csv_stage` expansion preserving electricity + fuel + material + waste rows, server commit-time duplicate recheck, export round-trip headers, negative/malformed row errors, and `sanitizeCsvCell()` formula neutralization. |
| **BUG-08** | **VERIFIED** (`pytest`, offline `manual_mode`) | `backend/app/routers/chat.py`, `backend/app/services/ai_provider.py` | Removed hardcoded `"vision_ocr": "Standard Heuristic Parser"` and Ollama status strings. `GET /api/chat/status` performs zero model calls and reports honest per-provider states (`connected_last_request`, `configured`, `temporarily_unavailable`, `manual_mode`). |

---

## Security Issues (`SEC-01` – `SEC-02`)

| ID | Status | Files | Summary |
| :--- | :--- | :--- | :--- |
| **SEC-01** | **BLOCKED** (4 moderate deferred — breaking fix) | `frontend/package-lock.json` | Prior non-breaking `npm audit fix` resolved HIGH `es-toolkit` (`GHSA-mc5p-3gj7-h877`). Read-only `npm audit` on 2026-12-29 reports **`4 moderate severity vulnerabilities`**: `glob 9.0.0 - 13.0.7` (`GHSA-3g3m-2fjr-6pw4`), `minimatch 7.0.0 - 11.0.7` (`GHSA-g3hv-75wg-m249`, `GHSA-c859-jr93-m5j4`), transitive via `vite-plugin-pwa >=1.2.0` → `workbox-build >=7.4.0`. Fix requires breaking `npm audit fix --force` downgrading to `vite-plugin-pwa@1.1.0`. |
| **SEC-02** | **VERIFIED** (`pytest`; live cloud redaction untested) | `backend/app/services/document_storage.py`, `ai_provider.py`, `backend/app/routers/documents.py`, `audit.py` | Enforced 15 MiB size limit, declared MIME + magic-byte validation (`%PDF-`, PNG, JPEG, UTF-8 text/CSV), executable/HTML/SVG/archive/XML rejection, 20-page PDF cap, encrypted PDF detection, 8000×8000 / 40M-pixel Pillow cap, UUID private storage outside `frontend/public`, path-traversal guards, `X-Content-Type-Options: nosniff` + `Cache-Control: no-store, private`, and PII/secret redaction (`redact_sensitive_text`) before any consented cloud AI call. |

---

## Technical Debt (`DEBT-01` – `DEBT-03`)

| ID | Status | Files | Summary |
| :--- | :--- | :--- | :--- |
| **DEBT-01** | Partially addressed / preserved | `frontend/src/App.css`, `frontend/src/assets/*`, `frontend/public/icons.svg`, `backend/app/services/{audit,recommendation,simulator}_engine.py` | Legacy Python re-export wrappers are intentionally preserved for backward compatibility with existing tests/imports; unused starter assets remain low-priority cleanup items. |
| **DEBT-02** | **IMPLEMENTED BUT UNTESTED** (partial refactor; browser QA pending) | `frontend/src/components/AuditWizard.tsx` | Kept legacy Quick Setup, 4 Gujarat presets, and Advanced Stage Editor inside `AuditWizard.tsx`, while new ledger, document review, and TallyPrime import workflows live in dedicated modular components (`RecordsLedger.tsx`, `DocumentReview.tsx`, `TallyImportView.tsx`). Further splitting of `AuditWizard.tsx` remains optional maintenance. |
| **DEBT-03** | **VERIFIED** (`pytest` + static audit) | `backend/app/services/chat_engine.py`, `frontend/src/services/api.ts` | Removed hardcoded demonstration figures (`INR 11.2 Lakhs`, `~77 tonnes/year`, `202.6 tCO2e/month`) from chat replies and API fallbacks. |

---

## Legacy Test (`TEST-01`)

| ID | Status | Files | Summary |
| :--- | :--- | :--- | :--- |
| **TEST-01** | **VERIFIED (`36 passed, 2 warnings`)** | `backend/tests/test_bill_extractor.py`, `test_chat.py`, `test_quick_estimator.py`, `test_platform_v2.py`, `test_final_integration.py` | Updated the 6 outdated EcoSpot assertions for the honest non-fabricating extractor contract (`confidence_score is None`, `suggested_stages == []`), variable-rate savings (`79500.0` default + explicit override), real top hotspot ranking, `manual_mode` engine, and generalized facility default. Added `test_platform_v2.py` and `test_final_integration.py` (2026-12-29), covering fresh-DB Alembic `0001_initial_schema`, Section 6 independent math fixtures (`1.37 tCO₂e`, `₹9600`/`₹8`/`₹10` payback), Sections 2A–2F regressions, and `test_playwright_qa_backend_regressions` (`BUG-QA-3/4/6`, 5-yr IRR `41.04%` / 10-yr IRR `49.08%`). Replaced deprecated `HTTP_422_UNPROCESSABLE_ENTITY` with `HTTP_422_UNPROCESSABLE_CONTENT`; 2 non-blocking warnings remain (`starlette.testclient` httpx2, `alembic` `path_separator`). |

---

## Playwright Chromium E2E QA Fixes (`BUG-QA-1` – `BUG-QA-6`, 2026-12-29)

Initial Playwright run (isolated temp `qa.db`, Pearl Light, Obsidian Dark, EN, HI, Mobile `390×844`) passed core math (`1.37 tCO₂e`, `₹9,600`/`₹8` → `₹4,800` & `24.0 mo`, `₹10` → `₹6,240` & `18.5 mo`), Factor Registry citations, Tally rupee-only warning, conflict quantity resolution + sibling exclusion, report lifecycle/allowlist, and mobile layout (`382<=390`, `overflow:false`), and caught 6 bugs:

| ID | Status | Files | Fix Summary |
| :--- | :--- | :--- | :--- |
| **BUG-QA-1** | Fixed (`tsc`/`oxlint` **VERIFIED**; Playwright re-test pending) | `frontend/src/components/OnboardingWizard.tsx` | Coalesced nullable `primaryFacility.*`/`org.*` strings (`?? ''` / `'INDIA_NATIONAL'`) to eliminate controlled-input `null` errors and `facilityCode.trim()` `TypeError` misreported as backend unreachable; fixed empty-code trailing dots and `1 facility` pluralization. |
| **BUG-QA-2** | Fixed (`tsc`/`oxlint` **VERIFIED**; Playwright re-test pending) | `frontend/src/components/MetricCards.tsx`, `TrendsForecastView.tsx` | Fixed 1,000× unit display mismatch: multiplied `ledgerCalc.intensity_per_unit * 1000` for `kg CO₂e / unit` in `MetricCards` (`1.370 kg CO₂e / kg`) and added explicit `tCO₂e / ${unit}` + singular/plural `month`/`months` in `TrendsForecastView`. `ComplianceReport` allowlist values unchanged (`0.0014 tCO₂e / kg`). |
| **BUG-QA-3** | **VERIFIED** (backend `pytest`) · UI re-test pending | `backend/app/services/factor_registry.py`, `frontend/src/components/WorkspaceSettings.tsx` | Backend accepts and normalizes ratio strings (`kg CO2e / kWh` → `kWh`, `kg CO₂e/L` → `L`) without altering values, rejecting invalid/mismatched ratios with `400`. UI defaults/placeholders switched to bare unit (`kWh` / `"unit":"kg"`) with helper text and Facility `State`/`Grid` fallbacks. |
| **BUG-QA-4** | **VERIFIED** (backend `pytest`) · UI re-test pending | `backend/app/services/circular_recommender.py`, `backend/app/routers/planning.py`, `frontend/src/components/RecommendationCards.tsx` | Stripped raw UUID from EN/HI upgrade explanations; verified `irr_status == 'ok'` with numeric `irr_pct` (5-yr `41.04%`, 10-yr `49.08%`); UI renders formatted percentage when `irr_status` is `'ok'`/`'computed'`; replaced deprecated `HTTP_422_UNPROCESSABLE_ENTITY`. |
| **BUG-QA-5** | Fixed (`tsc`/`oxlint` **VERIFIED**; Playwright re-test pending) | `frontend/src/services/api.ts`, `frontend/src/components/DocumentReview.tsx`, `backend/app/services/bill_extractor.py` | `parseErrorResponse` formats FastAPI/Pydantic 422 array `detail` into readable `field: reason; ...` messages. Phase 1 (`#68`, `#79`) also resolved the merged-field Consumer-No-before-Bill-No clobber by splitting `fields.invoice_number` and `fields.account_number` (backward-compat `invoice_or_account_number` prefers `invoice_number`). |
| **BUG-QA-6** | **VERIFIED** (backend `pytest` for extractor) · UI re-test pending | `backend/app/services/bill_extractor.py`, `frontend/src/components/{RecordsLedger,HotspotAnalyzer,ComplianceReport}.tsx`, `src/locales/{en,hi}.json` | Issuer regex strips `Utility:`/`DISCOM:`/`Provider:` labels (`'State Power Distribution Ltd'`, `invoice_or_account_number == 'EB-2026-1001'`, `2000.0 kWh`). Inline Approve button changed to verb (`Approve` / `स्वीकृत करें`), duplicate identical status badges suppressed, dialog subtitles/helper text & Pareto pluralization fixed, `Report:` localized, and human-readable labels added alongside allowlist keys. |

---

## 2026-12-29 Integration Repair & Alignment Notes (Verified via `pytest` / `tsc` / `oxlint`)

1. **Buyer relationships, invites & revocation (2A)**: `PATCH /api/orgs/buyer-relationships/{id}` accepts `approved` / `rejected` / `revoked` (`rejected` persists as `revoked` cleanly without a destructive DB migration, audited as `buyer_relationship.rejected`); `POST /api/orgs/invitations` accepts `buyer_relationship_id` (409 on revoked); `AuthScreen`/`App.tsx` preserve `?invite=` in React state across login/signup; `BuyerWorkspace` opens the clicked report (`initialReportId`) and filters `/api/reports/buyer/rollup` by `period`/`period_label`; expired/revoked grants and revoked memberships block all buyer routes & chat.
2. **Conflict resolution & bidirectional fuel linking (2B)**: `POST /api/ledger/records/{id}/resolve` applies `preferred_quantity`/`preferred_unit` (`resolve_conflict_with_quantity`, explicit `0` preserved), resolves sibling(s), writes `ActivityRevision` on both, and supports `fuel_purchase` ↔ `fuel_consumption` linking (same org/facility/period, 400 on invalid kind pair); operator Approve controls hidden in UI and enforced 403 server-side.
3. **CSV `csv_stage` & Tally import safety (2C)**: `commit_csv_import` preserves electricity, fuel, material, and waste rows without dropping data; preview and commit validate finite non-negative quantities & convertible units and recompute duplicates/conflicts server-side; CSV exports include `period`/`fuel_or_material_type`/`treatment_method`/`notes` for round-trip re-import; Tally XML/CSV keep rupee amounts separate (`needs_physical_quantity`).
4. **Factor registry & non-shadowing (2D)**: Owner Create Factor form added in `WorkspaceSettings.tsx` (JSON import collapsible); `POST /api/factors/import` returns both `created_count` and `imported_count`; draft/retired factors cannot shadow approved factors; non-demo orgs block illustrative/unverified factors; 13 optional `VERIFIED_PUBLISHED_REFERENCE_FACTORS` listed as `reference_unverified`.
5. **Investment math & simulator (2E)**: `App.tsx` sums all eligible electricity inclusions and annualizes by actual period days/months; `api.ts:optimizeUpgrades` always divides `discount_rate_pct / 100` (fixes `0.5%` → `50%`, `1%` → `100%`), maps `blended_payback_months`, surfaces `ineligible_reasons`; non-demo orgs require explicit/configured tariff (HTTP 422; zero `|| 8` fallback); saved scenarios restore all parameters.
6. **Report invalidation across all 3 states (2F)**: Edits/creates/deletes/CSV imports/document confirms invalidate `ready_for_approval`, `approved`, AND `shared` reports → `review_required` with `invalidated_reason` displayed in `ComplianceReport.tsx`; `chat.py` re-runs `filter_buyer_allowlist(...)` on stored buyer payloads.
7. **Live DB backup & `.env` preservation**: Pre-`0002` backup saved to `backend/.data/backups/carbonkhata_phase1_pre_0002.db` (`618496` bytes; prior `carbonkhata_backup_20261229.db` also retained); live `backend/.data/carbonkhata.db` upgraded cleanly to `0002_phase1_evidence_planning (head)` (`659456` bytes, 27 tables, all prior row counts preserved). Existing `backend/.env` keys preserved untouched; `backend/.env.example` keeps all API keys empty.
8. **Devanagari PDF font limitation**: Standard Helvetica PDF fonts in `pdfGenerator.ts` lack Devanagari glyph coverage; Hindi report PDFs should use browser Print-to-PDF (`@media print` light stylesheet) unless an embedded Unicode Devanagari font is added.
