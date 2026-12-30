"""Investment planning, exact portfolio optimization, checklists, scenarios,
implementation tracking, two-period efficiency comparisons, and forecasts."""

from __future__ import annotations

import calendar
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session as ORMSession

from ..db.models import (
    ActivityRecord,
    CalculationSnapshot,
    DuplicateStatus,
    ImplementationItem,
    ImplementationRevision,
    MemberRole,
    Organisation,
    RecordKind,
    ReportingPeriod,
    Scenario,
    Session as DBSession,
    UpgradeOption,
    User,
)
from ..db.session import get_db
from ..models.schemas import (
    ImplementationCreateRequest,
    ImplementationReadingCreateRequest,
    ImplementationUpdateRequest,
    OptimizeRequest,
    ScenarioCreateRequest,
    ScenarioUpdateRequest,
    UpgradeOptionCreateRequest,
    UpgradeOptionUpdateRequest,
)
from ..security.audit import log_audit_event
from ..security.auth import (
    assert_facility_access,
    assert_org_access,
    check_version,
    get_current_session,
    get_current_user,
    require_csrf,
)
from ..services.circular_recommender import evaluate_upgrade_options
from ..services.emission_engine import UnitConversionError, normalize_to_base_unit
from ..services.forecast_service import (
    build_monthly_history,
    compare_two_periods,
    decompose_period_snapshots,
    forecast_emissions,
)
from ..services.implementation_service import (
    LEGACY_STATUSES,
    LEGACY_WORKFLOW_EQUIVALENTS,
    ImplementationError,
    assert_frozen_forecast_unchanged,
    freeze_forecast_if_needed,
    get_implementation_impact_for_db,
    map_to_workflow_stage,
    record_implementation_revision,
    validate_implementation_transition,
)
from ..services.optimizer_service import evaluate_operational_checklists


class PlanningOptimizeRequest(OptimizeRequest):
    """Router-local extension adding Phase 1 solver & constraint options."""

    planning_mode: Optional[Literal["zero_investment", "fixed_budget", "target_constraint"]] = None
    electricity_factor_kg_per_kwh: Optional[float] = Field(default=None, gt=0, allow_inf_nan=False)
    target_tco2e_reduction: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)
    carbon_weight: float = Field(default=0.5, ge=0.0, le=1.0, allow_inf_nan=False)
    max_downtime_hours: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)
    max_lead_time_days: Optional[int] = Field(default=None, ge=0)
    max_deadline_date: Optional[date] = None
    max_payback_months: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)
    max_production_impact: Optional[str] = Field(default=None, max_length=40)
    resource_caps: Optional[Dict[str, Any]] = None
    overlap_mode: Literal["disallow_multiple", "allow_all_unmodeled"] = "disallow_multiple"
    reference_date: Optional[date] = None
    include_checklists: bool = True
    checklist_evidence: Optional[Dict[str, Any]] = None
    max_nodes: int = Field(default=250_000, ge=1, le=2_000_000)
    time_limit_ms: int = Field(default=1500, ge=10, le=10_000)


def _resolve_tariff_inr(
    db: ORMSession,
    org_id: str,
    explicit_tariff: Optional[float],
    *,
    required: bool = True,
) -> tuple[Optional[Decimal], bool]:
    org = db.get(Organisation, org_id)
    is_demo = bool(org.is_demo_sandbox) if org else False
    if explicit_tariff is not None:
        return Decimal(str(explicit_tariff)), is_demo
    if org is not None and org.electricity_tariff_inr is not None and org.electricity_tariff_inr > 0:
        return Decimal(str(org.electricity_tariff_inr)), is_demo
    if is_demo:
        return Decimal("8.00"), True
    if not required:
        return None, is_demo
    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail="Electricity tariff (INR/kWh) is required when no tariff is configured for this organisation.",
    )


def _derive_annual_baseline_kwh(
    db: ORMSession,
    org_id: str,
    facility_id: Optional[str],
    period_id: Optional[str],
) -> Optional[Decimal]:
    if not period_id:
        return None
    period = db.scalar(
        select(ReportingPeriod).where(
            ReportingPeriod.id == period_id,
            ReportingPeriod.org_id == org_id,
        )
    )
    if period is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reporting period not found.")
    if facility_id and period.facility_id != facility_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reporting period does not belong to the selected facility.",
        )
    elec_records = list(
        db.scalars(
            select(ActivityRecord).where(
                ActivityRecord.org_id == org_id,
                ActivityRecord.facility_id == period.facility_id,
                ActivityRecord.period_id == period.id,
                ActivityRecord.record_kind == RecordKind.ELECTRICITY.value,
                ActivityRecord.duplicate_status.notin_(
                    [
                        DuplicateStatus.EXCLUDED.value,
                        DuplicateStatus.EXACT_DUPLICATE.value,
                        DuplicateStatus.CONFLICT.value,
                    ]
                ),
            )
        ).all()
    )
    total_kwh = Decimal("0")
    found = False
    for rec in elec_records:
        if rec.normalised_quantity is not None and (rec.normalised_unit or "").lower() == "kwh":
            total_kwh += Decimal(str(rec.normalised_quantity))
            found = True
        elif rec.quantity is not None and rec.original_unit:
            try:
                nq, nu = normalize_to_base_unit(Decimal(str(rec.quantity)), rec.original_unit)
                if nu.lower() == "kwh":
                    total_kwh += nq
                    found = True
            except UnitConversionError:
                continue
    if not found:
        return None
    days = (period.end_date - period.start_date).days + 1
    if days <= 0:
        return None
    is_full_single_month = (
        period.start_date.year == period.end_date.year
        and period.start_date.month == period.end_date.month
        and period.start_date.day == 1
        and period.end_date.day == calendar.monthrange(period.start_date.year, period.start_date.month)[1]
    )
    if is_full_single_month:
        return total_kwh * Decimal("12")
    return (total_kwh * Decimal("365")) / Decimal(days)


router = APIRouter(prefix="/planning", tags=["Investment Planning & Forecasting"])


def _require_org_id(session_obj: DBSession) -> str:
    if not session_obj.active_org_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active organisation selected.",
        )
    return session_obj.active_org_id


def _opt_to_dict(opt: UpgradeOption) -> Dict[str, Any]:
    return {
        "id": opt.id,
        "org_id": opt.org_id,
        "facility_id": opt.facility_id,
        "name": opt.name,
        "category": opt.category,
        "description": opt.description,
        # Preserve None (unknown investment cost) distinctly from explicit 0.0
        "upfront_cost_inr": float(opt.upfront_cost_inr) if opt.upfront_cost_inr is not None else None,
        "annual_extra_cost_inr": float(opt.annual_extra_cost_inr),
        "monthly_kwh_saved": float(opt.monthly_kwh_saved) if opt.monthly_kwh_saved is not None else None,
        "monthly_savings_json": opt.monthly_savings_json,
        "tariff_inr_per_kwh": float(opt.tariff_inr_per_kwh) if opt.tariff_inr_per_kwh is not None else None,
        "lifetime_years": opt.lifetime_years,
        "discount_rate": float(opt.discount_rate),
        "evidence_source": opt.evidence_source,
        "depends_on": opt.depends_on_json or [],
        "mutually_exclusive_group": opt.mutually_exclusive_group,
        "overlap_group": opt.overlap_group,
        "action_type": opt.action_type,
        "is_zero_investment_candidate": bool(opt.is_zero_investment_candidate),
        "is_mandatory": bool(opt.is_mandatory),
        "lead_time_days": opt.lead_time_days,
        "deadline_date": opt.deadline_date.isoformat() if opt.deadline_date else None,
        "downtime_hours": float(opt.downtime_hours) if opt.downtime_hours is not None else None,
        "production_impact_note": opt.production_impact_note,
        "risks_note": opt.risks_note,
        "implementation_steps_json": opt.implementation_steps_json,
        "required_inputs_json": opt.required_inputs_json,
        "verification_method": opt.verification_method,
        "resource_caps_json": opt.resource_caps_json,
        "compatibility_group": opt.compatibility_group,
        "avoided_fuel_json": opt.avoided_fuel_json,
        "avoided_material_json": opt.avoided_material_json,
        "payback_ceiling_months": float(opt.payback_ceiling_months) if opt.payback_ceiling_months is not None else None,
        "is_tariff_shift_only": bool(opt.is_tariff_shift_only),
        "is_private": opt.is_private,
        "is_demo": opt.is_demo,
        "version": opt.version,
        "created_at": opt.created_at.isoformat() if opt.created_at else None,
    }


def _scenario_to_dict(sc: Scenario) -> Dict[str, Any]:
    params = sc.params_json or {}
    return {
        "id": sc.id,
        "org_id": sc.org_id,
        "facility_id": sc.facility_id,
        "period_id": sc.period_id,
        "name": sc.name,
        "description": sc.description,
        "budget_inr": float(sc.budget_inr),
        "tariff_inr_per_kwh": float(sc.tariff_inr_per_kwh),
        "objective": sc.objective,
        "planning_mode": params.get("planning_mode"),
        "target_tco2e_reduction": float(sc.target_tco2e_reduction) if sc.target_tco2e_reduction is not None else None,
        "baseline_snapshot_id": sc.baseline_snapshot_id,
        "solver_status": sc.solver_status,
        "is_globally_optimal": sc.is_globally_optimal,
        "constraints_json": sc.constraints_json,
        "evidence_versions_json": sc.evidence_versions_json,
        "selected_option_ids": sc.selected_option_ids_json or [],
        "params": params,
        "result_summary": sc.result_summary_json or {},
        "is_projected": sc.is_projected,
        "version": sc.version,
        "created_at": sc.created_at.isoformat() if sc.created_at else None,
    }


def _impl_to_dict(item: ImplementationItem) -> Dict[str, Any]:
    return {
        "id": item.id,
        "org_id": item.org_id,
        "facility_id": item.facility_id,
        "upgrade_option_id": item.upgrade_option_id,
        "scenario_id": item.scenario_id,
        "target_id": item.target_id,
        "title": item.title,
        "status": item.status,
        "workflow_stage": map_to_workflow_stage(item.status),
        "is_legacy_status": item.status in LEGACY_STATUSES,
        "legacy_workflow_equivalents": LEGACY_WORKFLOW_EQUIVALENTS.get(item.status),
        "overlap_group": item.overlap_group,
        "start_date": item.start_date.isoformat() if item.start_date else None,
        "implemented_date": item.implemented_date.isoformat() if item.implemented_date else None,
        "planned_upfront_cost_inr": (
            float(item.planned_upfront_cost_inr) if item.planned_upfront_cost_inr is not None else None
        ),
        "actual_upfront_cost_inr": (
            float(item.actual_upfront_cost_inr) if item.actual_upfront_cost_inr is not None else None
        ),
        "planned_annual_extra_cost_inr": (
            float(item.planned_annual_extra_cost_inr) if item.planned_annual_extra_cost_inr is not None else None
        ),
        "actual_annual_extra_cost_inr": (
            float(item.actual_annual_extra_cost_inr) if item.actual_annual_extra_cost_inr is not None else None
        ),
        "expected_monthly_kwh_saved": (
            float(item.expected_monthly_kwh_saved) if item.expected_monthly_kwh_saved is not None else None
        ),
        "expected_annual_savings_inr": (
            float(item.expected_annual_savings_inr) if item.expected_annual_savings_inr is not None else None
        ),
        "frozen_forecast_json": item.frozen_forecast_json,
        "is_forecast_frozen": item.frozen_forecast_json is not None,
        "actual_readings": item.actual_readings_json or [],
        "evidence_document_ids": item.evidence_document_ids_json or [],
        "verification_tier": item.verification_tier,
        "notes": item.notes,
        "version": item.version,
        "created_at": item.created_at.isoformat() if item.created_at else None,
    }


# ---------------------------------------------------------------------------
# Upgrade Options (owner only; strictly hidden from buyer_reviewer)
# ---------------------------------------------------------------------------


@router.get("/options")
def list_upgrade_options(
    facility_id: Optional[str] = Query(default=None),
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    stmt = select(UpgradeOption).where(UpgradeOption.org_id == org_id)
    if facility_id:
        assert_facility_access(session_obj, org_id, facility_id, user, db)
        stmt = stmt.where(or_(UpgradeOption.facility_id == facility_id, UpgradeOption.facility_id.is_(None)))
    rows = list(db.scalars(stmt.order_by(UpgradeOption.created_at.asc())).all())
    return [_opt_to_dict(r) for r in rows]


@router.post("/options", status_code=status.HTTP_201_CREATED)
def create_upgrade_option(
    payload: UpgradeOptionCreateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    if payload.facility_id:
        assert_facility_access(session_obj, org_id, payload.facility_id, user, db)

    opt = UpgradeOption(
        org_id=org_id,
        facility_id=payload.facility_id,
        name=payload.name.strip(),
        category=payload.category,
        description=payload.description,
        # CRITICAL: preserve None (unknown investment cost) — never coerce to 0!
        upfront_cost_inr=(
            Decimal(str(payload.upfront_cost_inr))
            if payload.upfront_cost_inr is not None
            else None
        ),
        annual_extra_cost_inr=Decimal(str(payload.annual_extra_cost_inr)),
        monthly_kwh_saved=(
            Decimal(str(payload.monthly_kwh_saved))
            if payload.monthly_kwh_saved is not None
            else None
        ),
        monthly_savings_json=payload.monthly_savings_json,
        tariff_inr_per_kwh=(
            Decimal(str(payload.tariff_inr_per_kwh))
            if payload.tariff_inr_per_kwh is not None
            else None
        ),
        lifetime_years=payload.lifetime_years,
        discount_rate=Decimal(str(payload.discount_rate)),
        evidence_source=payload.evidence_source,
        depends_on_json=payload.depends_on,
        mutually_exclusive_group=payload.mutually_exclusive_group,
        overlap_group=payload.overlap_group,
        action_type=payload.action_type,
        is_zero_investment_candidate=payload.is_zero_investment_candidate,
        is_mandatory=payload.is_mandatory,
        lead_time_days=payload.lead_time_days,
        deadline_date=payload.deadline_date,
        downtime_hours=Decimal(str(payload.downtime_hours)) if payload.downtime_hours is not None else None,
        production_impact_note=payload.production_impact_note,
        risks_note=payload.risks_note,
        implementation_steps_json=payload.implementation_steps_json,
        required_inputs_json=payload.required_inputs_json,
        verification_method=payload.verification_method,
        resource_caps_json=payload.resource_caps_json,
        compatibility_group=payload.compatibility_group,
        avoided_fuel_json=payload.avoided_fuel_json,
        avoided_material_json=payload.avoided_material_json,
        payback_ceiling_months=(
            Decimal(str(payload.payback_ceiling_months))
            if payload.payback_ceiling_months is not None
            else None
        ),
        is_tariff_shift_only=payload.is_tariff_shift_only,
        is_private=payload.is_private,
        version=1,
        is_demo=False,
    )
    db.add(opt)
    db.flush()
    log_audit_event(
        db,
        action="planning.option_created",
        entity_type="upgrade_option",
        entity_id=opt.id,
        org_id=org_id,
        facility_id=payload.facility_id,
        actor_user_id=user.id,
        summary_safe="Upgrade option created.",
    )
    db.commit()
    db.refresh(opt)
    return _opt_to_dict(opt)


@router.patch("/options/{option_id}")
def update_upgrade_option(
    option_id: str,
    payload: UpgradeOptionUpdateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    opt = db.scalar(
        select(UpgradeOption).where(UpgradeOption.id == option_id, UpgradeOption.org_id == org_id)
    )
    if opt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Upgrade option not found.")
    check_version(opt, payload.version)

    fields_set = payload.model_fields_set
    if payload.facility_id is not None:
        assert_facility_access(session_obj, org_id, payload.facility_id, user, db)
        opt.facility_id = payload.facility_id
    if payload.name is not None:
        opt.name = payload.name.strip()
    if payload.category is not None:
        opt.category = payload.category
    if payload.description is not None:
        opt.description = payload.description
    if "upfront_cost_inr" in fields_set:
        opt.upfront_cost_inr = (
            Decimal(str(payload.upfront_cost_inr))
            if payload.upfront_cost_inr is not None
            else None
        )
    if payload.annual_extra_cost_inr is not None:
        opt.annual_extra_cost_inr = Decimal(str(payload.annual_extra_cost_inr))
    if "monthly_kwh_saved" in fields_set:
        opt.monthly_kwh_saved = (
            Decimal(str(payload.monthly_kwh_saved))
            if payload.monthly_kwh_saved is not None
            else None
        )
    if "monthly_savings_json" in fields_set:
        opt.monthly_savings_json = payload.monthly_savings_json
    if "tariff_inr_per_kwh" in fields_set:
        opt.tariff_inr_per_kwh = (
            Decimal(str(payload.tariff_inr_per_kwh))
            if payload.tariff_inr_per_kwh is not None
            else None
        )
    if payload.lifetime_years is not None:
        opt.lifetime_years = payload.lifetime_years
    if payload.discount_rate is not None:
        opt.discount_rate = Decimal(str(payload.discount_rate))
    if "evidence_source" in fields_set:
        opt.evidence_source = payload.evidence_source
    if "depends_on" in fields_set:
        opt.depends_on_json = payload.depends_on
    if "mutually_exclusive_group" in fields_set:
        opt.mutually_exclusive_group = payload.mutually_exclusive_group
    if "overlap_group" in fields_set:
        opt.overlap_group = payload.overlap_group
    if "action_type" in fields_set:
        opt.action_type = payload.action_type
    if payload.is_zero_investment_candidate is not None:
        opt.is_zero_investment_candidate = payload.is_zero_investment_candidate
    if payload.is_mandatory is not None:
        opt.is_mandatory = payload.is_mandatory
    if "lead_time_days" in fields_set:
        opt.lead_time_days = payload.lead_time_days
    if "deadline_date" in fields_set:
        opt.deadline_date = payload.deadline_date
    if "downtime_hours" in fields_set:
        opt.downtime_hours = Decimal(str(payload.downtime_hours)) if payload.downtime_hours is not None else None
    if "production_impact_note" in fields_set:
        opt.production_impact_note = payload.production_impact_note
    if "risks_note" in fields_set:
        opt.risks_note = payload.risks_note
    if "implementation_steps_json" in fields_set:
        opt.implementation_steps_json = payload.implementation_steps_json
    if "required_inputs_json" in fields_set:
        opt.required_inputs_json = payload.required_inputs_json
    if "verification_method" in fields_set:
        opt.verification_method = payload.verification_method
    if "resource_caps_json" in fields_set:
        opt.resource_caps_json = payload.resource_caps_json
    if "compatibility_group" in fields_set:
        opt.compatibility_group = payload.compatibility_group
    if "avoided_fuel_json" in fields_set:
        opt.avoided_fuel_json = payload.avoided_fuel_json
    if "avoided_material_json" in fields_set:
        opt.avoided_material_json = payload.avoided_material_json
    if "payback_ceiling_months" in fields_set:
        opt.payback_ceiling_months = (
            Decimal(str(payload.payback_ceiling_months))
            if payload.payback_ceiling_months is not None
            else None
        )
    if payload.is_tariff_shift_only is not None:
        opt.is_tariff_shift_only = payload.is_tariff_shift_only
    if payload.is_private is not None:
        opt.is_private = payload.is_private
    opt.version += 1

    db.commit()
    db.refresh(opt)
    return _opt_to_dict(opt)


@router.delete("/options/{option_id}")
def delete_upgrade_option(
    option_id: str,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> dict:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    opt = db.scalar(
        select(UpgradeOption).where(UpgradeOption.id == option_id, UpgradeOption.org_id == org_id)
    )
    if opt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Upgrade option not found.")
    db.delete(opt)
    db.commit()
    return {"status": "deleted", "id": option_id}


# ---------------------------------------------------------------------------
# Zero-Investment / Operational Checklists (owner/operator)
# ---------------------------------------------------------------------------


@router.get("/checklists")
def get_operational_checklists(
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER, MemberRole.OPERATOR])
    return {
        "planning_mode": "zero_investment",
        "disclaimer": (
            "Operational guidance checklists only. Never infers machine loads from monthly bills, "
            "never invents savings percentages, and never compromises safety, ventilation, maintenance, "
            "quality, or required production."
        ),
        "checklists": evaluate_operational_checklists(),
    }


# ---------------------------------------------------------------------------
# Exact Portfolio Optimization (owner only)
# ---------------------------------------------------------------------------


@router.post("/optimize")
def optimize_upgrades(
    payload: PlanningOptimizeRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    if payload.facility_id:
        assert_facility_access(session_obj, org_id, payload.facility_id, user, db)

    stmt = select(UpgradeOption).where(UpgradeOption.org_id == org_id)
    if payload.facility_id:
        stmt = stmt.where(or_(UpgradeOption.facility_id == payload.facility_id, UpgradeOption.facility_id.is_(None)))
    if payload.option_ids:
        stmt = stmt.where(UpgradeOption.id.in_(payload.option_ids))

    rows = list(db.scalars(stmt.order_by(UpgradeOption.created_at.asc())).all())

    # Require tariff when no tariff configured AND (portfolio is empty or has electricity-saving option without own tariff)
    has_elec_needing_tariff = (len(rows) == 0) or any(
        (r.monthly_kwh_saved is not None or r.monthly_savings_json is not None)
        and (payload.override_option_tariff or r.tariff_inr_per_kwh is None)
        for r in rows
    )
    resolved_tariff, is_demo = _resolve_tariff_inr(
        db,
        org_id,
        payload.electricity_tariff_inr_per_kwh,
        required=has_elec_needing_tariff,
    )

    baseline_annual_kwh_val: Optional[Any] = (
        str(payload.baseline_annual_kwh) if payload.baseline_annual_kwh is not None else None
    )
    if baseline_annual_kwh_val is None and payload.period_id:
        derived = _derive_annual_baseline_kwh(db, org_id, payload.facility_id, payload.period_id)
        if derived is not None:
            baseline_annual_kwh_val = str(derived)

    option_dicts: List[Dict[str, Any]] = []
    for opt in rows:
        series = None
        if isinstance(opt.monthly_savings_json, list):
            series = opt.monthly_savings_json
        elif isinstance(opt.monthly_savings_json, dict) and isinstance(opt.monthly_savings_json.get("series"), list):
            series = opt.monthly_savings_json["series"]
        eff_tariff = (
            str(resolved_tariff)
            if (resolved_tariff is not None and (payload.override_option_tariff or opt.tariff_inr_per_kwh is None))
            else (str(opt.tariff_inr_per_kwh) if opt.tariff_inr_per_kwh is not None else None)
        )
        option_dicts.append(
            {
                "id": opt.id,
                "name": opt.name,
                "category": opt.category,
                "action_type": opt.action_type,
                "description": opt.description or "",
                # Preserve None distinctly from explicit 0
                "upfront_cost_inr": str(opt.upfront_cost_inr) if opt.upfront_cost_inr is not None else None,
                "annual_extra_cost_inr": str(opt.annual_extra_cost_inr),
                "monthly_kwh_saved": str(opt.monthly_kwh_saved) if opt.monthly_kwh_saved is not None else None,
                "monthly_savings_series": series,
                "tariff_inr_per_kwh": eff_tariff,
                "electricity_factor_kg_per_kwh": (
                    str(payload.electricity_factor_kg_per_kwh)
                    if payload.electricity_factor_kg_per_kwh is not None
                    else None
                ),
                "lifetime_years": payload.lifetime_years or opt.lifetime_years,
                "depends_on": opt.depends_on_json or [],
                "mutually_exclusive_group": opt.mutually_exclusive_group,
                "overlap_group": opt.overlap_group,
                "compatibility_group": opt.compatibility_group,
                "is_zero_investment_candidate": bool(opt.is_zero_investment_candidate),
                "is_mandatory": bool(opt.is_mandatory),
                "lead_time_days": opt.lead_time_days,
                "deadline_date": opt.deadline_date.isoformat() if opt.deadline_date else None,
                "downtime_hours": str(opt.downtime_hours) if opt.downtime_hours is not None else None,
                "production_impact_note": opt.production_impact_note,
                "resource_caps_json": opt.resource_caps_json,
                "avoided_fuel_json": opt.avoided_fuel_json,
                "avoided_material_json": opt.avoided_material_json,
                "payback_ceiling_months": (
                    str(opt.payback_ceiling_months) if opt.payback_ceiling_months is not None else None
                ),
                "is_tariff_shift_only": bool(opt.is_tariff_shift_only),
                "is_demo": opt.is_demo,
            }
        )

    result = evaluate_upgrade_options(
        option_dicts,
        budget_inr=str(payload.budget_inr),
        planning_mode=payload.planning_mode,
        default_tariff_inr=str(resolved_tariff) if resolved_tariff is not None else None,
        electricity_factor_kg_per_kwh=(
            str(payload.electricity_factor_kg_per_kwh)
            if payload.electricity_factor_kg_per_kwh is not None
            else None
        ),
        baseline_annual_kwh=baseline_annual_kwh_val,
        objective=payload.objective,
        compare_months=payload.compare_months or 12,
        discount_rate=str(payload.discount_rate),
        lifetime_years=payload.lifetime_years or 10,
        target_tco2e_reduction=(
            str(payload.target_tco2e_reduction) if payload.target_tco2e_reduction is not None else None
        ),
        carbon_weight=str(payload.carbon_weight),
        max_downtime_hours=str(payload.max_downtime_hours) if payload.max_downtime_hours is not None else None,
        max_lead_time_days=payload.max_lead_time_days,
        max_deadline_date=payload.max_deadline_date,
        max_payback_months=str(payload.max_payback_months) if payload.max_payback_months is not None else None,
        max_production_impact=payload.max_production_impact,
        resource_caps=payload.resource_caps,
        overlap_mode=payload.overlap_mode,
        reference_date=payload.reference_date,
        max_nodes=payload.max_nodes,
        time_limit_ms=payload.time_limit_ms,
        include_checklists=payload.include_checklists,
        checklist_evidence=payload.checklist_evidence,
        is_demo=is_demo,
    )
    result["language"] = payload.language
    return result


# ---------------------------------------------------------------------------
# Saved Scenarios (owner only)
# ---------------------------------------------------------------------------


@router.get("/scenarios")
def list_scenarios(
    facility_id: Optional[str] = Query(default=None),
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    stmt = select(Scenario).where(Scenario.org_id == org_id)
    if facility_id:
        assert_facility_access(session_obj, org_id, facility_id, user, db)
        stmt = stmt.where(Scenario.facility_id == facility_id)
    rows = list(db.scalars(stmt.order_by(Scenario.created_at.desc())).all())
    return [_scenario_to_dict(r) for r in rows]


@router.get("/scenarios/{scenario_id}")
def get_scenario(
    scenario_id: str,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    sc = db.scalar(select(Scenario).where(Scenario.id == scenario_id, Scenario.org_id == org_id))
    if sc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scenario not found.")
    return _scenario_to_dict(sc)


@router.post("/scenarios", status_code=status.HTTP_201_CREATED)
def create_scenario(
    payload: ScenarioCreateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    if payload.facility_id:
        assert_facility_access(session_obj, org_id, payload.facility_id, user, db)
    resolved_tariff, _ = _resolve_tariff_inr(db, org_id, payload.tariff_inr_per_kwh)
    assert resolved_tariff is not None
    sc = Scenario(
        org_id=org_id,
        facility_id=payload.facility_id,
        period_id=payload.period_id,
        name=payload.name.strip(),
        description=payload.description,
        budget_inr=Decimal(str(payload.budget_inr)),
        tariff_inr_per_kwh=resolved_tariff,
        objective=payload.objective,
        target_tco2e_reduction=(
            Decimal(str(payload.target_tco2e_reduction))
            if payload.target_tco2e_reduction is not None
            else None
        ),
        baseline_snapshot_id=payload.baseline_snapshot_id,
        solver_status=payload.solver_status,
        is_globally_optimal=payload.is_globally_optimal,
        constraints_json=payload.constraints_json,
        evidence_versions_json=payload.evidence_versions_json,
        selected_option_ids_json=payload.selected_option_ids,
        params_json=payload.parameters_json if payload.parameters_json is not None else payload.params,
        result_summary_json=payload.results_json if payload.results_json is not None else payload.result_summary,
        is_projected=True,
        created_by_user_id=user.id,
        version=1,
    )
    db.add(sc)
    db.commit()
    db.refresh(sc)
    return _scenario_to_dict(sc)


@router.patch("/scenarios/{scenario_id}")
def update_scenario(
    scenario_id: str,
    payload: ScenarioUpdateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    sc = db.scalar(select(Scenario).where(Scenario.id == scenario_id, Scenario.org_id == org_id))
    if sc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scenario not found.")
    check_version(sc, payload.version)

    fields_set = payload.model_fields_set
    if payload.name is not None:
        sc.name = payload.name.strip()
    if payload.description is not None:
        sc.description = payload.description
    if payload.budget_inr is not None:
        sc.budget_inr = Decimal(str(payload.budget_inr))
    if payload.tariff_inr_per_kwh is not None:
        sc.tariff_inr_per_kwh = Decimal(str(payload.tariff_inr_per_kwh))
    if payload.objective is not None:
        sc.objective = payload.objective
    if "target_tco2e_reduction" in fields_set:
        sc.target_tco2e_reduction = (
            Decimal(str(payload.target_tco2e_reduction))
            if payload.target_tco2e_reduction is not None
            else None
        )
    if "baseline_snapshot_id" in fields_set:
        sc.baseline_snapshot_id = payload.baseline_snapshot_id
    if "solver_status" in fields_set:
        sc.solver_status = payload.solver_status
    if "is_globally_optimal" in fields_set:
        sc.is_globally_optimal = payload.is_globally_optimal
    if "constraints_json" in fields_set:
        sc.constraints_json = payload.constraints_json
    if "evidence_versions_json" in fields_set:
        sc.evidence_versions_json = payload.evidence_versions_json
    if payload.selected_option_ids is not None:
        sc.selected_option_ids_json = payload.selected_option_ids
    if payload.params is not None or payload.parameters_json is not None:
        sc.params_json = payload.parameters_json if payload.parameters_json is not None else (payload.params or {})
    if payload.result_summary is not None or payload.results_json is not None:
        sc.result_summary_json = payload.results_json if payload.results_json is not None else (payload.result_summary or {})
    sc.version += 1

    db.commit()
    db.refresh(sc)
    return _scenario_to_dict(sc)


@router.delete("/scenarios/{scenario_id}")
def delete_scenario(
    scenario_id: str,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> dict:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    sc = db.scalar(select(Scenario).where(Scenario.id == scenario_id, Scenario.org_id == org_id))
    if sc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scenario not found.")
    db.delete(sc)
    db.commit()
    return {"status": "deleted", "id": scenario_id}


# ---------------------------------------------------------------------------
# Implementations & Measured Follow-up Readings (owner only)
# ---------------------------------------------------------------------------


@router.get("/implementations")
def list_implementations(
    facility_id: Optional[str] = Query(default=None),
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    stmt = select(ImplementationItem).where(ImplementationItem.org_id == org_id)
    if facility_id:
        assert_facility_access(session_obj, org_id, facility_id, user, db)
        stmt = stmt.where(ImplementationItem.facility_id == facility_id)
    rows = list(db.scalars(stmt.order_by(ImplementationItem.created_at.desc())).all())
    return [_impl_to_dict(r) for r in rows]


@router.post("/implementations", status_code=status.HTTP_201_CREATED)
def create_implementation(
    payload: ImplementationCreateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    fac_id = payload.facility_id or session_obj.active_facility_id
    if not fac_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="facility_id is required.")
    assert_facility_access(session_obj, org_id, fac_id, user, db)

    expected_sav = (
        payload.expected_annual_savings_inr
        if payload.expected_annual_savings_inr is not None
        else payload.projected_annual_savings_inr
    )
    item = ImplementationItem(
        org_id=org_id,
        facility_id=fac_id,
        upgrade_option_id=payload.upgrade_option_id,
        scenario_id=payload.scenario_id,
        target_id=payload.target_id,
        title=payload.title.strip(),
        status=payload.status,
        overlap_group=payload.overlap_group.strip() if payload.overlap_group else None,
        start_date=payload.start_date,
        implemented_date=payload.implemented_date,
        planned_upfront_cost_inr=(
            Decimal(str(payload.planned_upfront_cost_inr))
            if payload.planned_upfront_cost_inr is not None
            else None
        ),
        actual_upfront_cost_inr=(
            Decimal(str(payload.actual_upfront_cost_inr))
            if payload.actual_upfront_cost_inr is not None
            else None
        ),
        planned_annual_extra_cost_inr=(
            Decimal(str(payload.planned_annual_extra_cost_inr))
            if payload.planned_annual_extra_cost_inr is not None
            else None
        ),
        actual_annual_extra_cost_inr=(
            Decimal(str(payload.actual_annual_extra_cost_inr))
            if payload.actual_annual_extra_cost_inr is not None
            else None
        ),
        expected_monthly_kwh_saved=(
            Decimal(str(payload.expected_monthly_kwh_saved))
            if payload.expected_monthly_kwh_saved is not None
            else None
        ),
        expected_annual_savings_inr=(
            Decimal(str(expected_sav))
            if expected_sav is not None
            else None
        ),
        actual_readings_json=[],
        evidence_document_ids_json=payload.evidence_document_ids or [],
        verification_tier=payload.verification_tier,
        notes=payload.notes,
        version=1,
    )
    freeze_forecast_if_needed(item, db=db, target_status=payload.status)
    db.add(item)
    db.flush()
    record_implementation_revision(
        db,
        item,
        actor_user_id=user.id,
        change_reason=f"Created with status '{item.status}'.",
    )
    log_audit_event(
        db,
        action="planning.implementation_created",
        entity_type="implementation_item",
        entity_id=item.id,
        org_id=org_id,
        facility_id=fac_id,
        actor_user_id=user.id,
        summary_safe=f"Implementation item created with status '{item.status}'.",
    )
    db.commit()
    db.refresh(item)
    return _impl_to_dict(item)


@router.patch("/implementations/{impl_id}")
def update_implementation(
    impl_id: str,
    payload: ImplementationUpdateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    item = db.scalar(
        select(ImplementationItem).where(
            ImplementationItem.id == impl_id,
            ImplementationItem.org_id == org_id,
        )
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Implementation item not found.")
    check_version(item, payload.version)

    fields_set = payload.model_fields_set

    # Reject any overwrite to locked forecast baseline fields once frozen_forecast_json exists.
    attempted_locked: Dict[str, Any] = {}
    for fld in (
        "expected_monthly_kwh_saved",
        "expected_annual_savings_inr",
        "planned_upfront_cost_inr",
        "planned_annual_extra_cost_inr",
    ):
        if fld in fields_set:
            attempted_locked[fld] = getattr(payload, fld)
    try:
        assert_frozen_forecast_unchanged(item, attempted_locked)
        if payload.status is not None:
            validate_implementation_transition(
                item.status,
                payload.status,
                change_reason=payload.change_reason,
            )
    except ImplementationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    if payload.title is not None:
        item.title = payload.title.strip()
    if "target_id" in fields_set:
        item.target_id = payload.target_id
    if "overlap_group" in fields_set:
        item.overlap_group = payload.overlap_group.strip() if payload.overlap_group else None
    if payload.start_date is not None:
        item.start_date = payload.start_date
    if "implemented_date" in fields_set:
        item.implemented_date = payload.implemented_date
    if "planned_upfront_cost_inr" in fields_set:
        item.planned_upfront_cost_inr = (
            Decimal(str(payload.planned_upfront_cost_inr))
            if payload.planned_upfront_cost_inr is not None
            else None
        )
    if "actual_upfront_cost_inr" in fields_set:
        item.actual_upfront_cost_inr = (
            Decimal(str(payload.actual_upfront_cost_inr))
            if payload.actual_upfront_cost_inr is not None
            else None
        )
    if "planned_annual_extra_cost_inr" in fields_set:
        item.planned_annual_extra_cost_inr = (
            Decimal(str(payload.planned_annual_extra_cost_inr))
            if payload.planned_annual_extra_cost_inr is not None
            else None
        )
    if "actual_annual_extra_cost_inr" in fields_set:
        item.actual_annual_extra_cost_inr = (
            Decimal(str(payload.actual_annual_extra_cost_inr))
            if payload.actual_annual_extra_cost_inr is not None
            else None
        )
    if "expected_monthly_kwh_saved" in fields_set and payload.expected_monthly_kwh_saved is not None:
        item.expected_monthly_kwh_saved = Decimal(str(payload.expected_monthly_kwh_saved))
    if "expected_annual_savings_inr" in fields_set and payload.expected_annual_savings_inr is not None:
        item.expected_annual_savings_inr = Decimal(str(payload.expected_annual_savings_inr))
    if "evidence_document_ids" in fields_set:
        item.evidence_document_ids_json = payload.evidence_document_ids or []
    if "verification_tier" in fields_set:
        item.verification_tier = payload.verification_tier
    if payload.notes is not None:
        item.notes = payload.notes

    # Freeze immutable forecast BEFORE moving into implemented / monitoring / evaluated / closed.
    froze_now = False
    if payload.status is not None:
        froze_now = freeze_forecast_if_needed(item, db=db, target_status=payload.status)
        item.status = payload.status
    item.version += 1

    record_implementation_revision(
        db,
        item,
        actor_user_id=user.id,
        change_reason=payload.change_reason or (
            "Forecast frozen and status updated." if froze_now else "Implementation updated."
        ),
    )
    log_audit_event(
        db,
        action="planning.implementation_updated",
        entity_type="implementation_item",
        entity_id=item.id,
        org_id=org_id,
        facility_id=item.facility_id,
        actor_user_id=user.id,
        summary_safe=f"Implementation item updated (status='{item.status}', forecast_frozen={item.frozen_forecast_json is not None}).",
        metadata={"status": item.status, "forecast_frozen_now": froze_now, "reason": payload.change_reason},
    )
    db.commit()
    db.refresh(item)
    return _impl_to_dict(item)


@router.post("/implementations/{impl_id}/readings")
def add_implementation_reading(
    impl_id: str,
    payload: ImplementationReadingCreateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    item = db.scalar(
        select(ImplementationItem).where(
            ImplementationItem.id == impl_id,
            ImplementationItem.org_id == org_id,
        )
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Implementation item not found.")

    if payload.period_start and payload.period_end and payload.period_end < payload.period_start:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="period_end must be on or after period_start.",
        )

    eff_tier = payload.verification_tier or item.verification_tier or "self_reported"
    data_status = "estimated" if eff_tier == "estimated" else "measured"
    meter_delta: Optional[float] = None
    if payload.meter_reading_start is not None and payload.meter_reading_end is not None:
        meter_delta = float(Decimal(str(payload.meter_reading_end)) - Decimal(str(payload.meter_reading_start)))

    readings = list(item.actual_readings_json or [])
    readings.append(
        {
            "reading_date": payload.reading_date.isoformat() if payload.reading_date else None,
            "period_label": payload.period_label,
            "period_start": payload.period_start.isoformat() if payload.period_start else None,
            "period_end": payload.period_end.isoformat() if payload.period_end else None,
            "duration_days": payload.duration_days,
            "measured_kwh_saved": payload.measured_kwh_saved,
            "measured_savings_inr": (
                payload.measured_savings_inr
                if payload.measured_savings_inr is not None
                else payload.measured_cost_savings_inr
            ),
            "measured_tco2e_saved": (
                payload.measured_tco2e_saved
                if payload.measured_tco2e_saved is not None
                else payload.measured_tco2e_avoided
            ),
            "actual_spend_inr": payload.actual_spend_inr,
            "actual_operating_cost_inr": payload.actual_operating_cost_inr,
            "production_quantity": payload.production_quantity,
            "production_unit": payload.production_unit,
            "tariff_inr_per_kwh": payload.tariff_inr_per_kwh,
            "factor_version_tag": payload.factor_version_tag,
            "meter_reading_start": payload.meter_reading_start,
            "meter_reading_end": payload.meter_reading_end,
            "meter_delta": meter_delta,
            "overlap_group": payload.overlap_group or item.overlap_group,
            "evidence_document_ids": payload.evidence_document_ids or [],
            "verification_tier": eff_tier,
            "is_comparable": payload.is_comparable if payload.is_comparable is not None else True,
            "notes": payload.notes,
            "data_status": data_status,
            "recorded_by_user_id": user.id,
        }
    )
    item.actual_readings_json = readings
    item.version += 1
    record_implementation_revision(
        db,
        item,
        actor_user_id=user.id,
        change_reason=f"Added {data_status} reading ({payload.period_label or payload.reading_date or 'undated'}).",
    )
    log_audit_event(
        db,
        action="planning.implementation_reading_added",
        entity_type="implementation_item",
        entity_id=item.id,
        org_id=org_id,
        facility_id=item.facility_id,
        actor_user_id=user.id,
        summary_safe=f"Follow-up reading recorded ({data_status}, tier={eff_tier}).",
    )
    db.commit()
    db.refresh(item)
    return _impl_to_dict(item)


@router.get("/implementations/{impl_id}/impact")
def get_implementation_impact(
    impl_id: str,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    try:
        return get_implementation_impact_for_db(db, org_id, impl_id)
    except ImplementationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/implementations/{impl_id}/revisions")
def list_implementation_revisions(
    impl_id: str,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    item = db.scalar(
        select(ImplementationItem).where(
            ImplementationItem.id == impl_id,
            ImplementationItem.org_id == org_id,
        )
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Implementation item not found.")
    revs = list(
        db.scalars(
            select(ImplementationRevision)
            .where(ImplementationRevision.implementation_id == item.id)
            .order_by(ImplementationRevision.revision.asc())
        ).all()
    )
    return [
        {
            "id": r.id,
            "implementation_id": r.implementation_id,
            "revision": r.revision,
            "status_at_revision": r.status_at_revision,
            "snapshot": r.snapshot_json,
            "change_reason": r.change_reason,
            "changed_by_user_id": r.changed_by_user_id,
            "changed_at": r.changed_at.isoformat() if r.changed_at else None,
        }
        for r in revs
    ]


# ---------------------------------------------------------------------------
# Two-Period Efficiency Comparison & Forecasts (owner/operator; private rev)
# ---------------------------------------------------------------------------


def _snapshot_to_compare_dict(period: ReportingPeriod, snap: CalculationSnapshot) -> Dict[str, Any]:
    bd = snap.breakdown_json or {}
    return {
        "period_id": period.id,
        "period": period.label,
        "period_label": period.label,
        "facility_id": period.facility_id,
        "start_date": period.start_date.isoformat(),
        "end_date": period.end_date.isoformat(),
        "scope1_tco2e": str(snap.scope1_tco2e),
        "scope2_tco2e": str(snap.scope2_tco2e),
        "scope3_tco2e": str(snap.scope3_tco2e),
        "total_tco2e": str(snap.total_tco2e),
        "production_qty": (
            str(period.production_quantity)
            if period.production_quantity is not None
            else None
        ),
        "production_unit": period.production_unit,
        "revenue_inr": str(period.revenue_inr) if period.revenue_inr is not None else None,
        "boundary_note": period.boundary_note,
        "product_mix_note": period.product_mix_note,
        "is_partial": bool(snap.is_partial),
        "factor_versions": list(snap.factor_versions_used_json or []),
        "line_lineage": list(bd.get("line_lineage") or []),
    }


@router.get("/compare")
def compare_reporting_periods(
    baseline_period_id: str = Query(...),
    current_period_id: str = Query(...),
    facility_id: Optional[str] = Query(default=None),
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    """Supplier-only two-period efficiency comparison (OWNER/OPERATOR only).

    Private revenue intensity (kg CO2e / INR 1 lakh) is returned ONLY here and
    NEVER exposed on buyer-facing endpoints.
    """
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER, MemberRole.OPERATOR])

    b_period = db.scalar(
        select(ReportingPeriod).where(ReportingPeriod.id == baseline_period_id, ReportingPeriod.org_id == org_id)
    )
    c_period = db.scalar(
        select(ReportingPeriod).where(ReportingPeriod.id == current_period_id, ReportingPeriod.org_id == org_id)
    )
    if b_period is None or c_period is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reporting period not found.")

    assert_facility_access(session_obj, org_id, b_period.facility_id, user, db)
    assert_facility_access(session_obj, org_id, c_period.facility_id, user, db)
    if facility_id:
        assert_facility_access(session_obj, org_id, facility_id, user, db)

    b_snap = db.scalar(
        select(CalculationSnapshot)
        .where(
            CalculationSnapshot.org_id == org_id,
            CalculationSnapshot.period_id == b_period.id,
        )
        .order_by(CalculationSnapshot.computed_at.desc())
        .limit(1)
    )
    c_snap = db.scalar(
        select(CalculationSnapshot)
        .where(
            CalculationSnapshot.org_id == org_id,
            CalculationSnapshot.period_id == c_period.id,
        )
        .order_by(CalculationSnapshot.computed_at.desc())
        .limit(1)
    )
    if b_snap is None or c_snap is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Both baseline and current periods must have at least one calculation snapshot before comparing.",
        )

    comparison = compare_two_periods(
        _snapshot_to_compare_dict(b_period, b_snap),
        _snapshot_to_compare_dict(c_period, c_snap),
        include_revenue=True,
    )
    comparison["baseline_period_id"] = b_period.id
    comparison["current_period_id"] = c_period.id
    comparison["baseline_snapshot_id"] = b_snap.id
    comparison["current_snapshot_id"] = c_snap.id
    return comparison


@router.get("/forecasts")
def get_facility_forecasts(
    facility_id: Optional[str] = Query(default=None),
    horizon_months: int = Query(default=6, ge=1, le=24),
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER, MemberRole.OPERATOR])
    fac_id = facility_id or session_obj.active_facility_id
    if not fac_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="facility_id is required.")
    facility = assert_facility_access(session_obj, org_id, fac_id, user, db)

    snaps = list(
        db.scalars(
            select(CalculationSnapshot)
            .where(
                CalculationSnapshot.org_id == org_id,
                CalculationSnapshot.facility_id == facility.id,
            )
            .order_by(CalculationSnapshot.computed_at.asc())
        ).all()
    )
    latest_by_period: Dict[str, tuple[ReportingPeriod, CalculationSnapshot]] = {}
    for s in snaps:
        period = db.get(ReportingPeriod, s.period_id)
        if period is None:
            continue
        latest_by_period[period.id] = (period, s)

    ordered_pairs = sorted(
        latest_by_period.values(),
        key=lambda pair: (pair[0].start_date, pair[0].label),
    )

    snap_dicts: List[Dict[str, Any]] = [
        _snapshot_to_compare_dict(period, s) for period, s in ordered_pairs
    ]

    decomposition: Optional[Dict[str, Any]] = None
    comparison: Optional[Dict[str, Any]] = None
    if len(ordered_pairs) >= 2:
        prev_period, prev_snap = ordered_pairs[-2]
        curr_period, curr_snap = ordered_pairs[-1]
        prev_lines = list((prev_snap.breakdown_json or {}).get("line_lineage") or [])
        curr_lines = list((curr_snap.breakdown_json or {}).get("line_lineage") or [])
        bridge = decompose_period_snapshots(prev_lines, curr_lines)
        comparison = compare_two_periods(
            _snapshot_to_compare_dict(prev_period, prev_snap),
            _snapshot_to_compare_dict(curr_period, curr_snap),
            include_revenue=True,
        )
        decomposition = {
            "from_period": prev_period.label,
            "to_period": curr_period.label,
            "previous_tco2e": float(prev_snap.total_tco2e),
            "current_tco2e": float(curr_snap.total_tco2e),
            "total_change_tco2e": bridge["total_delta_tco2e"],
            "consumption_change_tco2e": bridge["total_consumption_change_tco2e"],
            "factor_update_change_tco2e": bridge["total_factor_update_change_tco2e"],
            "factor_update_tco2e": bridge["total_factor_update_change_tco2e"],
            "bridge_reconciles": bridge["bridge_reconciles"],
            "by_activity": bridge["by_activity"],
            "production_effect_t": comparison["decomposition"]["production_effect_t"],
            "efficiency_effect_t": comparison["decomposition"]["efficiency_effect_t"],
            "factor_effect_t": comparison["decomposition"]["factor_effect_t"],
            "unexplained_residual_t": comparison["decomposition"]["unexplained_residual_t"],
            "notes": (
                "Shows how changes in activity and emission factors each contributed to the reported change."
                if bridge["bridge_reconciles"]
                else "Bridge reconciliation mismatch detected; inspect underlying line units."
            ),
        }

    history = build_monthly_history(snap_dicts)
    forecast = forecast_emissions(snap_dicts, horizon_months=horizon_months)
    return {
        "facility_id": facility.id,
        "facility_name": facility.name,
        "history": history,
        "forecast": forecast,
        "decomposition": decomposition,
        "period_comparison": comparison,
    }
