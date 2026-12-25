export interface MaterialInput {
  name: string
  amount_kg: number
  cost_per_kg_inr: number
}

export interface WasteOutput {
  name: string
  amount_kg: number
  waste_type: string
  treatment_method?: string
}

export interface ProcessStage {
  id: string
  name: string
  category: 'thermal' | 'electrical' | 'chemical' | 'mechanical' | 'effluent' | string
  fuel_type?: string
  fuel_consumption_amount: number
  fuel_unit: string
  electricity_kwh: number
  raw_materials: MaterialInput[]
  waste_streams: WasteOutput[]
  operating_hours_per_month: number
  monthly_production_output_kg: number
}

export interface AuditInput {
  facility_name: string
  industry_type: string
  location: string
  reporting_period: string
  grid_region: string
  stages: ProcessStage[]
}

export interface StageEmissionBreakdown {
  stage_id: string
  stage_name: string
  category: string
  scope1_co2e_kg: number
  scope2_co2e_kg: number
  scope3_co2e_kg: number
  total_co2e_kg: number
  percentage_of_total: number
  cumulative_percentage: number
  is_pareto_hotspot: boolean
  leak_point_type: string
  leak_severity: string
  efficiency_score: number
}

export interface AuditResult {
  facility_name: string
  industry_type: string
  location: string
  reporting_period: string
  grid_region: string
  total_emissions_co2e_kg: number
  total_emissions_co2e_tonnes: number
  scope1_total_kg: number
  scope2_total_kg: number
  scope3_total_kg: number
  scope1_percentage: number
  scope2_percentage: number
  scope3_percentage: number
  total_production_output_kg: number
  emission_intensity_kg_per_unit: number
  circularity_index: number
  stage_breakdowns: StageEmissionBreakdown[]
  hotspots: StageEmissionBreakdown[]
  factor_versions?: string[]
  methodology_notes?: string[]
  is_illustrative?: boolean
}

export interface CircularIntervention {
  id: string
  target_stage_id: string
  target_stage_name: string
  title: string
  intervention_type: string
  description: string
  estimated_capex_inr: number
  annual_opex_savings_inr: number
  annual_co2_reduction_kg: number
  annual_co2_reduction_tonnes: number
  payback_period_months: number | null
  roi_percentage: number | null
  marginal_abatement_cost_per_tonne_inr: number | null
  implementation_complexity: string
  technical_feasibility: string
  applicable_standards: string[]
  is_demo?: boolean
  notes?: string
}

export interface SimulationRequest {
  audit_input: AuditInput
  active_intervention_ids: string[]
  solar_offset_pct?: number
  scrap_blend_pct?: number
  thermal_tuning_pct?: number
  grid_region?: string
  electricity_factor_kg_per_kwh?: number | null
}

export interface SimulationResult {
  baseline_co2e_tonnes: number
  simulated_co2e_tonnes: number
  total_co2_saved_tonnes: number
  reduction_percentage: number
  total_capex_inr: number
  total_annual_savings_inr: number
  overall_payback_months: number | null
  baseline_circularity_index: number
  simulated_circularity_index: number
  applied_interventions: CircularIntervention[]
  is_projected?: boolean
  electricity_factor_used?: number | null
}

export interface ParsedBillResponse {
  document_type: string
  issuer: string | null
  consumer_name: string | null
  consumer_number: string | null
  billing_period: string | null
  tariff_category: string | null
  active_energy_kwh: number | null
  maximum_demand_kva: number | null
  power_factor: number | null
  fuel_type?: string | null
  fuel_amount: number | null
  fuel_unit: string | null
  energy_charge_inr: number | null
  fsa_charge_inr: number | null
  demand_charge_inr: number | null
  total_bill_amount_inr: number | null
  effective_rate_per_kwh: number | null
  extraction_source: string
  confidence_score?: number | null
  notes: string[]
  suggested_stages: ProcessStage[]
  raw_text_snippet?: string | null
  missing_data_warnings?: string[]
  is_fuel_missing?: boolean
  is_power_missing?: boolean
  is_production_missing?: boolean
}

export interface TariffSchedule {
  regulatory_body: string
  category: string
  base_energy_rate_inr_per_kwh: number
  fsa_rate_inr_per_kwh: number
  demand_charge_inr_per_kva_month: number
  effective_rate_inr_per_kwh: number
  green_tariff_concession_inr: number
  solar_net_metering_settlement_inr_per_kwh: number
  notes: string[]
}

export interface QuickEstimateRequest {
  facility_name: string
  industry_type: string
  location?: string
  monthly_electricity_bill_inr?: number | null
  monthly_electricity_kwh?: number | null
  fuel_type?: string
  monthly_fuel_spend_inr?: number | null
  monthly_fuel_amount?: number | null
  fuel_unit?: string | null
  monthly_production_output_kg?: number | null
  shift_hours_per_day?: number
}
