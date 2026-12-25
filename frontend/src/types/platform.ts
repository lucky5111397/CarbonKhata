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
  status: 'pending' | 'active' | 'revoked' | string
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
  resolution: 'exclude_duplicate' | 'keep_both' | 'resolve_conflict' | 'mark_unique' | 'link_consumption'
  target_record_id?: string | null
  reason?: string | null
  preferred_quantity?: number | null
  preferred_unit?: string | null
  expected_version?: number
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
  source_citation?: string | null
  source_url?: string | null
  effective_from?: string | null
  effective_to?: string | null
  version_tag: string
  is_illustrative: boolean
  review_status: 'pending' | 'approved' | 'reference' | 'deprecated' | string
  notes?: string | null
  org_id?: string | null
}

export interface UpgradeOption {
  id: string
  org_id?: string | null
  facility_id?: string | null
  title: string
  category?: string | null
  description?: string | null
  upfront_cost_inr: number | string
  monthly_kwh_saved: number | string
  extra_annual_cost_inr: number | string
  lifetime_years: number
  depends_on_id?: string | null
  mutually_exclusive_group?: string | null
  overlap_group?: string | null
  evidence_source?: string | null
  is_demo: boolean
  version?: number
  created_at?: string
}

export interface EvaluatedUpgradeOption {
  option: UpgradeOption
  annual_kwh_avoided: number
  annual_gross_savings_inr: number
  annual_net_savings_inr: number
  simple_payback_months: number | null
  payback_note?: string | null
  annual_avoided_tco2e: number
  simple_annual_return_pct: number | null
  npv_inr: number | null
  irr_pct: number | null
  irr_status: 'computed' | 'undefined' | 'multiple_roots' | 'missing_inputs' | string
  irr_note?: string | null
  eligible: boolean
  exclusion_reason?: string | null
  rank?: number | null
  explanation_en?: string | null
  explanation_hi?: string | null
}

export interface BudgetOptimizationRequest {
  facility_id?: string | null
  period_id?: string | null
  budget_inr: number
  tariff_inr_per_kwh: number
  objective: OptimizationObjective
  lifetime_years?: number
  discount_rate_pct?: number
  baseline_annual_kwh?: number | null
  electricity_factor_kg_per_kwh?: number | null
  language?: Language
}

export interface BudgetOptimizationResult {
  objective: OptimizationObjective
  budget_inr: number
  tariff_inr_per_kwh: number
  discount_rate_pct: number
  lifetime_years: number
  electricity_factor_kg_per_kwh: number
  baseline_annual_kwh?: number | null
  eligible_options: EvaluatedUpgradeOption[]
  ineligible_options: EvaluatedUpgradeOption[]
  recommended_single?: EvaluatedUpgradeOption | null
  portfolio: {
    method: 'heuristic' | string
    is_globally_optimal: false
    selected_option_ids: string[]
    selected_titles: string[]
    total_upfront_inr: number
    remaining_budget_inr: number
    total_annual_net_savings_inr: number
    total_annual_avoided_tco2e: number
    combined_payback_months: number | null
    explanation_en?: string | null
    explanation_hi?: string | null
  }
  is_demo?: boolean
  assumptions?: string[]
  warnings?: string[]
}

export interface SavedScenario {
  id: string
  org_id: string
  facility_id?: string | null
  name: string
  description?: string | null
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
  period_label: string
  measured_kwh_saved: number | string | null
  measured_cost_savings_inr: number | string | null
  measured_tco2e_avoided: number | string | null
  notes?: string | null
  recorded_at: string
}

export interface ImplementationItem {
  id: string
  org_id: string
  facility_id?: string | null
  upgrade_option_id?: string | null
  title: string
  status: 'planned' | 'in_progress' | 'completed' | 'paused' | 'cancelled' | string
  start_date?: string | null
  target_completion_date?: string | null
  projected_annual_savings_inr?: number | string | null
  projected_annual_avoided_tco2e?: number | string | null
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
  intensity_per_unit?: number | null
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
  bridge_reconciles?: boolean
  notes?: string | null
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
