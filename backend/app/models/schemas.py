from datetime import date, datetime
from typing import Any, Dict, List, Literal, Optional, Union
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


# ---------------------------------------------------------------------------
# Common & Legacy Audit / Simulation / Chat Schemas
# ---------------------------------------------------------------------------

LanguageCode = Literal["en", "hi"]
MemberRole = Literal["owner", "operator", "buyer_reviewer"]
ConsentMode = Literal["local_only", "amd_only", "amd_with_gemini_fallback"]
ReportType = Literal["buyer_report", "internal_report"]
ReportStatus = Literal[
    "draft",
    "review_required",
    "ready_for_approval",
    "approved",
    "shared",
    "withdrawn",
    "superseded",
]
OptimizeObjective = Literal[
    "shortest_payback",
    "max_net_savings",
    "max_avoided_emissions",
    "max_npv",
    "min_investment_for_target",
    "balanced_cost_carbon",
]
EntryMethod = Literal[
    "manual",
    "voice_local",
    "document_extraction",
    "csv_ledger",
    "csv_stage",
    "tally_xml",
    "tally_csv",
]
EstimationStatus = Literal["measured", "estimated", "supplier_reported", "unknown"]
FactorVerificationState = Literal[
    "verified_primary",
    "reference_unverified",
    "illustrative",
    "supplier_epd",
    "org_custom",
    "unverified",
]
ImplementationStatus = Literal[
    "planned",
    "in_progress",
    "completed",
    "paused",
    "recommended",
    "shortlisted",
    "approved",
    "scheduled",
    "implemented",
    "monitoring",
    "evaluated",
    "closed",
]
VerificationTier = Literal[
    "self_reported",
    "estimated",
    "independently_verified",
]
TargetMetric = Literal["absolute_tco2e", "intensity_kg_per_unit"]
TargetStatus = Literal[
    "draft",
    "proposed",
    "accepted",
    "counter_proposed",
    "rejected",
    "in_progress",
    "achieved",
    "expired",
    "withdrawn",
]
PassportStatus = Literal[
    "active",
    "revoked",
    "superseded",
    "expired",
    "withdrawn",
    "invalidated",
]
SchemeVerificationStatus = Literal[
    "verified_active",
    "verification_required",
    "expired_inactive",
]
SchemeAssistanceType = Literal[
    "grant",
    "capital_subsidy",
    "interest_subvention",
    "concessional_debt",
    "audit_support",
]
SchemeMatchStatus = Literal[
    "potential_match",
    "more_information_needed",
    "does_not_match",
    "verification_required",
    "expired_inactive",
]
DisbursementTiming = Literal["upfront", "reimbursement", "annual_subvention"]
FeasibilityStatus = Literal["feasible", "infeasible", "insufficient_data", "timed_out"]
PassportConsentedExtraField = Literal[
    "boundary_note",
    "evidence_coverage_summary",
    "target_progress_summary",
    "implementation_verified_summary",
]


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
    location: str = "India"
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
    location: str = "India"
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
    electricity_factor_kg_per_kwh: Optional[float] = Field(default=None, gt=0)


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
    data_label: str = "projected"


class ChatMessage(BaseModel):
    role: str
    content: str = Field(max_length=8000)


class ChatRequest(BaseModel):
    messages: List[ChatMessage]
    audit_input: Optional[AuditInput] = None
    audit_result: Optional[AuditResult] = None
    active_interventions: List[str] = Field(default_factory=list)
    language: LanguageCode = "en"
    allow_fallback: bool = False
    facility_id: Optional[str] = None
    period_id: Optional[str] = None


class ChatResponse(BaseModel):
    reply: str
    suggested_actions: List[str] = Field(default_factory=list)
    engine: str = "manual_mode"
    model_name: str = "Deterministic Local Policy Engine"
    provider_used: str = "manual_mode"
    fallback_used: bool = False
    citations: List[Dict[str, Any]] = Field(default_factory=list)
    mode: str = "manual"
    provider_status: Optional[str] = None
    provider_error_code: Optional[str] = None
    language: LanguageCode = "en"


class ChatDiagnoseRequest(BaseModel):
    allow_fallback: bool = False


class ParsedBillResponse(BaseModel):
    document_type: str = "unknown"
    issuer: str = ""
    consumer_name: str = ""
    consumer_number: str = ""
    billing_period: str = ""
    tariff_category: str = ""
    active_energy_kwh: float = 0.0
    maximum_demand_kva: float = 0.0
    power_factor: Optional[float] = None
    fuel_type: Optional[str] = "none"
    fuel_amount: float = 0.0
    fuel_unit: str = "kg"
    energy_charge_inr: float = 0.0
    fsa_charge_inr: float = 0.0
    demand_charge_inr: float = 0.0
    total_bill_amount_inr: float = 0.0
    effective_rate_per_kwh: float = 0.0
    extraction_source: str = "manual_required"
    confidence_score: Optional[float] = None
    notes: List[str] = Field(default_factory=list)
    suggested_stages: List[ProcessStage] = Field(default_factory=list)
    raw_text_snippet: Optional[str] = None
    missing_data_warnings: List[str] = Field(default_factory=list)
    is_fuel_missing: bool = False
    is_power_missing: bool = False
    is_production_missing: bool = True
    extracted_fields: Optional[List[Dict[str, Any]]] = None
    provider_used: Optional[str] = None
    fallback_used: bool = False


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
    facility_name: str = "Industrial Facility"
    industry_type: str = "textile"
    location: str = "India"
    monthly_electricity_bill_inr: Optional[float] = None
    monthly_electricity_kwh: Optional[float] = None
    fuel_type: str = "none"
    monthly_fuel_spend_inr: Optional[float] = None
    monthly_fuel_amount: Optional[float] = None
    fuel_unit: Optional[str] = None
    monthly_production_output_kg: float = Field(default=50000.0, gt=0)
    shift_hours_per_day: float = Field(default=16.0, gt=0, le=24)


# ---------------------------------------------------------------------------
# Auth & Session Schemas (/api/auth)
# ---------------------------------------------------------------------------

class CsrfResponse(BaseModel):
    csrf_token: str


class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=256)
    full_name: str = Field(min_length=1, max_length=200)
    org_name: str = Field(min_length=1, max_length=255)
    industry: Optional[str] = Field(default="manufacturing", max_length=160)
    state: Optional[str] = Field(default="India", max_length=120)
    preferred_language: LanguageCode = "en"
    default_facility_name: Optional[str] = Field(default=None, max_length=200)
    facility_name: Optional[str] = Field(default=None, max_length=200)
    default_facility_code: Optional[str] = Field(default=None, max_length=64)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: EmailStr) -> str:
        return str(v).strip().lower()


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: EmailStr) -> str:
        return str(v).strip().lower()


class PreferencesUpdateRequest(BaseModel):
    preferred_language: LanguageCode


class SwitchContextRequest(BaseModel):
    org_id: str = Field(min_length=1, max_length=64)
    facility_id: Optional[str] = Field(default=None, max_length=64)


class UserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    full_name: str
    preferred_language: str
    is_active: bool


class OrgSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    industry: Optional[str] = None
    state: Optional[str] = None
    currency: str = "INR"
    electricity_tariff_inr: Optional[float] = None
    available_budget_inr: Optional[float] = None
    is_demo_sandbox: bool = False
    onboarding_completed: bool = False
    role: Optional[str] = None
    version: int = 1


class FacilityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    org_id: str
    name: str
    code: Optional[str] = None
    state: Optional[str] = None
    industry: Optional[str] = None
    grid_region: Optional[str] = None
    expected_evidence_json: Optional[Union[Dict[str, Any], List[Any]]] = None
    active: bool = True
    version: int = 1
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class AuthMeResponse(BaseModel):
    user: UserSummary
    orgs: List[OrgSummary]
    active_org: Optional[OrgSummary] = None
    active_facility: Optional[FacilityOut] = None
    role: Optional[str] = None
    facilities: List[FacilityOut] = Field(default_factory=list)
    permissions: List[str] = Field(default_factory=list)


class DemoActionResponse(BaseModel):
    status: str
    org_id: str
    facility_id: Optional[str] = None
    period_id: Optional[str] = None
    is_demo_sandbox: bool = True
    message: str


# ---------------------------------------------------------------------------
# Organisation / Facility / Period / Membership / Governance (/api/orgs)
# ---------------------------------------------------------------------------

class OrgDetailOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    industry: Optional[str] = None
    state: Optional[str] = None
    currency: str = "INR"
    electricity_tariff_inr: Optional[float] = None
    available_budget_inr: Optional[float] = None
    is_demo_sandbox: bool = False
    onboarding_completed: bool = False
    version: int = 1
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class OrgUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    industry: Optional[str] = Field(default=None, max_length=160)
    state: Optional[str] = Field(default=None, max_length=120)
    currency: Optional[str] = Field(default=None, min_length=3, max_length=8)
    electricity_tariff_inr: Optional[float] = Field(default=None, ge=0)
    available_budget_inr: Optional[float] = Field(default=None, ge=0)
    onboarding_completed: Optional[bool] = None
    version: int = Field(ge=1)


class FacilityCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    code: Optional[str] = Field(default=None, max_length=64)
    state: Optional[str] = Field(default=None, max_length=120)
    industry: Optional[str] = Field(default=None, max_length=160)
    grid_region: Optional[str] = Field(default=None, max_length=120)
    expected_evidence_json: Optional[Union[Dict[str, Any], List[Any]]] = None


class FacilityUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    code: Optional[str] = Field(default=None, max_length=64)
    state: Optional[str] = Field(default=None, max_length=120)
    industry: Optional[str] = Field(default=None, max_length=160)
    grid_region: Optional[str] = Field(default=None, max_length=120)
    expected_evidence_json: Optional[Union[Dict[str, Any], List[Any]]] = None
    active: Optional[bool] = None
    version: int = Field(ge=1)


class PeriodCreateRequest(BaseModel):
    facility_id: str = Field(min_length=1, max_length=64)
    label: str = Field(min_length=1, max_length=100)
    year: Optional[int] = Field(default=None, ge=1990, le=2100)
    month: Optional[int] = Field(default=None, ge=1, le=12)
    start_date: date
    end_date: date
    production_quantity: Optional[float] = Field(default=None, ge=0)
    production_unit: Optional[str] = Field(default=None, max_length=64)
    electricity_tariff_inr: Optional[float] = Field(default=None, ge=0)
    revenue_inr: Optional[float] = Field(default=None, ge=0)
    boundary_note: Optional[str] = Field(default=None, max_length=2000)
    product_mix_note: Optional[str] = Field(default=None, max_length=255)
    expected_evidence_json: Optional[Union[Dict[str, Any], List[Any]]] = None


class PeriodUpdateRequest(BaseModel):
    label: Optional[str] = Field(default=None, min_length=1, max_length=100)
    year: Optional[int] = Field(default=None, ge=1990, le=2100)
    month: Optional[int] = Field(default=None, ge=1, le=12)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    production_quantity: Optional[float] = Field(default=None, ge=0)
    production_unit: Optional[str] = Field(default=None, max_length=64)
    electricity_tariff_inr: Optional[float] = Field(default=None, ge=0)
    revenue_inr: Optional[float] = Field(default=None, ge=0)
    boundary_note: Optional[str] = Field(default=None, max_length=2000)
    product_mix_note: Optional[str] = Field(default=None, max_length=255)
    expected_evidence_json: Optional[Union[Dict[str, Any], List[Any]]] = None
    status: Optional[Literal["open", "review_required", "approved", "locked"]] = None
    version: int = Field(ge=1)


class PeriodOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    org_id: str
    facility_id: str
    label: str
    year: int
    month: Optional[int] = None
    start_date: date
    end_date: date
    production_quantity: Optional[float] = None
    production_unit: Optional[str] = None
    electricity_tariff_inr: Optional[float] = None
    revenue_inr: Optional[float] = None
    boundary_note: Optional[str] = None
    product_mix_note: Optional[str] = None
    expected_evidence_json: Optional[Union[Dict[str, Any], List[Any]]] = None
    status: str
    version: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class MemberOut(BaseModel):
    id: str
    org_id: str
    user_id: str
    email: str
    full_name: str
    role: str
    facility_scope: Optional[List[str]] = None
    status: str
    created_at: Optional[datetime] = None


class MemberUpdateRequest(BaseModel):
    role: Optional[MemberRole] = None
    facility_scope: Optional[List[str]] = None
    status: Optional[Literal["active", "suspended", "revoked"]] = None


class InvitationCreateRequest(BaseModel):
    email: Optional[EmailStr] = None
    email_hint: Optional[EmailStr] = None
    role: MemberRole
    facility_scope: Optional[List[str]] = None
    facility_ids: Optional[List[str]] = None
    buyer_relationship_id: Optional[str] = None
    expires_hours: int = Field(default=72, ge=1, le=720)
    expires_in_hours: Optional[int] = Field(default=None, ge=1, le=720)

    @field_validator("email", "email_hint")
    @classmethod
    def normalize_email(cls, v: Optional[EmailStr]) -> Optional[str]:
        return str(v).strip().lower() if v is not None else None


class InvitationOut(BaseModel):
    id: str
    org_id: str
    email_hint: Optional[str] = None
    role: str
    facility_ids: Optional[List[str]] = None
    buyer_relationship_id: Optional[str] = None
    expires_at: datetime
    accepted_at: Optional[datetime] = None
    revoked_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    token_once: Optional[str] = None
    notice: Optional[str] = None


class InvitationAcceptRequest(BaseModel):
    token: str = Field(min_length=16, max_length=512)


class BuyerRelationshipCreateRequest(BaseModel):
    buyer_org_id: Optional[str] = Field(default=None, max_length=64)
    buyer_label: Optional[str] = Field(default=None, min_length=1, max_length=200)
    buyer_name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    buyer_email: Optional[EmailStr] = None
    contact_note: Optional[str] = Field(default=None, max_length=1000)


class BuyerRelationshipUpdateRequest(BaseModel):
    status: Literal["pending", "approved", "rejected", "revoked"]
    contact_note: Optional[str] = Field(default=None, max_length=1000)


class BuyerRelationshipOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    supplier_org_id: str
    buyer_org_id: Optional[str] = None
    buyer_label: str
    contact_note: Optional[str] = None
    status: str
    approved_by_user_id: Optional[str] = None
    approved_at: Optional[datetime] = None
    created_at: Optional[datetime] = None


class AuditEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    org_id: Optional[str] = None
    facility_id: Optional[str] = None
    actor_user_id: Optional[str] = None
    action: str
    entity_type: str
    entity_id: Optional[str] = None
    summary_safe: str
    metadata_safe: Optional[Dict[str, Any]] = None
    created_at: Optional[datetime] = None


class PilotMetricCreateRequest(BaseModel):
    facility_id: Optional[str] = None
    period_id: Optional[str] = None
    preparation_minutes: Optional[float] = Field(default=None, ge=0)
    unresolved_differences_count: Optional[int] = Field(default=None, ge=0)
    buyer_followup_questions_count: Optional[int] = Field(default=None, ge=0)
    notes: Optional[str] = Field(default=None, max_length=2000)


class PilotMetricOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    org_id: str
    facility_id: Optional[str] = None
    period_id: Optional[str] = None
    preparation_minutes: Optional[float] = None
    unresolved_differences_count: Optional[int] = None
    buyer_followup_questions_count: Optional[int] = None
    notes: Optional[str] = None
    recorded_by_user_id: str
    created_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Ledger / Revisions / Reconciliation / CSV / Tally (/api/ledger)
# ---------------------------------------------------------------------------

class ActivityRecordCreateRequest(BaseModel):
    facility_id: str = Field(min_length=1, max_length=64)
    period_id: str = Field(min_length=1, max_length=64)
    record_kind: Literal[
        "electricity",
        "fuel_purchase",
        "fuel_consumption",
        "material_purchase",
        "process_stage",
        "waste",
    ]
    activity_name: str = Field(min_length=1, max_length=255)
    fuel_or_material_type: Optional[str] = Field(default=None, max_length=160)
    is_internal_id: bool = False
    internal_ref: Optional[str] = Field(default=None, max_length=120)
    issuer: Optional[str] = Field(default=None, max_length=200)
    document_type: Optional[str] = Field(default=None, max_length=80)
    document_number: Optional[str] = Field(default=None, max_length=120)
    line_number: int = Field(default=1, ge=1)
    issue_date: Optional[date] = None
    billing_period_start: Optional[date] = None
    billing_period_end: Optional[date] = None
    financial_year: Optional[str] = Field(default=None, max_length=20)
    quantity: Optional[float] = Field(default=None, ge=0)
    original_unit: Optional[str] = Field(default=None, max_length=64)
    amount_inr: Optional[float] = Field(default=None, ge=0)
    voucher_type: Literal["normal", "credit_note", "return"] = "normal"
    document_id: Optional[str] = None
    source_excerpt: Optional[str] = Field(default=None, max_length=2000)
    source_page: Optional[int] = Field(default=None, ge=1)
    source_note: Optional[str] = Field(default=None, max_length=2000)
    entry_method: Optional[EntryMethod] = None
    unit_conversion_note: Optional[str] = Field(default=None, max_length=255)
    estimation_status: Optional[EstimationStatus] = None
    linked_purchase_record_id: Optional[str] = None
    notes: Optional[str] = Field(default=None, max_length=2000)


class ActivityRecordUpdateRequest(BaseModel):
    record_kind: Optional[
        Literal[
            "electricity",
            "fuel_purchase",
            "fuel_consumption",
            "material_purchase",
            "process_stage",
            "waste",
        ]
    ] = None
    activity_name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    fuel_or_material_type: Optional[str] = Field(default=None, max_length=160)
    issuer: Optional[str] = Field(default=None, max_length=200)
    document_type: Optional[str] = Field(default=None, max_length=80)
    document_number: Optional[str] = Field(default=None, max_length=120)
    line_number: Optional[int] = Field(default=None, ge=1)
    issue_date: Optional[date] = None
    billing_period_start: Optional[date] = None
    billing_period_end: Optional[date] = None
    financial_year: Optional[str] = Field(default=None, max_length=20)
    quantity: Optional[float] = Field(default=None, ge=0)
    original_unit: Optional[str] = Field(default=None, max_length=64)
    amount_inr: Optional[float] = Field(default=None, ge=0)
    voucher_type: Optional[Literal["normal", "credit_note", "return"]] = None
    review_status: Optional[
        Literal["draft", "needs_review", "approved", "excluded", "conflict"]
    ] = None
    entry_method: Optional[EntryMethod] = None
    unit_conversion_note: Optional[str] = Field(default=None, max_length=255)
    estimation_status: Optional[EstimationStatus] = None
    notes: Optional[str] = Field(default=None, max_length=2000)
    change_reason: Optional[str] = Field(default="manual_edit", max_length=500)
    version: int = Field(ge=1)


class ActivityRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    org_id: str
    facility_id: str
    period_id: str
    import_batch_id: Optional[str] = None
    document_id: Optional[str] = None
    record_kind: str
    is_internal_id: bool = False
    internal_ref: Optional[str] = None
    issuer: Optional[str] = None
    document_type: Optional[str] = None
    document_number: Optional[str] = None
    line_number: int = 1
    issue_date: Optional[date] = None
    billing_period_start: Optional[date] = None
    billing_period_end: Optional[date] = None
    financial_year: Optional[str] = None
    activity_name: str
    fuel_or_material_type: Optional[str] = None
    quantity: Optional[float] = None
    original_unit: Optional[str] = None
    normalised_quantity: Optional[float] = None
    normalised_unit: Optional[str] = None
    amount_inr: Optional[float] = None
    voucher_type: Optional[str] = "normal"
    source_excerpt: Optional[str] = None
    source_page: Optional[int] = None
    source_note: Optional[str] = None
    entry_method: Optional[str] = None
    unit_conversion_note: Optional[str] = None
    estimation_status: Optional[str] = None
    duplicate_key: str
    duplicate_status: str
    duplicate_of_record_id: Optional[str] = None
    linked_purchase_record_id: Optional[str] = None
    review_status: str
    revision: int = 1
    version: int = 1
    approved_by_user_id: Optional[str] = None
    approved_at: Optional[datetime] = None
    notes: Optional[str] = None
    invalidated_report_ids: List[str] = Field(default_factory=list)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ActivityRevisionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    record_id: str
    revision: int
    previous_snapshot_json: Optional[Dict[str, Any]] = None
    new_snapshot_json: Dict[str, Any]
    change_reason: Optional[str] = None
    changed_by_user_id: str
    changed_at: datetime


class RecordResolveRequest(BaseModel):
    resolution: Literal[
        "exclude_duplicate",
        "keep_unique",
        "resolve_conflict_keep_current",
        "resolve_conflict_keep_other",
        "resolve_conflict_with_quantity",
        "link_consumption_to_purchase",
        "mark_approved",
        "mark_needs_review",
    ]
    target_record_id: Optional[str] = None
    linked_purchase_record_id: Optional[str] = None
    preferred_quantity: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)
    preferred_unit: Optional[str] = Field(default=None, max_length=64)
    quantity: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)
    unit: Optional[str] = Field(default=None, max_length=64)
    reason: str = Field(default="manual_resolution", max_length=500)
    note: Optional[str] = Field(default=None, max_length=500)
    version: int = Field(ge=1)


class CsvImportCommitRequest(BaseModel):
    mode: Literal["csv_ledger", "csv_stage"] = "csv_ledger"
    facility_id: str
    period_id: str
    rows: List[Dict[str, Any]] = Field(default_factory=list)
    filename: str = Field(default="import.csv", max_length=200)
    skip_duplicates: bool = True


class TallyImportCommitRequest(BaseModel):
    facility_id: str
    period_id: str
    rows: List[Dict[str, Any]] = Field(default_factory=list)
    filename: str = Field(default="tally_import", max_length=200)
    source_format: Optional[Literal["tallyprime_xml", "csv"]] = None
    skip_duplicates: bool = True


class CsvImportRequest(BaseModel):
    facility_id: str
    period_id: str
    import_mode: Literal["csv_ledger", "csv_stage"] = "csv_ledger"
    csv_text: str = Field(min_length=1, max_length=5_000_000)
    filename: str = Field(default="import.csv", max_length=200)
    column_mapping: Optional[Dict[str, str]] = None
    skip_duplicates: bool = True


class TallyImportRequest(BaseModel):
    facility_id: str
    period_id: str
    file_format: Literal["xml", "csv"] = "xml"
    content: str = Field(min_length=1, max_length=10_000_000)
    filename: str = Field(default="tally_import.xml", max_length=200)
    mapping_id: Optional[str] = None
    preset: Optional[Literal["tallyprime", "generic_accounting"]] = None
    column_mapping: Optional[Dict[str, str]] = None
    skip_duplicates: bool = True


class TallyMappingCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    package_type: Literal["tallyprime", "other_csv"] = "tallyprime"
    mapping: Optional[Dict[str, str]] = None
    mapping_json: Optional[Dict[str, str]] = None


class TallyMappingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    org_id: str
    name: str
    package_type: str
    mapping_json: Dict[str, Any]
    created_by_user_id: str
    created_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Documents (/api/documents)
# ---------------------------------------------------------------------------

class DocumentOut(BaseModel):
    id: str
    org_id: str
    facility_id: str
    period_id: Optional[str] = None
    original_filename: str
    mime_type: str
    file_size_bytes: int
    page_count: Optional[int] = None
    storage_status: str
    consent_mode: str
    extraction_provider: Optional[str] = None
    extraction_status: str
    extracted_text_redacted: Optional[str] = None
    raw_extraction: Optional[Dict[str, Any]] = None
    retention_until: Optional[datetime] = None
    created_at: Optional[datetime] = None
    consent_options: List[str] = Field(
        default_factory=lambda: ["local_only", "amd_only", "amd_with_gemini_fallback"]
    )


class DocumentExtractRequest(BaseModel):
    consent_mode: ConsentMode = "local_only"
    language: Optional[LanguageCode] = None


class DocumentConfirmItem(BaseModel):
    record_kind: Literal[
        "electricity",
        "fuel_purchase",
        "fuel_consumption",
        "material_purchase",
        "process_stage",
        "waste",
    ]
    activity_name: str = Field(min_length=1, max_length=255)
    fuel_or_material_type: Optional[str] = None
    issuer: Optional[str] = None
    document_type: Optional[str] = None
    document_number: Optional[str] = None
    line_number: int = Field(default=1, ge=1)
    issue_date: Optional[date] = None
    quantity: Optional[float] = Field(default=None, ge=0)
    original_unit: Optional[str] = None
    amount_inr: Optional[float] = Field(default=None, ge=0)
    source_page: Optional[int] = Field(default=None, ge=1)
    source_excerpt: Optional[str] = None
    notes: Optional[str] = None


class DocumentConfirmRequest(BaseModel):
    facility_id: str
    period_id: str
    items: Optional[List[DocumentConfirmItem]] = None
    records: Optional[List[Dict[str, Any]]] = None


# ---------------------------------------------------------------------------
# Factors (/api/factors)
# ---------------------------------------------------------------------------

class FactorCreateRequest(BaseModel):
    code: str = Field(min_length=1, max_length=120)
    activity: str = Field(min_length=1, max_length=160)
    scope: int = Field(ge=1, le=3)
    category: str = Field(min_length=1, max_length=120)
    geography: str = Field(default="India", max_length=120)
    unit: str = Field(min_length=1, max_length=64)
    year: int = Field(ge=1990, le=2100)
    value: float = Field(ge=0)
    ghg_basis: str = Field(default="CO2e", max_length=64)
    publication: str = Field(default="Organisation Custom Factor", max_length=255)
    source_citation: str = Field(default="User-provided factor source citation", max_length=2000)
    source_url: Optional[str] = Field(default=None, max_length=500)
    effective_from: date = Field(default_factory=lambda: date(2026, 1, 1))
    effective_to: Optional[date] = None
    version_tag: str = Field(default="Org v1", max_length=80)
    page_or_table: Optional[str] = Field(default=None, max_length=160)
    original_unit: Optional[str] = Field(default=None, max_length=64)
    conversion_factor: Optional[float] = Field(default=None, gt=0)
    conversion_note: Optional[str] = Field(default=None, max_length=255)
    methodology: Optional[str] = Field(default=None, max_length=160)
    verification_state: Optional[FactorVerificationState] = None
    biogenic_co2_memo_per_unit: Optional[float] = Field(default=None, ge=0)
    is_illustrative: bool = False


class FactorImportRequest(BaseModel):
    factors: List[FactorCreateRequest] = Field(min_length=1)


class FactorReviewRequest(BaseModel):
    review_status: Literal["draft", "approved", "retired"]
    notes: Optional[str] = Field(default=None, max_length=500)


# ---------------------------------------------------------------------------
# Planning / Optimization / Scenarios / Implementations / Forecasts (/api/planning)
# ---------------------------------------------------------------------------

class UpgradeOptionCreateRequest(BaseModel):
    facility_id: Optional[str] = None
    name: str = Field(min_length=1, max_length=200)
    category: Literal["motor_controls", "led_retrofit", "compressor_upgrade", "custom"] = "custom"
    description: Optional[str] = None
    # None means unknown investment cost; explicit 0 means zero upfront capex.
    upfront_cost_inr: Optional[float] = Field(default=None, ge=0)
    annual_extra_cost_inr: float = Field(default=0.0, ge=0)
    monthly_kwh_saved: Optional[float] = Field(default=None, ge=0)
    monthly_savings_json: Optional[Dict[str, Any]] = None
    tariff_inr_per_kwh: Optional[float] = Field(default=None, gt=0)
    lifetime_years: int = Field(default=10, ge=1, le=50)
    discount_rate: float = Field(default=0.10, ge=0, le=1.0)
    evidence_source: Optional[str] = Field(default=None, max_length=255)
    depends_on: Optional[List[str]] = None
    mutually_exclusive_group: Optional[str] = Field(default=None, max_length=120)
    overlap_group: Optional[str] = Field(default=None, max_length=120)
    action_type: Optional[str] = Field(default=None, max_length=40)
    is_zero_investment_candidate: bool = False
    is_mandatory: bool = False
    lead_time_days: Optional[int] = Field(default=None, ge=0)
    deadline_date: Optional[date] = None
    downtime_hours: Optional[float] = Field(default=None, ge=0)
    production_impact_note: Optional[str] = None
    risks_note: Optional[str] = None
    implementation_steps_json: Optional[List[Any]] = None
    required_inputs_json: Optional[List[Any]] = None
    verification_method: Optional[str] = None
    resource_caps_json: Optional[Dict[str, Any]] = None
    compatibility_group: Optional[str] = Field(default=None, max_length=120)
    avoided_fuel_json: Optional[Union[Dict[str, Any], List[Dict[str, Any]]]] = None
    avoided_material_json: Optional[Union[Dict[str, Any], List[Dict[str, Any]]]] = None
    payback_ceiling_months: Optional[float] = Field(default=None, ge=0)
    is_tariff_shift_only: bool = False
    is_private: bool = True


class UpgradeOptionUpdateRequest(BaseModel):
    facility_id: Optional[str] = None
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    category: Optional[Literal["motor_controls", "led_retrofit", "compressor_upgrade", "custom"]] = None
    description: Optional[str] = None
    upfront_cost_inr: Optional[float] = Field(default=None, ge=0)
    annual_extra_cost_inr: Optional[float] = Field(default=None, ge=0)
    monthly_kwh_saved: Optional[float] = Field(default=None, ge=0)
    monthly_savings_json: Optional[Dict[str, Any]] = None
    tariff_inr_per_kwh: Optional[float] = Field(default=None, gt=0)
    lifetime_years: Optional[int] = Field(default=None, ge=1, le=50)
    discount_rate: Optional[float] = Field(default=None, ge=0, le=1.0)
    evidence_source: Optional[str] = Field(default=None, max_length=255)
    depends_on: Optional[List[str]] = None
    mutually_exclusive_group: Optional[str] = Field(default=None, max_length=120)
    overlap_group: Optional[str] = Field(default=None, max_length=120)
    action_type: Optional[str] = Field(default=None, max_length=40)
    is_zero_investment_candidate: Optional[bool] = None
    is_mandatory: Optional[bool] = None
    lead_time_days: Optional[int] = Field(default=None, ge=0)
    deadline_date: Optional[date] = None
    downtime_hours: Optional[float] = Field(default=None, ge=0)
    production_impact_note: Optional[str] = None
    risks_note: Optional[str] = None
    implementation_steps_json: Optional[List[Any]] = None
    required_inputs_json: Optional[List[Any]] = None
    verification_method: Optional[str] = None
    resource_caps_json: Optional[Dict[str, Any]] = None
    compatibility_group: Optional[str] = Field(default=None, max_length=120)
    avoided_fuel_json: Optional[Union[Dict[str, Any], List[Dict[str, Any]]]] = None
    avoided_material_json: Optional[Union[Dict[str, Any], List[Dict[str, Any]]]] = None
    payback_ceiling_months: Optional[float] = Field(default=None, ge=0)
    is_tariff_shift_only: Optional[bool] = None
    is_private: Optional[bool] = None
    version: int = Field(ge=1)


class OptimizeRequest(BaseModel):
    facility_id: Optional[str] = None
    period_id: Optional[str] = None
    budget_inr: float = Field(ge=0, allow_inf_nan=False)
    electricity_tariff_inr_per_kwh: Optional[float] = Field(default=None, gt=0, allow_inf_nan=False)
    electricity_factor_kg_per_kwh: float = Field(gt=0, allow_inf_nan=False)
    baseline_annual_kwh: Optional[float] = Field(default=None, gt=0, allow_inf_nan=False)
    compare_months: Optional[int] = Field(default=None, ge=1, le=120)
    discount_rate: float = Field(default=0.10, ge=0, le=1.0, allow_inf_nan=False)
    lifetime_years: Optional[int] = Field(default=None, ge=1, le=50)
    objective: OptimizeObjective = "shortest_payback"
    option_ids: Optional[List[str]] = None
    override_option_tariff: bool = True
    language: LanguageCode = "en"


class ScenarioCreateRequest(BaseModel):
    facility_id: Optional[str] = None
    period_id: Optional[str] = None
    name: str = Field(min_length=1, max_length=200)
    description: Optional[str] = None
    budget_inr: float = Field(default=0.0, ge=0, allow_inf_nan=False)
    tariff_inr_per_kwh: Optional[float] = Field(default=None, gt=0, allow_inf_nan=False)
    objective: OptimizeObjective = "shortest_payback"
    selected_option_ids: List[str] = Field(default_factory=list)
    params: Dict[str, Any] = Field(default_factory=dict)
    parameters_json: Optional[Dict[str, Any]] = None
    result_summary: Dict[str, Any] = Field(default_factory=dict)
    results_json: Optional[Dict[str, Any]] = None
    target_tco2e_reduction: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)
    baseline_snapshot_id: Optional[str] = Field(default=None, max_length=36)
    solver_status: Optional[str] = Field(default=None, max_length=40)
    is_globally_optimal: Optional[bool] = None
    constraints_json: Optional[Dict[str, Any]] = None
    evidence_versions_json: Optional[Union[List[Dict[str, Any]], Dict[str, Any]]] = None


class ScenarioUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = None
    budget_inr: Optional[float] = Field(default=None, ge=0)
    tariff_inr_per_kwh: Optional[float] = Field(default=None, gt=0)
    objective: Optional[OptimizeObjective] = None
    selected_option_ids: Optional[List[str]] = None
    params: Optional[Dict[str, Any]] = None
    parameters_json: Optional[Dict[str, Any]] = None
    result_summary: Optional[Dict[str, Any]] = None
    results_json: Optional[Dict[str, Any]] = None
    target_tco2e_reduction: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)
    baseline_snapshot_id: Optional[str] = Field(default=None, max_length=36)
    solver_status: Optional[str] = Field(default=None, max_length=40)
    is_globally_optimal: Optional[bool] = None
    constraints_json: Optional[Dict[str, Any]] = None
    evidence_versions_json: Optional[Union[List[Dict[str, Any]], Dict[str, Any]]] = None
    version: int = Field(ge=1)


class ImplementationCreateRequest(BaseModel):
    facility_id: Optional[str] = None
    upgrade_option_id: Optional[str] = None
    scenario_id: Optional[str] = None
    target_id: Optional[str] = None
    title: str = Field(min_length=1, max_length=200)
    status: ImplementationStatus = "planned"
    overlap_group: Optional[str] = Field(default=None, max_length=120)
    start_date: Optional[date] = None
    implemented_date: Optional[date] = None
    planned_upfront_cost_inr: Optional[float] = Field(default=None, ge=0)
    actual_upfront_cost_inr: Optional[float] = Field(default=None, ge=0)
    planned_annual_extra_cost_inr: Optional[float] = Field(default=None, ge=0)
    actual_annual_extra_cost_inr: Optional[float] = Field(default=None, ge=0)
    expected_monthly_kwh_saved: Optional[float] = Field(default=None, ge=0)
    expected_annual_savings_inr: Optional[float] = Field(default=None, ge=0)
    projected_annual_savings_inr: Optional[float] = Field(default=None, ge=0)
    projected_annual_avoided_tco2e: Optional[float] = Field(default=None, ge=0)
    evidence_document_ids: Optional[List[str]] = None
    verification_tier: Optional[VerificationTier] = None
    notes: Optional[str] = None


class ImplementationUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    target_id: Optional[str] = None
    status: Optional[ImplementationStatus] = None
    overlap_group: Optional[str] = Field(default=None, max_length=120)
    start_date: Optional[date] = None
    implemented_date: Optional[date] = None
    planned_upfront_cost_inr: Optional[float] = Field(default=None, ge=0)
    actual_upfront_cost_inr: Optional[float] = Field(default=None, ge=0)
    planned_annual_extra_cost_inr: Optional[float] = Field(default=None, ge=0)
    actual_annual_extra_cost_inr: Optional[float] = Field(default=None, ge=0)
    expected_monthly_kwh_saved: Optional[float] = Field(default=None, ge=0)
    expected_annual_savings_inr: Optional[float] = Field(default=None, ge=0)
    evidence_document_ids: Optional[List[str]] = None
    verification_tier: Optional[VerificationTier] = None
    notes: Optional[str] = None
    change_reason: Optional[str] = Field(default=None, max_length=500)
    version: int = Field(ge=1)


class ImplementationReadingCreateRequest(BaseModel):
    reading_date: Optional[date] = None
    period_label: Optional[str] = None
    period_start: Optional[date] = None
    period_end: Optional[date] = None
    duration_days: Optional[int] = Field(default=None, ge=1)
    measured_kwh_saved: Optional[float] = Field(default=None, ge=0)
    measured_savings_inr: Optional[float] = None
    measured_cost_savings_inr: Optional[float] = None
    measured_tco2e_saved: Optional[float] = Field(default=None, ge=0)
    measured_tco2e_avoided: Optional[float] = Field(default=None, ge=0)
    actual_spend_inr: Optional[float] = Field(default=None, ge=0)
    actual_operating_cost_inr: Optional[float] = Field(default=None, ge=0)
    production_quantity: Optional[float] = Field(default=None, ge=0)
    production_unit: Optional[str] = Field(default=None, max_length=64)
    tariff_inr_per_kwh: Optional[float] = Field(default=None, ge=0)
    factor_version_tag: Optional[str] = Field(default=None, max_length=80)
    meter_reading_start: Optional[float] = Field(default=None, ge=0)
    meter_reading_end: Optional[float] = Field(default=None, ge=0)
    overlap_group: Optional[str] = Field(default=None, max_length=120)
    evidence_document_ids: Optional[List[str]] = None
    verification_tier: Optional[VerificationTier] = None
    is_comparable: Optional[bool] = None
    notes: Optional[str] = Field(default=None, max_length=1000)


# ---------------------------------------------------------------------------
# Reports / Sharing / Buyer Portal / Clarifications (/api/reports)
# ---------------------------------------------------------------------------

class ReportCreateRequest(BaseModel):
    facility_id: str
    period_id: str
    title: str = Field(min_length=1, max_length=255)
    report_type: ReportType = "buyer_report"
    calculation_snapshot_id: Optional[str] = None
    boundary_note: Optional[str] = Field(default=None, max_length=2000)


class ReportTransitionRequest(BaseModel):
    target_status: ReportStatus
    reason: Optional[str] = Field(default=None, max_length=500)
    superseded_by_report_id: Optional[str] = None
    version: int = Field(ge=1)


class AccessGrantCreateRequest(BaseModel):
    buyer_org_id: Optional[str] = None
    buyer_relationship_id: Optional[str] = None
    buyer_user_id: Optional[str] = None
    report_revision: Optional[int] = Field(default=None, ge=1)
    expires_at: Optional[datetime] = None


class ClarificationCreateRequest(BaseModel):
    subject: str = Field(min_length=1, max_length=255)
    body: str = Field(min_length=1, max_length=4000)


class ClarificationMessageCreateRequest(BaseModel):
    body: str = Field(min_length=1, max_length=4000)
