"""Indian MSME green financing scheme registry, matcher, simulator, and saved scenarios API.

Access control:
- ``GET /api/financing/schemes``, ``POST /api/financing/match``, and
  ``POST /api/financing/simulate``: supplier ``OWNER`` / ``OPERATOR`` only
  (buyer reviewers receive HTTP 403).
- ``GET / POST / DELETE /api/financing/scenarios*``: supplier ``OWNER`` only
  (operators and buyer reviewers receive HTTP 403).
- All state-changing routes require valid CSRF header matching the session cookie.
- Zero external network calls; operates strictly against the local versioned registry.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session as ORMSession

from ..db.models import (
    FinancingScenario,
    MemberRole,
    Session as DBSession,
    UpgradeOption,
    User,
)
from ..db.session import get_db
from ..models.schemas import DisbursementTiming
from ..security.audit import log_audit_event
from ..security.auth import (
    assert_facility_access,
    assert_org_access,
    get_current_session,
    get_current_user,
    require_csrf,
)
from ..services.financing_service import (
    SCHEMES_REGISTRY_VERSION,
    FinancingValidationError,
    get_scheme_by_code,
    list_schemes,
    match_schemes,
    simulate_financing,
)

router = APIRouter(prefix="/financing", tags=["MSME Green Financing & Schemes"])

_SUPPLIER_ROLES = [MemberRole.OWNER, MemberRole.OPERATOR]
_OWNER_ONLY = [MemberRole.OWNER]


# ---------------------------------------------------------------------------
# Request schemas (router-local to avoid touching shared schemas.py)
# ---------------------------------------------------------------------------


class SchemeMatchRequest(BaseModel):
    msme_size: Optional[Literal["micro", "small", "medium"]] = None
    sector: Optional[str] = Field(default=None, max_length=120)
    state: Optional[str] = Field(default=None, max_length=100)
    cluster: Optional[str] = Field(default=None, max_length=160)
    technology_category: Optional[str] = Field(default=None, max_length=120)
    project_cost_inr: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)
    zed_certified: Optional[bool] = None
    existing_loan_flag: Optional[bool] = None
    reference_date: Optional[date] = None


class FinancingSimulateRequest(BaseModel):
    capex_inr: float = Field(..., ge=0, allow_inf_nan=False)
    tenure_months: int = Field(..., ge=1, le=600, strict=True)
    annual_interest_rate_pct: float = Field(default=0.0, ge=0, le=100, allow_inf_nan=False)
    grant_inr: float = Field(default=0.0, ge=0, allow_inf_nan=False)
    capital_subsidy_inr: float = Field(default=0.0, ge=0, allow_inf_nan=False)
    interest_subvention_pct: float = Field(default=0.0, ge=0, le=100, allow_inf_nan=False)
    interest_subvention_years: Optional[int] = Field(default=None, ge=1, le=50, strict=True)
    upfront_fees_inr: float = Field(default=0.0, ge=0, allow_inf_nan=False)
    borrower_contribution_inr: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)
    loan_principal_inr: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)
    annual_energy_savings_inr: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)
    annual_extra_cost_inr: float = Field(default=0.0, ge=0, allow_inf_nan=False)
    disbursement_timing: DisbursementTiming = "upfront"
    lifetime_years: int = Field(default=10, ge=1, le=50, strict=True)
    scheme_code: Optional[str] = Field(default=None, max_length=120)


class FinancingScenarioCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    facility_id: Optional[str] = Field(default=None, max_length=64)
    upgrade_option_id: Optional[str] = Field(default=None, max_length=64)
    scheme_code: Optional[str] = Field(default=None, max_length=120)
    simulation: FinancingSimulateRequest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _require_org_id(session_obj: DBSession) -> str:
    if not session_obj.active_org_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active organisation selected.",
        )
    return session_obj.active_org_id


def _scenario_to_dict(row: FinancingScenario) -> Dict[str, Any]:
    return {
        "id": row.id,
        "org_id": row.org_id,
        "facility_id": row.facility_id,
        "upgrade_option_id": row.upgrade_option_id,
        "scheme_code": row.scheme_code,
        "scheme_version": row.scheme_version,
        "name": row.name,
        "inputs_json": row.inputs_json,
        "result_json": row.result_json,
        "created_by_user_id": row.created_by_user_id,
        "version": row.version,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


# ---------------------------------------------------------------------------
# Scheme Registry & Deterministic Matcher (OWNER / OPERATOR)
# ---------------------------------------------------------------------------


@router.get("/schemes")
def get_financing_schemes(
    scheme_status: Optional[str] = Query(default=None, alias="status"),
    assistance_type: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None, max_length=200),
    reference_date: Optional[date] = Query(default=None),
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=_SUPPLIER_ROLES)
    try:
        return list_schemes(
            status=scheme_status,
            assistance_type=assistance_type,
            search=search,
            reference_date=reference_date,
        )
    except FinancingValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.post("/match")
def match_financing_schemes(
    payload: SchemeMatchRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=_SUPPLIER_ROLES)
    try:
        return match_schemes(
            msme_size=payload.msme_size,
            sector=payload.sector,
            state=payload.state,
            cluster=payload.cluster,
            technology_category=payload.technology_category,
            project_cost_inr=payload.project_cost_inr,
            zed_certified=payload.zed_certified,
            existing_loan_flag=payload.existing_loan_flag,
            reference_date=payload.reference_date,
        )
    except FinancingValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.post("/simulate")
def simulate_financing_plan(
    payload: FinancingSimulateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=_SUPPLIER_ROLES)
    try:
        return simulate_financing(
            capex_inr=payload.capex_inr,
            tenure_months=payload.tenure_months,
            annual_interest_rate_pct=payload.annual_interest_rate_pct,
            grant_inr=payload.grant_inr,
            capital_subsidy_inr=payload.capital_subsidy_inr,
            interest_subvention_pct=payload.interest_subvention_pct,
            interest_subvention_years=payload.interest_subvention_years,
            upfront_fees_inr=payload.upfront_fees_inr,
            borrower_contribution_inr=payload.borrower_contribution_inr,
            loan_principal_inr=payload.loan_principal_inr,
            annual_energy_savings_inr=payload.annual_energy_savings_inr,
            annual_extra_cost_inr=payload.annual_extra_cost_inr,
            disbursement_timing=payload.disbursement_timing,
            lifetime_years=payload.lifetime_years,
            scheme_code=payload.scheme_code,
        )
    except FinancingValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


# ---------------------------------------------------------------------------
# Saved Financing Scenarios (OWNER only; CSRF on POST/DELETE)
# ---------------------------------------------------------------------------


@router.get("/scenarios")
def list_financing_scenarios(
    facility_id: Optional[str] = Query(default=None),
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=_OWNER_ONLY)
    stmt = select(FinancingScenario).where(FinancingScenario.org_id == org_id)
    if facility_id:
        assert_facility_access(session_obj, org_id, facility_id, user, db)
        stmt = stmt.where(FinancingScenario.facility_id == facility_id)
    rows = list(db.scalars(stmt.order_by(FinancingScenario.created_at.desc())).all())
    return [_scenario_to_dict(r) for r in rows]


@router.post("/scenarios", status_code=status.HTTP_201_CREATED)
def create_financing_scenario(
    payload: FinancingScenarioCreateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=_OWNER_ONLY)

    if payload.facility_id:
        assert_facility_access(session_obj, org_id, payload.facility_id, user, db)

    if payload.upgrade_option_id:
        opt = db.scalar(
            select(UpgradeOption).where(
                UpgradeOption.id == payload.upgrade_option_id,
                UpgradeOption.org_id == org_id,
            )
        )
        if opt is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Upgrade option not found for this organisation.",
            )

    sim_req = payload.simulation
    effective_scheme_code = (
        payload.scheme_code.strip()
        if payload.scheme_code and payload.scheme_code.strip()
        else (sim_req.scheme_code.strip() if sim_req.scheme_code and sim_req.scheme_code.strip() else None)
    )
    if effective_scheme_code is not None and get_scheme_by_code(effective_scheme_code) is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Unknown scheme_code '{effective_scheme_code}'.",
        )

    # Always recompute result server-side rather than trusting client numbers.
    try:
        result = simulate_financing(
            capex_inr=sim_req.capex_inr,
            tenure_months=sim_req.tenure_months,
            annual_interest_rate_pct=sim_req.annual_interest_rate_pct,
            grant_inr=sim_req.grant_inr,
            capital_subsidy_inr=sim_req.capital_subsidy_inr,
            interest_subvention_pct=sim_req.interest_subvention_pct,
            interest_subvention_years=sim_req.interest_subvention_years,
            upfront_fees_inr=sim_req.upfront_fees_inr,
            borrower_contribution_inr=sim_req.borrower_contribution_inr,
            loan_principal_inr=sim_req.loan_principal_inr,
            annual_energy_savings_inr=sim_req.annual_energy_savings_inr,
            annual_extra_cost_inr=sim_req.annual_extra_cost_inr,
            disbursement_timing=sim_req.disbursement_timing,
            lifetime_years=sim_req.lifetime_years,
            scheme_code=effective_scheme_code,
        )
    except FinancingValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    inputs_dict = sim_req.model_dump(mode="json")
    inputs_dict["scheme_code"] = effective_scheme_code

    row = FinancingScenario(
        org_id=org_id,
        facility_id=payload.facility_id,
        upgrade_option_id=payload.upgrade_option_id,
        scheme_code=effective_scheme_code,
        scheme_version=SCHEMES_REGISTRY_VERSION if effective_scheme_code else None,
        name=payload.name.strip(),
        inputs_json=inputs_dict,
        result_json=result,
        created_by_user_id=user.id,
        version=1,
    )
    db.add(row)
    db.flush()
    log_audit_event(
        db,
        action="financing.scenario_created",
        entity_type="financing_scenario",
        entity_id=row.id,
        org_id=org_id,
        facility_id=payload.facility_id,
        actor_user_id=user.id,
        summary_safe="Financing scenario saved.",
        metadata={"scheme_code": effective_scheme_code, "tenure_months": sim_req.tenure_months},
    )
    db.commit()
    db.refresh(row)
    return _scenario_to_dict(row)


@router.delete("/scenarios/{scenario_id}")
def delete_financing_scenario(
    scenario_id: str,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, str]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=_OWNER_ONLY)
    row = db.scalar(
        select(FinancingScenario).where(
            FinancingScenario.id == scenario_id,
            FinancingScenario.org_id == org_id,
        )
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Financing scenario not found.",
        )
    log_audit_event(
        db,
        action="financing.scenario_deleted",
        entity_type="financing_scenario",
        entity_id=row.id,
        org_id=org_id,
        facility_id=row.facility_id,
        actor_user_id=user.id,
        summary_safe="Financing scenario deleted.",
    )
    db.delete(row)
    db.commit()
    return {"status": "deleted", "id": scenario_id}
