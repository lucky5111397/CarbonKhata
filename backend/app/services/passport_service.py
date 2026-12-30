"""Carbon Passport issuance, verification, revocation, status sync, and privacy guards.

Design invariants:
- Preserves the exact 20-field ``BUYER_ALLOWED_FIELDS`` allowlist from ``report_service``.
- ``reference_code`` is an opaque CSPRNG lookup key (``secrets.token_urlsafe(24)``) and is
  NEVER authorising on its own. It never embeds raw data, credentials, tokens, or financials.
- Verification always requires an authenticated session AND supplier org/facility membership
  OR an active approved ``BuyerRelationship`` + explicit active ``AccessGrant`` matching
  the exact ``report_revision``.
- ``PassportAccessLog`` stores ONLY the SHA-256 hash of ``reference_code`` (zero raw codes).
- Optional supplier-consented extra fields are strictly filtered to remove private INR,
  budget, tariff, invoice, margin, financing, credential, and raw-document keys.
"""

from __future__ import annotations

import hashlib
import secrets
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session as ORMSession

from ..config import get_settings
from ..db.base import utc_now
from ..db.models import (
    AccessGrant,
    BuyerRelationship,
    BuyerRelationshipStatus,
    BuyerTarget,
    CalculationSnapshot,
    CarbonPassport,
    ImplementationItem,
    PassportAccessLog,
    PassportStatus,
    Report,
    ReportRevision,
    ReportStatus,
)
from ..security.audit import log_audit_event
from .qr_service import MAX_QR_BYTES, encode_qr
from .report_service import _FORBIDDEN_KEY_SUBSTRINGS, filter_buyer_allowlist

LOCALHOST_URL_NOTE = (
    "Localhost URLs work only on the same machine unless configured with a reachable address."
)
PASSPORT_DISCLAIMER = (
    "Access revocation blocks future retrieval and cannot erase previously downloaded files. "
    "A Carbon Passport records supplier approval and does not confer independent certification."
)
CERTIFICATION_NOTICE = (
    "A Carbon Passport records supplier approval and does not confer independent certification."
)
REVOCATION_NOTICE = (
    "Access revocation blocks future retrieval and cannot erase previously downloaded files."
)

ALLOWED_EXTRA_FIELDS: frozenset[str] = frozenset(
    {
        "boundary_note",
        "evidence_coverage_summary",
        "target_progress_summary",
        "implementation_verified_summary",
    }
)

_ISSUABLE_REPORT_STATUSES: frozenset[str] = frozenset(
    {
        ReportStatus.APPROVED.value,
        ReportStatus.SHARED.value,
    }
)

_EXTRA_FORBIDDEN_KEY_SUBSTRINGS: Tuple[str, ...] = tuple(
    sorted(
        set(_FORBIDDEN_KEY_SUBSTRINGS)
        | {
            "margin",
            "profit",
            "revenue",
            "financing",
            "loan",
            "subvention",
            "subsidy",
            "grant_inr",
            "emi",
            "interest_rate",
            "interest_inr",
            "borrowing",
            "borrower",
            "credit",
            "discount_rate",
            "credential",
            "api_key",
            "apikey",
            "csrf",
            "cookie",
            "session",
            "invite",
            "linked_scenario",
            "supplier_private",
            "actual_upfront",
            "planned_upfront",
            "actual_annual",
            "planned_annual",
            "upfront_cost",
            "annual_extra",
            "savings_inr",
            "reference_code",
            "document_number",
            "internal_ref",
            "account",
            "consumer",
            "bill_number",
            "billnumber",
            "billing",
            "raw_document",
        }
    )
)

_REPORT_TO_PASSPORT_SYNC: Dict[str, str] = {
    ReportStatus.REVIEW_REQUIRED.value: PassportStatus.INVALIDATED.value,
    ReportStatus.DRAFT.value: PassportStatus.INVALIDATED.value,
    ReportStatus.READY_FOR_APPROVAL.value: PassportStatus.INVALIDATED.value,
    ReportStatus.WITHDRAWN.value: PassportStatus.WITHDRAWN.value,
    ReportStatus.SUPERSEDED.value: PassportStatus.SUPERSEDED.value,
}


class PassportError(ValueError):
    """Domain error with explicit HTTP status code for router translation."""

    def __init__(self, status_code: int, message: str) -> None:
        self.status_code = status_code
        super().__init__(message)


def ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def generate_reference_code() -> str:
    """Generate an opaque, non-authorising CSPRNG lookup code (192 bits of entropy)."""
    return secrets.token_urlsafe(24)


def hash_reference_code(reference_code: str) -> str:
    """Return SHA-256 hex digest of a reference code for safe audit/access logging."""
    return hashlib.sha256((reference_code or "").encode("utf-8")).hexdigest()


def build_verification_url(reference_code: str, *, base_url: Optional[str] = None) -> str:
    base = (base_url if base_url is not None else get_settings().app_base_url).strip().rstrip("/")
    url = f"{base}/#/passport/{reference_code}"
    byte_len = len(url.encode("utf-8"))
    if byte_len > MAX_QR_BYTES:
        raise PassportError(
            400,
            f"Configured APP_BASE_URL produces a QR URL of {byte_len} bytes (max {MAX_QR_BYTES} bytes).",
        )
    return url


def is_localhost_url(url: str) -> bool:
    try:
        host = (urlparse(url).hostname or "").strip().lower()
    except ValueError:
        return False
    return host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".localhost")


def _normalize_key(key: Any) -> str:
    """Normalize snake/camel/Pascal/hyphenated keys so variants cannot evade stripping."""
    import re

    text = str(key).strip()
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", text)
    text = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", text)
    return re.sub(r"[^0-9A-Za-z]+", "_", text).strip("_").lower()


def _is_forbidden_extra_key(key: str) -> bool:
    kl = _normalize_key(key)
    compact = kl.replace("_", "")
    for tok in _EXTRA_FORBIDDEN_KEY_SUBSTRINGS:
        tnorm = _normalize_key(tok)
        if tok in kl or tnorm in kl or tnorm.replace("_", "") in compact:
            return True
    return False


def strip_private_keys(obj: Any) -> Any:
    """Recursively strip any private financial, commercial, credential, or document keys."""
    if isinstance(obj, dict):
        cleaned: Dict[str, Any] = {}
        for k, v in obj.items():
            if _is_forbidden_extra_key(str(k)):
                continue
            cleaned[str(k)] = strip_private_keys(v)
        return cleaned
    if isinstance(obj, list):
        return [strip_private_keys(item) for item in obj]
    return obj


def _build_default_evidence_coverage_summary(
    db: ORMSession,
    report: Report,
    rev: ReportRevision,
    allowlisted: Dict[str, Any],
) -> Dict[str, Any]:
    snap = (
        db.get(CalculationSnapshot, rev.calculation_snapshot_id)
        if rev.calculation_snapshot_id
        else (
            db.get(CalculationSnapshot, report.calculation_snapshot_id)
            if report.calculation_snapshot_id
            else None
        )
    )
    inc = allowlisted.get("inclusions_summary") or {}
    exc = allowlisted.get("exclusions_summary") or {}
    return strip_private_keys(
        {
            "coverage_status": allowlisted.get("coverage_status"),
            "is_partial": bool(allowlisted.get("is_partial", False)),
            "included_lines_count": int(inc.get("total_included_lines") or 0),
            "excluded_lines_count": int(
                exc.get("total_excluded_lines") or allowlisted.get("exclusion_count") or 0
            ),
            "factor_versions_count": len(allowlisted.get("factor_versions") or []),
            "unresolved_count": int(snap.unresolved_count) if snap is not None else 0,
            "conflict_count": int(snap.conflict_count) if snap is not None else 0,
            "duplicate_count": int(snap.duplicate_count) if snap is not None else 0,
        }
    )


def _build_default_target_progress_summary(
    db: ORMSession,
    report: Report,
) -> Dict[str, Any]:
    targets = list(
        db.scalars(
            select(BuyerTarget).where(
                BuyerTarget.supplier_org_id == report.org_id,
                BuyerTarget.facility_id == report.facility_id,
                BuyerTarget.status.in_(["accepted", "in_progress", "achieved"]),
            )
        ).all()
    )
    safe_items: List[Dict[str, Any]] = []
    for t in targets:
        if t.buyer_relationship_id:
            rel = db.get(BuyerRelationship, t.buyer_relationship_id)
            if rel is None or rel.status != BuyerRelationshipStatus.APPROVED.value:
                continue
        safe_items.append(
            {
                "title": t.title,
                "target_period_label": t.target_period_label,
                "metric": t.metric,
                "scopes": list(t.scopes_json or []),
                "reduction_pct": str(t.reduction_pct),
                "status": t.status,
                "deadline_date": t.deadline_date.isoformat() if t.deadline_date else None,
                "achieved_at": t.achieved_at.isoformat() if t.achieved_at else None,
            }
        )
    status_counts = dict(sorted(Counter(item["status"] for item in safe_items).items()))
    return strip_private_keys(
        {
            "target_count": len(safe_items),
            "achieved_count": status_counts.get("achieved", 0),
            "statuses": status_counts,
            "targets": safe_items,
        }
    )


def _build_default_implementation_verified_summary(
    db: ORMSession,
    report: Report,
) -> Dict[str, Any]:
    items = list(
        db.scalars(
            select(ImplementationItem).where(
                ImplementationItem.org_id == report.org_id,
                ImplementationItem.facility_id == report.facility_id,
                ImplementationItem.status.in_(
                    ["implemented", "monitoring", "evaluated", "closed", "completed"]
                ),
            )
        ).all()
    )
    safe_items: List[Dict[str, Any]] = []
    for item in items:
        safe_items.append(
            {
                "title": item.title,
                "status": item.status,
                "verification_tier": item.verification_tier,
                "implemented_date": (
                    item.implemented_date.isoformat() if item.implemented_date else None
                ),
            }
        )
    tier_counts = dict(
        sorted(Counter(i["verification_tier"] or "unspecified" for i in safe_items).items())
    )
    return strip_private_keys(
        {
            "item_count": len(safe_items),
            "independently_verified_count": tier_counts.get("independently_verified", 0),
            "verification_tiers": tier_counts,
            "items": safe_items,
        }
    )


def build_consented_extra_fields(
    db: ORMSession,
    report: Report,
    rev: ReportRevision,
    allowlisted: Dict[str, Any],
    *,
    consented_extra_fields: Optional[Sequence[str]] = None,
    extra_field_values: Optional[Dict[str, Any]] = None,
) -> Tuple[List[str], Dict[str, Any]]:
    """Build strictly allowlisted, private-key-stripped optional passport fields."""
    if not consented_extra_fields:
        return [], {}

    requested: List[str] = []
    invalid: List[str] = []
    for raw in consented_extra_fields:
        name = str(raw).strip()
        if name not in ALLOWED_EXTRA_FIELDS:
            invalid.append(name)
        elif name not in requested:
            requested.append(name)

    if invalid:
        raise PassportError(
            422,
            f"Unsupported consented_extra_fields: {', '.join(invalid)}. "
            f"Allowed values: {', '.join(sorted(ALLOWED_EXTRA_FIELDS))}.",
        )

    provided = extra_field_values or {}
    extras: Dict[str, Any] = {}
    for field_name in requested:
        if field_name in provided and provided[field_name] is not None:
            extras[field_name] = strip_private_keys(provided[field_name])
        elif field_name == "boundary_note":
            extras["boundary_note"] = allowlisted.get("boundary_note") or report.boundary_note
        elif field_name == "evidence_coverage_summary":
            extras["evidence_coverage_summary"] = _build_default_evidence_coverage_summary(
                db, report, rev, allowlisted
            )
        elif field_name == "target_progress_summary":
            extras["target_progress_summary"] = _build_default_target_progress_summary(db, report)
        elif field_name == "implementation_verified_summary":
            extras["implementation_verified_summary"] = (
                _build_default_implementation_verified_summary(db, report)
            )

    return requested, strip_private_keys(extras)


def _qr_envelope(reference_code: str) -> Dict[str, Any]:
    url = build_verification_url(reference_code)
    qr = encode_qr(url, module_size=4, border=4)
    return {
        "verification_url": url,
        "is_localhost_url": is_localhost_url(url),
        "url_note": LOCALHOST_URL_NOTE,
        "qr_svg": qr["svg"],
        "qr_matrix": qr["matrix"],
        "qr_version": qr["version"],
        "qr_size": qr["size"],
    }


def _revision_is_approved_and_valid(rev: Optional[ReportRevision]) -> bool:
    if rev is None:
        return False
    if rev.invalidated_reason:
        return False
    return (
        rev.status_at_snapshot in _ISSUABLE_REPORT_STATUSES
        or rev.approval_date is not None
    )


def issue_passport(
    db: ORMSession,
    *,
    report: Report,
    actor_user_id: str,
    expires_at: Optional[datetime] = None,
    consented_extra_fields: Optional[Sequence[str]] = None,
    extra_field_values: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Issue a new Carbon Passport for an approved or shared report revision.

    Supersedes any previously active passport on the same report and stores
    ``superseded_by_passport_id``. Never mutates the 20-field buyer report allowlist.
    """
    if report.status not in _ISSUABLE_REPORT_STATUSES:
        raise PassportError(
            409,
            f"Cannot issue a Carbon Passport for a report in '{report.status}' status. "
            "Report must be 'approved' or 'shared'.",
        )

    rev = db.scalar(
        select(ReportRevision).where(
            ReportRevision.report_id == report.id,
            ReportRevision.revision == report.current_revision,
        )
    )
    if not _revision_is_approved_and_valid(rev):
        raise PassportError(
            409,
            "Current report revision is not approved or has been invalidated.",
        )
    assert rev is not None

    now = utc_now()
    expires_utc = ensure_utc(expires_at)
    if expires_utc is not None and expires_utc <= now:
        raise PassportError(422, "expires_at must be in the future.")

    base_allowlisted = filter_buyer_allowlist(rev.allowlisted_payload_json or {})
    consented_list, sanitized_extras = build_consented_extra_fields(
        db,
        report,
        rev,
        base_allowlisted,
        consented_extra_fields=consented_extra_fields,
        extra_field_values=extra_field_values,
    )

    reference_code = generate_reference_code()
    qr_data = _qr_envelope(reference_code)

    passport_payload: Dict[str, Any] = {
        "report_payload": base_allowlisted,
        "consented_extra_fields": consented_list,
        "extra_fields": sanitized_extras,
        "disclaimer": PASSPORT_DISCLAIMER,
        "certification_notice": CERTIFICATION_NOTICE,
        "revocation_notice": REVOCATION_NOTICE,
    }

    passport = CarbonPassport(
        reference_code=reference_code,
        report_id=report.id,
        report_revision=report.current_revision,
        supplier_org_id=report.org_id,
        facility_id=report.facility_id,
        period_id=report.period_id,
        status=PassportStatus.ACTIVE.value,
        passport_payload_json=passport_payload,
        consented_extra_fields_json=consented_list,
        issued_by_user_id=actor_user_id,
        approved_at=rev.approval_date or report.approved_at or now,
        expires_at=expires_utc,
        version=1,
    )
    db.add(passport)
    db.flush()

    # Supersede any prior active passport(s) on this report.
    prior_active = list(
        db.scalars(
            select(CarbonPassport).where(
                CarbonPassport.report_id == report.id,
                CarbonPassport.id != passport.id,
                CarbonPassport.status == PassportStatus.ACTIVE.value,
            )
        ).all()
    )
    superseded_ids: List[str] = []
    for old_p in prior_active:
        old_p.status = PassportStatus.SUPERSEDED.value
        old_p.superseded_by_passport_id = passport.id
        old_p.version += 1
        superseded_ids.append(old_p.id)

    log_audit_event(
        db,
        action="passport.issued",
        entity_type="carbon_passport",
        entity_id=passport.id,
        org_id=report.org_id,
        facility_id=report.facility_id,
        actor_user_id=actor_user_id,
        summary_safe="Carbon Passport issued for approved report revision.",
        metadata={
            "report_id": report.id,
            "report_revision": passport.report_revision,
            "reference_code_hash": hash_reference_code(reference_code),
            "consented_extra_fields": consented_list,
            "superseded_passport_ids": superseded_ids,
        },
    )
    db.commit()
    db.refresh(passport)

    return {
        "id": passport.id,
        "report_id": passport.report_id,
        "report_revision": passport.report_revision,
        "supplier_org_id": passport.supplier_org_id,
        "facility_id": passport.facility_id,
        "period_id": passport.period_id,
        "status": passport.status,
        "reference_code": passport.reference_code,
        "consented_extra_fields": consented_list,
        "approved_at": passport.approved_at.isoformat() if passport.approved_at else None,
        "expires_at": passport.expires_at.isoformat() if passport.expires_at else None,
        "issued_at": passport.created_at.isoformat() if passport.created_at else None,
        "superseded_passport_ids": superseded_ids,
        "report_payload": base_allowlisted,
        "extra_fields": sanitized_extras,
        "disclaimer": PASSPORT_DISCLAIMER,
        "certification_notice": CERTIFICATION_NOTICE,
        "revocation_notice": REVOCATION_NOTICE,
        "version": passport.version,
        **qr_data,
    }


def revoke_passport(
    db: ORMSession,
    *,
    passport: CarbonPassport,
    actor_user_id: str,
    reason: Optional[str] = None,
) -> Dict[str, Any]:
    if passport.status == PassportStatus.REVOKED.value:
        return {
            "id": passport.id,
            "report_id": passport.report_id,
            "report_revision": passport.report_revision,
            "status": passport.status,
            "revoked_at": passport.revoked_at.isoformat() if passport.revoked_at else None,
            "revocation_notice": REVOCATION_NOTICE,
            "disclaimer": PASSPORT_DISCLAIMER,
            "version": passport.version,
        }

    now = utc_now()
    passport.status = PassportStatus.REVOKED.value
    passport.revoked_at = now
    passport.version += 1

    log_audit_event(
        db,
        action="passport.revoked",
        entity_type="carbon_passport",
        entity_id=passport.id,
        org_id=passport.supplier_org_id,
        facility_id=passport.facility_id,
        actor_user_id=actor_user_id,
        summary_safe="Carbon Passport revoked by organisation owner.",
        metadata={
            "report_id": passport.report_id,
            "report_revision": passport.report_revision,
            "reference_code_hash": hash_reference_code(passport.reference_code),
            "reason": (reason or "").strip() or None,
        },
    )
    db.commit()
    db.refresh(passport)

    return {
        "id": passport.id,
        "report_id": passport.report_id,
        "report_revision": passport.report_revision,
        "status": passport.status,
        "revoked_at": passport.revoked_at.isoformat() if passport.revoked_at else None,
        "revocation_notice": REVOCATION_NOTICE,
        "disclaimer": PASSPORT_DISCLAIMER,
        "version": passport.version,
    }


def sync_passports_for_report(
    db: ORMSession,
    report_id: str,
    new_report_status: str,
    *,
    actor_user_id: Optional[str] = None,
) -> List[str]:
    """Synchronize active Carbon Passports when a report is invalidated, withdrawn, or superseded."""
    target_passport_status = _REPORT_TO_PASSPORT_SYNC.get((new_report_status or "").strip().lower())
    if not target_passport_status:
        return []

    active_passports = list(
        db.scalars(
            select(CarbonPassport).where(
                CarbonPassport.report_id == report_id,
                CarbonPassport.status == PassportStatus.ACTIVE.value,
            )
        ).all()
    )
    updated_ids: List[str] = []
    for p in active_passports:
        p.status = target_passport_status
        p.version += 1
        updated_ids.append(p.id)
        log_audit_event(
            db,
            action=f"passport.{target_passport_status}",
            entity_type="carbon_passport",
            entity_id=p.id,
            org_id=p.supplier_org_id,
            facility_id=p.facility_id,
            actor_user_id=actor_user_id,
            summary_safe=f"Active Carbon Passport moved to {target_passport_status} due to report status '{new_report_status}'.",
            metadata={
                "report_id": report_id,
                "report_revision": p.report_revision,
                "new_report_status": new_report_status,
                "reference_code_hash": hash_reference_code(p.reference_code),
            },
        )
    return updated_ids


def effective_passport_status(
    passport: CarbonPassport,
    report: Optional[Report],
    rev: Optional[ReportRevision],
    *,
    now: Optional[datetime] = None,
) -> str:
    """Resolve real-time passport state on every retrieval (lazy invalidation guard)."""
    cur_now = now or utc_now()
    if passport.status == PassportStatus.REVOKED.value:
        return PassportStatus.REVOKED.value
    if passport.status == PassportStatus.SUPERSEDED.value:
        return PassportStatus.SUPERSEDED.value
    if passport.status == PassportStatus.EXPIRED.value:
        return PassportStatus.EXPIRED.value
    if passport.status == PassportStatus.WITHDRAWN.value:
        return PassportStatus.WITHDRAWN.value
    if passport.status == PassportStatus.INVALIDATED.value:
        return PassportStatus.INVALIDATED.value
    if report is None:
        return PassportStatus.INVALIDATED.value
    if report.status == ReportStatus.WITHDRAWN.value:
        return PassportStatus.WITHDRAWN.value
    if report.status == ReportStatus.SUPERSEDED.value:
        return PassportStatus.SUPERSEDED.value
    if report.status in (
        ReportStatus.REVIEW_REQUIRED.value,
        ReportStatus.DRAFT.value,
        ReportStatus.READY_FOR_APPROVAL.value,
    ):
        return PassportStatus.INVALIDATED.value
    if not _revision_is_approved_and_valid(rev):
        return PassportStatus.INVALIDATED.value
    exp = ensure_utc(passport.expires_at)
    if exp is not None and exp <= cur_now:
        return PassportStatus.EXPIRED.value
    return PassportStatus.ACTIVE.value


def record_passport_access(
    db: ORMSession,
    *,
    reference_code: str,
    passport_id: Optional[str],
    accessor_user_id: Optional[str],
    accessor_org_id: Optional[str],
    outcome: str,
    route: str = "GET /api/reports/passport/verify/{reference_code}",
) -> PassportAccessLog:
    """Persist access log entry storing ONLY the SHA-256 hash of reference_code."""
    entry = PassportAccessLog(
        passport_id=passport_id,
        reference_code_hash=hash_reference_code(reference_code),
        accessor_user_id=accessor_user_id,
        accessor_org_id=accessor_org_id,
        outcome=outcome[:40],
        route=route[:80],
    )
    db.add(entry)
    db.flush()
    return entry


def list_passports_for_report(
    db: ORMSession,
    *,
    report: Report,
    include_qr_for_active: bool = True,
) -> List[Dict[str, Any]]:
    """List passports and secret-free access log summaries for a supplier-owned report."""
    passports = list(
        db.scalars(
            select(CarbonPassport)
            .where(CarbonPassport.report_id == report.id)
            .order_by(CarbonPassport.created_at.desc())
        ).all()
    )
    now = utc_now()
    dirty = False
    out: List[Dict[str, Any]] = []
    for p in passports:
        rev = db.scalar(
            select(ReportRevision).where(
                ReportRevision.report_id == report.id,
                ReportRevision.revision == p.report_revision,
            )
        )
        eff = effective_passport_status(p, report, rev, now=now)
        if eff != p.status and p.status == PassportStatus.ACTIVE.value:
            p.status = eff
            p.version += 1
            dirty = True

        logs = list(
            db.scalars(
                select(PassportAccessLog)
                .where(PassportAccessLog.passport_id == p.id)
                .order_by(PassportAccessLog.accessed_at.desc())
            ).all()
        )
        outcome_counts = dict(sorted(Counter(lg.outcome for lg in logs).items()))
        entry: Dict[str, Any] = {
            "id": p.id,
            "report_id": p.report_id,
            "report_revision": p.report_revision,
            "status": eff,
            "consented_extra_fields": list(p.consented_extra_fields_json or []),
            "approved_at": p.approved_at.isoformat() if p.approved_at else None,
            "expires_at": p.expires_at.isoformat() if p.expires_at else None,
            "revoked_at": p.revoked_at.isoformat() if p.revoked_at else None,
            "superseded_by_passport_id": p.superseded_by_passport_id,
            "issued_at": p.created_at.isoformat() if p.created_at else None,
            "version": p.version,
            "url_note": LOCALHOST_URL_NOTE,
            "disclaimer": PASSPORT_DISCLAIMER,
            "access_log_summary": {
                "total_attempts": len(logs),
                "by_outcome": outcome_counts,
                "last_accessed_at": (
                    logs[0].accessed_at.isoformat() if logs and logs[0].accessed_at else None
                ),
                "recent_events": [
                    {
                        "outcome": lg.outcome,
                        "reference_code_hash": lg.reference_code_hash,
                        "accessed_at": lg.accessed_at.isoformat() if lg.accessed_at else None,
                    }
                    for lg in logs[:10]
                ],
            },
        }
        if eff == PassportStatus.ACTIVE.value and include_qr_for_active:
            entry["reference_code"] = p.reference_code
            entry.update(_qr_envelope(p.reference_code))
        out.append(entry)

    if dirty:
        db.commit()
    return out


_NON_ACTIVE_MESSAGES: Dict[str, str] = {
    PassportStatus.REVOKED.value: (
        "This Carbon Passport has been revoked by the supplier organisation. "
        + REVOCATION_NOTICE
    ),
    PassportStatus.SUPERSEDED.value: (
        "This Carbon Passport has been superseded by a newer approved passport revision."
    ),
    PassportStatus.EXPIRED.value: "This Carbon Passport has expired and is no longer active.",
    PassportStatus.WITHDRAWN.value: "The underlying report for this Carbon Passport has been withdrawn.",
    PassportStatus.INVALIDATED.value: (
        "The underlying report revision was invalidated and requires recalculation and re-approval."
    ),
}


def build_verification_response(
    *,
    passport: CarbonPassport,
    effective_status: str,
    verification_role: str,
) -> Dict[str, Any]:
    """Build non-leaking verification response payload for active or inactive states."""
    if effective_status != PassportStatus.ACTIVE.value:
        return {
            "state": effective_status,
            "is_valid": False,
            "passport_id": passport.id,
            "report_revision": passport.report_revision,
            "message": _NON_ACTIVE_MESSAGES.get(
                effective_status, "This Carbon Passport is not active."
            ),
            "disclaimer": PASSPORT_DISCLAIMER,
            "revocation_notice": REVOCATION_NOTICE,
            "certification_notice": CERTIFICATION_NOTICE,
        }

    stored = passport.passport_payload_json or {}
    report_payload = filter_buyer_allowlist(stored.get("report_payload") or {})
    consented = [
        k for k in (passport.consented_extra_fields_json or []) if k in ALLOWED_EXTRA_FIELDS
    ]
    raw_extras = stored.get("extra_fields") or {}
    safe_extras = strip_private_keys(
        {k: raw_extras[k] for k in consented if k in raw_extras}
    )
    url = build_verification_url(passport.reference_code)

    return {
        "state": PassportStatus.ACTIVE.value,
        "is_valid": True,
        "verification_role": verification_role,
        "passport_id": passport.id,
        "report_id": passport.report_id,
        "report_revision": passport.report_revision,
        "approved_at": passport.approved_at.isoformat() if passport.approved_at else None,
        "expires_at": passport.expires_at.isoformat() if passport.expires_at else None,
        "issued_at": passport.created_at.isoformat() if passport.created_at else None,
        "is_localhost_url": is_localhost_url(url),
        "url_note": LOCALHOST_URL_NOTE,
        "report_payload": report_payload,
        "consented_extra_fields": consented,
        "extra_fields": safe_extras,
        "disclaimer": PASSPORT_DISCLAIMER,
        "revocation_notice": REVOCATION_NOTICE,
        "certification_notice": CERTIFICATION_NOTICE,
    }


def get_buyer_grant_for_passport(
    db: ORMSession,
    *,
    passport: CarbonPassport,
    active_grants: Iterable[AccessGrant],
    approved_rel_ids: set[str],
    supplier_org_id: str,
) -> Optional[AccessGrant]:
    """Return an active AccessGrant matching the exact passport report_revision AND an approved relationship."""
    for g in active_grants:
        if g.report_id != passport.report_id:
            continue
        if int(g.report_revision) != int(passport.report_revision):
            continue
        if g.supplier_org_id != supplier_org_id:
            continue
        # Require an active approved BuyerRelationship for buyer verification.
        if g.buyer_relationship_id:
            if g.buyer_relationship_id not in approved_rel_ids:
                continue
            rel = db.get(BuyerRelationship, g.buyer_relationship_id)
            if rel is None or rel.status != BuyerRelationshipStatus.APPROVED.value:
                continue
            return g
        if not approved_rel_ids:
            continue
        rel_match = db.scalar(
            select(BuyerRelationship).where(
                BuyerRelationship.id.in_(approved_rel_ids),
                BuyerRelationship.supplier_org_id == supplier_org_id,
                BuyerRelationship.status == BuyerRelationshipStatus.APPROVED.value,
            )
        )
        if rel_match is not None:
            return g
    return None


def get_passport_summary_for_buyer_chat(
    db: ORMSession,
    *,
    report_id: str,
    report_revision: int,
) -> Optional[Dict[str, Any]]:
    """Read-only helper for offline Carbon CFO / chat to inspect active passport metadata safely."""
    report = db.get(Report, report_id)
    if report is None or report.status != ReportStatus.SHARED.value:
        return None
    passport = db.scalar(
        select(CarbonPassport)
        .where(
            CarbonPassport.report_id == report_id,
            CarbonPassport.report_revision == report_revision,
        )
        .order_by(CarbonPassport.created_at.desc())
    )
    if passport is None:
        return None
    rev = db.scalar(
        select(ReportRevision).where(
            ReportRevision.report_id == report_id,
            ReportRevision.revision == report_revision,
        )
    )
    eff = effective_passport_status(passport, report, rev)
    return {
        "passport_id": passport.id,
        "report_id": report_id,
        "report_revision": report_revision,
        "state": eff,
        "is_valid": eff == PassportStatus.ACTIVE.value,
        "approved_at": passport.approved_at.isoformat() if passport.approved_at else None,
        "expires_at": passport.expires_at.isoformat() if passport.expires_at else None,
        "consented_extra_fields": list(passport.consented_extra_fields_json or []),
        "disclaimer": PASSPORT_DISCLAIMER,
    }
