# Indian MSME Green Financing & Scheme Sources

> **Registry Version**: `2026.12.30-v1` (`last_checked_date`: `2026-12-30`)  
> **Implementation**: `backend/app/services/financing_service.py` + `backend/app/routers/financing.py` + `frontend/src/components/FinancingView.tsx`  
> **Offline Guarantee**: Runs strictly against the versioned local registry with zero external network calls or live scheme feeds.

---

## Verification Rules & Non-Fabrication Policy

1. **No confirmed amounts on unverified/expired schemes**: `match_schemes(...)` returns `estimated_assistance_inr: null`, `confirmed_assistance_inr: null`, and `is_confirmed_amount: false` whenever a scheme is `verification_required`, `expired_inactive`, missing inputs, `does_not_match`, or agency-discretionary. Indicative policy rule text is shown **only** for `verified_active` + `potential_match` results.
2. **Verbatim public URLs only**: Only URLs confirmed directly from public search results are recorded. Redirect links without verbatim URLs are stored as `null`.
3. **Excluded non-MSME programme**: **`PRASHAST`** was explicitly excluded after verification because it is an NCERT / Ministry of Education school disability screening tool, not a SIDBI MSME financing scheme.
4. **No automated applications**: CarbonKhata never submits loan/subsidy applications or transmits business data to third-party portals.
5. **Dynamic expiry enforcement**: Schemes with a past `expiry_date` automatically transition `effective_status` to `expired_inactive` (e.g., `MSE_GIFT` and `MSE_SPICE` transition on `2027-04-01`), while `verification_required` programmes remain flagged for official circular check.

---

## Scheme Registry Summary (10 Entries)

| Code | Scheme | Authority | Status (`2026-12-30`) | Window / Expiry | Verbatim Source URL | Key Policy Rule / Verification Note |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `BEE_ADEETIE` | ADEETIE | Bureau of Energy Efficiency (BEE), Ministry of Power | `verified_active` | Launched `2025-07-15`; window to `2028-03-31` | `https://adeetie.beeindia.gov.in/` · `https://www.beeindia.gov.in/` | 14 identified sectors; 5% / 3% interest subvention up to 3 years (2% floor); INR 10L–15Cr loan / 75% debt; INR 1L IGEA/DPR support. Cluster list requires portal verification. |
| `MSE_GIFT` | MSE-GIFT | MoMSME / SIDBI | `verified_active` | Extended to `2027-03-31` | `https://green.msme.gov.in` | MSE only; 2% p.a. interest subvention up to 5 years on INR 2Cr + 75% risk-share. Automatically expires in registry after `2027-03-31`. |
| `MSE_SPICE` | MSE-SPICE | MoMSME | `verified_active` | Window to `2027-03-31` | `https://msme.gov.in` | MSE brownfield only; 11 circular-economy sectors; 25% subsidy capped at INR 12.5L. Automatically expires in registry after `2027-03-31`. |
| `MSME_ZED` | MSME Sustainable (ZED) Certification | MoMSME | `verified_active` | Active | `https://zed.msme.gov.in` | Subsidy 80% / 60% / 50% (Micro/Small/Medium), 100% women-owned, +10% SC/ST & special regions, +5% cluster, INR 10k joining reward, post-Bronze INR 2L handholding + INR 3L Zero Effect support. Addendum-2 fee revision flagged for verification. |
| `SIDBI_4E` | SIDBI 4E (End-to-End Energy Efficiency) | SIDBI | `verification_required` | Check live circular | `https://www.sidbi.in` | Core programme verified on `sidbi.in`, but exact current loan caps/rates require portal circular check. |
| `SIDBI_GFS` | SIDBI Green Finance Scheme (GFS) | SIDBI | `verification_required` | Check live circular | `https://www.sidbi.in` | Umbrella green finance confirmed on `sidbi.in`; exact loan caps vary across summary pages and require live circular check. |
| `SIDBI_SPEED` | SIDBI SPEED | SIDBI | `verification_required` | Check live circular | `https://www.sidbi.in` | General brand-new machinery financing (not specifically green-incentivized); verify customer-tier limits. |
| `SIDBI_MISSION_EVOLVE` | SIDBI Mission EVOLVE | SIDBI | `verification_required` | Check live circular | `https://www.sidbi.in` | Current FY 2026-27 intake status, eligible asset classes, rates, and tenor caps require live portal verification. |
| `MoMSME_SCLCSS` | SCLCSS (SC/ST MSEs) | MoMSME / NSSH | `verification_required` | Revised guidelines ended `2026-03-31` | `https://sclcss.msme.gov.in` | FY 2026-27 extension order and `>=51%` SC/ST ownership criteria require portal verification. Includes eligible circular-economy machinery upgrades. |
| `MoMSME_CLCSS_GENERAL` | CLCSS (General Industrial) | MoMSME | `expired_inactive` | Closed `2020-03-31` | `https://msme.gov.in` | Retained explicitly to prevent stale 15% CLCSS subsidy claims on new projects. |

---

## Decimal Financing Simulator Methodology

`simulate_financing(...)` runs authoritatively in Python `Decimal`:
- **Separates assistance mechanisms**: `grant_inr`, `capital_subsidy_inr`, `interest_subvention_pct` (with `interest_subvention_years`), and debt principal.
- **Preserves total equipment capex**: Borrowing never hides or discounts the underlying `capex_inr`.
- **Prevents double counting across disbursement timing**:
  - `upfront`: reduces `loan_principal_inr` by `grant + subsidy + borrower_contribution`.
  - `reimbursement`: keeps full debt principal required initially (`grant + subsidy` credited at reimbursement year 1).
  - `annual_subvention`: applies subvention rebate only within `interest_subvention_years`, clamping effective rate at `>= 0.0%`.
- **Separates unlevered project vs levered borrower cash flows**: Keeps project net annual cash flow strictly distinct from Year 1 borrower cash flow after EMI & fees.
- **Zero-interest & validation guards**:
  - Exact acceptance fixture: `₹12,000`, `0%` annual rate, `12` months, `₹0` fees → `EMI = ₹1,000.00`, `total_repaid = ₹12,000.00`, `total_interest = ₹0.00`, `total_borrowing_cost = ₹0.00`.
  - Penny-balanced zero-interest rounding (`₹1,000 / 0% / 3 mo → closing balance ₹0.00`).
  - Strict HTTP `422` on non-integer / zero / negative tenure, negative capex/rate/fees, `grant + subsidy > capex`, or mismatched principal + equity.

> **Disclaimer**: CarbonKhata provides informational policy matching and illustrative `Decimal` cash-flow modeling only. It does not guarantee scheme eligibility, subsidy approval, or bank sanction. Always verify current circulars and lender terms directly with the responsible authority before making capital commitments.
