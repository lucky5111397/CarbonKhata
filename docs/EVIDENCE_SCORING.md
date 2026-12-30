# CarbonKhata — Evidence Quality, Scoring & Anomaly Detection

This document specifies the deterministic, pure-Python evidence quality, coverage ratio, 0–100 internal self-assessment scoring, lineage drilldown, and statistical anomaly detection methodology implemented in:

- Service: [`backend/app/services/data_quality_service.py`](../backend/app/services/data_quality_service.py) (pure `decimal.Decimal` + stdlib `statistics`, zero external dependencies, zero AI calls, zero DB mutations)
- Router: [`backend/app/routers/evidence.py`](../backend/app/routers/evidence.py) (mounted under `/api/evidence`)
- Persistence: `anomaly_reviews` table plus `expected_evidence_json` on `facilities` and `reporting_periods` (migration `0002_phase1_evidence_planning`)

> **Mandatory Non-Certification Disclaimer (verbatim in API output)**
>
> `"Internal self-assessment indicator only; not certification, verification, or external assurance."`

---

## 1. API Endpoints & Access Control

All `/api/evidence/*` routes are strictly supplier-facing; `buyer_reviewer` receives **HTTP 403**.

| Method & Path | Roles | CSRF | Purpose |
| :--- | :--- | :--- | :--- |
| `GET /api/evidence/summary?facility_id=...&period_id=...` | `owner`, `operator` | — | Coverage ratios, breakdowns, freshness, missing expected items, `self_assessment` (0–100 or `insufficient_information`), `next_inputs`, and `drilldown_ids`. |
| `GET /api/evidence/drilldown?facility_id=...&period_id=...&metric=...&record_id=...&include_excluded=false` | `owner`, `operator` | — | Authorized record metadata, document link/storage status, original/normalised quantities, conversion note, calculation formula, factor provenance (`verification_state`, `page_or_table`, `review_status`, `is_illustrative`), approval metadata, and ordered `ActivityRevision` history. Unknown `metric` returns `400`; out-of-scope `record_id` returns `404`. |
| `GET /api/evidence/alerts?facility_id=...&period_id=...&include_resolved=true` | `owner`, `operator` | — | Runs all statistical & data-hygiene checks across facility history, merging persisted `anomaly_reviews` states by deterministic `alert_key`. |
| `POST /api/evidence/alerts/{alert_key}/review` | `owner`, `operator` | Required | Body: `{ facility_id, period_id?, status: "open"\|"acknowledged"\|"resolved"\|"dismissed", reason? }`. Blank/empty `reason` for `resolved` or `dismissed` returns `422`. Unknown `alert_key` returns `404`. Upserts `anomaly_reviews` and logs `AuditEvent` (`evidence.anomaly_reviewed`). |
| `PUT /api/evidence/expectations` | **`owner` only** (`operator`/`buyer` → `403`) | Required | Body: `{ facility_id, period_id?, expected_evidence (list \| dict \| null), expected_version? }`. Validates categories, `min_docs >= 0`, and `min_records_by_category >= 1` (`422` on invalid); enforces optimistic `expected_version` (`409` on mismatch); updates `expected_evidence_json`; increments `version`; logs `AuditEvent` (`evidence.expectations_updated`). |

---

## 2. Canonical Breakdowns

Every summary separates counts across all records versus active (non-excluded) records:

- **`source_type`** (`source_type_all`, `source_type_active`): `document_extraction`, `csv_ledger`, `csv_stage`, `tally_xml`, `tally_csv`, `manual`, `voice_local`. Legacy records without `entry_method` are classified via `import_batches.source_type`, `document_id`, `import_batch_id`, or fallback `manual` (counted in `counts.source_type_inferred_count`).
- **`estimation_status`** (`estimation_status_all`, `estimation_status_active`): `measured`, `supplier_reported`, `estimated`, `unknown`.
- **`review_status`**: `approved`, `needs_review`, `draft`, `conflict`, `excluded`.
- **`duplicate_status`**: `unique`, `exact_duplicate`, `conflict`, `near_duplicate`, `excluded`.
- **Factor verification sub-counts** (for active calculation-eligible lines): `verified_primary_factor_count`, `supplier_epd_factor_count`, `org_custom_factor_count`, `unverified_factor_count`, `illustrative_factor_count`, `missing_factor_count`.
- **Expected evidence configuration**: `reporting_periods.expected_evidence_json` overrides `facilities.expected_evidence_json` when non-null. CarbonKhata **never** invents default expectations when neither is configured.

Allowed expected category tokens (with aliases): `electricity` (`grid`), `fuel` (`fuel_consumption` or `fuel_purchase`), `fuel_consumption`, `fuel_purchase`, `material` (`material_purchase`), `process_stage`, `waste`.

---

## 3. Coverage Ratios (Explicitly Separate)

Every coverage ratio returns `{ numerator, denominator, missing_penalty, ratio, ratio_exact, pct, formula, description }`:

| Key | Formula | Notes |
| :--- | :--- | :--- |
| `known_emissions_coverage` | `approved_unique_records_with_valid_approved_factor / active_calculation_eligible_records` | Carries `is_separate_from_period_completeness: true` and `covered_fuel_purchase_excluded_from_denominator`. Covers entered records only — **never** implies the full period is complete. |
| `document_backed_coverage` | `active_records_with_non_deleted_document_id / active_records` | Deleted documents (`storage_status == "deleted"`) do not count and are tracked in `deleted_document_references`. |
| `manual_coverage` | `(manual_records + voice_local_records) / active_records` | Also exposes `manual_only_count` and `voice_local_count`. |
| `estimated_coverage` | `active_records_with_estimation_status_estimated / active_records` | Tracks explicitly estimated active records. |
| `record_completeness` | `active_records_with_qty_and_unit_and_date_and_source_ref / active_records` | Explicit `quantity = 0` is **valid** (only `NULL` fails). |
| `approved_factor_coverage` | `active_calc_eligible_records_with_approved_non_illustrative_factor / active_calc_eligible_records` | Excludes `fuel_purchase` lines already covered by a linked `fuel_consumption` record; excludes stale snapshot matches on `conflict` or blank `quantity`/`unit`. |
| `period_expected_completeness` | `satisfied_expected_items / configured_expected_items` | Configured expected categories plus optional `min_docs > 0` check item. |

Freshness metrics report `as_of_date`, `latest_record_date`, `days_since_latest_record`, `latest_snapshot_at`, `days_since_latest_snapshot`, and `snapshot_id`.

---

## 4. Internal 0–100 Self-Assessment Indicator

### Component Weights (`SCORING_WEIGHTS`, sum = `100`)

| Component | Weight | Numerator | Denominator |
| :--- | ---: | :--- | :--- |
| `period_expected_completeness` | `25` | `expected_item_num` (satisfied categories + optional `min_docs`) | `expected_item_denom` |
| `document_backed_evidence` | `20` | `len(doc_backed_ids)` | `active_count + missing_record_slots` |
| `record_completeness` | `20` | `len(complete_ids)` | `active_count + missing_record_slots` |
| `approved_factor_coverage` | `20` | `len(approved_factor_ids)` | `calc_eligible_count + missing_record_slots` |
| `conflict_duplicate_cleanliness` | `15` | `len(clean_ids)` (not `conflict` and not `near_duplicate`) | `active_count + missing_record_slots` |
| **Total** | **`100`** | | |

All arithmetic runs in exact `decimal.Decimal`; displayed scores round to 2 decimal places (`ROUND_HALF_UP`) alongside full `score_exact`.

### Exact Formula

Let:

- $E_n$ = satisfied expected items (`expected_item_num`), $E_d$ = configured expected items (`expected_item_denom`)
- $A$ = active non-excluded record count (`active_count`)
- $C$ = calculation-eligible active record count (`calc_eligible_count`)
- $M$ = `missing_record_slots` $= \sum_{c \in \text{missing categories}} (\text{required\_min\_records}_c - \text{actual\_active\_records}_c)$

When sufficient data exists:

$$\text{Score} = 25 \cdot \frac{E_n}{E_d} + 20 \cdot \frac{D}{A + M} + 20 \cdot \frac{R}{A + M} + 20 \cdot \frac{F}{C + M} + 15 \cdot \frac{Q}{A + M}$$

where $D$ = document-backed active records, $R$ = complete active records, $F$ = calculation-eligible records with approved non-illustrative factors, and $Q$ = active records free of `conflict` and `near_duplicate` flags.

Status bands:
- `strong`: `score >= 85`
- `moderate`: `60 <= score < 85`
- `needs_attention`: `score < 60`
- `insufficient_information`: `score = null` (see guard below)

### Missing-Slot Monotonicity Proof

Suppose an expected category requires $r_c$ records and currently has $a_c$ active records with $1 \le a_c \le r_c$. If one active record belonging to that category is removed (even if it lacked a document, was incomplete, lacked an approved factor, or carried a conflict flag):

1. $A' = A - 1$, and because the deficit increases by 1, $M' = M + 1$.
2. Therefore the denominator $A' + M' = (A - 1) + (M + 1) = A + M$ is **invariant** (and likewise $C' + M' = C + M$ for a calculation-eligible record).
3. Every numerator $D, R, F, Q$ is a count of remaining active records, so $D' \le D$, $R' \le R$, $F' \le F$, $Q' \le Q$.
4. The first term $25 \cdot (E_n / E_d)$ can only stay equal or drop when $a_c$ falls below $r_c$.
5. Therefore $\text{Score}' \le \text{Score}$ **always holds** — removing a poor-quality expected record can never artificially raise the score.

If a removed record belonged to a category that already met or exceeded $r_c$, it reduces $A$ without adding to $M$; for missing expected records (`a_c < r_c`), the slot penalty holds strictly. Verified in `data_quality_service.py` offline checks (#71): dropping expected records produced strictly decreasing scores **`100.0 > 62.5 > 50.0`**.

### `insufficient_information` Guard

The indicator refuses to fabricate a score (`score: null`, `score_exact: null`, `status: "insufficient_information"`, every component `score: null`) whenever **any** of the following triggers:

- `expected_inventory_not_configured` — neither `period.expected_evidence_json` nor `facility.expected_evidence_json` is set.
- `expected_inventory_empty` — configured inventory has zero categories and no `min_docs > 0`.
- `no_active_records` — `active_count == 0`.

Even when `score` is `null`, `next_inputs` lists actionable EN/HI steps (configure expected evidence, add active records, supply missing categories, fill amount-only quantities, resolve conflicts, assign approved factors, replace unverified/illustrative factors, approve drafts).

---

## 5. Drilldown Lineage

`GET /api/evidence/summary` returns exact record ID arrays under `drilldown_ids`:

`known_emissions_coverage`, `document_backed_coverage`, `manual_coverage`, `estimated_coverage`, `record_completeness`, `incomplete_records`, `missing_quantity`, `missing_unit`, `missing_date`, `missing_source_ref`, `open_conflicts`, `near_duplicates`, `excluded_duplicates`, `approved_factor_coverage`, `unverified_factors`, `illustrative_factors`, `missing_factors`, `unapproved_records`, `deleted_document_references`.

When serving `/summary` and `/drilldown`, `evidence.py` enriches frozen `CalculationSnapshot.breakdown_json["line_lineage"]` factor entries with `FactorVersion.verification_state` (and `page_or_table` if absent) **without mutating stored snapshot values**, preferring org-scoped rows over global reference rows for matching `(code, version_tag)`.

---

## 6. Anomaly Detection Rules & Thresholds (`ANOMALY_RULES`)

Anomaly detection is read-only and never modifies activity records. All series are grouped strictly without mixing incompatible units.

### Configured Threshold Constants

| Constant | Value | Meaning |
| :--- | :--- | :--- |
| `mad_min_history` | `4` | Minimum prior periods required for rolling Median + MAD |
| `mad_modified_z_scale` | `0.6745` | Scale factor in $M = 0.6745 \cdot (x - \text{median}) / \text{MAD}$ |
| `mad_warning_threshold` | `3.5` | Warning when `\|M\| > 3.5` |
| `mad_critical_threshold` | `5.0` | Critical when `\|M\| > 5.0` |
| `iqr_multiplier` | `1.5` | IQR fence multiplier when `MAD == 0` and `IQR > 0` |
| `zero_spread_shift_ratio` | `0.50` | Relative shift warning threshold (`> 50%`) when `MAD == 0` and `IQR == 0` and `median != 0` |
| `repeated_value_min_periods` | `3` | Consecutive identical non-zero periods (`info`) |
| `repeated_value_warning_periods` | `4` | Consecutive identical non-zero periods (`warning`) |
| `production_jump_ratio` | `0.40` | Same-unit period-over-period production shift threshold (`> 40%`) |
| `flat_energy_ratio` | `0.10` | Electricity change (`< 10%`) noted alongside large production shift |
| `emissions_or_intensity_shift_ratio` | `0.35` | Total emissions or compatible-unit intensity shift threshold (`> 35%`) |
| `seasonal_min_months` | `12` | Below 12 prior periods attaches seasonal caveat; `>= 12` adds same-month median delta |
| `max_gap_span_months` | `36` | Maximum chronological span checked for missing monthly reporting periods |

### All 8 Detection Checks

1. **Duplicates & Cross-Source Duplicates** (`exact_duplicate` `info`, `near_duplicate` `warning`, `cross_source_duplicate` `warning`): flags active records matching period, kind, normalized activity, and normalized quantity/unit across multiple sources/batches/documents.
2. **Contradictory Quantities** (`contradictory_quantity`, `critical`): records in `conflict` status sharing an identity key with conflicting quantity or unit.
3. **Unit & Physical Quantity Anomalies** (`missing_physical_quantity` `warning`, `unit_anomaly` `warning`): `quantity IS NULL` (amount-only/blank), missing unit, unconvertible unit (never guesses density), or negative quantity on voucher types other than `credit_note`/`return`.
4. **Missing Monthly Periods & Recurring Bills** (`missing_monthly_period` `warning`, `missing_recurring_bill` `warning`): detects missing calendar months inside `<= 36`-month span, and missing `electricity`/`fuel_consumption` in a period once seen in `>= 2` prior periods.
5. **Statistical Series Outliers** (`statistical_outlier:<metric>` on `electricity_kwh`, `electricity_tariff_inr_per_kwh`, per-`(fuel, unit)`, per-`(material, unit)`):
   - Primary: Rolling Median + MAD modified Z-score ($M = 0.6745 (x - \text{med}) / \text{MAD}$); warning `|M| > 3.5`, critical `|M| > 5.0`.
   - Zero-MAD fallback: Decimal R-7 linear-interpolated IQR fence $[Q_1 - 1.5\cdot\text{IQR},\, Q_3 + 1.5\cdot\text{IQR}]$ (`warning`).
   - Zero-spread (`MAD == 0` and `IQR == 0`): skips division completely — emits `zero_spread_from_zero` (`info`) if `med == 0` and `x != 0`, or `zero_spread_relative_shift` (`warning`) if `|x - med| / |med| > 50%`.
   - Seasonality: `< 12` prior periods attaches EN/HI seasonal caveat; `>= 12` compares against same-month median when available.
6. **Repeated Identical Non-Zero Runs** (`repeated_identical_value:<series>`): `>= 3` consecutive identical non-zero periods (`info`), `>= 4` (`warning`).
7. **Production Output Mismatches** (`production_output_mismatch`, `warning`): `production_quantity == 0` with positive active energy, or same-unit `|Δ| > 40%` (adding context when electricity moved `< 10%`).
8. **Sharp Emissions & Intensity Shifts** (`emissions_shift`, `intensity_shift`, `warning`): `|Δ| > 35%` vs rolling median (when `>= 4` prior snapshots) or prior snapshot (when `1–3`), strictly comparing compatible `production_unit` for intensity.

---

## 7. Non-Accusatory Audit Workflow

Alerts are framed in neutral EN/HI review language (never accusing fraud or misconduct) and explicitly note that drops may result from missing bills or reporting corrections rather than physical reductions.

Review lifecycle stored in `anomaly_reviews` (unique per `(org_id, alert_key)`):

- `open` (default when no review row exists)
- `acknowledged` (reason optional)
- `resolved` (**non-empty reason required**, else HTTP `422`)
- `dismissed` (**non-empty reason required**, else HTTP `422`)

Every review persists `reviewed_by_user_id`, `reviewed_at`, and `reason`, and records an `AuditEvent` (`evidence.anomaly_reviewed`) without altering underlying `activity_records` or `calculation_snapshots`.
