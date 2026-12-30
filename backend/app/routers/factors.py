"""Versioned emission factor registry routes (reference, Demo v1, and org-custom immutable factors)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session as ORMSession

from ..db.models import (
    CalculationSnapshot,
    FactorReviewStatus,
    FactorVersion,
    MemberRole,
    Organisation,
    Session as DBSession,
    User,
)
from ..db.session import get_db
from ..models.schemas import (
    FactorCreateRequest,
    FactorImportRequest,
    FactorReviewRequest,
)
from ..security.audit import log_audit_event
from ..security.auth import (
    assert_org_access,
    get_current_session,
    get_current_user,
    require_csrf,
)
from ..services.factor_registry import (
    DEMO_V1_FACTORS,
    REFERENCE_PRESET_FACTORS,
    VERIFIED_PUBLISHED_REFERENCE_FACTORS,
    get_factor_audit_guidance,
    validate_factor_payload,
)

router = APIRouter(prefix="/factors", tags=["Emission Factor Registry"])


class FactorAdoptReferenceRequest(BaseModel):
    code: str = Field(min_length=1, max_length=120)
    version_tag: Optional[str] = Field(default=None, max_length=80)
    custom_code: Optional[str] = Field(default=None, min_length=1, max_length=120)
    custom_version_tag: Optional[str] = Field(default=None, min_length=1, max_length=80)
    effective_from: Optional[date] = None
    effective_to: Optional[date] = None


def _require_org_id(session_obj: DBSession) -> str:
    if not session_obj.active_org_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active organisation selected.",
        )
    return session_obj.active_org_id


def _used_factor_codes(db: ORMSession, org_id: str) -> set[tuple[str, str]]:
    snaps = list(
        db.scalars(
            select(CalculationSnapshot).where(CalculationSnapshot.org_id == org_id)
        ).all()
    )
    used: set[tuple[str, str]] = set()
    for snap in snaps:
        for ref in snap.factor_versions_used_json or []:
            if isinstance(ref, dict):
                code = str(ref.get("code") or "")
                ver = str(ref.get("version_tag") or "")
                if code:
                    used.add((code, ver))
    return used


def _infer_applicability(row: FactorVersion) -> str:
    if row.version_tag == "Demo v1":
        return "demo_sandbox_only"
    geo_l = (row.geography or "").lower()
    if "uk" in geo_l and "proxy" in geo_l:
        return "foreign_proxy_uk"
    if "benchmark" in geo_l:
        return "global_benchmark_epd_preferred"
    if row.verification_state == "verified_primary" and geo_l.startswith("india"):
        return "india_primary_national"
    if row.verification_state == "supplier_epd":
        return "supplier_epd"
    if row.org_id:
        return "org_custom"
    return "reference_unverified"


def _factor_row_to_dict(row: FactorVersion, used: set[tuple[str, str]]) -> Dict[str, Any]:
    return {
        "id": row.id,
        "org_id": row.org_id,
        "code": row.code,
        "activity": row.activity,
        "scope": int(row.scope),
        "category": row.category,
        "geography": row.geography,
        "unit": row.unit,
        "year": int(row.year),
        "value": float(row.value),
        "ghg_basis": row.ghg_basis,
        "publication": row.publication,
        "authority": row.publication,
        "source_citation": row.source_citation,
        "source_url": row.source_url,
        "page_or_table": row.page_or_table,
        "effective_from": row.effective_from.isoformat() if row.effective_from else None,
        "effective_to": row.effective_to.isoformat() if row.effective_to else None,
        "version_tag": row.version_tag,
        "original_unit": row.original_unit or row.unit,
        "conversion_factor": float(row.conversion_factor) if row.conversion_factor is not None else None,
        "conversion_note": row.conversion_note,
        "methodology": row.methodology,
        "verification_state": row.verification_state or ("illustrative" if row.is_illustrative else "org_custom"),
        "applicability_status": _infer_applicability(row),
        "biogenic_co2_memo_per_unit": (
            float(row.biogenic_co2_memo_per_unit)
            if row.biogenic_co2_memo_per_unit is not None
            else None
        ),
        "is_illustrative": bool(row.is_illustrative),
        "review_status": row.review_status,
        "immutable": (row.code, row.version_tag) in used,
        "tier": "demo" if row.version_tag == "Demo v1" else ("org" if row.org_id else "reference"),
    }


@router.get("/audit-guidance")
def get_factor_audit_guidance_endpoint(
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER, MemberRole.OPERATOR])
    return {
        "guidance": get_factor_audit_guidance(),
        "note": (
            "Published reference factors are never auto-applied to real organisation calculations. "
            "Owners must explicitly adopt (as draft) and approve each factor after verifying applicability."
        ),
    }


@router.get("/")
def list_factors_endpoint(
    scope: Optional[int] = Query(default=None, ge=1, le=3),
    category: Optional[str] = Query(default=None),
    geography: Optional[str] = Query(default=None),
    review_status: Optional[str] = Query(default=None),
    verification_state: Optional[str] = Query(default=None),
    is_illustrative: Optional[bool] = Query(default=None),
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER, MemberRole.OPERATOR])
    org = db.get(Organisation, org_id)
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organisation not found.")

    used = _used_factor_codes(db, org_id)
    db_rows = list(
        db.scalars(
            select(FactorVersion)
            .where(or_(FactorVersion.org_id == org_id, FactorVersion.org_id.is_(None)))
            .order_by(FactorVersion.code.asc())
        ).all()
    )
    items: List[Dict[str, Any]] = [_factor_row_to_dict(r, used) for r in db_rows]
    seen_keys = {(i["code"], i["version_tag"]) for i in items}

    # Include Demo v1 factors strictly for isolated demo sandbox orgs.
    if org.is_demo_sandbox:
        for df in DEMO_V1_FACTORS:
            if (df.code, df.version_tag) not in seen_keys:
                d = df.to_dict()
                d.update(
                    {
                        "id": None,
                        "org_id": org_id,
                        "value": float(df.value),
                        "immutable": (df.code, df.version_tag) in used,
                        "tier": "demo",
                    }
                )
                items.append(d)

    for rf in VERIFIED_PUBLISHED_REFERENCE_FACTORS:
        if (rf.code, rf.version_tag) not in seen_keys:
            d = rf.to_dict()
            d.update(
                {
                    "id": None,
                    "org_id": None,
                    "value": float(rf.value),
                    "immutable": True,
                    "tier": "published_reference",
                }
            )
            items.append(d)

    for rf in REFERENCE_PRESET_FACTORS:
        if (rf.code, rf.version_tag) not in seen_keys:
            d = rf.to_dict()
            d.update(
                {
                    "id": None,
                    "org_id": None,
                    "value": float(rf.value),
                    "immutable": True,
                    "tier": "reference",
                }
            )
            items.append(d)

    if scope is not None:
        items = [i for i in items if int(i["scope"]) == scope]
    if category:
        cat_l = category.strip().lower()
        items = [i for i in items if str(i.get("category") or "").lower() == cat_l]
    if geography:
        geo_l = geography.strip().lower()
        items = [i for i in items if geo_l in str(i.get("geography") or "").lower()]
    if review_status:
        rs_l = review_status.strip().lower()
        items = [i for i in items if str(i.get("review_status") or "").lower() == rs_l]
    if verification_state:
        vs_l = verification_state.strip().lower()
        items = [i for i in items if str(i.get("verification_state") or "").lower() == vs_l]
    if is_illustrative is not None:
        items = [i for i in items if bool(i.get("is_illustrative")) == is_illustrative]

    return items


@router.post("/", status_code=status.HTTP_201_CREATED)
def create_org_factor(
    payload: FactorCreateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])

    raw_payload = payload.model_dump(mode="json")
    raw_payload["review_status"] = "draft"
    validated, errors = validate_factor_payload(raw_payload)
    if validated is None or errors:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="; ".join(errors) if errors else "Please review the emission factor details.",
        )

    dup = db.scalar(
        select(FactorVersion).where(
            FactorVersion.org_id == org_id,
            FactorVersion.code == validated.code,
            FactorVersion.version_tag == validated.version_tag,
        )
    )
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A factor with this code and version_tag already exists in the organisation.",
        )

    row = FactorVersion(
        org_id=org_id,
        code=validated.code,
        activity=validated.activity,
        scope=str(validated.scope),
        category=validated.category,
        geography=validated.geography,
        unit=validated.unit,
        year=validated.year,
        value=Decimal(str(validated.value)),
        ghg_basis=validated.ghg_basis,
        publication=validated.publication,
        source_citation=validated.source_citation,
        source_url=validated.source_url,
        effective_from=payload.effective_from,
        effective_to=payload.effective_to,
        version_tag=validated.version_tag,
        page_or_table=validated.page_or_table,
        original_unit=validated.original_unit,
        conversion_factor=validated.conversion_factor,
        conversion_note=validated.conversion_note,
        methodology=validated.methodology,
        verification_state=validated.verification_state,
        biogenic_co2_memo_per_unit=validated.biogenic_co2_memo_per_unit,
        is_illustrative=validated.is_illustrative,
        review_status=FactorReviewStatus.DRAFT.value,
        created_by_user_id=user.id,
    )
    db.add(row)
    db.flush()

    log_audit_event(
        db,
        action="factor.created",
        entity_type="factor_version",
        entity_id=row.id,
        org_id=org_id,
        actor_user_id=user.id,
        summary_safe=f"Custom emission factor '{row.code}' ({row.version_tag}) created.",
    )
    db.commit()
    db.refresh(row)
    return _factor_row_to_dict(row, set())


@router.post("/import", status_code=status.HTTP_201_CREATED)
def import_org_factors(
    payload: FactorImportRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])

    created: List[Dict[str, Any]] = []
    skipped: List[str] = []
    for item in payload.factors:
        raw_payload = item.model_dump(mode="json")
        raw_payload["review_status"] = "draft"
        validated, errors = validate_factor_payload(raw_payload)
        if validated is None or errors:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="; ".join(errors) if errors else "Please review the emission factor details.",
            )

        dup = db.scalar(
            select(FactorVersion).where(
                FactorVersion.org_id == org_id,
                FactorVersion.code == validated.code,
                FactorVersion.version_tag == validated.version_tag,
            )
        )
        if dup is not None:
            skipped.append(f"{validated.code}:{validated.version_tag}")
            continue
        row = FactorVersion(
            org_id=org_id,
            code=validated.code,
            activity=validated.activity,
            scope=str(validated.scope),
            category=validated.category,
            geography=validated.geography,
            unit=validated.unit,
            year=validated.year,
            value=Decimal(str(validated.value)),
            ghg_basis=validated.ghg_basis,
            publication=validated.publication,
            source_citation=validated.source_citation,
            source_url=validated.source_url,
            effective_from=item.effective_from,
            effective_to=item.effective_to,
            version_tag=validated.version_tag,
            page_or_table=validated.page_or_table,
            original_unit=validated.original_unit,
            conversion_factor=validated.conversion_factor,
            conversion_note=validated.conversion_note,
            methodology=validated.methodology,
            verification_state=validated.verification_state,
            biogenic_co2_memo_per_unit=validated.biogenic_co2_memo_per_unit,
            is_illustrative=validated.is_illustrative,
            review_status=FactorReviewStatus.DRAFT.value,
            created_by_user_id=user.id,
        )
        db.add(row)
        db.flush()
        created.append(_factor_row_to_dict(row, set()))

    log_audit_event(
        db,
        action="factor.imported",
        entity_type="factor_version",
        org_id=org_id,
        actor_user_id=user.id,
        summary_safe=f"Imported {len(created)} custom emission factor(s); skipped {len(skipped)} duplicates.",
    )
    db.commit()
    return {
        "created_count": len(created),
        "imported_count": len(created),
        "skipped": skipped,
        "factors": created,
    }


@router.post("/adopt-reference", status_code=status.HTTP_201_CREATED)
def adopt_reference_factor(
    payload: FactorAdoptReferenceRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    """Copies a published reference factor into an org-scoped DRAFT factor.

    Never auto-approves; owners must explicitly review applicability and approve
    via ``PATCH /api/factors/{factor_id}/review``. Demo v1 factors cannot be adopted.
    """
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])

    # Explicitly reject Demo v1 factors from adoption into real org registries.
    if any(df.code == payload.code for df in DEMO_V1_FACTORS):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Demo v1 illustrative factors cannot be adopted into an organisation factor registry.",
        )

    matches = [
        f
        for f in (*VERIFIED_PUBLISHED_REFERENCE_FACTORS, *REFERENCE_PRESET_FACTORS)
        if f.code == payload.code and (payload.version_tag is None or f.version_tag == payload.version_tag)
    ]
    if not matches:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Published or preset reference factor {payload.code!r} not found.",
        )
    ref = matches[0]
    target_code = (payload.custom_code or ref.code).strip()
    target_ver = (payload.custom_version_tag or ref.version_tag).strip()

    dup = db.scalar(
        select(FactorVersion).where(
            FactorVersion.org_id == org_id,
            FactorVersion.code == target_code,
            FactorVersion.version_tag == target_ver,
        )
    )
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A factor with this code and version_tag already exists in the organisation.",
        )

    eff_from = payload.effective_from
    if eff_from is None:
        eff_from = date.fromisoformat(ref.effective_from) if ref.effective_from else date(ref.year, 1, 1)
    eff_to = payload.effective_to
    if eff_to is None and ref.effective_to:
        eff_to = date.fromisoformat(ref.effective_to)
    if eff_to is not None and eff_from > eff_to:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="effective_from must be on or before effective_to.",
        )

    # Preserve is_illustrative=False ONLY for verified primary published references;
    # legacy unverified presets always remain flagged illustrative.
    is_verified_ref = ref in VERIFIED_PUBLISHED_REFERENCE_FACTORS
    row = FactorVersion(
        org_id=org_id,
        code=target_code,
        activity=ref.activity,
        scope=str(ref.scope),
        category=ref.category,
        geography=ref.geography,
        unit=ref.unit,
        year=ref.year,
        value=Decimal(str(ref.value)),
        ghg_basis=ref.ghg_basis,
        publication=ref.publication,
        source_citation=ref.source_citation,
        source_url=ref.source_url,
        effective_from=eff_from,
        effective_to=eff_to,
        version_tag=target_ver,
        page_or_table=ref.page_or_table,
        original_unit=ref.original_unit or ref.unit,
        conversion_factor=ref.conversion_factor,
        conversion_note=ref.conversion_note,
        methodology=ref.methodology,
        verification_state=ref.verification_state,
        biogenic_co2_memo_per_unit=ref.biogenic_co2_memo_per_unit,
        is_illustrative=bool(ref.is_illustrative) or not is_verified_ref,
        review_status=FactorReviewStatus.DRAFT.value,
        created_by_user_id=user.id,
    )
    db.add(row)
    db.flush()

    log_audit_event(
        db,
        action="factor.adopted_reference",
        entity_type="factor_version",
        entity_id=row.id,
        org_id=org_id,
        actor_user_id=user.id,
        summary_safe=(
            f"Adopted reference factor '{ref.code}' ({ref.version_tag}) as org draft "
            f"'{row.code}' ({row.version_tag}); owner approval still required."
        ),
    )
    db.commit()
    db.refresh(row)
    out = _factor_row_to_dict(row, set())
    out["applicability_status"] = ref.applicability_status
    out["requires_owner_approval"] = True
    return out


@router.patch("/{factor_id}/review")
def review_org_factor(
    factor_id: str,
    payload: FactorReviewRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> Dict[str, Any]:
    org_id = _require_org_id(session_obj)
    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])

    row = db.scalar(
        select(FactorVersion).where(
            FactorVersion.id == factor_id,
            FactorVersion.org_id == org_id,
        )
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organisation custom factor not found.",
        )

    used = _used_factor_codes(db, org_id)
    if (row.code, row.version_tag) in used and payload.review_status != FactorReviewStatus.RETIRED.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Factor version has already been used in a calculation snapshot and is immutable. Create a new version tag instead.",
        )

    row.review_status = payload.review_status
    log_audit_event(
        db,
        action="factor.reviewed",
        entity_type="factor_version",
        entity_id=row.id,
        org_id=org_id,
        actor_user_id=user.id,
        summary_safe=f"Factor '{row.code}' ({row.version_tag}) review status set to {row.review_status}.",
    )
    db.commit()
    db.refresh(row)
    return _factor_row_to_dict(row, used)
