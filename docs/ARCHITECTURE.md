# CarbonKhata — System Architecture

This document describes the architecture, data flows, storage boundaries, and security model of CarbonKhata (schema head `0004_gemini_only_consent`, 32 application tables + `alembic_version`).

---

## 1. Component Architecture

```mermaid
flowchart LR
    subgraph Client["Frontend — React 19 + TypeScript + Vite PWA"]
        Shell["App Shell & RBAC Routing\n(Pearl Light / Obsidian Dark, EN/HI)"]
        SupplierUI["Supplier Views\n(Overview, Ledger, Voice Entry,\nDocuments, Evidence, Tally Import,\nHotspots, Flow, Trends, Upgrades,\nSimulator, Financing, Impact, Reports)"]
        BuyerUI["Buyer Reviewer Views\n(Shared Reports, Targets,\nRollup, Clarifications, Passport Verify)"]
        ChatUI["Carbon CFO Drawer\n(Deterministic Local / Optional Gemini)"]
        ApiClient["services/api.ts\n(credentials: include, X-CSRF-Token)"]
        SW["Workbox PWA\n(Static assets only;\n/api/* & private routes NetworkOnly)"]
    end

    subgraph API["Backend — FastAPI (Python 3.12)"]
        Main["app/main.py\n(CORS, Security Headers,\nno-store on /api/*)"]
        Sec["security/auth.py & audit.py\n(Argon2id, ck_session/ck_csrf,\nRBAC, optimistic lock, secret-free audit)"]
        Routers["14 API Routers\n(/auth, /orgs, /ledger, /documents,\n/evidence, /factors, /planning,\n/financing, /targets, /reports,\n/audit, /recommend, /simulate, /chat)"]
    end

    subgraph Services["Core Python Decimal & Domain Engines"]
        Calc["Accounting & Planning\n(factor_registry, emission_engine,\nledger_service, data_quality_service,\ntariff_service, optimizer_service,\ncircular_recommender, scenario_simulator,\nforecast_service, quick_estimator)"]
        Decision["Decision & Verification\n(financing_service, target_service,\nimplementation_service, report_service,\npassport_service, qr_service,\ncarbon_cfo_service)"]
        Ingest["Ingestion Services\n(bill_extractor, tally_importer,\nvoice_parser, document_storage, chat_engine)"]
        AIProv["services/ai_provider.py\n(Optional Google Gemini REST,\nPII redaction, circuit breaker)"]
    end

    subgraph Storage["Persistence (Explicit Mode, No Silent Fallback)"]
        DB[("SQLAlchemy 2 + Alembic\n32 App Tables + alembic_version\n(SQLite dev / PostgreSQL prod)")]
        PrivDir[("Private Upload Storage\nbackend/.data/private_uploads\n(UUID filenames, outside public/)")]
    end

    subgraph External["Optional Cloud AI (Opt-in Consent Only)"]
        Gemini["Google Gemini REST API\n(gemini-3.5-flash-lite,\nx-goog-api-key)"]
    end

    Shell --> SupplierUI
    Shell --> BuyerUI
    Shell --> ChatUI
    SupplierUI --> ApiClient
    BuyerUI --> ApiClient
    ChatUI --> ApiClient
    SW -. "Never caches /api/*" .- ApiClient
    ApiClient -- "HTTP JSON / multipart" --> Main
    Main --> Sec
    Main --> Routers
    Routers --> Calc
    Routers --> Decision
    Routers --> Ingest
    Routers --> DB
    Ingest --> PrivDir
    Ingest --> AIProv
    AIProv -. "Consented gemini_only mode" .-> Gemini
```

---

## 2. Evidence & Document Ingestion Flow

```mermaid
flowchart TD
    Upload["Input Evidence\n(Digital PDF, Scanned PDF, PNG/JPEG,\nTXT, CSV, TallyPrime XML/CSV)"]
    Validate["Validation & Private Storage\n(document_storage.py:\n15 MiB cap, magic bytes, encrypted PDF check,\n20-page / 40M-px caps, UUID filename)"]
    Branch{"Source Type &\nConsent Mode"}

    LocalParse["Local-First Extraction\n- pypdf text / TXT / RFC-4180 CSV\n- defusedxml TallyPrime XML (10 MiB / 5k rows)\n- Single-line billing period & split IDs"]
    CloudAI["Opt-in Gemini Extraction (ai_provider.py)\n- PII/secret redaction prior to call\n- Untrusted-data prompt framing\n- Bounded pypdfium2 PNGs (max 5 pages, 1600px)"]
    ManualReq["manual_required State\n(Binary images never decoded as text;\nzero fabricated defaults)"]

    Review["Human Review & Confirm\n(Editable fields, blank vs explicit 0,\nkWh / kVA / INR kept separate)"]
    Dedup["Duplicate & Conflict Check\n(ledger_service.py:\nexact duplicate excluded,\nconflict / missing qty blocks approval,\nfuel_purchase vs fuel_consumption link)"]
    DecimalCalc["Decimal Calculation Authority\n(emission_engine.py + factor_registry.py:\nunit normalization, version-locked factor,\ntCO2e = qty * factor / 1000)"]
    Snapshot[("Persisted CalculationSnapshot\n(inclusions, exclusions, lineage,\nexact intensity, factor versions)")]

    Upload --> Validate
    Validate --> Branch
    Branch -- "Digital PDF / TXT / CSV / XML" --> LocalParse
    Branch -- "Scanned / Image + gemini_only consent" --> CloudAI
    Branch -- "Scanned / Image + local_only / unconfigured" --> ManualReq
    LocalParse --> Review
    CloudAI -- "Valid schema output" --> Review
    CloudAI -- "Unavailable / refused / error" --> ManualReq
    ManualReq --> Review
    Review -- "Explicit Confirm" --> Dedup
    Dedup --> DecimalCalc
    DecimalCalc --> Snapshot
```

---

## 3. Approval, Buyer Sharing & Carbon Passport Lifecycle

```mermaid
stateDiagram-v2
    [*] --> draft: Create report from snapshot
    draft --> review_required: Conflicts, blanks, or missing factors
    review_required --> draft: Return to editing
    review_required --> ready_for_approval: Issues resolved
    draft --> ready_for_approval: Gate check passes
    ready_for_approval --> approved: Explicit Owner approval
    approved --> shared: Separate explicit Owner share + AccessGrant
    approved --> withdrawn: Owner withdraws
    shared --> withdrawn: Owner withdraws / revokes grants
    draft --> superseded: New revision / source edit
    approved --> superseded: Source record edited (invalidates approval)
    shared --> superseded: Material source change / newer revision
    withdrawn --> [*]
    superseded --> [*]
```

### Buyer Data Boundary (20-Field Allowlist)

- Before approval, owners inspect the exact server-side **Buyer Preview** (`GET /api/reports/{id}/buyer-preview`).
- All buyer-facing endpoints (`/api/reports/buyer/feed`, `/api/reports/buyer/rollup`, `/api/reports/{id}`, exports, Carbon Passport verification, and buyer-mode `/api/chat`) enforce `report_service.filter_buyer_allowlist()` (exact 20 permitted fields) plus a recursive forbidden-key denylist.
- **Never exposed to buyers**: invoice numbers, issuer names, raw documents, source excerpts, private notes, purchase prices, rupee costs, tariffs, budgets, revenue, upgrade options, financing details, or internal reports.
- **Carbon Passports** (`passport_service.py` + `qr_service.py`) generate zero-dependency pure-Python ISO/IEC 18004 QR SVGs encoding only an opaque CSPRNG reference code (`APP_BASE_URL/#/passport/:ref`). Every verification request re-checks live auth, relationship, active grant, revision pinning, expiry, and revocation status, logs SHA-256 hashes only, and returns `Cache-Control: no-store, private`.

---

## 4. Database Schema Overview (32 Application Tables + `alembic_version`)

| Domain | Tables |
| :--- | :--- |
| **Identity & Access** | `users`, `sessions`, `organisations`, `facilities`, `memberships`, `buyer_relationships`, `invitations`, `audit_events` |
| **Ledger & Evidence** | `reporting_periods`, `documents`, `import_batches`, `tally_mappings`, `activity_records`, `activity_revisions`, `anomaly_reviews` |
| **Factors & Calculations** | `factor_versions`, `calculation_snapshots` |
| **Planning & Impact** | `upgrade_options`, `scenarios`, `implementation_items`, `implementation_revisions` |
| **Financing & Targets** | `financing_scenarios`, `buyer_targets`, `buyer_target_revisions` |
| **Reports & Carbon Passports** | `reports`, `report_revisions`, `access_grants`, `clarification_threads`, `clarification_messages`, `carbon_passports`, `passport_access_logs`, `pilot_metrics` |

Migration chain: `0001_initial_schema` → `0002_phase1_evidence_planning` → `0003_phase2_targets_financing_passport` → `0004_gemini_only_consent`.

---

## 5. Storage & Client Persistence Boundaries

| Store | What Lives Here | Never Stored Here |
| :--- | :--- | :--- |
| **SQLAlchemy Database** (`backend/.data/carbonkhata.db` in dev / PostgreSQL in prod) | Structured application state, SHA-256 token hashes, factor provenance, immutable revisions, secret-free audit events | Raw passwords, raw session/invite tokens, API keys, raw voice audio |
| **Private File Storage** (`backend/.data/private_uploads` or persistent disk) | Server-generated UUID uploads streamed only via authenticated `GET /api/documents/{id}/file` with `nosniff` and `no-store, private` | Served statically or cached by Workbox |
| **Browser `localStorage`** | Theme (`ck_theme`) and language (`ck_lang`) preferences only | Session tokens, CSRF secrets, API keys, private bills, raw audio |
| **React In-Memory State** | Active workspace view data (keyed by `orgId:facilityId`) and `?invite=` token | Persistent unauthenticated private bills |

---

## 6. Voice Entry Privacy Model (`POST /api/ledger/voice/parse`)

- **Zero audio storage or upload**: Uses `extra="forbid"` and rejects any `audio` payload with HTTP `422`. `raw_audio_stored` is always `false`.
- **Consent-gated browser recognition**: Web Speech API runs only after clicking the mic trigger and checking the explicit privacy consent checkbox. Manual transcript typing works everywhere.
- **Zero external AI calls**: Pure-Python deterministic parser handling English, Hindi, Hinglish, Devanagari digits, lakh/crore multipliers, relative-date ambiguity, purchase-vs-consumption ambiguity, rupee-only flags, and explicit `0`.
- **Draft-only output**: Performs zero DB writes; selected drafts save explicitly as `draft` with `entry_method="voice_local"`.

---

## 7. Related Methodology Documents

- [EMISSION_FACTOR_SOURCES.md](EMISSION_FACTOR_SOURCES.md) — Factor provenance tiers, 25 published reference entries, and 15 guidance items
- [EVIDENCE_SCORING.md](EVIDENCE_SCORING.md) — Monotone 0–100 self-assessment indicator, coverage ratios, and 8 anomaly rules
- [OPTIMIZATION_METHODOLOGY.md](OPTIMIZATION_METHODOLOGY.md) — Exact `Decimal` branch-and-bound solver, 6 objectives, constraints, verifier, and 9 checklists
- [FINANCING_SOURCES.md](FINANCING_SOURCES.md) — Versioned Indian MSME green financing scheme registry and `Decimal` simulator
