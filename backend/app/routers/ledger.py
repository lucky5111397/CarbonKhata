"""Activity ledger CRUD, revisions, resolution, Decimal calculation, lineage, CSV & TallyPrime import/export."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session as ORMSession

from ..db.base import utc_now
from ..db.models import (
    ActivityRecord,
    ActivityRevision,
    CalculationSnapshot,
    Document,
    DuplicateStatus,
    Facility,
    FactorReviewStatus,
    FactorVersion,
    ImportBatch,
    ImportBatchStatus,
    ImportSourceType,
    MemberRole,
    Organisation,
    RecordKind,
    Report,
    ReportRevision,
    ReportStatus,
    ReportingPeriod,
    ReviewStatus,
    Session as DBSession,
    TallyMapping,
    User,
    VoucherType,
)
from ..db.session import get_db
from ..models.schemas import (
    ActivityRecordCreateRequest,
    ActivityRecordOut,
    ActivityRecordUpdateRequest,
    ActivityRevisionOut,
    CsvImportCommitRequest,
    CsvImportRequest,
    RecordResolveRequest,
    TallyImportCommitRequest,
    TallyImportRequest,
    TallyMappingCreateRequest,
    TallyMappingOut,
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
from ..services.emission_engine import (
    UnitConversionError,
    calculate_ledger_emissions,
    convert_unit,
    normalize_to_base_unit,
    to_decimal,
)
from ..services.factor_registry import (
    DEMO_V1_FACTORS,
    FactorEntry,
)
from ..services.ledger_service import (
    build_duplicate_identity_key,
    detect_duplicates_and_conflicts,
    evaluate_approval_invalidation,
    export_rows_to_csv,
    format_unit_conversion_note,
    normalize_entry_method,
    normalize_estimation_status,
    parse_indian_number,
    parse_ledger_csv,
    parse_stage_subitems,
)
from ..services.tally_importer import (
    TallyImportError,
    import_accounting_csv,
    import_tally_xml,
)
from ..services.voice_parser import parse_voice_transcript


class VoiceParseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    transcript: str = Field(min_length=1, max_length=4000)
    reference_date: Optional[date] = None
    language: Optional[Literal["en", "hi", "hinglish"]] = None
    facility_id: Optional[str] = Field(default=None, max_length=64)
    period_id: Optional[str] = Field(default=None, max_length=64)

router = APIRouter(prefix="/ledger", tags=["Activity Ledger & Calculations"])

_LEDGER_ROLES = [MemberRole.OWNER, MemberRole.OPERATOR]

_KIND_MAP = {
    "electricity": RecordKind.ELECTRICITY.value,
    "grid": RecordKind.ELECTRICITY.value,
    "fuel_purchase": RecordKind.FUEL_PURCHASE.value,
    "fuel_consumption": RecordKind.FUEL_CONSUMPTION.value,
    "fuel": RecordKind.FUEL_CONSUMPTION.value,
    "material_purchase": RecordKind.MATERIAL_PURCHASE.value,
    "purchased_material": RecordKind.MATERIAL_PURCHASE.value,
    "material": RecordKind.MATERIAL_PURCHASE.value,
    "process_stage": RecordKind.PROCESS_STAGE.value,
    "waste": RecordKind.WASTE.value,
}


def _require_org_id(session_obj: DBSession) -> str:
    if not session_obj.active_org_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active organisation selected.",
        )
    return session_obj.active_org_id


def _normalize_record_kind(raw: Optional[str]) -> str:
    key = (raw or "material_purchase").strip().lower()
    return _KIND_MAP.get(key, RecordKind.MATERIAL_PURCHASE.value)


def _record_to_out(
    r: ActivityRecord,
    *,
    invalidated_report_ids: Optional[List[str]] = None,
) -> ActivityRecordOut:
    return ActivityRecordOut(
        id=r.id,
        org_id=r.org_id,
        facility_id=r.facility_id,
        period_id=r.period_id,
        import_batch_id=r.import_batch_id,
        document_id=r.document_id,
        record_kind=r.record_kind,
        is_internal_id=r.is_internal_id,
        internal_ref=r.internal_ref,
        issuer=r.issuer,
        document_type=r.document_type,
        document_number=r.document_number,
        line_number=r.line_number,
        issue_date=r.issue_date,
        billing_period_start=r.billing_period_start,
        billing_period_end=r.billing_period_end,
        financial_year=r.financial_year,
        activity_name=r.activity_name,
        fuel_or_material_type=r.fuel_or_material_type,
        quantity=float(r.quantity) if r.quantity is not None else None,
        original_unit=r.original_unit,
        normalised_quantity=float(r.normalised_quantity) if r.normalised_quantity is not None else None,
        normalised_unit=r.normalised_unit,
        amount_inr=float(r.amount_inr) if r.amount_inr is not None else None,
        voucher_type=r.voucher_type,
        source_excerpt=r.source_excerpt,
        source_page=r.source_page,
        source_note=r.source_note,
        entry_method=r.entry_method,
        unit_conversion_note=r.unit_conversion_note,
        estimation_status=r.estimation_status,
        duplicate_key=r.duplicate_key,
        duplicate_status=r.duplicate_status,
        duplicate_of_record_id=r.duplicate_of_record_id,
        linked_purchase_record_id=r.linked_purchase_record_id,
        review_status=r.review_status,
        revision=r.revision,
        version=r.version,
        approved_by_user_id=r.approved_by_user_id,
        approved_at=r.approved_at,
        notes=r.notes,
        invalidated_report_ids=list(invalidated_report_ids or []),
        created_at=r.created_at,
        updated_at=r.updated_at,
    )


def _record_snapshot(r: ActivityRecord) -> Dict[str, Any]:
    return {
        "id": r.id,
        "facility_id": r.facility_id,
        "period_id": r.period_id,
        "record_kind": r.record_kind,
        "activity_name": r.activity_name,
        "fuel_or_material_type": r.fuel_or_material_type,
        "issuer": r.issuer,
        "document_type": r.document_type,
        "document_number": r.document_number,
        "line_number": r.line_number,
        "quantity": str(r.quantity) if r.quantity is not None else None,
        "original_unit": r.original_unit,
        "normalised_quantity": str(r.normalised_quantity) if r.normalised_quantity is not None else None,
        "normalised_unit": r.normalised_unit,
        "amount_inr": str(r.amount_inr) if r.amount_inr is not None else None,
        "voucher_type": r.voucher_type,
        "entry_method": r.entry_method,
        "unit_conversion_note": r.unit_conversion_note,
        "estimation_status": r.estimation_status,
        "duplicate_status": r.duplicate_status,
        "review_status": r.review_status,
        "linked_purchase_record_id": r.linked_purchase_record_id,
        "version": r.version,
    }


def _record_to_engine_dict(
    r: ActivityRecord,
    *,
    covered_by_consumption_map: Dict[str, str],
    factor_version_tag: Optional[str] = None,
    period_label: Optional[str] = None,
) -> Dict[str, Any]:
    return {
        "id": r.id,
        "org_id": r.org_id,
        "facility_id": r.facility_id,
        "period_id": period_label or r.period_id,
        "period": period_label or r.period_id,
        "record_kind": str(r.record_kind),
        "activity_type": r.fuel_or_material_type or r.activity_name,
        "activity_name": r.activity_name,
        "fuel_or_material_type": r.fuel_or_material_type,
        "activity": r.activity_name,
        "issuer": r.issuer or "",
        "document_type": r.document_type or "",
        "document_number": r.document_number or "",
        "line_number": r.line_number,
        "quantity": str(r.quantity) if r.quantity is not None else None,
        "unit": r.original_unit or "",
        "amount_inr": str(r.amount_inr) if r.amount_inr is not None else None,
        "duplicate_status": str(r.duplicate_status),
        "review_status": str(r.review_status),
        "is_excluded": str(r.duplicate_status) == DuplicateStatus.EXCLUDED.value,
        "linked_consumption_id": covered_by_consumption_map.get(r.id),
        "is_credit_adjustment": str(r.voucher_type) in (VoucherType.CREDIT_NOTE.value, VoucherType.RETURN.value),
        "document_id": r.document_id,
        "source_page": r.source_page,
        "source_excerpt": r.source_excerpt,
        "entry_method": r.entry_method,
        "unit_conversion_note": r.unit_conversion_note,
        "estimation_status": r.estimation_status,
        "activity_date": r.issue_date.isoformat() if r.issue_date else None,
        "factor_version_tag": factor_version_tag,
        "is_demo": bool(factor_version_tag == "Demo v1"),
    }


def _load_org_factors(db: ORMSession, org: Organisation) -> tuple[List[FactorEntry], Optional[str]]:
    # Strictly load APPROVED factors only — draft and retired factors must NEVER shadow approved factors.
    db_rows = list(
        db.scalars(
            select(FactorVersion).where(
                or_(FactorVersion.org_id == org.id, FactorVersion.org_id.is_(None)),
                FactorVersion.review_status == FactorReviewStatus.APPROVED.value,
            )
        ).all()
    )
    entries: List[FactorEntry] = []
    for row in db_rows:
        eff_val = Decimal(str(row.value))
        eff_unit = row.unit
        eff_notes = ""
        try:
            mult, base_unit = convert_unit(Decimal("1"), row.unit)
            if mult > Decimal("0") and base_unit != row.unit:
                eff_val = eff_val / mult
                eff_unit = base_unit
                eff_notes = f"Converted from {row.value} per {row.unit} to {eff_val} per {base_unit}."
        except UnitConversionError:
            pass
        entries.append(
            FactorEntry(
                code=row.code,
                activity=row.activity,
                scope=int(row.scope),
                category=row.category,
                geography=row.geography,
                unit=eff_unit,
                year=int(row.year),
                value=eff_val,
                ghg_basis=row.ghg_basis,
                publication=row.publication,
                source_citation=row.source_citation,
                source_url=row.source_url,
                effective_from=row.effective_from.isoformat() if row.effective_from else None,
                effective_to=row.effective_to.isoformat() if row.effective_to else None,
                version_tag=row.version_tag,
                is_illustrative=bool(row.is_illustrative),
                review_status=str(row.review_status),
                notes=eff_notes,
                page_or_table=row.page_or_table,
                original_unit=row.original_unit or row.unit,
                conversion_factor=(
                    Decimal(str(row.conversion_factor))
                    if row.conversion_factor is not None
                    else None
                ),
                conversion_note=row.conversion_note or (eff_notes or None),
                methodology=row.methodology,
                verification_state=row.verification_state or (
                    "illustrative" if row.is_illustrative else "org_custom"
                ),
                biogenic_co2_memo_per_unit=(
                    Decimal(str(row.biogenic_co2_memo_per_unit))
                    if row.biogenic_co2_memo_per_unit is not None
                    else None
                ),
            )
        )
    if org.is_demo_sandbox:
        # Ensure Demo v1 factors are present strictly for the isolated sandbox org.
        existing_codes = {e.code for e in entries}
        for df in DEMO_V1_FACTORS:
            if df.code not in existing_codes:
                entries.append(df)
        return entries, "Demo v1"
    # Real organisations MUST NOT silently receive unverified/illustrative preset factors.
    # Owners may inspect reference factors via GET /api/factors and explicitly adopt/import verified factors.
    return entries, None


def _normalize_qty_pair(
    quantity: Optional[float],
    original_unit: Optional[str],
) -> tuple[Optional[Decimal], Optional[Decimal], Optional[str]]:
    if quantity is None:
        return None, None, original_unit
    qty_dec = Decimal(str(quantity))
    if not original_unit:
        return qty_dec, qty_dec, None
    try:
        norm_qty, norm_unit = normalize_to_base_unit(qty_dec, original_unit)
        return qty_dec, norm_qty, norm_unit
    except UnitConversionError:
        return qty_dec, None, original_unit


def _get_authorised_record(
    record_id: str,
    session_obj: DBSession,
    user: User,
    db: ORMSession,
) -> ActivityRecord:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=_LEDGER_ROLES)
    rec = db.scalar(
        select(ActivityRecord).where(ActivityRecord.id == record_id, ActivityRecord.org_id == org_id)
    )
    if rec is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Activity record not found.")
    assert_facility_access(session_obj, org_id, rec.facility_id, user, db)
    return rec


def _invalidate_reports_for_period(
    db: ORMSession,
    *,
    org_id: str,
    facility_id: str,
    period_id: str,
    reason: str,
    actor_user_id: str,
    audit_action: str = "report.invalidated_by_record_change",
) -> List[str]:
    reports = list(
        db.scalars(
            select(Report).where(
                Report.org_id == org_id,
                Report.facility_id == facility_id,
                Report.period_id == period_id,
                Report.status.in_(
                    [
                        ReportStatus.READY_FOR_APPROVAL.value,
                        ReportStatus.APPROVED.value,
                        ReportStatus.SHARED.value,
                    ]
                ),
            )
        ).all()
    )
    invalidated: List[str] = []
    for r in reports:
        r.status = ReportStatus.REVIEW_REQUIRED.value
        r.version += 1
        latest_rev = db.scalar(
            select(ReportRevision)
            .where(ReportRevision.report_id == r.id)
            .order_by(ReportRevision.revision.desc())
        )
        if latest_rev is not None:
            latest_rev.invalidated_reason = reason
        invalidated.append(r.id)
        log_audit_event(
            db,
            action=audit_action,
            entity_type="report",
            entity_id=r.id,
            org_id=org_id,
            facility_id=facility_id,
            actor_user_id=actor_user_id,
            summary_safe="Ready/approved/shared report moved to review_required after record change.",
            metadata={"invalidated_reason": reason},
        )
    return invalidated


def _invalidate_linked_reports(
    db: ORMSession,
    *,
    org_id: str,
    facility_id: str,
    period_id: str,
    previous_snapshot: Dict[str, Any],
    new_snapshot: Dict[str, Any],
    actor_user_id: str,
) -> List[str]:
    reports = list(
        db.scalars(
            select(Report).where(
                Report.org_id == org_id,
                Report.facility_id == facility_id,
                Report.period_id == period_id,
                Report.status.in_(
                    [
                        ReportStatus.READY_FOR_APPROVAL.value,
                        ReportStatus.APPROVED.value,
                        ReportStatus.SHARED.value,
                    ]
                ),
            )
        ).all()
    )
    if not reports:
        return []
    rep_dicts = [{"id": r.id, "status": r.status} for r in reports]
    result = evaluate_approval_invalidation(previous_snapshot, new_snapshot, rep_dicts)
    items = result.get("reports_to_invalidate") or []
    if not result.get("is_material_change") or not items:
        return []

    reason_by_id = {
        str(item["report_id"]): str(item.get("invalidated_reason") or "Underlying ledger record changed.")
        for item in items
        if item.get("report_id")
    }
    invalidated: List[str] = []
    for r in reports:
        if r.id not in reason_by_id:
            continue
        reason = reason_by_id[r.id]
        r.status = ReportStatus.REVIEW_REQUIRED.value
        r.version += 1
        latest_rev = db.scalar(
            select(ReportRevision)
            .where(ReportRevision.report_id == r.id)
            .order_by(ReportRevision.revision.desc())
        )
        if latest_rev is not None:
            latest_rev.invalidated_reason = reason
        invalidated.append(r.id)
        log_audit_event(
            db,
            action="report.invalidated_by_record_change",
            entity_type="report",
            entity_id=r.id,
            org_id=org_id,
            facility_id=facility_id,
            actor_user_id=actor_user_id,
            summary_safe="Ready/approved/shared report moved to review_required after record change.",
            metadata={"invalidated_reason": reason},
        )
    return invalidated


# ---------------------------------------------------------------------------
# Record CRUD, revision history, and resolution
# ---------------------------------------------------------------------------


@router.get("/records", response_model=List[ActivityRecordOut])
def list_records(
    facility_id: Optional[str] = Query(default=None),
    period_id: Optional[str] = Query(default=None),
    record_kind: Optional[str] = Query(default=None),
    review_status: Optional[str] = Query(default=None),
    duplicate_status: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> List[ActivityRecordOut]:
    org_id = _require_org_id(session_obj)
    membership = assert_org_access(db, user, org_id, allowed_roles=_LEDGER_ROLES)

    stmt = select(ActivityRecord).where(ActivityRecord.org_id == org_id)
    if facility_id:
        assert_facility_access(session_obj, org_id, facility_id, user, db)
        stmt = stmt.where(ActivityRecord.facility_id == facility_id)
    elif membership.role == MemberRole.OPERATOR.value:
        allowed = list(membership.facility_scope_json or [])
        if not allowed:
            return []
        stmt = stmt.where(ActivityRecord.facility_id.in_(allowed))

    if period_id:
        stmt = stmt.where(ActivityRecord.period_id == period_id)
    if record_kind:
        stmt = stmt.where(ActivityRecord.record_kind == record_kind)
    if review_status:
        stmt = stmt.where(ActivityRecord.review_status == review_status)
    if duplicate_status:
        stmt = stmt.where(ActivityRecord.duplicate_status == duplicate_status)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                ActivityRecord.activity_name.ilike(pattern),
                ActivityRecord.issuer.ilike(pattern),
                ActivityRecord.document_number.ilike(pattern),
                ActivityRecord.fuel_or_material_type.ilike(pattern),
            )
        )

    rows = list(db.scalars(stmt.order_by(ActivityRecord.created_at.desc())).all())
    return [_record_to_out(r) for r in rows]


@router.post("/records", response_model=ActivityRecordOut, status_code=status.HTTP_201_CREATED)
def create_record(
    payload: ActivityRecordCreateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> ActivityRecordOut:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=_LEDGER_ROLES)
    assert_facility_access(session_obj, org_id, payload.facility_id, user, db)

    period = db.scalar(
        select(ReportingPeriod).where(
            ReportingPeriod.id == payload.period_id,
            ReportingPeriod.org_id == org_id,
            ReportingPeriod.facility_id == payload.facility_id,
        )
    )
    if period is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Reporting period not found for target facility.",
        )

    if payload.document_id:
        doc = db.scalar(
            select(Document).where(Document.id == payload.document_id, Document.org_id == org_id)
        )
        if doc is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Linked document not found.")

    if payload.linked_purchase_record_id:
        linked = db.scalar(
            select(ActivityRecord).where(
                ActivityRecord.id == payload.linked_purchase_record_id,
                ActivityRecord.org_id == org_id,
            )
        )
        if linked is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Linked purchase record not found.")
        if linked.facility_id != payload.facility_id or linked.period_id != payload.period_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Linked purchase record must belong to the same facility and reporting period.",
            )
        if (
            payload.record_kind != RecordKind.FUEL_CONSUMPTION.value
            or linked.record_kind != RecordKind.FUEL_PURCHASE.value
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="linked_purchase_record_id requires a fuel_consumption record linked to a fuel_purchase record.",
            )

    qty_dec, norm_qty, norm_unit = _normalize_qty_pair(payload.quantity, payload.original_unit)
    dup_key = build_duplicate_identity_key(
        org_id,
        payload.facility_id,
        payload.issuer or "",
        payload.document_type or "",
        payload.document_number or "",
        payload.line_number,
        period.label,
    )

    existing_rows = list(
        db.scalars(
            select(ActivityRecord).where(
                ActivityRecord.org_id == org_id,
                ActivityRecord.facility_id == payload.facility_id,
                ActivityRecord.period_id == payload.period_id,
                ActivityRecord.duplicate_status != DuplicateStatus.EXCLUDED.value,
            )
        ).all()
    )
    existing_dicts = [
        _record_to_engine_dict(r, covered_by_consumption_map={}, period_label=period.label)
        for r in existing_rows
    ]
    incoming_dict = {
        "id": "new",
        "org_id": org_id,
        "facility_id": payload.facility_id,
        "period_id": period.label,
        "issuer": payload.issuer or "",
        "document_type": payload.document_type or "",
        "document_number": payload.document_number or "",
        "line_number": payload.line_number,
        "activity_type": payload.fuel_or_material_type or payload.activity_name,
        "quantity": str(qty_dec) if qty_dec is not None else None,
        "unit": payload.original_unit or "",
        "activity_date": payload.issue_date.isoformat() if payload.issue_date else None,
    }
    dup_check = detect_duplicates_and_conflicts([incoming_dict], existing_dicts)
    outcome = dup_check["results"][0]
    for conflict_id in dup_check.get("affected_existing_conflict_ids") or []:
        other = db.scalar(
            select(ActivityRecord).where(
                ActivityRecord.id == conflict_id,
                ActivityRecord.org_id == org_id,
            )
        )
        if other is not None:
            other.duplicate_status = DuplicateStatus.CONFLICT.value
            other.review_status = ReviewStatus.CONFLICT.value
            other.version += 1
    dup_status = outcome["duplicate_status"]
    matched_id = outcome["matched_record_id"] or None
    if dup_status == DuplicateStatus.EXACT_DUPLICATE.value:
        rev_status = ReviewStatus.EXCLUDED.value
    elif dup_status == DuplicateStatus.CONFLICT.value:
        rev_status = ReviewStatus.CONFLICT.value
    elif dup_status == DuplicateStatus.NEAR_DUPLICATE.value:
        rev_status = ReviewStatus.NEEDS_REVIEW.value
    else:
        rev_status = ReviewStatus.DRAFT.value

    if payload.quantity is not None and not Decimal(str(payload.quantity)).is_finite():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="quantity must be a finite non-negative number.",
        )
    if payload.amount_inr is not None and not Decimal(str(payload.amount_inr)).is_finite():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="amount_inr must be a finite non-negative number.",
        )
    entry_method = normalize_entry_method(
        payload.entry_method,
        default="document_extraction" if payload.document_id else "manual",
    )
    est_status = normalize_estimation_status(payload.estimation_status, default="unknown")
    conv_note = payload.unit_conversion_note or format_unit_conversion_note(
        qty_dec, payload.original_unit, norm_qty, norm_unit
    )
    rec_notes = payload.notes
    if qty_dec is None and payload.amount_inr is not None and not rec_notes:
        rec_notes = "Flagged needs_physical_quantity: rupee amount alone cannot establish physical quantity."

    record = ActivityRecord(
        org_id=org_id,
        facility_id=payload.facility_id,
        period_id=payload.period_id,
        document_id=payload.document_id,
        record_kind=payload.record_kind,
        is_internal_id=payload.is_internal_id or not bool(payload.document_number),
        internal_ref=payload.internal_ref,
        issuer=payload.issuer,
        document_type=payload.document_type,
        document_number=payload.document_number,
        line_number=payload.line_number,
        issue_date=payload.issue_date,
        billing_period_start=payload.billing_period_start,
        billing_period_end=payload.billing_period_end,
        financial_year=payload.financial_year,
        activity_name=payload.activity_name.strip(),
        fuel_or_material_type=payload.fuel_or_material_type,
        quantity=qty_dec,
        original_unit=payload.original_unit,
        normalised_quantity=norm_qty,
        normalised_unit=norm_unit,
        amount_inr=Decimal(str(payload.amount_inr)) if payload.amount_inr is not None else None,
        voucher_type=payload.voucher_type,
        source_excerpt=payload.source_excerpt,
        source_page=payload.source_page,
        source_note=payload.source_note,
        entry_method=entry_method,
        unit_conversion_note=conv_note,
        estimation_status=est_status,
        duplicate_key=dup_key,
        duplicate_status=dup_status,
        duplicate_of_record_id=matched_id,
        linked_purchase_record_id=payload.linked_purchase_record_id,
        review_status=rev_status,
        revision=1,
        version=1,
        created_by_user_id=user.id,
        notes=rec_notes,
    )
    db.add(record)
    db.flush()

    db.add(
        ActivityRevision(
            record_id=record.id,
            revision=1,
            previous_snapshot_json=None,
            new_snapshot_json=_record_snapshot(record),
            change_reason="Created ledger record",
            changed_by_user_id=user.id,
        )
    )
    invalidated_reports: List[str] = []
    if dup_status != DuplicateStatus.EXACT_DUPLICATE.value:
        reason = (
            "Conflicting ledger record created; recalculation and re-approval required."
            if dup_status == DuplicateStatus.CONFLICT.value
            else "New active ledger record created; recalculation and re-approval required."
        )
        invalidated_reports = _invalidate_reports_for_period(
            db,
            org_id=org_id,
            facility_id=payload.facility_id,
            period_id=payload.period_id,
            reason=reason,
            actor_user_id=user.id,
        )

    log_audit_event(
        db,
        action="ledger.record_created",
        entity_type="activity_record",
        entity_id=record.id,
        org_id=org_id,
        facility_id=payload.facility_id,
        actor_user_id=user.id,
        summary_safe="Activity ledger record created.",
        metadata={
            "record_kind": record.record_kind,
            "duplicate_status": record.duplicate_status,
            "invalidated_reports": invalidated_reports,
        },
    )
    db.commit()
    db.refresh(record)
    return _record_to_out(record, invalidated_report_ids=invalidated_reports)


@router.get("/records/{record_id}", response_model=ActivityRecordOut)
def get_record(
    record_id: str,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> ActivityRecordOut:
    return _record_to_out(_get_authorised_record(record_id, session_obj, user, db))


@router.patch("/records/{record_id}", response_model=ActivityRecordOut)
def update_record(
    record_id: str,
    payload: ActivityRecordUpdateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> ActivityRecordOut:
    rec = _get_authorised_record(record_id, session_obj, user, db)
    check_version(rec, payload.version)
    prev_snapshot = _record_snapshot(rec)

    if payload.record_kind is not None:
        rec.record_kind = payload.record_kind
    if payload.activity_name is not None:
        rec.activity_name = payload.activity_name.strip()
    if payload.fuel_or_material_type is not None:
        rec.fuel_or_material_type = payload.fuel_or_material_type
    if payload.issuer is not None:
        rec.issuer = payload.issuer
    if payload.document_type is not None:
        rec.document_type = payload.document_type
    if payload.document_number is not None:
        rec.document_number = payload.document_number
    if payload.line_number is not None:
        rec.line_number = payload.line_number
    if payload.issue_date is not None:
        rec.issue_date = payload.issue_date
    if payload.billing_period_start is not None:
        rec.billing_period_start = payload.billing_period_start
    if payload.billing_period_end is not None:
        rec.billing_period_end = payload.billing_period_end
    if payload.financial_year is not None:
        rec.financial_year = payload.financial_year
    if payload.voucher_type is not None:
        rec.voucher_type = payload.voucher_type
    if payload.notes is not None:
        rec.notes = payload.notes
    if payload.amount_inr is not None:
        rec.amount_inr = Decimal(str(payload.amount_inr))
    if payload.review_status is not None:
        if payload.review_status == ReviewStatus.APPROVED.value:
            membership = assert_org_access(db, user, rec.org_id, allowed_roles=_LEDGER_ROLES)
            if membership.role != MemberRole.OWNER.value:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Only an organisation owner may mark a record approved.",
                )
            rec.approved_by_user_id = user.id
            rec.approved_at = utc_now()
        rec.review_status = payload.review_status

    if "entry_method" in payload.model_fields_set and payload.entry_method is not None:
        rec.entry_method = normalize_entry_method(payload.entry_method, default=rec.entry_method or "manual")
    if "estimation_status" in payload.model_fields_set and payload.estimation_status is not None:
        rec.estimation_status = normalize_estimation_status(payload.estimation_status, default="unknown")
    if "unit_conversion_note" in payload.model_fields_set:
        rec.unit_conversion_note = payload.unit_conversion_note
    if "quantity" in payload.model_fields_set or "original_unit" in payload.model_fields_set:
        new_qty = payload.quantity if "quantity" in payload.model_fields_set else (
            float(rec.quantity) if rec.quantity is not None else None
        )
        new_unit = payload.original_unit if "original_unit" in payload.model_fields_set else rec.original_unit
        qty_dec, norm_qty, norm_unit = _normalize_qty_pair(new_qty, new_unit)
        rec.quantity = qty_dec
        rec.original_unit = new_unit
        rec.normalised_quantity = norm_qty
        rec.normalised_unit = norm_unit
        if "unit_conversion_note" not in payload.model_fields_set:
            rec.unit_conversion_note = format_unit_conversion_note(qty_dec, new_unit, norm_qty, norm_unit)

    period = db.get(ReportingPeriod, rec.period_id)
    rec.duplicate_key = build_duplicate_identity_key(
        rec.org_id,
        rec.facility_id,
        rec.issuer or "",
        rec.document_type or "",
        rec.document_number or "",
        rec.line_number,
        period.label if period else rec.period_id,
    )

    # Re-run duplicate/conflict check against siblings when identity, quantity, or unit changes.
    material_changed = any(
        field in payload.model_fields_set
        for field in (
            "quantity",
            "original_unit",
            "issuer",
            "document_type",
            "document_number",
            "line_number",
        )
    )
    if material_changed and rec.duplicate_status != DuplicateStatus.EXCLUDED.value:
        siblings = list(
            db.scalars(
                select(ActivityRecord).where(
                    ActivityRecord.org_id == rec.org_id,
                    ActivityRecord.facility_id == rec.facility_id,
                    ActivityRecord.period_id == rec.period_id,
                    ActivityRecord.id != rec.id,
                )
            ).all()
        )
        # Include excluded exact_duplicate siblings when re-checking edited copies for conflict!
        active_siblings = [
            s
            for s in siblings
            if s.duplicate_key == rec.duplicate_key
            or s.duplicate_status != DuplicateStatus.EXCLUDED.value
        ]
        if active_siblings:
            dup_check = detect_duplicates_and_conflicts(
                [
                    {
                        "id": rec.id,
                        "org_id": rec.org_id,
                        "facility_id": rec.facility_id,
                        "period_id": period.label if period else rec.period_id,
                        "issuer": rec.issuer or "",
                        "document_type": rec.document_type or "",
                        "document_number": rec.document_number or "",
                        "line_number": rec.line_number,
                        "activity_type": rec.fuel_or_material_type or rec.activity_name,
                        "quantity": str(rec.quantity) if rec.quantity is not None else None,
                        "unit": rec.original_unit or "",
                        "activity_date": rec.issue_date.isoformat() if rec.issue_date else None,
                    }
                ],
                [
                    _record_to_engine_dict(
                        s,
                        covered_by_consumption_map={},
                        period_label=period.label if period else s.period_id,
                    )
                    for s in active_siblings
                ],
            )
            outcome = dup_check["results"][0]
            if outcome["duplicate_status"] == DuplicateStatus.CONFLICT.value:
                rec.duplicate_status = DuplicateStatus.CONFLICT.value
                rec.review_status = ReviewStatus.CONFLICT.value
                rec.duplicate_of_record_id = outcome.get("matched_record_id") or None
                for conflict_id in dup_check.get("affected_existing_conflict_ids") or []:
                    other = db.scalar(
                        select(ActivityRecord).where(
                            ActivityRecord.id == conflict_id,
                            ActivityRecord.org_id == rec.org_id,
                        )
                    )
                    if other is not None:
                        other.duplicate_status = DuplicateStatus.CONFLICT.value
                        other.review_status = ReviewStatus.CONFLICT.value
                        other.version += 1
            elif outcome["duplicate_status"] == DuplicateStatus.EXACT_DUPLICATE.value:
                rec.duplicate_status = DuplicateStatus.EXACT_DUPLICATE.value
                rec.review_status = ReviewStatus.EXCLUDED.value
                rec.duplicate_of_record_id = outcome.get("matched_record_id") or None
    elif (
        material_changed
        and rec.duplicate_status
        in (DuplicateStatus.EXCLUDED.value, DuplicateStatus.EXACT_DUPLICATE.value)
        and rec.duplicate_of_record_id
    ):
        # Editing an excluded exact_duplicate copy to a differing quantity raises a conflict!
        primary = db.scalar(
            select(ActivityRecord).where(
                ActivityRecord.id == rec.duplicate_of_record_id,
                ActivityRecord.org_id == rec.org_id,
            )
        )
        if primary is not None:
            dup_check = detect_duplicates_and_conflicts(
                [
                    {
                        "id": rec.id,
                        "org_id": rec.org_id,
                        "facility_id": rec.facility_id,
                        "period_id": period.label if period else rec.period_id,
                        "issuer": rec.issuer or "",
                        "document_type": rec.document_type or "",
                        "document_number": rec.document_number or "",
                        "line_number": rec.line_number,
                        "activity_type": rec.fuel_or_material_type or rec.activity_name,
                        "quantity": str(rec.quantity) if rec.quantity is not None else None,
                        "unit": rec.original_unit or "",
                        "activity_date": rec.issue_date.isoformat() if rec.issue_date else None,
                    }
                ],
                [_record_to_engine_dict(primary, covered_by_consumption_map={}, period_label=period.label if period else primary.period_id)],
            )
            outcome = dup_check["results"][0]
            if outcome["duplicate_status"] == DuplicateStatus.CONFLICT.value:
                rec.duplicate_status = DuplicateStatus.CONFLICT.value
                rec.review_status = ReviewStatus.CONFLICT.value
                primary.duplicate_status = DuplicateStatus.CONFLICT.value
                primary.review_status = ReviewStatus.CONFLICT.value
                primary.version += 1

    rec.revision += 1
    rec.version += 1
    new_snapshot = _record_snapshot(rec)

    db.add(
        ActivityRevision(
            record_id=rec.id,
            revision=rec.revision,
            previous_snapshot_json=prev_snapshot,
            new_snapshot_json=new_snapshot,
            change_reason=payload.change_reason or "manual_edit",
            changed_by_user_id=user.id,
        )
    )
    invalidated_reports = _invalidate_linked_reports(
        db,
        org_id=rec.org_id,
        facility_id=rec.facility_id,
        period_id=rec.period_id,
        previous_snapshot=prev_snapshot,
        new_snapshot=new_snapshot,
        actor_user_id=user.id,
    )
    log_audit_event(
        db,
        action="ledger.record_updated",
        entity_type="activity_record",
        entity_id=rec.id,
        org_id=rec.org_id,
        facility_id=rec.facility_id,
        actor_user_id=user.id,
        summary_safe="Activity ledger record updated.",
        metadata={
            "revision": rec.revision,
            "invalidated_reports": invalidated_reports,
        },
    )
    db.commit()
    db.refresh(rec)
    return _record_to_out(rec, invalidated_report_ids=invalidated_reports)


@router.delete("/records/{record_id}")
def delete_record(
    record_id: str,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> dict:
    rec = _get_authorised_record(record_id, session_obj, user, db)
    prev_snapshot = _record_snapshot(rec)
    invalidated_reports: List[str] = []

    # Preserve evidence trail via soft exclusion for approved/non-draft records; delete drafts directly.
    if rec.review_status == ReviewStatus.DRAFT.value:
        was_non_excluded = rec.duplicate_status != DuplicateStatus.EXCLUDED.value and rec.duplicate_status != DuplicateStatus.EXACT_DUPLICATE.value
        org_id_del, fac_id_del, per_id_del = rec.org_id, rec.facility_id, rec.period_id
        db.delete(rec)
        if was_non_excluded:
            invalidated_reports = _invalidate_reports_for_period(
                db,
                org_id=org_id_del,
                facility_id=fac_id_del,
                period_id=per_id_del,
                reason="Active ledger record deleted; recalculation and re-approval required.",
                actor_user_id=user.id,
            )
        action = "ledger.draft_deleted"
        mode = "deleted"
    else:
        rec.duplicate_status = DuplicateStatus.EXCLUDED.value
        rec.review_status = ReviewStatus.EXCLUDED.value
        rec.revision += 1
        rec.version += 1
        new_snapshot = _record_snapshot(rec)
        db.add(
            ActivityRevision(
                record_id=rec.id,
                revision=rec.revision,
                previous_snapshot_json=prev_snapshot,
                new_snapshot_json=new_snapshot,
                change_reason="Excluded via delete action (audit trail preserved)",
                changed_by_user_id=user.id,
            )
        )
        invalidated_reports = _invalidate_linked_reports(
            db,
            org_id=rec.org_id,
            facility_id=rec.facility_id,
            period_id=rec.period_id,
            previous_snapshot=prev_snapshot,
            new_snapshot=new_snapshot,
            actor_user_id=user.id,
        )
        action = "ledger.record_excluded"
        mode = "excluded"

    log_audit_event(
        db,
        action=action,
        entity_type="activity_record",
        entity_id=record_id,
        org_id=rec.org_id,
        facility_id=rec.facility_id,
        actor_user_id=user.id,
        summary_safe=f"Activity ledger record {mode}.",
        metadata={"invalidated_reports": invalidated_reports},
    )
    db.commit()
    return {"status": mode, "id": record_id, "invalidated_report_ids": invalidated_reports}


@router.post("/records/{record_id}/resolve", response_model=ActivityRecordOut)
def resolve_record(
    record_id: str,
    payload: RecordResolveRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> ActivityRecordOut:
    rec = _get_authorised_record(record_id, session_obj, user, db)
    check_version(rec, payload.version)
    prev_snapshot = _record_snapshot(rec)

    res = payload.resolution
    reason_text = (payload.reason or payload.note or "manual_resolution").strip() or "manual_resolution"
    pref_qty = payload.preferred_quantity if payload.preferred_quantity is not None else payload.quantity
    pref_unit = payload.preferred_unit if payload.preferred_unit is not None else payload.unit
    invalidated_reports: List[str] = []

    def _apply_qty_unit(target_rec: ActivityRecord, qty_val: Optional[float], unit_val: Optional[str]) -> None:
        if qty_val is None and unit_val is None:
            return
        new_qty = qty_val if qty_val is not None else (
            float(target_rec.quantity) if target_rec.quantity is not None else None
        )
        new_unit = (unit_val.strip() if isinstance(unit_val, str) and unit_val.strip() else target_rec.original_unit)
        if new_qty is not None:
            qty_dec = Decimal(str(new_qty))
            if not qty_dec.is_finite() or qty_dec < Decimal("0"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="preferred_quantity must be a finite non-negative number.",
                )
            if new_unit:
                try:
                    norm_qty, norm_unit = normalize_to_base_unit(qty_dec, new_unit)
                except UnitConversionError as exc:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Unsupported preferred_unit '{new_unit}': {exc.reason}",
                    )
            else:
                norm_qty, norm_unit = qty_dec, None
            target_rec.quantity = qty_dec
            target_rec.original_unit = new_unit
            target_rec.normalised_quantity = norm_qty
            target_rec.normalised_unit = norm_unit
            target_rec.unit_conversion_note = format_unit_conversion_note(
                qty_dec, new_unit, norm_qty, norm_unit
            )
        elif new_unit is not None:
            target_rec.original_unit = new_unit
            target_rec.normalised_unit = new_unit

    def _find_conflict_siblings(primary: ActivityRecord, explicit_target_id: Optional[str]) -> List[ActivityRecord]:
        siblings: List[ActivityRecord] = []
        seen_ids: set[str] = {primary.id}
        if explicit_target_id:
            other = db.scalar(
                select(ActivityRecord).where(
                    ActivityRecord.id == explicit_target_id,
                    ActivityRecord.org_id == primary.org_id,
                )
            )
            if other is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Target conflict record not found.",
                )
            if other.facility_id != primary.facility_id or other.period_id != primary.period_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Target conflict record must belong to the same facility and period.",
                )
            if other.id not in seen_ids:
                siblings.append(other)
                seen_ids.add(other.id)
        if primary.duplicate_of_record_id and primary.duplicate_of_record_id not in seen_ids:
            ref = db.scalar(
                select(ActivityRecord).where(
                    ActivityRecord.id == primary.duplicate_of_record_id,
                    ActivityRecord.org_id == primary.org_id,
                )
            )
            if ref is not None and ref.duplicate_status == DuplicateStatus.CONFLICT.value:
                siblings.append(ref)
                seen_ids.add(ref.id)
        if primary.duplicate_key:
            key_matches = list(
                db.scalars(
                    select(ActivityRecord).where(
                        ActivityRecord.org_id == primary.org_id,
                        ActivityRecord.facility_id == primary.facility_id,
                        ActivityRecord.period_id == primary.period_id,
                        ActivityRecord.duplicate_key == primary.duplicate_key,
                        ActivityRecord.duplicate_status == DuplicateStatus.CONFLICT.value,
                    )
                ).all()
            )
            for km in key_matches:
                if km.id not in seen_ids:
                    siblings.append(km)
                    seen_ids.add(km.id)
        return siblings

    extra_changed_records: List[tuple[ActivityRecord, Dict[str, Any]]] = []

    if res == "exclude_duplicate":
        rec.duplicate_status = DuplicateStatus.EXCLUDED.value
        rec.review_status = ReviewStatus.EXCLUDED.value
    elif res == "keep_unique":
        rec.duplicate_status = DuplicateStatus.UNIQUE.value
        if rec.review_status in (ReviewStatus.CONFLICT.value, ReviewStatus.EXCLUDED.value):
            rec.review_status = ReviewStatus.NEEDS_REVIEW.value
    elif res in ("resolve_conflict_keep_current", "resolve_conflict_with_quantity"):
        if res == "resolve_conflict_with_quantity" and pref_qty is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="preferred_quantity is required for resolve_conflict_with_quantity.",
            )
        _apply_qty_unit(rec, pref_qty, pref_unit)
        rec.duplicate_status = DuplicateStatus.UNIQUE.value
        rec.review_status = ReviewStatus.NEEDS_REVIEW.value
        siblings = _find_conflict_siblings(rec, payload.target_record_id)
        for other in siblings:
            other_prev = _record_snapshot(other)
            other.duplicate_status = DuplicateStatus.EXCLUDED.value
            other.review_status = ReviewStatus.EXCLUDED.value
            other.duplicate_of_record_id = rec.id
            other.revision += 1
            other.version += 1
            extra_changed_records.append((other, other_prev))
    elif res == "resolve_conflict_keep_other":
        siblings = _find_conflict_siblings(rec, payload.target_record_id)
        if not siblings:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No conflicting sibling record found to keep.",
            )
        keeper = siblings[0]
        keeper_prev = _record_snapshot(keeper)
        _apply_qty_unit(keeper, pref_qty, pref_unit)
        keeper.duplicate_status = DuplicateStatus.UNIQUE.value
        keeper.review_status = ReviewStatus.NEEDS_REVIEW.value
        keeper.revision += 1
        keeper.version += 1
        extra_changed_records.append((keeper, keeper_prev))
        for other in siblings[1:]:
            other_prev = _record_snapshot(other)
            other.duplicate_status = DuplicateStatus.EXCLUDED.value
            other.review_status = ReviewStatus.EXCLUDED.value
            other.duplicate_of_record_id = keeper.id
            other.revision += 1
            other.version += 1
            extra_changed_records.append((other, other_prev))
        rec.duplicate_status = DuplicateStatus.EXCLUDED.value
        rec.review_status = ReviewStatus.EXCLUDED.value
        rec.duplicate_of_record_id = keeper.id
    elif res == "link_consumption_to_purchase":
        link_target_id = payload.target_record_id or payload.linked_purchase_record_id
        if not link_target_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="target_record_id is required to link fuel consumption and fuel purchase.",
            )
        if link_target_id == rec.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot link a record to itself.",
            )
        target = db.scalar(
            select(ActivityRecord).where(
                ActivityRecord.id == link_target_id,
                ActivityRecord.org_id == rec.org_id,
            )
        )
        if target is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target fuel record not found in this organisation.",
            )
        if target.facility_id != rec.facility_id or target.period_id != rec.period_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Linked fuel purchase and consumption records must belong to the same facility and reporting period.",
            )
        # Always persist fuel_consumption.linked_purchase_record_id = fuel_purchase.id regardless of trigger direction.
        if (
            rec.record_kind == RecordKind.FUEL_CONSUMPTION.value
            and target.record_kind == RecordKind.FUEL_PURCHASE.value
        ):
            rec.linked_purchase_record_id = target.id
        elif (
            rec.record_kind == RecordKind.FUEL_PURCHASE.value
            and target.record_kind == RecordKind.FUEL_CONSUMPTION.value
        ):
            target_prev = _record_snapshot(target)
            target.linked_purchase_record_id = rec.id
            target.revision += 1
            target.version += 1
            extra_changed_records.append((target, target_prev))
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Invalid fuel linking combination ({rec.record_kind} -> {target.record_kind}). "
                    "Only fuel_consumption <-> fuel_purchase links are permitted."
                ),
            )
    elif res == "mark_approved":
        assert_org_access(db, user, rec.org_id, allowed_roles=[MemberRole.OWNER])
        rec.review_status = ReviewStatus.APPROVED.value
        rec.approved_by_user_id = user.id
        rec.approved_at = utc_now()
    elif res == "mark_needs_review":
        rec.review_status = ReviewStatus.NEEDS_REVIEW.value

    rec.revision += 1
    rec.version += 1
    new_snapshot = _record_snapshot(rec)
    db.add(
        ActivityRevision(
            record_id=rec.id,
            revision=rec.revision,
            previous_snapshot_json=prev_snapshot,
            new_snapshot_json=new_snapshot,
            change_reason=f"resolve:{res} - {reason_text}",
            changed_by_user_id=user.id,
        )
    )
    invalidated_reports.extend(
        _invalidate_linked_reports(
            db,
            org_id=rec.org_id,
            facility_id=rec.facility_id,
            period_id=rec.period_id,
            previous_snapshot=prev_snapshot,
            new_snapshot=new_snapshot,
            actor_user_id=user.id,
        )
    )
    for other, other_prev in extra_changed_records:
        other_new = _record_snapshot(other)
        db.add(
            ActivityRevision(
                record_id=other.id,
                revision=other.revision,
                previous_snapshot_json=other_prev,
                new_snapshot_json=other_new,
                change_reason=f"resolve:{res} (sibling update from {rec.id}) - {reason_text}",
                changed_by_user_id=user.id,
            )
        )
        inv_other = _invalidate_linked_reports(
            db,
            org_id=other.org_id,
            facility_id=other.facility_id,
            period_id=other.period_id,
            previous_snapshot=other_prev,
            new_snapshot=other_new,
            actor_user_id=user.id,
        )
        for rid in inv_other:
            if rid not in invalidated_reports:
                invalidated_reports.append(rid)

    log_audit_event(
        db,
        action="ledger.record_resolved",
        entity_type="activity_record",
        entity_id=rec.id,
        org_id=rec.org_id,
        facility_id=rec.facility_id,
        actor_user_id=user.id,
        summary_safe=f"Resolved record with action '{res}'.",
        metadata={"invalidated_reports": invalidated_reports},
    )
    db.commit()
    db.refresh(rec)
    return _record_to_out(rec, invalidated_report_ids=invalidated_reports)


@router.get("/records/{record_id}/revisions", response_model=List[ActivityRevisionOut])
def get_record_revisions(
    record_id: str,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> List[ActivityRevisionOut]:
    rec = _get_authorised_record(record_id, session_obj, user, db)
    revs = list(
        db.scalars(
            select(ActivityRevision)
            .where(ActivityRevision.record_id == rec.id)
            .order_by(ActivityRevision.revision.desc())
        ).all()
    )
    return [ActivityRevisionOut.model_validate(rv) for rv in revs]


# ---------------------------------------------------------------------------
# Calculation snapshot & lineage drilldown
# ---------------------------------------------------------------------------


@router.get("/calculate")
def calculate_ledger(
    facility_id: Optional[str] = Query(default=None),
    period_id: Optional[str] = Query(default=None),
    persist: bool = Query(default=True),
    finalized: bool = Query(default=False),
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=_LEDGER_ROLES)
    org = db.get(Organisation, org_id)
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organisation not found.")

    fac_id = facility_id or session_obj.active_facility_id
    if not fac_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="facility_id is required.",
        )
    facility = assert_facility_access(session_obj, org_id, fac_id, user, db)

    if period_id:
        period = db.scalar(
            select(ReportingPeriod).where(
                ReportingPeriod.id == period_id,
                ReportingPeriod.org_id == org_id,
                ReportingPeriod.facility_id == facility.id,
            )
        )
    else:
        period = db.scalar(
            select(ReportingPeriod)
            .where(ReportingPeriod.org_id == org_id, ReportingPeriod.facility_id == facility.id)
            .order_by(ReportingPeriod.start_date.desc())
        )
    if period is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No reporting period found for this facility.",
        )

    records = list(
        db.scalars(
            select(ActivityRecord).where(
                ActivityRecord.org_id == org_id,
                ActivityRecord.facility_id == facility.id,
                ActivityRecord.period_id == period.id,
            )
        ).all()
    )
    covered_by_consumption = {
        r.linked_purchase_record_id: r.id
        for r in records
        if r.record_kind == RecordKind.FUEL_CONSUMPTION.value
        and r.linked_purchase_record_id
        and r.duplicate_status not in (DuplicateStatus.EXCLUDED.value, DuplicateStatus.EXACT_DUPLICATE.value)
    }
    factors, version_tag = _load_org_factors(db, org)
    engine_records = [
        _record_to_engine_dict(
            r,
            covered_by_consumption_map=covered_by_consumption,
            factor_version_tag=version_tag,
            period_label=period.label,
        )
        for r in records
    ]

    result = calculate_ledger_emissions(
        engine_records,
        factors=factors,
        period=period.label,
        production_qty=str(period.production_quantity) if period.production_quantity is not None else None,
        production_unit=period.production_unit,
        approved_only=finalized,
        allow_illustrative_factors=bool(org.is_demo_sandbox),
    )

    intensity_exact_str = result.get("intensity_per_unit_exact")
    intensity_kg_exact_str: Optional[str] = None
    if intensity_exact_str is not None:
        intensity_kg_exact_str = str(Decimal(intensity_exact_str) * Decimal("1000"))

    snapshot_id: Optional[str] = None
    if persist:
        conflict_count = sum(1 for r in records if r.duplicate_status == DuplicateStatus.CONFLICT.value)
        duplicate_count = sum(1 for r in records if r.duplicate_status == DuplicateStatus.EXACT_DUPLICATE.value)
        snap = CalculationSnapshot(
            org_id=org_id,
            facility_id=facility.id,
            period_id=period.id,
            scope1_tco2e=to_decimal(result.get("exact_totals", {}).get("scope1_tco2e")) or Decimal("0"),
            scope2_tco2e=to_decimal(result.get("exact_totals", {}).get("scope2_tco2e")) or Decimal("0"),
            scope3_tco2e=to_decimal(result.get("exact_totals", {}).get("scope3_tco2e")) or Decimal("0"),
            total_tco2e=to_decimal(result.get("exact_totals", {}).get("total_tco2e")) or Decimal("0"),
            excluded_tco2e=to_decimal(result.get("exact_totals", {}).get("excluded_tco2e")) or Decimal("0"),
            intensity_per_unit=to_decimal(intensity_exact_str),
            production_unit=period.production_unit,
            is_partial=bool(result.get("is_partial", False)),
            unresolved_count=len(result.get("unresolved") or []),
            conflict_count=conflict_count,
            duplicate_count=duplicate_count,
            missing_factor_items_json=result.get("missing_factors") or [],
            factor_versions_used_json=result.get("factor_versions_used") or [],
            breakdown_json={
                "line_lineage": result.get("line_lineage") or [],
                "intensity_per_unit_exact": intensity_exact_str,
                "intensity_kg_per_unit": result.get("intensity_kg_per_unit"),
                "intensity_kg_per_unit_exact": intensity_kg_exact_str,
                "production_quantity": result.get("production_qty"),
                "production_unit": result.get("production_unit"),
            },
            inclusions_json=result.get("inclusions") or [],
            exclusions_json=result.get("exclusions") or [],
            methodology_note="Emissions calculated from recorded activity and applicable emission factors.",
            is_demo=bool(org.is_demo_sandbox),
            triggered_by_user_id=user.id,
        )
        db.add(snap)
        db.commit()
        snapshot_id = snap.id

    return {
        **result,
        "intensity_kg_per_unit_exact": intensity_kg_exact_str,
        "production_quantity": result.get("production_qty"),
        "snapshot_id": snapshot_id,
        "facility_id": facility.id,
        "facility_name": facility.name,
        "period_id": period.id,
        "period_label": period.label,
        "is_demo": bool(org.is_demo_sandbox),
    }


@router.get("/drilldown/{record_id}")
def get_record_lineage(
    record_id: str,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    rec = _get_authorised_record(record_id, session_obj, user, db)
    org = db.get(Organisation, rec.org_id)
    period = db.get(ReportingPeriod, rec.period_id)
    doc = db.get(Document, rec.document_id) if rec.document_id else None

    factors, version_tag = _load_org_factors(db, org) if org else ([], None)
    period_records = list(
        db.scalars(
            select(ActivityRecord).where(
                ActivityRecord.org_id == rec.org_id,
                ActivityRecord.facility_id == rec.facility_id,
                ActivityRecord.period_id == rec.period_id,
            )
        ).all()
    )
    covered_map = {
        r.linked_purchase_record_id: r.id
        for r in period_records
        if r.record_kind == RecordKind.FUEL_CONSUMPTION.value
        and r.linked_purchase_record_id
        and r.duplicate_status not in (DuplicateStatus.EXCLUDED.value, DuplicateStatus.EXACT_DUPLICATE.value)
    }
    calc = calculate_ledger_emissions(
        [
            _record_to_engine_dict(
                rec,
                covered_by_consumption_map=covered_map,
                factor_version_tag=version_tag,
                period_label=period.label if period else rec.period_id,
            )
        ],
        factors=factors,
        period=period.label if period else rec.period_id,
        allow_illustrative_factors=bool(org.is_demo_sandbox) if org else False,
    )
    revisions = list(
        db.scalars(
            select(ActivityRevision)
            .where(ActivityRevision.record_id == rec.id)
            .order_by(ActivityRevision.revision.desc())
        ).all()
    )
    reports = list(
        db.scalars(
            select(Report).where(
                Report.org_id == rec.org_id,
                Report.facility_id == rec.facility_id,
                Report.period_id == rec.period_id,
            )
        ).all()
    )

    return {
        "record": _record_to_out(rec).model_dump(mode="json"),
        "source_document": (
            {
                "id": doc.id,
                "original_filename": doc.original_filename,
                "mime_type": doc.mime_type,
                "extraction_provider": doc.extraction_provider,
                "extraction_status": doc.extraction_status,
                "source_page": rec.source_page,
                "source_excerpt": rec.source_excerpt,
            }
            if doc
            else None
        ),
        "revisions": [ActivityRevisionOut.model_validate(rv).model_dump(mode="json") for rv in revisions],
        "calculation_lineage": calc.get("line_lineage") or [],
        "inclusions": calc.get("inclusions") or [],
        "exclusions": calc.get("exclusions") or [],
        "unresolved": calc.get("unresolved") or [],
        "missing_factors": calc.get("missing_factors") or [],
        "linked_reports": [
            {"id": rp.id, "title": rp.title, "status": rp.status, "revision": rp.current_revision}
            for rp in reports
        ],
    }


# ---------------------------------------------------------------------------
# CSV import / export / templates
# ---------------------------------------------------------------------------


@router.post("/import/csv/preview")
async def preview_csv_import(
    file: UploadFile = File(...),
    mode: str = Form(default="csv_ledger"),
    facility_id: str = Form(...),
    period_id: str = Form(...),
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=_LEDGER_ROLES)
    assert_facility_access(session_obj, org_id, facility_id, user, db)
    period = db.scalar(
        select(ReportingPeriod).where(
            ReportingPeriod.id == period_id,
            ReportingPeriod.org_id == org_id,
            ReportingPeriod.facility_id == facility_id,
        )
    )
    if period is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reporting period not found.")

    raw = await file.read(5_000_001)
    if not raw:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV file is empty.")
    if len(raw) > 5_000_000:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="CSV file exceeds 5 MB.")
    try:
        csv_text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV file must be valid UTF-8.")

    import_mode = "csv_stage" if mode == "csv_stage" else "csv_ledger"
    parsed = parse_ledger_csv(
        csv_text,
        format_type=import_mode,
        org_id=org_id,
        facility_id=facility_id,
        period_id=period.label,
    )
    existing_rows = list(
        db.scalars(
            select(ActivityRecord).where(
                ActivityRecord.org_id == org_id,
                ActivityRecord.facility_id == facility_id,
                ActivityRecord.period_id == period.id,
            )
        ).all()
    )
    dup = detect_duplicates_and_conflicts(
        parsed.get("rows") or [],
        [
            _record_to_engine_dict(r, covered_by_consumption_map={}, period_label=period.label)
            for r in existing_rows
        ],
    )
    return {**parsed, "duplicate_check": dup}


def _validate_import_qty_unit(
    raw_qty: Any,
    raw_unit: Any,
    *,
    is_credit: bool,
    row_label: str,
) -> tuple[Optional[Decimal], Optional[str], Optional[Decimal], Optional[str]]:
    qty_dec: Optional[Decimal] = None
    if raw_qty is not None and str(raw_qty).strip() != "":
        try:
            qty_dec = parse_indian_number(raw_qty)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"{row_label}: invalid quantity {raw_qty!r}: {exc}",
            )
        if qty_dec is not None and not qty_dec.is_finite():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"{row_label}: quantity must be finite.",
            )
        if qty_dec is not None and qty_dec < Decimal("0") and not is_credit:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"{row_label}: negative quantity is only allowed for credit_note/return vouchers.",
            )
    unit_str = str(raw_unit).strip() if raw_unit is not None and str(raw_unit).strip() != "" else None
    norm_qty: Optional[Decimal] = None
    norm_unit: Optional[str] = unit_str
    if qty_dec is not None:
        if not unit_str:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"{row_label}: quantity provided without unit.",
            )
        try:
            norm_qty, norm_unit = normalize_to_base_unit(qty_dec, unit_str)
        except UnitConversionError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"{row_label}: unsupported unit {unit_str!r}: {exc.reason}",
            )
    return qty_dec, unit_str, norm_qty, norm_unit


def _expand_csv_stage_row(row: Dict[str, Any], period_label: str, row_idx: int) -> List[Dict[str, Any]]:
    """Expand a csv_stage row into separate typed ledger rows with ZERO silent data loss."""
    stage_id = str(row.get("stage_id") or row.get("document_number") or row.get("doc_number") or f"stg-csv-{row_idx}").strip()
    stage_name = str(row.get("stage_name") or row.get("activity_name") or row.get("name") or stage_id).strip()
    row_period = str(row.get("period") or row.get("period_id") or period_label).strip() or period_label
    issuer = str(row.get("issuer") or "").strip() or None
    issue_date = row.get("activity_date") or row.get("issue_date")
    base_notes = str(row.get("notes") or "").strip()
    items: List[Dict[str, Any]] = []
    line_no = 1

    def _push(
        *,
        record_kind: str,
        activity_name: str,
        fuel_or_material_type: Optional[str],
        quantity: Any,
        unit: Optional[str],
        amount_inr: Any = None,
        treatment_method: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> None:
        nonlocal line_no
        items.append(
            {
                "record_kind": record_kind,
                "activity_name": activity_name,
                "fuel_or_material_type": fuel_or_material_type,
                "issuer": issuer,
                "document_type": "process_stage",
                "document_number": stage_id,
                "line_number": line_no,
                "activity_date": issue_date,
                "period_id": row_period,
                "period": row_period,
                "quantity": quantity,
                "unit": unit,
                "amount_inr": amount_inr,
                "treatment_method": treatment_method,
                "notes": notes or base_notes or f"Imported from process stage '{stage_name}'.",
            }
        )
        line_no += 1

    # 1. Electricity (preserve explicit 0 as well as positive readings)
    elec_raw = row.get("electricity_kwh")
    if elec_raw is not None and str(elec_raw).strip() != "":
        _push(
            record_kind=RecordKind.ELECTRICITY.value,
            activity_name=f"{stage_name} - Electricity",
            fuel_or_material_type="electricity",
            quantity=elec_raw,
            unit="kWh",
        )

    # 2. Fuel consumption
    fuel_raw = row.get("fuel_consumption_amount")
    if fuel_raw is None or str(fuel_raw).strip() == "":
        fuel_raw = row.get("fuel_amount")
    fuel_type = str(row.get("fuel_type") or "none").strip() or "none"
    fuel_unit = str(row.get("fuel_unit") or "kg").strip() or "kg"
    if fuel_raw is not None and str(fuel_raw).strip() != "":
        try:
            f_dec = parse_indian_number(fuel_raw)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Stage row {row_idx}: invalid fuel_consumption_amount {fuel_raw!r}: {exc}",
            )
        if not (fuel_type.lower() == "none" and (f_dec is None or f_dec == Decimal("0"))):
            _push(
                record_kind=RecordKind.FUEL_CONSUMPTION.value,
                activity_name=f"{stage_name} - {fuel_type}",
                fuel_or_material_type=fuel_type,
                quantity=fuel_raw,
                unit=fuel_unit,
            )

    # 3. Materials (single columns + raw_materials list/JSON/delimited)
    mat_amt_raw = row.get("material_amount_kg")
    mat_name = str(row.get("material_name") or "").strip()
    if mat_amt_raw is not None and str(mat_amt_raw).strip() != "":
        _push(
            record_kind=RecordKind.MATERIAL_PURCHASE.value,
            activity_name=f"{stage_name} - {mat_name or 'Material'}",
            fuel_or_material_type=mat_name or "material",
            quantity=mat_amt_raw,
            unit=str(row.get("material_unit") or "kg").strip() or "kg",
        )
    raw_mats, mat_errs = parse_stage_subitems(row.get("raw_materials"), kind="raw_materials")
    if mat_errs:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Stage row {row_idx}: " + "; ".join(mat_errs),
        )
    for m in raw_mats:
        _push(
            record_kind=RecordKind.MATERIAL_PURCHASE.value,
            activity_name=f"{stage_name} - {m['name']}",
            fuel_or_material_type=m["name"],
            quantity=m["quantity"],
            unit=m["unit"],
        )

    # 4. Waste streams (single columns + waste_streams list/JSON/delimited)
    default_treat = str(row.get("treatment_method") or "discharged").strip() or "discharged"
    waste_amt_raw = row.get("waste_amount_kg")
    waste_name = str(row.get("waste_name") or "").strip()
    if waste_amt_raw is not None and str(waste_amt_raw).strip() != "":
        _push(
            record_kind=RecordKind.WASTE.value,
            activity_name=f"{stage_name} - {waste_name or default_treat}",
            fuel_or_material_type=default_treat,
            quantity=waste_amt_raw,
            unit=str(row.get("waste_unit") or "kg").strip() or "kg",
            treatment_method=default_treat,
            notes=f"Stage '{stage_name}'; waste='{waste_name or default_treat}'; treatment_method='{default_treat}'.",
        )
    waste_streams, waste_errs = parse_stage_subitems(
        row.get("waste_streams"),
        kind="waste_streams",
        default_treatment=default_treat,
    )
    if waste_errs:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Stage row {row_idx}: " + "; ".join(waste_errs),
        )
    for w in waste_streams:
        wt = w.get("treatment_method") or default_treat
        _push(
            record_kind=RecordKind.WASTE.value,
            activity_name=f"{stage_name} - {w['name']}",
            fuel_or_material_type=wt,
            quantity=w["quantity"],
            unit=w["unit"],
            treatment_method=wt,
            notes=f"Stage '{stage_name}'; waste='{w['name']}'; treatment_method='{wt}'.",
        )

    # 5. Fallback if stage row carried direct quantity/unit or only stage metadata
    if not items:
        _push(
            record_kind=RecordKind.PROCESS_STAGE.value,
            activity_name=stage_name,
            fuel_or_material_type=str(row.get("fuel_or_material_type") or fuel_type if fuel_type.lower() != "none" else stage_name),
            quantity=row.get("quantity"),
            unit=row.get("unit") or row.get("original_unit"),
            amount_inr=row.get("amount_inr"),
        )
    return items


@router.post("/import/csv/commit", status_code=status.HTTP_201_CREATED)
def commit_csv_import(
    payload: CsvImportCommitRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=_LEDGER_ROLES)
    assert_facility_access(session_obj, org_id, payload.facility_id, user, db)
    period = db.scalar(
        select(ReportingPeriod).where(
            ReportingPeriod.id == payload.period_id,
            ReportingPeriod.org_id == org_id,
            ReportingPeriod.facility_id == payload.facility_id,
        )
    )
    if period is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reporting period not found.")

    raw_rows = list(payload.rows or [])
    expanded_rows: List[Dict[str, Any]] = []
    if payload.mode == "csv_stage":
        for idx, row in enumerate(raw_rows, start=1):
            expanded_rows.extend(_expand_csv_stage_row(dict(row), period.label, idx))
    else:
        expanded_rows = [dict(r) for r in raw_rows]

    normalized_incoming: List[Dict[str, Any]] = []
    validated_meta: List[tuple[Optional[Decimal], Optional[str], Optional[Decimal], Optional[str], Optional[Decimal], str, int]] = []
    for idx, row in enumerate(expanded_rows, start=1):
        rc = dict(row)
        rc["org_id"] = org_id
        rc["facility_id"] = payload.facility_id
        rc["period_id"] = str(rc.get("period") or rc.get("period_id") or period.label)
        # Never trust client-sent duplicate_status / matched_record_id.
        rc.pop("duplicate_status", None)
        rc.pop("matched_record_id", None)
        doc_type_l = str(rc.get("document_type") or "").strip().lower()
        vtype_l = str(rc.get("voucher_type") or "").strip().lower()
        is_credit = doc_type_l in ("credit_note", "return") or vtype_l in ("credit_note", "return")
        vtype = "credit_note" if (doc_type_l == "credit_note" or vtype_l == "credit_note") else (
            "return" if (doc_type_l == "return" or vtype_l == "return") else VoucherType.NORMAL.value
        )
        raw_line = rc.get("line_number")
        try:
            line_no = max(1, int(str(raw_line).strip())) if raw_line not in (None, "") else 1
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Row {idx}: invalid line_number {raw_line!r}.",
            )
        rc["line_number"] = line_no
        qty_raw = rc.get("quantity")
        unit_raw = rc.get("unit") if rc.get("unit") is not None else rc.get("original_unit")
        qty_dec, unit_str, norm_qty, norm_unit = _validate_import_qty_unit(
            qty_raw,
            unit_raw,
            is_credit=is_credit,
            row_label=f"Row {idx}",
        )
        # Never convert amount_inr into physical quantity.
        amt_raw = rc.get("amount_inr")
        amt_dec: Optional[Decimal] = None
        if amt_raw is not None and str(amt_raw).strip() != "":
            try:
                amt_dec = parse_indian_number(amt_raw)
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Row {idx}: invalid amount_inr {amt_raw!r}: {exc}",
                )
        rc["quantity"] = str(qty_dec) if qty_dec is not None else None
        rc["unit"] = unit_str
        normalized_incoming.append(rc)
        validated_meta.append((qty_dec, unit_str, norm_qty, norm_unit, amt_dec, vtype, line_no))

    existing_rows = list(
        db.scalars(
            select(ActivityRecord).where(
                ActivityRecord.org_id == org_id,
                ActivityRecord.facility_id == payload.facility_id,
                ActivityRecord.period_id == period.id,
            )
        ).all()
    )
    dup = detect_duplicates_and_conflicts(
        normalized_incoming,
        [
            _record_to_engine_dict(r, covered_by_consumption_map={}, period_label=period.label)
            for r in existing_rows
        ],
    )
    invalidated_reports: List[str] = []
    # Mark existing records as conflict when an imported row collides with differing qty/unit.
    for conflict_id in dup.get("affected_existing_conflict_ids") or []:
        other = db.scalar(
            select(ActivityRecord).where(
                ActivityRecord.id == conflict_id,
                ActivityRecord.org_id == org_id,
            )
        )
        if other is not None:
            prev_snap = _record_snapshot(other)
            other.duplicate_status = DuplicateStatus.CONFLICT.value
            other.review_status = ReviewStatus.CONFLICT.value
            other.version += 1
            inv = _invalidate_linked_reports(
                db,
                org_id=org_id,
                facility_id=other.facility_id,
                period_id=other.period_id,
                previous_snapshot=prev_snap,
                new_snapshot=_record_snapshot(other),
                actor_user_id=user.id,
            )
            for rid in inv:
                if rid not in invalidated_reports:
                    invalidated_reports.append(rid)

    batch = ImportBatch(
        org_id=org_id,
        facility_id=payload.facility_id,
        period_id=period.id,
        source_type=(
            ImportSourceType.CSV_STAGE.value
            if payload.mode == "csv_stage"
            else ImportSourceType.CSV_LEDGER.value
        ),
        filename=payload.filename,
        status=ImportBatchStatus.COMMITTED.value,
        total_rows=len(expanded_rows),
        error_rows=0,
        errors_json=[],
        created_by_user_id=user.id,
    )
    db.add(batch)
    db.flush()

    imported = 0
    dups_count = 0
    conflicts_count = 0
    skipped_count = 0
    imported_active = 0

    for row, meta, outcome in zip(normalized_incoming, validated_meta, dup.get("results") or []):
        qty_dec, unit_str, norm_qty, norm_unit, amt_dec, vtype, line_no = meta
        dup_status = outcome["duplicate_status"]
        if dup_status == DuplicateStatus.EXACT_DUPLICATE.value:
            dups_count += 1
            if payload.skip_duplicates:
                skipped_count += 1
                continue
            rev_status = ReviewStatus.EXCLUDED.value
        elif dup_status == DuplicateStatus.CONFLICT.value:
            conflicts_count += 1
            rev_status = ReviewStatus.CONFLICT.value
            imported_active += 1
        else:
            rev_status = ReviewStatus.NEEDS_REVIEW.value
            imported_active += 1

        issue_dt = None
        if row.get("activity_date") or row.get("issue_date"):
            try:
                issue_dt = date.fromisoformat(str(row.get("activity_date") or row.get("issue_date")))
            except ValueError:
                issue_dt = None

        rec_kind = _normalize_record_kind(row.get("record_kind"))
        treat_method = str(row.get("treatment_method") or "").strip() or None
        fuel_mat = (
            treat_method
            if (rec_kind == RecordKind.WASTE.value and treat_method)
            else (
                str(row.get("fuel_or_material_type") or row.get("fuel_type") or row.get("activity_type") or "") or None
            )
        )

        csv_entry_method = (
            "csv_stage"
            if payload.mode == "csv_stage"
            else normalize_entry_method(row.get("entry_method"), default="csv_ledger")
        )
        csv_est_status = normalize_estimation_status(row.get("estimation_status"), default="unknown")
        csv_conv_note = str(row.get("unit_conversion_note") or "").strip() or format_unit_conversion_note(
            qty_dec, unit_str, norm_qty, norm_unit
        )
        csv_notes = (
            "Flagged needs_physical_quantity: rupee amount alone cannot establish physical quantity."
            if qty_dec is None and amt_dec is not None and not row.get("notes")
            else str(row.get("notes") or "Imported via CSV batch.")
        )

        rec = ActivityRecord(
            org_id=org_id,
            facility_id=payload.facility_id,
            period_id=period.id,
            import_batch_id=batch.id,
            record_kind=rec_kind,
            is_internal_id=not bool(row.get("document_number") or row.get("doc_number")),
            issuer=row.get("issuer") or None,
            document_type=row.get("document_type") or ("process_stage" if payload.mode == "csv_stage" else None),
            document_number=row.get("document_number") or row.get("doc_number") or None,
            line_number=line_no,
            issue_date=issue_dt,
            activity_name=str(row.get("activity_name") or row.get("stage_name") or row.get("activity_type") or "Activity"),
            fuel_or_material_type=fuel_mat,
            quantity=qty_dec,
            original_unit=unit_str,
            normalised_quantity=norm_qty,
            normalised_unit=norm_unit,
            amount_inr=amt_dec,
            voucher_type=vtype,
            entry_method=csv_entry_method,
            unit_conversion_note=csv_conv_note,
            estimation_status=csv_est_status,
            duplicate_key=outcome["duplicate_identity_key"],
            duplicate_status=dup_status,
            duplicate_of_record_id=outcome.get("matched_record_id") or None,
            review_status=rev_status,
            revision=1,
            version=1,
            created_by_user_id=user.id,
            notes=csv_notes,
        )
        db.add(rec)
        imported += 1

    if imported_active > 0 or conflicts_count > 0:
        inv_batch = _invalidate_reports_for_period(
            db,
            org_id=org_id,
            facility_id=payload.facility_id,
            period_id=period.id,
            reason=(
                "Conflicting records imported via CSV; recalculation and re-approval required."
                if conflicts_count > 0
                else "New records imported via CSV; recalculation and re-approval required."
            ),
            actor_user_id=user.id,
        )
        for rid in inv_batch:
            if rid not in invalidated_reports:
                invalidated_reports.append(rid)

    batch.imported_rows = imported
    batch.duplicate_rows = dups_count
    batch.conflict_rows = conflicts_count
    log_audit_event(
        db,
        action="ledger.csv_imported",
        entity_type="import_batch",
        entity_id=batch.id,
        org_id=org_id,
        facility_id=payload.facility_id,
        actor_user_id=user.id,
        summary_safe=f"Committed CSV import ({imported} rows imported, {dups_count} duplicates, {conflicts_count} conflicts).",
        metadata={"invalidated_reports": invalidated_reports},
    )
    db.commit()
    return {
        "batch_id": batch.id,
        "imported_count": imported,
        "skipped_count": skipped_count,
        "duplicate_count": dups_count,
        "conflict_count": conflicts_count,
        "imported_rows": imported,
        "duplicate_rows": dups_count,
        "conflict_rows": conflicts_count,
        "invalidated_report_ids": invalidated_reports,
    }


@router.get("/export/csv")
def export_ledger_csv(
    facility_id: Optional[str] = Query(default=None),
    period_id: Optional[str] = Query(default=None),
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> Response:
    org_id = _require_org_id(session_obj)
    membership = assert_org_access(db, user, org_id, allowed_roles=_LEDGER_ROLES)
    stmt = select(ActivityRecord).where(ActivityRecord.org_id == org_id)
    if facility_id:
        assert_facility_access(session_obj, org_id, facility_id, user, db)
        stmt = stmt.where(ActivityRecord.facility_id == facility_id)
    elif membership.role == MemberRole.OPERATOR.value:
        allowed = list(membership.facility_scope_json or [])
        if not allowed:
            return Response(content="", media_type="text/csv")
        stmt = stmt.where(ActivityRecord.facility_id.in_(allowed))
    if period_id:
        stmt = stmt.where(ActivityRecord.period_id == period_id)

    rows = list(db.scalars(stmt.order_by(ActivityRecord.created_at.asc())).all())
    period_labels = {
        p.id: p.label
        for p in db.scalars(
            select(ReportingPeriod).where(ReportingPeriod.org_id == org_id)
        ).all()
    }
    headers = [
        "record_id",
        "facility_id",
        "period_id",
        "period",
        "record_kind",
        "activity_name",
        "fuel_or_material_type",
        "treatment_method",
        "issuer",
        "document_type",
        "document_number",
        "line_number",
        "issue_date",
        "quantity",
        "original_unit",
        "normalised_quantity",
        "normalised_unit",
        "amount_inr",
        "voucher_type",
        "duplicate_status",
        "review_status",
        "entry_method",
        "estimation_status",
        "unit_conversion_note",
        "notes",
    ]
    data_rows = [
        [
            r.id,
            r.facility_id,
            r.period_id,
            period_labels.get(r.period_id, r.period_id),
            r.record_kind,
            r.activity_name,
            r.fuel_or_material_type or "",
            (r.fuel_or_material_type or "") if r.record_kind == RecordKind.WASTE.value else "",
            r.issuer or "",
            r.document_type or "",
            r.document_number or "",
            r.line_number,
            r.issue_date.isoformat() if r.issue_date else "",
            str(r.quantity) if r.quantity is not None else "",
            r.original_unit or "",
            str(r.normalised_quantity) if r.normalised_quantity is not None else "",
            r.normalised_unit or "",
            str(r.amount_inr) if r.amount_inr is not None else "",
            r.voucher_type or "normal",
            r.duplicate_status,
            r.review_status,
            r.entry_method or "",
            r.estimation_status or "",
            r.unit_conversion_note or "",
            r.notes or "",
        ]
        for r in rows
    ]
    csv_text = export_rows_to_csv(headers, data_rows)
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="carbonkhata_ledger.csv"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store, private",
        },
    )


@router.get("/template/csv")
def get_ledger_csv_template() -> Response:
    headers = [
        "record_kind",
        "activity_name",
        "fuel_or_material_type",
        "issuer",
        "document_type",
        "document_number",
        "line_number",
        "issue_date",
        "period",
        "quantity",
        "unit",
        "amount_inr",
        "notes",
    ]
    csv_text = export_rows_to_csv(headers, [])
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="carbonkhata_ledger_template.csv"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/sample/kanpur-csv")
def get_kanpur_sample_csv() -> Response:
    headers = [
        "record_kind",
        "activity_name",
        "fuel_or_material_type",
        "issuer",
        "document_type",
        "document_number",
        "line_number",
        "issue_date",
        "period",
        "quantity",
        "unit",
        "amount_inr",
        "notes",
    ]
    rows = [
        ["electricity", "Electricity", "electricity", "Grid", "utility_bill", "E-11", "1", "2026-11-30", "November 2026", "10000", "kWh", "80000.00", "Illustrative Demo v1 sample"],
        ["fuel_consumption", "On-site Diesel", "diesel", "Depot", "fuel_log", "D-11", "1", "2026-11-28", "November 2026", "500", "L", "", "Illustrative Demo v1 sample"],
        ["material_purchase", "Purchased Steel", "purchased_steel", "Mill", "purchase_invoice", "S-17", "1", "2026-11-17", "November 2026", "1000", "kg", "", "Illustrative Demo v1 sample"],
        ["material_purchase", "Purchased Steel", "purchased_steel", "Mill", "purchase_invoice", "S-17", "1", "2026-11-17", "November 2026", "1000", "kg", "", "Exact duplicate example"],
    ]
    csv_text = export_rows_to_csv(headers, rows)
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="kanpur_metal_works_demo_nov2026.csv"',
            "X-Content-Type-Options": "nosniff",
            "X-CarbonKhata-Sample": "demo-v1-illustrative",
        },
    )


# ---------------------------------------------------------------------------
# TallyPrime XML / CSV Import & Saved Mappings
# ---------------------------------------------------------------------------


def _run_tally_preview(
    db: ORMSession,
    org_id: str,
    period: ReportingPeriod,
    payload: TallyImportRequest,
):
    mapping = payload.column_mapping
    if payload.mapping_id:
        saved = db.scalar(
            select(TallyMapping).where(
                TallyMapping.id == payload.mapping_id,
                TallyMapping.org_id == org_id,
            )
        )
        if saved is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tally mapping not found.")
        mapping = dict(saved.mapping_json)

    existing_rows = list(
        db.scalars(
            select(ActivityRecord).where(
                ActivityRecord.org_id == org_id,
                ActivityRecord.facility_id == payload.facility_id,
                ActivityRecord.period_id == period.id,
            )
        ).all()
    )
    existing_keys = [
        {
            "record_id": r.id,
            "duplicate_key": r.duplicate_key,
            "org_id": r.org_id,
            "facility_id": r.facility_id,
            "issuer": r.issuer or "",
            "document_type": r.document_type or "",
            "document_number": r.document_number or "",
            "line_number": r.line_number,
            "period_or_fy": period.label,
            "normalised_quantity": str(r.normalised_quantity) if r.normalised_quantity is not None else None,
            "normalised_unit": r.normalised_unit,
        }
        for r in existing_rows
    ]
    content_bytes = payload.content.encode("utf-8")

    try:
        if payload.file_format == "xml":
            return import_tally_xml(
                content_bytes,
                org_id=org_id,
                facility_id=payload.facility_id,
                default_period=period.label,
                existing_keys=existing_keys,
            )
        return import_accounting_csv(
            content_bytes,
            preset=payload.preset or "tallyprime",
            custom_mapping=mapping,
            org_id=org_id,
            facility_id=payload.facility_id,
            default_period=period.label,
            existing_keys=existing_keys,
        )
    except TallyImportError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/import/tally/preview")
async def preview_tally_import_multipart(
    file: UploadFile = File(...),
    facility_id: str = Form(...),
    period_id: str = Form(...),
    mapping_json: Optional[str] = Form(default=None),
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    import json

    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=_LEDGER_ROLES)
    assert_facility_access(session_obj, org_id, facility_id, user, db)
    period = db.scalar(
        select(ReportingPeriod).where(
            ReportingPeriod.id == period_id,
            ReportingPeriod.org_id == org_id,
            ReportingPeriod.facility_id == facility_id,
        )
    )
    if period is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reporting period not found.")

    raw = await file.read(10_000_001)
    if not raw:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Import file is empty.")
    if len(raw) > 10_000_000:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Import file exceeds 10 MB.")
    filename = (file.filename or "tally_import.xml").lower()
    is_csv = filename.endswith(".csv") or (file.content_type or "").lower() in ("text/csv", "application/csv")
    custom_mapping = None
    if mapping_json:
        try:
            custom_mapping = json.loads(mapping_json)
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Please review the import column mapping.")

    try:
        decoded_content = raw.decode("utf-8-sig", errors="strict")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Import file must be valid UTF-8.",
        )

    req = TallyImportRequest(
        facility_id=facility_id,
        period_id=period_id,
        file_format="csv" if is_csv else "xml",
        content=decoded_content,
        filename=file.filename or "tally_import",
        column_mapping=custom_mapping,
    )
    preview = _run_tally_preview(db, org_id, period, req)
    return preview.model_dump(mode="json") if hasattr(preview, "model_dump") else dict(preview)


@router.post("/import/tally/commit", status_code=status.HTTP_201_CREATED)
def commit_tally_import_rows(
    payload: TallyImportCommitRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=_LEDGER_ROLES)
    assert_facility_access(session_obj, org_id, payload.facility_id, user, db)
    period = db.scalar(
        select(ReportingPeriod).where(
            ReportingPeriod.id == payload.period_id,
            ReportingPeriod.org_id == org_id,
            ReportingPeriod.facility_id == payload.facility_id,
        )
    )
    if period is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reporting period not found.")

    is_csv_batch = (
        payload.source_format == "csv"
        or payload.filename.lower().endswith(".csv")
    )
    eligible_rows: List[Dict[str, Any]] = []
    error_rows = 0
    for row in payload.rows:
        if str(row.get("row_status") or row.get("status") or "").lower() == "error":
            error_rows += 1
            continue
        eligible_rows.append(dict(row))

    normalized_incoming: List[Dict[str, Any]] = []
    validated_meta: List[tuple[Optional[Decimal], Optional[str], Optional[Decimal], Optional[str], Optional[Decimal], str, int]] = []
    for idx, row in enumerate(eligible_rows, start=1):
        vtype_raw = str(row.get("voucher_type") or "normal").lower()
        vtype = vtype_raw if vtype_raw in ("normal", "credit_note", "return") else "normal"
        is_credit = vtype in ("credit_note", "return") or bool(row.get("is_credit_note"))
        raw_line = row.get("line_number")
        try:
            line_no = max(1, int(str(raw_line).strip())) if raw_line not in (None, "") else 1
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Tally row {idx}: invalid line_number {raw_line!r}.",
            )
        # Never convert amount_inr into physical quantity; only read quantity_raw/quantity.
        raw_qty = row.get("quantity_raw") if row.get("quantity_raw") is not None else row.get("quantity")
        raw_unit = row.get("unit_raw") if row.get("unit_raw") is not None else row.get("unit")
        qty_dec, unit_str, norm_qty, norm_unit = _validate_import_qty_unit(
            raw_qty,
            raw_unit,
            is_credit=is_credit,
            row_label=f"Tally row {idx}",
        )
        amt_raw = row.get("amount_inr")
        amt_dec: Optional[Decimal] = None
        if amt_raw is not None and str(amt_raw).strip() != "":
            try:
                amt_dec = parse_indian_number(amt_raw)
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Tally row {idx}: invalid amount_inr {amt_raw!r}: {exc}",
                )
        row_period = str(row.get("period_label") or row.get("period") or period.label).strip() or period.label
        # Strip client-sent duplicate metadata; always recompute on the server.
        rc = {
            "org_id": org_id,
            "facility_id": payload.facility_id,
            "period_id": period.label,
            "period": row_period,
            "issuer": row.get("issuer") or "",
            "document_type": row.get("document_type") or "tally_voucher",
            "document_number": row.get("document_number") or "",
            "line_number": line_no,
            "activity_name": str(row.get("description") or row.get("activity_name") or "Accounting Line"),
            "activity_type": str(row.get("description") or row.get("activity_name") or "Accounting Line"),
            "quantity": str(qty_dec) if qty_dec is not None else None,
            "unit": unit_str or "",
            "activity_date": row.get("voucher_date") or None,
        }
        normalized_incoming.append(rc)
        validated_meta.append((qty_dec, unit_str, norm_qty, norm_unit, amt_dec, vtype, line_no))

    existing_rows = list(
        db.scalars(
            select(ActivityRecord).where(
                ActivityRecord.org_id == org_id,
                ActivityRecord.facility_id == payload.facility_id,
                ActivityRecord.period_id == period.id,
            )
        ).all()
    )
    dup = detect_duplicates_and_conflicts(
        normalized_incoming,
        [
            _record_to_engine_dict(r, covered_by_consumption_map={}, period_label=period.label)
            for r in existing_rows
        ],
    )
    invalidated_reports: List[str] = []
    for conflict_id in dup.get("affected_existing_conflict_ids") or []:
        existing_match = db.scalar(
            select(ActivityRecord).where(
                ActivityRecord.id == conflict_id,
                ActivityRecord.org_id == org_id,
            )
        )
        if existing_match is not None:
            prev_snap = _record_snapshot(existing_match)
            existing_match.duplicate_status = DuplicateStatus.CONFLICT.value
            existing_match.review_status = ReviewStatus.CONFLICT.value
            existing_match.version += 1
            inv = _invalidate_linked_reports(
                db,
                org_id=org_id,
                facility_id=existing_match.facility_id,
                period_id=existing_match.period_id,
                previous_snapshot=prev_snap,
                new_snapshot=_record_snapshot(existing_match),
                actor_user_id=user.id,
            )
            for rid in inv:
                if rid not in invalidated_reports:
                    invalidated_reports.append(rid)

    batch = ImportBatch(
        org_id=org_id,
        facility_id=payload.facility_id,
        period_id=period.id,
        source_type=ImportSourceType.TALLY_CSV.value if is_csv_batch else ImportSourceType.TALLY_XML.value,
        filename=payload.filename,
        status=ImportBatchStatus.COMMITTED.value,
        total_rows=len(payload.rows),
        error_rows=error_rows,
        errors_json=[],
        created_by_user_id=user.id,
    )
    db.add(batch)
    db.flush()

    imported = 0
    dups = 0
    conflicts = 0
    skipped = 0
    imported_active = 0
    for row, meta, outcome in zip(eligible_rows, validated_meta, dup.get("results") or []):
        qty_dec, unit_str, norm_qty, norm_unit, amt_dec, vtype, line_no = meta
        dup_status = outcome["duplicate_status"]
        if dup_status == DuplicateStatus.EXACT_DUPLICATE.value:
            dups += 1
            if payload.skip_duplicates:
                skipped += 1
                continue
            rev_status = ReviewStatus.EXCLUDED.value
        elif dup_status == DuplicateStatus.CONFLICT.value:
            conflicts += 1
            rev_status = ReviewStatus.CONFLICT.value
            imported_active += 1
        else:
            rev_status = ReviewStatus.NEEDS_REVIEW.value
            imported_active += 1

        issue_dt = None
        if row.get("voucher_date"):
            try:
                issue_dt = date.fromisoformat(str(row["voucher_date"]))
            except ValueError:
                issue_dt = None
        dup_key = outcome["duplicate_identity_key"]
        rec = ActivityRecord(
            org_id=org_id,
            facility_id=payload.facility_id,
            period_id=period.id,
            import_batch_id=batch.id,
            record_kind=_normalize_record_kind(row.get("activity_kind") or row.get("record_kind")),
            is_internal_id=not bool(row.get("document_number")),
            issuer=row.get("issuer") or None,
            document_type=row.get("document_type") or "tally_voucher",
            document_number=row.get("document_number") or None,
            line_number=line_no,
            issue_date=issue_dt,
            activity_name=str(row.get("description") or row.get("activity_name") or "Accounting Line"),
            fuel_or_material_type=row.get("description") or None,
            quantity=qty_dec,
            original_unit=unit_str,
            normalised_quantity=norm_qty,
            normalised_unit=norm_unit,
            amount_inr=amt_dec,
            voucher_type=vtype,
            entry_method="tally_csv" if is_csv_batch else "tally_xml",
            unit_conversion_note=format_unit_conversion_note(qty_dec, unit_str, norm_qty, norm_unit),
            estimation_status="unknown",
            duplicate_key=dup_key,
            duplicate_status=dup_status,
            duplicate_of_record_id=outcome.get("matched_record_id") or None,
            review_status=rev_status,
            revision=1,
            version=1,
            created_by_user_id=user.id,
            notes=(
                "Flagged needs_physical_quantity: rupee amount alone cannot establish physical quantity."
                if qty_dec is None and amt_dec is not None
                else "Imported from TallyPrime/accounting export."
            ),
        )
        db.add(rec)
        imported += 1

    if imported_active > 0 or conflicts > 0:
        inv_batch = _invalidate_reports_for_period(
            db,
            org_id=org_id,
            facility_id=payload.facility_id,
            period_id=period.id,
            reason=(
                "Conflicting records imported via Tally; recalculation and re-approval required."
                if conflicts > 0
                else "New records imported via Tally; recalculation and re-approval required."
            ),
            actor_user_id=user.id,
        )
        for rid in inv_batch:
            if rid not in invalidated_reports:
                invalidated_reports.append(rid)

    batch.imported_rows = imported
    batch.duplicate_rows = dups
    batch.conflict_rows = conflicts
    db.commit()
    return {
        "imported_count": imported,
        "skipped_count": skipped,
        "duplicate_count": dups,
        "conflict_count": conflicts,
        "invalidated_report_ids": invalidated_reports,
    }


@router.post("/tally/preview")
def preview_tally_import(
    payload: TallyImportRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=_LEDGER_ROLES)
    assert_facility_access(session_obj, org_id, payload.facility_id, user, db)
    period = db.scalar(
        select(ReportingPeriod).where(
            ReportingPeriod.id == payload.period_id,
            ReportingPeriod.org_id == org_id,
            ReportingPeriod.facility_id == payload.facility_id,
        )
    )
    if period is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reporting period not found.")
    preview = _run_tally_preview(db, org_id, period, payload)
    return preview.model_dump(mode="json") if hasattr(preview, "model_dump") else dict(preview)


@router.post("/tally/commit", status_code=status.HTTP_201_CREATED)
def commit_tally_import(
    payload: TallyImportRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=_LEDGER_ROLES)
    assert_facility_access(session_obj, org_id, payload.facility_id, user, db)
    period = db.scalar(
        select(ReportingPeriod).where(
            ReportingPeriod.id == payload.period_id,
            ReportingPeriod.org_id == org_id,
            ReportingPeriod.facility_id == payload.facility_id,
        )
    )
    if period is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reporting period not found.")

    preview = _run_tally_preview(db, org_id, period, payload)
    preview_dict = preview.model_dump(mode="json") if hasattr(preview, "model_dump") else dict(preview)
    rows = preview_dict.get("rows") or []
    summary = preview_dict.get("summary") or {}

    batch = ImportBatch(
        org_id=org_id,
        facility_id=payload.facility_id,
        period_id=period.id,
        source_type=(
            ImportSourceType.TALLY_XML.value
            if payload.file_format == "xml"
            else ImportSourceType.TALLY_CSV.value
        ),
        filename=payload.filename,
        status=ImportBatchStatus.COMMITTED.value,
        mapping_json=payload.column_mapping,
        total_rows=int(summary.get("total_rows") or len(rows)),
        error_rows=int(summary.get("errors") or 0),
        errors_json=preview_dict.get("errors") or [],
        created_by_user_id=user.id,
    )
    db.add(batch)
    db.flush()

    imported = 0
    dups = 0
    conflicts = 0
    imported_active = 0
    invalidated_reports: List[str] = []
    for row in rows:
        row_status = str(row.get("row_status") or "ready")
        if row_status == "error":
            continue
        dup_status = str(row.get("duplicate_status") or DuplicateStatus.UNIQUE.value)
        if dup_status == DuplicateStatus.EXACT_DUPLICATE.value:
            dups += 1
            if payload.skip_duplicates:
                continue
            rev_status = ReviewStatus.EXCLUDED.value
        elif dup_status == DuplicateStatus.CONFLICT.value:
            conflicts += 1
            rev_status = ReviewStatus.CONFLICT.value
            imported_active += 1
            matched_id = row.get("matched_existing_id")
            if matched_id:
                existing_match = db.scalar(
                    select(ActivityRecord).where(
                        ActivityRecord.id == str(matched_id),
                        ActivityRecord.org_id == org_id,
                    )
                )
                if existing_match is not None:
                    prev_snap = _record_snapshot(existing_match)
                    existing_match.duplicate_status = DuplicateStatus.CONFLICT.value
                    existing_match.review_status = ReviewStatus.CONFLICT.value
                    existing_match.version += 1
                    inv = _invalidate_linked_reports(
                        db,
                        org_id=org_id,
                        facility_id=existing_match.facility_id,
                        period_id=existing_match.period_id,
                        previous_snapshot=prev_snap,
                        new_snapshot=_record_snapshot(existing_match),
                        actor_user_id=user.id,
                    )
                    for rid in inv:
                        if rid not in invalidated_reports:
                            invalidated_reports.append(rid)
        else:
            rev_status = ReviewStatus.NEEDS_REVIEW.value
            imported_active += 1

        qty_dec = to_decimal(row.get("quantity_raw"))
        amt_dec = to_decimal(row.get("amount_inr"))
        unit_str = row.get("unit_raw")
        norm_qty = to_decimal(row.get("normalised_quantity"))
        norm_unit = row.get("normalised_unit") or unit_str
        if qty_dec is not None and unit_str and norm_qty is None:
            try:
                norm_qty, norm_unit = normalize_to_base_unit(qty_dec, unit_str)
            except UnitConversionError:
                pass

        issue_dt = None
        if row.get("voucher_date"):
            try:
                issue_dt = date.fromisoformat(str(row["voucher_date"]))
            except ValueError:
                issue_dt = None

        vtype_raw = str(row.get("voucher_type") or "normal").lower()
        vtype = vtype_raw if vtype_raw in ("normal", "credit_note", "return") else "normal"

        needs_phys = bool(row.get("needs_physical_quantity"))
        rec = ActivityRecord(
            org_id=org_id,
            facility_id=payload.facility_id,
            period_id=period.id,
            import_batch_id=batch.id,
            record_kind=_normalize_record_kind(row.get("activity_kind")),
            is_internal_id=not bool(row.get("document_number")),
            issuer=row.get("issuer") or None,
            document_type=row.get("document_type") or "tally_voucher",
            document_number=row.get("document_number") or None,
            line_number=int(row.get("line_number") or 1),
            issue_date=issue_dt,
            financial_year=row.get("fiscal_year") or None,
            activity_name=str(row.get("description") or "Accounting Line"),
            fuel_or_material_type=row.get("description") or None,
            quantity=qty_dec,
            original_unit=unit_str,
            normalised_quantity=norm_qty,
            normalised_unit=norm_unit,
            amount_inr=amt_dec,
            voucher_type=vtype,
            entry_method="tally_xml" if payload.file_format == "xml" else "tally_csv",
            unit_conversion_note=format_unit_conversion_note(qty_dec, unit_str, norm_qty, norm_unit),
            estimation_status="unknown",
            duplicate_key=str(row.get("duplicate_key") or ""),
            duplicate_status=dup_status if dup_status in ("unique", "exact_duplicate", "conflict", "near_duplicate", "excluded") else "unique",
            duplicate_of_record_id=row.get("matched_existing_id") or None,
            review_status=rev_status,
            revision=1,
            version=1,
            created_by_user_id=user.id,
            notes=(
                "Flagged needs_physical_quantity: rupee amount alone cannot establish physical quantity."
                if needs_phys
                else "Imported from TallyPrime/accounting export."
            ),
        )
        db.add(rec)
        imported += 1

    if imported_active > 0 or conflicts > 0:
        inv_batch = _invalidate_reports_for_period(
            db,
            org_id=org_id,
            facility_id=payload.facility_id,
            period_id=period.id,
            reason=(
                "Conflicting records imported via Tally; recalculation and re-approval required."
                if conflicts > 0
                else "New records imported via Tally; recalculation and re-approval required."
            ),
            actor_user_id=user.id,
        )
        for rid in inv_batch:
            if rid not in invalidated_reports:
                invalidated_reports.append(rid)

    batch.imported_rows = imported
    batch.duplicate_rows = dups
    batch.conflict_rows = conflicts
    log_audit_event(
        db,
        action="ledger.tally_imported",
        entity_type="import_batch",
        entity_id=batch.id,
        org_id=org_id,
        facility_id=payload.facility_id,
        actor_user_id=user.id,
        summary_safe=f"Committed Tally {payload.file_format.upper()} import ({imported} rows).",
        metadata={"invalidated_reports": invalidated_reports},
    )
    db.commit()
    return {
        "batch_id": batch.id,
        "imported_rows": imported,
        "duplicate_rows": dups,
        "conflict_rows": conflicts,
        "missing_quantity_rows": int(summary.get("missing_quantity") or 0),
        "credit_note_rows": int(summary.get("credit_notes") or 0),
        "error_rows": batch.error_rows,
        "invalidated_report_ids": invalidated_reports,
    }


@router.get("/tally/mappings", response_model=List[TallyMappingOut])
def list_tally_mappings(
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> List[TallyMappingOut]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=_LEDGER_ROLES)
    rows = list(
        db.scalars(
            select(TallyMapping)
            .where(TallyMapping.org_id == org_id)
            .order_by(TallyMapping.created_at.desc())
        ).all()
    )
    return [TallyMappingOut.model_validate(r) for r in rows]


@router.post("/tally/mappings", response_model=TallyMappingOut, status_code=status.HTTP_201_CREATED)
def create_tally_mapping(
    payload: TallyMappingCreateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> TallyMappingOut:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=_LEDGER_ROLES)
    dup = db.scalar(
        select(TallyMapping).where(TallyMapping.org_id == org_id, TallyMapping.name == payload.name.strip())
    )
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A mapping preset with this name already exists.",
        )
    resolved_mapping = payload.mapping if payload.mapping is not None else (payload.mapping_json or {})
    row = TallyMapping(
        org_id=org_id,
        name=payload.name.strip(),
        package_type=payload.package_type,
        mapping_json=resolved_mapping,
        created_by_user_id=user.id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return TallyMappingOut.model_validate(row)


@router.delete("/tally/mappings/{mapping_id}")
def delete_tally_mapping(
    mapping_id: str,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> dict:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=_LEDGER_ROLES)
    row = db.scalar(
        select(TallyMapping).where(TallyMapping.id == mapping_id, TallyMapping.org_id == org_id)
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tally mapping not found.")
    db.delete(row)
    db.commit()
    return {"status": "deleted", "id": mapping_id}


# ---------------------------------------------------------------------------
# Local Hindi / English / Hinglish Voice-Assisted Entry Parser (No DB writes)
# ---------------------------------------------------------------------------


@router.post("/voice/parse")
def parse_voice_entry_transcript(
    payload: VoiceParseRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    """Deterministically parse an editable transcript into draft activity items.

    NEVER accepts/stores raw audio, NEVER calls external APIs, and NEVER creates or
    approves ledger records automatically. Saving must go through POST /api/ledger/records
    as draft with entry_method='voice_local'.
    """
    org_id = _require_org_id(session_obj)
    membership = assert_org_access(db, user, org_id, allowed_roles=_LEDGER_ROLES)

    context_fac_id: Optional[str] = None
    context_fac_name: Optional[str] = None
    if payload.facility_id:
        fac_obj = assert_facility_access(session_obj, org_id, payload.facility_id, user, db)
        context_fac_id = fac_obj.id
        context_fac_name = fac_obj.name

    context_period_id: Optional[str] = None
    context_period_label: Optional[str] = None
    if payload.period_id:
        per_stmt = select(ReportingPeriod).where(
            ReportingPeriod.id == payload.period_id,
            ReportingPeriod.org_id == org_id,
        )
        if context_fac_id:
            per_stmt = per_stmt.where(ReportingPeriod.facility_id == context_fac_id)
        per_obj = db.scalar(per_stmt)
        if per_obj is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Reporting period not found for target facility.",
            )
        assert_facility_access(session_obj, org_id, per_obj.facility_id, user, db)
        context_period_id = per_obj.id
        context_period_label = per_obj.label

    fac_stmt = select(Facility).where(Facility.org_id == org_id, Facility.active.is_(True))
    if membership.role == MemberRole.OPERATOR.value:
        allowed_facs = list(membership.facility_scope_json or [])
        if allowed_facs:
            fac_stmt = fac_stmt.where(Facility.id.in_(allowed_facs))
        else:
            fac_stmt = fac_stmt.where(Facility.id == "__none__")
    org_facilities = list(db.scalars(fac_stmt).all())
    allowed_fac_ids = [f.id for f in org_facilities]
    org_periods = (
        list(
            db.scalars(
                select(ReportingPeriod).where(
                    ReportingPeriod.org_id == org_id,
                    ReportingPeriod.facility_id.in_(allowed_fac_ids),
                )
            ).all()
        )
        if allowed_fac_ids
        else []
    )

    parsed = parse_voice_transcript(
        payload.transcript,
        reference_date=payload.reference_date,
        language_hint=payload.language,
        facilities=[{"id": f.id, "name": f.name, "code": f.code} for f in org_facilities],
        periods=[
            {
                "id": p.id,
                "facility_id": p.facility_id,
                "label": p.label,
                "year": p.year,
                "month": p.month,
                "start_date": p.start_date,
                "end_date": p.end_date,
            }
            for p in org_periods
        ],
    )

    # Apply explicitly selected context IDs only when transcript didn't produce an ambiguous match.
    for draft in parsed.get("drafts") or []:
        flags = draft.get("flags") or []
        if draft.get("facility_id") is None and "ambiguous_facility" not in flags and context_fac_id:
            draft["facility_id"] = context_fac_id
            draft["facility_name"] = context_fac_name
        if draft.get("period_id") is None and "ambiguous_period" not in flags and context_period_id:
            if not draft.get("facility_id") or draft.get("facility_id") == context_fac_id:
                draft["period_id"] = context_period_id
                draft["period_label"] = context_period_label

    return parsed
