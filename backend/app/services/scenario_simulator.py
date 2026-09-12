from typing import List
from ..models.schemas import (
    AuditInput,
    CircularIntervention,
    SimulationRequest,
    SimulationResult,
)
from .emission_engine import run_audit
from .circular_recommender import generate_recommendations

def run_simulation(sim_req: SimulationRequest) -> SimulationResult:
    baseline_result = run_audit(sim_req.audit_input)
    baseline_tonnes = baseline_result.total_emissions_co2e_tonnes
    baseline_circ = baseline_result.circularity_index

    all_recommendations = generate_recommendations(sim_req.audit_input, baseline_result)

    applied_interventions: List[CircularIntervention] = [
        rec for rec in all_recommendations if rec.id in sim_req.active_intervention_ids
    ]

    # 1. Base savings from selected circular interventions
    int_annual_co2_saved = sum(r.annual_co2_reduction_tonnes for r in applied_interventions)
    int_capex = sum(r.estimated_capex_inr for r in applied_interventions)
    int_annual_savings = sum(r.annual_opex_savings_inr for r in applied_interventions)

    # 2. Solar PV tuning calculations
    solar_offset = sim_req.solar_offset_pct or 0.0
    solar_co2_saved = 0.0
    solar_capex = 0.0
    solar_annual_savings = 0.0
    if solar_offset > 0.0:
        annual_kwh = sum(s.electricity_kwh for s in sim_req.audit_input.stages) * 12.0
        solar_kwh = annual_kwh * (solar_offset / 100.0)
        solar_co2_saved = (solar_kwh * 0.81) / 1000.0
        solar_kwp = solar_kwh / 1440.0
        solar_capex = round(solar_kwp * 42000.0, -3)
        solar_annual_savings = round(solar_kwh * 8.20, -2)

    # 3. Secondary circular scrap blend calculations
    scrap_blend = sim_req.scrap_blend_pct or 0.0
    scrap_co2_saved = 0.0
    scrap_capex = 0.0
    scrap_annual_savings = 0.0
    if scrap_blend > 0.0:
        annual_materials_kg = sum(
            sum(m.amount_kg for m in s.raw_materials) for s in sim_req.audit_input.stages
        ) * 12.0
        scrap_kg = annual_materials_kg * (scrap_blend / 100.0)
        scrap_co2_saved = (scrap_kg * 1.25) / 1000.0
        scrap_capex = round(min(850000.0, scrap_kg * 3.5), -3)
        scrap_annual_savings = round(scrap_kg * 8.5, -2)

    # 4. Combustion heat recovery & thermal tuning calculations
    thermal_tuning = sim_req.thermal_tuning_pct or 0.0
    thermal_co2_saved = 0.0
    thermal_capex = 0.0
    thermal_annual_savings = 0.0
    if thermal_tuning > 0.0:
        annual_scope1_tonnes = (baseline_result.scope1_total_kg * 12.0) / 1000.0
        thermal_co2_saved = annual_scope1_tonnes * (thermal_tuning / 100.0)
        thermal_capex = round(min(950000.0, (thermal_co2_saved * 1000.0) * 6.5), -3)
        thermal_annual_savings = round((thermal_co2_saved * 1000.0) * 14.5, -2)

    # Combined totals
    annual_baseline_tonnes = baseline_tonnes * 12.0
    total_annual_co2_saved = min(
        annual_baseline_tonnes * 0.95,
        int_annual_co2_saved + solar_co2_saved + scrap_co2_saved + thermal_co2_saved,
    )
    total_capex = int_capex + solar_capex + scrap_capex + thermal_capex
    total_annual_savings = int_annual_savings + solar_annual_savings + scrap_annual_savings + thermal_annual_savings

    monthly_co2_saved = total_annual_co2_saved / 12.0
    simulated_monthly_tonnes = max(0.0, round(baseline_tonnes - monthly_co2_saved, 2))
    reduction_pct = (
        round((total_annual_co2_saved / annual_baseline_tonnes) * 100.0, 1)
        if annual_baseline_tonnes > 0
        else 0.0
    )

    blended_payback = (
        round((total_capex / total_annual_savings) * 12.0, 1)
        if total_annual_savings > 0
        else 0.0
    )

    intervention_circ_boost = min(35.0, len(applied_interventions) * 10.0)
    slider_circ_boost = (scrap_blend * 0.65) + (solar_offset * 0.15) + (thermal_tuning * 0.10)
    new_circ = min(98.0, round(baseline_circ + intervention_circ_boost + slider_circ_boost, 1))

    return SimulationResult(
        baseline_co2e_tonnes=baseline_tonnes,
        simulated_co2e_tonnes=simulated_monthly_tonnes,
        total_co2_saved_tonnes=round(total_annual_co2_saved, 2),
        reduction_percentage=reduction_pct,
        total_capex_inr=total_capex,
        total_annual_savings_inr=total_annual_savings,
        overall_payback_months=blended_payback,
        baseline_circularity_index=baseline_circ,
        simulated_circularity_index=new_circ,
        applied_interventions=applied_interventions,
    )
