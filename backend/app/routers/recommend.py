"""Legacy-compatible circular intervention recommendations route."""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request

from ..db.models import Session as DBSession
from ..models.schemas import AuditInput, CircularIntervention
from ..security.auth import SESSION_COOKIE_NAME, get_optional_session, require_csrf
from ..services.circular_recommender import generate_recommendations
from ..services.emission_engine import run_audit

router = APIRouter(prefix="/recommend", tags=["Circular Interventions"])


def _csrf_if_session_cookie(
    request: Request,
    session_obj: Optional[DBSession] = Depends(get_optional_session),
) -> None:
    if request.cookies.get(SESSION_COOKIE_NAME):
        require_csrf(request, session_obj)


@router.post(
    "/generate",
    response_model=List[CircularIntervention],
    dependencies=[Depends(_csrf_if_session_cookie)],
)
def get_recommendations(audit_input: AuditInput) -> List[CircularIntervention]:
    if not audit_input.stages:
        raise HTTPException(status_code=400, detail="At least one process stage is required.")
    audit_result = run_audit(audit_input)
    return generate_recommendations(audit_input, audit_result)
