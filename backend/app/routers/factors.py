"""Versioned emission factor registry routes (reference, Demo v1, and org-custom immutable factors)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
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
    validate_factor_payload,
)

router = APIRouter(prefix="/factors", tags=["Emission Factor Registry"])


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
        "source_citation": row.source_citation,
        "source_url": row.source_url,
        "effective_from": row.effective_from.isoformat() if row.effective_from else None,
        "effective_to": row.effective_to.isoformat() if row.effective_to else None,
        "version_tag": row.version_tag,
        "is_illustrative": bool(row.is_illustrative),
        "review_status": row.review_status,
        "immutable": (row.code, row.version_tag) in used,
        "tier": "demo" if row.version_tag == "Demo v1" else ("org" if row.org_id else "reference"),
    }


@router.get("/")
def list_factors_endpoint(
    scope: Optional[int] = Query(default=None, ge=1, le=3),
    category: Optional[str] = Query(default=None),
    geography: Optional[str] = Query(default=None),
    review_status: Optional[str] = Query(default=None),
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
            detail="; ".join(errors) if errors else "Invalid factor payload.",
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
                detail="; ".join(errors) if errors else "Invalid factor payload.",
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
    return {"created_count": len(created), "skipped": skipped, "factors": created}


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
