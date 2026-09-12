from fastapi import APIRouter, HTTPException
from typing import List
from ..models.schemas import AuditInput, CircularIntervention
from ..services.emission_engine import run_audit
from ..services.circular_recommender import generate_recommendations

router = APIRouter(prefix="/recommend", tags=["Circular Interventions"])

@router.post("/generate", response_model=List[CircularIntervention])
def get_recommendations(audit_input: AuditInput) -> List[CircularIntervention]:
    if not audit_input.stages:
        raise HTTPException(status_code=400, detail="At least one process stage is required.")
    audit_result = run_audit(audit_input)
    return generate_recommendations(audit_input, audit_result)
