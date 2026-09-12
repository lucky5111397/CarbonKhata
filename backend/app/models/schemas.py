from typing import List, Optional
from pydantic import BaseModel, Field

class MaterialInput(BaseModel):
    name: str
    amount_kg: float = Field(ge=0)
    cost_per_kg_inr: float = Field(default=0.0, ge=0)

class WasteOutput(BaseModel):
    name: str
    amount_kg: float = Field(ge=0)
    waste_type: str = "general"
    treatment_method: Optional[str] = "discharged"

class ProcessStage(BaseModel):
    id: str
    name: str
    category: str = "thermal"
    fuel_type: Optional[str] = "none"
    fuel_consumption_amount: float = Field(default=0.0, ge=0)
    fuel_unit: str = "kg"
    electricity_kwh: float = Field(default=0.0, ge=0)
    raw_materials: List[MaterialInput] = Field(default_factory=list)
    waste_streams: List[WasteOutput] = Field(default_factory=list)
    operating_hours_per_month: float = Field(default=240.0, ge=0)
    monthly_production_output_kg: float = Field(default=10000.0, gt=0)

class AuditInput(BaseModel):
    facility_name: str
    industry_type: str = "textile"
    location: str = "Gujarat, India"
    reporting_period: str = "Monthly Audit"
    grid_region: str = "INDIA_WEST"
    stages: List[ProcessStage]

class StageEmissionBreakdown(BaseModel):
    stage_id: str
    stage_name: str
    category: str
    scope1_co2e_kg: float
    scope2_co2e_kg: float
    scope3_co2e_kg: float
    total_co2e_kg: float
    percentage_of_total: float
    cumulative_percentage: float
    is_pareto_hotspot: bool
    leak_point_type: str
    leak_severity: str
    efficiency_score: float

class AuditResult(BaseModel):
    facility_name: str
    industry_type: str
    location: str = "Gujarat, India"
    reporting_period: str
    grid_region: str
    total_emissions_co2e_kg: float
    total_emissions_co2e_tonnes: float
    scope1_total_kg: float
    scope2_total_kg: float
    scope3_total_kg: float
    scope1_percentage: float
    scope2_percentage: float
    scope3_percentage: float
    total_production_output_kg: float
    emission_intensity_kg_per_unit: float
    circularity_index: float
    stage_breakdowns: List[StageEmissionBreakdown]
    hotspots: List[StageEmissionBreakdown]

class CircularIntervention(BaseModel):
    id: str
    target_stage_id: str
    target_stage_name: str
    title: str
    intervention_type: str
    description: str
    estimated_capex_inr: float
    annual_opex_savings_inr: float
    annual_co2_reduction_kg: float
    annual_co2_reduction_tonnes: float
    payback_period_months: float
    roi_percentage: float
    marginal_abatement_cost_per_tonne_inr: float
    implementation_complexity: str
    technical_feasibility: str
    applicable_standards: List[str]

class SimulationRequest(BaseModel):
    audit_input: AuditInput
    active_intervention_ids: List[str] = Field(default_factory=list)
    solar_offset_pct: Optional[float] = Field(default=0.0, ge=0.0, le=100.0)
    scrap_blend_pct: Optional[float] = Field(default=0.0, ge=0.0, le=100.0)
    thermal_tuning_pct: Optional[float] = Field(default=0.0, ge=0.0, le=100.0)

class SimulationResult(BaseModel):
    baseline_co2e_tonnes: float
    simulated_co2e_tonnes: float
    total_co2_saved_tonnes: float
    reduction_percentage: float
    total_capex_inr: float
    total_annual_savings_inr: float
    overall_payback_months: float
    baseline_circularity_index: float
    simulated_circularity_index: float
    applied_interventions: List[CircularIntervention]

class ChatMessage(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    messages: List[ChatMessage]
    audit_input: Optional[AuditInput] = None
    audit_result: Optional[AuditResult] = None
    active_interventions: List[str] = Field(default_factory=list)

class ChatResponse(BaseModel):
    reply: str
    suggested_actions: List[str] = Field(default_factory=list)
    engine: str = "expert_heuristics"
    model_name: str = "Industrial Expert Policy Engine"

class ParsedBillResponse(BaseModel):
    document_type: str = "electricity_bill"
    issuer: str
    consumer_name: str
    consumer_number: str
    billing_period: str
    tariff_category: str
    active_energy_kwh: float = 0.0
    maximum_demand_kva: float = 0.0
    power_factor: float = 0.98
    fuel_type: Optional[str] = "none"
    fuel_amount: float = 0.0
    fuel_unit: str = "kg"
    energy_charge_inr: float = 0.0
    fsa_charge_inr: float = 0.0
    demand_charge_inr: float = 0.0
    total_bill_amount_inr: float = 0.0
    effective_rate_per_kwh: float = 0.0
    extraction_source: str = "heuristic_regex"
    confidence_score: float = 0.95
    notes: List[str] = Field(default_factory=list)
    suggested_stages: List[ProcessStage] = Field(default_factory=list)
    raw_text_snippet: Optional[str] = None
    missing_data_warnings: List[str] = Field(default_factory=list)
    is_fuel_missing: bool = False
    is_power_missing: bool = False
    is_production_missing: bool = True

class TariffSchedule(BaseModel):
    regulatory_body: str = "GERC (Gujarat Electricity Regulatory Commission)"
    category: str = "HTP-I (High Tension Industrial Continuous)"
    base_energy_rate_inr_per_kwh: float = 5.10
    fsa_rate_inr_per_kwh: float = 2.85
    demand_charge_inr_per_kva_month: float = 200.0
    effective_rate_inr_per_kwh: float = 8.42
    green_tariff_concession_inr: float = 0.50
    solar_net_metering_settlement_inr_per_kwh: float = 2.25
    notes: List[str] = Field(default_factory=list)

class QuickEstimateRequest(BaseModel):
    facility_name: str = "Gujarat Industrial Facility"
    industry_type: str = "textile"
    location: str = "Gujarat, India"
    monthly_electricity_bill_inr: Optional[float] = None
    monthly_electricity_kwh: Optional[float] = None
    fuel_type: str = "none"
    monthly_fuel_spend_inr: Optional[float] = None
    monthly_fuel_amount: Optional[float] = None
    fuel_unit: Optional[str] = None
    monthly_production_output_kg: float = 50000.0
    shift_hours_per_day: float = 16.0

