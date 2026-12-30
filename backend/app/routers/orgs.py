"""Organisation settings, facilities, periods, members, invitations, relationships, audit events, and pilot metrics."""

from __future__ import annotations

from datetime import timedelta, timezone
from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session as ORMSession

from ..db.base import utc_now
from ..db.models import (
    AuditEvent,
    BuyerRelationship,
    BuyerRelationshipStatus,
    Facility,
    Invitation,
    MemberRole,
    Membership,
    MembershipStatus,
    Organisation,
    PilotMetric,
    ReportingPeriod,
    Session as DBSession,
    User,
)
from ..db.session import get_db
from ..models.schemas import (
    AuditEventOut,
    BuyerRelationshipCreateRequest,
    BuyerRelationshipOut,
    BuyerRelationshipUpdateRequest,
    FacilityCreateRequest,
    FacilityOut,
    FacilityUpdateRequest,
    InvitationAcceptRequest,
    InvitationCreateRequest,
    InvitationOut,
    MemberOut,
    MemberUpdateRequest,
    OrgDetailOut,
    OrgUpdateRequest,
    PeriodCreateRequest,
    PeriodOut,
    PeriodUpdateRequest,
    PilotMetricCreateRequest,
    PilotMetricOut,
)
from ..security.audit import log_audit_event
from ..security.auth import (
    assert_facility_access,
    assert_org_access,
    check_version,
    generate_invitation_token,
    get_current_session,
    get_current_user,
    hash_token,
    require_csrf,
)

router = APIRouter(prefix="/orgs", tags=["Organisations & Access Governance"])


def _to_float(val: Optional[Decimal]) -> Optional[float]:
    return float(val) if val is not None else None


def _parse_non_negative_decimal(val: Optional[float], field_name: str) -> Optional[Decimal]:
    """Keep None distinct from explicit zero; reject negative or non-finite values."""
    if val is None:
        return None
    dec = Decimal(str(val))
    if not dec.is_finite() or dec < Decimal("0"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"{field_name} must be a finite non-negative number.",
        )
    return dec


def _validate_expected_evidence(val):
    """Validate optional facility/period expected evidence configuration."""
    if val is None:
        return None
    if isinstance(val, list):
        for item in val:
            if not isinstance(item, (str, dict)):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Provide a category name or evidence requirement for each entry.",
                )
            if isinstance(item, str) and not item.strip():
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Enter a name for each evidence category.",
                )
        return val
    if isinstance(val, dict):
        return val
    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail="Please review the evidence requirements and try again.",
    )


def _require_active_org_id(session_obj: DBSession) -> str:
    if not session_obj.active_org_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active organisation selected.",
        )
    return session_obj.active_org_id


def _ensure_utc(dt):
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _validate_facility_ids_in_org(db: ORMSession, org_id: str, facility_ids: Optional[List[str]]) -> None:
    if not facility_ids:
        return
    rows = list(
        db.scalars(
            select(Facility.id).where(Facility.org_id == org_id, Facility.id.in_(facility_ids))
        ).all()
    )
    if len(set(rows)) != len(set(facility_ids)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="One or more facility IDs do not belong to the active organisation.",
        )


def _org_to_out(org: Organisation, *, redact_commercial: bool = False) -> OrgDetailOut:
    return OrgDetailOut(
        id=org.id,
        name=org.name,
        industry=org.industry,
        state=org.state,
        currency=org.currency,
        electricity_tariff_inr=None if redact_commercial else _to_float(org.electricity_tariff_inr),
        available_budget_inr=None if redact_commercial else _to_float(org.available_budget_inr),
        is_demo_sandbox=org.is_demo_sandbox,
        onboarding_completed=org.onboarding_completed,
        version=org.version,
        created_at=org.created_at,
        updated_at=org.updated_at,
    )


def _period_to_out(p: ReportingPeriod) -> PeriodOut:
    return PeriodOut(
        id=p.id,
        org_id=p.org_id,
        facility_id=p.facility_id,
        label=p.label,
        year=p.year,
        month=p.month,
        start_date=p.start_date,
        end_date=p.end_date,
        production_quantity=_to_float(p.production_quantity),
        production_unit=p.production_unit,
        electricity_tariff_inr=_to_float(p.electricity_tariff_inr),
        revenue_inr=_to_float(p.revenue_inr),
        boundary_note=p.boundary_note,
        product_mix_note=p.product_mix_note,
        expected_evidence_json=p.expected_evidence_json,
        status=p.status,
        version=p.version,
        created_at=p.created_at,
        updated_at=p.updated_at,
    )


# ---------------------------------------------------------------------------
# Organisation settings
# ---------------------------------------------------------------------------


@router.get("/current", response_model=OrgDetailOut)
def get_current_org(
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> OrgDetailOut:
    org_id = _require_active_org_id(session_obj)
    membership = assert_org_access(db, user, org_id)
    org = db.get(Organisation, org_id)
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organisation not found.")
    return _org_to_out(org, redact_commercial=(membership.role == MemberRole.BUYER_REVIEWER.value))


@router.patch("/current", response_model=OrgDetailOut)
def update_current_org(
    payload: OrgUpdateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> OrgDetailOut:
    org_id = _require_active_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    org = db.get(Organisation, org_id)
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organisation not found.")
    check_version(org, payload.version)

    if payload.name is not None:
        org.name = payload.name.strip()
    if payload.industry is not None:
        org.industry = payload.industry.strip()
    if payload.state is not None:
        org.state = payload.state.strip()
    if payload.currency is not None:
        org.currency = payload.currency.strip().upper()
    if payload.electricity_tariff_inr is not None:
        org.electricity_tariff_inr = Decimal(str(payload.electricity_tariff_inr))
    if payload.available_budget_inr is not None:
        org.available_budget_inr = Decimal(str(payload.available_budget_inr))
    if payload.onboarding_completed is not None:
        org.onboarding_completed = payload.onboarding_completed
    org.version += 1

    log_audit_event(
        db,
        action="org.updated",
        entity_type="organisation",
        entity_id=org.id,
        org_id=org.id,
        actor_user_id=user.id,
        summary_safe="Organisation settings updated.",
        metadata={"version": org.version},
    )
    db.commit()
    db.refresh(org)
    return _org_to_out(org)


# ---------------------------------------------------------------------------
# Facilities
# ---------------------------------------------------------------------------


@router.get("/facilities", response_model=List[FacilityOut])
def list_facilities(
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> List[FacilityOut]:
    org_id = _require_active_org_id(session_obj)
    membership = assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER, MemberRole.OPERATOR])
    facilities = list(
        db.scalars(
            select(Facility).where(Facility.org_id == org_id).order_by(Facility.created_at.asc())
        ).all()
    )
    if membership.role == MemberRole.OPERATOR.value:
        allowed = set(membership.facility_scope_json or [])
        facilities = [f for f in facilities if f.id in allowed]
    return [FacilityOut.model_validate(f) for f in facilities]


@router.post("/facilities", response_model=FacilityOut, status_code=status.HTTP_201_CREATED)
def create_facility(
    payload: FacilityCreateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> FacilityOut:
    org_id = _require_active_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])

    dup_name = db.scalar(
        select(Facility).where(Facility.org_id == org_id, Facility.name == payload.name.strip())
    )
    if dup_name is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A facility with this name already exists in the organisation.",
        )
    if payload.code:
        dup_code = db.scalar(
            select(Facility).where(Facility.org_id == org_id, Facility.code == payload.code.strip())
        )
        if dup_code is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A facility with this code already exists in the organisation.",
            )

    facility = Facility(
        org_id=org_id,
        name=payload.name.strip(),
        code=payload.code.strip() if payload.code else None,
        state=payload.state.strip() if payload.state else None,
        industry=payload.industry.strip() if payload.industry else None,
        grid_region=payload.grid_region.strip() if payload.grid_region else None,
        expected_evidence_json=_validate_expected_evidence(payload.expected_evidence_json),
        active=True,
        version=1,
    )
    db.add(facility)
    db.flush()

    log_audit_event(
        db,
        action="facility.created",
        entity_type="facility",
        entity_id=facility.id,
        org_id=org_id,
        facility_id=facility.id,
        actor_user_id=user.id,
        summary_safe="Facility created.",
    )
    db.commit()
    db.refresh(facility)
    return FacilityOut.model_validate(facility)


@router.patch("/facilities/{facility_id}", response_model=FacilityOut)
def update_facility(
    facility_id: str,
    payload: FacilityUpdateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> FacilityOut:
    org_id = _require_active_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    facility = db.scalar(
        select(Facility).where(Facility.id == facility_id, Facility.org_id == org_id)
    )
    if facility is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Facility not found.")
    check_version(facility, payload.version)

    if payload.name is not None:
        facility.name = payload.name.strip()
    if payload.code is not None:
        facility.code = payload.code.strip()
    if payload.state is not None:
        facility.state = payload.state.strip()
    if payload.industry is not None:
        facility.industry = payload.industry.strip()
    if payload.grid_region is not None:
        facility.grid_region = payload.grid_region.strip()
    if "expected_evidence_json" in payload.model_fields_set:
        facility.expected_evidence_json = _validate_expected_evidence(payload.expected_evidence_json)
    if payload.active is not None:
        facility.active = payload.active
    facility.version += 1

    log_audit_event(
        db,
        action="facility.updated",
        entity_type="facility",
        entity_id=facility.id,
        org_id=org_id,
        facility_id=facility.id,
        actor_user_id=user.id,
        summary_safe="Facility updated.",
        metadata={"version": facility.version},
    )
    db.commit()
    db.refresh(facility)
    return FacilityOut.model_validate(facility)


# ---------------------------------------------------------------------------
# Reporting periods
# ---------------------------------------------------------------------------


@router.get("/periods", response_model=List[PeriodOut])
def list_periods(
    facility_id: Optional[str] = Query(default=None),
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> List[PeriodOut]:
    org_id = _require_active_org_id(session_obj)
    membership = assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER, MemberRole.OPERATOR])
    if facility_id:
        assert_facility_access(session_obj, org_id, facility_id, user, db)
        stmt = select(ReportingPeriod).where(
            ReportingPeriod.org_id == org_id,
            ReportingPeriod.facility_id == facility_id,
        )
    else:
        stmt = select(ReportingPeriod).where(ReportingPeriod.org_id == org_id)
        if membership.role == MemberRole.OPERATOR.value:
            allowed = list(membership.facility_scope_json or [])
            if not allowed:
                return []
            stmt = stmt.where(ReportingPeriod.facility_id.in_(allowed))
    periods = list(db.scalars(stmt.order_by(ReportingPeriod.start_date.desc())).all())
    return [_period_to_out(p) for p in periods]


@router.post("/periods", response_model=PeriodOut, status_code=status.HTTP_201_CREATED)
def create_period(
    payload: PeriodCreateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> PeriodOut:
    org_id = _require_active_org_id(session_obj)
    assert_facility_access(session_obj, org_id, payload.facility_id, user, db)
    if payload.start_date > payload.end_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Period start_date must be on or before end_date.",
        )
    dup = db.scalar(
        select(ReportingPeriod).where(
            ReportingPeriod.org_id == org_id,
            ReportingPeriod.facility_id == payload.facility_id,
            ReportingPeriod.label == payload.label.strip(),
        )
    )
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A reporting period with this label already exists for the facility.",
        )

    period = ReportingPeriod(
        org_id=org_id,
        facility_id=payload.facility_id,
        label=payload.label.strip(),
        year=payload.year if payload.year is not None else payload.start_date.year,
        month=payload.month if payload.month is not None else payload.start_date.month,
        start_date=payload.start_date,
        end_date=payload.end_date,
        production_quantity=(
            Decimal(str(payload.production_quantity))
            if payload.production_quantity is not None
            else None
        ),
        production_unit=payload.production_unit.strip() if payload.production_unit else None,
        electricity_tariff_inr=(
            _parse_non_negative_decimal(payload.electricity_tariff_inr, "electricity_tariff_inr")
            if payload.electricity_tariff_inr is not None
            else None
        ),
        revenue_inr=_parse_non_negative_decimal(payload.revenue_inr, "revenue_inr"),
        boundary_note=payload.boundary_note.strip() if payload.boundary_note else None,
        product_mix_note=payload.product_mix_note.strip() if payload.product_mix_note else None,
        expected_evidence_json=_validate_expected_evidence(payload.expected_evidence_json),
        status="open",
        version=1,
    )
    db.add(period)
    db.flush()

    log_audit_event(
        db,
        action="period.created",
        entity_type="reporting_period",
        entity_id=period.id,
        org_id=org_id,
        facility_id=payload.facility_id,
        actor_user_id=user.id,
        summary_safe="Reporting period created.",
    )
    db.commit()
    db.refresh(period)
    return _period_to_out(period)


@router.patch("/periods/{period_id}", response_model=PeriodOut)
def update_period(
    period_id: str,
    payload: PeriodUpdateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> PeriodOut:
    org_id = _require_active_org_id(session_obj)
    period = db.scalar(
        select(ReportingPeriod).where(ReportingPeriod.id == period_id, ReportingPeriod.org_id == org_id)
    )
    if period is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reporting period not found.")
    membership = assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER, MemberRole.OPERATOR])
    assert_facility_access(session_obj, org_id, period.facility_id, user, db)
    check_version(period, payload.version)

    if payload.status in ("approved", "locked") and membership.role != MemberRole.OWNER.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only an organisation owner may approve or lock a reporting period.",
        )

    new_start = payload.start_date if payload.start_date is not None else period.start_date
    new_end = payload.end_date if payload.end_date is not None else period.end_date
    if new_start > new_end:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Period start_date must be on or before end_date.",
        )

    if payload.label is not None:
        period.label = payload.label.strip()
    if payload.year is not None:
        period.year = payload.year
    if payload.month is not None:
        period.month = payload.month
    period.start_date = new_start
    period.end_date = new_end
    if "production_quantity" in payload.model_fields_set:
        period.production_quantity = _parse_non_negative_decimal(
            payload.production_quantity, "production_quantity"
        )
    if "production_unit" in payload.model_fields_set:
        period.production_unit = payload.production_unit.strip() if payload.production_unit else None
    if "electricity_tariff_inr" in payload.model_fields_set:
        period.electricity_tariff_inr = _parse_non_negative_decimal(
            payload.electricity_tariff_inr, "electricity_tariff_inr"
        )
    if "revenue_inr" in payload.model_fields_set:
        period.revenue_inr = _parse_non_negative_decimal(payload.revenue_inr, "revenue_inr")
    if "boundary_note" in payload.model_fields_set:
        period.boundary_note = payload.boundary_note.strip() if payload.boundary_note else None
    if "product_mix_note" in payload.model_fields_set:
        period.product_mix_note = payload.product_mix_note.strip() if payload.product_mix_note else None
    if "expected_evidence_json" in payload.model_fields_set:
        period.expected_evidence_json = _validate_expected_evidence(payload.expected_evidence_json)
    if payload.status is not None:
        period.status = payload.status
    period.version += 1

    log_audit_event(
        db,
        action="period.updated",
        entity_type="reporting_period",
        entity_id=period.id,
        org_id=org_id,
        facility_id=period.facility_id,
        actor_user_id=user.id,
        summary_safe="Reporting period updated.",
        metadata={"status": period.status, "version": period.version},
    )
    db.commit()
    db.refresh(period)
    return _period_to_out(period)


# ---------------------------------------------------------------------------
# Members (owner only)
# ---------------------------------------------------------------------------


@router.get("/members", response_model=List[MemberOut])
def list_members(
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> List[MemberOut]:
    org_id = _require_active_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    memberships = list(
        db.scalars(
            select(Membership).where(Membership.org_id == org_id).order_by(Membership.created_at.asc())
        ).all()
    )
    out: List[MemberOut] = []
    for m in memberships:
        member_user = db.get(User, m.user_id)
        if member_user is None:
            continue
        out.append(
            MemberOut(
                id=m.id,
                org_id=m.org_id,
                user_id=m.user_id,
                email=member_user.email,
                full_name=member_user.full_name,
                role=m.role,
                facility_scope=m.facility_scope_json,
                status=m.status,
                created_at=m.created_at,
            )
        )
    return out


@router.patch("/members/{member_id}", response_model=MemberOut)
def update_member(
    member_id: str,
    payload: MemberUpdateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> MemberOut:
    org_id = _require_active_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    member = db.scalar(
        select(Membership).where(Membership.id == member_id, Membership.org_id == org_id)
    )
    if member is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found.")

    if member.user_id == user.id and (
        (payload.role is not None and payload.role != MemberRole.OWNER.value)
        or (payload.status is not None and payload.status != MembershipStatus.ACTIVE.value)
    ):
        active_owners = list(
            db.scalars(
                select(Membership.id).where(
                    Membership.org_id == org_id,
                    Membership.role == MemberRole.OWNER.value,
                    Membership.status == MembershipStatus.ACTIVE.value,
                )
            ).all()
        )
        if len(active_owners) <= 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot remove or demote the last active owner.",
            )

    if payload.facility_scope is not None:
        _validate_facility_ids_in_org(db, org_id, payload.facility_scope)
        member.facility_scope_json = payload.facility_scope
    if payload.role is not None:
        member.role = payload.role
    if payload.status is not None:
        member.status = payload.status

    log_audit_event(
        db,
        action="member.updated",
        entity_type="membership",
        entity_id=member.id,
        org_id=org_id,
        actor_user_id=user.id,
        summary_safe="Organisation member permissions updated.",
        metadata={"role": member.role, "status": member.status},
    )
    db.commit()
    db.refresh(member)
    member_user = db.get(User, member.user_id)
    return MemberOut(
        id=member.id,
        org_id=member.org_id,
        user_id=member.user_id,
        email=member_user.email if member_user else "",
        full_name=member_user.full_name if member_user else "",
        role=member.role,
        facility_scope=member.facility_scope_json,
        status=member.status,
        created_at=member.created_at,
    )


# ---------------------------------------------------------------------------
# Invitations (single-use expiring manual copy link — NO email/SMTP!)
# ---------------------------------------------------------------------------


@router.get("/invitations", response_model=List[InvitationOut])
def list_invitations(
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> List[InvitationOut]:
    org_id = _require_active_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    invitations = list(
        db.scalars(
            select(Invitation).where(Invitation.org_id == org_id).order_by(Invitation.created_at.desc())
        ).all()
    )
    return [
        InvitationOut(
            id=inv.id,
            org_id=inv.org_id,
            email_hint=inv.email_hint,
            role=inv.role,
            facility_ids=inv.facility_ids_json,
            buyer_relationship_id=inv.buyer_relationship_id,
            expires_at=inv.expires_at,
            accepted_at=inv.accepted_at,
            revoked_at=inv.revoked_at,
            created_at=inv.created_at,
        )
        for inv in invitations
    ]


@router.post("/invitations", response_model=InvitationOut, status_code=status.HTTP_201_CREATED)
def create_invitation(
    payload: InvitationCreateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> InvitationOut:
    org_id = _require_active_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    fac_ids = payload.facility_ids if payload.facility_ids is not None else payload.facility_scope
    _validate_facility_ids_in_org(db, org_id, fac_ids)

    if payload.buyer_relationship_id:
        rel = db.scalar(
            select(BuyerRelationship).where(
                BuyerRelationship.id == payload.buyer_relationship_id,
                BuyerRelationship.supplier_org_id == org_id,
            )
        )
        if rel is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Buyer relationship not found in this organisation.",
            )
        if rel.status == BuyerRelationshipStatus.REVOKED.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot create an invitation for a revoked or rejected buyer relationship.",
            )

    raw_token, token_hash = generate_invitation_token()
    expires_hours = payload.expires_in_hours if payload.expires_in_hours is not None else payload.expires_hours
    expires_at = utc_now() + timedelta(hours=expires_hours)
    inv = Invitation(
        org_id=org_id,
        email_hint=payload.email_hint or payload.email,
        role=payload.role,
        facility_ids_json=fac_ids,
        buyer_relationship_id=payload.buyer_relationship_id,
        token_hash=token_hash,
        expires_at=expires_at,
        created_by_user_id=user.id,
    )
    db.add(inv)
    db.flush()

    log_audit_event(
        db,
        action="invitation.created",
        entity_type="invitation",
        entity_id=inv.id,
        org_id=org_id,
        actor_user_id=user.id,
        summary_safe="Single-use invitation created for manual sharing.",
        metadata={"role": inv.role},
    )
    db.commit()
    db.refresh(inv)
    return InvitationOut(
        id=inv.id,
        org_id=inv.org_id,
        email_hint=inv.email_hint,
        role=inv.role,
        facility_ids=inv.facility_ids_json,
        buyer_relationship_id=inv.buyer_relationship_id,
        expires_at=inv.expires_at,
        accepted_at=inv.accepted_at,
        revoked_at=inv.revoked_at,
        created_at=inv.created_at,
        token_once=raw_token,
        notice="Copy and share this single-use token manually. It will not be shown again; no email is sent.",
    )


@router.delete("/invitations/{invitation_id}")
def revoke_invitation(
    invitation_id: str,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> dict:
    org_id = _require_active_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    inv = db.scalar(
        select(Invitation).where(Invitation.id == invitation_id, Invitation.org_id == org_id)
    )
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found.")
    inv.revoked_at = utc_now()
    log_audit_event(
        db,
        action="invitation.revoked",
        entity_type="invitation",
        entity_id=inv.id,
        org_id=org_id,
        actor_user_id=user.id,
        summary_safe="Invitation revoked.",
    )
    db.commit()
    return {"status": "revoked", "id": inv.id}


@router.post("/invitations/accept")
def accept_invitation(
    payload: InvitationAcceptRequest,
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> dict:
    """Accept a single-use expiring invitation token as the authenticated intended account."""
    token_hash = hash_token(payload.token.strip())
    inv = db.scalar(select(Invitation).where(Invitation.token_hash == token_hash))
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invalid invitation token.")
    if inv.revoked_at is not None:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Invitation has been revoked.")
    if inv.accepted_at is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Invitation has already been used.")
    if _ensure_utc(inv.expires_at) <= utc_now():
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Invitation has expired.")
    if inv.email_hint and user.email.strip().lower() != inv.email_hint.strip().lower():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This invitation is restricted to a different account email.",
        )

    if inv.buyer_relationship_id:
        rel = db.get(BuyerRelationship, inv.buyer_relationship_id)
        if rel is None or rel.status == BuyerRelationshipStatus.REVOKED.value:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="The buyer relationship linked to this invitation has been revoked or removed.",
            )
        if rel.supplier_org_id != inv.org_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Buyer relationship does not belong to the inviting organisation.",
            )

    existing = db.scalar(
        select(Membership).where(Membership.org_id == inv.org_id, Membership.user_id == user.id)
    )
    if existing is not None:
        if existing.status == MembershipStatus.ACTIVE.value and existing.role == MemberRole.OWNER.value:
            # Never downgrade an active owner via invitation acceptance.
            inv.accepted_at = utc_now()
            inv.accepted_by_user_id = user.id
            db.commit()
            return {
                "status": "accepted",
                "org_id": inv.org_id,
                "role": existing.role,
                "buyer_relationship_id": inv.buyer_relationship_id,
            }
        existing.role = inv.role
        existing.facility_scope_json = inv.facility_ids_json
        existing.status = MembershipStatus.ACTIVE.value
        existing.invited_by_user_id = inv.created_by_user_id
    else:
        db.add(
            Membership(
                org_id=inv.org_id,
                user_id=user.id,
                role=inv.role,
                facility_scope_json=inv.facility_ids_json,
                status=MembershipStatus.ACTIVE.value,
                invited_by_user_id=inv.created_by_user_id,
            )
        )

    inv.accepted_at = utc_now()
    inv.accepted_by_user_id = user.id
    log_audit_event(
        db,
        action="invitation.accepted",
        entity_type="invitation",
        entity_id=inv.id,
        org_id=inv.org_id,
        actor_user_id=user.id,
        summary_safe="Invitation accepted.",
        metadata={"role": inv.role},
    )
    db.commit()
    return {
        "status": "accepted",
        "org_id": inv.org_id,
        "role": inv.role,
        "buyer_relationship_id": inv.buyer_relationship_id,
    }


# ---------------------------------------------------------------------------
# Buyer relationships (owner only)
# ---------------------------------------------------------------------------


@router.get("/buyer-relationships", response_model=List[BuyerRelationshipOut])
def list_buyer_relationships(
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> List[BuyerRelationshipOut]:
    org_id = _require_active_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    rows = list(
        db.scalars(
            select(BuyerRelationship)
            .where(BuyerRelationship.supplier_org_id == org_id)
            .order_by(BuyerRelationship.created_at.desc())
        ).all()
    )
    return [BuyerRelationshipOut.model_validate(r) for r in rows]


@router.post("/buyer-relationships", response_model=BuyerRelationshipOut, status_code=status.HTTP_201_CREATED)
def create_buyer_relationship(
    payload: BuyerRelationshipCreateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> BuyerRelationshipOut:
    org_id = _require_active_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    if payload.buyer_org_id:
        buyer_org = db.get(Organisation, payload.buyer_org_id)
        if buyer_org is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buyer organisation not found.")
    label = (payload.buyer_label or payload.buyer_name or "").strip()
    if not label:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="buyer_label is required.")
    note = payload.contact_note
    if not note and payload.buyer_email:
        note = str(payload.buyer_email)
    rel = BuyerRelationship(
        supplier_org_id=org_id,
        buyer_org_id=payload.buyer_org_id,
        buyer_label=label,
        contact_note=note,
        status=BuyerRelationshipStatus.PENDING.value,
    )
    db.add(rel)
    db.flush()
    log_audit_event(
        db,
        action="buyer_relationship.created",
        entity_type="buyer_relationship",
        entity_id=rel.id,
        org_id=org_id,
        actor_user_id=user.id,
        summary_safe="Buyer relationship request recorded.",
    )
    db.commit()
    db.refresh(rel)
    return BuyerRelationshipOut.model_validate(rel)


@router.patch("/buyer-relationships/{rel_id}", response_model=BuyerRelationshipOut)
def update_buyer_relationship(
    rel_id: str,
    payload: BuyerRelationshipUpdateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> BuyerRelationshipOut:
    org_id = _require_active_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    rel = db.scalar(
        select(BuyerRelationship).where(
            BuyerRelationship.id == rel_id,
            BuyerRelationship.supplier_org_id == org_id,
        )
    )
    if rel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buyer relationship not found.")
    requested_status = payload.status
    # Preserve existing DB CHECK constraint (pending, approved, revoked) without destructive migration.
    persisted_status = (
        BuyerRelationshipStatus.REVOKED.value
        if requested_status == "rejected"
        else requested_status
    )
    rel.status = persisted_status
    if payload.contact_note is not None:
        rel.contact_note = payload.contact_note
    if persisted_status == BuyerRelationshipStatus.APPROVED.value:
        rel.approved_by_user_id = user.id
        rel.approved_at = utc_now()
    log_audit_event(
        db,
        action=f"buyer_relationship.{requested_status}",
        entity_type="buyer_relationship",
        entity_id=rel.id,
        org_id=org_id,
        actor_user_id=user.id,
        summary_safe=(
            "Buyer relationship rejected (persisted status: revoked)."
            if requested_status == "rejected"
            else f"Buyer relationship marked {persisted_status}."
        ),
        metadata=(
            {"requested_status": "rejected", "persisted_status": "revoked"}
            if requested_status == "rejected"
            else None
        ),
    )
    db.commit()
    db.refresh(rel)
    return BuyerRelationshipOut.model_validate(rel)


# ---------------------------------------------------------------------------
# Audit events & pilot metrics
# ---------------------------------------------------------------------------


@router.get("/audit-events", response_model=List[AuditEventOut])
def list_audit_events(
    limit: int = Query(default=100, ge=1, le=500),
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> List[AuditEventOut]:
    org_id = _require_active_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    events = list(
        db.scalars(
            select(AuditEvent)
            .where(AuditEvent.org_id == org_id)
            .order_by(AuditEvent.created_at.desc())
            .limit(limit)
        ).all()
    )
    return [
        AuditEventOut(
            id=e.id,
            org_id=e.org_id,
            facility_id=e.facility_id,
            actor_user_id=e.actor_user_id,
            action=e.action,
            entity_type=e.entity_type,
            entity_id=e.entity_id,
            summary_safe=e.summary_safe,
            metadata_safe=e.metadata_safe_json,
            created_at=e.created_at,
        )
        for e in events
    ]


@router.get("/pilot-metrics", response_model=List[PilotMetricOut])
def list_pilot_metrics(
    facility_id: Optional[str] = Query(default=None),
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> List[PilotMetricOut]:
    org_id = _require_active_org_id(session_obj)
    membership = assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER, MemberRole.OPERATOR])
    stmt = select(PilotMetric).where(PilotMetric.org_id == org_id)
    if facility_id:
        assert_facility_access(session_obj, org_id, facility_id, user, db)
        stmt = stmt.where(PilotMetric.facility_id == facility_id)
    elif membership.role == MemberRole.OPERATOR.value:
        allowed = list(membership.facility_scope_json or [])
        if not allowed:
            return []
        stmt = stmt.where(PilotMetric.facility_id.in_(allowed))
    rows = list(db.scalars(stmt.order_by(PilotMetric.created_at.desc())).all())
    return [
        PilotMetricOut(
            id=r.id,
            org_id=r.org_id,
            facility_id=r.facility_id,
            period_id=r.period_id,
            preparation_minutes=_to_float(r.preparation_minutes),
            unresolved_differences_count=r.unresolved_differences_count,
            buyer_followup_questions_count=r.buyer_followup_questions_count,
            notes=r.notes,
            recorded_by_user_id=r.recorded_by_user_id,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.post("/pilot-metrics", response_model=PilotMetricOut, status_code=status.HTTP_201_CREATED)
def record_pilot_metric(
    payload: PilotMetricCreateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> PilotMetricOut:
    org_id = _require_active_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER, MemberRole.OPERATOR])
    if payload.facility_id:
        assert_facility_access(session_obj, org_id, payload.facility_id, user, db)
    if payload.period_id:
        period = db.scalar(
            select(ReportingPeriod).where(
                ReportingPeriod.id == payload.period_id,
                ReportingPeriod.org_id == org_id,
            )
        )
        if period is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reporting period not found.")
        assert_facility_access(session_obj, org_id, period.facility_id, user, db)

    row = PilotMetric(
        org_id=org_id,
        facility_id=payload.facility_id,
        period_id=payload.period_id,
        preparation_minutes=(
            Decimal(str(payload.preparation_minutes))
            if payload.preparation_minutes is not None
            else None
        ),
        unresolved_differences_count=payload.unresolved_differences_count,
        buyer_followup_questions_count=payload.buyer_followup_questions_count,
        notes=payload.notes,
        recorded_by_user_id=user.id,
    )
    db.add(row)
    db.flush()
    log_audit_event(
        db,
        action="pilot_metric.recorded",
        entity_type="pilot_metric",
        entity_id=row.id,
        org_id=org_id,
        facility_id=payload.facility_id,
        actor_user_id=user.id,
        summary_safe="Pilot baseline/follow-up metric recorded.",
    )
    db.commit()
    db.refresh(row)
    return PilotMetricOut(
        id=row.id,
        org_id=row.org_id,
        facility_id=row.facility_id,
        period_id=row.period_id,
        preparation_minutes=_to_float(row.preparation_minutes),
        unresolved_differences_count=row.unresolved_differences_count,
        buyer_followup_questions_count=row.buyer_followup_questions_count,
        notes=row.notes,
        recorded_by_user_id=row.recorded_by_user_id,
        created_at=row.created_at,
    )
