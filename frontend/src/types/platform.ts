import type { Language } from '@/lib/i18n'

export type Role = 'owner' | 'operator' | 'buyer_reviewer'

export type RecordKind =
  | 'electricity'
  | 'fuel_purchase'
  | 'fuel_consumption'
  | 'material_purchase'
  | 'process_stage'
  | 'waste'

export type ReviewStatus =
  | 'draft'
  | 'pending'
  | 'needs_review'
  | 'conflict'
  | 'approved'
  | 'excluded'

export type DuplicateStatus =
  | 'unique'
  | 'exact_duplicate'
  | 'near_duplicate'
  | 'conflict'
  | 'excluded'
  | 'linked_to_consumption'

export type ReportStatus =
  | 'draft'
  | 'review_required'
  | 'ready_for_approval'
  | 'approved'
  | 'shared'
  | 'withdrawn'
  | 'superseded'

export type ConsentMode = 'local_only' | 'amd_only' | 'amd_with_gemini_fallback'

export type OptimizationObjective =
  | 'shortest_payback'
  | 'max_net_savings'
  | 'max_avoided_emissions'
  | 'max_npv'
  | 'min_investment_for_target'
  | 'balanced_cost_carbon'

export type PlanningMode =
  | 'zero_investment'
  | 'fixed_budget'
  | 'target_constraint'

export type EntryMethod =
  | 'manual'
  | 'voice_local'
  | 'document_extraction'
  | 'csv_ledger'
  | 'csv_stage'
  | 'tally_xml'
  | 'tally_csv'

export type EstimationStatus =
  | 'measured'
  | 'estimated'
  | 'supplier_reported'
  | 'unknown'

export type FactorVerificationState =
  | 'verified_primary'
  | 'reference_unverified'
  | 'illustrative'
  | 'supplier_epd'
  | 'org_custom'
  | 'unverified'

export type AnomalySeverity = 'info' | 'warning' | 'critical'

export type AnomalyReviewStatus = 'open' | 'acknowledged' | 'resolved' | 'dismissed'

export type SolverStatus =
  | 'optimal'
  | 'infeasible'
  | 'missing_data'
  | 'heuristic_fallback'
  | 'timed_out'

export interface User {
  id: string
  email: string
  full_name: string
  preferred_language: Language
  is_active: boolean
  created_at?: string
}

export interface Organisation {
  id: string
  name: string
  industry: string
  state: string
  currency: string
  electricity_tariff_inr: number | string | null
  available_budget_inr: number | string | null
  is_demo_sandbox: boolean
  onboarding_completed: boolean
  version: number
  created_at?: string
  updated_at?: string
}

export interface Facility {
  id: string
  org_id: string
  name: string
  code: string
  state: string
  industry: string
  grid_region: string
  expected_evidence_json?: Record<string, unknown> | unknown[] | null
  active: boolean
  version: number
  created_at?: string
}

export interface ReportingPeriod {
  id: string
  org_id: string
  facility_id: string
  label: string
  start_date: string
  end_date: string
  production_quantity: number | string | null
  production_unit: string | null
  electricity_tariff_inr?: number | string | null
  revenue_inr?: number | string | null
  boundary_note?: string | null
  product_mix_note?: string | null
  expected_evidence_json?: Record<string, unknown> | unknown[] | null
  status: string
  version: number
  created_at?: string
}

export interface AuthContext {
  user: User
  orgs: Array<{
    id: string
    name: string
    role: Role
    is_demo_sandbox: boolean
  }>
  active_org: Organisation | null
  active_facility: Facility | null
  role: Role | null
  facilities: Facility[]
  permissions: string[]
}

export interface Member {
  id: string
  org_id: string
  user_id: string
  email: string
  full_name: string
  role: Role
  facility_scope: string[] | null
  status: string
  created_at?: string
}

export interface Invitation {
  id: string
  org_id: string
  email?: string | null
  role: Role
  facility_scope?: string[] | null
  buyer_relationship_id?: string | null
  expires_at: string
  accepted_at?: string | null
  revoked_at?: string | null
  token_once?: string | null
  created_at?: string
}

export interface BuyerRelationship {
  id: string
  supplier_org_id: string
  buyer_org_id?: string | null
  buyer_name: string
  buyer_email?: string | null
  status: 'pending' | 'approved' | 'active' | 'rejected' | 'revoked' | string
  created_at?: string
  updated_at?: string
}

export interface ActivityRecord {
  id: string
  org_id: string
  facility_id: string
  period_id: string
  record_kind: RecordKind
  source_type: string
  document_id?: string | null
  source_page?: number | null
  source_excerpt?: string | null
  issuer?: string | null
  doc_type?: string | null
  doc_number?: string | null
  line_number?: number | null
  voucher_type?: string | null
  issue_date?: string | null
  activity_name: string
  activity_category?: string | null
  fuel_type?: string | null
  material_code?: string | null
  waste_type?: string | null
  treatment_method?: string | null
  quantity: number | string | null
  unit: string | null
  normalised_quantity?: number | string | null
  normalised_unit?: string | null
  entry_method?: EntryMethod | string | null
  unit_conversion_note?: string | null
  estimation_status?: EstimationStatus | string | null
  amount_inr?: number | string | null
  review_status: ReviewStatus
  duplicate_status: DuplicateStatus
  duplicate_of_record_id?: string | null
  linked_consumption_record_id?: string | null
  factor_code?: string | null
  factor_version_tag?: string | null
  calculated_co2e_kg?: number | string | null
  calculated_co2e_tonnes?: number | string | null
  notes?: string | null
  version: number
  created_at?: string
  updated_at?: string
  invalidated_reports?: string[]
}

export interface ActivityRevision {
  id: string
  record_id: string
  revision_number: number
  changed_by_user_id?: string | null
  changed_by_name?: string | null
  change_reason?: string | null
  previous_values_json: Record<string, unknown>
  new_values_json: Record<string, unknown>
  created_at: string
}

export interface DuplicateResolution {
  resolution:
    | 'exclude_duplicate'
    | 'keep_both'
    | 'keep_unique'
    | 'resolve_conflict'
    | 'resolve_conflict_keep_current'
    | 'resolve_conflict_keep_other'
    | 'resolve_conflict_with_quantity'
    | 'mark_unique'
    | 'link_consumption'
    | 'link_consumption_to_purchase'
    | 'mark_approved'
    | 'mark_needs_review'
  target_record_id?: string | null
  reason?: string | null
  preferred_quantity?: number | null
  preferred_unit?: string | null
  expected_version?: number
  version?: number
}

export interface LedgerSourceBreakdownItem {
  record_id: string
  activity_name: string
  record_kind: RecordKind
  scope: 1 | 2 | 3
  issuer?: string | null
  doc_number?: string | null
  line_number?: number | null
  quantity: number | null
  unit: string | null
  normalised_quantity: number | null
  normalised_unit: string | null
  factor_code: string | null
  factor_value: number | null
  factor_unit: string | null
  factor_version_tag: string | null
  is_illustrative: boolean
  co2e_kg: number
  co2e_tonnes: number
  share_pct: number
  formula?: string | null
  status: string
}

export interface LedgerCalculation {
  snapshot_id?: string | null
  org_id: string
  facility_id: string
  period_id: string
  period_label?: string | null
  calculated_at?: string
  total_tco2e: number
  raw_including_duplicates_tco2e: number
  excluded_tco2e: number
  duplicate_correction_tco2e?: number
  scope1_tco2e: number
  scope2_tco2e: number
  scope3_tco2e: number
  production_quantity?: number | null
  production_unit?: string | null
  intensity_per_unit?: number | null
  intensity_per_unit_exact?: string | null
  intensity_kg_per_unit?: number | null
  intensity_kg_per_unit_exact?: string | null
  is_partial: boolean
  coverage_status: 'complete' | 'partial' | string
  active_record_count: number
  excluded_record_count: number
  conflict_count: number
  missing_value_count: number
  missing_factors: Array<{
    record_id?: string
    activity_name?: string
    reason?: string
  }>
  unresolved: Array<{
    record_id?: string
    activity_name?: string
    issue_type: string
    message: string
  }>
  inclusions: LedgerSourceBreakdownItem[]
  exclusions: Array<{
    record_id: string
    activity_name: string
    reason: string
    co2e_tonnes?: number | null
  }>
  factor_versions_used: Array<{
    version_tag: string
    code?: string
    is_illustrative?: boolean
    source_citation?: string | null
  }>
  is_illustrative?: boolean
  explanation?: string | null
}

export interface RecordLineage {
  record: ActivityRecord
  document?: {
    id: string
    filename: string
    document_type: string
    source_page?: number | null
    source_excerpt?: string | null
  } | null
  conversion?: {
    original_quantity: number | string | null
    original_unit: string | null
    normalised_quantity: number | string | null
    normalised_unit: string | null
    conversion_factor?: string | null
  } | null
  factor?: FactorVersion | null
  formula: string | null
  co2e_kg: number | string | null
  co2e_tonnes: number | string | null
  linked_reports: Array<{
    report_id: string
    title: string
    status: ReportStatus
    revision: number
  }>
  revisions: ActivityRevision[]
}

export interface CsvImportRowPreview {
  row_number: number
  status: 'ready' | 'duplicate' | 'conflict' | 'error' | 'needs_physical_quantity' | string
  raw: Record<string, string>
  parsed?: Record<string, unknown> | null
  duplicate_of_record_id?: string | null
  errors: string[]
  warnings: string[]
}

export interface CsvImportPreview {
  mode: 'csv_ledger' | 'csv_stage'
  total_rows: number
  ready_count: number
  duplicate_count: number
  conflict_count: number
  error_count: number
  missing_quantity_count?: number
  rows: CsvImportRowPreview[]
}

export interface TallyVoucherRow {
  row_number: number
  voucher_number?: string | null
  voucher_type: 'normal' | 'credit_note' | 'return' | string
  date?: string | null
  period_label?: string | null
  issuer?: string | null
  line_number?: number | null
  item_name: string
  record_kind?: RecordKind | null
  physical_quantity: number | null
  physical_unit: string | null
  amount_inr: number | null
  status: 'ready' | 'duplicate' | 'conflict' | 'needs_physical_quantity' | 'credit_note' | 'error' | string
  warnings: string[]
  errors: string[]
}

export interface TallyPreview {
  source_format: 'tallyprime_xml' | 'csv' | string
  total_rows: number
  ready: number
  duplicates: number
  conflicts: number
  missing_quantity: number
  credit_notes: number
  errors: number
  detected_columns?: string[]
  suggested_mapping?: Record<string, string>
  rows: TallyVoucherRow[]
}

export interface TallyMapping {
  id: string
  org_id: string
  name: string
  package_type: 'tallyprime' | 'other_csv' | 'generic_accounting' | string
  mapping_json: Record<string, string>
  created_at?: string
}

export interface ExtractionField<T = string | number | null> {
  field_name?: string
  value: T
  unit?: string | null
  source_page?: number | null
  source_excerpt?: string | null
  review_status: 'extracted' | 'missing' | 'needs_review' | 'confirmed' | 'edited' | string
  notes?: string | null
}

export interface ExtractionSuggestion {
  id?: string
  document_id?: string
  record_kind?: RecordKind
  activity_name?: ExtractionField<string | null>
  issuer?: ExtractionField<string | null>
  invoice_number?: ExtractionField<string | null>
  account_number?: ExtractionField<string | null>
  issue_date?: ExtractionField<string | null>
  billing_period?: ExtractionField<string | null>
  consumed_kwh?: ExtractionField<number | null>
  meter_reading_kwh?: ExtractionField<number | null>
  contract_demand_kva?: ExtractionField<number | null>
  bill_amount_inr?: ExtractionField<number | null>
  fuel_type?: ExtractionField<string | null>
  fuel_quantity?: ExtractionField<number | null>
  fuel_unit?: ExtractionField<string | null>
  material_name?: ExtractionField<string | null>
  material_quantity?: ExtractionField<number | null>
  material_unit?: ExtractionField<string | null>
  line_number?: number | null
  warnings?: string[]
}

export interface DocumentItem {
  id: string
  org_id: string
  facility_id: string
  period_id?: string | null
  original_filename: string
  mime_type: string
  size_bytes: number
  page_count?: number | null
  storage_status: 'stored' | 'deleted' | string
  extraction_status: 'uploaded' | 'extracted' | 'confirmed' | 'manual_required' | 'failed' | string
  extraction_source?: string | null
  consent_mode?: ConsentMode | null
  redacted_text_snippet?: string | null
  extracted_suggestions?: ExtractionSuggestion[]
  warnings?: string[]
  created_at: string
  updated_at?: string
}

export interface FactorVersion {
  id?: string
  code: string
  activity: string
  scope: 1 | 2 | 3
  category: string
  geography: string
  unit: string
  year: number | null
  value: number | string
  ghg_basis: string
  publication?: string | null
  authority?: string | null
  source_citation?: string | null
  source_url?: string | null
  page_or_table?: string | null
  original_unit?: string | null
  conversion_factor?: number | string | null
  conversion_note?: string | null
  methodology?: string | null
  verification_state?: FactorVerificationState | string | null
  applicability_status?: string | null
  biogenic_co2_memo_per_unit?: number | string | null
  effective_from?: string | null
  effective_to?: string | null
  version_tag: string
  is_illustrative: boolean
  review_status: 'draft' | 'pending' | 'approved' | 'reference' | 'reference_unverified' | 'illustrative_demo' | 'retired' | 'deprecated' | string
  notes?: string | null
  org_id?: string | null
  immutable?: boolean
  tier?: string
  requires_owner_approval?: boolean
}

export interface FactorAdoptReferenceRequest {
  code: string
  version_tag?: string | null
  custom_code?: string | null
  custom_version_tag?: string | null
  effective_from?: string | null
  effective_to?: string | null
}

export interface FactorAuditGuidanceItem {
  category?: string
  code?: string
  topic?: string
  title?: string
  status?: string
  applicability_status?: string
  summary?: string
  guidance?: string
  range_note?: string | null
  source_citation?: string | null
  source_url?: string | null
  [key: string]: unknown
}

export interface FactorAuditGuidanceResponse {
  guidance: FactorAuditGuidanceItem[]
  note: string
}

export interface UpgradeOption {
  id: string
  org_id?: string | null
  facility_id?: string | null
  title: string
  category?: string | null
  description?: string | null
  upfront_cost_inr: number | string | null
  monthly_kwh_saved: number | string | null
  monthly_savings_json?: Record<string, unknown> | unknown[] | null
  extra_annual_cost_inr: number | string
  tariff_inr_per_kwh?: number | string | null
  lifetime_years: number
  discount_rate?: number | string | null
  depends_on_id?: string | null
  depends_on?: string[]
  mutually_exclusive_group?: string | null
  overlap_group?: string | null
  compatibility_group?: string | null
  action_type?: string | null
  is_zero_investment_candidate?: boolean
  is_mandatory?: boolean
  lead_time_days?: number | null
  deadline_date?: string | null
  downtime_hours?: number | string | null
  production_impact_note?: string | null
  risks_note?: string | null
  implementation_steps_json?: string[] | Record<string, unknown> | null
  required_inputs_json?: string[] | Record<string, unknown> | null
  verification_method?: string | null
  resource_caps_json?: Record<string, number | string> | null
  avoided_fuel_json?: Record<string, unknown> | Array<Record<string, unknown>> | null
  avoided_material_json?: Record<string, unknown> | Array<Record<string, unknown>> | null
  payback_ceiling_months?: number | string | null
  is_tariff_shift_only?: boolean
  is_private?: boolean
  evidence_source?: string | null
  is_demo: boolean
  version?: number
  created_at?: string
}

export interface EvaluatedUpgradeOption {
  option: UpgradeOption
  annual_kwh_avoided: number
  annual_gross_savings_inr: number
  annual_extra_cost_inr?: number
  annual_net_savings_inr: number
  simple_payback_months: number | null
  payback_note?: string | null
  annual_avoided_tco2e: number | null
  carbon_status?: string | null
  simple_annual_return_pct: number | null
  npv_inr: number | null
  irr_pct: number | null
  irr_status: 'computed' | 'undefined' | 'multiple_roots' | 'missing_inputs' | string
  irr_note?: string | null
  eligible: boolean
  ineligible_reason_codes?: string[]
  ineligible_reasons?: string[]
  missing_fields?: string[]
  exclusion_reason?: string | null
  rank?: number | null
  explanation_en?: string | null
  explanation_hi?: string | null
}

export interface RejectedAction {
  id: string
  name: string
  reason_codes: string[]
  reasons: string[]
  missing_fields: string[]
}

export interface OperationalChecklistItem {
  id: string
  category?: string
  title_en: string
  title_hi: string
  description_en?: string
  description_hi?: string
  checks_en?: string[]
  checks_hi?: string[]
  safety_note_en?: string | null
  safety_note_hi?: string | null
  carbon_impact_note_en?: string | null
  carbon_impact_note_hi?: string | null
  is_tariff_shift_only?: boolean
  evidence_status?: string
  [key: string]: unknown
}

export interface OperationalChecklistsResponse {
  planning_mode: string
  disclaimer: string
  checklists: OperationalChecklistItem[]
}

export interface OptimizerVerification {
  passed: boolean
  checks?: Array<{ name?: string; passed?: boolean; detail?: string; [key: string]: unknown }>
  errors?: string[]
  recomputed?: Record<string, unknown>
  [key: string]: unknown
}

export interface BudgetOptimizationRequest {
  facility_id?: string | null
  period_id?: string | null
  budget_inr: number
  tariff_inr_per_kwh?: number | null
  objective: OptimizationObjective
  planning_mode?: PlanningMode | null
  target_tco2e_reduction?: number | null
  carbon_weight?: number
  lifetime_years?: number
  discount_rate_pct?: number
  baseline_annual_kwh?: number | null
  electricity_factor_kg_per_kwh?: number | null
  max_downtime_hours?: number | null
  max_lead_time_days?: number | null
  max_deadline_date?: string | null
  max_payback_months?: number | null
  max_production_impact?: string | null
  resource_caps?: Record<string, number> | null
  overlap_mode?: 'disallow_multiple' | 'allow_all_unmodeled'
  reference_date?: string | null
  include_checklists?: boolean
  checklist_evidence?: Record<string, unknown> | null
  max_nodes?: number
  time_limit_ms?: number
  language?: Language
}

export interface BudgetOptimizationResult {
  objective: OptimizationObjective
  planning_mode?: PlanningMode | string
  data_status?: string
  solver_status: SolverStatus | string
  selection_method: string
  is_globally_optimal: boolean
  fallback_used: boolean
  timed_out: boolean
  runtime_ms: number
  nodes_explored: number
  status_reason?: string | null
  verifier_passed: boolean
  verification?: OptimizerVerification | null
  method_note?: string | null
  constraints_applied?: Array<Record<string, unknown> | string> | Record<string, unknown>
  budget_inr: number
  tariff_inr_per_kwh: number | null
  discount_rate_pct: number
  lifetime_years: number
  electricity_factor_kg_per_kwh: number | null
  baseline_annual_kwh?: number | null
  eligible_options: EvaluatedUpgradeOption[]
  ineligible_options: EvaluatedUpgradeOption[]
  all_options?: EvaluatedUpgradeOption[]
  chosen_actions: EvaluatedUpgradeOption[]
  rejected_actions: RejectedAction[]
  recommended_single?: EvaluatedUpgradeOption | null
  selected_option_ids: string[]
  portfolio: {
    method: string
    is_globally_optimal: boolean
    selected_count?: number
    selected_option_ids: string[]
    selected_titles: string[]
    total_upfront_inr: number
    total_upfront_cost_inr?: number
    remaining_budget_inr: number | null
    total_annual_kwh_avoided?: number
    total_annual_gross_savings_inr?: number
    total_annual_extra_cost_inr?: number
    total_annual_net_savings_inr: number
    total_annual_avoided_tco2e: number | null
    total_npv_inr?: number
    blended_payback_months?: number | null
    combined_payback_months: number | null
    portfolio_irr_pct?: number | null
    portfolio_irr_status?: string | null
    total_downtime_hours?: number
    resource_usage?: Record<string, number>
    energy_capped_at_baseline?: boolean
    skipped_during_selection?: Array<{ id: string; reason_code?: string; reason?: string }>
    explanation_en?: string | null
    explanation_hi?: string | null
  }
  checklists?: OperationalChecklistItem[]
  is_demo?: boolean
  assumptions?: string[]
  assumptions_detail?: Record<string, unknown>
  summary_en?: string | null
  summary_hi?: string | null
  warnings?: string[]
}

export interface SavedScenario {
  id: string
  org_id: string
  facility_id?: string | null
  period_id?: string | null
  name: string
  description?: string | null
  budget_inr?: number
  tariff_inr_per_kwh?: number
  objective?: OptimizationObjective | string
  planning_mode?: PlanningMode | string | null
  target_tco2e_reduction?: number | null
  baseline_snapshot_id?: string | null
  solver_status?: SolverStatus | string | null
  is_globally_optimal?: boolean | null
  constraints_json?: Record<string, unknown> | null
  evidence_versions_json?: Record<string, unknown> | string[] | null
  selected_option_ids?: string[]
  parameters_json: Record<string, unknown>
  results_json?: Record<string, unknown> | null
  is_projected: boolean
  version: number
  created_at: string
  updated_at?: string
}

export interface ImplementationReading {
  id: string
  implementation_id: string
  reading_date?: string | null
  period_label: string
  period_start?: string | null
  period_end?: string | null
  duration_days?: number | null
  measured_kwh_saved: number | string | null
  measured_cost_savings_inr: number | string | null
  measured_tco2e_avoided: number | string | null
  actual_spend_inr?: number | string | null
  actual_operating_cost_inr?: number | string | null
  production_quantity?: number | string | null
  production_unit?: string | null
  tariff_inr_per_kwh?: number | string | null
  factor_version_tag?: string | null
  meter_reading_start?: number | string | null
  meter_reading_end?: number | string | null
  meter_delta?: number | string | null
  overlap_group?: string | null
  evidence_document_ids?: string[]
  verification_tier?: ImplementationVerificationTier | string | null
  is_comparable?: boolean | null
  data_status?: 'measured' | 'estimated' | string | null
  notes?: string | null
  recorded_at: string
}

export type ImplementationWorkflowStatus =
  | 'recommended'
  | 'shortlisted'
  | 'approved'
  | 'scheduled'
  | 'implemented'
  | 'monitoring'
  | 'evaluated'
  | 'closed'
  | 'paused'
  | 'planned'
  | 'in_progress'
  | 'completed'
  | 'cancelled'

export type ImplementationVerificationTier =
  | 'self_reported'
  | 'estimated'
  | 'independently_verified'

export interface FrozenForecast {
  is_immutable: boolean
  frozen_at: string
  frozen_before_status: string
  source_upgrade_option_id?: string | null
  source_scenario_id?: string | null
  overlap_group?: string | null
  expected_monthly_kwh_saved?: string | null
  expected_annual_kwh_saved?: string | null
  expected_annual_savings_inr?: string | null
  planned_upfront_cost_inr?: string | null
  planned_annual_extra_cost_inr?: string | null
  baseline_tariff_inr_per_kwh?: string | null
  projected_annual_avoided_tco2e?: string | null
  factor_version_tag?: string | null
}

export interface ImplementationItem {
  id: string
  org_id: string
  facility_id?: string | null
  upgrade_option_id?: string | null
  scenario_id?: string | null
  target_id?: string | null
  title: string
  status: ImplementationWorkflowStatus | string
  workflow_stage?: string | null
  is_legacy_status?: boolean
  legacy_workflow_equivalents?: string[] | null
  overlap_group?: string | null
  start_date?: string | null
  implemented_date?: string | null
  target_completion_date?: string | null
  planned_upfront_cost_inr?: number | string | null
  actual_upfront_cost_inr?: number | string | null
  planned_annual_extra_cost_inr?: number | string | null
  actual_annual_extra_cost_inr?: number | string | null
  expected_monthly_kwh_saved?: number | string | null
  projected_annual_savings_inr?: number | string | null
  projected_annual_avoided_tco2e?: number | string | null
  frozen_forecast_json?: FrozenForecast | null
  is_forecast_frozen?: boolean
  evidence_document_ids?: string[]
  verification_tier?: ImplementationVerificationTier | string | null
  notes?: string | null
  readings: ImplementationReading[]
  version: number
  created_at?: string
}

export interface MonthlyTrendPoint {
  period_id?: string | null
  period_label: string
  month_key: string
  total_tco2e: number
  scope1_tco2e: number
  scope2_tco2e: number
  scope3_tco2e: number
  production_quantity?: number | null
  production_unit?: string | null
  production_units_present?: string[]
  production_unit_mismatch?: boolean
  intensity_per_unit?: number | null
  intensity_tco2e_per_unit?: number | null
  intensity_kg_per_unit?: number | null
  intensity_kg_per_unit_exact?: string | null
  revenue_inr?: number | null
  revenue_intensity_kg_per_lakh?: number | null
  revenue_intensity_kg_per_lakh_exact?: string | null
  electricity_kwh?: number | null
  electricity_per_unit_kwh?: number | null
  fuel_totals?: Array<{ fuel_type: string; unit: string; quantity: number; [key: string]: unknown }>
  duration_days?: number | null
  is_partial: boolean
  is_projected: boolean
}

export interface DecompositionBridge {
  from_period: string
  to_period: string
  previous_tco2e: number
  current_tco2e: number
  total_change_tco2e: number
  consumption_change_tco2e: number
  factor_update_tco2e: number
  production_effect_t?: number | null
  efficiency_effect_t?: number | null
  factor_effect_t?: number | null
  unexplained_residual_t?: number | null
  bridge_reconciles?: boolean
  by_activity?: Array<Record<string, unknown>>
  notes?: string | null
}

export interface ComparabilityCheckItem {
  check: string
  status: 'ok' | 'info' | 'warning' | 'mismatch' | string
  message_en: string
  message_hi: string
  details?: Record<string, unknown>
}

export interface FuelIntensityComparison {
  fuel_type: string
  unit: string
  output_unit?: string | null
  status: string
  baseline_qty: number | null
  current_qty: number | null
  change_qty: number | null
  change_pct: number | null
  baseline_per_output_unit: number | null
  current_per_output_unit: number | null
  intensity_change_pct: number | null
}

export interface PeriodComparisonResult {
  baseline_period_id?: string
  current_period_id?: string
  baseline_snapshot_id?: string
  current_snapshot_id?: string
  baseline_period: string
  current_period: string
  is_comparable: boolean
  comparability_checks: ComparabilityCheckItem[]
  warning_codes: string[]
  warnings_en: string[]
  warnings_hi: string[]
  flags: {
    falling_total_worsening_efficiency: boolean
    rising_production_improving_intensity: boolean
    rising_total_improving_efficiency: boolean
    falling_total_improving_efficiency: boolean
    rising_total_worsening_efficiency: boolean
    output_comparable: boolean
  }
  absolute: {
    baseline_tco2e: number
    current_tco2e: number
    abs_change_t: number
    abs_change_pct: number | null
    baseline_daily_avg_t?: number | null
    current_daily_avg_t?: number | null
    by_scope?: Record<string, { baseline_t: number; current_t: number; delta_t: number }>
  }
  abs_change_t: number
  abs_change_pct: number | null
  output_change_pct: number | null
  production_unit: string | null
  baseline_intensity_kg: number | null
  current_intensity_kg: number | null
  baseline_intensity_t: number | null
  current_intensity_t: number | null
  intensity_change_pct: number | null
  expected_emissions_t: number | null
  adjusted_saving_t: number | null
  production_and_intensity: {
    baseline_qty: number | null
    current_qty: number | null
    output_change_abs: number | null
    output_change_pct: number | null
    baseline_unit: string | null
    current_unit: string | null
    baseline_intensity_kg_per_unit: number | null
    current_intensity_kg_per_unit: number | null
    baseline_intensity_t_per_unit: number | null
    current_intensity_t_per_unit: number | null
    intensity_change_kg_per_unit: number | null
    intensity_change_pct: number | null
    expected_emissions_t: number | null
    adjusted_saving_t: number | null
    adjusted_saving_sign_convention?: string
  }
  decomposition: {
    method: string
    production_effect_t: number | null
    efficiency_effect_t: number | null
    factor_effect_t: number | null
    unexplained_residual_t: number
    total_change_t: number
    bridge_reconciles: boolean
    exact?: Record<string, string | null>
    note_en?: string
    note_hi?: string
    line_bridge?: Record<string, unknown> | null
  }
  exact?: Record<string, string | null>
  electricity_intensity?: {
    baseline_kwh?: number | null
    current_kwh?: number | null
    change_kwh?: number | null
    change_pct?: number | null
    baseline_kwh_per_unit?: number | null
    current_kwh_per_unit?: number | null
    intensity_change_pct?: number | null
    output_unit?: string | null
    [key: string]: unknown
  } | null
  fuel_intensities: FuelIntensityComparison[]
  revenue_intensity?: {
    is_private: boolean
    basis: string
    baseline_revenue_inr: number | null
    current_revenue_inr: number | null
    baseline_intensity_kg_per_lakh: number | null
    current_intensity_kg_per_lakh: number | null
    intensity_change_pct: number | null
    caveat_en: string
    caveat_hi: string
  } | null
  factor_changes: Array<Record<string, unknown>>
  summary_en: string
  summary_hi: string
  uncertainty_note_en: string
  uncertainty_note_hi: string
}

export interface ForecastResult {
  facility_id: string
  history_months_count: number
  has_sufficient_history: boolean
  has_seasonality: boolean
  status_label: 'ready' | 'insufficient_history' | string
  message: string
  horizon_months: number
  missing_months: string[]
  history: MonthlyTrendPoint[]
  forecast: MonthlyTrendPoint[]
  decomposition?: DecompositionBridge | null
  period_comparison?: PeriodComparisonResult | null
  method?: string | null
  is_projected: true
}

export interface BuyerReportPayload {
  facility_label: string
  period_label: string
  coverage_status: string
  is_partial: boolean
  scope1_tco2e: number
  scope2_tco2e: number
  scope3_tco2e: number
  total_tco2e: number
  intensity_per_unit: number | null
  production_unit: string | null
  methodology: string
  factor_versions: string[]
  exclusion_count: number
  inclusions_summary: string
  exclusions_summary: string
  approval_date: string | null
  report_revision: number
  boundary_note: string | null
  is_demo: boolean
  disclaimer: string
}

export interface ReportRevision {
  id: string
  report_id: string
  revision: number
  status_at_snapshot: ReportStatus
  allowlisted_payload_json: BuyerReportPayload
  internal_payload_json?: Record<string, unknown> | null
  calculation_snapshot_id?: string | null
  factor_versions_json: string[]
  approval_date?: string | null
  approved_by_user_id?: string | null
  invalidated_reason?: string | null
  created_at: string
}

export interface Report {
  id: string
  org_id: string
  facility_id: string
  period_id: string
  title: string
  report_type: 'buyer_report' | 'internal_report'
  status: ReportStatus
  current_revision: number
  calculation_snapshot_id?: string | null
  boundary_note?: string | null
  superseded_by_report_id?: string | null
  approved_by_user_id?: string | null
  approved_at?: string | null
  shared_at?: string | null
  withdrawn_at?: string | null
  buyer_payload?: BuyerReportPayload | null
  internal_payload?: Record<string, unknown> | null
  invalidated_reason?: string | null
  blocking_issues?: string[]
  version: number
  created_at?: string
  updated_at?: string
}

export interface AccessGrant {
  id: string
  report_id: string
  report_revision: number
  supplier_org_id: string
  buyer_org_id?: string | null
  buyer_relationship_id?: string | null
  buyer_user_id?: string | null
  buyer_label?: string | null
  granted_by_user_id: string
  granted_at: string
  expires_at?: string | null
  revoked_at?: string | null
}

export interface BuyerRollup {
  reports_included: number
  total_tco2e: number | null
  unit_warning?: string | null
  missing_sites: string[]
  overlapping_boundaries: string[]
  facilities: Array<{
    facility_label: string
    period_label: string
    report_revision: number
    coverage_status: string
    is_partial: boolean
    total_tco2e: number
    boundary_note: string | null
    is_demo: boolean
  }>
  disclaimer: string
}

export interface ClarificationMessage {
  id: string
  thread_id: string
  sender_user_id: string
  sender_name?: string | null
  sender_role: Role | string
  body: string
  created_at: string
}

export interface ClarificationThread {
  id: string
  report_id: string
  supplier_org_id: string
  buyer_org_id?: string | null
  subject: string
  status: 'open' | 'answered' | 'closed' | string
  messages: ClarificationMessage[]
  created_at: string
  updated_at?: string
}

export interface PilotMetric {
  id: string
  org_id: string
  facility_id?: string | null
  period_id?: string | null
  preparation_minutes: number | string | null
  unresolved_differences_count: number | null
  buyer_followup_questions_count: number | null
  notes?: string | null
  recorded_by_user_id?: string | null
  created_at?: string
}

export interface AuditEvent {
  id: string
  org_id?: string | null
  facility_id?: string | null
  actor_user_id?: string | null
  actor_name?: string | null
  action: string
  entity_type: string
  entity_id?: string | null
  summary_safe: string
  metadata_safe_json?: Record<string, unknown> | null
  created_at: string
}

// ============================================================
// Phase 1: Voice Entry Parser (/api/ledger/voice/parse)
// ============================================================

export type VoiceParseLanguage = 'en' | 'hi' | 'hinglish'

export interface VoiceDraftItem {
  draft_index: number
  source_clause: string
  record_kind: RecordKind
  activity_name: string
  fuel_or_material_type: string | null
  quantity: number | null
  quantity_exact: string | null
  original_unit: string | null
  normalised_quantity: number | null
  normalised_quantity_exact: string | null
  normalised_unit: string | null
  unit_conversion_note: string | null
  amount_inr: number | null
  amount_inr_exact: string | null
  issue_date: string | null
  date_is_ambiguous: boolean
  possible_dates: string[]
  purchase_vs_consumption: string | null
  facility_id: string | null
  facility_name: string | null
  facility_hint: string | null
  period_id: string | null
  period_label: string | null
  entry_method: 'voice_local' | string
  estimation_status: EstimationStatus | string
  review_status: 'draft' | string
  flags: string[]
  warnings: string[]
  ready_to_save: boolean
}

export interface VoiceParseRequest {
  transcript: string
  reference_date?: string | null
  language?: VoiceParseLanguage | null
  facility_id?: string | null
  period_id?: string | null
}

export interface VoiceParseResponse {
  transcript: string
  language: VoiceParseLanguage | string
  reference_date: string
  drafts: VoiceDraftItem[]
  draft_count: number
  requires_review: boolean
  auto_approved: boolean
  auto_saved: boolean
  raw_audio_stored: boolean
  external_api_called: boolean
  privacy_notice: string
  unresolved_warnings: string[]
}

// ============================================================
// Phase 1: Data Quality & Evidence Review (/api/evidence/*)
// ============================================================

export interface CoverageMetric {
  numerator: number | null
  denominator: number | null
  missing_penalty?: number
  ratio: number | null
  ratio_exact?: string | null
  pct: number | null
  formula: string
  description: string
  is_separate_from_period_completeness?: boolean
  manual_only_count?: number
  voice_local_count?: number
  [key: string]: unknown
}

export interface SelfAssessmentBreakdownItem {
  weight: number
  score: number | null
  score_exact?: string | null
  numerator: number | null
  denominator: number | null
  missing_record_slots_penalty?: number
  formula: string
}

export interface SelfAssessmentResult {
  score: number | null
  score_exact: string | null
  scale_max: number
  status: 'strong' | 'moderate' | 'needs_attention' | 'insufficient_information' | string
  insufficient_reasons: string[]
  weights: Record<string, number>
  components: Record<string, SelfAssessmentBreakdownItem>
  monotonicity_guarantee?: string
  disclaimer: string
}

export interface EvidenceNextInput {
  code: string
  action_en: string
  action_hi: string
}

export interface EvidenceExpectedConfig {
  configured: boolean
  source?: string | null
  categories?: string[]
  min_docs?: number | null
  min_records_by_category?: Record<string, number>
  [key: string]: unknown
}

export interface EvidenceSummary {
  facility_id: string
  facility_name?: string | null
  period_id: string | null
  period_label?: string | null
  is_demo_sandbox?: boolean
  as_of_date: string
  expected_inventory_configured: boolean
  expected_evidence_source?: string | null
  expected_evidence: EvidenceExpectedConfig
  counts: Record<string, number>
  breakdowns: {
    source_type_all: Record<string, number>
    source_type_active: Record<string, number>
    estimation_status_all: Record<string, number>
    estimation_status_active: Record<string, number>
    review_status: Record<string, number>
    duplicate_status: Record<string, number>
    missing_expected_records: Array<Record<string, unknown> | string>
    present_expected_categories: string[]
  }
  coverage: {
    known_emissions_coverage: CoverageMetric
    document_backed_coverage: CoverageMetric
    manual_coverage: CoverageMetric
    estimated_coverage: CoverageMetric
    record_completeness: CoverageMetric
    approved_factor_coverage: CoverageMetric
    period_expected_completeness: CoverageMetric
    [key: string]: CoverageMetric
  }
  freshness: {
    as_of_date: string
    latest_record_date: string | null
    days_since_latest_record: number | null
    latest_snapshot_at: string | null
    days_since_latest_snapshot: number | null
    snapshot_id: string | null
  }
  missing_evidence: Array<Record<string, unknown> | string>
  open_conflicts: number
  pending_physical_quantity: number
  self_assessment: SelfAssessmentResult
  next_inputs: EvidenceNextInput[]
  drilldown_ids: Record<string, string[]>
}

export interface EvidenceDrilldownRevision {
  id: string
  revision: number
  change_reason?: string | null
  changed_by_user_id?: string | null
  changed_at?: string | null
  previous_snapshot?: Record<string, unknown> | null
  new_snapshot?: Record<string, unknown> | null
}

export interface EvidenceDrilldownItem {
  record_id: string
  facility_id: string
  period_id: string
  record_kind: RecordKind | string
  activity_name: string
  fuel_or_material_type?: string | null
  source_type: string
  source_type_explicit?: boolean
  entry_method?: string | null
  estimation_status: EstimationStatus | string
  review_status: ReviewStatus | string
  duplicate_status: DuplicateStatus | string
  duplicate_of_record_id?: string | null
  linked_purchase_record_id?: string | null
  document_id?: string | null
  document_filename?: string | null
  document_storage_status?: string | null
  import_batch_id?: string | null
  document_number?: string | null
  issuer?: string | null
  internal_ref?: string | null
  source_page?: number | null
  source_excerpt?: string | null
  source_note?: string | null
  issue_date?: string | null
  billing_period_start?: string | null
  billing_period_end?: string | null
  original_quantity?: string | null
  original_unit?: string | null
  normalised_quantity?: string | null
  normalised_unit?: string | null
  unit_conversion_note?: string | null
  amount_inr?: string | null
  voucher_type?: string | null
  calculation?: {
    snapshot_id?: string | null
    formula?: string | null
    emissions_kg?: string | number | null
    emissions_tco2e?: string | number | null
    emissions_tco2e_exact?: string | null
    factor?: Record<string, unknown> | null
  } | null
  approval: {
    approved_by_user_id?: string | null
    approved_at?: string | null
  }
  revision: number
  revision_history: EvidenceDrilldownRevision[]
}

export interface EvidenceDrilldownResponse {
  facility_id: string
  period_id: string | null
  metric: string | null
  record_id: string | null
  count: number
  items: EvidenceDrilldownItem[]
}

export interface EvidenceAlert {
  alert_key: string
  metric_type: string
  severity: AnomalySeverity | string
  facility_id: string
  period_id: string | null
  title_en: string
  title_hi: string
  observed_value: string | null
  expected_value: string | null
  method: string
  history_count: number
  threshold: string | null
  seasonal_caveat_en?: string | null
  seasonal_caveat_hi?: string | null
  evidence_ids: string[]
  document_ids: string[]
  suggested_action_en: string
  suggested_action_hi: string
  explanation_en: string
  explanation_hi: string
  review_status: AnomalyReviewStatus | string
  reason?: string | null
  reviewed_by_user_id?: string | null
  reviewed_at?: string | null
}

export interface EvidenceAlertsResponse {
  facility_id: string
  period_id: string | null
  alert_count: number
  counts_by_severity: Record<string, number>
  counts_by_status: Record<string, number>
  rules: Record<string, unknown>
  disclaimer: string
  alerts: EvidenceAlert[]
}

export interface EvidenceAlertReviewRequest {
  facility_id: string
  period_id?: string | null
  status: AnomalyReviewStatus
  reason?: string | null
}

export interface EvidenceAlertReviewResponse {
  id: string
  org_id: string
  facility_id: string
  period_id: string | null
  alert_key: string
  metric_type: string
  severity: AnomalySeverity | string
  review_status: AnomalyReviewStatus | string
  observed_value: string | null
  expected_value: string | null
  method: string
  evidence_ids: string[]
  reason: string | null
  reviewed_by_user_id: string | null
  reviewed_at: string | null
}

export interface EvidenceExpectationsUpdateRequest {
  facility_id: string
  period_id?: string | null
  expected_evidence: Record<string, unknown> | string[] | null
  expected_version?: number | null
}

export interface EvidenceExpectationsUpdateResponse {
  target_type: 'facility' | 'reporting_period' | string
  facility_id: string
  period_id: string | null
  expected_evidence_configured: boolean
  expected_evidence: Record<string, unknown> | null
  version: number
}

// ============================================================
// Phase 2: MSME Green Financing Schemes & Simulator (/api/financing/*)
// ============================================================

export type SchemeVerificationStatus =
  | 'verified_active'
  | 'verification_required'
  | 'expired_inactive'

export type SchemeAssistanceType =
  | 'grant'
  | 'capital_subsidy'
  | 'interest_subvention'
  | 'concessional_debt'
  | 'audit_support'

export type SchemeMatchStatus =
  | 'potential_match'
  | 'more_information_needed'
  | 'verification_required'
  | 'does_not_match'
  | 'expired_inactive'

export type DisbursementTiming =
  | 'upfront'
  | 'reimbursement'
  | 'annual_subvention'

export interface FinancingSchemeSource {
  title: string
  source_url: string | null
  published_date: string | null
  notes?: string | null
}

export interface FinancingSchemeCriterion {
  id: string
  field: string
  description_en: string
  description_hi: string
}

export interface FinancingScheme {
  code: string
  name: string
  short_name: string
  authority: string
  sources: FinancingSchemeSource[]
  application_url: string | null
  effective_date: string | null
  expiry_date: string | null
  last_checked_date: string
  verification_status: SchemeVerificationStatus
  effective_status: SchemeVerificationStatus
  verification_notes: string
  eligible_sectors: string[]
  eligible_sectors_display: string
  msme_size_tiers: Array<'micro' | 'small' | 'medium'>
  geography: string
  clusters: string[]
  cluster_restricted: boolean
  clusters_note: string
  technology_restrictions: string[]
  technology_restrictions_display: string
  brownfield_only: boolean
  limits: Record<string, string | number | null>
  assistance_types: SchemeAssistanceType[]
  summary_en: string
  summary_hi: string
  required_paperwork: string[]
  exclusions: string[]
  criteria: FinancingSchemeCriterion[]
}

export interface FinancingSchemesListResponse {
  registry_version: string
  last_checked_date: string
  reference_date: string
  total: number
  disclaimer: string
  disclaimer_hi: string
  schemes: FinancingScheme[]
}

export interface SchemeCriterionResult {
  criterion_id: string
  field: string
  outcome: 'passed' | 'failed' | 'unknown'
  reason_en: string
  reason_hi: string
}

export interface SchemeMatchItem {
  code: string
  name: string
  short_name: string
  authority: string
  verification_status: SchemeVerificationStatus
  status: SchemeMatchStatus
  estimated_assistance_inr: number | null
  confirmed_assistance_inr: number | null
  is_confirmed_amount: boolean
  external_verification_required?: boolean
  indicative_policy_rule: string | null
  criterion_results: SchemeCriterionResult[]
  missing_inputs: string[]
  assistance_types: SchemeAssistanceType[]
  application_url: string | null
  last_checked_date: string
  expiry_date: string | null
  verification_notes: string
  required_paperwork: string[]
  summary_en: string
  summary_hi: string
  disclaimer: string
  disclaimer_hi: string
}

export interface SchemeMatchRequest {
  msme_size?: 'micro' | 'small' | 'medium' | null
  sector?: string | null
  state?: string | null
  cluster?: string | null
  technology_category?: string | null
  project_cost_inr?: number | null
  zed_certified?: boolean | null
  existing_loan_flag?: boolean | null
  reference_date?: string | null
}

export interface SchemeMatchResponse {
  registry_version: string
  last_checked_date: string
  reference_date: string
  inputs_received: Record<string, unknown>
  summary_counts: Record<string, number>
  disclaimer: string
  disclaimer_hi: string
  matches: SchemeMatchItem[]
}

export interface FinancingSimulateRequest {
  capex_inr: number
  tenure_months: number
  annual_interest_rate_pct?: number
  grant_inr?: number
  capital_subsidy_inr?: number
  interest_subvention_pct?: number
  interest_subvention_years?: number | null
  upfront_fees_inr?: number
  borrower_contribution_inr?: number | null
  loan_principal_inr?: number | null
  annual_energy_savings_inr?: number | null
  annual_extra_cost_inr?: number
  disbursement_timing?: DisbursementTiming
  lifetime_years?: number
  scheme_code?: string | null
}

export interface FinancingAmortizationYear {
  year: number
  opening_balance_inr: number
  payments_inr: number
  principal_inr: number
  interest_inr: number
  subvention_rebate_inr: number
  reimbursement_inr: number
  closing_balance_inr: number
  net_cash_flow_project_inr: number | null
  net_cash_flow_borrower_inr: number | null
  cumulative_borrower_cash_flow_inr: number | null
}

export interface FinancingSimulateResponse {
  capex_inr: number
  grant_inr: number
  capital_subsidy_inr: number
  total_capital_benefits_inr: number
  interest_subvention_pct: number
  applied_interest_subvention_pct: number
  interest_subvention_years: number | null
  upfront_fees_inr: number
  borrower_contribution_inr: number
  borrower_day0_outlay_inr: number
  loan_principal_inr: number
  annual_interest_rate_pct: number
  effective_annual_interest_rate_pct: number
  contractual_loan_rate_pct: number
  disbursement_timing: DisbursementTiming
  tenure_months: number
  lifetime_years: number
  emi_inr: number
  base_emi_inr: number
  effective_rate_emi_inr: number
  total_repaid_inr: number
  total_interest_inr: number
  total_subvention_benefit_inr: number
  net_interest_paid_inr: number
  total_borrowing_cost_inr: number
  annual_energy_savings_inr: number | null
  annual_extra_cost_inr: number
  net_annual_cash_flow_project_inr: number | null
  net_annual_cash_flow_borrower_year1_inr: number | null
  net_annual_cash_flow_borrower_operating_year1_inr: number | null
  project_simple_payback_months: number | null
  borrower_payback_months: number | null
  amortization_summary: FinancingAmortizationYear[]
  base_vs_financed: {
    base_unlevered: {
      capex_inr: number
      annual_net_cash_flow_inr: number | null
      simple_payback_months: number | null
    }
    financed_levered: {
      day0_outlay_inr: number
      loan_principal_inr: number
      emi_inr: number
      total_borrowing_cost_inr: number
      year1_net_cash_flow_inr: number | null
      payback_months: number | null
    }
  }
  double_counting_check: {
    passed: boolean
    rule: string
    capex_inr: number
    funding_target_inr: number
    principal_plus_equity_inr: number
    reimbursement_year1_inr: number
  }
  scheme_reference: Record<string, unknown> | null
  disbursement_note_en: string
  disbursement_note_hi: string
  unknown_inputs: string[]
  assumptions: string[]
}

export interface FinancingScenario {
  id: string
  org_id: string
  facility_id: string | null
  upgrade_option_id: string | null
  scheme_code: string | null
  scheme_version: string | null
  name: string
  inputs_json: FinancingSimulateRequest
  result_json: FinancingSimulateResponse
  created_by_user_id: string | null
  version: number
  created_at: string | null
  updated_at: string | null
}

// ============================================================
// Phase 2: Buyer Reduction Targets & Counterproposals (/api/targets/*)
// ============================================================

export type TargetMetric = 'absolute_tco2e' | 'intensity_kg_per_unit'

export type TargetStatus =
  | 'draft'
  | 'proposed'
  | 'accepted'
  | 'counter_proposed'
  | 'rejected'
  | 'in_progress'
  | 'achieved'
  | 'expired'
  | 'withdrawn'

export type TargetFeasibilityStatus =
  | 'feasible'
  | 'infeasible'
  | 'insufficient_data'
  | 'timed_out'
  | string

export interface TargetOutputEffect {
  has_production_impact?: boolean
  downtime_hours?: number | null
  note?: string | null
}

export interface TargetPlanSummary {
  objective?: string
  solver_status?: string
  is_globally_optimal?: boolean
  selected_option_ids?: string[]
  selected_titles?: string[]
  total_upfront_inr?: number | null
  total_annual_net_savings_inr?: number | null
  total_annual_avoided_tco2e?: number | null
  achievable_reduction_tco2e?: number | null
  achievable_reduction_tco2e_exact?: string | null
  blended_payback_months?: number | null
  remaining_gap_tco2e?: number | null
  output_effect?: TargetOutputEffect | null
  earliest_completion_date?: string | null
  binding_constraints?: string[]
  [key: string]: unknown
}

export interface TargetEvaluationResult {
  target_id?: string
  target_version?: number
  evaluated_at?: string
  is_private_supplier_only?: boolean
  feasibility_status: TargetFeasibilityStatus
  metric?: TargetMetric | string
  scopes?: string[]
  baseline_period_label?: string | null
  baseline_tco2e?: number | null
  baseline_tco2e_exact?: string | null
  required_reduction_tco2e?: number | null
  required_reduction_tco2e_exact?: string | null
  target_limit_tco2e?: number | null
  achievable_reduction_tco2e?: number | null
  achievable_reduction_tco2e_exact?: string | null
  remaining_gap_tco2e?: number | null
  remaining_gap_tco2e_exact?: string | null
  min_investment_inr?: number | null
  min_investment_inr_exact?: string | null
  additional_funding_needed_inr?: number | null
  additional_funding_needed_inr_exact?: string | null
  annual_net_savings_inr?: number | null
  annual_net_savings_inr_exact?: string | null
  payback_months?: number | null
  output_effect?: TargetOutputEffect | null
  earliest_completion_date?: string | null
  binding_constraints?: string[]
  infeasible_reasons?: string[]
  best_feasible_alternative?: Record<string, unknown> | null
  plans?: {
    min_investment_for_target?: TargetPlanSummary | null
    max_net_savings?: TargetPlanSummary | null
    max_avoided_emissions?: TargetPlanSummary | null
  }
  plans_coincide?: boolean
  plans_coincide_explanation_en?: string | null
  plans_coincide_explanation_hi?: string | null
  period_match_note?: string | null
  compare_months?: number | null
  reference_date?: string | null
  deadline_date?: string | null
  summary_en?: string | null
  summary_hi?: string | null
  [key: string]: unknown
}

export interface CounterProjectionPayload {
  data_status?: string
  feasibility_status?: TargetFeasibilityStatus
  metric?: TargetMetric | string
  scopes?: string[]
  baseline_period_label?: string | null
  baseline_tco2e?: number | null
  required_reduction_tco2e?: number | null
  target_limit_tco2e?: number | null
  proposed_reduction_tco2e?: number | null
  proposed_reduction_pct?: number | null
  proposed_target_limit_tco2e?: number | null
  remaining_gap_tco2e?: number | null
  proposed_deadline_date?: string | null
  proposed_target_period_label?: string | null
  expected_output_qty?: number | null
  expected_output_unit?: string | null
  output_effect?: TargetOutputEffect | null
  earliest_completion_date?: string | null
  binding_constraints?: string[]
  infeasible_reasons?: string[]
  plans_coincide?: boolean
  caveat_en?: string | null
  caveat_hi?: string | null
  supplier_message?: string | null
  approved_at?: string | null
}

export interface CounterProposalPreviewResponse {
  target_id: string
  target_version: number
  buyer_visible_preview: CounterProjectionPayload
  stripped_private_fields: string[]
  warnings: string[]
  explicit_approval_required: boolean
  note: string
}

export interface BuyerTarget {
  id: string
  supplier_org_id: string
  supplier_org_name?: string | null
  buyer_org_id: string | null
  buyer_relationship_id: string | null
  buyer_label?: string | null
  facility_id: string
  facility_name?: string | null
  baseline_period_id: string
  baseline_period_label?: string | null
  title: string
  target_period_label: string
  target_start_date: string | null
  target_end_date: string | null
  scopes: Array<'1' | '2' | '3' | string>
  metric: TargetMetric
  reduction_pct: number
  deadline_date: string | null
  measurement_method: string | null
  production_requirement_note: string | null
  expected_output_qty: number | null
  expected_output_unit: string | null
  status: TargetStatus
  current_revision: number
  proposed_by_role: Role | string
  expires_at: string | null
  accepted_at: string | null
  achieved_at: string | null
  shared_counter_projection: CounterProjectionPayload | null
  linked_passport_id: string | null
  supplier_private_plan_json?: TargetEvaluationResult | null
  linked_scenario_id?: string | null
  measured_achievement_evidence?: Record<string, unknown> | null
  version: number
  created_at: string | null
  updated_at: string | null
}

export interface BuyerTargetRevision {
  id: string
  target_id: string
  revision: number
  status_at_revision: TargetStatus
  actor_role: string
  actor_user_id?: string | null
  buyer_visible_payload: Record<string, unknown>
  supplier_private_note?: string | null
  change_reason: string | null
  created_at: string | null
}

export interface TargetCreateRequest {
  supplier_org_id: string
  buyer_relationship_id: string
  facility_id: string
  baseline_period_id: string
  title: string
  target_period_label: string
  target_start_date?: string | null
  target_end_date?: string | null
  scopes?: Array<'1' | '2' | '3'>
  metric?: TargetMetric
  reduction_pct: number
  deadline_date?: string | null
  measurement_method?: string | null
  production_requirement_note?: string | null
  expected_output_qty?: number | null
  expected_output_unit?: string | null
  expires_at?: string | null
  initial_status?: 'draft' | 'proposed'
  change_reason?: string | null
}

export interface TargetEvaluateRequest {
  budget_inr?: number | null
  electricity_tariff_inr_per_kwh?: number | null
  electricity_factor_kg_per_kwh?: number | null
  discount_rate?: number
  lifetime_years?: number
  reference_date?: string | null
  persist_private?: boolean
}

export interface CounterPreviewRequest {
  proposed_reduction_pct?: number | null
  proposed_deadline_date?: string | null
  proposed_target_period_label?: string | null
  supplier_message?: string | null
  re_evaluate?: boolean
  budget_inr?: number | null
  electricity_tariff_inr_per_kwh?: number | null
  electricity_factor_kg_per_kwh?: number | null
  reference_date?: string | null
}

export interface CounterSubmitRequest extends CounterPreviewRequest {
  explicit_approval: boolean
  supplier_private_note?: string | null
  change_reason?: string | null
  version: number
}

export interface TargetTransitionRequest {
  target_status: TargetStatus
  change_reason?: string | null
  supplier_private_note?: string | null
  evidence_snapshot_id?: string | null
  evidence_period_id?: string | null
  evidence_implementation_ids?: string[] | null
  version: number
}

// ============================================================
// Phase 2: Implementation Impact Tracking (/api/planning/implementations/*)
// ============================================================

export interface ImplementationRevision {
  id: string
  implementation_id: string
  revision: number
  status_at_revision: string
  snapshot: Record<string, unknown>
  change_reason: string | null
  changed_by_user_id: string | null
  changed_at: string | null
}

export interface ImplementationVarianceRow {
  reading_date: string | null
  period_label: string | null
  duration_days: number | null
  measured_kwh_saved: number | null
  expected_kwh_for_period: number | null
  kwh_variance: number | null
  kwh_variance_pct: number | null
  measured_savings_inr: number | null
  physical_energy_savings_inr: number | null
  tariff_price_effect_inr: number | null
  actual_spend_inr: number | null
  actual_operating_cost_inr: number | null
  measured_tco2e_saved: number | null
  production_quantity: number | null
  production_unit: string | null
  tariff_inr_per_kwh: number | null
  factor_version_tag: string | null
  verification_tier: string
  data_status: string
  evidence_document_ids: string[]
  is_comparable: boolean
}

export interface ImplementationAlert {
  code: string
  severity: 'info' | 'warning' | 'critical' | string
  message_en: string
  message_hi: string
}

export interface ImplementationOverlapItem {
  implementation_id: string
  title: string | null
  overlap_group: string | null
  overlap_group_normalized: string | null
  verification_tier: string
  metric_value_exact: string
  counted_in_joint_total: boolean
  overlap_deduplicated: boolean
  overlap_group_note: string | null
}

export interface ImplementationOverlapSummary {
  metric_key: string
  items: ImplementationOverlapItem[]
  raw_sum_exact: string
  joint_total_exact: string
  overlap_reduction_exact: string
  duplicate_groups: Array<{
    overlap_group: string
    counted_measure_id: string
    deduplicated_measure_ids: string[]
    group_joint_value_exact: string
  }>
  has_overlaps: boolean
}

export interface ImplementationImpactResponse {
  implementation_id: string
  title: string | null
  status: string
  workflow_stage: string
  is_legacy_status: boolean
  legacy_workflow_equivalents: string[] | null
  is_forecast_frozen: boolean
  frozen_forecast: FrozenForecast | null
  overlap_group: string | null
  verification_tier: string | null
  evidence_document_ids: string[]
  planned_vs_actual_cost: {
    planned_upfront_cost_inr: number | null
    actual_upfront_cost_inr: number | null
    upfront_cost_variance_inr: number | null
    planned_annual_extra_cost_inr: number | null
    actual_annual_extra_cost_inr: number | null
    extra_cost_variance_inr: number | null
  }
  forecast_vs_observed: {
    forecast_monthly_kwh_saved: number | null
    forecast_annual_kwh_saved: number | null
    observed_total_kwh_saved: number | null
    observed_monthly_kwh_saved_avg: number | null
    observed_annualized_kwh_saved: number | null
    kwh_variance_pct: number | null
    forecast_annual_savings_inr: number | null
    observed_total_gross_savings_inr: number | null
    observed_total_operating_cost_inr: number | null
    observed_total_net_savings_inr: number | null
    observed_annualized_net_savings_inr: number | null
    financial_variance_pct: number | null
    observed_total_tco2e_saved: number | null
    production_adjusted_avg_kwh_saved: number | null
  }
  tariff_vs_physical_separation: {
    baseline_tariff_inr_per_kwh: number | null
    physical_energy_savings_at_baseline_tariff_inr: number | null
    tariff_price_effect_inr: number | null
    note: string
  }
  monthly_variance: ImplementationVarianceRow[]
  cumulative_net_recovery_inr: number | null
  payback_progress_pct: number | null
  data_sufficiency: 'sufficient' | 'partial' | 'insufficient_data' | string
  data_sufficiency_reasons: string[]
  underperformance_alerts: ImplementationAlert[]
  joint_overlap_summary: ImplementationOverlapSummary
}

// ============================================================
// Phase 2: Carbon Passport & QR Verification (/api/reports/*passport*)
// ============================================================

export type PassportStatus =
  | 'active'
  | 'revoked'
  | 'superseded'
  | 'expired'
  | 'withdrawn'
  | 'invalidated'

export type PassportConsentedExtraField =
  | 'boundary_note'
  | 'evidence_coverage_summary'
  | 'target_progress_summary'
  | 'implementation_verified_summary'

export interface PassportAccessLogSummary {
  total_attempts: number
  by_outcome: Record<string, number>
  last_accessed_at: string | null
  recent_events: Array<{
    outcome: string
    reference_code_hash: string
    accessed_at: string | null
  }>
}

export interface PassportRecord {
  id: string
  report_id: string
  report_revision: number
  supplier_org_id?: string
  facility_id?: string
  period_id?: string
  status: PassportStatus
  reference_code?: string
  verification_url?: string
  is_localhost_url?: boolean
  url_note?: string
  qr_svg?: string
  qr_matrix?: number[][] | boolean[][]
  qr_version?: number
  qr_size?: number
  consented_extra_fields: PassportConsentedExtraField[]
  approved_at: string | null
  expires_at: string | null
  revoked_at?: string | null
  superseded_by_passport_id?: string | null
  issued_at: string | null
  superseded_passport_ids?: string[]
  report_payload?: BuyerReportPayload
  extra_fields?: Record<string, unknown>
  disclaimer: string
  certification_notice?: string
  revocation_notice?: string
  version: number
  access_log_summary?: PassportAccessLogSummary
}

export interface PassportIssueRequest {
  expires_at?: string | null
  consented_extra_fields?: PassportConsentedExtraField[]
  extra_field_values?: Record<string, unknown> | null
}

export interface PassportVerifyResponse {
  state: PassportStatus | 'unauthorized' | 'not_found' | string
  is_valid?: boolean
  verification_role?: 'supplier' | 'buyer' | string
  passport_id?: string
  report_id?: string
  report_revision?: number
  approved_at?: string | null
  expires_at?: string | null
  issued_at?: string | null
  is_localhost_url?: boolean
  url_note?: string
  message?: string
  detail?: string
  report_payload?: BuyerReportPayload
  consented_extra_fields?: PassportConsentedExtraField[]
  extra_fields?: Record<string, unknown>
  disclaimer?: string
  revocation_notice?: string
  certification_notice?: string
}
