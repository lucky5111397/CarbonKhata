from typing import Dict, List, Tuple
from ..models.schemas import (
    AuditInput,
    AuditResult,
    ProcessStage,
    StageEmissionBreakdown,
)

FUEL_EMISSION_FACTORS: Dict[str, float] = {
    "coal": 2.42,
    "natural_gas": 2.05,
    "diesel": 2.68,
    "furnace_oil": 3.18,
    "lpg": 2.98,
    "biomass": 0.08,
    "none": 0.0,
}

GRID_EMISSION_FACTORS: Dict[str, float] = {
    "INDIA_WEST": 0.81,
    "INDIA_NORTH": 0.84,
    "INDIA_SOUTH": 0.72,
    "INDIA_EAST": 0.95,
    "GLOBAL_DEFAULT": 0.48,
}

MATERIAL_EMISSION_FACTORS: Dict[str, float] = {
    "raw_cotton": 1.85,
    "virgin_polyester": 4.30,
    "recycled_polyester": 1.40,
    "caustic_soda": 1.25,
    "reactive_dye": 5.90,
    "virgin_steel": 2.15,
    "scrap_steel": 0.52,
    "virgin_aluminium": 11.80,
    "recycled_aluminium": 0.85,
    "organic_solvents": 3.40,
    "process_water": 0.0003,
    "pig_iron": 1.95,
    "milk_raw": 1.10,
    "packaging_cardboard": 0.80,
    "general": 1.50,
}

WASTE_EMISSION_FACTORS: Dict[str, float] = {
    "discharged": 0.45,
    "landfill": 1.15,
    "recycled_offsite": 0.09,
    "incinerated": 1.85,
    "vented": 0.95,
}

def resolve_material_factor(material_name: str) -> float:
    normalized = material_name.lower().replace("-", "_").replace(" ", "_")
    for key, factor in MATERIAL_EMISSION_FACTORS.items():
        if key in normalized:
            return factor
    return MATERIAL_EMISSION_FACTORS["general"]

def resolve_waste_factor(treatment: str) -> float:
    normalized = treatment.lower().replace(" ", "_") if treatment else "discharged"
    return WASTE_EMISSION_FACTORS.get(normalized, 0.40)

def calculate_stage_emissions(stage: ProcessStage, grid_factor: float) -> Tuple[float, float, float]:
    fuel_key = (stage.fuel_type or "none").lower().replace(" ", "_")
    fuel_factor = FUEL_EMISSION_FACTORS.get(fuel_key, 0.0)
    scope1 = stage.fuel_consumption_amount * fuel_factor

    scope2 = stage.electricity_kwh * grid_factor

    scope3_materials = sum(
        mat.amount_kg * resolve_material_factor(mat.name)
        for mat in stage.raw_materials
    )
    scope3_waste = sum(
        w.amount_kg * resolve_waste_factor(w.treatment_method or "discharged")
        for w in stage.waste_streams
    )
    scope3 = scope3_materials + scope3_waste

    return scope1, scope2, scope3

def compute_circularity_index(audit: AuditInput) -> float:
    total_materials = sum(
        sum(m.amount_kg for m in stage.raw_materials)
        for stage in audit.stages
    )
    total_waste = sum(
        sum(w.amount_kg for w in stage.waste_streams)
        for stage in audit.stages
    )
    recycled_waste = sum(
        sum(w.amount_kg for w in stage.waste_streams if (w.treatment_method or "").lower() == "recycled_offsite")
        for stage in audit.stages
    )
    recycled_input = sum(
        sum(m.amount_kg for m in stage.raw_materials if "recycled" in m.name.lower() or "scrap" in m.name.lower())
        for stage in audit.stages
    )

    if total_materials == 0 and total_waste == 0:
        return 50.0

    material_circularity = (recycled_input / total_materials * 50.0) if total_materials > 0 else 0.0
    waste_circularity = (recycled_waste / total_waste * 50.0) if total_waste > 0 else 0.0

    score = material_circularity + waste_circularity
    return round(max(5.0, min(95.0, score)), 1)

def run_audit(audit: AuditInput) -> AuditResult:
    grid_factor = GRID_EMISSION_FACTORS.get(audit.grid_region, GRID_EMISSION_FACTORS["INDIA_WEST"])
    
    stage_data = []
    total_scope1 = 0.0
    total_scope2 = 0.0
    total_scope3 = 0.0

    for stage in audit.stages:
        s1, s2, s3 = calculate_stage_emissions(stage, grid_factor)
        stage_total = s1 + s2 + s3
        total_scope1 += s1
        total_scope2 += s2
        total_scope3 += s3
        stage_data.append({
            "stage": stage,
            "s1": s1,
            "s2": s2,
            "s3": s3,
            "total": stage_total,
        })

    grand_total_kg = total_scope1 + total_scope2 + total_scope3
    grand_total_safe = grand_total_kg if grand_total_kg > 0 else 1.0

    stage_data.sort(key=lambda x: x["total"], reverse=True)

    running_cumulative = 0.0
    breakdowns: List[StageEmissionBreakdown] = []

    for item in stage_data:
        stg = item["stage"]
        s_total = item["total"]
        pct = (s_total / grand_total_safe) * 100.0
        running_cumulative += pct

        prev_cumulative = running_cumulative - pct
        is_hotspot = (prev_cumulative < 80.0) or (pct >= 20.0) or (len(breakdowns) == 0)

        if pct >= 35.0:
            severity = "Critical Hotspot"
        elif pct >= 18.0:
            severity = "High Hotspot"
        elif pct >= 8.0:
            severity = "Moderate Leak"
        else:
            severity = "Low / Baseline"

        s1, s2, s3 = item["s1"], item["s2"], item["s3"]
        if s1 >= s2 and s1 >= s3 and s1 > 0:
            leak_type = "thermal_combustion_inefficiency"
        elif s2 >= s1 and s2 >= s3 and s2 > 0:
            leak_type = "grid_electricity_overdraw"
        elif s3 > 0:
            leak_type = "embedded_material_waste_stream"
        else:
            leak_type = "nominal_operational"

        efficiency = max(10.0, min(95.0, 100.0 - pct * 1.5))

        breakdowns.append(StageEmissionBreakdown(
            stage_id=stg.id,
            stage_name=stg.name,
            category=stg.category,
            scope1_co2e_kg=round(s1, 2),
            scope2_co2e_kg=round(s2, 2),
            scope3_co2e_kg=round(s3, 2),
            total_co2e_kg=round(s_total, 2),
            percentage_of_total=round(pct, 2),
            cumulative_percentage=round(min(100.0, running_cumulative), 2),
            is_pareto_hotspot=is_hotspot,
            leak_point_type=leak_type,
            leak_severity=severity,
            efficiency_score=round(efficiency, 1),
        ))

    hotspots = [b for b in breakdowns if b.is_pareto_hotspot]

    total_output = sum(s.monthly_production_output_kg for s in audit.stages)
    intensity = (grand_total_kg / total_output) if total_output > 0 else 0.0

    circularity = compute_circularity_index(audit)

    return AuditResult(
        facility_name=audit.facility_name,
        industry_type=audit.industry_type,
        location=audit.location,
        reporting_period=audit.reporting_period,
        grid_region=audit.grid_region,
        total_emissions_co2e_kg=round(grand_total_kg, 2),
        total_emissions_co2e_tonnes=round(grand_total_kg / 1000.0, 3),
        scope1_total_kg=round(total_scope1, 2),
        scope2_total_kg=round(total_scope2, 2),
        scope3_total_kg=round(total_scope3, 2),
        scope1_percentage=round((total_scope1 / grand_total_safe) * 100.0, 1),
        scope2_percentage=round((total_scope2 / grand_total_safe) * 100.0, 1),
        scope3_percentage=round((total_scope3 / grand_total_safe) * 100.0, 1),
        total_production_output_kg=round(total_output, 2),
        emission_intensity_kg_per_unit=round(intensity, 3),
        circularity_index=circularity,
        stage_breakdowns=breakdowns,
        hotspots=hotspots,
    )
