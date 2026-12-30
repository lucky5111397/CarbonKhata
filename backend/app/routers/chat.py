"""Authorisation-scoped AI advisor / Carbon CFO chat, zero-call status, and owner diagnostic."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import Field
from sqlalchemy import and_, select
from sqlalchemy.orm import Session as ORMSession

from ..db.models import (
    ActivityRecord,
    BuyerTarget,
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
from ..models.schemas import ChatDiagnoseRequest, ChatRequest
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
from ..services.chat_engine import CarbonCFOChatResponse, process_chat
from ..services.passport_service import get_passport_summary_for_buyer_chat
from ..services.report_service import filter_buyer_allowlist
from ..services.target_service import load_target_context_labels, serialize_target_for_buyer
from .reports import (
    _get_active_buyer_grants,
    _get_active_buyer_relationship_ids,
    _is_valid_buyer_revision,
)

router = APIRouter(prefix="/chat", tags=["AI Advisor Chat"])


class CarbonCFOChatRequest(ChatRequest):
    """Backward-compatible ChatRequest with optional deterministic Carbon CFO selectors."""

    baseline_period_id: Optional[str] = None
    current_period_id: Optional[str] = None
    target_id: Optional[str] = None
    implementation_id: Optional[str] = None
    report_id: Optional[str] = None
    budget_inr: Optional[float] = Field(default=None, ge=0)
    electricity_tariff_inr_per_kwh: Optional[float] = Field(default=None, gt=0)
    electricity_factor_kg_per_kwh: Optional[float] = Field(default=None, gt=0)
    scheme_inputs: Optional[Dict[str, Any]] = None
    financing_inputs: Optional[Dict[str, Any]] = None
    prefer_local: bool = False


def _load_consented_buyer_context(
    db: ORMSession,
    user: User,
    active_org_id: Optional[str],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Load strictly allowlisted shared reports, passport summaries, and buyer-linked targets ONLY.

    Never queries private supplier tables (budgets, tariffs, revenue, margins,
    loans, schemes, raw documents, internal portfolios, or unrelated orgs).
    """
    grants = _get_active_buyer_grants(db, user, active_org_id)
    summaries: List[Dict[str, Any]] = []
    passports: List[Dict[str, Any]] = []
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
        # Skip invalidated or non-approved revisions (blocks earlier revoked/invalidated grants).
        if not _is_valid_buyer_revision(rev) or not isinstance(rev.allowlisted_payload_json, dict):
            continue
        try:
            safe_payload = filter_buyer_allowlist(rev.allowlisted_payload_json)
        except ValueError:
            continue
        safe_payload["report_id"] = report.id
        summaries.append(safe_payload)

        p_meta = get_passport_summary_for_buyer_chat(
            db, report_id=report.id, report_revision=g.report_revision
        )
        if p_meta is not None:
            passports.append(p_meta)

    # Buyer-visible linked targets ONLY via approved BuyerRelationship (zero DB writes!).
    approved_rel_ids = _get_active_buyer_relationship_ids(db, user, active_org_id)
    buyer_targets: List[Dict[str, Any]] = []
    if approved_rel_ids:
        t_rows = list(
            db.scalars(
                select(BuyerTarget)
                .where(BuyerTarget.buyer_relationship_id.in_(approved_rel_ids))
                .order_by(BuyerTarget.updated_at.desc())
            ).all()
        )
        for t in t_rows:
            labels = load_target_context_labels(db, t)
            buyer_targets.append(
                serialize_target_for_buyer(
                    t,
                    supplier_org_name=labels["supplier_org_name"],
                    facility_name=labels["facility_name"],
                    baseline_period_label=labels["baseline_period_label"],
                )
            )
    return summaries, passports, buyer_targets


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


@router.post("", response_model=CarbonCFOChatResponse)
def handle_chat(
    request_body: CarbonCFOChatRequest,
    raw_request: Request,
    session_obj: Optional[DBSession] = Depends(get_optional_session),
    user: Optional[User] = Depends(get_optional_user),
    db: ORMSession = Depends(get_db),
) -> CarbonCFOChatResponse:
    # Enforce CSRF when an authenticated cookie session is present.
    if raw_request.cookies.get(SESSION_COOKIE_NAME):
        require_csrf(raw_request, session_obj)

    access_role = "owner"
    org_id: Optional[str] = None
    fac_id: Optional[str] = None
    allowed_facs: Optional[List[str]] = None
    supplier_db: Optional[ORMSession] = None
    workspace_context: Optional[Dict[str, Any]] = None
    buyer_report_summaries: Optional[List[Dict[str, Any]]] = None
    buyer_passports: Optional[List[Dict[str, Any]]] = None
    buyer_targets: Optional[List[Dict[str, Any]]] = None
    effective_language = request_body.language
    effective_request: ChatRequest = request_body
    extra_params: Optional[Dict[str, Any]] = None

    if user is not None and session_obj is not None:
        effective_language = request_body.language or user.preferred_language or "en"
        active_org_id = session_obj.active_org_id
        if active_org_id:
            membership = get_active_membership(db, user.id, active_org_id)
            if membership is not None:
                access_role = membership.role
                if membership.role == MemberRole.BUYER_REVIEWER.value:
                    # Strictly strip ALL supplier-side payload fields & private selectors from buyer requests.
                    buyer_report_summaries, buyer_passports, buyer_targets = (
                        _load_consented_buyer_context(db, user, active_org_id)
                    )
                    effective_request = request_body.model_copy(
                        update={
                            "audit_input": None,
                            "audit_result": None,
                            "active_interventions": [],
                            "facility_id": None,
                            "period_id": None,
                            "baseline_period_id": None,
                            "current_period_id": None,
                            "target_id": None,
                            "implementation_id": None,
                            "report_id": None,
                            "budget_inr": None,
                            "electricity_tariff_inr_per_kwh": None,
                            "electricity_factor_kg_per_kwh": None,
                            "scheme_inputs": None,
                            "financing_inputs": None,
                        }
                    )
                else:
                    org_id = active_org_id
                    supplier_db = db
                    allowed_facs = (
                        list(membership.facility_scope_json or [])
                        if membership.role == MemberRole.OPERATOR.value
                        else None
                    )
                    fac_id = request_body.facility_id or session_obj.active_facility_id
                    workspace_context = _build_supplier_workspace_context(
                        db, active_org_id, fac_id, allowed_facs
                    )
                    extra_params = {
                        "baseline_period_id": request_body.baseline_period_id,
                        "current_period_id": request_body.current_period_id,
                        "target_id": request_body.target_id,
                        "implementation_id": request_body.implementation_id,
                        "report_id": request_body.report_id,
                        "budget_inr": request_body.budget_inr if membership.role == MemberRole.OWNER.value else None,
                        "electricity_tariff_inr_per_kwh": (
                            request_body.electricity_tariff_inr_per_kwh
                            if membership.role == MemberRole.OWNER.value
                            else None
                        ),
                        "electricity_factor_kg_per_kwh": request_body.electricity_factor_kg_per_kwh,
                        "scheme_inputs": request_body.scheme_inputs,
                        "financing_inputs": request_body.financing_inputs,
                    }
    else:
        # Unauthenticated legacy stateless mode has zero DB context.
        access_role = "owner"
        extra_params = {
            "scheme_inputs": request_body.scheme_inputs,
            "financing_inputs": request_body.financing_inputs,
        }

    return process_chat(
        effective_request,
        access_role=access_role,
        db=supplier_db,
        org_id=org_id,
        facility_id=fac_id,
        allowed_facilities=allowed_facs,
        period_id=request_body.period_id if access_role != MemberRole.BUYER_REVIEWER.value else None,
        workspace_context=workspace_context,
        buyer_report_summaries=buyer_report_summaries,
        buyer_passports=buyer_passports,
        buyer_targets=buyer_targets,
        language=effective_language,
        allow_fallback=request_body.allow_fallback,
        prefer_local=request_body.prefer_local or user is None or session_obj is None,
        extra_cfo_params=extra_params,
    )


@router.get("/status")
def get_ai_status() -> Dict[str, Any]:
    """Return honest provider configuration and last-request state with ZERO model calls."""
    provider_status = get_provider_status()
    return {
        **provider_status,
        "local_cfo_mode": "local_deterministic",
        "pareto_ai": "Emissions calculations",
        "circular_ai": "Upgrade financial analysis",
        "notice": (
            "Status shows your setup and the outcome of the most recent request."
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
