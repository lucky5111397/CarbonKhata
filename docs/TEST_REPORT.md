# CarbonKhata — Phase 1 Verification & Test Report

> **Report Status**: **Updated with final `p1-qa` acceptance & full regression results (`#86`, `#89`, `#90`, `#91`, `#92`).**
>
> **Backend & Static Checks**: **GREEN** — `pytest tests -q --tb=short` **`42 passed, 8 warnings in 35.04s`** (exit `0`), isolated `alembic` `0002_phase1_evidence_planning (head)`, `oxlint` `0` errors / `55` warnings, `tsc` app/node exit `0`, EN/HI `710/710`.
>
> **Phase 1 live browser E2E visual QA**: **`PARTIAL / PENDING INTERACTIVE RE-TEST`** (details in Section 4).

All Phase 1 backend checks below executed offline with `load_dotenv` disabled / AI keys stubbed to `" "`, zero live AI calls, and disposable temporary SQLite databases (live DB untouched except the verified `0002_phase1_evidence_planning` upgrade recorded in `#67` and verified read-only in `#86`/`#91`).

---

## 1. Phase 1 Verified Module Checks (2026-12-29)

| Owner / Board Ref | Scope | Commands / Method | Result | Not Run in That Step |
| :--- | :--- | :--- | :--- | :--- |
| **`schema-ops` (`#67`)** | Migration `0002_phase1_evidence_planning`, ORM models, shared Pydantic schemas, live DB backup & upgrade | SQLite `Connection.backup()` (`carbonkhata_phase1_pre_0002.db`, `618496` bytes, WAL folded); 4 disposable proofs (fresh `upgrade head`, populated copy `upgrade head`, `downgrade 0001_initial_schema`, re-`upgrade head`); `alembic check`; `compileall -q backend\app backend\alembic\versions\0002_phase1_evidence_planning.py`; Postgres offline `--sql` (`DATABASE_MODE=postgres`, upgrade & downgrade); live DB `alembic upgrade head` | **PASS** — fresh DB 27 tables (`integrity ok`, `fk []`); populated backup preserved all rows & FKs (SQLite FK-safe `autocommit_block()` added to prevent `ON DELETE SET NULL` cascade); `null` vs `0` `upfront_cost_inr` distinct; widened `ck_scenarios_scenario_objective` verified; `anomaly_reviews` UNIQUE `(org_id, alert_key)` & severity CHECK enforced; `alembic check`: `No new upgrade operations detected.`; Postgres `--sql`: RC `0`, zero `PRAGMA`; live DB at `0002_phase1_evidence_planning (head)`, `659456` bytes, all 26 prior table row counts preserved + `anomaly_reviews: 0` | Live PostgreSQL server execution |
| **`be-ledger-voice` (`#68`)** | Bill number split (`invoice_number` vs `account_number`), `intensity_kg_per_unit_exact` precision contract, period/facility Phase 1 fields, entry lineage, local voice parser (`POST /api/ledger/voice/parse`) | `compileall -q backend\app`; inline `voice_parser` + `bill_extractor` tests; isolated `TestClient` script (`BypassSandbox: true` for Windows loopback) | **PASS** — `S2` Consumer-No-before-Bill-No fixed (`EB-2026-1001` preserved); Hindi/Hinglish sentence `"Aaj factory mein 50 litre diesel use hua aur 800 unit bijli consume hui"` → 2 drafts (`diesel 50 L`, `electricity 800 kWh`); Devanagari `१,२०,०००`, lakh/crore, `kal` ambiguity, rupee-only, unsupported units, explicit `0`; `audio` rejected `422`, buyer `403`, zero DB writes on parse; org fields `0` vs `None`, `-10` → `422`; bill confirm manual override & blank clear `"" -> None`, `1.5 MWh -> 1500 kWh`; `ALL_CHECKS_PASSED ['csv_stage', 'document_extraction', 'tally_xml', 'voice_local']` (exit `0`) | Full `pytest` suite |
| **`be-evidence-quality` (`#71`)** | `data_quality_service.py` + `routers/evidence.py` (5 `/api/evidence/*` endpoints, 0–100 score, 8 anomaly checks, `anomaly_reviews`) | `compileall -q backend\app`; OpenAPI route inspection; pure-Python `data_quality_service` assertions; direct FastAPI handler tests on in-memory SQLite | **PASS** — all 5 `/api/evidence/*` routes registered; unconfigured/empty/zero-active guards return `score: null` / `insufficient_information`; monotonicity `100.0 > 62.5 > 50.0`; explicit `0` qty valid; MAD/IQR/zero-spread/repeated/gap/cross-source/conflict/missing-qty/prod/emissions/intensity + EN/HI text + review merge verified; buyer `403`, operator `403` on expectations, `require_csrf` attached on POST/PUT, blank reason `422`, unknown alert `404`, stale version `409`, `AuditEvent` & `AnomalyReview` persistence, drilldown `ActivityRevision` + DB `verification_state` enrichment | HTTP `TestClient` loopback test (hung inside Windows sandbox; replaced by direct handler + SQLite checks), full `pytest` suite |
| **`be-trends-opt` (`#72`)** | `forecast_service.py` (`compare_two_periods`, `/compare`), `optimizer_service.py` (B&B + verifier + 9 checklists), `circular_recommender.py`, `routers/planning.py` | `compileall -q backend\app`; pure math/contract suite `verify_phase1_de.py`; HTTP `TestClient` smoke `smoke_planning_http.py` (`BypassSandbox: true`, temp SQLite DB) | **PASS** — AT#2 exact match (`-30t`, `-30%`, `-50%`, `10->14 kg/unit`, `+40%`, `expected=50t`, `adjusted_saving=-20t`, `falling_total_worsening_efficiency=True`, bridge `-50+20+0+0=-30` exact); line-level factor bridge, incompatible fuels, comparability, unit mismatch/zero-denom; `₹9,600 / 60 kWh / ₹8 / ₹960 / 0.5%` (5-yr IRR `41.04%`, payback `24.0 mo`, return `50%`), `₹10 / 1%` (`18.5 mo`); unknown-vs-`0` capex; non-elec independence; missing-carbon financial visibility; ToD `= 0` carbon; greedy-loses-to-exact (`[B, C]=80` beats `[A]=54`); all 6 objectives; out-of-order `depends_on`; `infeasible`, `missing_data`, `heuristic_fallback` (`max_nodes=5`); `verifier_passed=True`; HTTP smoke verified `null`/`0` PATCH, `GET /api/planning/checklists` (9 items), Scenario save/restore, `/compare` AT#2, buyer `403` | Full `pytest` suite |
| **`factor-audit` (`#73`)** | Official emission factors audit (`25` adoptable + `15` guidance + `31` legacy presets), `CALC-06` fixes, `POST /api/factors/adopt-reference` | `compileall -q backend\app`; pure registry assertions; isolated `TestClient` against Alembic `0002` temp SQLite DB (`BypassSandbox: true`) | **PASS** — `COMPILE_AND_REGISTRY_OK 25 31 15` (exit `0`); `ALL_FACTOR_API_CHECKS_PASSED all= 56 verified_primary= 20 guidance= 15` (exit `0`); verified filter, audit-guidance, `Demo v1` adoption `400`, wood pellets adopt (`biogenic_co2_memo_per_unit=1.67718`, `foreign_proxy_uk`), dup `409`, CEA adopt (`india_primary_national`), import parity + `supplier_epd`, approve transition, invalid `conversion_factor=0` rejection | Full `pytest` suite |
| **`p1-fe-core` (`#79`)** | `platform.ts`, `api.ts`, EN/HI locales, `App.tsx`, `BottomNav.tsx`, `MetricCards.tsx`, `DocumentReview.tsx`, `AuthScreen.tsx`, `VoiceEntryDialog.tsx`, `RecordsLedger.tsx`, `WorkspaceSettings.tsx` | EN/HI key parity script; `tsc -p tsconfig.app.json --noEmit`; `tsc -p tsconfig.node.json --noEmit`; `npm.cmd run lint` (`oxlint`) | **PASS** — EN/HI parity **`710 / 710`** (`missing_in_hi: []`, `missing_in_en: []`); `tsc` app exit `0`; `tsc` node exit `0`; `oxlint` exit `0` (`0 errors, 56 warnings` prior to final `p1-qa` run of `55 warnings, 0 errors`) | `npm run build` (prohibited in Phase 1 brief), interactive Playwright browser E2E |
| **`p1-fe-analytics` (`#80`)** | `DataEvidenceView.tsx`, `TrendsForecastView.tsx`, `RecommendationCards.tsx`, `WhatIfSimulator.tsx` | `tsc -p tsconfig.app.json --noEmit`; `tsc -p tsconfig.node.json --noEmit`; `oxlint` on the 4 owned files | **PASS** — `tsc` app exit `0`; `tsc` node exit `0`; `oxlint` on 4 owned files exit `0` (`0 errors, 13 warnings`, all `react(set-state-in-effect)`, `0 exhaustive-deps` warnings) | `npm run build` (prohibited in Phase 1 brief), interactive Playwright browser & `390×844` overflow checks |

---

## 2. Final `p1-qa` Full Acceptance & Regression Run (2026-12-30, `#86`/`#89`/`#90`/`#91`)

All DB and storage paths verified under `%TEMP%\ck_p1_qa_*` (`%TEMP%\ck_p1_qa_b0dd3a4ba09c455f988a56f2a99da704` for final run), `APP_ENV=test`, `COOKIE_SECURE=false`, `AMD_TOKENLAB_API_KEY=" "`, `GEMINI_API_KEY=" "`, and `dotenv.load_dotenv` / `app.config.load_dotenv` monkeypatched out before importing `app.main`.

| Check | Command / Scope | Result |
| :--- | :--- | :--- |
| **Isolated Alembic** (sandboxed) | `alembic upgrade head` (`0001 -> 0002`), `alembic current`, `alembic heads` | **PASS** — `RC_UPGRADE=0`, `RC_CURRENT=0`, `RC_HEADS=0`; `0002_phase1_evidence_planning (head)` |
| **Full Backend `pytest`** (`BypassSandbox: true` for Windows `TestClient` loopback) | `pytest tests -q --tb=short` (includes new `backend/tests/test_phase1_acceptance.py` covering AT#1, AT#2, AT#3 + $2^n$ exhaustive solver cross-check, AT#4, Task C, Task B, plus array-form `avoided_fuel_json`/`avoided_material_json` and `verification_state == "verified_primary"` snapshot check) | **PASS** — **`42 passed, 8 warnings in 35.04s`** (`RC_PYTEST=0`, exit `0`). Warnings: 1 `StarletteDeprecationWarning` (`httpx` vs `httpx2` in `TestClient`) + 7 Alembic `DeprecationWarning`s (`path_separator` missing in `alembic.ini`). |
| **Frontend Lint** (sandboxed) | `npm.cmd run lint` (`oxlint`) | **PASS** — `RC_LINT=0` (**`0` errors, `55` warnings**; `set-state-in-effect`, `only-export-components`, `preserve-manual-memoization`) |
| **Frontend Type Checks** (sandboxed) | `tsc.cmd -p tsconfig.app.json --noEmit`; `tsc.cmd -p tsconfig.node.json --noEmit` | **PASS** — `RC_TSC_APP=0`, `RC_TSC_NODE=0` |
| **Read-Only Live DB Verification** (`?mode=ro`) | `backend/.data/carbonkhata.db` | **PASS** — size `659456` bytes, `integrity_check: [('ok',)]`, `foreign_key_check: []`, `alembic_version: [('0002_phase1_evidence_planning',)]`, `table_count: 27`, exact row counts matching `#67` (`activity_records: 12`, `alembic_version: 1`, `audit_events: 5`, `calculation_snapshots: 5`, `facilities: 3`, `factor_versions: 9`, `memberships: 3`, `organisations: 3`, `reporting_periods: 3`, `sessions: 3`, `upgrade_options: 9`, `users: 3`; all other 15 tables `0`). |

### 2.1 Real Bugs Caught & Fixed During Phase 1 QA

| Ref | Owner | File(s) | Root Cause & Fix | Verified |
| :--- | :--- | :--- | :--- | :--- |
| **`#89`** | `@schema-ops` | `backend/app/models/schemas.py` (lines 937–938, 973–974), `backend/app/db/models.py` (lines 958–965) | UI placeholder (`RecommendationCards.tsx:2318`) and `optimizer_service.py:_as_item_list` accepted lists, but `UpgradeOptionCreateRequest`/`UpgradeOptionUpdateRequest` validated `avoided_fuel_json`/`avoided_material_json` strictly as `Optional[Dict[str, Any]]`, causing HTTP `422` on array payloads. Widened both to `Optional[Union[Dict[str, Any], List[Dict[str, Any]]]]` (no migration needed). | `model_validate`, `compileall`, AT#3 array-form round-trip in `pytest` (`verifier_passed=True`, `total_annual_net_savings_inr == 12000.0`) |
| **`#90`** | `@be-ledger-voice` | `backend/app/routers/ledger.py` (`_load_org_factors`, lines 281–319) | `_load_org_factors` did not forward the 7 `0002` `FactorVersion` provenance columns into `FactorEntry(...)`, causing frozen `CalculationSnapshot.breakdown_json` entries to default `verification_state` to `"unverified"`. Forwarded `page_or_table`, `original_unit`, `conversion_factor`, `conversion_note`, `methodology`, `verification_state`, and `biogenic_co2_memo_per_unit`. | `compileall`, in-memory SQLite check, AT#1 snapshot assertion (`verification_state == "verified_primary"`, `!= "unverified"`) |
| **`#91`** | `@p1-qa` | `backend/tests/test_final_integration.py` (lines 425–432) | Stale assertion hardcoded `0001_initial_schema` and 26 tables in `test_alembic_upgrade_head_fresh_sqlite_db`. Added `"anomaly_reviews"` (26 app tables + `alembic_version` = 27) and updated head check to `"0002_phase1_evidence_planning"`. | Full `pytest` (`42 passed, 8 warnings`) |

---

## 3. Prior Pre-Phase-1 Baseline (2026-12-29, Before Migration `0002`)

Retained for historical comparison only (superseded by Phase 1 migration `0002` and Section 2 above):

- Schema `0001_initial_schema` (26 tables): `IMPORT_OK 17`, `pytest tests/ -v` → `36 passed, 2 warnings in 16.00s` (2 non-blocking warnings: `starlette.testclient` httpx2, `alembic` `path_separator`).
- Frontend pre-Phase-1: `oxlint` `0 errors, 50 warnings`, `tsc` app/node exit `0`, EN/HI parity `483 / 483`, PowerShell AST checks on `setup.ps1`/`start.ps1` (`0` errors).
- Read-only `npm audit`: `4 moderate severity vulnerabilities` (`glob`/`minimatch` via `vite-plugin-pwa >=1.2.0` → `workbox-build >=7.4.0`; deferred to avoid breaking downgrade to `vite-plugin-pwa@1.1.0`).
- Prior 2026-12-25/26 production build: `tsc -b && vite build` + `vite-plugin-pwa` passed (`46` precached entries). Not re-run in Phase 1.

---

## 4. Remaining / Pending Verification

| Check | Status | Notes |
| :--- | :--- | :--- |
| **Phase 1 live browser E2E visual QA** | **`PARTIAL / PENDING INTERACTIVE RE-TEST`** | Initial isolated browser (`8011`/`5174`) API journey verified empty workspace, `adopt-reference`, `voice/parse`, `null` capex, `optimal` + `verifier_passed`, `insufficient_information` score guard, and conflict protection. Full interactive UI click-through + `390×844` mobile screenshots for Phase 1 views (incl. `BUG-QA-1..6` UI re-verification, Evidence, Voice dialog, Comparison panel, Optimizer/Checklists, Factor adopt, Buyer/Operator RBAC) were not completed after a server restart removed the Playwright MCP tool. |
| Production `npm run build` (`vite build` + Workbox PWA precache) | **NOT RUN** | Intentionally prohibited during Phase 1 (prior 2026-12-25/26 build passed with `46` precached entries). |
| Live PostgreSQL migration (`alembic upgrade head`) | **PENDING EXTERNAL CONFIGURATION** | Only offline `--sql` emitted & verified (`RC 0`, zero `PRAGMA`). |
| Live AMD Token Lab / Google Gemini API probes | **PENDING EXTERNAL CONFIGURATION** | Keys untouched in `backend/.env`; zero live AI calls made. |

---

## 5. Environment & Preservation Notes

- Live database backup pre-`0002`: `backend/.data/backups/carbonkhata_phase1_pre_0002.db` (`618496` bytes; prior backup `carbonkhata_backup_20261229.db` also present).
- Live database post-`0002`: `backend/.data/carbonkhata.db` (`659456` bytes, revision `0002_phase1_evidence_planning (head)`, 27 tables, integrity `ok`, FK check `[]`).
- Secrets & configs: `backend/.env`, `frontend/.env`, `backend/.env.example`, `.session_secret`, `private_uploads`, `LICENSE`, `THIRD_PARTY_NOTICES.md`, `docs/UPSTREAM_README.md`, `docs/CODEBASE_AUDIT.md`, and Git history were **not** modified.


---

## 6. Phase 2 Verification & E2E Report (2026-12-30)

- **Schema migration `0003_phase2_targets_financing_passport`**: 4/4 disposable proofs passed (fresh `33` tables, populated copy preserving 4 legacy `implementation_items`, `downgrade 0002`, re-`upgrade head`, `alembic check` clean, Postgres offline `--sql` clean). Backup: `backend/.data/backups/carbonkhata_phase2_pre_0003.db` (`745,472` bytes). Live DB upgraded cleanly (`integrity=ok`, `fk=[]`, `33` tables, all prior row counts unchanged).
- **Backend `pytest`**: `pytest tests -q --tb=short` (isolated temp SQLite `0001→0002→0003`, `load_dotenv` disabled, AI keys `" "`) → **`52 passed, 1 warning in 42.37s`** (`PYTEST_EXIT=0`; 7 Alembic warnings eliminated via `path_separator = os`; 1 remaining `StarletteDeprecationWarning` for `httpx` vs `httpx2`). Includes `backend/tests/test_phase2_acceptance.py` covering `₹12,000 / 0% / 12 mo → ₹1,000 EMI / ₹12,000 repaid / ₹0 interest`, dynamic scheme expiry, `100 t / 20%` buyer target gap & counterproposal privacy strip + `linked-suppliers`, legacy implementation mapping + `overlap_group` dedup (`1150 → 650`) + immutable forecast freeze (`409`), all 3 Hinglish Carbon CFO queries & buyer privacy, ISO/IEC 18004 QR round-trip + Passport verify/revoke/SHA-256 access log/20-field allowlist, and Hinglish voice draft-only parsing.
- **Frontend Static Checks**: `npm.cmd run lint` (`oxlint`) → `0 errors, 67 warnings` (`LINT_EXIT=0`); `tsc -p tsconfig.app.json --noEmit` → exit `0`; `tsc -p tsconfig.node.json --noEmit` → exit `0`; EN/HI locale parity → **`1,096 / 1,096`** (`diff: 0`).
- **Read-only `npm audit`**: `4 moderate` advisories unchanged (`glob`/`minimatch` via `vite-plugin-pwa@1.3.0 → workbox-build`; zero high/critical; forced downgrade deferred).
- **Phase 2 Headless Chromium E2E (`127.0.0.1:8011` / `5174`, `chromium-1259`)**:
  - Caught & fixed 3 real runtime bugs:
    1. CORS preflight block on `GET /api/reports/passport/verify/:ref` (added `Cache-Control` to `main.py` `allow_headers` and removed unnecessary client `Cache-Control` request header in `api.ts`).
    2. React object-child crash rendering `inclusions_summary`/`exclusions_summary` (`PassportVerifyView.tsx`, `ComplianceReport.tsx`, `BuyerWorkspace.tsx`) and `[object Object]` display on `factor_versions` + `Sscope1` label in `PassportVerifyView.tsx` (re-checked cleanly via `tsc`).
    3. Wrong label `common.collapse` (`"Collapse sidebar"`) reused on operational checklists toggle in `RecommendationCards.tsx` (replaced with `Hide checklists` / `Show checklists`).
  - Final re-run result: **`15/16` checks passed, `pageErrors=0`, zero CORS errors, `Mobile 390×844 overflow=0px`**, offline Carbon CFO deterministic response verified visually, Hindi desktop & mobile verified visually, `1.37 tCO₂e` / `1.370 kg/kg` dup-excluded & `100 t → 70 t` worsening intensity verified, `ADEETIE`/`GIFT`/`SPICE`/`ZED` registry verified, `Impact Tracker` frozen forecast verified, `Buyer Target` panel verified, `Active & Valid` buyer Passport verified, stranger `403` blocked & zero targets leaked. *(The 1 `FAIL` in the script was same-URL `page.goto('#/passport/...')` not triggering a reload/refresh in Playwright without clicking Refresh; API revocation returned non-leaking `state="revoked"` with no payload in `pytest`. The 2 `422` responses on `/api/planning/optimize` are the intentional non-demo guard requiring an explicit electricity tariff.)*
- **Not run / pending**: `npm run build` (prohibited in brief), live PostgreSQL migration, live AMD Token Lab / Gemini probes, physical mic capture, cross-device phone QR scan (localhost limit).
