"""Investment planning, budget optimization, scenarios, implementation tracking, and forecasts."""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session as ORMSession

from ..db.models import (
    CalculationSnapshot,
    ImplementationItem,
    MemberRole,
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
from ..services.forecast_service import (
    build_monthly_history,
    decompose_period_snapshots,
    forecast_emissions,
)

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
        "upfront_cost_inr": float(opt.upfront_cost_inr),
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
        "is_private": opt.is_private,
        "is_demo": opt.is_demo,
        "version": opt.version,
        "created_at": opt.created_at.isoformat() if opt.created_at else None,
    }


def _scenario_to_dict(sc: Scenario) -> Dict[str, Any]:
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
        "selected_option_ids": sc.selected_option_ids_json or [],
        "params": sc.params_json or {},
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
        "title": item.title,
        "status": item.status,
        "start_date": item.start_date.isoformat() if item.start_date else None,
        "expected_monthly_kwh_saved": (
            float(item.expected_monthly_kwh_saved) if item.expected_monthly_kwh_saved is not None else None
        ),
        "expected_annual_savings_inr": (
            float(item.expected_annual_savings_inr) if item.expected_annual_savings_inr is not None else None
        ),
        "actual_readings": item.actual_readings_json or [],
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
        upfront_cost_inr=Decimal(str(payload.upfront_cost_inr)),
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

    if payload.facility_id is not None:
        assert_facility_access(session_obj, org_id, payload.facility_id, user, db)
        opt.facility_id = payload.facility_id
    if payload.name is not None:
        opt.name = payload.name.strip()
    if payload.category is not None:
        opt.category = payload.category
    if payload.description is not None:
        opt.description = payload.description
    if payload.upfront_cost_inr is not None:
        opt.upfront_cost_inr = Decimal(str(payload.upfront_cost_inr))
    if payload.annual_extra_cost_inr is not None:
        opt.annual_extra_cost_inr = Decimal(str(payload.annual_extra_cost_inr))
    if payload.monthly_kwh_saved is not None:
        opt.monthly_kwh_saved = Decimal(str(payload.monthly_kwh_saved))
    if payload.monthly_savings_json is not None:
        opt.monthly_savings_json = payload.monthly_savings_json
    if payload.tariff_inr_per_kwh is not None:
        opt.tariff_inr_per_kwh = Decimal(str(payload.tariff_inr_per_kwh))
    if payload.lifetime_years is not None:
        opt.lifetime_years = payload.lifetime_years
    if payload.discount_rate is not None:
        opt.discount_rate = Decimal(str(payload.discount_rate))
    if payload.evidence_source is not None:
        opt.evidence_source = payload.evidence_source
    if payload.depends_on is not None:
        opt.depends_on_json = payload.depends_on
    if payload.mutually_exclusive_group is not None:
        opt.mutually_exclusive_group = payload.mutually_exclusive_group
    if payload.overlap_group is not None:
        opt.overlap_group = payload.overlap_group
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
# Budget Optimization
# ---------------------------------------------------------------------------


@router.post("/optimize")
def optimize_upgrades(
    payload: OptimizeRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    stmt = select(UpgradeOption).where(UpgradeOption.org_id == org_id)
    if payload.facility_id:
        assert_facility_access(session_obj, org_id, payload.facility_id, user, db)
        stmt = stmt.where(or_(UpgradeOption.facility_id == payload.facility_id, UpgradeOption.facility_id.is_(None)))
    if payload.option_ids:
        stmt = stmt.where(UpgradeOption.id.in_(payload.option_ids))

    rows = list(db.scalars(stmt.order_by(UpgradeOption.created_at.asc())).all())
    option_dicts = []
    for opt in rows:
        series = None
        if isinstance(opt.monthly_savings_json, list):
            series = opt.monthly_savings_json
        elif isinstance(opt.monthly_savings_json, dict) and isinstance(opt.monthly_savings_json.get("series"), list):
            series = opt.monthly_savings_json["series"]
        option_dicts.append(
            {
                "id": opt.id,
                "name": opt.name,
                "category": opt.category,
                "description": opt.description or "",
                "upfront_cost_inr": str(opt.upfront_cost_inr),
                "annual_extra_cost_inr": str(opt.annual_extra_cost_inr),
                "monthly_kwh_saved": str(opt.monthly_kwh_saved) if opt.monthly_kwh_saved is not None else None,
                "monthly_savings_series": series,
                "tariff_inr_per_kwh": (
                    str(payload.electricity_tariff_inr_per_kwh)
                    if payload.override_option_tariff or opt.tariff_inr_per_kwh is None
                    else str(opt.tariff_inr_per_kwh)
                ),
                "electricity_factor_kg_per_kwh": str(payload.electricity_factor_kg_per_kwh),
                "lifetime_years": payload.lifetime_years or opt.lifetime_years,
                "depends_on": opt.depends_on_json or [],
                "mutually_exclusive_group": opt.mutually_exclusive_group,
                "overlap_group": opt.overlap_group,
                "is_demo": opt.is_demo,
            }
        )

    result = evaluate_upgrade_options(
        option_dicts,
        budget_inr=str(payload.budget_inr),
        default_tariff_inr=str(payload.electricity_tariff_inr_per_kwh),
        electricity_factor_kg_per_kwh=str(payload.electricity_factor_kg_per_kwh),
        baseline_annual_kwh=str(payload.baseline_annual_kwh) if payload.baseline_annual_kwh is not None else None,
        objective=payload.objective,
        compare_months=12,
        discount_rate=str(payload.discount_rate),
        lifetime_years=payload.lifetime_years or 10,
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
    sc = Scenario(
        org_id=org_id,
        facility_id=payload.facility_id,
        period_id=payload.period_id,
        name=payload.name.strip(),
        description=payload.description,
        budget_inr=Decimal(str(payload.budget_inr)),
        tariff_inr_per_kwh=Decimal(str(payload.tariff_inr_per_kwh)),
        objective=payload.objective,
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
        title=payload.title.strip(),
        status=payload.status,
        start_date=payload.start_date,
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
        notes=payload.notes,
        version=1,
    )
    db.add(item)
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

    if payload.title is not None:
        item.title = payload.title.strip()
    if payload.status is not None:
        item.status = payload.status
    if payload.start_date is not None:
        item.start_date = payload.start_date
    if payload.expected_monthly_kwh_saved is not None:
        item.expected_monthly_kwh_saved = Decimal(str(payload.expected_monthly_kwh_saved))
    if payload.expected_annual_savings_inr is not None:
        item.expected_annual_savings_inr = Decimal(str(payload.expected_annual_savings_inr))
    if payload.notes is not None:
        item.notes = payload.notes
    item.version += 1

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

    readings = list(item.actual_readings_json or [])
    readings.append(
        {
            "reading_date": payload.reading_date.isoformat() if payload.reading_date else None,
            "period_label": payload.period_label,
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
            "notes": payload.notes,
            "data_status": "measured",
            "recorded_by_user_id": user.id,
        }
    )
    item.actual_readings_json = readings
    item.version += 1
    db.commit()
    db.refresh(item)
    return _impl_to_dict(item)


# ---------------------------------------------------------------------------
# Forecasts (owner/operator facility-scoped)
# ---------------------------------------------------------------------------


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
    # Keep ONLY the latest calculation snapshot per reporting period (sorted chronologically).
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

    snap_dicts: List[Dict[str, Any]] = []
    for period, s in ordered_pairs:
        snap_dicts.append(
            {
                "period": period.label,
                "period_label": period.label,
                "scope1_tco2e": str(s.scope1_tco2e),
                "scope2_tco2e": str(s.scope2_tco2e),
                "scope3_tco2e": str(s.scope3_tco2e),
                "total_tco2e": str(s.total_tco2e),
                "production_qty": (
                    str(period.production_quantity)
                    if period.production_quantity is not None
                    else None
                ),
                "production_unit": period.production_unit,
                "is_partial": bool(s.is_partial),
            }
        )

    decomposition: Optional[Dict[str, Any]] = None
    if len(ordered_pairs) >= 2:
        prev_period, prev_snap = ordered_pairs[-2]
        curr_period, curr_snap = ordered_pairs[-1]
        prev_lines = list((prev_snap.breakdown_json or {}).get("line_lineage") or [])
        curr_lines = list((curr_snap.breakdown_json or {}).get("line_lineage") or [])
        bridge = decompose_period_snapshots(prev_lines, curr_lines)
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
            "notes": (
                "Exact Decimal bridge separating activity/consumption changes from emission factor updates."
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
    }
