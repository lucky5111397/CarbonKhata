# CarbonKhata — Application Demonstration Guide

A structured walkthrough of CarbonKhata's core supplier and buyer workflows using the isolated **Kanpur Metal Works Sample** workspace. No cloud API keys are required.

> **Before starting**: Ensure both local services are running (`http://127.0.0.1:5173` frontend, `http://127.0.0.1:8000/health` healthy, `http://127.0.0.1:8000/docs` OpenAPI docs). Use a second browser profile or incognito window to demonstrate supplier and buyer roles side by side. Always use the isolated sample workspace rather than a real organisation.

---

## Quick Walkthrough (3–5 Minutes)

### 1. Empty Start & Isolated Sample Workspace
- Open `http://127.0.0.1:5173` and toggle between **Pearl Light / Obsidian Dark** themes and **English / Hindi (`EN` / `HI`)**.
- New organisations start empty with a guided onboarding checklist—no fabricated baseline averages or default tariffs.
- Sign in and select **Explore Kanpur Metal Works Sample** to inspect the isolated sandbox (`is_demo_sandbox=True`) with illustrative `Demo v1` emission factors, repeated record `S-17`, tariff `₹8.00/kWh`, budget `₹1,00,000`, and sample upgrade options.

### 2. Data Ingestion, Local Voice Drafts & Evidence Quality
- **Overview**: Review Scope 1, 2, and 3 totals computed with Python `Decimal`, exact `kg CO₂e / unit` intensity, evidence indicator status, and missing-input callouts.
- **Documents**: Upload `frontend/public/samples/sample_dgvcl_industrial_electricity_bill.txt` (or a digital PDF/CSV) in `local_only` mode to demonstrate local rule extraction with separate `invoice_number` and `account_number` fields and human confirmation before ledger creation.
- **Records Ledger**: Review active unique entries vs excluded exact duplicates and conflicting records. Optionally open **Voice / Transcript Entry** (with explicit consent) to parse an English, Hindi, or Hinglish sentence such as `"Aaj factory mein 50 litre diesel use hua aur 800 unit bijli consume hui"` into editable draft records—no audio is stored and no external API is called.
- **Evidence & Quality**: Inspect coverage ratios, the monotone 0–100 internal self-assessment indicator (`insufficient_information` guarded when unconfigured), lineage drilldown, and non-accusatory anomaly review alerts.
- **Tally Import**: Upload a TallyPrime XML or accounting CSV export to inspect `defusedxml`-protected parsing, `needs_physical_quantity` guards on rupee-only rows, and duplicate checks prior to commit.

### 3. Carbon Analysis & Two-Period Efficiency Comparison
- **Emission Hotspots**: Explore Pareto 80/20 contributors across facility stages and resource types.
- **Resource & Energy Flow**: Inspect input-to-emission relationships across Scope 1, 2, and 3.
- **Trends & Compare**: Compare two reporting periods using the signed decomposition bridge (production effect, efficiency effect, emission factor effect, residual) and review the warning triggered when total emissions fall only because output dropped faster.

### 4. Exact Upgrade Planning & Financial Simulation
- **Upgrade Planner**: Switch between **Zero Investment**, **Fixed Budget**, and **Buyer Target** modes powered by the exact `Decimal` branch-and-bound optimizer with an independent verifier (`optimal` vs labelled greedy fallback). Review unknown (`null`) vs explicit `₹0` capex handling and the nine operational checklists.
- **What-If Simulator**: Adjust solar, scrap/material substitution, thermal efficiency, and intervention toggles to preview projected carbon and financial impacts.

### 5. MSME Financing & Implementation Impact Tracking
- **Financing**: Browse the offline versioned Indian MSME scheme registry (`BEE ADEETIE`, `MSE-GIFT`, `MSE-SPICE`, `MSME ZED`, SIDBI programmes, `SCLCSS`, and explicitly marked expired `CLCSS`). Compare unlevered project vs levered borrower cash flows in the `Decimal` simulator (including explicit `0%` interest support).
- **Impact Tracking**: Move approved upgrades through the 8-stage workflow with an immutable frozen forecast, `overlap_group` deduplication, and tariff vs physical energy savings separation.

### 6. Deterministic Carbon CFO Assistant
- Open the **Carbon CFO** drawer and try queries such as `"Bina investment bill kaise kam karun?"` or `"Buyer ka 20% target possible hai?"`.
- Confirm the response runs in **local deterministic mode** (no external AI call when `GEMINI_API_KEY` is empty), cites live backend workspace calculations, and never exposes supplier-private financial data in buyer mode.

### 7. Supplier-Approved Reports & Carbon Passport
- **Reports**: Inspect the lifecycle (`draft` → `review_required` → `ready_for_approval` → `approved` → `shared`), inspect the **Buyer Preview** (strict 20-field allowlist), and issue a **Carbon Passport** for an approved report.
- Verify the pure-Python ISO/IEC 18004 QR SVG encodes only an opaque non-authorizing reference code (`APP_BASE_URL/#/passport/:ref`). Draft PDFs are watermarked `DRAFT - NOT APPROVED` without an active QR.
- In a second **Buyer Reviewer** session, verify the shared passport view shows only allowlisted fields, then revoke the passport from the supplier account and re-check that future buyer retrieval is blocked immediately.

---

## Limitations to Note During Demonstrations

- **Localhost QR links**: QR URLs pointing to `http://127.0.0.1:5173/#/passport/...` resolve only on the same machine; cross-device scanning requires a reachable `APP_BASE_URL`.
- **Revocation scope**: Revoking a grant or Carbon Passport blocks future server access, but cannot erase PDF, CSV, or JSON copies downloaded before revocation.
- **Not external certification**: Reports and Carbon Passports represent supplier-reported/calculated disclosures for decision support, not accredited third-party assurance or regulatory certification.
- **Hindi PDF export**: Standard Helvetica jsPDF fonts lack Devanagari glyph coverage; use browser **Print to PDF** (`@media print`) for full Devanagari rendering.
- **Optional cloud AI**: Google Gemini (`GEMINI_API_KEY`) is strictly optional and only invoked with explicit user consent for chat enhancement or scanned PDF/image extraction.
