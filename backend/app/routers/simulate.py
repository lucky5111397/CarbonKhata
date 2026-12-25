"""Legacy-compatible what-if scenario simulation route."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request

from ..db.models import Session as DBSession
from ..models.schemas import SimulationRequest, SimulationResult
from ..security.auth import SESSION_COOKIE_NAME, get_optional_session, require_csrf
from ..services.scenario_simulator import run_simulation

router = APIRouter(prefix="/simulate", tags=["Scenario Simulation"])


def _csrf_if_session_cookie(
    request: Request,
    session_obj: Optional[DBSession] = Depends(get_optional_session),
) -> None:
    if request.cookies.get(SESSION_COOKIE_NAME):
        require_csrf(request, session_obj)


@router.post(
    "/scenario",
    response_model=SimulationResult,
    dependencies=[Depends(_csrf_if_session_cookie)],
)
def simulate_scenario(sim_request: SimulationRequest) -> SimulationResult:
    if not sim_request.audit_input.stages:
        raise HTTPException(status_code=400, detail="At least one process stage is required.")
    return run_simulation(
        sim_request,
        electricity_factor_kg_per_kwh=sim_request.electricity_factor_kg_per_kwh,
    )
