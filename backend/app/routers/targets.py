"""Buyer reduction targets, private supplier feasibility evaluation,
supplier-controlled counterproposal preview & approval, and lifecycle APIs."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional, Set

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session as ORMSession

from ..db.base import utc_now
from ..db.models import (
    BuyerRelationship,
    BuyerRelationshipStatus,
    BuyerTarget,
    BuyerTargetRevision,
    Facility,
    Invitation,
    MemberRole,
    Membership,
    MembershipStatus,
    Organisation,
    ReportingPeriod,
    Session as DBSession,
    User,
)
from ..db.session import get_db
from ..models.schemas import TargetMetric, TargetStatus
from ..security.audit import log_audit_event
from ..security.auth import (
    check_version,
    get_active_membership,
    get_current_session,
    get_current_user,
    require_csrf,
)
from ..services.target_service import (
    TargetError,
    build_counterproposal_preview,
    evaluate_target_for_supplier,
    get_approved_relationship_for_buyer_target,
    load_target_context_labels,
    maybe_expire_target,
    record_target_revision,
    sanitize_counter_projection_for_buyer,
    serialize_revision_for_buyer,
    serialize_revision_for_supplier,
    serialize_target_for_buyer,
    serialize_target_for_supplier,
    validate_target_transition,
    verify_measured_target_achievement,
)

router = APIRouter(prefix="/targets", tags=["Buyer Targets & Counterproposals"])


# ---------------------------------------------------------------------------
# Router-local request schemas (does not modify shared schemas.py)
# ---------------------------------------------------------------------------


class TargetCreateRequest(BaseModel):
    supplier_org_id: str = Field(min_length=1, max_length=36)
    buyer_relationship_id: str = Field(min_length=1, max_length=36)
    facility_id: str = Field(min_length=1, max_length=36)
    baseline_period_id: str = Field(min_length=1, max_length=36)
    title: str = Field(min_length=1, max_length=255)
    target_period_label: str = Field(min_length=1, max_length=100)
    target_start_date: Optional[date] = None
    target_end_date: Optional[date] = None
    scopes: List[Literal["1", "2", "3"]] = Field(default_factory=lambda: ["1", "2"], min_length=1)
    metric: TargetMetric = "absolute_tco2e"
    reduction_pct: float = Field(gt=0, le=100, allow_inf_nan=False)
    deadline_date: Optional[date] = None
    measurement_method: Optional[str] = Field(default=None, max_length=255)
    production_requirement_note: Optional[str] = Field(default=None, max_length=2000)
    expected_output_qty: Optional[float] = Field(default=None, gt=0, allow_inf_nan=False)
    expected_output_unit: Optional[str] = Field(default=None, max_length=64)
    expires_at: Optional[datetime] = None
    initial_status: Literal["draft", "proposed"] = "draft"
    change_reason: Optional[str] = Field(default=None, max_length=500)


class TargetEvaluateRequest(BaseModel):
    budget_inr: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)
    electricity_tariff_inr_per_kwh: Optional[float] = Field(default=None, gt=0, allow_inf_nan=False)
    electricity_factor_kg_per_kwh: Optional[float] = Field(default=None, gt=0, allow_inf_nan=False)
    discount_rate: float = Field(default=0.10, ge=0, le=1.0, allow_inf_nan=False)
    lifetime_years: int = Field(default=10, ge=1, le=50)
    reference_date: Optional[date] = None
    persist_private: bool = True


class CounterPreviewRequest(BaseModel):
    proposed_reduction_pct: Optional[float] = Field(default=None, gt=0, le=100, allow_inf_nan=False)
    proposed_deadline_date: Optional[date] = None
    proposed_target_period_label: Optional[str] = Field(default=None, max_length=100)
    supplier_message: Optional[str] = Field(default=None, max_length=1500)
    re_evaluate: bool = False
    budget_inr: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)
    electricity_tariff_inr_per_kwh: Optional[float] = Field(default=None, gt=0, allow_inf_nan=False)
    electricity_factor_kg_per_kwh: Optional[float] = Field(default=None, gt=0, allow_inf_nan=False)
    reference_date: Optional[date] = None


class CounterSubmitRequest(CounterPreviewRequest):
    explicit_approval: bool = False
    supplier_private_note: Optional[str] = Field(default=None, max_length=2000)
    change_reason: Optional[str] = Field(default=None, max_length=500)
    version: int = Field(ge=1)


class TargetTransitionRequest(BaseModel):
    target_status: TargetStatus
    change_reason: Optional[str] = Field(default=None, max_length=500)
    supplier_private_note: Optional[str] = Field(default=None, max_length=2000)
    evidence_snapshot_id: Optional[str] = Field(default=None, max_length=36)
    evidence_period_id: Optional[str] = Field(default=None, max_length=36)
    evidence_implementation_ids: Optional[List[str]] = None
    version: int = Field(ge=1)


# ---------------------------------------------------------------------------
# Authorisation helpers (supplier vs approved buyer relationship)
# ---------------------------------------------------------------------------


def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _get_buyer_org_ids(db: ORMSession, user: User, active_org_id: Optional[str]) -> Set[str]:
    org_ids = set(
        db.scalars(
            select(Membership.org_id).where(
                Membership.user_id == user.id,
                Membership.status == MembershipStatus.ACTIVE.value,
            )
        ).all()
    )
    if active_org_id:
        mem = get_active_membership(db, user.id, active_org_id)
        if mem is not None:
            org_ids.add(active_org_id)
    return org_ids


def _get_approved_buyer_relationship_ids(
    db: ORMSession,
    user: User,
    active_org_id: Optional[str],
) -> tuple[Set[str], Set[str]]:
    """Return (approved_rel_ids, accepted_rel_ids_from_invites)."""
    buyer_org_ids = _get_buyer_org_ids(db, user, active_org_id)
    approved_rel_ids: Set[str] = set()
    accepted_rel_ids: Set[str] = set()

    if buyer_org_ids:
        approved_rel_ids.update(
            db.scalars(
                select(BuyerRelationship.id).where(
                    BuyerRelationship.buyer_org_id.in_(buyer_org_ids),
                    BuyerRelationship.status == BuyerRelationshipStatus.APPROVED.value,
                )
            ).all()
        )

    accepted_invs = list(
        db.scalars(
            select(Invitation).where(
                Invitation.accepted_by_user_id == user.id,
                Invitation.buyer_relationship_id.is_not(None),
            )
        ).all()
    )
    cand_rel_ids: List[str] = []
    for inv in accepted_invs:
        mem = db.scalar(
            select(Membership).where(
                Membership.org_id == inv.org_id,
                Membership.user_id == user.id,
            )
        )
        if mem is not None and mem.status != MembershipStatus.ACTIVE.value:
            continue
        if inv.buyer_relationship_id:
            cand_rel_ids.append(inv.buyer_relationship_id)
    if cand_rel_ids:
        ok_rels = list(
            db.scalars(
                select(BuyerRelationship.id).where(
                    BuyerRelationship.id.in_(cand_rel_ids),
                    BuyerRelationship.status == BuyerRelationshipStatus.APPROVED.value,
                )
            ).all()
        )
        accepted_rel_ids.update(ok_rels)
        approved_rel_ids.update(ok_rels)

    return approved_rel_ids, accepted_rel_ids


def _resolve_target_actor(
    db: ORMSession,
    user: User,
    session_obj: DBSession,
    target: BuyerTarget,
) -> str:
    """Resolve effective role on a specific target: owner | operator | buyer_reviewer.

    Raises 403 for unrelated orgs or unapproved/revoked buyer relationships.
    """
    active_org_id = session_obj.active_org_id
    sup_mem = get_active_membership(db, user.id, target.supplier_org_id)
    if sup_mem is not None and sup_mem.role in (MemberRole.OWNER.value, MemberRole.OPERATOR.value):
        if active_org_id and active_org_id == target.supplier_org_id:
            if sup_mem.role == MemberRole.OPERATOR.value:
                scope = sup_mem.facility_scope_json
                if not isinstance(scope, list) or target.facility_id not in scope:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Operator is not authorised for this facility.",
                    )
            return sup_mem.role

    # Check approved buyer relationship
    approved_rel_ids, _ = _get_approved_buyer_relationship_ids(db, user, active_org_id)
    if target.buyer_relationship_id and target.buyer_relationship_id in approved_rel_ids:
        return MemberRole.BUYER_REVIEWER.value

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have access to this buyer target.",
    )


def _require_supplier_owner_for_target(
    db: ORMSession,
    user: User,
    session_obj: DBSession,
    target_id: str,
) -> BuyerTarget:
    target = db.get(BuyerTarget, target_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target not found.")
    actor_role = _resolve_target_actor(db, user, session_obj, target)
    if actor_role != MemberRole.OWNER.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the supplier owner can perform this action.",
        )
    return target


def _serialize_for_role(db: ORMSession, target: BuyerTarget, actor_role: str) -> Dict[str, Any]:
    labels = load_target_context_labels(db, target)
    if actor_role == MemberRole.BUYER_REVIEWER.value:
        return serialize_target_for_buyer(
            target,
            supplier_org_name=labels["supplier_org_name"],
            facility_name=labels["facility_name"],
            baseline_period_label=labels["baseline_period_label"],
        )
    return serialize_target_for_supplier(
        target,
        buyer_label=labels["buyer_label"],
        facility_name=labels["facility_name"],
        baseline_period_label=labels["baseline_period_label"],
        include_private=(actor_role == MemberRole.OWNER.value),
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/linked-suppliers")
def list_linked_suppliers(
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    """Buyer-safe list of approved supplier relationships with non-private facility & period IDs.

    Returns only organisation display names, facility names, and reporting period labels/dates
    for approved BuyerRelationships. Never exposes financials, activity records, drafts, or notes.
    """
    approved_rel_ids, _ = _get_approved_buyer_relationship_ids(db, user, session_obj.active_org_id)
    if not approved_rel_ids:
        return []

    rels = list(
        db.scalars(
            select(BuyerRelationship).where(
                BuyerRelationship.id.in_(approved_rel_ids),
                BuyerRelationship.status == BuyerRelationshipStatus.APPROVED.value,
            )
        ).all()
    )
    out: List[Dict[str, Any]] = []
    for rel in rels:
        org = db.get(Organisation, rel.supplier_org_id)
        if org is None:
            continue
        facilities = list(
            db.scalars(
                select(Facility)
                .where(Facility.org_id == org.id, Facility.active.is_(True))
                .order_by(Facility.name.asc())
            ).all()
        )
        fac_items: List[Dict[str, Any]] = []
        for fac in facilities:
            periods = list(
                db.scalars(
                    select(ReportingPeriod)
                    .where(
                        ReportingPeriod.org_id == org.id,
                        ReportingPeriod.facility_id == fac.id,
                    )
                    .order_by(ReportingPeriod.start_date.desc())
                ).all()
            )
            fac_items.append(
                {
                    "id": fac.id,
                    "name": fac.name,
                    "periods": [
                        {
                            "id": p.id,
                            "label": p.label,
                            "start_date": p.start_date.isoformat() if p.start_date else None,
                            "end_date": p.end_date.isoformat() if p.end_date else None,
                        }
                        for p in periods
                    ],
                }
            )
        out.append(
            {
                "buyer_relationship_id": rel.id,
                "supplier_org_id": org.id,
                "supplier_org_name": org.name,
                "facilities": fac_items,
            }
        )
    return out


@router.get("/")
def list_targets(
    status_filter: Optional[TargetStatus] = Query(default=None, alias="status"),
    facility_id: Optional[str] = Query(default=None),
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    active_org_id = session_obj.active_org_id
    if not active_org_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No active organisation selected.")

    mem = get_active_membership(db, user.id, active_org_id)
    expired_any = False

    if mem is not None and mem.role in (MemberRole.OWNER.value, MemberRole.OPERATOR.value):
        stmt = select(BuyerTarget).where(BuyerTarget.supplier_org_id == active_org_id)
        if facility_id:
            stmt = stmt.where(BuyerTarget.facility_id == facility_id)
        if status_filter:
            stmt = stmt.where(BuyerTarget.status == status_filter)
        if mem.role == MemberRole.OPERATOR.value:
            scope = mem.facility_scope_json if isinstance(mem.facility_scope_json, list) else []
            if not scope:
                return []
            stmt = stmt.where(BuyerTarget.facility_id.in_(scope))
        rows = list(db.scalars(stmt.order_by(BuyerTarget.updated_at.desc())).all())
        out: List[Dict[str, Any]] = []
        for t in rows:
            if maybe_expire_target(db, t):
                expired_any = True
            if status_filter and t.status != status_filter:
                continue
            out.append(_serialize_for_role(db, t, mem.role))
        if expired_any:
            db.commit()
        return out

    # Buyer view: strictly approved relationships only
    approved_rel_ids, _ = _get_approved_buyer_relationship_ids(db, user, active_org_id)
    if not approved_rel_ids:
        return []
    stmt = select(BuyerTarget).where(BuyerTarget.buyer_relationship_id.in_(approved_rel_ids))
    if facility_id:
        stmt = stmt.where(BuyerTarget.facility_id == facility_id)
    if status_filter:
        stmt = stmt.where(BuyerTarget.status == status_filter)
    rows = list(db.scalars(stmt.order_by(BuyerTarget.updated_at.desc())).all())
    out = []
    for t in rows:
        if maybe_expire_target(db, t):
            expired_any = True
        if status_filter and t.status != status_filter:
            continue
        out.append(_serialize_for_role(db, t, MemberRole.BUYER_REVIEWER.value))
    if expired_any:
        db.commit()
    return out


@router.post("/", status_code=status.HTTP_201_CREATED)
def create_target(
    payload: TargetCreateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    active_org_id = session_obj.active_org_id
    if not active_org_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No active organisation selected.")

    # Only buyers linked via an approved BuyerRelationship can create/propose targets.
    active_mem = get_active_membership(db, user.id, active_org_id)
    if active_mem is not None and active_org_id == payload.supplier_org_id and active_mem.role != MemberRole.BUYER_REVIEWER.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only an approved buyer reviewer can create a buyer target.",
        )

    buyer_org_ids = _get_buyer_org_ids(db, user, active_org_id)
    _, accepted_rel_ids = _get_approved_buyer_relationship_ids(db, user, active_org_id)

    try:
        rel = get_approved_relationship_for_buyer_target(
            db,
            payload.buyer_relationship_id,
            supplier_org_id=payload.supplier_org_id,
            buyer_org_ids=buyer_org_ids,
            accepted_rel_ids=accepted_rel_ids,
        )
    except TargetError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    facility = db.scalar(
        select(Facility).where(
            Facility.id == payload.facility_id,
            Facility.org_id == payload.supplier_org_id,
        )
    )
    if facility is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target facility not found for supplier.")

    baseline_period = db.scalar(
        select(ReportingPeriod).where(
            ReportingPeriod.id == payload.baseline_period_id,
            ReportingPeriod.org_id == payload.supplier_org_id,
            ReportingPeriod.facility_id == payload.facility_id,
        )
    )
    if baseline_period is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Baseline reporting period not found for supplier facility.",
        )

    if payload.target_start_date and payload.target_end_date and payload.target_end_date < payload.target_start_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="target_end_date must be on or after target_start_date.",
        )

    target = BuyerTarget(
        supplier_org_id=payload.supplier_org_id,
        buyer_org_id=rel.buyer_org_id or (active_org_id if active_org_id != payload.supplier_org_id else None),
        buyer_relationship_id=rel.id,
        facility_id=facility.id,
        baseline_period_id=baseline_period.id,
        title=payload.title.strip(),
        target_period_label=payload.target_period_label.strip(),
        target_start_date=payload.target_start_date,
        target_end_date=payload.target_end_date,
        scopes_json=sorted(set(payload.scopes)),
        metric=payload.metric,
        reduction_pct=Decimal(str(payload.reduction_pct)),
        deadline_date=payload.deadline_date,
        measurement_method=payload.measurement_method,
        production_requirement_note=payload.production_requirement_note,
        expected_output_qty=(
            Decimal(str(payload.expected_output_qty))
            if payload.expected_output_qty is not None
            else None
        ),
        expected_output_unit=payload.expected_output_unit.strip() if payload.expected_output_unit else None,
        status=payload.initial_status,
        current_revision=1,
        proposed_by_role=MemberRole.BUYER_REVIEWER.value,
        proposed_by_user_id=user.id,
        expires_at=_ensure_utc(payload.expires_at),
        version=1,
    )
    db.add(target)
    db.flush()

    record_target_revision(
        db,
        target,
        actor_role=MemberRole.BUYER_REVIEWER.value,
        actor_user_id=user.id,
        change_reason=payload.change_reason or f"Target created as {payload.initial_status}.",
    )
    log_audit_event(
        db,
        action="target.created",
        entity_type="buyer_target",
        entity_id=target.id,
        org_id=target.supplier_org_id,
        facility_id=target.facility_id,
        actor_user_id=user.id,
        summary_safe=f"Buyer target created with status '{target.status}'.",
        metadata={"metric": target.metric, "status": target.status},
    )
    db.commit()
    db.refresh(target)
    return _serialize_for_role(db, target, MemberRole.BUYER_REVIEWER.value)


@router.get("/{target_id}")
def get_target(
    target_id: str,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    target = db.get(BuyerTarget, target_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target not found.")
    actor_role = _resolve_target_actor(db, user, session_obj, target)
    if maybe_expire_target(db, target):
        db.commit()
        db.refresh(target)
    return _serialize_for_role(db, target, actor_role)


@router.post("/{target_id}/evaluate")
def evaluate_target(
    target_id: str,
    payload: TargetEvaluateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    target = _require_supplier_owner_for_target(db, user, session_obj, target_id)
    if maybe_expire_target(db, target):
        db.commit()
        db.refresh(target)

    result = evaluate_target_for_supplier(
        db,
        target,
        budget_inr=payload.budget_inr,
        electricity_tariff_inr_per_kwh=payload.electricity_tariff_inr_per_kwh,
        electricity_factor_kg_per_kwh=payload.electricity_factor_kg_per_kwh,
        discount_rate=Decimal(str(payload.discount_rate)),
        lifetime_years=payload.lifetime_years,
        reference_date=payload.reference_date,
        persist_private=payload.persist_private,
        actor_user_id=user.id,
    )
    if payload.persist_private:
        db.commit()
        db.refresh(target)
        result["target_version"] = target.version
    return result


@router.post("/{target_id}/counter/preview")
def preview_counterproposal(
    target_id: str,
    payload: CounterPreviewRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    target = _require_supplier_owner_for_target(db, user, session_obj, target_id)
    if maybe_expire_target(db, target):
        db.commit()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Target has expired.")

    if payload.re_evaluate or not target.supplier_private_plan_json:
        evaluation = evaluate_target_for_supplier(
            db,
            target,
            budget_inr=payload.budget_inr,
            electricity_tariff_inr_per_kwh=payload.electricity_tariff_inr_per_kwh,
            electricity_factor_kg_per_kwh=payload.electricity_factor_kg_per_kwh,
            reference_date=payload.reference_date,
            persist_private=True,
            actor_user_id=user.id,
        )
        db.commit()
        db.refresh(target)
    else:
        evaluation = dict(target.supplier_private_plan_json)

    target_dict = serialize_target_for_buyer(target)
    preview = build_counterproposal_preview(
        evaluation,
        target_dict=target_dict,
        proposed_reduction_pct=payload.proposed_reduction_pct,
        proposed_deadline_date=payload.proposed_deadline_date,
        proposed_target_period_label=payload.proposed_target_period_label,
        supplier_message=payload.supplier_message,
    )
    preview["target_id"] = target.id
    preview["target_version"] = target.version
    return preview


@router.post("/{target_id}/counter")
def submit_counterproposal(
    target_id: str,
    payload: CounterSubmitRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    target = _require_supplier_owner_for_target(db, user, session_obj, target_id)
    if maybe_expire_target(db, target):
        db.commit()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Target has expired.")

    if not payload.explicit_approval:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="explicit_approval=true is required before sending a counterproposal to the buyer.",
        )

    check_version(target, payload.version)

    try:
        validate_target_transition(
            target.status,
            "counter_proposed",
            MemberRole.OWNER.value,
            expires_at=target.expires_at,
        )
    except TargetError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    if payload.re_evaluate or not target.supplier_private_plan_json:
        evaluation = evaluate_target_for_supplier(
            db,
            target,
            budget_inr=payload.budget_inr,
            electricity_tariff_inr_per_kwh=payload.electricity_tariff_inr_per_kwh,
            electricity_factor_kg_per_kwh=payload.electricity_factor_kg_per_kwh,
            reference_date=payload.reference_date,
            persist_private=True,
            actor_user_id=user.id,
        )
    else:
        evaluation = dict(target.supplier_private_plan_json)

    preview = build_counterproposal_preview(
        evaluation,
        target_dict=serialize_target_for_buyer(target),
        proposed_reduction_pct=payload.proposed_reduction_pct,
        proposed_deadline_date=payload.proposed_deadline_date,
        proposed_target_period_label=payload.proposed_target_period_label,
        supplier_message=payload.supplier_message,
    )
    buyer_projection = sanitize_counter_projection_for_buyer(preview["buyer_visible_preview"]) or {}
    buyer_projection["approved_at"] = utc_now().isoformat()

    target.shared_counter_projection_json = buyer_projection
    target.status = "counter_proposed"
    target.current_revision += 1
    target.version += 1

    record_target_revision(
        db,
        target,
        actor_role=MemberRole.OWNER.value,
        actor_user_id=user.id,
        supplier_private_note=payload.supplier_private_note,
        change_reason=payload.change_reason or "Supplier approved and submitted counterproposal.",
    )
    log_audit_event(
        db,
        action="target.counter_proposed",
        entity_type="buyer_target",
        entity_id=target.id,
        org_id=target.supplier_org_id,
        facility_id=target.facility_id,
        actor_user_id=user.id,
        summary_safe="Supplier approved and submitted buyer-visible counterproposal.",
        metadata={"revision": target.current_revision},
    )
    db.commit()
    db.refresh(target)
    return _serialize_for_role(db, target, MemberRole.OWNER.value)


@router.post("/{target_id}/transition")
def transition_target(
    target_id: str,
    payload: TargetTransitionRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    target = db.get(BuyerTarget, target_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target not found.")
    actor_role = _resolve_target_actor(db, user, session_obj, target)

    if maybe_expire_target(db, target):
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Target has expired and cannot accept further state transitions.",
        )

    if payload.target_status == "counter_proposed":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Use POST /api/targets/{id}/counter with explicit_approval=true to submit a counterproposal.",
        )

    check_version(target, payload.version)

    try:
        validate_target_transition(
            target.status,
            payload.target_status,
            actor_role,
            expires_at=target.expires_at,
        )
    except TargetError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    verified_evidence: Optional[Dict[str, Any]] = None
    if payload.target_status == "achieved":
        try:
            verified_evidence = verify_measured_target_achievement(
                db,
                target,
                evidence_snapshot_id=payload.evidence_snapshot_id,
                evidence_period_id=payload.evidence_period_id,
                evidence_implementation_ids=payload.evidence_implementation_ids,
            )
        except TargetError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    now = utc_now()
    target.status = payload.target_status
    if payload.target_status == "accepted":
        target.accepted_at = now
    if payload.target_status == "achieved":
        target.achieved_at = now
    target.current_revision += 1
    target.version += 1

    # Buyers can never write supplier_private_note.
    priv_note = payload.supplier_private_note if actor_role == MemberRole.OWNER.value else None
    record_target_revision(
        db,
        target,
        actor_role=actor_role,
        actor_user_id=user.id,
        supplier_private_note=priv_note,
        change_reason=payload.change_reason or f"Status changed to {payload.target_status}.",
    )
    log_audit_event(
        db,
        action=f"target.{payload.target_status}",
        entity_type="buyer_target",
        entity_id=target.id,
        org_id=target.supplier_org_id,
        facility_id=target.facility_id,
        actor_user_id=user.id,
        summary_safe=f"Buyer target transitioned to '{payload.target_status}'.",
        metadata={
            "revision": target.current_revision,
            "actor_role": actor_role,
            **({"verified_basis": verified_evidence["basis"]} if verified_evidence else {}),
        },
    )
    db.commit()
    db.refresh(target)
    resp = _serialize_for_role(db, target, actor_role)
    if verified_evidence is not None:
        resp["measured_achievement_evidence"] = verified_evidence
    return resp


@router.get("/{target_id}/revisions")
def list_target_revisions(
    target_id: str,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    target = db.get(BuyerTarget, target_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target not found.")
    actor_role = _resolve_target_actor(db, user, session_obj, target)
    if maybe_expire_target(db, target):
        db.commit()

    revs = list(
        db.scalars(
            select(BuyerTargetRevision)
            .where(BuyerTargetRevision.target_id == target.id)
            .order_by(BuyerTargetRevision.revision.asc())
        ).all()
    )
    if actor_role == MemberRole.BUYER_REVIEWER.value:
        return [serialize_revision_for_buyer(r) for r in revs]
    return [
        serialize_revision_for_supplier(r, include_private=(actor_role == MemberRole.OWNER.value))
        for r in revs
    ]
