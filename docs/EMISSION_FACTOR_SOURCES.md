# CarbonKhata — Emission Factor Sources & `CALC-06` Audit

This document records the authoritative Phase 1 emission factor audit implemented in:

- Registry: [`backend/app/services/factor_registry.py`](../backend/app/services/factor_registry.py)
- Router: [`backend/app/routers/factors.py`](../backend/app/routers/factors.py)
- Database schema: `factor_versions` (extended in `0002_phase1_evidence_planning` with `page_or_table`, `original_unit`, `conversion_factor`, `conversion_note`, `methodology`, `verification_state`, `biogenic_co2_memo_per_unit`)

---

## 1. Strict Provenance Principles

1. **Publication vs. Applicability vs. Owner Approval** are kept strictly separate:
   - **Publication metadata** (`publication`, `authority`, `source_citation`, `source_url`, `page_or_table`, `effective_from`, `effective_to`, `original_unit`, `conversion_factor`, `conversion_note`, `methodology`, `ghg_basis`, `biogenic_co2_memo_per_unit`).
   - **Verification & Applicability** (`verification_state`: `verified_primary` | `reference_unverified` | `illustrative` | `supplier_epd` | `org_custom` | `unverified`; `applicability_status`: `india_primary_national` | `india_primary_project_baseline` | `foreign_proxy_uk` | `global_benchmark_epd_preferred` | `demo_sandbox_only` | `legacy_preset_unverified` | `structural_zero` | `org_custom` | `supplier_epd`).
   - **Owner approval** (`review_status`: `draft` | `pending_review` | `approved` | `rejected` | `deprecated` / `retired` | `reference_unverified` | `illustrative_demo`).
2. **Never auto-applied**: `VERIFIED_PUBLISHED_REFERENCE_FACTORS` (25 entries) and `REFERENCE_PRESET_FACTORS` (31 entries) are **never** automatically applied to real organisation calculations. Owners must explicitly adopt a factor as a `draft`, verify applicability, and approve it via `PATCH /api/factors/{factor_id}/review`.
3. **Verbatim URLs ONLY**: Only exact official URLs returned verbatim during audit are stored. Entries without a verbatim deep URL (worldsteel, IAI, LCA literature, `needs_verification` items) keep `source_url=None`.
   - Central Electricity Authority (CEA), India: [`https://cea.nic.in/cdm-co2-baseline-database`](https://cea.nic.in/cdm-co2-baseline-database)
   - UK DESNZ GHG Conversion Factors 2025: [`https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2025`](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2025)
   - India Ministry of Steel (Green Steel Taxonomy guidance only): [`https://steel.gov.in`](https://steel.gov.in)
4. **Tier separation**:
   - `DEMO_V1_FACTORS` (3 entries: `electricity=0.70`, `diesel=2.60`, `purchased_steel=1.80`, `verification_state="illustrative"`, `applicability_status="demo_sandbox_only"`) are exposed **only** inside isolated `is_demo_sandbox=True` organisations and are blocked from adoption (`HTTP 400`).
   - `REFERENCE_PRESET_FACTORS` (31 legacy entries carried from upstream) are normalized to `verification_state="reference_unverified"`, `applicability_status="legacy_preset_unverified"`, `is_illustrative=True` — **except** `ref_fuel_none` (`0.0`, `org_custom`, `structural_zero`, `approved`).
   - `VERIFIED_PUBLISHED_REFERENCE_FACTORS` (25 adoptable entries) keep `review_status="reference_unverified"` until explicitly adopted and approved.
5. **Non-shadowing & immutability**: `resolve_factor()` ranks `approved` strictly ahead of `illustrative_demo`, `reference_unverified`, `pending_review`, and `draft`. Once a `(code, version_tag)` is referenced in any `CalculationSnapshot`, it becomes immutable (`HTTP 409` on any review transition except `retired`). Ratio unit inputs (`"kg CO2e/kWh"`, `"kg CO₂e / L"`) are normalized to bare activity units without altering numeric values.

---

## 2. Key Corrections & `CALC-06` Resolutions

1. **Natural gas (`desnz_2025_natural_gas_m3`) corrected**: Earlier note `2.01574 kg CO₂e/m³` came from **DEFRA/BEIS 2022**. Updated to **UK DESNZ 2025 `2.06672 kg CO₂e/m³`** (`CO₂: 2.06270`, `CH₄: 0.00307`, `N₂O: 0.00095`).
   - **`CALC-06` resolved**: Legacy doc figure **`2.75 kg CO₂/kg`** is the **stoichiometric mass-based** factor for pure methane (`CH₄`, `75% C × 44/12`), whereas legacy preset **`2.05 kg CO₂e/m³`** is **volumetric** (aligning closely with DESNZ 2025 `2.06672 kg CO₂e/m³`). Prefer supplier GCV/NCV kWh basis when billed.
2. **LPG mass (`desnz_2025_lpg_kg`) corrected**: Earlier `2.93518` was **CO₂-only** (`2,935.18 kg CO₂/tonne`). Updated to **total CO₂e `2.93936 kg CO₂e/kg`** (`2,939.36 kg CO₂e/tonne`).
3. **Biomass (`desnz_2025_wood_pellets_kg`) `CALC-06` resolved**: Scope 1 biomass combustion includes **CH₄ + N₂O only** = **`0.05519 kg CO₂e/kg`** (`55.19389 kg CO₂e/tonne`, aligning with legacy doc `~0.05` vs unverified preset `0.08`). Direct **biogenic CO₂ memo** = **`1.67718 kg CO₂/kg`** (`1,677.18 kg CO₂/tonne`), stored in `factor_versions.biogenic_co2_memo_per_unit` and reported separately **Outside of Scopes** per GHG Protocol Corporate Standard and IPCC 2006/2019 Refinement. Upstream WTT Scope 3 (`~177 kg CO₂e/t`) is separate.
4. **CEA single synchronized national grid vs. legacy regional presets**: India operates a single synchronized national grid in CEA v20–v22 (no West/North/South/East split). Legacy regional presets (`INDIA_WEST=0.81`, `INDIA_NORTH=0.84`, `INDIA_SOUTH=0.72`, `INDIA_EAST=0.95`) remain unverified presets; CEA v22.0 national weighted average is **`0.675 tCO₂/MWh`** (CO₂-only, excludes CH₄/N₂O).
5. **Water precision caveat**: `desnz_2025_water_supply_m3` (`0.19130 kg CO₂e/m³`) is preferred over `desnz_2025_water_supply_kg` (`0.0001913 kg CO₂e/kg`) because `Numeric(18,6)` DB storage rounds `0.0001913` to `0.000191`.
6. **Recycling boundary caveat**: Legacy preset `ref_waste_recycled_offsite = 0.09 kg CO₂e/kg` is ~19× higher than DESNZ 2025 transport + MRF sorting cut-off overhead (`0.00465 kg CO₂e/kg`, excluding avoided virgin burden credits).
7. **Incineration boundary warning**: `desnz_2025_waste_ci_incineration_er_kg` (`0.004686 kg CO₂e/kg`) covers incineration **with energy recovery** only; direct unrecovered combustion / open burning is much higher (legacy preset `1.85 kg CO₂e/kg` unverified).

---

## 3. Adoptable Published Reference Factors (25 Entries)

All 25 entries below reside in `VERIFIED_PUBLISHED_REFERENCE_FACTORS` with `review_status="reference_unverified"`.

| # | Code | Activity (Scope / Cat.) | Value & Unit | Orig. Unit / Conv. | GHG Basis | `verification_state` | `applicability_status` | Verbatim URL |
| ---: | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | `cea_v22_india_grid_wa` | `electricity` (S2 / grid) | `0.675` / `kWh` | `tCO2/MWh` × `1` | CO₂-only (incl. RES; FY25–26, Aug 2026) | `verified_primary` | `india_primary_national` | [CEA](https://cea.nic.in/cdm-co2-baseline-database) |
| 2 | `cea_v22_india_grid_cm` | `electricity_combined_margin` (S2 / grid) | `0.705` / `kWh` | `tCO2/MWh` × `1` | CO₂-only (50:50 CM; OM `0.963`, BM `0.446`; project baseline only) | `verified_primary` | `india_primary_project_baseline` | [CEA](https://cea.nic.in/cdm-co2-baseline-database) |
| 3 | `cea_v21_india_grid_wa` | `electricity` (S2 / grid) | `0.710` / `kWh` | `tCO2/MWh` × `1` | CO₂-only (FY24–25; OM `0.961`, BM `0.512`, CM `0.736`) | `verified_primary` | `india_primary_national` | [CEA](https://cea.nic.in/cdm-co2-baseline-database) |
| 4 | `cea_v20_india_grid_wa` | `electricity` (S2 / grid) | `0.727` / `kWh` | `tCO2/MWh` × `1` | CO₂-only (FY23–24; secondary cites `0.727` & `0.716` — verify workbook) | `reference_unverified` | `india_primary_national` | [CEA](https://cea.nic.in/cdm-co2-baseline-database) |
| 5 | `desnz_2025_diesel_l` | `diesel` (S1 / fuel) | `2.66155` / `L` | `L` × `1` | CO₂e (100% mineral; CO₂+CH₄+N₂O) | `verified_primary` | `foreign_proxy_uk` | [DESNZ 2025](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2025) |
| 6 | `desnz_2025_diesel_kg` | `diesel` (S1 / fuel) | `3.203911` / `kg` | `tonne` × `0.001` | CO₂e (`3,203.91143 kg/t`, 100% mineral) | `verified_primary` | `foreign_proxy_uk` | [DESNZ 2025](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2025) |
| 7 | `desnz_2025_petrol_l` | `petrol` (S1 / fuel) | `2.33984` / `L` | `L` × `1` | CO₂e (100% mineral; bio-blend note `2.06916/L`; India E10/E20 caveat) | `verified_primary` | `foreign_proxy_uk` | [DESNZ 2025](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2025) |
| 8 | `desnz_2025_petrol_kg` | `petrol` (S1 / fuel) | `3.15408` / `kg` | `tonne` × `0.001` | CO₂e (`3,154.08 kg/t`, 100% mineral) | `verified_primary` | `foreign_proxy_uk` | [DESNZ 2025](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2025) |
| 9 | `desnz_2025_natural_gas_m3` | `natural_gas` (S1 / fuel) | `2.06672` / `m3` | `m3` × `1` | CO₂e (CO₂ `2.06270` + CH₄ `0.00307` + N₂O `0.00095`; fixed from 2022 `2.01574`) | `verified_primary` | `foreign_proxy_uk` | [DESNZ 2025](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2025) |
| 10 | `desnz_2025_coal_industrial_kg` | `coal` (S1 / fuel) | `2.39529` / `kg` | `tonne` × `0.001` | CO₂e (`2,395.28994 kg/t`; IN high-ash NCV caveat) | `verified_primary` | `foreign_proxy_uk` | [DESNZ 2025](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2025) |
| 11 | `desnz_2025_lpg_kg` | `lpg` (S1 / fuel) | `2.93936` / `kg` | `tonne` × `0.001` | CO₂e (`2,939.36 kg/t`; CO₂-only was `2,935.18`) | `verified_primary` | `foreign_proxy_uk` | [DESNZ 2025](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2025) |
| 12 | `desnz_2025_lpg_l` | `lpg` (S1 / fuel) | `1.55713` / `L` | `L` × `1` | CO₂e | `verified_primary` | `foreign_proxy_uk` | [DESNZ 2025](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2025) |
| 13 | `desnz_2025_fuel_oil_l` | `furnace_oil` (S1 / fuel) | `3.17492` / `L` | `L` × `1` | CO₂e | `verified_primary` | `foreign_proxy_uk` | [DESNZ 2025](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2025) |
| 14 | `desnz_2025_fuel_oil_kg` | `furnace_oil` (S1 / fuel) | `3.22889` / `kg` | `tonne` × `0.001` | CO₂e (`3,228.89019 kg/t`) | `verified_primary` | `foreign_proxy_uk` | [DESNZ 2025](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2025) |
| 15 | `desnz_2025_wood_pellets_kg` | `biomass` (S1 / fuel) | `0.05519` / `kg` | `tonne` × `0.001` | CO₂e CH₄+N₂O only + memo **`1.67718 kg CO₂/kg`** | `verified_primary` | `foreign_proxy_uk` | [DESNZ 2025](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2025) |
| 16 | `desnz_2025_water_supply_m3` | `process_water` (S3 / water) | `0.19130` / `m3` | `m3` × `1` | CO₂e (S3 Cat 1 mains water supply; preferred over kg) | `verified_primary` | `foreign_proxy_uk` | [DESNZ 2025](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2025) |
| 17 | `desnz_2025_water_supply_kg` | `process_water` (S3 / water) | `0.0001913` / `kg` | `m3` × `0.001` | CO₂e (`Numeric(18,6)` rounds to `0.000191`) | `verified_primary` | `foreign_proxy_uk` | [DESNZ 2025](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2025) |
| 18 | `desnz_2025_wastewater_treatment_m3` | `discharged` (S3 / waste) | `0.17088` / `m3` | `m3` × `1` | CO₂e (UK mains sewage return ONLY; not high-COD ETP) | `verified_primary` | `foreign_proxy_uk` | [DESNZ 2025](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2025) |
| 19 | `worldsteel_2025_bf_bof_co2e` | `virgin_steel` (S3 / material) | `2.65` / `kg` | `tCO2e/t` × `1` | CO₂e expanded GHG (CO₂-only: `2.38`; 2024 restated `2.60`) | `reference_unverified` | `global_benchmark_epd_preferred` | `None` |
| 20 | `worldsteel_2025_scrap_eaf_co2e` | `scrap_steel` (S3 / material) | `0.76` / `kg` | `tCO2e/t` × `1` | CO₂e expanded GHG (CO₂-only: `0.73`) | `reference_unverified` | `global_benchmark_epd_preferred` | `None` |
| 21 | `worldsteel_2025_dri_eaf_co2e` | `dri_eaf_steel` (S3 / material) | `1.67` / `kg` | `tCO2e/t` × `1` | CO₂e expanded GHG (CO₂-only: `1.47`) | `reference_unverified` | `global_benchmark_epd_preferred` | `None` |
| 22 | `worldsteel_2025_global_avg_co2e` | `purchased_steel` (S3 / material) | `2.17` / `kg` | `tCO2e/t` × `1` | CO₂e expanded GHG (CO₂-only: `1.95`) | `reference_unverified` | `global_benchmark_epd_preferred` | `None` |
| 23 | `desnz_2025_waste_ci_landfill_kg` | `landfill` (S3 / waste) | `0.520533` / `kg` | `tonne` × `0.001` | CO₂e (`520.5327 kg/t` mixed C&I landfill) | `verified_primary` | `foreign_proxy_uk` | [DESNZ 2025](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2025) |
| 24 | `desnz_2025_waste_ci_incineration_er_kg` | `incinerated` (S3 / waste) | `0.004686` / `kg` | `tonne` × `0.001` | CO₂e net **with energy recovery only** (`4.68568 kg/t`) | `verified_primary` | `foreign_proxy_uk` | [DESNZ 2025](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2025) |
| 25 | `desnz_2025_waste_recycling_closed_loop_kg` | `recycled_offsite` (S3 / waste) | `0.00465` / `kg` | `tonne` × `0.001` | CO₂e transport + MRF sorting (`1.64 kg/t` sorting, no avoided credit) | `verified_primary` | `foreign_proxy_uk` | [DESNZ 2025](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2025) |

---

## 4. Audit Guidance Items (`GET /api/factors/audit-guidance`, 15 Items)

No single fabricated emission factor is inserted for any item below:

| # | Topic | Status | Authority | Range / Threshold / Summary | Verbatim URL |
| ---: | :--- | :--- | :--- | :--- | :--- |
| 1 | `india_green_steel_taxonomy` | `threshold_benchmark_not_factor` | Ministry of Steel, India (Dec 2024) | `<2.2 tCO₂e/tfs` Green Steel; 5-star `<=1.6`, 4-star `>1.6–2.0`, 3-star `>2.0–2.2` (nodal agency NISST). Rating threshold, not a factor. | [steel.gov.in](https://steel.gov.in) |
| 2 | `cea_national_vs_legacy_regional_grids` | `verified_caveat` | Central Electricity Authority (CEA), India | Single synchronized national grid (`v22.0: 0.675`, `v21.0: 0.710`, `v20.0: 0.727/0.716` caveat); legacy regional presets unverified. | [CEA](https://cea.nic.in/cdm-co2-baseline-database) |
| 3 | `calc_06_natural_gas_2_05_vs_2_75` | `resolved` | UK DESNZ 2025 / stoichiometry | `2.75 kg CO₂/kg` = pure CH₄ mass basis; `2.05 kg CO₂e/m³` aligns with volumetric DESNZ 2025 `2.06672 kg CO₂e/m³`. | [DESNZ 2025](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2025) |
| 4 | `calc_06_biomass_0_08_vs_0_05` | `resolved` | GHG Protocol / IPCC 2006 & 2019 / DESNZ 2025 | Scope 1 CH₄+N₂O only (`0.05519 kg CO₂e/kg` vs doc `~0.05` / preset `0.08`); biogenic CO₂ `1.67718 kg CO₂/kg` memo outside Scope 1. | [DESNZ 2025](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2025) |
| 5 | `indian_coal_ncv_caveat` | `supplier_test_recommended` | CEA User Guide / India NATCOM / GHG Platform India | High-ash domestic thermal coal (30–45% ash); CEA GCV `90.6 kg CO₂/GJ`, oxidation `0.98`, non-coking NCV `~17.09 TJ/kt` (`19.6 GJ/t`). Supplier lab GCV/NCV test preferred over UK proxy. | [CEA](https://cea.nic.in/cdm-co2-baseline-database) |
| 6 | `aluminium_primary_and_recycled` | `RANGE_ONLY / supplier_epd_required` | International Aluminium Institute (IAI) | `14.4 - 14.8 kg CO₂e/kg` primary global avg (recycled ~90–95% lower). Electrolysis (`~11.2–12.8`) driven by smelter power mix; EPD required. | `None` |
| 7 | `packaging_cardboard` | `RANGE_ONLY / supplier_epd_required` | UK DESNZ 2025 Material use | `1.05 - 1.07` (closed-loop recycled) to `1.15 - 1.20+` (virgin) `kg CO₂e/kg`; exact row not verified verbatim. | [DESNZ 2025](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2025) |
| 8 | `raw_cotton` | `RANGE_ONLY / supplier_epd_required` | LCA / textile industry literature | `1.5 - 7.0 kg CO₂e/kg` (`1.8–3.5` field-to-gin; higher incl. spinning/dyeing). | `None` |
| 9 | `polyester_virgin_and_recycled` | `RANGE_ONLY / supplier_epd_required` | LCA / chemical industry literature | `3.5 - 7.0` (virgin) / `1.5 - 3.0` (rPET recycled) `kg CO₂e/kg`. | `None` |
| 10 | `raw_milk` | `RANGE_ONLY / supplier_epd_required` | Dairy LCA literature (farm-gate) | `0.9 - 2.5 kg CO₂e/kg` (driven by enteric CH₄, feed mix, yield). | `None` |
| 11 | `cement` | `RANGE_ONLY / supplier_epd_required` | Cement LCA / EPD literature | `0.80 - 0.93` (CEM I) / `0.45 - 0.65` (blended CEM II–IV) `kg CO₂e/kg`; driven by clinker ratio. | `None` |
| 12 | `pig_iron` | `RANGE_ONLY / supplier_epd_required` | worldsteel / industry LCA literature | `1.4 - 2.2 kg CO₂e/kg` (BF-BOF typically `1.6–2.1`). | `None` |
| 13 | `caustic_soda_reactive_dye_organic_solvents` | `needs_verification` | `None` | Primary authoritative published source could not be verified verbatim; supplier SDS/EPD required. | `None` |
| 14 | `waste_vented` | `needs_verification` | `None` | No universal venting factor exists; depends on gas species (CO₂, CH₄, VOC/solvent) and GWP basis. | `None` |
| 15 | `waste_discharged_high_cod_effluent` | `needs_verification` | UK DESNZ 2025 (mains return only) | DESNZ `0.17088 kg CO₂e/m³` covers UK mains sewage only; industrial ETP / untreated high-COD effluent requires IPCC wastewater CH₄ methodology. | [DESNZ 2025](https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2025) |

---

## 5. Adoption & Factor Registry API

| Endpoint | Role / CSRF | Behavior |
| :--- | :--- | :--- |
| `GET /api/factors/` | `owner`, `operator` | Lists org DB factors, `DEMO_V1_FACTORS` (demo sandbox orgs only), `VERIFIED_PUBLISHED_REFERENCE_FACTORS` (`tier="published_reference"`), and `REFERENCE_PRESET_FACTORS` (`tier="reference"`). Supports filters: `scope`, `category`, `geography`, `review_status`, `verification_state`, `is_illustrative`. |
| `GET /api/factors/audit-guidance` | `owner`, `operator` | Returns the 15 `FACTOR_AUDIT_GUIDANCE` items. |
| `POST /api/factors/` | `owner` + CSRF | Creates an org-scoped `draft` factor persisting all provenance metadata. Validates `conversion_factor > 0`, `biogenic_co2_memo_per_unit >= 0`, `verification_state` enum, and ratio unit normalization. Duplicate `(code, version_tag)` returns `409`. |
| `POST /api/factors/import` | `owner` + CSRF | Bulk imports org-scoped `draft` factors; returns `{ created_count, imported_count, skipped, factors }` (`created_count == imported_count`). |
| `POST /api/factors/adopt-reference` | `owner` + CSRF | Body: `{ code, version_tag?, custom_code?, custom_version_tag?, effective_from?, effective_to? }`. Copies a `VERIFIED_PUBLISHED_REFERENCE_FACTORS` or `REFERENCE_PRESET_FACTORS` entry into an org-scoped **`draft`** row (`requires_owner_approval: true`). Rejects `DEMO_V1_FACTORS` (`400`), unknown code (`404`), duplicate `(org_id, code, version_tag)` (`409`). Preserves `is_illustrative=False` **only** for entries in `VERIFIED_PUBLISHED_REFERENCE_FACTORS` and keeps `applicability_status` (e.g., `foreign_proxy_uk`) visible. Logs `AuditEvent` (`factor.adopted_reference`). |
| `PATCH /api/factors/{factor_id}/review` | `owner` + CSRF | Transitions `review_status` (`approved`, `retired`, etc.). Once referenced by a `CalculationSnapshot`, factor is immutable (`409` for any transition other than `retired`). |
