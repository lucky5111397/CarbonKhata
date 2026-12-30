"""Carbon data quality, evidence coverage, drilldown, anomaly review, and expected evidence API.

Strictly supplier OWNER / OPERATOR only (buyer reviewers receive HTTP 403).
Never exposes commercial data on buyer routes and never silently modifies activity records.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Literal, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session as ORMSession

from ..db.base import utc_now
from ..db.models import (
    ActivityRecord,
    ActivityRevision,
    AnomalyReview,
    AnomalyReviewStatus,
    CalculationSnapshot,
    Document,
    FactorVersion,
    ImportBatch,
    MemberRole,
    Organisation,
    ReportingPeriod,
    Session as DBSession,
    User,
)
from ..db.session import get_db
from ..security.audit import log_audit_event
from ..security.auth import (
    assert_facility_access,
    assert_org_access,
    check_version,
    get_current_session,
    get_current_user,
    require_csrf,
)
from ..services.data_quality_service import (
    classify_record_source,
    compute_data_evidence_summary,
    detect_anomalies,
    normalize_expected_evidence_config,
)

router = APIRouter(prefix="/evidence", tags=["Data Quality & Evidence Review"])

_SUPPLIER_ROLES = [MemberRole.OWNER, MemberRole.OPERATOR]
_OWNER_ONLY = [MemberRole.OWNER]


# ---------------------------------------------------------------------------
# Request schemas (router-local to avoid touching shared schemas.py)
# ---------------------------------------------------------------------------


class AnomalyReviewRequest(BaseModel):
    facility_id: str = Field(..., min_length=1, max_length=64)
    period_id: Optional[str] = Field(default=None, max_length=64)
    status: Literal["open", "acknowledged", "resolved", "dismissed"]
    reason: Optional[str] = Field(default=None, max_length=2000)


class ExpectedEvidenceUpdateRequest(BaseModel):
    facility_id: str = Field(..., min_length=1, max_length=64)
    period_id: Optional[str] = Field(default=None, max_length=64)
    expected_evidence: Optional[Any] = None
    expected_version: Optional[int] = Field(default=None, ge=1)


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


def _load_scope(
    db: ORMSession,
    session_obj: DBSession,
    user: User,
    facility_id: str,
    period_id: Optional[str],
    *,
    allowed_roles: List[MemberRole],
) -> Tuple[Organisation, Any, Optional[ReportingPeriod]]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=allowed_roles)
    facility = assert_facility_access(session_obj, org_id, facility_id, user, db)
    org = db.get(Organisation, org_id)
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organisation not found.")

    period: Optional[ReportingPeriod] = None
    if period_id:
        period = db.scalar(
            select(ReportingPeriod).where(
                ReportingPeriod.id == period_id,
                ReportingPeriod.org_id == org_id,
                ReportingPeriod.facility_id == facility_id,
            )
        )
        if period is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Reporting period not found for this facility.",
            )
    return org, facility, period


def _record_to_dict(r: ActivityRecord) -> Dict[str, Any]:
    return {
        "id": r.id,
        "org_id": r.org_id,
        "facility_id": r.facility_id,
        "period_id": r.period_id,
        "import_batch_id": r.import_batch_id,
        "document_id": r.document_id,
        "record_kind": str(r.record_kind),
        "is_internal_id": bool(r.is_internal_id),
        "internal_ref": r.internal_ref,
        "issuer": r.issuer,
        "document_type": r.document_type,
        "document_number": r.document_number,
        "line_number": r.line_number,
        "issue_date": r.issue_date,
        "billing_period_start": r.billing_period_start,
        "billing_period_end": r.billing_period_end,
        "financial_year": r.financial_year,
        "activity_name": r.activity_name,
        "fuel_or_material_type": r.fuel_or_material_type,
        "quantity": str(r.quantity) if r.quantity is not None else None,
        "original_unit": r.original_unit,
        "normalised_quantity": str(r.normalised_quantity) if r.normalised_quantity is not None else None,
        "normalised_unit": r.normalised_unit,
        "amount_inr": str(r.amount_inr) if r.amount_inr is not None else None,
        "voucher_type": str(r.voucher_type) if r.voucher_type else None,
        "source_excerpt": r.source_excerpt,
        "source_page": r.source_page,
        "source_note": r.source_note,
        "entry_method": r.entry_method,
        "unit_conversion_note": r.unit_conversion_note,
        "estimation_status": r.estimation_status,
        "duplicate_key": r.duplicate_key,
        "duplicate_status": str(r.duplicate_status),
        "duplicate_of_record_id": r.duplicate_of_record_id,
        "linked_purchase_record_id": r.linked_purchase_record_id,
        "review_status": str(r.review_status),
        "revision": r.revision,
        "version": r.version,
        "approved_by_user_id": r.approved_by_user_id,
        "approved_at": r.approved_at.isoformat() if r.approved_at else None,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
    }


def _period_to_dict(p: ReportingPeriod) -> Dict[str, Any]:
    return {
        "id": p.id,
        "label": p.label,
        "year": p.year,
        "month": p.month,
        "start_date": p.start_date.isoformat() if p.start_date else None,
        "end_date": p.end_date.isoformat() if p.end_date else None,
        "production_quantity": str(p.production_quantity) if p.production_quantity is not None else None,
        "production_unit": p.production_unit,
        "status": str(p.status),
        "expected_evidence_json": p.expected_evidence_json,
    }


def _snapshot_to_dict(s: CalculationSnapshot) -> Dict[str, Any]:
    return {
        "id": s.id,
        "period_id": s.period_id,
        "total_tco2e": str(s.total_tco2e),
        "intensity_per_unit": str(s.intensity_per_unit) if s.intensity_per_unit is not None else None,
        "production_unit": s.production_unit,
        "is_partial": bool(s.is_partial),
        "missing_factor_items_json": list(s.missing_factor_items_json or []),
        "factor_versions_used_json": list(s.factor_versions_used_json or []),
        "breakdown_json": dict(s.breakdown_json or {}),
        "computed_at": s.computed_at.isoformat() if s.computed_at else None,
    }


def _enrich_factor_verification_states(
    db: ORMSession,
    org_id: str,
    snapshot_dict: Optional[Dict[str, Any]],
) -> None:
    """Enriches frozen snapshot factor refs with DB verification_state without mutating stored values."""
    if not snapshot_dict:
        return
    breakdown = snapshot_dict.get("breakdown_json")
    if not isinstance(breakdown, dict):
        return
    line_lineage = breakdown.get("line_lineage")
    if not isinstance(line_lineage, list) or not line_lineage:
        return

    needed_codes: set[str] = set()
    for item in line_lineage:
        f = item.get("factor") if isinstance(item, dict) else None
        if isinstance(f, dict) and f.get("code") and not f.get("verification_state"):
            needed_codes.add(str(f["code"]))
    if not needed_codes:
        return

    rows = list(
        db.scalars(
            select(FactorVersion).where(
                or_(FactorVersion.org_id == org_id, FactorVersion.org_id.is_(None)),
                FactorVersion.code.in_(needed_codes),
            )
        ).all()
    )
    # Prefer org-scoped rows over global reference rows for same (code, version_tag).
    lookup: Dict[Tuple[str, str], FactorVersion] = {}
    for row in rows:
        key = (row.code, row.version_tag)
        if key not in lookup or (row.org_id is not None and lookup[key].org_id is None):
            lookup[key] = row

    for item in line_lineage:
        f = item.get("factor") if isinstance(item, dict) else None
        if not isinstance(f, dict):
            continue
        code = str(f.get("code") or "")
        vtag = str(f.get("version_tag") or "")
        matched = lookup.get((code, vtag))
        if matched is not None and not f.get("verification_state"):
            f["verification_state"] = matched.verification_state
        if matched is not None and "page_or_table" not in f and matched.page_or_table:
            f["page_or_table"] = matched.page_or_table


def _load_documents_and_batches(
    db: ORMSession,
    org_id: str,
    records: List[ActivityRecord],
) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    doc_ids = {r.document_id for r in records if r.document_id}
    batch_ids = {r.import_batch_id for r in records if r.import_batch_id}

    docs_map: Dict[str, Dict[str, Any]] = {}
    if doc_ids:
        docs = list(
            db.scalars(
                select(Document).where(Document.org_id == org_id, Document.id.in_(doc_ids))
            ).all()
        )
        for d in docs:
            docs_map[d.id] = {
                "id": d.id,
                "original_filename": d.original_filename,
                "storage_status": str(d.storage_status),
                "extraction_provider": d.extraction_provider,
                "extraction_status": d.extraction_status,
            }

    batches_map: Dict[str, Dict[str, Any]] = {}
    if batch_ids:
        batches = list(
            db.scalars(
                select(ImportBatch).where(ImportBatch.org_id == org_id, ImportBatch.id.in_(batch_ids))
            ).all()
        )
        for b in batches:
            batches_map[b.id] = {
                "id": b.id,
                "source_type": str(b.source_type),
                "filename": b.filename,
                "status": str(b.status),
            }

    return docs_map, batches_map


def _load_latest_snapshots_by_period(
    db: ORMSession,
    org_id: str,
    facility_id: str,
    period_id: Optional[str] = None,
) -> Dict[str, Dict[str, Any]]:
    stmt = select(CalculationSnapshot).where(
        CalculationSnapshot.org_id == org_id,
        CalculationSnapshot.facility_id == facility_id,
    )
    if period_id:
        stmt = stmt.where(CalculationSnapshot.period_id == period_id)
    stmt = stmt.order_by(CalculationSnapshot.computed_at.desc())

    latest: Dict[str, Dict[str, Any]] = {}
    for snap in db.scalars(stmt).all():
        if snap.period_id not in latest:
            sdict = _snapshot_to_dict(snap)
            _enrich_factor_verification_states(db, org_id, sdict)
            latest[snap.period_id] = sdict
    return latest


def _merge_snapshots(snaps_by_period: Dict[str, Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not snaps_by_period:
        return None
    if len(snaps_by_period) == 1:
        return next(iter(snaps_by_period.values()))
    all_lineage: List[Dict[str, Any]] = []
    all_missing: List[Dict[str, Any]] = []
    latest_snap: Optional[Dict[str, Any]] = None
    for sdict in snaps_by_period.values():
        if latest_snap is None or (sdict.get("computed_at") or "") > (latest_snap.get("computed_at") or ""):
            latest_snap = sdict
        b = sdict.get("breakdown_json") or {}
        for line in b.get("line_lineage") or []:
            if isinstance(line, dict):
                line_copy = dict(line)
                line_copy.setdefault("snapshot_id", sdict["id"])
                all_lineage.append(line_copy)
        for miss in sdict.get("missing_factor_items_json") or []:
            if isinstance(miss, dict):
                all_missing.append(miss)
    return {
        "id": latest_snap["id"] if latest_snap else None,
        "computed_at": latest_snap["computed_at"] if latest_snap else None,
        "missing_factor_items_json": all_missing,
        "breakdown_json": {"line_lineage": all_lineage},
    }


def _load_anomaly_reviews(
    db: ORMSession,
    org_id: str,
    facility_id: str,
) -> Dict[str, Dict[str, Any]]:
    rows = list(
        db.scalars(
            select(AnomalyReview).where(
                AnomalyReview.org_id == org_id,
                AnomalyReview.facility_id == facility_id,
            )
        ).all()
    )
    return {
        row.alert_key: {
            "id": row.id,
            "alert_key": row.alert_key,
            "status": str(row.status),
            "reason": row.reason,
            "reviewed_by_user_id": row.reviewed_by_user_id,
            "reviewed_at": row.reviewed_at,
        }
        for row in rows
    }


def _build_evidence_alerts_payload(
    db: ORMSession,
    org_id: str,
    facility_id: str,
    period_id: Optional[str],
    include_resolved: bool,
) -> Dict[str, Any]:
    periods = list(
        db.scalars(
            select(ReportingPeriod).where(
                ReportingPeriod.org_id == org_id,
                ReportingPeriod.facility_id == facility_id,
            )
        ).all()
    )
    records = list(
        db.scalars(
            select(ActivityRecord).where(
                ActivityRecord.org_id == org_id,
                ActivityRecord.facility_id == facility_id,
            )
        ).all()
    )
    _, batches_map = _load_documents_and_batches(db, org_id, records)
    snaps_by_period = _load_latest_snapshots_by_period(db, org_id, facility_id)
    reviews_by_key = _load_anomaly_reviews(db, org_id, facility_id)

    return detect_anomalies(
        facility_id=facility_id,
        periods=[_period_to_dict(p) for p in periods],
        records=[_record_to_dict(r) for r in records],
        import_batches_by_id=batches_map,
        snapshots_by_period=snaps_by_period,
        existing_reviews_by_key=reviews_by_key,
        target_period_id=period_id,
        include_resolved=include_resolved,
    )


# ---------------------------------------------------------------------------
# Endpoints (OWNER / OPERATOR ONLY; 403 for buyers)
# ---------------------------------------------------------------------------


@router.get("/summary")
def get_evidence_summary(
    facility_id: str = Query(..., min_length=1),
    period_id: Optional[str] = Query(default=None),
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    """Returns evidence coverage, lineage breakdowns, freshness, and 0–100 self-assessment indicator."""
    org, facility, period = _load_scope(
        db, session_obj, user, facility_id, period_id, allowed_roles=_SUPPLIER_ROLES
    )

    stmt = select(ActivityRecord).where(
        ActivityRecord.org_id == org.id,
        ActivityRecord.facility_id == facility.id,
    )
    if period is not None:
        stmt = stmt.where(ActivityRecord.period_id == period.id)
    records = list(db.scalars(stmt).all())

    docs_map, batches_map = _load_documents_and_batches(db, org.id, records)
    snaps_by_period = _load_latest_snapshots_by_period(
        db, org.id, facility.id, period_id=period.id if period else None
    )
    merged_snapshot = _merge_snapshots(snaps_by_period)

    summary = compute_data_evidence_summary(
        records=[_record_to_dict(r) for r in records],
        documents_by_id=docs_map,
        import_batches_by_id=batches_map,
        latest_snapshot=merged_snapshot,
        period_expected_evidence=period.expected_evidence_json if period is not None else None,
        facility_expected_evidence=facility.expected_evidence_json,
        facility_id=facility.id,
        period_id=period.id if period else None,
    )
    summary["facility_name"] = facility.name
    summary["period_label"] = period.label if period else None
    summary["is_demo_sandbox"] = bool(org.is_demo_sandbox)
    return summary


@router.get("/drilldown")
def get_evidence_drilldown(
    facility_id: str = Query(..., min_length=1),
    period_id: Optional[str] = Query(default=None),
    metric: Optional[str] = Query(default=None),
    record_id: Optional[str] = Query(default=None),
    include_excluded: bool = Query(default=False),
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    """Links any evidence coverage metric or specific record to full lineage, factor provenance, and revisions."""
    org, facility, period = _load_scope(
        db, session_obj, user, facility_id, period_id, allowed_roles=_SUPPLIER_ROLES
    )

    stmt = select(ActivityRecord).where(
        ActivityRecord.org_id == org.id,
        ActivityRecord.facility_id == facility.id,
    )
    if period is not None:
        stmt = stmt.where(ActivityRecord.period_id == period.id)
    records = list(db.scalars(stmt.order_by(ActivityRecord.created_at.desc())).all())
    records_by_id = {r.id: r for r in records}

    docs_map, batches_map = _load_documents_and_batches(db, org.id, records)
    snaps_by_period = _load_latest_snapshots_by_period(
        db, org.id, facility.id, period_id=period.id if period else None
    )
    merged_snapshot = _merge_snapshots(snaps_by_period)

    lineage_by_id: Dict[str, Dict[str, Any]] = {}
    if merged_snapshot:
        for line in (merged_snapshot.get("breakdown_json") or {}).get("line_lineage") or []:
            if isinstance(line, dict) and line.get("record_id"):
                lineage_by_id[str(line["record_id"])] = line

    selected_records: List[ActivityRecord]
    if record_id:
        rec = records_by_id.get(record_id)
        if rec is None:
            # Check if record exists in another facility/org without leaking details.
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Activity record not found in the requested facility/period scope.",
            )
        selected_records = [rec]
    elif metric:
        summary = compute_data_evidence_summary(
            records=[_record_to_dict(r) for r in records],
            documents_by_id=docs_map,
            import_batches_by_id=batches_map,
            latest_snapshot=merged_snapshot,
            period_expected_evidence=period.expected_evidence_json if period is not None else None,
            facility_expected_evidence=facility.expected_evidence_json,
            facility_id=facility.id,
            period_id=period.id if period else None,
        )
        drill_map = summary.get("drilldown_ids") or {}
        if metric not in drill_map:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unknown metric {metric!r}. Allowed: {sorted(drill_map.keys())}.",
            )
        target_ids = set(drill_map[metric])
        selected_records = [r for r in records if r.id in target_ids]
    else:
        if include_excluded:
            selected_records = records
        else:
            selected_records = [
                r
                for r in records
                if str(r.duplicate_status) not in ("exact_duplicate", "excluded", "resolved_exclude", "superseded")
                and str(r.review_status) != "excluded"
            ]

    revs_by_record: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    if selected_records:
        sel_ids = [r.id for r in selected_records]
        revs = list(
            db.scalars(
                select(ActivityRevision)
                .where(ActivityRevision.record_id.in_(sel_ids))
                .order_by(ActivityRevision.revision.asc())
            ).all()
        )
        for rv in revs:
            revs_by_record[rv.record_id].append(
                {
                    "id": rv.id,
                    "revision": rv.revision,
                    "change_reason": rv.change_reason,
                    "changed_by_user_id": rv.changed_by_user_id,
                    "changed_at": rv.changed_at.isoformat() if rv.changed_at else None,
                    "previous_snapshot": rv.previous_snapshot_json,
                    "new_snapshot": rv.new_snapshot_json,
                }
            )

    items: List[Dict[str, Any]] = []
    for r in selected_records:
        rdict = _record_to_dict(r)
        src_type, src_explicit = classify_record_source(rdict, batches_map)
        doc_info = docs_map.get(r.document_id) if r.document_id else None
        line = lineage_by_id.get(r.id)
        snap = snaps_by_period.get(r.period_id)
        calc_block: Optional[Dict[str, Any]] = None
        if line:
            calc_block = {
                "snapshot_id": line.get("snapshot_id") or (snap["id"] if snap else None),
                "formula": line.get("formula"),
                "emissions_kg": line.get("emissions_kg"),
                "emissions_tco2e": line.get("emissions_tco2e"),
                "emissions_tco2e_exact": line.get("emissions_tco2e_exact"),
                "factor": line.get("factor"),
            }

        items.append(
            {
                "record_id": r.id,
                "facility_id": r.facility_id,
                "period_id": r.period_id,
                "record_kind": str(r.record_kind),
                "activity_name": r.activity_name,
                "fuel_or_material_type": r.fuel_or_material_type,
                "source_type": src_type,
                "source_type_explicit": src_explicit,
                "entry_method": r.entry_method,
                "estimation_status": r.estimation_status or "unknown",
                "review_status": str(r.review_status),
                "duplicate_status": str(r.duplicate_status),
                "duplicate_of_record_id": r.duplicate_of_record_id,
                "linked_purchase_record_id": r.linked_purchase_record_id,
                "document_id": r.document_id,
                "document_filename": doc_info["original_filename"] if doc_info else None,
                "document_storage_status": doc_info["storage_status"] if doc_info else None,
                "import_batch_id": r.import_batch_id,
                "document_number": r.document_number,
                "issuer": r.issuer,
                "internal_ref": r.internal_ref,
                "source_page": r.source_page,
                "source_excerpt": r.source_excerpt,
                "source_note": r.source_note,
                "issue_date": r.issue_date.isoformat() if r.issue_date else None,
                "billing_period_start": r.billing_period_start.isoformat() if r.billing_period_start else None,
                "billing_period_end": r.billing_period_end.isoformat() if r.billing_period_end else None,
                "original_quantity": rdict["quantity"],
                "original_unit": r.original_unit,
                "normalised_quantity": rdict["normalised_quantity"],
                "normalised_unit": r.normalised_unit,
                "unit_conversion_note": r.unit_conversion_note,
                "amount_inr": rdict["amount_inr"],
                "voucher_type": rdict["voucher_type"],
                "calculation": calc_block,
                "approval": {
                    "approved_by_user_id": r.approved_by_user_id,
                    "approved_at": r.approved_at.isoformat() if r.approved_at else None,
                },
                "revision": r.revision,
                "revision_history": revs_by_record.get(r.id, []),
            }
        )

    return {
        "facility_id": facility.id,
        "period_id": period.id if period else None,
        "metric": metric,
        "record_id": record_id,
        "count": len(items),
        "items": items,
    }


@router.get("/alerts")
def get_evidence_alerts(
    facility_id: str = Query(..., min_length=1),
    period_id: Optional[str] = Query(default=None),
    include_resolved: bool = Query(default=True),
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    """Runs transparent statistical and completeness anomaly checks merged with persisted review states."""
    org, facility, period = _load_scope(
        db, session_obj, user, facility_id, period_id, allowed_roles=_SUPPLIER_ROLES
    )
    return _build_evidence_alerts_payload(
        db,
        org.id,
        facility.id,
        period.id if period else None,
        include_resolved,
    )


@router.post("/alerts/{alert_key}/review", dependencies=[Depends(require_csrf)])
def review_evidence_alert(
    alert_key: str,
    payload: AnomalyReviewRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    """Persists an internal review decision on an anomaly alert and writes an audit event."""
    org, facility, period = _load_scope(
        db,
        session_obj,
        user,
        payload.facility_id,
        payload.period_id,
        allowed_roles=_SUPPLIER_ROLES,
    )

    reason_clean = (payload.reason or "").strip() or None
    if payload.status in (AnomalyReviewStatus.DISMISSED.value, AnomalyReviewStatus.RESOLVED.value):
        if not reason_clean:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="A non-empty reason is required when marking an alert as resolved or dismissed.",
            )

    alerts_payload = _build_evidence_alerts_payload(
        db,
        org.id,
        facility.id,
        None,
        include_resolved=True,
    )
    matched_alert = next(
        (a for a in alerts_payload["alerts"] if a["alert_key"] == alert_key),
        None,
    )

    existing = db.scalar(
        select(AnomalyReview).where(
            AnomalyReview.org_id == org.id,
            AnomalyReview.alert_key == alert_key,
        )
    )
    if existing is not None and existing.facility_id != facility.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Alert not found in the requested facility.",
        )
    if matched_alert is None and existing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Anomaly alert not found for this facility.",
        )

    now = utc_now()
    if existing is None:
        assert matched_alert is not None
        review_row = AnomalyReview(
            org_id=org.id,
            facility_id=facility.id,
            period_id=matched_alert.get("period_id") or (period.id if period else None),
            alert_key=alert_key[:200],
            metric_type=str(matched_alert["metric_type"])[:80],
            severity=str(matched_alert["severity"]),
            status=payload.status,
            observed_value=(str(matched_alert["observed_value"])[:120] if matched_alert.get("observed_value") is not None else None),
            expected_value=(str(matched_alert["expected_value"])[:120] if matched_alert.get("expected_value") is not None else None),
            method=str(matched_alert["method"])[:120],
            evidence_ids_json=list(matched_alert.get("evidence_ids") or []),
            reason=reason_clean,
            reviewed_by_user_id=user.id,
            reviewed_at=now,
        )
        db.add(review_row)
    else:
        review_row = existing
        if matched_alert is not None:
            review_row.severity = str(matched_alert["severity"])
            review_row.observed_value = (
                str(matched_alert["observed_value"])[:120]
                if matched_alert.get("observed_value") is not None
                else None
            )
            review_row.expected_value = (
                str(matched_alert["expected_value"])[:120]
                if matched_alert.get("expected_value") is not None
                else None
            )
            review_row.evidence_ids_json = list(matched_alert.get("evidence_ids") or [])
        review_row.status = payload.status
        review_row.reason = reason_clean
        review_row.reviewed_by_user_id = user.id
        review_row.reviewed_at = now

    db.flush()

    log_audit_event(
        db,
        org_id=org.id,
        facility_id=facility.id,
        actor_user_id=user.id,
        action="evidence.anomaly_reviewed",
        entity_type="anomaly_review",
        entity_id=review_row.id,
        summary_safe=f"Anomaly alert '{alert_key}' marked as {payload.status}.",
        metadata={
            "alert_key": alert_key,
            "metric_type": review_row.metric_type,
            "severity": review_row.severity,
            "status": review_row.status,
            "period_id": review_row.period_id,
            "has_reason": bool(reason_clean),
        },
    )
    db.commit()
    db.refresh(review_row)

    return {
        "id": review_row.id,
        "org_id": review_row.org_id,
        "facility_id": review_row.facility_id,
        "period_id": review_row.period_id,
        "alert_key": review_row.alert_key,
        "metric_type": review_row.metric_type,
        "severity": str(review_row.severity),
        "review_status": str(review_row.status),
        "observed_value": review_row.observed_value,
        "expected_value": review_row.expected_value,
        "method": review_row.method,
        "evidence_ids": list(review_row.evidence_ids_json or []),
        "reason": review_row.reason,
        "reviewed_by_user_id": review_row.reviewed_by_user_id,
        "reviewed_at": review_row.reviewed_at.isoformat() if review_row.reviewed_at else None,
    }


@router.put("/expectations", dependencies=[Depends(require_csrf)])
def update_expected_evidence(
    payload: ExpectedEvidenceUpdateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    """OWNER ONLY: configures or clears expected_evidence_json on a facility or reporting period."""
    org, facility, period = _load_scope(
        db,
        session_obj,
        user,
        payload.facility_id,
        payload.period_id,
        allowed_roles=_OWNER_ONLY,
    )

    try:
        normalized = normalize_expected_evidence_config(payload.expected_evidence)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    target: Any = period if period is not None else facility
    target_type = "reporting_period" if period is not None else "facility"
    if payload.expected_version is not None:
        check_version(target, payload.expected_version)

    previous_val = target.expected_evidence_json
    target.expected_evidence_json = normalized
    target.version = int(target.version) + 1
    db.flush()

    log_audit_event(
        db,
        org_id=org.id,
        facility_id=facility.id,
        actor_user_id=user.id,
        action="evidence.expectations_updated",
        entity_type=target_type,
        entity_id=target.id,
        summary_safe=(
            f"Updated expected evidence configuration on {target_type} '{target.id}' "
            f"({'cleared' if normalized is None else str(len(normalized.get('categories', []))) + ' categories'})."
        ),
        metadata={
            "target_type": target_type,
            "period_id": period.id if period else None,
            "previously_configured": previous_val is not None,
            "configured": normalized is not None,
            "categories": normalized.get("categories", []) if normalized else [],
            "min_docs": normalized.get("min_docs") if normalized else None,
        },
    )
    db.commit()
    db.refresh(target)

    return {
        "target_type": target_type,
        "facility_id": facility.id,
        "period_id": period.id if period else None,
        "expected_evidence_configured": normalized is not None,
        "expected_evidence": target.expected_evidence_json,
        "version": target.version,
    }
