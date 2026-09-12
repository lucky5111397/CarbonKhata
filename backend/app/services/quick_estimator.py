import uuid
from typing import List, Dict, Any
from ..models.schemas import QuickEstimateRequest, AuditInput, ProcessStage, MaterialInput, WasteOutput

# Prevailing industrial fuel price benchmarks in Gujarat (INR per unit)
FUEL_PRICE_BENCHMARKS = {
    "coal": {"price_per_unit_inr": 7.50, "unit": "kg", "name": "Steam Coal (Grade G11)"},
    "natural_gas": {"price_per_unit_inr": 52.00, "unit": "m3", "name": "Piped Natural Gas (PNG)"},
    "diesel": {"price_per_unit_inr": 92.00, "unit": "L", "name": "High Speed Diesel (HSD)"},
    "biomass": {"price_per_unit_inr": 6.00, "unit": "kg", "name": "Agricultural Biomass Briquettes"},
    "furnace_oil": {"price_per_unit_inr": 55.00, "unit": "L", "name": "Industrial Furnace Oil"},
    "lpg": {"price_per_unit_inr": 85.00, "unit": "kg", "name": "Commercial LPG"},
}

# GERC HTP-I effective rate for Gujarat industrial power
GERC_EFFECTIVE_KWH_RATE = 8.42

SECTOR_STAGES_CONFIG: Dict[str, List[Dict[str, Any]]] = {
    "textile": [
        {
            "name": "Boiler & Steam Generation",
            "category": "thermal",
            "elec_pct": 0.15,
            "fuel_pct": 1.0,
            "raw_materials": [
                {"name": "Softened Water", "ratio_to_output": 2.2, "cost_per_kg_inr": 0.08}
            ],
            "waste_streams": [
                {"name": "Boiler Flue Gas Stack Heat", "ratio_to_output": 0.12, "waste_type": "thermal_loss", "treatment_method": "vented"},
                {"name": "Boiler Bottom & Fly Ash", "ratio_to_output": 0.04, "waste_type": "solid_ash", "treatment_method": "landfill"}
            ],
            "output_ratio": 1.0
        },
        {
            "name": "Dyeing & Wet Processing",
            "category": "chemical",
            "elec_pct": 0.45,
            "fuel_pct": 0.0,
            "raw_materials": [
                {"name": "Grey Fabric Feedstock", "ratio_to_output": 1.05, "cost_per_kg_inr": 160.0},
                {"name": "Reactive Dyes & Glauber Salts", "ratio_to_output": 0.08, "cost_per_kg_inr": 220.0}
            ],
            "waste_streams": [
                {"name": "High TDS/COD Dye Effluent", "ratio_to_output": 4.5, "waste_type": "chemical_effluent", "treatment_method": "discharged"}
            ],
            "output_ratio": 1.0
        },
        {
            "name": "Stenter & Heat Setting Finishing",
            "category": "thermal",
            "elec_pct": 0.25,
            "fuel_pct": 0.0,
            "raw_materials": [
                {"name": "Softening & Wetting Chemicals", "ratio_to_output": 0.03, "cost_per_kg_inr": 180.0}
            ],
            "waste_streams": [
                {"name": "Stenter Hot Exhaust Air", "ratio_to_output": 0.08, "waste_type": "thermal_loss", "treatment_method": "vented"},
                {"name": "Fabric Selvedge Trimmings", "ratio_to_output": 0.03, "waste_type": "textile_scrap", "treatment_method": "discharged"}
            ],
            "output_ratio": 0.98
        },
        {
            "name": "Effluent Treatment Plant (ETP)",
            "category": "effluent",
            "elec_pct": 0.15,
            "fuel_pct": 0.0,
            "raw_materials": [
                {"name": "Lime & Poly-Aluminium Chloride (PAC)", "ratio_to_output": 0.025, "cost_per_kg_inr": 14.0}
            ],
            "waste_streams": [
                {"name": "Dewatered ETP Chemical Sludge", "ratio_to_output": 0.07, "waste_type": "hazardous_sludge", "treatment_method": "landfill"},
                {"name": "Treated Effluent Discharge", "ratio_to_output": 4.2, "waste_type": "treated_water", "treatment_method": "recycled"}
            ],
            "output_ratio": 1.0
        }
    ],
    "foundry": [
        {
            "name": "Induction Melting Furnace",
            "category": "thermal",
            "elec_pct": 0.60,
            "fuel_pct": 0.0,
            "raw_materials": [
                {"name": "Pig Iron & Steel Scrap", "ratio_to_output": 1.15, "cost_per_kg_inr": 42.0},
                {"name": "Ferrosilicon & Carbon Raiser", "ratio_to_output": 0.03, "cost_per_kg_inr": 85.0}
            ],
            "waste_streams": [
                {"name": "Furnace Slag", "ratio_to_output": 0.08, "waste_type": "metallurgical_slag", "treatment_method": "landfill"},
                {"name": "Induction Baghouse Dust", "ratio_to_output": 0.015, "waste_type": "hazardous_dust", "treatment_method": "landfill"}
            ],
            "output_ratio": 1.0
        },
        {
            "name": "Sand Preparation & Mold Making",
            "category": "mechanical",
            "elec_pct": 0.15,
            "fuel_pct": 0.30,
            "raw_materials": [
                {"name": "Silica Sand & Bentonite Clay", "ratio_to_output": 0.40, "cost_per_kg_inr": 6.50}
            ],
            "waste_streams": [
                {"name": "Spent Foundry Core Sand", "ratio_to_output": 0.18, "waste_type": "solid_waste", "treatment_method": "landfill"}
            ],
            "output_ratio": 1.0
        },
        {
            "name": "Pouring, Cooling & Shakeout",
            "category": "thermal",
            "elec_pct": 0.15,
            "fuel_pct": 0.70,
            "raw_materials": [
                {"name": "Inoculants & Mold Wash", "ratio_to_output": 0.015, "cost_per_kg_inr": 110.0}
            ],
            "waste_streams": [
                {"name": "Runners, Risers & Gating Scrap", "ratio_to_output": 0.14, "waste_type": "metal_scrap", "treatment_method": "recycled"}
            ],
            "output_ratio": 0.96
        },
        {
            "name": "Shot Blasting & Fettling",
            "category": "mechanical",
            "elec_pct": 0.10,
            "fuel_pct": 0.0,
            "raw_materials": [
                {"name": "Steel Shots & Grinding Discs", "ratio_to_output": 0.01, "cost_per_kg_inr": 75.0}
            ],
            "waste_streams": [
                {"name": "Shot Blast Dust & Metal Swarf", "ratio_to_output": 0.02, "waste_type": "metal_fines", "treatment_method": "discharged"}
            ],
            "output_ratio": 0.98
        }
    ],
    "chemical": [
        {
            "name": "Reaction & Synthesis Vessels",
            "category": "chemical",
            "elec_pct": 0.35,
            "fuel_pct": 0.60,
            "raw_materials": [
                {"name": "Base Organic Intermediates", "ratio_to_output": 1.10, "cost_per_kg_inr": 140.0},
                {"name": "Solvents & Acid Reagents", "ratio_to_output": 0.45, "cost_per_kg_inr": 95.0}
            ],
            "waste_streams": [
                {"name": "Reaction Off-Gas & VOCs", "ratio_to_output": 0.05, "waste_type": "air_emissions", "treatment_method": "vented"},
                {"name": "Reaction Tar Residue", "ratio_to_output": 0.06, "waste_type": "hazardous_waste", "treatment_method": "incinerated"}
            ],
            "output_ratio": 1.0
        },
        {
            "name": "Distillation & Solvent Recovery",
            "category": "thermal",
            "elec_pct": 0.30,
            "fuel_pct": 0.40,
            "raw_materials": [
                {"name": "Crude Synthesis Stream", "ratio_to_output": 1.0, "cost_per_kg_inr": 120.0}
            ],
            "waste_streams": [
                {"name": "Distillation Column Heavy Ends", "ratio_to_output": 0.09, "waste_type": "hazardous_waste", "treatment_method": "incinerated"},
                {"name": "Recovered Clean Solvent", "ratio_to_output": 0.32, "waste_type": "reusable_solvent", "treatment_method": "recycled"}
            ],
            "output_ratio": 0.95
        },
        {
            "name": "Chilling, Centrifuge & Drying",
            "category": "mechanical",
            "elec_pct": 0.20,
            "fuel_pct": 0.0,
            "raw_materials": [
                {"name": "Nitrogen Blanketing Gas", "ratio_to_output": 0.02, "cost_per_kg_inr": 45.0}
            ],
            "waste_streams": [
                {"name": "Mother Liquor Centrifuge Stream", "ratio_to_output": 0.35, "waste_type": "chemical_effluent", "treatment_method": "discharged"}
            ],
            "output_ratio": 0.98
        },
        {
            "name": "Effluent Treatment & Multi-Effect Evaporator",
            "category": "effluent",
            "elec_pct": 0.15,
            "fuel_pct": 0.0,
            "raw_materials": [
                {"name": "Caustic Soda & Antifoam", "ratio_to_output": 0.04, "cost_per_kg_inr": 38.0}
            ],
            "waste_streams": [
                {"name": "MEE High TDS Salt Cake", "ratio_to_output": 0.08, "waste_type": "hazardous_sludge", "treatment_method": "landfill"}
            ],
            "output_ratio": 1.0
        }
    ],
    "food_processing": [
        {
            "name": "Steam Boiler & Process Heating",
            "category": "thermal",
            "elec_pct": 0.10,
            "fuel_pct": 1.0,
            "raw_materials": [
                {"name": "Boiler Softened Feedwater", "ratio_to_output": 1.5, "cost_per_kg_inr": 0.05}
            ],
            "waste_streams": [
                {"name": "Boiler Stack Heat Loss", "ratio_to_output": 0.07, "waste_type": "thermal_loss", "treatment_method": "vented"}
            ],
            "output_ratio": 1.0
        },
        {
            "name": "Pasteurization & Processing Lines",
            "category": "thermal",
            "elec_pct": 0.40,
            "fuel_pct": 0.0,
            "raw_materials": [
                {"name": "Raw Agro / Milk Produce", "ratio_to_output": 1.12, "cost_per_kg_inr": 36.0}
            ],
            "waste_streams": [
                {"name": "Organic Food Processing Washwater", "ratio_to_output": 1.8, "waste_type": "organic_effluent", "treatment_method": "discharged"}
            ],
            "output_ratio": 1.0
        },
        {
            "name": "Cold Storage & Industrial Chillers",
            "category": "electrical",
            "elec_pct": 0.35,
            "fuel_pct": 0.0,
            "raw_materials": [
                {"name": "Refrigeration Lubricant & Glycol", "ratio_to_output": 0.005, "cost_per_kg_inr": 280.0}
            ],
            "waste_streams": [
                {"name": "Condenser Waste Heat", "ratio_to_output": 0.05, "waste_type": "thermal_loss", "treatment_method": "vented"}
            ],
            "output_ratio": 0.99
        },
        {
            "name": "CIP Sanitation & Automated Packaging",
            "category": "effluent",
            "elec_pct": 0.15,
            "fuel_pct": 0.0,
            "raw_materials": [
                {"name": "Packaging Film / Cartons", "ratio_to_output": 0.03, "cost_per_kg_inr": 90.0},
                {"name": "Food Grade Sanitizer & Nitric Acid", "ratio_to_output": 0.015, "cost_per_kg_inr": 45.0}
            ],
            "waste_streams": [
                {"name": "Packaging Offcuts & Defective Seals", "ratio_to_output": 0.01, "waste_type": "packaging_waste", "treatment_method": "recycled"},
                {"name": "CIP Acid/Caustic Rinse Wash", "ratio_to_output": 1.2, "waste_type": "organic_effluent", "treatment_method": "discharged"}
            ],
            "output_ratio": 1.0
        }
    ],
    "engineering": [
        {
            "name": "Primary Forming & Machinery Drives",
            "category": "mechanical",
            "elec_pct": 0.55,
            "fuel_pct": 0.0,
            "raw_materials": [
                {"name": "Engineering Polymers / Alloy Billets", "ratio_to_output": 1.10, "cost_per_kg_inr": 115.0},
                {"name": "Hydraulic & Way Lube Oil", "ratio_to_output": 0.01, "cost_per_kg_inr": 190.0}
            ],
            "waste_streams": [
                {"name": "Machining Swarf & Sprues", "ratio_to_output": 0.09, "waste_type": "production_scrap", "treatment_method": "recycled"}
            ],
            "output_ratio": 1.0
        },
        {
            "name": "Compressed Air & Pneumatics",
            "category": "electrical",
            "elec_pct": 0.25,
            "fuel_pct": 0.0,
            "raw_materials": [
                {"name": "Compressor Filter & Synthetic Oil", "ratio_to_output": 0.003, "cost_per_kg_inr": 350.0}
            ],
            "waste_streams": [
                {"name": "Compressed Air Condensate Emulsion", "ratio_to_output": 0.01, "waste_type": "oily_water", "treatment_method": "discharged"}
            ],
            "output_ratio": 1.0
        },
        {
            "name": "Thermal Annealing & Surface Finishing",
            "category": "thermal",
            "elec_pct": 0.10,
            "fuel_pct": 1.0,
            "raw_materials": [
                {"name": "Degreasing & Phosphating Salts", "ratio_to_output": 0.02, "cost_per_kg_inr": 65.0}
            ],
            "waste_streams": [
                {"name": "Oven Flue Stack Exhaust", "ratio_to_output": 0.04, "waste_type": "thermal_loss", "treatment_method": "vented"},
                {"name": "Phosphate Rinse Sludge", "ratio_to_output": 0.015, "waste_type": "chemical_sludge", "treatment_method": "landfill"}
            ],
            "output_ratio": 0.98
        },
        {
            "name": "Assembly, Testing & Packaging",
            "category": "mechanical",
            "elec_pct": 0.10,
            "fuel_pct": 0.0,
            "raw_materials": [
                {"name": "Corrugated Cartons & Stretch Wrap", "ratio_to_output": 0.03, "cost_per_kg_inr": 48.0}
            ],
            "waste_streams": [
                {"name": "Corrugated & Plastic Scrap", "ratio_to_output": 0.01, "waste_type": "packaging_waste", "treatment_method": "recycled"}
            ],
            "output_ratio": 1.0
        }
    ]
}

def estimate_plant_stages(request: QuickEstimateRequest) -> AuditInput:
    """
    Transforms high-level company data into a calibrated multi-stage continuous audit model.
    Converts monthly electricity rupee spend or units, and fuel spend or mass into
    realistic process stage splits calibrated to Gujarat industrial benchmarks.
    """
    normalized_sector = request.industry_type.lower()
    if normalized_sector not in SECTOR_STAGES_CONFIG:
        normalized_sector = "textile"

    # 1. Resolve Monthly Electricity (kWh)
    if request.monthly_electricity_kwh and request.monthly_electricity_kwh > 0:
        total_kwh = float(request.monthly_electricity_kwh)
    elif request.monthly_electricity_bill_inr and request.monthly_electricity_bill_inr > 0:
        # Convert INR to kWh using GERC HTP-I effective rate
        total_kwh = round(float(request.monthly_electricity_bill_inr) / GERC_EFFECTIVE_KWH_RATE, 1)
    else:
        # Calibrated default for a 50-tonne/mo SME facility
        total_kwh = 38500.0

    # 2. Resolve Monthly Fuel (Type, Unit, Amount)
    fuel_type = (request.fuel_type or "none").lower()
    if fuel_type not in FUEL_PRICE_BENCHMARKS and fuel_type != "none":
        fuel_type = "coal"

    if fuel_type == "none":
        fuel_amount = 0.0
        fuel_unit = "kg"
    else:
        benchmark = FUEL_PRICE_BENCHMARKS[fuel_type]
        fuel_unit = request.fuel_unit or benchmark["unit"]
        
        if request.monthly_fuel_amount and request.monthly_fuel_amount > 0:
            fuel_amount = float(request.monthly_fuel_amount)
        elif request.monthly_fuel_spend_inr and request.monthly_fuel_spend_inr > 0:
            fuel_amount = round(float(request.monthly_fuel_spend_inr) / benchmark["price_per_unit_inr"], 1)
        else:
            # Sector-based standard fuel default
            if normalized_sector == "textile":
                fuel_amount = 22000.0 if fuel_type == "coal" else 3500.0
            elif normalized_sector == "foundry":
                fuel_amount = 12000.0 if fuel_type == "coal" else 2000.0
            elif normalized_sector == "chemical":
                fuel_amount = 25000.0 if fuel_type == "coal" else 4200.0
            elif normalized_sector == "food_processing":
                fuel_amount = 14000.0 if fuel_type in ["coal", "biomass"] else 2500.0
            else:
                fuel_amount = 8000.0 if fuel_type == "coal" else 1500.0

    # 3. Monthly Operating Hours
    shift_hours = max(4.0, min(24.0, float(request.shift_hours_per_day or 16.0)))
    operating_hours_per_month = round(shift_hours * 26.0, 1)  # 26 working days

    # 4. Production Output Scale
    production_kg = max(500.0, float(request.monthly_production_output_kg or 50000.0))

    # 5. Build Calibrated Process Stages
    stage_templates = SECTOR_STAGES_CONFIG[normalized_sector]
    stages: List[ProcessStage] = []

    for idx, tmpl in enumerate(stage_templates):
        stage_id = f"stg-quick-{idx + 1:02d}"
        stage_kwh = round(total_kwh * tmpl["elec_pct"], 1)
        
        # Fuel assigned according to template percentage
        assigned_fuel_pct = tmpl["fuel_pct"]
        if fuel_type != "none" and assigned_fuel_pct > 0:
            stage_fuel_type = fuel_type
            stage_fuel_amount = round(fuel_amount * assigned_fuel_pct, 1)
            stage_fuel_unit = fuel_unit
        else:
            stage_fuel_type = "none"
            stage_fuel_amount = 0.0
            stage_fuel_unit = "kg"

        stage_output_kg = round(production_kg * tmpl["output_ratio"], 1)

        # Scale raw materials
        raw_mats = [
            MaterialInput(
                name=m["name"],
                amount_kg=round(production_kg * m["ratio_to_output"], 1),
                cost_per_kg_inr=m["cost_per_kg_inr"]
            )
            for m in tmpl.get("raw_materials", [])
        ]

        # Scale waste streams
        waste_streams = [
            WasteOutput(
                name=w["name"],
                amount_kg=round(production_kg * w["ratio_to_output"], 1),
                waste_type=w["waste_type"],
                treatment_method=w["treatment_method"]
            )
            for w in tmpl.get("waste_streams", [])
        ]

        stages.append(
            ProcessStage(
                id=stage_id,
                name=tmpl["name"],
                category=tmpl["category"],
                fuel_type=stage_fuel_type,
                fuel_consumption_amount=stage_fuel_amount,
                fuel_unit=stage_fuel_unit,
                electricity_kwh=stage_kwh,
                raw_materials=raw_mats,
                waste_streams=waste_streams,
                operating_hours_per_month=operating_hours_per_month,
                monthly_production_output_kg=stage_output_kg
            )
        )

    facility_name = request.facility_name.strip() or "Gujarat Industrial Facility"
    location = request.location.strip() or "Gujarat, India"

    return AuditInput(
        facility_name=facility_name,
        industry_type=normalized_sector,
        location=location,
        reporting_period="Monthly Baseline",
        grid_region="INDIA_WEST",
        stages=stages
    )
