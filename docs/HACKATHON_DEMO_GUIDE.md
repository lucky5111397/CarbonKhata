# CarbonKhata — Hackathon Demo Guide

**Team AUTOBOT · BIMTECH × Reskilll Build to Lead Challenge 2026–27**  
*Track: Sustainability & Climate — Local Walkthroughs Only (Zero Cloud API Keys Required)*

> **Pre-Demo Check**: Ensure both local servers are running (`http://127.0.0.1:5173` frontend, `http://127.0.0.1:8000/health` `200`, `http://127.0.0.1:8000/docs` Swagger UI). Use an isolated browser profile or incognito window if demonstrating multiple roles (Supplier Owner vs Buyer Reviewer). For the fastest walkthrough, use the optional isolated **Kanpur Metal Works Sample** sandbox — never seed sample figures into a real user workspace.

---

## 3-Minute Executive Walkthrough

1. **Problem & Honest Empty Start (0:00–0:25)**
   - Open `http://127.0.0.1:5173` (show Pearl Light / Obsidian Dark toggle and EN/HI switch).
   - Explain that any new Indian MSME starts completely empty with a **guided 8-step onboarding checklist** — zero fabricated averages or fake defaults.
   - Sign in or open the optional isolated **Kanpur Metal Works Sample** sandbox.

2. **Verified Data & Exact Calculations (0:25–1:05)**
   - Open **Overview**: highlight Scope 1/2/3 totals, exact `kg CO₂e / unit` intensity (from Python `Decimal`), evidence self-score indicator, and missing-input callouts.
   - Open **Data & Evidence** (`Ledger`, `Documents`, `Evidence & Quality`): show split Bill/Invoice No. vs Consumer Account No., duplicate/conflict blocking, offline EN/HI/Hinglish **Voice / Transcript Entry** (`"Aaj factory mein 50 litre diesel use hua aur 800 unit bijli consume hui"` → 2 editable drafts, never auto-approved), and monotone 0–100 self-score drilldown.

3. **Genuine Efficiency & Exact Action Planning (1:05–1:50)**
   - Open **Carbon Analysis → Trends & Compare**: demonstrate two-period signed bridge reconciliation (production vs efficiency vs factor effects) and worsening-intensity warning when output drops faster than absolute emissions.
   - Open **Reduction Planner**: show **Zero Investment**, **Fixed Budget**, and **Buyer Target** modes powered by Python `Decimal` exact branch-and-bound optimization (`optimal` vs labelled heuristic fallback + 9 operational checklists).

4. **Financing, Offline Carbon CFO & Private Carbon Passport (1:50–3:00)**
   - Open **Financing**: show offline versioned MSME scheme registry (`2026.12.30-v1`: `BEE ADEETIE`, `MSE-GIFT`, `MSE-SPICE`, `MSME ZED`, plus `verification_required` & closed `CLCSS` warning) and **Base vs Financed `Decimal` Simulator** (explicit `0%` interest supported).
   - Open **Carbon CFO** assistant: click `"Bina investment bill kaise kam karun?"` — highlight **Local deterministic mode (no external AI call)** badge with source references and zero fabricated numbers.
   - Open **Reports & Carbon Passport**: issue/view an approved passport showing the **pure-Python local ISO/IEC 18004 QR code** (opaque reference code only; draft PDFs watermarked `DRAFT - NOT APPROVED` with no active QR), then explain how revocation blocks future buyer verification immediately.

---

## 5-Minute End-to-End Deep Dive (Supplier + Buyer Dual Session)

| Time | Step | Screen / Role | Key Proof Point |
| :--- | :--- | :--- | :--- |
| **0:00–0:35** | Empty Signup & Language | Auth / Overview (Supplier) | Clean workspace, EN/HI switch, guided checklist, zero AI keys required. |
| **0:35–1:25** | Evidence, Voice & Quality | Data & Evidence (Supplier) | Local PDF extraction (`invoice_number` vs `account_number`), CSV/Tally import guards (rupee-only blocked from physical qty), voice draft parsing, duplicate/conflict resolution, 0–100 evidence score & anomaly review. |
| **1:25–2:00** | Authoritative Math & Trends | Carbon Analysis (Supplier) | Python `Decimal` Scope 1/2/3 math, published CEA/DESNZ/IPCC factor provenance (`CALC-06` resolved), two-period production/efficiency/factor bridge & worsening-intensity flag. |
| **2:00–2:45** | Reduction Planner & Target Gap | Reduction Planner (Supplier) | Zero Investment & Fixed Budget exact B&B solver (`null` vs `0` capex preserved), then **Buyer Target** 3-plan feasibility comparison showing baseline, required reduction, best achievable, **remaining gap**, binding constraints, and sanitized counterproposal preview + explicit approval checkbox. |
| **2:45–3:25** | Indian MSME Financing | Financing (Supplier) | Offline registry (`verified_active`, `verification_required`, `expired_inactive`), no confirmed amounts on unverified schemes, `Decimal` loan/subsidy simulator separating unlevered project vs levered borrower cash flows. |
| **3:25–4:00** | Impact Tracking & Offline CFO | Impact Tracking + Chat (Supplier) | 8-stage workflow preserving legacy `planned`/`in_progress`, **immutable frozen forecast**, `overlap_group` joint dedup, tariff vs physical savings separation; Hinglish Carbon CFO (`"Buyer ka 20% target possible hai?"`, `"Meri intensity kyun badhi?"`). |
| **4:00–5:00** | Carbon Passport & Revocation | Reports + Buyer Workspace | Exact 20-field allowlist, approved PDF vector QR (drafts watermarked, no QR), switch to **Buyer Reviewer** session → verify `#/passport/:ref` (`active`, zero supplier financials, `Cache-Control: no-store, private`) → revoke on supplier → re-check buyer view (`revoked`, payload withheld). |

---

## Honest Demo Limitations to State Upfront

- **Localhost QR links**: QR codes pointing to `http://127.0.0.1:5173/#/passport/...` work on the same machine only; a separate phone requires configuring `APP_BASE_URL` to a reachable deployment URL.
- **Revocation scope**: Revoking a grant/passport blocks all future server retrieval, but cannot erase PDF/CSV/JSON files already downloaded before revocation.
- **Not independent certification**: A Carbon Passport records supplier-approved self-reported/calculated disclosures, not third-party audit certification.
- **Hindi PDF rendering**: Downloadable jsPDF uses ASCII `INR`/`CO2e` fonts; use browser **Print to PDF** (`@media print`) for full Devanagari script rendering.
- **Optional cloud AI**: AMD Token Lab (`Qwen3.8-27B`) and Google Gemini (`gemini-3.5-flash-lite`) are optional enhancements; core accounting, optimization, schemes, Carbon CFO, and QR passports operate 100% offline.
