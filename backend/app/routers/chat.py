"""Authorisation-scoped AI advisor chat, zero-call status, and owner manual diagnostic."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import and_, select
from sqlalchemy.orm import Session as ORMSession

from ..db.models import (
    ActivityRecord,
    CalculationSnapshot,
    DuplicateStatus,
    Facility,
    MemberRole,
    Organisation,
    Report,
    ReportRevision,
    ReportStatus,
    Session as DBSession,
    User,
)
from ..db.session import get_db
from ..models.schemas import ChatDiagnoseRequest, ChatRequest, ChatResponse
from ..security.auth import (
    SESSION_COOKIE_NAME,
    assert_org_access,
    get_active_membership,
    get_current_session,
    get_current_user,
    get_optional_session,
    get_optional_user,
    require_csrf,
)
from ..services.ai_provider import diagnose_providers, get_provider_status
from ..services.chat_engine import process_chat

router = APIRouter(prefix="/chat", tags=["AI Advisor Chat"])


from .reports import _get_active_buyer_grants


def _load_consented_buyer_summaries(
    db: ORMSession,
    user: User,
    active_org_id: Optional[str],
) -> List[Dict[str, Any]]:
    """Load ONLY strictly allowlisted shared buyer report payloads granted to this buyer."""
    grants = _get_active_buyer_grants(db, user, active_org_id)
    summaries: List[Dict[str, Any]] = []
    seen_reports: set[tuple[str, int]] = set()
    for g in grants:
        report = db.get(Report, g.report_id)
        if report is None or report.status != ReportStatus.SHARED.value:
            continue
        key = (report.id, g.report_revision)
        if key in seen_reports:
            continue
        seen_reports.add(key)
        rev = db.scalar(
            select(ReportRevision).where(
                ReportRevision.report_id == report.id,
                ReportRevision.revision == g.report_revision,
            )
        )
        if rev is None or not isinstance(rev.allowlisted_payload_json, dict):
            continue
        summaries.append(dict(rev.allowlisted_payload_json))
    return summaries


def _build_supplier_workspace_context(
    db: ORMSession,
    org_id: str,
    facility_id: Optional[str],
    allowed_facilities: Optional[List[str]],
) -> Dict[str, Any]:
    org = db.get(Organisation, org_id)
    ctx: Dict[str, Any] = {
        "organisation_name": org.name if org else "",
        "is_demo_sandbox": bool(org.is_demo_sandbox) if org else False,
    }
    if facility_id:
        facility = db.scalar(
            select(Facility).where(Facility.id == facility_id, Facility.org_id == org_id)
        )
        if facility is not None:
            if allowed_facilities is None or facility.id in allowed_facilities:
                ctx["facility_name"] = facility.name
                ctx["grid_region"] = facility.grid_region

    snap_stmt = select(CalculationSnapshot).where(CalculationSnapshot.org_id == org_id)
    rec_stmt = select(ActivityRecord).where(ActivityRecord.org_id == org_id)
    if facility_id and (allowed_facilities is None or facility_id in allowed_facilities):
        snap_stmt = snap_stmt.where(CalculationSnapshot.facility_id == facility_id)
        rec_stmt = rec_stmt.where(ActivityRecord.facility_id == facility_id)
    elif allowed_facilities is not None:
        if not allowed_facilities:
            return ctx
        snap_stmt = snap_stmt.where(CalculationSnapshot.facility_id.in_(allowed_facilities))
        rec_stmt = rec_stmt.where(ActivityRecord.facility_id.in_(allowed_facilities))

    latest_snap = db.scalar(snap_stmt.order_by(CalculationSnapshot.computed_at.desc()))
    if latest_snap is not None:
        ctx["latest_calculation"] = {
            "scope1_tco2e": float(latest_snap.scope1_tco2e),
            "scope2_tco2e": float(latest_snap.scope2_tco2e),
            "scope3_tco2e": float(latest_snap.scope3_tco2e),
            "total_tco2e": float(latest_snap.total_tco2e),
            "excluded_tco2e": float(latest_snap.excluded_tco2e),
            "is_partial": bool(latest_snap.is_partial),
            "conflict_count": int(latest_snap.conflict_count),
            "duplicate_count": int(latest_snap.duplicate_count),
        }

    conflicts = list(
        db.scalars(
            rec_stmt.where(
                and_(ActivityRecord.duplicate_status == DuplicateStatus.CONFLICT.value)
            )
        ).all()
    )
    ctx["unresolved_conflicts"] = len(conflicts)
    return ctx


@router.post("", response_model=ChatResponse)
def handle_chat(
    request_body: ChatRequest,
    raw_request: Request,
    session_obj: Optional[DBSession] = Depends(get_optional_session),
    user: Optional[User] = Depends(get_optional_user),
    db: ORMSession = Depends(get_db),
) -> ChatResponse:
    # Enforce CSRF when an authenticated cookie session is present.
    if raw_request.cookies.get(SESSION_COOKIE_NAME):
        require_csrf(raw_request, session_obj)

    access_role = "owner"
    workspace_context: Optional[Dict[str, Any]] = None
    buyer_report_summaries: Optional[List[Dict[str, Any]]] = None
    effective_language = request_body.language
    effective_request = request_body

    if user is not None and session_obj is not None:
        effective_language = request_body.language or user.preferred_language or "en"
        org_id = session_obj.active_org_id
        if org_id:
            membership = get_active_membership(db, user.id, org_id)
            if membership is not None:
                access_role = membership.role
                if membership.role == MemberRole.BUYER_REVIEWER.value:
                    # Strictly strip any supplier-side payload fields from buyer requests.
                    buyer_report_summaries = _load_consented_buyer_summaries(db, user, org_id)
                    effective_request = request_body.model_copy(
                        update={
                            "audit_input": None,
                            "audit_result": None,
                            "active_interventions": [],
                            "facility_id": None,
                            "period_id": None,
                        }
                    )
                else:
                    allowed_facs = (
                        list(membership.facility_scope_json or [])
                        if membership.role == MemberRole.OPERATOR.value
                        else None
                    )
                    fac_id = request_body.facility_id or session_obj.active_facility_id
                    workspace_context = _build_supplier_workspace_context(
                        db, org_id, fac_id, allowed_facs
                    )
    else:
        # Unauthenticated legacy stateless mode has zero DB context.
        access_role = "owner"

    return process_chat(
        effective_request,
        access_role=access_role,
        workspace_context=workspace_context,
        buyer_report_summaries=buyer_report_summaries,
        language=effective_language,
        allow_fallback=request_body.allow_fallback,
    )


@router.get("/status")
def get_ai_status() -> Dict[str, Any]:
    """Return honest provider configuration and last-request state with ZERO model calls."""
    provider_status = get_provider_status()
    return {
        **provider_status,
        "pareto_ai": "Deterministic Decimal Calculation Engine",
        "circular_ai": "Deterministic Financial Decision Engine",
        "notice": (
            "Status reflects configuration and last-request health only. "
            "No live model call is made by this endpoint."
        ),
    }


@router.post("/diagnose")
def run_ai_diagnostic(
    payload: Optional[ChatDiagnoseRequest] = None,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    """Owner-only explicit manual diagnostic probe (never run automatically)."""
    if not session_obj.active_org_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active organisation selected.",
        )
    assert_org_access(db, user, session_obj.active_org_id, allowed_roles=[MemberRole.OWNER])
    return diagnose_providers(include_gemini=bool(payload.allow_fallback) if payload else False)
