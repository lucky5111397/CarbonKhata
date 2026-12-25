# CarbonKhata — Implementation Status

> **Global Status**: **Implemented, untested.** No automated tests, linters, type checks, production builds, database migrations, seed scripts, live AI provider probes, or browser QA checks were executed during this implementation cycle. Do not treat any item below as production-ready or submission-ready until verification passes.

---

## Status Vocabulary

- **Implemented, untested** — Source code is written in the repository, pending execution/test/build/QA verification.
- **Configuration required** — Code supports the capability, but external secrets, database URLs, persistent storage, or manual commands must be supplied by the operator.
- **Partially implemented** — Core flow is implemented with documented gaps or follow-up alignment items noted below.
- **Blocked** — Cannot proceed until an external action, verification step, or test expectation is resolved.

---

## Section 1–12 Checklist

| Section | Area | Status | Key Paths | Notes / Remaining Work |
| :--- | :--- | :--- | :--- | :--- |
| **1** | **Upstream Foundation &amp; Rebrand** | Implemented, untested | `LICENSE`, `THIRD_PARTY_NOTICES.md`, `docs/UPSTREAM_README.md`, `docs/CODEBASE_AUDIT.md`, `docs/brand/` | MIT EcoSpot attribution, historical audit, and CarbonKhata brand assets preserved. |
| **2** | **Data &amp; Access Foundation** | Implemented, untested | `backend/app/config.py`, `backend/app/db/{base,session,models}.py`, `backend/alembic/versions/0001_initial_schema.py`, `backend/app/security/{auth,audit}.py`, `backend/scripts/{init_db,create_owner}.py` | 25 SQLAlchemy 2 tables + Alembic migration (`render_as_batch=True` for SQLite), Argon2id, HttpOnly `ck_session` + `ck_csrf`, RBAC (`owner`/`operator`/`buyer_reviewer`), optimistic `version` checks, copyable single-use invitations, secret-free audit logs. Manual `init_db.py` &amp; `create_owner.py` not yet run. (`backend/.data/` verified in `.gitignore` during static audit.) |
| **3** | **AI Provider Abstraction (AMD + Gemini)** | Configuration required | `backend/app/services/ai_provider.py`, `backend/app/routers/chat.py`, `backend/scripts/diagnose_ai.py`, `backend/.env.example` | Code implemented for AMD Token Lab (`Qwen3.8-27B`) primary + Gemini (`gemini-3.5-flash-lite`) optional fallback, cooldown circuit breaker, redaction, zero-call `/status`, and manual `diagnose_ai.py`. `AMD_TOKENLAB_API_KEY=` and `GEMINI_API_KEY=` remain empty; Ollama and `GOOGLE_API_KEY` removed. Live calls not performed. |
| **4** | **Activity Ledger &amp; CSV Handling** | Implemented, untested | `backend/app/services/ledger_service.py`, `backend/app/routers/ledger.py`, `frontend/src/components/RecordsLedger.tsx`, `frontend/src/services/csvParser.ts` | Duplicate/conflict detection (including sibling re-checks on editing excluded/duplicate copies), fuel purchase-to-consumption linking, Indian number parsing, RFC-4180 CSV parser, formula-safe exports, approval invalidation checks. Static alignment adapters implemented in `api.ts`; `downloadCsvFile` arg order and `review_status` values fixed in `RecordsLedger.tsx`. |
| **5** | **Document Extraction &amp; Review** | Implemented, untested | `backend/app/services/document_storage.py`, `backend/app/services/bill_extractor.py`, `backend/app/routers/documents.py`, `frontend/src/components/DocumentReview.tsx` | 15 MiB / magic-byte / encrypted / 20-page / 40M-px caps, private UUID storage, bounded `pypdfium2` rendering, consent radio before cloud extraction, honest `extraction_source` tags, zero fabricated defaults, `AbortController` stale-response guard. Conflict marking on confirmed doc lines and `api.ts` confirmation adapter implemented (still untested). |
| **6** | **Calculations, Factor Registry &amp; Known Defects** | Implemented, untested | `backend/app/services/factor_registry.py`, `backend/app/services/emission_engine.py`, `backend/app/services/tariff_service.py`, `backend/app/services/quick_estimator.py`, `backend/app/routers/factors.py` | `Decimal`-only math, separated `Demo v1` vs `Reference Preset v1`, unit normalization, fixes for `CALC-01..06` and `BUG-01..08` in code. `Reference Preset v1` keeps `source_url=None` and notes upstream `natural_gas`/`biomass` discrepancy pending primary-source verification. |
| **7** | **Investment Planning &amp; Scenario Simulation** | Implemented, untested | `backend/app/services/circular_recommender.py`, `backend/app/services/scenario_simulator.py`, `backend/app/routers/planning.py`, `frontend/src/components/{RecommendationCards,WhatIfSimulator}.tsx` | Payback, simple return, NPV, guarded IRR, heuristic budget portfolio (labeled non-optimal), EN/HI explanations, baseline-kWh cap, tariff/budget sensitivity, named saved scenarios, implementation follow-up readings. |
| **8** | **Buyer Report Allowlist &amp; Lifecycle** | Implemented, untested | `backend/app/services/report_service.py`, `backend/app/routers/reports.py`, `frontend/src/components/{ComplianceReport,BuyerWorkspace}.tsx`, `frontend/src/services/pdfGenerator.ts` | 20-field server-side buyer allowlist, `draft → review_required → ready_for_approval → approved → shared` (+ `withdrawn`/`superseded`), separate Approve &amp; Share actions, immutable revisions, multi-facility rollup, Q&amp;A clarifications, lazy jsPDF exports. Full Devanagari PDF uses browser Print-to-PDF. |
| **9** | **Forecasting, TallyPrime &amp; Lineage** | Implemented, untested | `backend/app/services/forecast_service.py`, `backend/app/services/tally_importer.py`, `frontend/src/components/{TrendsForecastView,TallyImportView}.tsx`, `backend/app/routers/ledger.py` | Monthly history + consumption-vs-factor bridge, rolling baseline forecast (`Insufficient history` below threshold), `defusedxml` TallyPrime XML + configurable CSV presets, separated `amount_inr` vs physical qty (`needs_physical_quantity`), optional loopback-only `TallyConnectorConfig` (never auto-probed). |
| **10** | **Design System, i18n &amp; PWA Safety** | Implemented, untested | `frontend/components.json`, `frontend/tailwind.config.js`, `frontend/src/index.css`, `frontend/src/lib/{theme,i18n,utils}.tsx`, `frontend/src/locales/{en,hi}.json`, `frontend/src/components/ui/*`, `frontend/vite.config.ts`, `frontend/src/{App,main}.tsx` | Pearl Light / Obsidian Dark shadcn/ui primitives, EN/HI localization (`ck_theme` / `ck_lang` only in `localStorage`), Workbox `NetworkOnly` for `/api/*` and private routes, `AuditWizard` preserves Gujarat presets in memory. |
| **11** | **Kanpur Metal Works Sample Sandbox** | Implemented, untested | `backend/app/services/demo_seed.py`, `backend/scripts/seed_demo.py`, `backend/app/routers/auth.py`, `frontend/src/components/AuthScreen.tsx` | Isolated `is_demo_sandbox=True` org (`Demo v1`: `0.70`/`2.60`/`1.80`, `E-11`/`D-11`/`S-17` + repeat `S-17`, tariff `₹8.00/kWh`, budget `₹1,00,000`, 3 demo upgrade options). Zero hardcoded calculated totals stored in DB or UI. |
| **12** | **Scripts, Env Templates, Render Blueprint &amp; Docs** | Implemented, untested | `setup.{ps1,bat}`, `start.{ps1,bat}`, `render.yaml`, `frontend/.env{.example,}`, `README.md`, `docs/{LOCAL_SETUP,ENVIRONMENT_VARIABLES,ARCHITECTURE,KNOWN_ISSUES,IMPLEMENTATION_STATUS}.md` | Space-safe Windows scripts, Ollama/`GOOGLE_API_KEY` removed, `autoDeploy: false`, PostgreSQL prod env vars in `render.yaml`, Mermaid diagrams, accurate statuses. PowerShell scripts not executed in this cycle. |

---

## Known Blockers &amp; Remaining Items

1. **Legacy test expectation (`TEST-01`) — Blocked on test update**: `backend/tests/test_bill_extractor.py` expects fabricated `confidence_score &gt;= 0.90` and `len(suggested_stages) == 4`; update the test expectation rather than fabricating extractor outputs.
2. **Static contract alignment (addressed, untested)**: Mismatches identified in static audit (#30) were updated across `frontend/src/services/api.ts`, `frontend/src/data/presetAudits.ts`, `frontend/src/components/{RecordsLedger,RecommendationCards,WhatIfSimulator,ComplianceReport}.tsx`, `backend/app/services/demo_seed.py`, `backend/app/models/schemas.py`, and `backend/app/routers/{auth,ledger,documents}.py`. Runtime compatibility remains **untested**.
3. **Primary factor citations (`CALC-06`)**: `Reference Preset v1` entries have `source_url=None` and flag upstream `natural_gas`/`biomass` discrepancies until verified against official publications.
4. **npm moderate advisories (`SEC-01`)**: `vite-plugin-pwa` → `workbox-build` transitive advisories deferred; re-run `npm audit` during verification.
5. **Devanagari PDF font limitation**: Standard Helvetica jsPDF fonts lack Devanagari glyph coverage; use browser Print-to-PDF (`@media print` light stylesheet) for full Hindi rendering.

---

## Remaining Manual Steps Before Any Release / Demo

1. Install backend dependencies (including newly added `email-validator>=2.1.0`): `backend\venv\Scripts\python.exe -m pip install -r backend\requirements.txt` (or run `.\setup.ps1`).
2. Verify `backend\.env` and `frontend\.env` values without committing secrets (`AMD_TOKENLAB_API_KEY` and `GEMINI_API_KEY` remain empty until configured manually).
3. Run manual DB initialization: `backend\venv\Scripts\python.exe backend\scripts\init_db.py` (or `.\venv\Scripts\alembic.exe upgrade head` from `backend\`).
4. Create the first owner account with required CLI args: `backend\venv\Scripts\python.exe backend\scripts\create_owner.py --email owner@example.com --name "Owner Name" --org-name "My Works" --facility-name "Main Plant"`.
5. Optionally seed the isolated Kanpur Metal Works demo sandbox: `backend\venv\Scripts\python.exe backend\scripts\seed_demo.py --email owner@example.com` (add `--reset` to reset only that user's demo sandbox), or use **Explore Kanpur Metal Works Sample** in the UI.
6. Optionally paste `AMD_TOKENLAB_API_KEY` and/or `GEMINI_API_KEY` into `backend\.env` manually, then run `backend\venv\Scripts\python.exe backend\scripts\diagnose_ai.py`.
7. Run verification checks: `pytest tests/ -v`, `npm run lint`, `npx tsc --noEmit`, `npm run build`, and end-to-end browser QA covering supplier, demo, and `buyer_reviewer` flows.
8. For production hosting (e.g., `render.yaml`), provision PostgreSQL (`DATABASE_URL`), persistent disk for `PRIVATE_STORAGE_DIR`, strong `SESSION_SECRET`, `COOKIE_SECURE=true`, explicit `CORS_ORIGINS`, and run `alembic upgrade head` explicitly before keeping `autoDeploy` enabled.

---

## Integration Repair Pass Summary (Implemented, Untested)

- **Backend startup & DB enums**: Added `email-validator>=2.1.0` to `backend/requirements.txt`; escaped `%` in `backend/scripts/init_db.py` for Alembic `configparser`; switched SQLAlchemy enums in `backend/app/db/models.py` to `_StrValueEnum` (`__str__` returns `.value`).
- **Frontend strict TS & schema alignment**: Removed unused imports (`App.tsx`, `ComplianceReport.tsx`), wired `setFacState` in `WorkspaceSettings.tsx`, aligned `RecordKind` (`process_stage`) and `ReviewStatus` (`conflict`) in `types/platform.ts`/`csvParser.ts`/`RecordsLedger.tsx`, fixed `RecommendationCards.tsx` upgrade category (`custom` + `<Select>`) and `editingOption.version ?? 1`.
- **CSV / Document / Tally consistency**: Expanded `ledger_service.py` column aliases (`activity_name`, `fuel_or_material_type`, `original_unit`, `issue_date`, `csv_stage` aliases) and emitted both `activity_name` and `activity_type`; aligned `get_ledger_csv_template()` and `csvParser.ts:getLedgerCsvTemplate()`; updated `ledger.py` (`period_label` passed to duplicate checks, `csv_stage` handling, `affected_existing_conflict_ids`, UTF-8 decode guard, Tally error skip & `TALLY_CSV` source type) and `documents.py` (normalised qty/unit comparison, `RecordKind` validation, `issue_date` parsing, report invalidation on conflict).
- **Emissions & finalization gates**: Stopped `_load_org_factors()` from silently injecting unverified `REFERENCE_PRESET_FACTORS` into non-demo ledger calculations; added `approved_only` and `allow_illustrative_factors` guards to `calculate_ledger_emissions()` and `finalized` query param on `GET /api/ledger/calculate`.
- **Investment, simulator & trends decomposition**: Added `override_option_tariff: bool = True` on `OptimizeRequest` so simulator/planner tariff changes always recalculate savings/ROI/payback/NPV/IRR; deduplicated `GET /api/planning/forecasts` to latest snapshot per period and wired `decompose_period_snapshots(...)` into `decomposition` (normalized in `api.ts`).
- **Buyer access & draft PDF safety**: Resolved `buyer_relationship_id` (plus revoked-relationship denial) consistently across `reports.py` and `chat.py`, required approved relationship when creating grants, enforced fresh-snapshot / zero-unapproved / zero-unverified-factor gates in `transition_report`, and updated `pdfGenerator.ts` so draft buyer PDFs are clearly labeled `DRAFT - NOT APPROVED` instead of `APPROVED`.
- **Real-product empty workspace**: Kept Kanpur sample data isolated behind `is_demo_sandbox=True` / `isDemo`; removed silent `PRESET_AUDITS.textile`, `100000`, and `8` defaults for real non-demo organisations in `App.tsx`, `RecommendationCards.tsx`, and `WhatIfSimulator.tsx`.
- **CLI docs & scripts**: Updated `setup.ps1` (`email_validator` import check + exact CLI flags) and `docs/LOCAL_SETUP.md` (`create_owner.py --email --name --org-name`, `seed_demo.py --email`).
