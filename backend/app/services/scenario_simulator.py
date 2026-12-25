"""Decimal-safe scenario simulator & sensitivity runner.

Fixes CALC-06 by resolving the electricity grid emission factor from the
versioned ``factor_registry`` (or accepting an explicit override) instead of
hardcoding a regional constant. Labels all simulated outputs ``projected``.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Sequence

from ..models.schemas import (
    CircularIntervention,
    SimulationRequest,
    SimulationResult,
)
from .circular_recommender import (
    DEFAULT_DISCOUNT_RATE,
    DEFAULT_LIFETIME_YEARS,
    evaluate_upgrade_options,
    generate_recommendations,
)
from .emission_engine import round_decimal, run_audit, to_decimal
from .factor_registry import REFERENCE_PRESET_FACTORS, resolve_factor

_ZERO = Decimal("0")
_TWELVE = Decimal("12")
_HUNDRED = Decimal("100")
_THOUSAND = Decimal("1000")
_MAX_REDUCTION_RATIO = Decimal("0.95")


def _resolve_grid_factor(
    grid_region: str,
    explicit_override: Optional[Any],
) -> Decimal:
    if explicit_override is not None:
        val = to_decimal(explicit_override)
        if val is not None and val >= _ZERO:
            return val
    entry = resolve_factor(
        grid_region or "INDIA_WEST",
        category="grid",
        factors=REFERENCE_PRESET_FACTORS,
        raise_on_missing=False,
    )
    if entry is not None:
        return entry.value
    fallback = resolve_factor(
        "INDIA_WEST",
        category="grid",
        factors=REFERENCE_PRESET_FACTORS,
        raise_on_missing=True,
    )
    assert fallback is not None
    return fallback.value


def _round_step(val: Decimal, step: Decimal) -> Decimal:
    if step <= _ZERO:
        return val
    return (val / step).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * step


def run_simulation(
    sim_req: SimulationRequest,
    *,
    electricity_factor_kg_per_kwh: Optional[Any] = None,
    tariff_inr_per_kwh: Optional[Any] = None,
) -> SimulationResult:
    """Runs intervention + slider scenario simulation with Decimal arithmetic."""
    baseline_result = run_audit(sim_req.audit_input)
    baseline_tonnes = to_decimal(baseline_result.total_emissions_co2e_tonnes) or _ZERO
    baseline_circ = to_decimal(baseline_result.circularity_index) or _ZERO

    grid_factor = _resolve_grid_factor(
        sim_req.audit_input.grid_region, electricity_factor_kg_per_kwh
    )
    tariff_dec = to_decimal(tariff_inr_per_kwh) or Decimal("8.20")

    all_recommendations = generate_recommendations(
        sim_req.audit_input,
        baseline_result,
        tariff_rate_inr_per_kwh=tariff_dec,
    )
    applied_interventions: List[CircularIntervention] = [
        rec for rec in all_recommendations if rec.id in sim_req.active_intervention_ids
    ]

    # 1. Selected circular interventions
    int_annual_co2_saved = sum(
        (to_decimal(r.annual_co2_reduction_tonnes) or _ZERO) for r in applied_interventions
    )
    int_capex = sum(
        (to_decimal(r.estimated_capex_inr) or _ZERO) for r in applied_interventions
    )
    int_annual_savings = sum(
        (to_decimal(r.annual_opex_savings_inr) or _ZERO) for r in applied_interventions
    )

    # 2. Solar PV offset (uses resolved grid_region factor — fixes CALC-06)
    solar_offset = to_decimal(sim_req.solar_offset_pct) or _ZERO
    solar_co2_saved = _ZERO
    solar_capex = _ZERO
    solar_annual_savings = _ZERO
    if solar_offset > _ZERO:
        annual_kwh = sum(
            (to_decimal(s.electricity_kwh) or _ZERO) for s in sim_req.audit_input.stages
        ) * _TWELVE
        solar_kwh = annual_kwh * (solar_offset / _HUNDRED)
        solar_co2_saved = (solar_kwh * grid_factor) / _THOUSAND
        solar_kwp = solar_kwh / Decimal("1440")
        solar_capex = _round_step(solar_kwp * Decimal("42000"), Decimal("1000"))
        solar_annual_savings = _round_step(solar_kwh * tariff_dec, Decimal("100"))

    # 3. Secondary circular scrap blend
    scrap_blend = to_decimal(sim_req.scrap_blend_pct) or _ZERO
    scrap_co2_saved = _ZERO
    scrap_capex = _ZERO
    scrap_annual_savings = _ZERO
    if scrap_blend > _ZERO:
        annual_materials_kg = sum(
            sum((to_decimal(m.amount_kg) or _ZERO) for m in s.raw_materials)
            for s in sim_req.audit_input.stages
        ) * _TWELVE
        scrap_kg = annual_materials_kg * (scrap_blend / _HUNDRED)
        scrap_co2_saved = (scrap_kg * Decimal("1.25")) / _THOUSAND
        scrap_capex = _round_step(min(Decimal("850000"), scrap_kg * Decimal("3.5")), Decimal("1000"))
        scrap_annual_savings = _round_step(scrap_kg * Decimal("8.5"), Decimal("100"))

    # 4. Combustion heat recovery & thermal tuning
    thermal_tuning = to_decimal(sim_req.thermal_tuning_pct) or _ZERO
    thermal_co2_saved = _ZERO
    thermal_capex = _ZERO
    thermal_annual_savings = _ZERO
    if thermal_tuning > _ZERO:
        scope1_kg = to_decimal(baseline_result.scope1_total_kg) or _ZERO
        annual_scope1_tonnes = (scope1_kg * _TWELVE) / _THOUSAND
        thermal_co2_saved = annual_scope1_tonnes * (thermal_tuning / _HUNDRED)
        thermal_capex = _round_step(
            min(Decimal("950000"), (thermal_co2_saved * _THOUSAND) * Decimal("6.5")),
            Decimal("1000"),
        )
        thermal_annual_savings = _round_step(
            (thermal_co2_saved * _THOUSAND) * Decimal("14.5"),
            Decimal("100"),
        )

    # Combined totals with 95% reduction cap preserved
    annual_baseline_tonnes = baseline_tonnes * _TWELVE
    raw_saved = int_annual_co2_saved + solar_co2_saved + scrap_co2_saved + thermal_co2_saved
    total_annual_co2_saved = min(annual_baseline_tonnes * _MAX_REDUCTION_RATIO, raw_saved)

    total_capex = int_capex + solar_capex + scrap_capex + thermal_capex
    total_annual_savings = int_annual_savings + solar_annual_savings + scrap_annual_savings + thermal_annual_savings

    monthly_co2_saved = total_annual_co2_saved / _TWELVE
    simulated_monthly_tonnes = max(_ZERO, baseline_tonnes - monthly_co2_saved)
    reduction_pct = (
        (total_annual_co2_saved / annual_baseline_tonnes) * _HUNDRED
        if annual_baseline_tonnes > _ZERO
        else _ZERO
    )

    blended_payback = (
        (total_capex / total_annual_savings) * _TWELVE
        if total_annual_savings > _ZERO
        else _ZERO
    )

    intervention_circ_boost = min(Decimal("35"), Decimal(len(applied_interventions)) * Decimal("10"))
    slider_circ_boost = (
        (scrap_blend * Decimal("0.65"))
        + (solar_offset * Decimal("0.15"))
        + (thermal_tuning * Decimal("0.10"))
    )
    new_circ = min(Decimal("98"), baseline_circ + intervention_circ_boost + slider_circ_boost)

    return SimulationResult(
        baseline_co2e_tonnes=float(round_decimal(baseline_tonnes, 3)),
        simulated_co2e_tonnes=float(round_decimal(simulated_monthly_tonnes, 2)),
        total_co2_saved_tonnes=float(round_decimal(total_annual_co2_saved, 2)),
        reduction_percentage=float(round_decimal(reduction_pct, 1)),
        total_capex_inr=float(total_capex),
        total_annual_savings_inr=float(total_annual_savings),
        overall_payback_months=float(round_decimal(blended_payback, 1)),
        baseline_circularity_index=float(round_decimal(baseline_circ, 1)),
        simulated_circularity_index=float(round_decimal(new_circ, 1)),
        applied_interventions=applied_interventions,
    )


def run_sensitivity_analysis(
    options: Sequence[Any],
    budgets_inr: Sequence[Any],
    tariffs_inr_per_kwh: Sequence[Any],
    electricity_factor_kg_per_kwh: Any,
    *,
    baseline_annual_kwh: Optional[Any] = None,
    baseline_annual_tco2e: Optional[Any] = None,
    baseline_data_status: str = "measured",
    objective: str = "shortest_payback",
    compare_months: int = 12,
    discount_rate: Any = DEFAULT_DISCOUNT_RATE,
    lifetime_years: int = DEFAULT_LIFETIME_YEARS,
) -> Dict[str, Any]:
    """Compares baseline vs proposed portfolios across budget and tariff variations.

    Strictly separates ``measured`` (or ``baseline``) reference values from
    ``projected`` scenario outcomes so forecasts never mix into ledger totals.
    """
    base_tco2e = to_decimal(baseline_annual_tco2e) if baseline_annual_tco2e is not None else None
    cells: List[Dict[str, Any]] = []

    for b in budgets_inr:
        b_dec = to_decimal(b)
        if b_dec is None:
            continue
        for t in tariffs_inr_per_kwh:
            t_dec = to_decimal(t)
            if t_dec is None:
                continue
            eval_res = evaluate_upgrade_options(
                options,
                budget_inr=b_dec,
                default_tariff_inr=t_dec,
                electricity_factor_kg_per_kwh=electricity_factor_kg_per_kwh,
                baseline_annual_kwh=baseline_annual_kwh,
                objective=objective,
                compare_months=compare_months,
                discount_rate=discount_rate,
                lifetime_years=lifetime_years,
            )
            port = eval_res["portfolio"]
            avoided_tco2e = to_decimal(port["total_annual_avoided_tco2e"]) or _ZERO
            projected_net_tco2e: Optional[float] = None
            if base_tco2e is not None:
                projected_net_tco2e = float(round_decimal(max(_ZERO, base_tco2e - avoided_tco2e), 2))

            cells.append(
                {
                    "budget_inr": float(round_decimal(b_dec, 2)),
                    "tariff_inr_per_kwh": float(round_decimal(t_dec, 4)),
                    "data_status": "projected",
                    "selected_option_ids": eval_res["selected_option_ids"],
                    "recommended_name": eval_res["recommended_option"]["name"] if eval_res["recommended_option"] else None,
                    "total_upfront_cost_inr": port["total_upfront_cost_inr"],
                    "total_annual_net_savings_inr": port["total_annual_net_savings_inr"],
                    "total_annual_avoided_tco2e": port["total_annual_avoided_tco2e"],
                    "blended_payback_months": port["blended_payback_months"],
                    "projected_remaining_annual_tco2e": projected_net_tco2e,
                    "summary_en": eval_res["summary_en"],
                    "summary_hi": eval_res["summary_hi"],
                }
            )

    return {
        "objective": objective,
        "baseline": {
            "annual_tco2e": float(round_decimal(base_tco2e, 2)) if base_tco2e is not None else None,
            "data_status": baseline_data_status if base_tco2e is not None else "missing",
        },
        "scenario_data_status": "projected",
        "electricity_factor_kg_per_kwh": float(to_decimal(electricity_factor_kg_per_kwh) or _ZERO),
        "matrix": cells,
    }
