# CarbonKhata — Optimization Methodology & Solver Contract

This document specifies the exact `Decimal` portfolio optimizer, independent verifier, planning modes, objectives, operational checklists, and scenario contract implemented in:

- Optimizer & Checklists: [`backend/app/services/optimizer_service.py`](../backend/app/services/optimizer_service.py) (pure Python stdlib, exact `decimal.Decimal` precision context `40`)
- Legacy-compatible wrapper: [`backend/app/services/circular_recommender.py`](../backend/app/services/circular_recommender.py)
- Router: [`backend/app/routers/planning.py`](../backend/app/routers/planning.py) (mounted under `/api/planning`)

---

## 1. Exact Branch-and-Bound Solver & Greedy Fallback

`optimize_portfolio(...)` evaluates every candidate option independently, resolves mandatory dependency closure, then runs an exact depth-first branch-and-bound search with **admissible optimistic bounds** (never prunes an optimal feasible solution):

- **Default limits**: `max_nodes = 250_000` (API allows `1..2_000_000`), `time_limit_ms = 1500` (API allows `10..10_000`). Time check runs every 256 nodes (`nodes_explored & 255 == 0`).
- **Branch ordering**: Options are sorted strategically by value-per-capex density (or payback for `shortest_payback`) to discover strong incumbents early.
- **Admissible pruning bounds**:
  - Target feasibility: prune when `cur_co2 + suf_pos_co2[i] < target_tco2e_reduction`.
  - `min_investment_for_target`: prune when `cur_spent > best_spent_val`.
  - `max_net_savings`: prune when `cur_net + suf_pos_net[i] < best_primary_val`.
  - `max_avoided_emissions`: prune when `cur_co2 + suf_pos_co2[i] < best_primary_val`.
  - `max_npv`: prune when `cur_npv + suf_pos_npv[i] < best_primary_val`.
  - `balanced_cost_carbon`: prune when `cur_bal + suf_pos_bal[i] < best_primary_val`.
  - `shortest_payback`: prune when `cur_net + suf_pos_net[i] <= 0` or `(cur_spent * 12) / (cur_net + suf_pos_net[i]) > best_primary_val` (for `cur_spent > 0`).
- **Greedy Fallback (`_greedy_fallback`)**: Invoked **only** when the exact search hits `max_nodes` or `time_limit_ms` (`timed_out = True`, `fallback_used = True`, `is_globally_optimal = False`). Picks the better of the best incumbent found before timeout and the greedy feasible portfolio:
  - Feasible solution found → `solver_status = "heuristic_fallback"`, `selection_method = "greedy_heuristic_fallback"`.
  - No feasible solution found → `solver_status = "timed_out"`, `selection_method = "timed_out"`.

---

## 2. Six Objectives & Deterministic Tie-Breaking

`_portfolio_score_key(...)` produces a comparison tuple where **smaller is strictly better**; `ids` is the sorted tuple of selected option IDs for total determinism:

| Objective | Primary Term | Tie-Breakers (in exact order) |
| :--- | :--- | :--- |
| `max_net_savings` | `-net` | `spent`, `-co2`, `-npv`, `ids` |
| `max_avoided_emissions` | `-co2` | `spent`, `-net`, `-npv`, `ids` |
| `min_investment_for_target` | `spent` (requires `target_tco2e_reduction > 0`) | `-co2`, `-net`, `-npv`, `ids` |
| `max_npv` | `-npv` | `spent`, `-co2`, `-net`, `ids` |
| `shortest_payback` | `(0, (spent * 12) / net)` if non-empty & `net > 0`; `(1, 0)` if non-empty & `net <= 0`; `(2, 0)` if empty | `spent`, `-net`, `-co2`, `ids` |
| `balanced_cost_carbon` | `-((1 - w) * (net / norm_net) + w * (co2 / norm_co2))` | `spent`, `-net`, `-co2`, `ids` |

For `balanced_cost_carbon`:
- `w = carbon_weight` clamped to `[0, 1]` (default `0.5`); `cost_weight = 1 - w`.
- `norm_net` = sum of `max(0, annual_net_savings_inr)` over eligible options (or `1` if zero).
- `norm_co2` = sum of `max(0, annual_avoided_tco2e)` over eligible options with known carbon (or `1` if zero).

---

## 3. Three Planning Modes

| Mode (`planning_mode`) | Exposure | Behavior |
| :--- | :--- | :--- |
| `zero_investment` | UI + API | Forces `budget_inr = 0`. Auto-inferred when `budget_inr == 0` and mode omitted. |
| `fixed_budget` | UI + API | Optimizes within `budget_inr`. Default mode when neither `budget_inr == 0` nor `target_tco2e_reduction > 0`. |
| `target_constraint` | **Backend API only** (no Buyer Target tab in Phase 1 UI) | Requires portfolio `total_annual_avoided_tco2e >= target_tco2e_reduction`. Auto-inferred when `target_tco2e_reduction > 0` and mode omitted. Empty portfolio returns `infeasible` when a positive target is active. |

---

## 4. Constraints Enforced

All constraints below are enforced both inside the branch-and-bound solver and re-checked by the independent verifier:

- **`budget_inr`** (including explicit `0`)
- **`baseline_annual_kwh`** (optional cap; explicit `0` respected; derived from period electricity bills annualized over month/period duration when `period_id` is supplied)
- **`target_tco2e_reduction`** (missing carbon data on ineligible options when known options cannot reach target returns `missing_data`, not false `infeasible`)
- **`is_mandatory`** (transitive prerequisite closure via `depends_on`)
- **`depends_on`** (handles forward, out-of-order, and cyclic dependencies safely; leaf checks full closure)
- **`mutually_exclusive_group`** (at most one option per group)
- **`overlap_group`** (prevents double-counting overlapping savings; `overlap_mode="disallow_multiple"` default, optional `"allow_all_unmodeled"`)
- **`compatibility_group`** parsed grammar:
  - `conflict:<group>` — at most one option carrying `conflict:<group>`
  - `requires:<tag>` — requires at least one selected option matching ID or plain `<tag>` / `<family>:<variant>`
  - `<family>:<variant>` — selected options sharing `<family>` must share the same `<variant>`
  - `<tag>` — plain informational tag referenced by `requires:<tag>`
- **`resource_caps_json` / `resource_caps`** — multi-dimensional non-negative Decimal resource limits (`sum(used[k]) <= cap[k]`)
- **`lead_time_days` / `max_lead_time_days`**
- **`deadline_date` / `max_deadline_date`** (plus `reference_date` feasibility check: `lead_time_days <= (deadline_date - reference_date).days`)
- **`downtime_hours` / `max_downtime_hours`** (portfolio sum `<= max_downtime_hours`)
- **`payback_ceiling_months` / `max_payback_months`** (per-option option ceiling + portfolio blended payback ceiling)
- **`production_impact` / `max_production_impact`** (ranked `none/zero=0`, `minimal/low=1`, `medium/moderate=2`, `high=3`, `severe=4`)

---

## 5. Data Honesty & Financial-vs-Carbon Separation

- **`null` vs `0` capex (`upfront_cost_inr`)**: `None` means *unknown investment cost* and is **never** coerced to `0` (persisted as SQL `NULL`, rejected as `missing_inputs`, displayed as `—`). Explicit `0` capex is allowed and coexists with `annual_extra_cost_inr`. `PATCH /api/planning/options/{id}` uses `model_fields_set` so explicit `null` clears back to unknown.
- **Non-electricity action independence**: An electricity emission factor is **never** required for actions using only `avoided_fuel_json`, `avoided_material_json`, or `annual_direct_savings_inr`. `POST /api/planning/optimize` requires a tariff only when the portfolio is empty or contains an electricity-saving option without its own `tariff_inr_per_kwh`.
- **Financial-vs-carbon separation**: If an option has complete financial inputs but lacks an emission factor, full financial metrics (`annual_gross_savings_inr`, `annual_net_savings_inr`, `simple_payback_months`, `simple_annual_return_pct`, `npv_inr`, `irr_pct`/`irr_status`) are **still computed and returned**, with `annual_avoided_tco2e = None` and `carbon_status = "missing_factor"`. Missing carbon factors only exclude the option when a carbon-dependent objective (`max_avoided_emissions`, `min_investment_for_target`, `balanced_cost_carbon`) or positive `target_tco2e_reduction` is active.
- **ToD tariff shifting = `0` physical carbon**: Options with `is_tariff_shift_only=True` produce strictly **`0`** physical carbon reduction (`carbon_status = "tariff_shift_zero_carbon"`) unless verified time-band grid emission factors are separately supplied.
- **NPV & guarded IRR**:
  - `NPV = sum(cf_t / (1 + r)^t for t=1..N) - upfront_cost` (40-digit `Decimal` precision).
  - `IRR` runs guarded bisection on `[-0.99, 10.0]` (`120` iterations, `tol = 0.000001`) **only** when cash flows have exactly one sign change. Statuses: `ok`, `missing_inputs`, `undefined`, `multiple_roots`, `no_convergence`.

---

## 6. Independent `Decimal` Verifier (`verify_portfolio`)

After the solver finishes, `verify_portfolio(...)` independently recomputes from scratch in `Decimal`:

- `total_upfront_cost_inr`, `remaining_budget_inr`, `total_annual_gross_savings_inr`, `total_annual_extra_cost_inr`, `total_annual_net_savings_inr`, `total_annual_kwh_avoided`, `total_annual_avoided_tco2e` (`null` if `missing_carbon_count > 0`), `total_npv_inr`, `blended_payback_months`, multi-year cash-flow `portfolio_irr_pct` / `portfolio_irr_status`, `total_downtime_hours`, and `resource_usage`.
- Re-validates every active constraint (budget, baseline kWh, target CO₂e, downtime, payback ceiling, resource caps, mandatory options, `depends_on`, `mutually_exclusive_group`, `overlap_group`, `compatibility_group`, lead time, deadline, production impact) plus `financial_reconciliation` (`gross - extra == net`).
- Response exposes `verifier_passed` (`bool`) and full `verification: { passed, checks[], violations[], recomputed }`.

---

## 7. Actual `solver_status` & `is_globally_optimal` Response Contract

| Field | Values / Meaning |
| :--- | :--- |
| `solver_status` | `"optimal"` · `"infeasible"` · `"missing_data"` · `"heuristic_fallback"` · `"timed_out"` |
| `is_globally_optimal` | `True` **only** when exact search completes cleanly (`optimal` or proven `infeasible`); `False` on `missing_data`, `heuristic_fallback`, or `timed_out` |
| `selection_method` | `"exact_branch_and_bound"` · `"greedy_heuristic_fallback"` · `"missing_data"` · `"timed_out"` |
| `fallback_used` | `True` if exact search hit node/time cap and invoked greedy fallback |
| `timed_out` | `True` if node or wall-clock limit stopped branch-and-bound |
| `runtime_ms` | Measured solver wall-clock time in milliseconds |
| `nodes_explored` | Exact number of B&B DFS nodes visited |
| `chosen_actions` | Full evaluated option dicts selected in the portfolio |
| `rejected_actions` | Every excluded option with `reason_codes[]`, `reasons[]`, and `missing_fields[]` |
| `constraints_applied` | Human-readable list of active constraints |
| `verifier_passed` / `verification` | Independent `Decimal` audit result |
| `checklists` | 9 structured operational checklists (when `include_checklists=True`) |

---

## 8. Nine Zero-Investment Operational Checklists (`GET /api/planning/checklists`)

Accessible to `owner` and `operator` (`buyer_reviewer` → `403`). Every item sets `physical_savings: null` and `net_savings_inr: null` when site inputs are missing — **never** infers machine loads from monthly bills, **never** invents percentage savings, and **never** compromises safety, ventilation, maintenance, quality, or required production.

| # | ID | Title (EN) | Category | Carbon Impact Default |
| ---: | :--- | :--- | :--- | :--- |
| 1 | `chk_idle_loads` | Idle Loads & Standby Equipment | `operational` | `null` (measured evidence required) |
| 2 | `chk_running_hours_lighting` | Unnecessary Running Hours & Lighting | `operational` | `null` (measured evidence required) |
| 3 | `chk_production_scheduling` | Production Scheduling & Batching | `operational` | `null` (measured evidence required) |
| 4 | `chk_planned_shutdowns` | Planned Shift & Weekend Shutdowns | `operational` | `null` (measured evidence required) |
| 5 | `chk_equipment_utilisation` | Equipment Utilisation & Sequencing | `operational` | `null` (measured evidence required) |
| 6 | `chk_compressor_leakage` | Compressed Air Leakage Inspection | `maintenance` | `null` (pressure-drop / ultrasonic test required) |
| 7 | `chk_fuel_material_waste` | Avoidable Fuel & Material Waste | `operational` | `null` (measured scrap/loss required) |
| 8 | `chk_billing_inefficiency` | Electricity Billing Inefficiency Review | `billing` | `null` (cost savings kept separate from physical CO₂e) |
| 9 | `chk_time_of_day_shifting` | Time-of-Day (ToD) Load Shifting | `billing` | **`0.0` tCO₂e** (`is_tariff_shift_only: true` — tariff shift alone gives `0` physical carbon reduction) |
