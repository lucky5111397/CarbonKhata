"""Report lifecycle, strict server-side buyer allowlist, grants, exports, rollup, and clarifications."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session as ORMSession

from ..db.base import utc_now
from ..db.models import (
    AccessGrant,
    ActivityRecord,
    BuyerRelationship,
    BuyerRelationshipStatus,
    CalculationSnapshot,
    CarbonPassport,
    ClarificationMessage,
    ClarificationStatus,
    ClarificationThread,
    DuplicateStatus,
    Facility,
    Invitation,
    MemberRole,
    Membership,
    MembershipStatus,
    Organisation,
    PassportStatus,
    Report,
    ReportRevision,
    ReportStatus,
    ReportingPeriod,
    ReviewStatus,
    Session as DBSession,
    User,
)
from ..db.session import get_db
from ..models.schemas import (
    AccessGrantCreateRequest,
    ClarificationCreateRequest,
    ClarificationMessageCreateRequest,
    PassportConsentedExtraField,
    ReportCreateRequest,
    ReportTransitionRequest,
)
from ..security.audit import log_audit_event
from ..security.auth import (
    assert_facility_access,
    assert_org_access,
    check_version,
    get_active_membership,
    get_current_session,
    get_current_user,
    require_csrf,
)
from ..services.passport_service import (
    PASSPORT_DISCLAIMER,
    REVOCATION_NOTICE,
    PassportError,
    build_verification_response,
    effective_passport_status,
    get_buyer_grant_for_passport,
    issue_passport,
    list_passports_for_report,
    record_passport_access,
    revoke_passport,
    sync_passports_for_report,
)
from ..services.report_service import (
    ReportTransitionError,
    build_buyer_report_payload,
    build_multi_facility_buyer_rollup,
    filter_buyer_allowlist,
    format_report_csv,
    format_report_json,
    validate_report_transition,
)

router = APIRouter(prefix="/reports", tags=["Buyer Reports, Sharing & Clarifications"])

_NO_STORE_HEADERS: Dict[str, str] = {
    "Cache-Control": "no-store, private",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


class PassportIssueRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expires_at: Optional[datetime] = None
    consented_extra_fields: List[PassportConsentedExtraField] = Field(default_factory=list)
    extra_field_values: Optional[Dict[str, Any]] = None


class PassportRevokeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Optional[str] = Field(default=None, max_length=500)


def _is_valid_buyer_revision(rev: Optional[ReportRevision]) -> bool:
    if rev is None or rev.invalidated_reason:
        return False
    return (
        rev.status_at_snapshot in (ReportStatus.APPROVED.value, ReportStatus.SHARED.value)
        or rev.approval_date is not None
    )


def _ensure_utc(dt):
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _require_org_id(session_obj: DBSession) -> str:
    if not session_obj.active_org_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active organisation selected.",
        )
    return session_obj.active_org_id


def _get_active_buyer_relationship_ids(
    db: ORMSession,
    user: User,
    active_org_id: Optional[str],
) -> set[str]:
    """Return approved, non-revoked BuyerRelationship IDs accessible to this buyer."""
    user_org_ids = set(
        db.scalars(
            select(Membership.org_id).where(
                Membership.user_id == user.id,
                Membership.status == MembershipStatus.ACTIVE.value,
            )
        ).all()
    )
    if active_org_id:
        user_org_ids.add(active_org_id)

    rel_ids: set[str] = set()
    # 1. Relationships linked to buyer's own organisation(s).
    if user_org_ids:
        org_rels = list(
            db.scalars(
                select(BuyerRelationship.id).where(
                    BuyerRelationship.buyer_org_id.in_(user_org_ids),
                    BuyerRelationship.status == BuyerRelationshipStatus.APPROVED.value,
                )
            ).all()
        )
        rel_ids.update(org_rels)

    # 2. Relationships linked via single-use invitation accepted by this buyer user.
    accepted_invs = list(
        db.scalars(
            select(Invitation).where(
                Invitation.accepted_by_user_id == user.id,
                Invitation.buyer_relationship_id.is_not(None),
            )
        ).all()
    )
    accepted_rel_ids = []
    for inv in accepted_invs:
        mem = db.scalar(
            select(Membership).where(
                Membership.org_id == inv.org_id,
                Membership.user_id == user.id,
            )
        )
        # If supplier revoked or suspended the buyer's membership, block relationship access.
        if mem is not None and mem.status != MembershipStatus.ACTIVE.value:
            continue
        if inv.buyer_relationship_id:
            accepted_rel_ids.append(inv.buyer_relationship_id)
    if accepted_rel_ids:
        approved_accepted = list(
            db.scalars(
                select(BuyerRelationship.id).where(
                    BuyerRelationship.id.in_(accepted_rel_ids),
                    BuyerRelationship.status == BuyerRelationshipStatus.APPROVED.value,
                )
            ).all()
        )
        rel_ids.update(approved_accepted)
    return rel_ids


def _get_active_buyer_grants(
    db: ORMSession,
    user: User,
    active_org_id: Optional[str],
    *,
    report_id: Optional[str] = None,
) -> List[AccessGrant]:
    now = utc_now()
    approved_rel_ids = _get_active_buyer_relationship_ids(db, user, active_org_id)
    conds = [AccessGrant.buyer_user_id == user.id]
    if active_org_id:
        conds.append(AccessGrant.buyer_org_id == active_org_id)
    if approved_rel_ids:
        conds.append(AccessGrant.buyer_relationship_id.in_(approved_rel_ids))

    stmt = select(AccessGrant).where(AccessGrant.revoked_at.is_(None), or_(*conds))
    if report_id:
        stmt = stmt.where(AccessGrant.report_id == report_id)
    grants = list(db.scalars(stmt).all())

    active: List[AccessGrant] = []
    for g in grants:
        if g.expires_at is not None and _ensure_utc(g.expires_at) <= now:
            continue
        # If grant references a buyer relationship, revoke access immediately if relationship is no longer approved.
        if g.buyer_relationship_id:
            rel = db.get(BuyerRelationship, g.buyer_relationship_id)
            if rel is None or rel.status != BuyerRelationshipStatus.APPROVED.value:
                continue
        active.append(g)
    return active


def _load_consented_buyer_entries(
    db: ORMSession,
    user: User,
    active_org_id: Optional[str],
    *,
    period_filter: Optional[str] = None,
    facility_filter: Optional[str] = None,
) -> List[Dict[str, Any]]:
    grants = _get_active_buyer_grants(db, user, active_org_id)
    # Deduplicate by report_id keeping highest granted revision
    best_by_report: Dict[str, AccessGrant] = {}
    for g in grants:
        prev = best_by_report.get(g.report_id)
        if prev is None or g.report_revision > prev.report_revision:
            best_by_report[g.report_id] = g

    items: List[Dict[str, Any]] = []
    for rep_id, grant in best_by_report.items():
        report = db.get(Report, rep_id)
        if report is None or report.status != ReportStatus.SHARED.value:
            continue
        rev = db.scalar(
            select(ReportRevision).where(
                ReportRevision.report_id == report.id,
                ReportRevision.revision == grant.report_revision,
            )
        )
        if not _is_valid_buyer_revision(rev):
            continue
        assert rev is not None
        safe_payload = filter_buyer_allowlist(rev.allowlisted_payload_json or {})
        if period_filter and period_filter.strip().lower() not in str(safe_payload.get("period_label") or "").lower():
            continue
        if facility_filter and facility_filter.strip().lower() not in str(safe_payload.get("facility_label") or "").lower():
            continue
        items.append(
            {
                "report_id": report.id,
                "report_revision": grant.report_revision,
                "status": "shared",
                "granted_at": grant.granted_at.isoformat() if grant.granted_at else None,
                "expires_at": grant.expires_at.isoformat() if grant.expires_at else None,
                "payload": safe_payload,
            }
        )
    return items


def _report_internal_dict(report: Report, latest_rev: Optional[ReportRevision]) -> Dict[str, Any]:
    return {
        "id": report.id,
        "org_id": report.org_id,
        "facility_id": report.facility_id,
        "period_id": report.period_id,
        "title": report.title,
        "report_type": report.report_type,
        "status": report.status,
        "current_revision": report.current_revision,
        "calculation_snapshot_id": report.calculation_snapshot_id,
        "boundary_note": report.boundary_note,
        "superseded_by_report_id": report.superseded_by_report_id,
        "approved_by_user_id": report.approved_by_user_id,
        "approved_at": report.approved_at.isoformat() if report.approved_at else None,
        "shared_at": report.shared_at.isoformat() if report.shared_at else None,
        "withdrawn_at": report.withdrawn_at.isoformat() if report.withdrawn_at else None,
        "version": report.version,
        "created_at": report.created_at.isoformat() if report.created_at else None,
        "buyer_preview": (
            filter_buyer_allowlist(latest_rev.allowlisted_payload_json or {})
            if latest_rev is not None
            else None
        ),
        "internal_payload": latest_rev.internal_payload_json if latest_rev is not None else None,
        "invalidated_reason": latest_rev.invalidated_reason if latest_rev is not None else None,
    }


def _snapshot_to_calc_dict(snap: CalculationSnapshot) -> Dict[str, Any]:
    return {
        "scope1_tco2e": float(snap.scope1_tco2e),
        "scope2_tco2e": float(snap.scope2_tco2e),
        "scope3_tco2e": float(snap.scope3_tco2e),
        "total_tco2e": float(snap.total_tco2e),
        "intensity_per_unit": float(snap.intensity_per_unit) if snap.intensity_per_unit is not None else None,
        "production_unit": snap.production_unit,
        "is_partial": bool(snap.is_partial),
        "inclusions": snap.inclusions_json or [],
        "exclusions": snap.exclusions_json or [],
        "exclusion_count": len(snap.exclusions_json or []),
        "factor_versions_used": snap.factor_versions_used_json or [],
    }


# ---------------------------------------------------------------------------
# Buyer Portal Feed & Rollup (placed BEFORE /{report_id} path param!)
# ---------------------------------------------------------------------------


@router.get("/buyer/feed")
def get_buyer_feed(
    period: Optional[str] = Query(default=None),
    facility: Optional[str] = Query(default=None),
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    """Return ONLY consented, non-revoked, shared approved buyer report allowlisted payloads."""
    return _load_consented_buyer_entries(
        db,
        user,
        session_obj.active_org_id,
        period_filter=period,
        facility_filter=facility,
    )


@router.get("/buyer/rollup")
def get_buyer_rollup(
    period: Optional[str] = Query(default=None),
    period_label: Optional[str] = Query(default=None),
    facility: Optional[str] = Query(default=None),
    expected_facilities: Optional[str] = Query(default=None),
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    effective_period = period if period is not None else period_label
    entries = _load_consented_buyer_entries(
        db,
        user,
        session_obj.active_org_id,
        period_filter=effective_period,
        facility_filter=facility,
    )
    shared_payloads = [e["payload"] for e in entries]
    expected_list = (
        [f.strip() for f in expected_facilities.split(",") if f.strip()]
        if expected_facilities
        else None
    )
    return build_multi_facility_buyer_rollup(shared_payloads, expected_facility_labels=expected_list)


# ---------------------------------------------------------------------------
# Carbon Passport Verification & Revocation (placed BEFORE /{report_id}!)
# ---------------------------------------------------------------------------


@router.get("/passport/verify/{reference_code}")
def verify_carbon_passport(
    reference_code: str,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> JSONResponse:
    """Authenticated Carbon Passport verification with per-request auth & status checks.

    Stores ONLY the SHA-256 hash of ``reference_code`` inside ``PassportAccessLog``.
    """
    code = (reference_code or "").strip()
    if not code:
        record_passport_access(
            db,
            reference_code="",
            passport_id=None,
            accessor_user_id=user.id,
            accessor_org_id=session_obj.active_org_id,
            outcome="not_found",
        )
        db.commit()
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"detail": "Carbon Passport not found.", "state": "not_found"},
            headers=_NO_STORE_HEADERS,
        )

    passport = db.scalar(select(CarbonPassport).where(CarbonPassport.reference_code == code))
    if passport is None:
        record_passport_access(
            db,
            reference_code=code,
            passport_id=None,
            accessor_user_id=user.id,
            accessor_org_id=session_obj.active_org_id,
            outcome="not_found",
        )
        db.commit()
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"detail": "Carbon Passport not found.", "state": "not_found"},
            headers=_NO_STORE_HEADERS,
        )

    # Check supplier membership (OWNER / OPERATOR with facility scope) first.
    verification_role: Optional[str] = None
    supplier_mem = get_active_membership(db, user.id, passport.supplier_org_id)
    if supplier_mem is not None and supplier_mem.role in (
        MemberRole.OWNER.value,
        MemberRole.OPERATOR.value,
    ):
        try:
            assert_facility_access(session_obj, passport.supplier_org_id, passport.facility_id, user, db)
            verification_role = "supplier"
        except HTTPException:
            verification_role = None

    report = db.get(Report, passport.report_id)
    if verification_role is None:
        # Buyer must have an active approved BuyerRelationship + explicit AccessGrant
        # matching the exact report_revision of this passport.
        approved_rel_ids = _get_active_buyer_relationship_ids(db, user, session_obj.active_org_id)
        active_grants = _get_active_buyer_grants(
            db, user, session_obj.active_org_id, report_id=passport.report_id
        )
        matched_grant = get_buyer_grant_for_passport(
            db,
            passport=passport,
            active_grants=active_grants,
            approved_rel_ids=approved_rel_ids,
            supplier_org_id=passport.supplier_org_id,
        )
        if matched_grant is None:
            record_passport_access(
                db,
                reference_code=code,
                passport_id=passport.id,
                accessor_user_id=user.id,
                accessor_org_id=session_obj.active_org_id,
                outcome="unauthorized",
            )
            db.commit()
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={
                    "detail": "You are not authorised to view this Carbon Passport.",
                    "state": "unauthorized",
                    "disclaimer": PASSPORT_DISCLAIMER,
                },
                headers=_NO_STORE_HEADERS,
            )
        # Approved-only (not yet shared) reports cannot be verified by buyers.
        if report is not None and report.status == ReportStatus.APPROVED.value:
            record_passport_access(
                db,
                reference_code=code,
                passport_id=passport.id,
                accessor_user_id=user.id,
                accessor_org_id=session_obj.active_org_id,
                outcome="unauthorized",
            )
            db.commit()
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={
                    "detail": "You are not authorised to view this Carbon Passport.",
                    "state": "unauthorized",
                    "disclaimer": PASSPORT_DISCLAIMER,
                },
                headers=_NO_STORE_HEADERS,
            )
        verification_role = "buyer"

    rev = db.scalar(
        select(ReportRevision).where(
            ReportRevision.report_id == passport.report_id,
            ReportRevision.revision == passport.report_revision,
        )
    )
    eff_status = effective_passport_status(passport, report, rev)
    if eff_status != passport.status and passport.status == PassportStatus.ACTIVE.value:
        passport.status = eff_status
        passport.version += 1

    record_passport_access(
        db,
        reference_code=code,
        passport_id=passport.id,
        accessor_user_id=user.id,
        accessor_org_id=session_obj.active_org_id,
        outcome=eff_status,
    )
    db.commit()

    body = build_verification_response(
        passport=passport,
        effective_status=eff_status,
        verification_role=verification_role,
    )
    return JSONResponse(status_code=status.HTTP_200_OK, content=body, headers=_NO_STORE_HEADERS)


@router.post("/passport/{passport_id}/revoke")
def revoke_carbon_passport_route(
    passport_id: str,
    payload: Optional[PassportRevokeRequest] = None,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> JSONResponse:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    passport = db.scalar(
        select(CarbonPassport).where(
            CarbonPassport.id == passport_id,
            CarbonPassport.supplier_org_id == org_id,
        )
    )
    if passport is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Carbon Passport not found.")
    result = revoke_passport(
        db,
        passport=passport,
        actor_user_id=user.id,
        reason=payload.reason if payload else None,
    )
    return JSONResponse(status_code=status.HTTP_200_OK, content=result, headers=_NO_STORE_HEADERS)


# ---------------------------------------------------------------------------
# Clarification Replies (direct thread endpoint)
# ---------------------------------------------------------------------------


@router.post("/clarifications/{thread_id}/messages", status_code=status.HTTP_201_CREATED)
def post_clarification_message(
    thread_id: str,
    payload: ClarificationMessageCreateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    thread = db.get(ClarificationThread, thread_id)
    if thread is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clarification thread not found.")

    active_org_id = session_obj.active_org_id
    sender_role: Optional[str] = None

    # Supplier owner/operator check
    supplier_membership = get_active_membership(db, user.id, thread.supplier_org_id)
    if supplier_membership is not None and supplier_membership.role in (
        MemberRole.OWNER.value,
        MemberRole.OPERATOR.value,
    ):
        report = db.get(Report, thread.report_id)
        if report is not None:
            assert_facility_access(session_obj, thread.supplier_org_id, report.facility_id, user, db)
        sender_role = supplier_membership.role
    else:
        # Buyer grant check — also block replies if report is withdrawn/invalidated/no longer shared.
        report = db.get(Report, thread.report_id)
        if report is None or report.status != ReportStatus.SHARED.value:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This report is no longer shared and cannot accept buyer clarifications.",
            )
        grants = _get_active_buyer_grants(db, user, active_org_id, report_id=thread.report_id)
        valid_grant = False
        for g in grants:
            rev = db.scalar(
                select(ReportRevision).where(
                    ReportRevision.report_id == thread.report_id,
                    ReportRevision.revision == g.report_revision,
                )
            )
            if _is_valid_buyer_revision(rev):
                valid_grant = True
                break
        if not valid_grant:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorised to reply on this clarification thread.",
            )
        sender_role = MemberRole.BUYER_REVIEWER.value

    msg = ClarificationMessage(
        thread_id=thread.id,
        sender_user_id=user.id,
        sender_role=sender_role,
        body=payload.body.strip(),
    )
    db.add(msg)
    if sender_role in (MemberRole.OWNER.value, MemberRole.OPERATOR.value):
        thread.status = ClarificationStatus.ANSWERED.value
    else:
        thread.status = ClarificationStatus.OPEN.value
    db.commit()
    db.refresh(msg)
    return {
        "id": msg.id,
        "thread_id": msg.thread_id,
        "sender_role": msg.sender_role,
        "body": msg.body,
        "created_at": msg.created_at.isoformat() if msg.created_at else None,
        "thread_status": thread.status,
    }


# ---------------------------------------------------------------------------
# Report Grants (revocation by grant ID)
# ---------------------------------------------------------------------------


@router.delete("/grants/{grant_id}")
def revoke_grant_by_id(
    grant_id: str,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> dict:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    grant = db.scalar(
        select(AccessGrant).where(AccessGrant.id == grant_id, AccessGrant.supplier_org_id == org_id)
    )
    if grant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Access grant not found.")
    grant.revoked_at = utc_now()
    grant.revoked_by_user_id = user.id
    log_audit_event(
        db,
        action="report.grant_revoked",
        entity_type="access_grant",
        entity_id=grant.id,
        org_id=org_id,
        actor_user_id=user.id,
        summary_safe="Buyer report access grant revoked.",
    )
    db.commit()
    return {"status": "revoked", "id": grant.id}


# ---------------------------------------------------------------------------
# Supplier Reports CRUD, Buyer Preview, Lifecycle, Exports, Grants, Clarifications
# ---------------------------------------------------------------------------


@router.get("/")
def list_reports(
    facility_id: Optional[str] = Query(default=None),
    period_id: Optional[str] = Query(default=None),
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    org_id = _require_org_id(session_obj)
    membership = assert_org_access(db, user, org_id)
    if membership.role == MemberRole.BUYER_REVIEWER.value:
        return _load_consented_buyer_entries(db, user, org_id)

    stmt = select(Report).where(Report.org_id == org_id)
    if facility_id:
        assert_facility_access(session_obj, org_id, facility_id, user, db)
        stmt = stmt.where(Report.facility_id == facility_id)
    elif membership.role == MemberRole.OPERATOR.value:
        allowed = list(membership.facility_scope_json or [])
        if not allowed:
            return []
        stmt = stmt.where(Report.facility_id.in_(allowed))
    if period_id:
        stmt = stmt.where(Report.period_id == period_id)

    reports = list(db.scalars(stmt.order_by(Report.created_at.desc())).all())
    out: List[Dict[str, Any]] = []
    for rep in reports:
        rev = db.scalar(
            select(ReportRevision).where(
                ReportRevision.report_id == rep.id,
                ReportRevision.revision == rep.current_revision,
            )
        )
        out.append(_report_internal_dict(rep, rev))
    return out


@router.post("/", status_code=status.HTTP_201_CREATED)
def create_report(
    payload: ReportCreateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER, MemberRole.OPERATOR])
    facility = assert_facility_access(session_obj, org_id, payload.facility_id, user, db)
    org = db.get(Organisation, org_id)
    period = db.scalar(
        select(ReportingPeriod).where(
            ReportingPeriod.id == payload.period_id,
            ReportingPeriod.org_id == org_id,
            ReportingPeriod.facility_id == facility.id,
        )
    )
    if period is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reporting period not found.")

    snap: Optional[CalculationSnapshot] = None
    if payload.calculation_snapshot_id:
        snap = db.scalar(
            select(CalculationSnapshot).where(
                CalculationSnapshot.id == payload.calculation_snapshot_id,
                CalculationSnapshot.org_id == org_id,
                CalculationSnapshot.facility_id == facility.id,
            )
        )
        if snap is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Calculation snapshot not found.")
    else:
        snap = db.scalar(
            select(CalculationSnapshot)
            .where(
                CalculationSnapshot.org_id == org_id,
                CalculationSnapshot.facility_id == facility.id,
                CalculationSnapshot.period_id == period.id,
            )
            .order_by(CalculationSnapshot.computed_at.desc())
        )
    if snap is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Run ledger calculation first so a snapshot exists for this facility and period.",
        )

    calc_dict = _snapshot_to_calc_dict(snap)
    allowlisted = build_buyer_report_payload(
        facility_label=facility.name,
        period_label=period.label,
        calculation_result=calc_dict,
        report_revision=1,
        approval_date=None,
        boundary_note=payload.boundary_note,
        is_demo=bool(org.is_demo_sandbox) if org else False,
    )

    rep = Report(
        org_id=org_id,
        facility_id=facility.id,
        period_id=period.id,
        title=payload.title.strip(),
        report_type=payload.report_type,
        status=ReportStatus.DRAFT.value,
        current_revision=1,
        calculation_snapshot_id=snap.id,
        boundary_note=payload.boundary_note,
        version=1,
    )
    db.add(rep)
    db.flush()

    rev = ReportRevision(
        report_id=rep.id,
        revision=1,
        status_at_snapshot=ReportStatus.DRAFT.value,
        allowlisted_payload_json=allowlisted,
        internal_payload_json={
            **calc_dict,
            "snapshot_id": snap.id,
            "unresolved_count": snap.unresolved_count,
            "conflict_count": snap.conflict_count,
            "duplicate_count": snap.duplicate_count,
            "missing_factors": snap.missing_factor_items_json or [],
        },
        calculation_snapshot_id=snap.id,
        factor_versions_json=snap.factor_versions_used_json or [],
    )
    db.add(rev)

    log_audit_event(
        db,
        action="report.created",
        entity_type="report",
        entity_id=rep.id,
        org_id=org_id,
        facility_id=facility.id,
        actor_user_id=user.id,
        summary_safe="Draft report created from calculation snapshot.",
    )
    db.commit()
    db.refresh(rep)
    return _report_internal_dict(rep, rev)


def _check_report_read_access(
    report_id: str,
    session_obj: DBSession,
    user: User,
    db: ORMSession,
) -> tuple[Report, str, Optional[AccessGrant]]:
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")

    supplier_membership = get_active_membership(db, user.id, report.org_id)
    if supplier_membership is not None and supplier_membership.role in (
        MemberRole.OWNER.value,
        MemberRole.OPERATOR.value,
    ):
        assert_facility_access(session_obj, report.org_id, report.facility_id, user, db)
        return report, supplier_membership.role, None

    # Otherwise caller must hold an active non-revoked grant on a SHARED report!
    if report.status != ReportStatus.SHARED.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    grants = _get_active_buyer_grants(db, user, session_obj.active_org_id, report_id=report.id)
    valid_grants: List[AccessGrant] = []
    for g in grants:
        rev = db.scalar(
            select(ReportRevision).where(
                ReportRevision.report_id == report.id,
                ReportRevision.revision == g.report_revision,
            )
        )
        if _is_valid_buyer_revision(rev):
            valid_grants.append(g)
    if not valid_grants:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    best = max(valid_grants, key=lambda g: g.report_revision)
    return report, MemberRole.BUYER_REVIEWER.value, best


@router.get("/{report_id}")
def get_report(
    report_id: str,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    report, role, grant = _check_report_read_access(report_id, session_obj, user, db)
    if role == MemberRole.BUYER_REVIEWER.value:
        assert grant is not None
        rev = db.scalar(
            select(ReportRevision).where(
                ReportRevision.report_id == report.id,
                ReportRevision.revision == grant.report_revision,
            )
        )
        if rev is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Granted revision not found.")
        return {
            "report_id": report.id,
            "report_revision": grant.report_revision,
            "status": "shared",
            "payload": filter_buyer_allowlist(rev.allowlisted_payload_json or {}),
        }

    rev = db.scalar(
        select(ReportRevision).where(
            ReportRevision.report_id == report.id,
            ReportRevision.revision == report.current_revision,
        )
    )
    return _report_internal_dict(report, rev)


@router.get("/{report_id}/buyer-preview")
def get_report_buyer_preview(
    report_id: str,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER, MemberRole.OPERATOR])
    report = db.scalar(select(Report).where(Report.id == report_id, Report.org_id == org_id))
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")
    assert_facility_access(session_obj, org_id, report.facility_id, user, db)
    rev = db.scalar(
        select(ReportRevision).where(
            ReportRevision.report_id == report.id,
            ReportRevision.revision == report.current_revision,
        )
    )
    if rev is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report revision not found.")
    return filter_buyer_allowlist(rev.allowlisted_payload_json or {})


@router.post("/{report_id}/transition")
def transition_report(
    report_id: str,
    payload: ReportTransitionRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    membership = assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER, MemberRole.OPERATOR])
    report = db.scalar(select(Report).where(Report.id == report_id, Report.org_id == org_id))
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")
    assert_facility_access(session_obj, org_id, report.facility_id, user, db)
    check_version(report, payload.version)

    snap = db.get(CalculationSnapshot, report.calculation_snapshot_id) if report.calculation_snapshot_id else None
    if payload.target_status in (
        ReportStatus.READY_FOR_APPROVAL.value,
        ReportStatus.APPROVED.value,
    ):
        latest_snap = db.scalar(
            select(CalculationSnapshot)
            .where(
                CalculationSnapshot.org_id == org_id,
                CalculationSnapshot.facility_id == report.facility_id,
                CalculationSnapshot.period_id == report.period_id,
            )
            .order_by(CalculationSnapshot.computed_at.desc())
        )
        if latest_snap is not None and (
            snap is None or (_ensure_utc(latest_snap.computed_at) or utc_now()) >= (_ensure_utc(snap.computed_at) or utc_now())
        ):
            snap = latest_snap
            report.calculation_snapshot_id = latest_snap.id
    org = db.get(Organisation, report.org_id)
    live_records = list(
        db.scalars(
            select(ActivityRecord).where(
                ActivityRecord.org_id == org_id,
                ActivityRecord.facility_id == report.facility_id,
                ActivityRecord.period_id == report.period_id,
            )
        ).all()
    )
    live_conflicts = sum(
        1 for r in live_records if str(r.duplicate_status) == DuplicateStatus.CONFLICT.value
    )
    unapproved_active = sum(
        1
        for r in live_records
        if str(r.duplicate_status) not in (DuplicateStatus.EXCLUDED.value, DuplicateStatus.EXACT_DUPLICATE.value)
        and str(r.review_status) in (ReviewStatus.DRAFT.value, ReviewStatus.NEEDS_REVIEW.value)
    )
    is_stale_snapshot = False
    if snap is not None and live_records:
        snap_ts = _ensure_utc(snap.computed_at)
        latest_edit = max(
            (_ensure_utc(r.updated_at or r.created_at) for r in live_records if (r.updated_at or r.created_at)),
            default=None,
        )
        if snap_ts is not None and latest_edit is not None and latest_edit > snap_ts:
            is_stale_snapshot = True

    if payload.target_status in (
        ReportStatus.READY_FOR_APPROVAL.value,
        ReportStatus.APPROVED.value,
        ReportStatus.SHARED.value,
    ):
        if snap is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Run ledger calculation before submitting or approving this report.",
            )
        if is_stale_snapshot:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Underlying ledger records changed after the latest calculation snapshot. Recalculate before approval.",
            )
        if unapproved_active > 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"{unapproved_active} active ledger record(s) are unapproved (draft or needs_review). Approve or exclude them before finalizing.",
            )
        if org is not None and not org.is_demo_sandbox:
            used_unverified = [
                fv.get("code") or fv.get("activity") or "unknown"
                for fv in (snap.factor_versions_used_json or [])
                if isinstance(fv, dict)
                and (
                    bool(fv.get("is_illustrative"))
                    or str(fv.get("review_status") or "").lower()
                    in ("reference_unverified", "illustrative_demo", "draft")
                )
            ]
            if used_unverified:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        "Non-demo finalized reports cannot rely on illustrative or unverified emission factors: "
                        + ", ".join(str(x) for x in used_unverified)
                    ),
                )

    has_conflicts = live_conflicts > 0 or bool(snap and snap.conflict_count > 0)
    missing_req = int(snap.unresolved_count) if snap else 0
    missing_factors = len(snap.missing_factor_items_json or []) if snap else 0

    try:
        validate_report_transition(
            report.status,
            payload.target_status,
            actor_role=membership.role,
            has_conflicts=has_conflicts,
            missing_required_count=missing_req,
            missing_factor_count=missing_factors,
            is_explicit_owner_approval=(payload.target_status == ReportStatus.APPROVED.value and membership.role == MemberRole.OWNER.value),
            is_explicit_share_action=(payload.target_status == ReportStatus.SHARED.value and membership.role == MemberRole.OWNER.value),
        )
    except ReportTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

    now = utc_now()
    report.status = payload.target_status
    report.version += 1
    if payload.target_status == ReportStatus.APPROVED.value:
        report.approved_by_user_id = user.id
        report.approved_at = now
        report.current_revision += 1
    elif payload.target_status == ReportStatus.SHARED.value:
        report.shared_at = now
    elif payload.target_status == ReportStatus.WITHDRAWN.value:
        report.withdrawn_at = now
    elif payload.target_status == ReportStatus.SUPERSEDED.value and payload.superseded_by_report_id:
        report.superseded_by_report_id = payload.superseded_by_report_id

    facility = db.get(Facility, report.facility_id)
    period = db.get(ReportingPeriod, report.period_id)
    latest_rev = db.scalar(
        select(ReportRevision)
        .where(ReportRevision.report_id == report.id)
        .order_by(ReportRevision.revision.desc())
    )
    if payload.target_status == ReportStatus.APPROVED.value and snap is not None:
        calc_dict = _snapshot_to_calc_dict(snap)
        allowlisted = build_buyer_report_payload(
            facility_label=facility.name if facility else "Facility",
            period_label=period.label if period else "Period",
            calculation_result=calc_dict,
            report_revision=report.current_revision,
            approval_date=now.isoformat(),
            boundary_note=report.boundary_note,
            is_demo=bool(org.is_demo_sandbox) if org else False,
        )
        latest_rev = ReportRevision(
            report_id=report.id,
            revision=report.current_revision,
            status_at_snapshot=payload.target_status,
            allowlisted_payload_json=allowlisted,
            internal_payload_json={
                **calc_dict,
                "snapshot_id": snap.id,
                "unresolved_count": snap.unresolved_count,
                "conflict_count": snap.conflict_count,
                "duplicate_count": snap.duplicate_count,
                "missing_factors": snap.missing_factor_items_json or [],
            },
            calculation_snapshot_id=snap.id,
            factor_versions_json=snap.factor_versions_used_json or [],
            approval_date=now,
            approved_by_user_id=user.id,
        )
        db.add(latest_rev)
    elif payload.target_status == ReportStatus.REVIEW_REQUIRED.value and latest_rev is not None:
        latest_rev.invalidated_reason = (
            (payload.reason or "").strip()
            or "Report moved to review_required; recalculation and re-approval are required."
        )

    sync_passports_for_report(
        db,
        report.id,
        payload.target_status,
        actor_user_id=user.id,
    )

    log_audit_event(
        db,
        action=f"report.{payload.target_status}",
        entity_type="report",
        entity_id=report.id,
        org_id=org_id,
        facility_id=report.facility_id,
        actor_user_id=user.id,
        summary_safe=f"Report transitioned to {payload.target_status}.",
        metadata={"revision": report.current_revision, "reason": payload.reason},
    )
    db.commit()
    db.refresh(report)
    return _report_internal_dict(report, latest_rev)


@router.get("/{report_id}/revisions")
def list_report_revisions(
    report_id: str,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    report, role, grant = _check_report_read_access(report_id, session_obj, user, db)
    if role == MemberRole.BUYER_REVIEWER.value:
        assert grant is not None
        rev = db.scalar(
            select(ReportRevision).where(
                ReportRevision.report_id == report.id,
                ReportRevision.revision == grant.report_revision,
            )
        )
        if rev is None:
            return []
        return [
            {
                "revision": rev.revision,
                "status_at_snapshot": rev.status_at_snapshot,
                "approval_date": rev.approval_date.isoformat() if rev.approval_date else None,
                "payload": filter_buyer_allowlist(rev.allowlisted_payload_json or {}),
            }
        ]

    revs = list(
        db.scalars(
            select(ReportRevision)
            .where(ReportRevision.report_id == report.id)
            .order_by(ReportRevision.revision.desc())
        ).all()
    )
    return [
        {
            "id": rv.id,
            "revision": rv.revision,
            "status_at_snapshot": rv.status_at_snapshot,
            "approval_date": rv.approval_date.isoformat() if rv.approval_date else None,
            "approved_by_user_id": rv.approved_by_user_id,
            "invalidated_reason": rv.invalidated_reason,
            "buyer_preview": filter_buyer_allowlist(rv.allowlisted_payload_json or {}),
            "internal_payload": rv.internal_payload_json,
            "created_at": rv.created_at.isoformat() if rv.created_at else None,
        }
        for rv in revs
    ]


@router.get("/{report_id}/grants")
def list_report_grants(
    report_id: str,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    report = db.scalar(select(Report).where(Report.id == report_id, Report.org_id == org_id))
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")
    grants = list(
        db.scalars(
            select(AccessGrant)
            .where(AccessGrant.report_id == report.id, AccessGrant.supplier_org_id == org_id)
            .order_by(AccessGrant.granted_at.desc())
        ).all()
    )
    return [
        {
            "id": g.id,
            "report_id": g.report_id,
            "report_revision": g.report_revision,
            "buyer_org_id": g.buyer_org_id,
            "buyer_relationship_id": g.buyer_relationship_id,
            "buyer_user_id": g.buyer_user_id,
            "granted_by_user_id": g.granted_by_user_id,
            "granted_at": g.granted_at.isoformat() if g.granted_at else None,
            "expires_at": g.expires_at.isoformat() if g.expires_at else None,
            "revoked_at": g.revoked_at.isoformat() if g.revoked_at else None,
        }
        for g in grants
    ]


@router.post("/{report_id}/grants", status_code=status.HTTP_201_CREATED)
def create_report_grant(
    report_id: str,
    payload: AccessGrantCreateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    report = db.scalar(select(Report).where(Report.id == report_id, Report.org_id == org_id))
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")
    if report.status != ReportStatus.SHARED.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only a report in 'shared' status can be granted to buyers.",
        )
    if not (payload.buyer_org_id or payload.buyer_relationship_id or payload.buyer_user_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Specify buyer_user_id, buyer_org_id, or buyer_relationship_id.",
        )
    resolved_buyer_org_id = payload.buyer_org_id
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
                detail="Buyer relationship not found.",
            )
        if rel.status != BuyerRelationshipStatus.APPROVED.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot grant access for buyer relationship in '{rel.status}' status. Approve the relationship first.",
            )
        if not resolved_buyer_org_id and rel.buyer_org_id:
            resolved_buyer_org_id = rel.buyer_org_id

    target_revision = payload.report_revision or report.current_revision
    rev = db.scalar(
        select(ReportRevision).where(
            ReportRevision.report_id == report.id,
            ReportRevision.revision == target_revision,
        )
    )
    if rev is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Report revision {target_revision} not found.",
        )
    if rev.status_at_snapshot not in (ReportStatus.APPROVED.value, ReportStatus.SHARED.value) and rev.approval_date is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only an approved report revision may be granted to buyers.",
        )
    if rev.invalidated_reason:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot grant access to an invalidated report revision.",
        )

    grant = AccessGrant(
        report_id=report.id,
        report_revision=target_revision,
        supplier_org_id=org_id,
        buyer_org_id=resolved_buyer_org_id,
        buyer_relationship_id=payload.buyer_relationship_id,
        buyer_user_id=payload.buyer_user_id,
        granted_by_user_id=user.id,
        expires_at=payload.expires_at,
    )
    db.add(grant)
    db.flush()
    log_audit_event(
        db,
        action="report.grant_created",
        entity_type="access_grant",
        entity_id=grant.id,
        org_id=org_id,
        facility_id=report.facility_id,
        actor_user_id=user.id,
        summary_safe="Buyer access grant issued for shared report revision.",
    )
    db.commit()
    db.refresh(grant)
    return {
        "id": grant.id,
        "report_id": grant.report_id,
        "report_revision": grant.report_revision,
        "buyer_org_id": grant.buyer_org_id,
        "buyer_relationship_id": grant.buyer_relationship_id,
        "buyer_user_id": grant.buyer_user_id,
        "granted_at": grant.granted_at.isoformat() if grant.granted_at else None,
        "expires_at": grant.expires_at.isoformat() if grant.expires_at else None,
    }


@router.delete("/{report_id}/grants/{grant_id}")
def revoke_report_grant(
    report_id: str,
    grant_id: str,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> dict:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    grant = db.scalar(
        select(AccessGrant).where(
            AccessGrant.id == grant_id,
            AccessGrant.report_id == report_id,
            AccessGrant.supplier_org_id == org_id,
        )
    )
    if grant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Access grant not found.")
    grant.revoked_at = utc_now()
    grant.revoked_by_user_id = user.id
    log_audit_event(
        db,
        action="report.grant_revoked",
        entity_type="access_grant",
        entity_id=grant.id,
        org_id=org_id,
        actor_user_id=user.id,
        summary_safe="Buyer report access grant revoked.",
    )
    db.commit()
    return {"status": "revoked", "id": grant.id}


@router.post("/{report_id}/passport", status_code=status.HTTP_201_CREATED)
def issue_report_passport(
    report_id: str,
    payload: Optional[PassportIssueRequest] = None,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> JSONResponse:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    report = db.scalar(select(Report).where(Report.id == report_id, Report.org_id == org_id))
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")
    assert_facility_access(session_obj, org_id, report.facility_id, user, db)
    req = payload or PassportIssueRequest()
    try:
        result = issue_passport(
            db,
            report=report,
            actor_user_id=user.id,
            expires_at=req.expires_at,
            consented_extra_fields=req.consented_extra_fields,
            extra_field_values=req.extra_field_values,
        )
    except PassportError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))
    return JSONResponse(status_code=status.HTTP_201_CREATED, content=result, headers=_NO_STORE_HEADERS)


@router.get("/{report_id}/passports")
def list_report_passports(
    report_id: str,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> JSONResponse:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER, MemberRole.OPERATOR])
    report = db.scalar(select(Report).where(Report.id == report_id, Report.org_id == org_id))
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")
    assert_facility_access(session_obj, org_id, report.facility_id, user, db)
    items = list_passports_for_report(db, report=report)
    return JSONResponse(status_code=status.HTTP_200_OK, content=items, headers=_NO_STORE_HEADERS)


@router.get("/{report_id}/export/{fmt}")
def export_report(
    report_id: str,
    fmt: str,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> Response:
    fmt_clean = fmt.strip().lower()
    if fmt_clean not in ("json", "csv"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Choose a structured data or CSV export.",
        )
    report, role, grant = _check_report_read_access(report_id, session_obj, user, db)
    rev_num = grant.report_revision if (role == MemberRole.BUYER_REVIEWER.value and grant) else report.current_revision
    rev = db.scalar(
        select(ReportRevision).where(
            ReportRevision.report_id == report.id,
            ReportRevision.revision == rev_num,
        )
    )
    if rev is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report revision not found.")

    # Always enforce strict buyer allowlist for buyer_reviewer AND buyer_report exports.
    is_buyer_export = role == MemberRole.BUYER_REVIEWER.value or report.report_type == "buyer_report"
    export_payload = (
        filter_buyer_allowlist(rev.allowlisted_payload_json or {})
        if is_buyer_export
        else (rev.internal_payload_json or filter_buyer_allowlist(rev.allowlisted_payload_json or {}))
    )

    if fmt_clean == "json":
        body = format_report_json(export_payload, is_buyer_view=is_buyer_export)
        media = "application/json; charset=utf-8"
        filename = f"carbonkhata_report_{report.id}_r{rev_num}.json"
    else:
        body = format_report_csv(export_payload, is_buyer_view=is_buyer_export)
        media = "text/csv; charset=utf-8"
        filename = f"carbonkhata_report_{report.id}_r{rev_num}.csv"

    return Response(
        content=body,
        media_type=media,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store, private",
            "X-CarbonKhata-Revocation-Notice": REVOCATION_NOTICE,
            "X-CarbonKhata-Disclaimer": PASSPORT_DISCLAIMER,
        },
    )


@router.get("/{report_id}/clarifications")
def list_clarifications(
    report_id: str,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    report, _, _ = _check_report_read_access(report_id, session_obj, user, db)
    threads = list(
        db.scalars(
            select(ClarificationThread)
            .where(ClarificationThread.report_id == report.id)
            .order_by(ClarificationThread.created_at.desc())
        ).all()
    )
    out: List[Dict[str, Any]] = []
    for t in threads:
        msgs = list(
            db.scalars(
                select(ClarificationMessage)
                .where(ClarificationMessage.thread_id == t.id)
                .order_by(ClarificationMessage.created_at.asc())
            ).all()
        )
        out.append(
            {
                "id": t.id,
                "report_id": t.report_id,
                "subject": t.subject,
                "status": t.status,
                "created_at": t.created_at.isoformat() if t.created_at else None,
                "messages": [
                    {
                        "id": m.id,
                        "sender_role": m.sender_role,
                        "body": m.body,
                        "created_at": m.created_at.isoformat() if m.created_at else None,
                    }
                    for m in msgs
                ],
            }
        )
    return out


@router.post("/{report_id}/clarifications", status_code=status.HTTP_201_CREATED)
def create_clarification_thread(
    report_id: str,
    payload: ClarificationCreateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    report, role, grant = _check_report_read_access(report_id, session_obj, user, db)
    thread = ClarificationThread(
        report_id=report.id,
        supplier_org_id=report.org_id,
        buyer_org_id=grant.buyer_org_id if grant else session_obj.active_org_id,
        subject=payload.subject.strip(),
        status=ClarificationStatus.OPEN.value,
        created_by_user_id=user.id,
    )
    db.add(thread)
    db.flush()
    msg = ClarificationMessage(
        thread_id=thread.id,
        sender_user_id=user.id,
        sender_role=role,
        body=payload.body.strip(),
    )
    db.add(msg)
    db.commit()
    db.refresh(thread)
    db.refresh(msg)
    return {
        "id": thread.id,
        "report_id": thread.report_id,
        "subject": thread.subject,
        "status": thread.status,
        "created_at": thread.created_at.isoformat() if thread.created_at else None,
        "messages": [
            {
                "id": msg.id,
                "sender_role": msg.sender_role,
                "body": msg.body,
                "created_at": msg.created_at.isoformat() if msg.created_at else None,
            }
        ],
    }
