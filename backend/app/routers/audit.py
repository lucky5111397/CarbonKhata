from fastapi import APIRouter, HTTPException, UploadFile, File
from typing import Dict, Any
from ..models.schemas import AuditInput, AuditResult, ParsedBillResponse, TariffSchedule, QuickEstimateRequest
from ..models.data_presets import PRESET_AUDITS
from ..services.emission_engine import run_audit
from ..services.bill_extractor import parse_utility_document
from ..services.tariff_service import get_tariff_schedule
from ..services.quick_estimator import estimate_plant_stages

router = APIRouter(prefix="/audit", tags=["Audit & Hotspots"])

@router.post("/quick-estimate", response_model=AuditInput)
def quick_estimate(request: QuickEstimateRequest) -> AuditInput:
    return estimate_plant_stages(request)

@router.post("/calculate", response_model=AuditResult)
def calculate_audit(audit_input: AuditInput) -> AuditResult:
    if not audit_input.stages:
        raise HTTPException(status_code=400, detail="At least one process stage is required.")
    return run_audit(audit_input)

@router.post("/parse-bill", response_model=ParsedBillResponse)
async def parse_bill(file: UploadFile = File(...)) -> ParsedBillResponse:
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    filename = file.filename or "utility_bill.txt"
    return parse_utility_document(content, filename)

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
        }
        for key, preset in PRESET_AUDITS.items()
    }

@router.get("/presets/{preset_key}", response_model=AuditInput)
def get_preset(preset_key: str) -> AuditInput:
    normalized = preset_key.lower()
    if normalized not in PRESET_AUDITS:
        raise HTTPException(status_code=404, detail=f"Preset '{preset_key}' not found.")
    return PRESET_AUDITS[normalized]

