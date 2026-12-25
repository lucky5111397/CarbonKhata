"""Legacy-compatible audit, bill extraction preview, tariff, and preset routes."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile

from ..db.models import Session as DBSession
from ..models.data_presets import PRESET_AUDITS, PRESET_METADATA
from ..models.schemas import (
    AuditInput,
    AuditResult,
    ParsedBillResponse,
    QuickEstimateRequest,
    TariffSchedule,
)
from ..security.auth import SESSION_COOKIE_NAME, get_optional_session, require_csrf
from ..services.bill_extractor import parse_utility_document
from ..services.document_storage import MAX_UPLOAD_BYTES
from ..services.emission_engine import run_audit
from ..services.quick_estimator import estimate_plant_stages
from ..services.tariff_service import get_tariff_schedule

router = APIRouter(prefix="/audit", tags=["Audit & Hotspots"])


def _csrf_if_session_cookie(
    request: Request,
    session_obj: Optional[DBSession] = Depends(get_optional_session),
) -> None:
    if request.cookies.get(SESSION_COOKIE_NAME):
        require_csrf(request, session_obj)


@router.post(
    "/quick-estimate",
    response_model=AuditInput,
    dependencies=[Depends(_csrf_if_session_cookie)],
)
def quick_estimate(request: QuickEstimateRequest) -> AuditInput:
    return estimate_plant_stages(request)


@router.post(
    "/calculate",
    response_model=AuditResult,
    dependencies=[Depends(_csrf_if_session_cookie)],
)
def calculate_audit(audit_input: AuditInput) -> AuditResult:
    if not audit_input.stages:
        raise HTTPException(status_code=400, detail="At least one process stage is required.")
    return run_audit(audit_input)


@router.post(
    "/parse-bill",
    response_model=ParsedBillResponse,
    dependencies=[Depends(_csrf_if_session_cookie)],
)
async def parse_bill(
    file: UploadFile = File(...),
    consent_mode: str = Form(default="local_only"),
) -> ParsedBillResponse:
    if consent_mode not in ("local_only", "amd_only", "amd_with_gemini_fallback"):
        raise HTTPException(status_code=400, detail="Invalid consent_mode.")
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Uploaded file exceeds 15 MiB limit.")
    filename = file.filename or "utility_bill.txt"
    return parse_utility_document(
        content,
        filename,
        consent_mode=consent_mode,
        declared_mime=file.content_type,
    )


@router.get("/tariffs", response_model=TariffSchedule)
def get_tariffs(category: str = "HTP-I") -> TariffSchedule:
    return get_tariff_schedule(category)


@router.get("/presets")
def list_presets() -> Dict[str, Any]:
    return {
        key: {
            "key": key,
            "facility_name": preset.facility_name,
            "industry_type": preset.industry_type,
            "location": preset.location,
            "stages_count": len(preset.stages),
            "is_illustrative": bool(PRESET_METADATA.get(key, {}).get("is_illustrative", True)),
        }
        for key, preset in PRESET_AUDITS.items()
    }


@router.get("/presets/{preset_key}", response_model=AuditInput)
def get_preset(preset_key: str) -> AuditInput:
    normalized = preset_key.lower()
    if normalized not in PRESET_AUDITS:
        raise HTTPException(status_code=404, detail=f"Preset '{preset_key}' not found.")
    return PRESET_AUDITS[normalized]
