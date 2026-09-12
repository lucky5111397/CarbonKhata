from fastapi import APIRouter, HTTPException
from ..models.schemas import SimulationRequest, SimulationResult
from ..services.scenario_simulator import run_simulation

router = APIRouter(prefix="/simulate", tags=["Scenario Simulation"])

@router.post("/scenario", response_model=SimulationResult)
def simulate_scenario(sim_request: SimulationRequest) -> SimulationResult:
    if not sim_request.audit_input.stages:
        raise HTTPException(status_code=400, detail="At least one process stage is required.")
    return run_simulation(sim_request)
