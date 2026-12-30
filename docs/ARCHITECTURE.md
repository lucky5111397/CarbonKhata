# CarbonKhata — System Architecture

This document summarizes the architecture of CarbonKhata after Sections 1–12 and **Phase 1** (schema `0002_phase1_evidence_planning`, local voice parsing, evidence quality & anomaly review, official factor audit, two-period efficiency comparisons, exact branch-and-bound optimizer, operational checklists, and the **Phase 2 reuse contract**).

> **Status Note**: Migration `0002_phase1_evidence_planning` (26 app tables + `alembic_version` = **27 tables**), isolated `alembic` head check, full backend `pytest tests -q --tb=short` (**`42 passed, 8 warnings in 35.04s`**, exit `0`), frontend `oxlint` (`0` errors, **`55`** warnings), `tsc --noEmit` (`app` + `node`, exit `0`), and EN/HI parity (**`710`/`710`**) are verified (`#86`, `#89`, `#90`, `#91`). Phase 1 live browser E2E visual QA is **`PARTIAL / PENDING INTERACTIVE RE-TEST`** in [TEST_REPORT.md](TEST_REPORT.md). Live PostgreSQL migration, `npm run build`, and live AI provider probes remain not run/pending. See [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md).

---

## 1. Component Architecture

```mermaid
flowchart LR
    subgraph Client["Frontend — React 19 + TypeScript + Vite PWA"]
        Shell["App Shell & RBAC Routing\n(App.tsx, Navbar, BottomNav,\nPearl Light / Obsidian Dark, EN/HI)"]
        SupplierUI["Supplier Views\n(Overview, Ledger + VoiceEntryDialog,\nDocuments, Evidence, Tally Import,\nHotspots, Flow, Upgrades, Simulator,\nTrends + Compare, Reports, Settings)"]
        BuyerUI["Buyer Reviewer View\n(BuyerWorkspace:\nShared Reports, Rollup, Q&A)"]
        ChatUI["ChatAssistant Sheet/Dialog\n(Safe Markdown, Status Badge)"]
        ApiClient["services/api.ts\n(credentials: include,\nX-CSRF-Token, AbortSignal)"]
        SW["Workbox PWA\n(Static assets only;\n/api/* & private routes NetworkOnly)"]
    end

    subgraph API["Backend — FastAPI (Python 3.12)"]
        Main["app/main.py\n(CORS, Security Headers,\nno-store on /api/*)"]
        Sec["security/auth.py & audit.py\n(Argon2id, ck_session/ck_csrf,\nRBAC, version 409, secret-free audit)"]
        Routers["12 Routers\n(/auth, /orgs, /ledger, /documents,\n/evidence, /factors, /planning, /reports,\n/audit, /recommend, /simulate, /chat)"]
    end

    subgraph Services["Core Engines & Ingestion"]
        Calc["Calculation & Planning Engines\n(factor_registry, emission_engine,\nledger_service, data_quality_service,\ntariff_service, optimizer_service,\ncircular_recommender, scenario_simulator,\nquick_estimator, report_service, forecast_service)"]
        Ingest["Ingestion Services\n(bill_extractor, tally_importer,\nvoice_parser, document_storage, chat_engine)"]
        AIProv["services/ai_provider.py\n(Shared interface, redaction,\ncooldown circuit breaker,\nzero-call /status)"]
    end

    subgraph Storage["Persistence (Explicit, No Silent Fallback)"]
        DB[("SQLAlchemy 2 + Alembic\n26 App Tables + alembic_version\n(0002_phase1_evidence_planning;\nSQLite dev / PostgreSQL prod)")]
        PrivDir[("Private Storage\nbackend/.data/private_uploads\n(UUID filenames, outside public/)")]
    end

    subgraph External["Optional External AI (Opt-in Consent Only)"]
        AMD["AMD Token Lab\n(Qwen3.8-27B,\nOpenAI-compatible REST)"]
        Gemini["Google Gemini REST\n(gemini-3.5-flash-lite,\nx-goog-api-key)"]
    end

    Shell --> SupplierUI
    Shell --> BuyerUI
    Shell --> ChatUI
    SupplierUI --> ApiClient
    BuyerUI --> ApiClient
    ChatUI --> ApiClient
    SW -. "Never caches /api/*" .- ApiClient
    ApiClient -- "HTTP JSON / multipart\n(HttpOnly cookie + CSRF)" --> Main
    Main --> Sec
    Main --> Routers
    Routers --> Calc
    Routers --> Ingest
    Routers --> DB
    Ingest --> PrivDir
    Ingest --> AIProv
    AIProv -. "1. Primary (consented)" .-> AMD
    AIProv -. "2. Fallback (allow_fallback)" .-> Gemini
```

---

## 2. Evidence & Ingestion Flow

```mermaid
flowchart TD
    Upload["Input Evidence\n(Digital PDF, Scanned PDF, PNG/JPEG,\nTXT, CSV, TallyPrime XML/CSV)"]
    Validate["Validation & Private Storage\n(document_storage.py:\n15 MiB cap, magic bytes, encrypted check,\n20-page / 40M-px caps, UUID storage)"]
    Branch{"Source Type &\nUser Consent Mode"}

    LocalParse["Local-First Extraction\n- pypdf text / TXT / RFC-4180 CSV\n- defusedxml TallyPrime XML (10 MiB / 5k rows)\n- BUG-01 single-line billing period"]
    CloudAI["Opt-in AI Extraction (ai_provider.py)\n- PII/secret redaction before call\n- untrusted_document_data prompt framing\n- Bounded pypdfium2 PNGs (max 5 pages, 1600px)\n- AMD Token Lab -> optional Gemini fallback"]
    ManualReq["manual_required State\n(Binary images never decoded as text;\nzero fabricated defaults)"]

    Review["Human Review & Confirm\n(Split preview + editable fields,\nvalue or blank, explicit 0 preserved,\nconsumed kWh vs kVA vs INR kept separate)"]
    Dedup["Duplicate & Conflict Check\n(ledger_service.py:\nexact duplicate -> excluded,\nconflict / missing qty -> blocks approval,\nfuel_purchase vs fuel_consumption link)"]
    DecimalCalc["Decimal Calculation Authority\n(emission_engine.py + factor_registry.py:\nunit normalization, version-locked factor,\ntCO2e = qty * factor / 1000)"]
    Snapshot[("Persisted CalculationSnapshot\n(inclusions, exclusions, lineage,\nraw vs unique totals, factor versions)")]

    Upload --> Validate
    Validate --> Branch
    Branch -- "Digital PDF / TXT / CSV / XML" --> LocalParse
    Branch -- "Scanned / Image + cloud consent" --> CloudAI
    Branch -- "Scanned / Image + local_only / unavailable" --> ManualReq
    LocalParse --> Review
    CloudAI -- "Valid Pydantic output" --> Review
    CloudAI -- "Unavailable / refused / error" --> ManualReq
    ManualReq --> Review
    Review -- "Explicit Confirm (POST /documents/{id}/confirm\nor /ledger/import/*/commit)" --> Dedup
    Dedup --> DecimalCalc
    DecimalCalc --> Snapshot
```

---

## 3. Approval & Buyer Sharing Lifecycle

```mermaid
stateDiagram-v2
    [*] --> draft: Create report from snapshot
    draft --> review_required: Conflicts, blanks, or missing factors
    review_required --> draft: Return to editing
    review_required --> ready_for_approval: Issues resolved
    draft --> ready_for_approval: Clean snapshot check passes
    ready_for_approval --> approved: Explicit Owner approval\n(blocked if conflicts/blanks/missing factors)
    approved --> shared: Separate explicit Owner share\n+ AccessGrant created
    approved --> withdrawn: Owner withdraws before sharing
    shared --> withdrawn: Owner withdraws / revokes grants\n(future access stopped; downloaded copies note)
    draft --> superseded: New revision created / source edit
    approved --> superseded: Approved record edited\n(invalidates prior approval)
    shared --> superseded: Material source change or newer revision
    withdrawn --> [*]
    superseded --> [*]
```

### Buyer Data Boundary

- Before approval, owners inspect the exact server-side **Buyer Preview** (`GET /api/reports/{id}/buyer-preview`).
- Both `ReportRevision.allowlisted_payload_json` and all `buyer_reviewer` endpoints (`/api/reports/buyer/feed`, `/api/reports/buyer/rollup`, `/api/reports/{id}`, exports, and buyer-mode `/api/chat`) run through `report_service.filter_buyer_allowlist()` (20 permitted fields only).
- **Never exposed to buyers**: invoice numbers, issuer names, raw documents, source excerpts, private notes, purchase prices, rupee costs, tariffs, budgets, upgrade recommendations, or internal reports.
- **Multi-facility rollup** includes only the highest active shared revision per report, discloses missing sites and overlapping boundaries, blocks summing incompatible units, and never labels a facility total as a buyer-allocated footprint.

---

## 4. Storage & Client Persistence Boundaries

| Store | What Lives Here | Never Stored Here |
| :--- | :--- | :--- |
| **SQLAlchemy DB** (`backend/.data/carbonkhata.db` in dev / PostgreSQL in prod) | **26 application tables + `alembic_version` = 27** (`0002_phase1_evidence_planning`): users, hashed sessions, orgs, facilities (`expected_evidence_json`), periods (`revenue_inr`, `boundary_note`, `product_mix_note`, `expected_evidence_json`), memberships, buyer relationships, invitations (hash only), documents metadata, import batches, activity records (`entry_method`, `unit_conversion_note`, `estimation_status`) / revisions, factor versions (provenance & `biogenic_co2_memo_per_unit`), snapshots (`intensity_kg_per_unit_exact` lineage), upgrade options (nullable `upfront_cost_inr` + Phase 1 planning cols), scenarios (`target_tco2e_reduction`, `baseline_snapshot_id`, `solver_status`, `is_globally_optimal`, `constraints_json`, `evidence_versions_json`), implementations, reports/revisions, access grants, clarifications, Tally mappings, pilot metrics, **`anomaly_reviews`**, secret-free audit events | Raw passwords, raw session tokens, raw invitation tokens, API keys, raw voice audio, unredacted sensitive logs |
| **Private File Storage** (`backend/.data/private_uploads`) | Server-generated UUID uploads (`{hex}.{ext}`), streamed only via authenticated `GET /api/documents/{id}/file` with `nosniff` and `no-store, private` | Served statically or cached by Workbox |
| **Browser `localStorage`** | Theme (`ck_theme`) and language (`ck_lang`) preferences only | Session tokens, CSRF secrets, API keys, private bills, plant inputs |
| **In-memory React state** | Active workspace data (keyed by `orgId:facilityId`), `?invite=` token, legacy wizard/preset edits | Persistent unauthenticated private bills or raw audio |

---

## 5. Voice Entry Privacy Model (`POST /api/ledger/voice/parse`)

[`backend/app/services/voice_parser.py`](../backend/app/services/voice_parser.py) and [`frontend/src/components/VoiceEntryDialog.tsx`](../frontend/src/components/VoiceEntryDialog.tsx) enforce a strict privacy-first, draft-only contract:

- **Zero audio storage or upload**: `POST /api/ledger/voice/parse` uses `extra="forbid"` and rejects any `audio` payload with **HTTP 422**. `raw_audio_stored` is always `false`.
- **Consent-gated browser recognition**: Web Speech API activates **only** after the user clicks the mic trigger **and** checks the explicit privacy consent checkbox. Unsupported browsers or denied mic permissions fall back gracefully to manual transcript typing.
- **Zero external AI calls**: Parsing is 100% pure-Python deterministic logic supporting English, Hindi, Hinglish, Devanagari digits, lakh/crore/thousand/hundred multipliers, relative-date ambiguity (`kal`/`parso`), purchase-vs-consumption ambiguity, INR-only flagging, and explicit `0`. `external_api_called` is always `false`.
- **Zero auto-saves / zero auto-approvals**: `/api/ledger/voice/parse` performs zero DB writes (`requires_review: true`, `auto_approved: false`, `auto_saved: false`). Selected drafts save explicitly through `POST /api/ledger/records` as `draft` with `entry_method="voice_local"`.
- **RBAC & CSRF**: `OWNER` / `OPERATOR` only (`buyer_reviewer` → **HTTP 403**).

---

## 6. Phase 2 Reuse Contract

Exact endpoints, return contracts, and revision/provenance references locked by Phase 1 for Phase 2 integration (buyer decarbonization targets, supplier decarbonization plans, and assurance-ready lineage):

### Endpoints & Roles

| Endpoint | Roles | Key Request / Query Fields | Key Return Contract |
| :--- | :--- | :--- | :--- |
| `POST /api/planning/optimize` | `owner` + CSRF | `PlanningOptimizeRequest`: `planning_mode="target_constraint"` + `target_tco2e_reduction` (also `zero_investment`, `fixed_budget`), `objective` (6 values incl. `min_investment_for_target`, `balanced_cost_carbon`), `carbon_weight`, `electricity_factor_kg_per_kwh?`, `max_downtime_hours?`, `max_lead_time_days?`, `max_deadline_date?`, `max_payback_months?`, `max_production_impact?`, `resource_caps?`, `overlap_mode`, `max_nodes=250_000`, `time_limit_ms=1500` | `solver_status` (`optimal` \| `infeasible` \| `missing_data` \| `heuristic_fallback` \| `timed_out`), `is_globally_optimal` (`bool`), `selection_method`, `fallback_used`, `timed_out`, `runtime_ms`, `nodes_explored`, `verifier_passed` (`bool`), `verification` (`{ passed, checks, violations, recomputed }`), `chosen_actions`, `rejected_actions`, `selected_option_ids`, `portfolio`, `constraints_applied`, `assumptions`, `checklists` (9 items) |
| `GET /api/planning/compare` | `owner`, `operator` (`buyer` → `403`) | `baseline_period_id`, `current_period_id`, `facility_id?` (`422` if snapshot missing) | `is_comparable`, `comparability_checks`, `warning_codes`, `warnings_en`/`hi`, `abs_change_t`, `abs_change_pct`, `output_change_pct`, `baseline_intensity_kg`/`_t`, `current_intensity_kg`/`_t`, `intensity_change_pct`, `expected_emissions_t`, `adjusted_saving_t`, `falling_total_worsening_efficiency`, `rising_production_improving_intensity`, exact reconciled `decomposition` (`production_effect_t`, `efficiency_effect_t`, `factor_effect_t`, `unexplained_residual_t`, `bridge_reconciles`), `electricity_intensity`, per-`(fuel_type, unit)` `fuel_intensities`, private supplier-only `revenue_intensity` (`kg CO₂e / ₹1 lakh`), `baseline_snapshot_id`, `current_snapshot_id` |
| `GET /api/evidence/summary` | `owner`, `operator` (`buyer` → `403`) | `facility_id`, `period_id?` | `counts`, `breakdowns`, `coverage` (incl. separate `known_emissions_coverage` vs `period_expected_completeness`), `freshness`, `missing_evidence`, `self_assessment` (`score: float \| null`, `score_exact`, `status`, `components`, `weights`, `disclaimer`), `next_inputs`, `drilldown_ids` |
| `GET /api/evidence/drilldown` | `owner`, `operator` (`buyer` → `403`) | `facility_id`, `period_id?`, `metric?`, `record_id?`, `include_excluded=false` | Record metadata, `source_type`, `entry_method`, `estimation_status`, document metadata/storage status, original/normalised qty & `unit_conversion_note`, formula & enriched factor provenance (`verification_state`, `page_or_table`, `review_status`, `is_illustrative`), approval info, ordered `ActivityRevision` list |
| `GET /api/evidence/alerts` | `owner`, `operator` (`buyer` → `403`) | `facility_id`, `period_id?`, `include_resolved=true` | `alert_count`, `counts_by_severity`, `counts_by_status`, `rules` (`ANOMALY_RULES`), `disclaimer`, `alerts[]` with deterministic `alert_key`, EN/HI explanations & seasonal caveats, merged `anomaly_reviews` |
| `POST /api/evidence/alerts/{alert_key}/review` | `owner`, `operator` + CSRF | `{ facility_id, period_id?, status, reason? }` (`resolved`/`dismissed` require non-empty `reason`, else `422`) | Upserted `anomaly_reviews` row + `AuditEvent` (`evidence.anomaly_reviewed`) |
| `PUT /api/evidence/expectations` | `owner` + CSRF | `{ facility_id, period_id?, expected_evidence, expected_version? }` (`409` on stale version) | Persisted `expected_evidence_json` + incremented `version` + `AuditEvent` (`evidence.expectations_updated`) |
| `GET /api/reports/*` | Role-scoped (allowlist enforced on buyer routes) | `buyer/feed`, `buyer/rollup` (period-filterable), `/`, `/{report_id}`, `/{report_id}/buyer-preview`, `/{report_id}/revisions`, `/{report_id}/grants`, `/{report_id}/export/{fmt}`, `/{report_id}/clarifications` (plus `POST /`, `POST /{report_id}/transition`, `POST /{report_id}/grants`, `DELETE /grants/{grant_id}`, `DELETE /{report_id}/grants/{grant_id}`, `POST /{report_id}/clarifications`, `POST /clarifications/{thread_id}/messages`) | Internal supplier metadata vs strict 20-field `filter_buyer_allowlist(...)` payloads; immutable `ReportRevision` snapshots; `buyer_preview` and buyer feed/rollup/exports/chat never leak private revenue, prices, tariffs, invoices, or upgrade options |

### Persisted Revision & Provenance Fields

- **`CalculationSnapshot.breakdown_json`**:
  - `intensity_kg_per_unit_exact` (`str`, full `Decimal` kg CO₂e / unit)
  - `intensity_kg_per_unit` (`float`, 3 dp)
  - `intensity_per_unit_exact` (`str`, full `Decimal` tCO₂e / unit)
  - `production_quantity` (`str` alias alongside `production_qty`), `production_unit`
  - `line_lineage` (per-record calculation formula & frozen factor reference)
  - Note: `CalculationSnapshot.intensity_per_unit` remains exact **`tCO₂e / unit`** (buyer reports unaffected).
- **`Scenario` (migration `0002_phase1_evidence_planning`)**:
  - `baseline_snapshot_id`: nullable `String(36)` FK → `calculation_snapshots.id` (`ON DELETE SET NULL`)
  - `target_tco2e_reduction`: nullable `Numeric(18, 6)`
  - `solver_status`: nullable `String(40)` (`optimal` \| `infeasible` \| `missing_data` \| `heuristic_fallback` \| `timed_out`)
  - `is_globally_optimal`: nullable `Boolean`
  - `constraints_json`: nullable `JSON`
  - `evidence_versions_json`: nullable `JSON`
  - `params_json["planning_mode"]` (exposed top-level as `planning_mode` in API responses)
- **`factor_versions` provenance fields (migration `0002_phase1_evidence_planning`)**:
  - `page_or_table`: nullable `String(160)`
  - `original_unit`: nullable `String(64)`
  - `conversion_factor`: nullable `Numeric(18, 8)`
  - `conversion_note`: nullable `String(255)`
  - `methodology`: nullable `String(160)`
  - `verification_state`: nullable `String(40)` (`verified_primary` \| `reference_unverified` \| `illustrative` \| `supplier_epd` \| `org_custom` \| `unverified`)
  - `biogenic_co2_memo_per_unit`: nullable `Numeric(18, 6)`

> **Note**: Phase 1 also added `GET /api/factors/audit-guidance`, `POST /api/factors/adopt-reference`, and `GET /api/planning/checklists`; see [EMISSION_FACTOR_SOURCES.md](EMISSION_FACTOR_SOURCES.md) and [OPTIMIZATION_METHODOLOGY.md](OPTIMIZATION_METHODOLOGY.md).
