# CarbonKhata — System Architecture

This document summarizes the **implemented (untested)** architecture of CarbonKhata after completing Sections 1–11 across backend infrastructure, AI provider abstraction, deterministic calculation engines, FastAPI routers, and the React/Vite PWA frontend.

> **Status Note**: Code is written across all layers below, but automated tests, builds, migrations, live AI provider checks, and browser QA have **not** been executed yet. See [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md).

---

## 1. Component Architecture

```mermaid
flowchart LR
    subgraph Client["Frontend — React 19 + TypeScript + Vite PWA"]
        Shell["App Shell &amp; RBAC Routing\n(App.tsx, Navbar, BottomNav,\nPearl Light / Obsidian Dark, EN/HI)"]
        SupplierUI["Supplier Views\n(Overview, Ledger, Documents,\nTally Import, Hotspots, Flow,\nUpgrades, Simulator, Trends,\nReports, Settings, AuditWizard)"]
        BuyerUI["Buyer Reviewer View\n(BuyerWorkspace:\nShared Reports, Rollup, Q&amp;A)"]
        ChatUI["ChatAssistant Sheet/Dialog\n(Safe Markdown, Status Badge)"]
        ApiClient["services/api.ts\n(credentials: include,\nX-CSRF-Token, AbortSignal)"]
        SW["Workbox PWA\n(Static assets only;\n/api/* &amp; private routes NetworkOnly)"]
    end

    subgraph API["Backend — FastAPI (Python 3.12)"]
        Main["app/main.py\n(CORS, Security Headers,\nno-store on /api/*)"]
        Sec["security/auth.py &amp; audit.py\n(Argon2id, ck_session/ck_csrf,\nRBAC, version 409, secret-free audit)"]
        Routers["11 Routers\n(/auth, /orgs, /ledger, /documents,\n/factors, /planning, /reports,\n/audit, /recommend, /simulate, /chat)"]
    end

    subgraph Services["Core Engines &amp; Ingestion"]
        Calc["Calculation &amp; Planning Engines\n(factor_registry, emission_engine,\nledger_service, tariff_service,\ncircular_recommender, scenario_simulator,\nquick_estimator, report_service, forecast_service)"]
        Ingest["Ingestion Services\n(bill_extractor, tally_importer,\ndocument_storage, chat_engine)"]
        AIProv["services/ai_provider.py\n(Shared interface, redaction,\ncooldown circuit breaker,\nzero-call /status)"]
    end

    subgraph Storage["Persistence (Explicit, No Silent Fallback)"]
        DB[("SQLAlchemy 2 + Alembic\n25 Tables\n(SQLite dev / PostgreSQL prod)")]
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

## 2. Evidence &amp; Ingestion Flow

```mermaid
flowchart TD
    Upload["Input Evidence\n(Digital PDF, Scanned PDF, PNG/JPEG,\nTXT, CSV, TallyPrime XML/CSV)"]
    Validate["Validation &amp; Private Storage\n(document_storage.py:\n15 MiB cap, magic bytes, encrypted check,\n20-page / 40M-px caps, UUID storage)"]
    Branch{"Source Type &amp;\nUser Consent Mode"}

    LocalParse["Local-First Extraction\n- pypdf text / TXT / RFC-4180 CSV\n- defusedxml TallyPrime XML (10 MiB / 5k rows)\n- BUG-01 single-line billing period"]
    CloudAI["Opt-in AI Extraction (ai_provider.py)\n- PII/secret redaction before call\n- &lt;untrusted_document_data&gt; prompt framing\n- Bounded pypdfium2 PNGs (max 5 pages, 1600px)\n- AMD Token Lab -> optional Gemini fallback"]
    ManualReq["manual_required State\n(Binary images never decoded as text;\nzero fabricated defaults)"]

    Review["Human Review &amp; Confirm\n(Split preview + editable fields,\nvalue or blank, explicit 0 preserved,\nconsumed kWh vs kVA vs INR kept separate)"]
    Dedup["Duplicate &amp; Conflict Check\n(ledger_service.py:\nexact duplicate -> excluded,\nconflict / missing qty -> blocks approval,\nfuel_purchase vs fuel_consumption link)"]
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

## 3. Approval &amp; Buyer Sharing Lifecycle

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

## 4. Storage &amp; Client Persistence Boundaries

| Store | What Lives Here | Never Stored Here |
| :--- | :--- | :--- |
| **SQLAlchemy DB** (`backend/.data/carbonkhata.db` in dev / PostgreSQL in prod) | 25 tables: users, hashed sessions, orgs, facilities, periods, memberships, invitations (hash only), documents metadata, import batches, activity records/revisions, factor versions, snapshots, upgrade options, scenarios, implementations, reports/revisions, access grants, clarifications, Tally mappings, pilot metrics, secret-free audit events | Raw passwords, raw session tokens, raw invitation tokens, API keys, unredacted sensitive logs |
| **Private File Storage** (`backend/.data/private_uploads`) | Server-generated UUID uploads (`{hex}.{ext}`), streamed only via authenticated `GET /api/documents/{id}/file` with `nosniff` and `no-store, private` | Served statically or cached by Workbox |
| **Browser `localStorage`** | Theme (`ck_theme`) and language (`ck_lang`) preferences only | Session tokens, CSRF secrets, API keys, private bills, plant inputs |
| **In-memory React state** | Active workspace data, legacy wizard/preset edits | Persistent unauthenticated private bills |
