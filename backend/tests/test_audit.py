import pytest
from app.models.data_presets import PRESET_AUDITS
from app.services.emission_engine import run_audit
from app.services.circular_recommender import generate_recommendations
from app.services.scenario_simulator import run_simulation
from app.models.schemas import SimulationRequest

def test_preset_loading():
    assert "textile" in PRESET_AUDITS
    assert "foundry" in PRESET_AUDITS
    assert "chemical" in PRESET_AUDITS
    assert "food_processing" in PRESET_AUDITS
    
    textile_audit = PRESET_AUDITS["textile"]
    assert len(textile_audit.stages) == 4

def test_run_audit_emissions_and_pareto():
    textile_audit = PRESET_AUDITS["textile"]
    result = run_audit(textile_audit)

    assert result.total_emissions_co2e_kg > 0
    assert result.total_emissions_co2e_tonnes > 0
    assert result.scope1_total_kg > 0
    assert result.scope2_total_kg > 0
    assert len(result.stage_breakdowns) == 4
    
    # Pareto check: first stage should have the highest total emission
    first_stage = result.stage_breakdowns[0]
    for s in result.stage_breakdowns[1:]:
        assert first_stage.total_co2e_kg >= s.total_co2e_kg

    # Hotspots should be identified
    assert len(result.hotspots) >= 1
    assert result.hotspots[0].is_pareto_hotspot is True

def test_circular_recommendations():
    textile_audit = PRESET_AUDITS["textile"]
    result = run_audit(textile_audit)
    recommendations = generate_recommendations(textile_audit, result)

    assert len(recommendations) > 0
    for rec in recommendations:
        assert rec.estimated_capex_inr > 0
        assert rec.annual_opex_savings_inr > 0
        assert rec.annual_co2_reduction_kg > 0
        assert rec.payback_period_months > 0
        assert rec.roi_percentage > 0

def test_simulation_workflow():
    textile_audit = PRESET_AUDITS["textile"]
    result = run_audit(textile_audit)
    recommendations = generate_recommendations(textile_audit, result)
    
    active_ids = [recommendations[0].id]
    sim_request = SimulationRequest(
        audit_input=textile_audit,
        active_intervention_ids=active_ids
    )
    sim_result = run_simulation(sim_request)

    assert sim_result.baseline_co2e_tonnes == result.total_emissions_co2e_tonnes
    assert sim_result.simulated_co2e_tonnes < sim_result.baseline_co2e_tonnes
    assert sim_result.total_co2_saved_tonnes > 0
    assert sim_result.reduction_percentage > 0
    assert sim_result.total_capex_inr == recommendations[0].estimated_capex_inr
    assert sim_result.simulated_circularity_index >= sim_result.baseline_circularity_index


def test_simulation_with_sensitivity_sliders():
    textile_audit = PRESET_AUDITS["textile"]
    sim_request = SimulationRequest(
        audit_input=textile_audit,
        active_intervention_ids=[],
        solar_offset_pct=25.0,
        scrap_blend_pct=15.0,
        thermal_tuning_pct=10.0,
    )
    sim_result = run_simulation(sim_request)
    assert sim_result.simulated_co2e_tonnes < sim_result.baseline_co2e_tonnes
    assert sim_result.reduction_percentage > 0
    assert sim_result.total_capex_inr > 0
    assert sim_result.simulated_circularity_index > sim_result.baseline_circularity_index
