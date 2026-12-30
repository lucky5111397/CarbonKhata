"""Private document upload, consent-gated extraction, confirmation to ledger, streaming, and deletion."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session as ORMSession

from ..db.base import utc_now
from ..db.models import (
    ActivityRecord,
    ActivityRevision,
    Document,
    DocumentStorageStatus,
    DuplicateStatus,
    MemberRole,
    RecordKind,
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
    ActivityRecordOut,
    DocumentConfirmRequest,
    DocumentExtractRequest,
    DocumentOut,
)
from ..security.audit import log_audit_event
from ..security.auth import (
    assert_facility_access,
    assert_org_access,
    get_current_session,
    get_current_user,
    require_csrf,
)
from ..services.ai_provider import redact_sensitive_text
from ..services.bill_extractor import extract_document
from ..services.document_storage import (
    DEFAULT_RETENTION_DAYS,
    MAX_UPLOAD_BYTES,
    DocumentStorageError,
    delete_document,
    read_document_bytes,
    store_document,
)
from ..services.emission_engine import UnitConversionError, normalize_to_base_unit
from ..services.ledger_service import (
    build_duplicate_identity_key,
    format_unit_conversion_note,
    normalize_estimation_status,
)


def _invalidate_reports_for_period(
    db: ORMSession,
    *,
    org_id: str,
    facility_id: str,
    period_id: str,
    reason: str,
    actor_user_id: str,
) -> List[str]:
    linked_reports = list(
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
    for rep in linked_reports:
        rep.status = ReportStatus.REVIEW_REQUIRED.value
        rep.version += 1
        latest_rev = db.scalar(
            select(ReportRevision)
            .where(ReportRevision.report_id == rep.id)
            .order_by(ReportRevision.revision.desc())
        )
        if latest_rev is not None:
            latest_rev.invalidated_reason = reason
        invalidated.append(rep.id)
        log_audit_event(
            db,
            action="report.invalidated_by_document_confirm",
            entity_type="report",
            entity_id=rep.id,
            org_id=org_id,
            facility_id=facility_id,
            actor_user_id=actor_user_id,
            summary_safe="Ready/approved/shared report moved to review_required after document confirmation.",
            metadata={"invalidated_reason": reason},
        )
    return invalidated

router = APIRouter(prefix="/documents", tags=["Documents & Evidence Extraction"])


def _require_org_id(session_obj: DBSession) -> str:
    if not session_obj.active_org_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active organisation selected.",
        )
    return session_obj.active_org_id


def _doc_to_out(doc: Document) -> DocumentOut:
    return DocumentOut(
        id=doc.id,
        org_id=doc.org_id,
        facility_id=doc.facility_id,
        period_id=doc.period_id,
        original_filename=doc.original_filename,
        mime_type=doc.mime_type,
        file_size_bytes=int(doc.file_size_bytes),
        page_count=doc.page_count,
        storage_status=doc.storage_status,
        consent_mode=doc.consent_mode,
        extraction_provider=doc.extraction_provider,
        extraction_status=doc.extraction_status,
        extracted_text_redacted=doc.extracted_text_redacted,
        raw_extraction=doc.raw_extraction_json,
        retention_until=doc.retention_until,
        created_at=doc.created_at,
    )


def _record_to_out(r: ActivityRecord) -> ActivityRecordOut:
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
        created_at=r.created_at,
        updated_at=r.updated_at,
    )


@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    facility_id: str = Form(...),
    period_id: Optional[str] = Form(default=None),
    consent_mode: str = Form(default="local_only"),
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> DocumentOut:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER, MemberRole.OPERATOR])
    assert_facility_access(session_obj, org_id, facility_id, user, db)

    if consent_mode not in ("local_only", "amd_only", "amd_with_gemini_fallback"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid consent_mode.",
        )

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
                detail="Reporting period not found for facility.",
            )

    content = await file.read(MAX_UPLOAD_BYTES + 1)
    try:
        stored = store_document(
            content,
            original_filename=file.filename,
            declared_mime=file.content_type,
        )
    except DocumentStorageError as exc:
        raise HTTPException(status_code=exc.http_status, detail=str(exc))

    doc = Document(
        org_id=org_id,
        facility_id=facility_id,
        period_id=period_id,
        original_filename=stored.display_filename,
        stored_filename=stored.storage_key,
        mime_type=stored.mime_type,
        file_size_bytes=stored.file_size_bytes,
        page_count=stored.page_count,
        sha256_hash=stored.sha256,
        storage_status=DocumentStorageStatus.STORED.value,
        retention_until=utc_now() + timedelta(days=DEFAULT_RETENTION_DAYS),
        consent_mode=consent_mode,
        extraction_status="uploaded",
        uploaded_by_user_id=user.id,
    )
    db.add(doc)
    db.flush()

    log_audit_event(
        db,
        action="document.uploaded",
        entity_type="document",
        entity_id=doc.id,
        org_id=org_id,
        facility_id=facility_id,
        actor_user_id=user.id,
        summary_safe="Evidence document uploaded to private storage.",
        metadata={"mime_type": doc.mime_type, "file_size_bytes": doc.file_size_bytes},
    )
    db.commit()
    db.refresh(doc)
    return _doc_to_out(doc)


@router.get("/", response_model=List[DocumentOut])
def list_documents(
    facility_id: Optional[str] = Query(default=None),
    period_id: Optional[str] = Query(default=None),
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> List[DocumentOut]:
    org_id = _require_org_id(session_obj)
    membership = assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER, MemberRole.OPERATOR])

    stmt = select(Document).where(Document.org_id == org_id)
    if facility_id:
        assert_facility_access(session_obj, org_id, facility_id, user, db)
        stmt = stmt.where(Document.facility_id == facility_id)
    elif membership.role == MemberRole.OPERATOR.value:
        allowed = list(membership.facility_scope_json or [])
        if not allowed:
            return []
        stmt = stmt.where(Document.facility_id.in_(allowed))
    if period_id:
        stmt = stmt.where(Document.period_id == period_id)

    docs = list(db.scalars(stmt.order_by(Document.created_at.desc())).all())
    return [_doc_to_out(d) for d in docs]


def _get_authorised_document(
    document_id: str,
    session_obj: DBSession,
    user: User,
    db: ORMSession,
) -> Document:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER, MemberRole.OPERATOR])
    doc = db.scalar(select(Document).where(Document.id == document_id, Document.org_id == org_id))
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    assert_facility_access(session_obj, org_id, doc.facility_id, user, db)
    return doc


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(
    document_id: str,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> DocumentOut:
    doc = _get_authorised_document(document_id, session_obj, user, db)
    return _doc_to_out(doc)


@router.post("/{document_id}/extract", response_model=DocumentOut)
def extract_uploaded_document(
    document_id: str,
    payload: DocumentExtractRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> DocumentOut:
    doc = _get_authorised_document(document_id, session_obj, user, db)
    if doc.storage_status != DocumentStorageStatus.STORED.value:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Document file has been deleted from storage.",
        )

    try:
        content_bytes = read_document_bytes(doc.stored_filename)
    except DocumentStorageError as exc:
        raise HTTPException(status_code=exc.http_status, detail=str(exc))

    result = extract_document(
        content_bytes,
        doc.original_filename,
        consent_mode=payload.consent_mode,
        declared_mime=doc.mime_type,
    )

    doc.consent_mode = payload.consent_mode
    doc.extraction_provider = result.provider_used
    doc.extraction_status = result.extraction_source
    doc.extracted_text_redacted = (
        redact_sensitive_text(result.raw_text_snippet) if result.raw_text_snippet else None
    )
    doc.raw_extraction_json = result.model_dump(mode="json")

    log_audit_event(
        db,
        action="document.extracted",
        entity_type="document",
        entity_id=doc.id,
        org_id=doc.org_id,
        facility_id=doc.facility_id,
        actor_user_id=user.id,
        summary_safe="Document extraction completed for human review.",
        metadata={
            "consent_mode": payload.consent_mode,
            "extraction_source": result.extraction_source,
            "provider_used": result.provider_used,
            "fallback_used": result.fallback_used,
        },
    )
    db.commit()
    db.refresh(doc)
    return _doc_to_out(doc)


@router.post("/{document_id}/confirm", response_model=List[ActivityRecordOut], status_code=status.HTTP_201_CREATED)
def confirm_document_extraction(
    document_id: str,
    payload: DocumentConfirmRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> List[ActivityRecordOut]:
    doc = _get_authorised_document(document_id, session_obj, user, db)
    org_id = doc.org_id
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

    created: List[ActivityRecord] = []
    raw_items: List[Dict[str, Any]] = []
    if payload.items:
        raw_items = [it.model_dump() for it in payload.items]
    elif payload.records:
        raw_items = list(payload.records)
    if not raw_items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one item/record must be confirmed.",
        )

    for raw_item in raw_items:
        rec_kind_raw = str(raw_item.get("record_kind") or "material_purchase").strip().lower()
        if rec_kind_raw not in {m.value for m in RecordKind}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid record_kind '{rec_kind_raw}'.",
            )
        rec_kind = rec_kind_raw
        act_name = str(raw_item.get("activity_name") or raw_item.get("activity") or "Activity").strip()
        fuel_mat = raw_item.get("fuel_or_material_type") or raw_item.get("fuel_type") or None
        issuer = raw_item.get("issuer")
        doc_type = raw_item.get("document_type") or raw_item.get("doc_type")
        # Respect manual edits verbatim: if caller sent document_number/doc_number (even ""), never overwrite from extraction.
        if "document_number" in raw_item:
            raw_doc_num = raw_item.get("document_number")
            doc_num = str(raw_doc_num).strip() or None if raw_doc_num is not None else None
        elif "doc_number" in raw_item:
            raw_doc_num = raw_item.get("doc_number")
            doc_num = str(raw_doc_num).strip() or None if raw_doc_num is not None else None
        else:
            doc_num = None
        line_no = int(raw_item.get("line_number") or 1)
        raw_issue_date = raw_item.get("issue_date")
        issue_date: Optional[date] = None
        if isinstance(raw_issue_date, date):
            issue_date = raw_issue_date
        elif isinstance(raw_issue_date, str) and raw_issue_date.strip():
            try:
                issue_date = date.fromisoformat(raw_issue_date.strip())
            except ValueError:
                issue_date = None
        qty_raw = raw_item.get("quantity")
        orig_unit = raw_item.get("original_unit") or raw_item.get("unit")
        amt_raw = raw_item.get("amount_inr")
        src_page = raw_item.get("source_page")
        src_excerpt = raw_item.get("source_excerpt")
        notes = raw_item.get("notes")

        dup_key = build_duplicate_identity_key(
            org_id,
            payload.facility_id,
            issuer or "",
            doc_type or "document",
            doc_num or doc.id,
            line_no,
            period.label,
        )
        existing = db.scalar(
            select(ActivityRecord).where(
                ActivityRecord.org_id == org_id,
                ActivityRecord.duplicate_key == dup_key,
                ActivityRecord.duplicate_status != DuplicateStatus.EXCLUDED.value,
            )
        )

        qty_dec: Optional[Decimal] = None
        if qty_raw is not None and qty_raw != "":
            try:
                qty_dec = Decimal(str(qty_raw))
            except Exception:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid quantity '{qty_raw}' on line {line_no}.",
                )
            if not qty_dec.is_finite() or qty_dec < Decimal("0"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Quantity on line {line_no} must be a finite non-negative number.",
                )
        norm_qty: Optional[Decimal] = None
        norm_unit: Optional[str] = orig_unit
        if qty_dec is not None and orig_unit:
            try:
                norm_qty, norm_unit = normalize_to_base_unit(qty_dec, orig_unit)
            except UnitConversionError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Unsupported unit '{orig_unit}' on line {line_no}: {exc.reason}",
                )

        dup_status = DuplicateStatus.UNIQUE.value
        dup_of_id: Optional[str] = None
        review_status = ReviewStatus.NEEDS_REVIEW.value
        has_conflict = False
        if existing is not None:
            ex_norm_qty = (
                Decimal(str(existing.normalised_quantity))
                if existing.normalised_quantity is not None
                else (Decimal(str(existing.quantity)) if existing.quantity is not None else None)
            )
            ex_norm_unit = (existing.normalised_unit or existing.original_unit or "").strip().lower()
            in_norm_qty = norm_qty if norm_qty is not None else qty_dec
            in_norm_unit = (norm_unit or orig_unit or "").strip().lower()
            same_qty = (
                ex_norm_qty is not None
                and in_norm_qty is not None
                and ex_norm_qty == in_norm_qty
                and ex_norm_unit == in_norm_unit
            ) or (ex_norm_qty is None and in_norm_qty is None)
            if same_qty:
                dup_status = DuplicateStatus.EXACT_DUPLICATE.value
                dup_of_id = existing.id
                review_status = ReviewStatus.EXCLUDED.value
            else:
                dup_status = DuplicateStatus.CONFLICT.value
                dup_of_id = existing.id
                review_status = ReviewStatus.CONFLICT.value
                existing.duplicate_status = DuplicateStatus.CONFLICT.value
                existing.review_status = ReviewStatus.CONFLICT.value
                existing.version += 1
                has_conflict = True
                _invalidate_reports_for_period(
                    db,
                    org_id=org_id,
                    facility_id=existing.facility_id,
                    period_id=existing.period_id,
                    reason="Conflicting document line confirmed; recalculation and re-approval required.",
                    actor_user_id=user.id,
                )

        if not has_conflict and dup_status != DuplicateStatus.EXACT_DUPLICATE.value:
            _invalidate_reports_for_period(
                db,
                org_id=org_id,
                facility_id=payload.facility_id,
                period_id=payload.period_id,
                reason="New document record confirmed into period; recalculation and re-approval required.",
                actor_user_id=user.id,
            )

        conv_note = raw_item.get("unit_conversion_note") or format_unit_conversion_note(
            qty_dec, orig_unit, norm_qty, norm_unit
        )
        default_est = "supplier_reported" if qty_dec is not None else "unknown"
        est_status = normalize_estimation_status(raw_item.get("estimation_status"), default=default_est)

        record = ActivityRecord(
            org_id=org_id,
            facility_id=payload.facility_id,
            period_id=payload.period_id,
            document_id=doc.id,
            record_kind=rec_kind,
            is_internal_id=not bool(doc_num),
            issuer=issuer,
            document_type=doc_type,
            document_number=doc_num,
            line_number=line_no,
            issue_date=issue_date,
            activity_name=act_name,
            fuel_or_material_type=fuel_mat,
            quantity=qty_dec,
            original_unit=orig_unit,
            normalised_quantity=norm_qty,
            normalised_unit=norm_unit,
            amount_inr=Decimal(str(amt_raw)) if amt_raw is not None and amt_raw != "" else None,
            source_page=src_page,
            source_excerpt=redact_sensitive_text(src_excerpt) if src_excerpt else None,
            source_note="Confirmed from extracted document review.",
            entry_method="document_extraction",
            unit_conversion_note=conv_note,
            estimation_status=est_status,
            duplicate_key=dup_key,
            duplicate_status=dup_status,
            duplicate_of_record_id=dup_of_id,
            review_status=review_status,
            revision=1,
            version=1,
            created_by_user_id=user.id,
            notes=notes,
        )
        db.add(record)
        db.flush()
        db.add(
            ActivityRevision(
                record_id=record.id,
                revision=1,
                previous_snapshot_json=None,
                new_snapshot_json={
                    "activity_name": record.activity_name,
                    "quantity": str(record.quantity) if record.quantity is not None else None,
                    "original_unit": record.original_unit,
                    "entry_method": record.entry_method,
                    "unit_conversion_note": record.unit_conversion_note,
                    "estimation_status": record.estimation_status,
                    "duplicate_status": record.duplicate_status,
                    "document_id": doc.id,
                },
                change_reason="Confirmed from document extraction",
                changed_by_user_id=user.id,
            )
        )
        created.append(record)

    doc.extraction_status = "confirmed"
    log_audit_event(
        db,
        action="document.confirmed",
        entity_type="document",
        entity_id=doc.id,
        org_id=org_id,
        facility_id=payload.facility_id,
        actor_user_id=user.id,
        summary_safe=f"Confirmed {len(created)} ledger record(s) from document extraction.",
        metadata={"record_count": len(created)},
    )
    db.commit()
    return [_record_to_out(r) for r in created]


@router.get("/{document_id}/file")
def stream_document_file(
    document_id: str,
    download: bool = Query(default=True),
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> Response:
    doc = _get_authorised_document(document_id, session_obj, user, db)
    if doc.storage_status != DocumentStorageStatus.STORED.value:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Document file has been deleted from storage.",
        )
    try:
        data = read_document_bytes(doc.stored_filename)
    except DocumentStorageError as exc:
        raise HTTPException(status_code=exc.http_status, detail=str(exc))

    safe_name = "".join(
        ch if ch.isalnum() or ch in (" ", ".", "_", "-") else "_"
        for ch in (doc.original_filename or "document")
    ).strip()[:160] or "document"
    disposition = "attachment" if (download or doc.mime_type in ("text/plain", "text/csv")) else "inline"
    return Response(
        content=data,
        media_type=doc.mime_type,
        headers={
            "Content-Disposition": f'{disposition}; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store, private",
        },
    )


@router.delete("/{document_id}")
def delete_uploaded_document(
    document_id: str,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> dict:
    doc = _get_authorised_document(document_id, session_obj, user, db)
    if doc.storage_status == DocumentStorageStatus.STORED.value:
        try:
            delete_document(doc.stored_filename)
        except DocumentStorageError as exc:
            raise HTTPException(status_code=exc.http_status, detail=str(exc))
    doc.storage_status = DocumentStorageStatus.DELETED.value
    doc.deleted_at = utc_now()
    log_audit_event(
        db,
        action="document.deleted",
        entity_type="document",
        entity_id=doc.id,
        org_id=doc.org_id,
        facility_id=doc.facility_id,
        actor_user_id=user.id,
        summary_safe="Private document file deleted from storage.",
    )
    db.commit()
    return {"status": "deleted", "id": doc.id}
