import pytest
from app.models.schemas import QuickEstimateRequest
from app.services.quick_estimator import estimate_plant_stages
from app.services.emission_engine import run_audit

def test_quick_estimate_textile_with_bill_inr():
    req = QuickEstimateRequest(
        facility_name="Surat Texweave Dyeing",
        industry_type="textile",
        location="Surat, Gujarat",
        monthly_electricity_bill_inr=250000.0,
        fuel_type="coal",
        monthly_fuel_spend_inr=150000.0,
        monthly_production_output_kg=60000.0,
        shift_hours_per_day=16.0
    )
    audit_input = estimate_plant_stages(req)
    
    assert audit_input.facility_name == "Surat Texweave Dyeing"
    assert audit_input.industry_type == "textile"
    assert len(audit_input.stages) == 4
    
    # Check that electric and fuel totals are distributed
    total_kwh = sum(s.electricity_kwh for s in audit_input.stages)
    # Expected: ~ 250,000 / 8.42 = 29,691.2 kWh
    assert 29000 <= total_kwh <= 31000
    
    total_coal = sum(s.fuel_consumption_amount for s in audit_input.stages if s.fuel_type == "coal")
    # Expected: 150,000 / 7.50 = 20,000 kg
    assert 19500 <= total_coal <= 20500

    # Ensure run_audit succeeds on the generated audit input
    result = run_audit(audit_input)
    assert result.total_emissions_co2e_tonnes > 0
    assert len(result.stage_breakdowns) == 4
    assert len(result.hotspots) >= 1

def test_quick_estimate_foundry_with_kwh_and_units():
    req = QuickEstimateRequest(
        facility_name="Rajkot Precision Castings",
        industry_type="foundry",
        location="Rajkot, Gujarat",
        monthly_electricity_kwh=45000.0,
        fuel_type="none",
        monthly_production_output_kg=80000.0,
        shift_hours_per_day=20.0
    )
    audit_input = estimate_plant_stages(req)
    assert len(audit_input.stages) == 4
    total_kwh = sum(s.electricity_kwh for s in audit_input.stages)
    assert 44500 <= total_kwh <= 45500
    
    # Check induction furnace gets 60% of power
    furnace_stage = next(s for s in audit_input.stages if "Furnace" in s.name)
    assert furnace_stage.electricity_kwh == round(45000 * 0.6, 1)

def test_quick_estimate_chemical_with_natural_gas():
    req = QuickEstimateRequest(
        facility_name="Ankleshwar Synthetics",
        industry_type="chemical",
        location="Ankleshwar, Gujarat",
        monthly_electricity_bill_inr=350000.0,
        fuel_type="natural_gas",
        monthly_fuel_spend_inr=200000.0,
        monthly_production_output_kg=40000.0
    )
    audit_input = estimate_plant_stages(req)
    assert len(audit_input.stages) == 4
    gas_stages = [s for s in audit_input.stages if s.fuel_type == "natural_gas"]
    assert len(gas_stages) == 2  # Reaction Vessels & Distillation
    
    result = run_audit(audit_input)
    assert result.total_emissions_co2e_kg > 0
    assert result.circularity_index >= 0

def test_quick_estimate_fallback_defaults():
    # Empty request should cleanly fallback to safe defaults without crashing
    req = QuickEstimateRequest()
    audit_input = estimate_plant_stages(req)
    assert audit_input.facility_name == "Gujarat Industrial Facility"
    assert len(audit_input.stages) == 4
    result = run_audit(audit_input)
    assert result.total_emissions_co2e_tonnes > 0

def test_quick_estimate_router_handler():
    from app.routers.audit import quick_estimate

    req = QuickEstimateRequest(
        facility_name="API Test Manufacturing",
        industry_type="engineering",
        location="Vapi GIDC, Gujarat",
        monthly_electricity_bill_inr=200000.0,
        fuel_type="diesel",
        monthly_fuel_spend_inr=50000.0,
        monthly_production_output_kg=30000.0,
        shift_hours_per_day=16.0
    )
    result = quick_estimate(req)
    assert result.facility_name == "API Test Manufacturing"
    assert result.industry_type == "engineering"
    assert len(result.stages) == 4
