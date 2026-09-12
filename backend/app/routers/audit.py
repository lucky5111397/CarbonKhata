from fastapi import APIRouter, HTTPException
from typing import Dict, Any
from ..models.schemas import AuditInput, AuditResult
from ..models.data_presets import PRESET_AUDITS
from ..services.emission_engine import run_audit

router = APIRouter(prefix="/audit", tags=["Audit & Hotspots"])

@router.post("/calculate", response_model=AuditResult)
def calculate_audit(audit_input: AuditInput) -> AuditResult:
    if not audit_input.stages:
        raise HTTPException(status_code=400, detail="At least one process stage is required.")
    return run_audit(audit_input)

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
