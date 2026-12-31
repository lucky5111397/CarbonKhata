# Changelog

All notable changes to **CarbonKhata** are documented in this file. CarbonKhata builds upon the open-source [EcoSpot](https://github.com/sizwinz/EcoSpot) repository (MIT License, commit `6b467b26d28e60f88a42dd53ec7153c52ee3def4`).

---

## Unreleased — Open-Source & Portfolio Preparation

### Changed
- Rewrote `README.md` with accurate architecture, current Gemini-only optional AI configuration, verified feature documentation, theme-aware branding, and fresh application screenshots.
- Removed remaining team/event labels from `setup.bat`, `start.ps1`, and `docs/brand/carbonkhata-logo-{light,dark}.{svg,png}`, regenerating crisp raster logos from clean SVGs.
- Reorganized documentation: renamed `HACKATHON_DEMO_GUIDE.md` → `DEMO_GUIDE.md`, replaced internal `TEST_REPORT.md` with contributor-facing `TESTING.md`, moved the archived upstream architecture image to `docs/upstream-assets/architecture.png`, and removed obsolete internal planning/status snapshots.
- Updated `THIRD_PARTY_NOTICES.md` neutrally while preserving upstream MIT license text, original copyright, commit history, and contributor attribution.
- Added `CONTRIBUTING.md`, `SECURITY.md`, `.github/ISSUE_TEMPLATE/`, `.github/PULL_REQUEST_TEMPLATE.md`, and `.github/workflows/ci.yml`.
- Updated `.gitignore` to cover `coverage/`, `playwright-report/`, and `test-results/`.

---

## Gemini-Only Consent & Reliability Hardening (`0004_gemini_only_consent`)

### Changed
- Consolidated optional cloud AI configuration to **Google Gemini** (`GEMINI_API_KEY`, `GEMINI_MODEL=gemini-3.5-flash-lite`) via Alembic migration `0004_gemini_only_consent`, converting document consent modes to `local_only` and `gemini_only`.
- Added production fail-closed checks requiring `APP_BASE_URL` (public HTTPS origin), `CORS_ORIGINS` inclusion, `DATABASE_MODE=postgres`, `SESSION_SECRET`, `COOKIE_SECURE=true`, and an absolute `PRIVATE_STORAGE_DIR`.
- Hardened Carbon Passport QR links, Render blueprint configuration (`render.yaml`), and `ai_provider.py` reliability/circuit-breaker handling.
- Added synthetic Playwright E2E scripts under `frontend/tests/` (`passport.e2e.mjs`, `supplier-journey.mjs`).

---

## Decision Support, Financing, Targets & Carbon Passports (`0002`–`0003`)

### Added
- **Evidence Quality & Anomaly Review** (`0002_phase1_evidence_planning`): pure-Python `Decimal` coverage ratios, monotone 0–100 self-assessment indicator (`insufficient_information` guard), lineage drilldown, and 8 non-accusatory anomaly checks with `anomaly_reviews` audit workflow.
- **Local Voice / Transcript Drafting**: `POST /api/ledger/voice/parse` supporting English, Hindi, and Hinglish transcripts with zero audio storage and zero external API calls.
- **Emission Factor Provenance Audit**: 25 adoptable published reference entries (CEA India, UK DESNZ 2025, worldsteel 2025), 15 guidance items, and `POST /api/factors/adopt-reference`.
- **Two-Period Efficiency Comparison & Exact Optimizer**: signed production/efficiency/factor bridge reconciliation, exact `Decimal` branch-and-bound portfolio solver with greedy fallback and independent verifier, 6 objectives, and 9 zero-investment operational checklists.
- **MSME Financing & Impact Tracking** (`0003_phase2_targets_financing_passport`): offline versioned registry of 10 Indian MSME programmes, `Decimal` loan/subsidy simulator (including `0%` interest), 8-stage implementation workflow, immutable frozen forecasts, and `overlap_group` deduplication.
- **Buyer Target Negotiation**: 9-state lifecycle with private 3-plan feasibility evaluation and sanitized counterproposal previews.
- **Offline Carbon CFO**: deterministic read-only assistant routing queries to backend Python services in English, Hindi, and Hinglish.
- **Carbon Passports & QR Verification**: zero-dependency pure-Python ISO/IEC 18004 QR SVGs encoding opaque reference codes, live authorization/revocation enforcement, SHA-256 access logging, and draft PDF watermarks.

---

## Core Platform & Rebranding (`0001_initial_schema`)

### Added
- SQLAlchemy 2 + Alembic database foundation (`0001_initial_schema`), Argon2id auth, HttpOnly `ck_session` + `ck_csrf` cookies, org/facility RBAC (`owner`, `operator`, `buyer_reviewer`), expiring hashed invitations, and secret-free audit events.
- Private document storage (`15 MiB` cap, magic-byte validation, encrypted PDF rejection, bounded `pypdfium2` rendering), non-fabricating bill parsing, `defusedxml` TallyPrime XML / accounting CSV import, and isolated **Kanpur Metal Works** sample workspace.
- 20-field strict buyer report allowlist, multi-facility rollup, and clarification threads.
- CarbonKhata visual identity (green/navy hexagonal ledger logo, favicons, PWA icons), pearl light / obsidian dark shadcn/ui design system, English/Hindi localization, formula-safe CSV exports, lazy-loaded jsPDF reports, and Workbox `NetworkOnly` rules for `/api/*`.
- Windows setup/launch scripts (`setup.bat`, `setup.ps1`, `start.bat`, `start.ps1`), `.gitattributes`, expanded `.gitignore`, and `THIRD_PARTY_NOTICES.md`.

### Changed
- Rebranded active UI, metadata, API titles, PWA manifest, storage keys, export filenames, and `render.yaml` from EcoSpot to CarbonKhata while preserving original MIT license text and upstream history.

---

## Upstream Baseline: EcoSpot (`6b467b26d28e60f88a42dd53ec7153c52ee3def4`)

The complete upstream history of 28 commits (`7babdb8` through `6b467b2`) from [sizwinz/EcoSpot](https://github.com/sizwinz/EcoSpot) is preserved in Git. See [UPSTREAM_README.md](UPSTREAM_README.md) for historical reference.
