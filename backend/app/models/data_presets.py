from typing import Dict
from .schemas import AuditInput, ProcessStage, MaterialInput, WasteOutput

# Illustrative reference preset configurations used for legacy API compatibility
# and offline walkthrough tests. Production supplier workflows use database-backed
# ledger records, not these presets.
PRESET_METADATA: Dict[str, Dict[str, object]] = {
    "textile": {"is_illustrative": True, "label": "Illustrative Textile Mill"},
    "foundry": {"is_illustrative": True, "label": "Illustrative Casting Foundry"},
    "chemical": {"is_illustrative": True, "label": "Illustrative Chemical Plant"},
    "food_processing": {"is_illustrative": True, "label": "Illustrative Dairy & Food Unit"},
}

PRESET_AUDITS: Dict[str, AuditInput] = {
    "textile": AuditInput(
        facility_name="Illustrative Textile Dyeing Mill",
        industry_type="textile",
        location="Pandesara Industrial Estate, Gujarat, India",
        reporting_period="Illustrative Monthly Period",
        grid_region="INDIA_WEST",
        stages=[
            ProcessStage(
                id="stg-tex-01",
                name="Boiler Steam Generation",
                category="thermal",
                fuel_type="coal",
                fuel_consumption_amount=16000.0,
                fuel_unit="kg",
                electricity_kwh=3000.0,
                raw_materials=[
                    MaterialInput(name="treated_water", amount_kg=40000.0, cost_per_kg_inr=0.08)
                ],
                waste_streams=[
                    WasteOutput(name="Flue Gas Stack Loss", amount_kg=2800.0, waste_type="thermal_loss", treatment_method="vented"),
                    WasteOutput(name="Boiler Ash", amount_kg=1000.0, waste_type="solid_ash", treatment_method="landfill"),
                ],
                operating_hours_per_month=600.0,
                monthly_production_output_kg=25000.0,
            ),
            ProcessStage(
                id="stg-tex-02",
                name="High-Temperature Jet Dyeing Bath",
                category="chemical",
                fuel_type="none",
                fuel_consumption_amount=0.0,
                electricity_kwh=11000.0,
                raw_materials=[
                    MaterialInput(name="raw_cotton", amount_kg=20000.0, cost_per_kg_inr=180.0),
                    MaterialInput(name="reactive_dye", amount_kg=600.0, cost_per_kg_inr=520.0),
                    MaterialInput(name="caustic_soda", amount_kg=1100.0, cost_per_kg_inr=42.0),
                ],
                waste_streams=[
                    WasteOutput(name="Spent Dye Effluent", amount_kg=25000.0, waste_type="chemical_effluent", treatment_method="discharged"),
                ],
                operating_hours_per_month=520.0,
                monthly_production_output_kg=20000.0,
            ),
            ProcessStage(
                id="stg-tex-03",
                name="Stenter Finishing & Curing",
                category="thermal",
                fuel_type="natural_gas",
                fuel_consumption_amount=2200.0,
                fuel_unit="m3",
                electricity_kwh=5500.0,
                raw_materials=[
                    MaterialInput(name="general", amount_kg=150.0, cost_per_kg_inr=120.0)
                ],
                waste_streams=[
                    WasteOutput(name="Hot Exhaust Air", amount_kg=750.0, waste_type="thermal_loss", treatment_method="vented"),
                ],
                operating_hours_per_month=480.0,
                monthly_production_output_kg=19500.0,
            ),
            ProcessStage(
                id="stg-tex-04",
                name="Effluent Treatment Plant (ETP)",
                category="chemical",
                fuel_type="none",
                fuel_consumption_amount=0.0,
                electricity_kwh=6800.0,
                raw_materials=[],
                waste_streams=[
                    WasteOutput(name="Hazardous ETP Sludge", amount_kg=3000.0, waste_type="toxic_sludge", treatment_method="landfill"),
                ],
                operating_hours_per_month=720.0,
                monthly_production_output_kg=19000.0,
            ),
        ],
    ),
    "foundry": AuditInput(
        facility_name="Illustrative Precision Casting Works",
        industry_type="foundry",
        location="Aji Industrial Area, Rajkot, Gujarat, India",
        reporting_period="Illustrative Monthly Period",
        grid_region="INDIA_WEST",
        stages=[
            ProcessStage(
                id="stg-fnd-01",
                name="Induction Melting Furnace",
                category="electrical",
                fuel_type="none",
                fuel_consumption_amount=0.0,
                electricity_kwh=38500.0,
                raw_materials=[
                    MaterialInput(name="pig_iron", amount_kg=28000.0, cost_per_kg_inr=48.0),
                    MaterialInput(name="virgin_steel", amount_kg=12000.0, cost_per_kg_inr=62.0),
                ],
                waste_streams=[
                    WasteOutput(name="Furnace Slag & Dross", amount_kg=4200.0, waste_type="mineral_slag", treatment_method="landfill"),
                ],
                operating_hours_per_month=450.0,
                monthly_production_output_kg=35000.0,
            ),
            ProcessStage(
                id="stg-fnd-02",
                name="Sand Core Molding & Pouring",
                category="mechanical",
                fuel_type="diesel",
                fuel_consumption_amount=600.0,
                fuel_unit="liters",
                electricity_kwh=4200.0,
                raw_materials=[
                    MaterialInput(name="general", amount_kg=15000.0, cost_per_kg_inr=8.0),
                ],
                waste_streams=[
                    WasteOutput(name="Spent Resin Sand", amount_kg=3800.0, waste_type="solid_sand", treatment_method="landfill"),
                ],
                operating_hours_per_month=400.0,
                monthly_production_output_kg=34000.0,
            ),
            ProcessStage(
                id="stg-fnd-03",
                name="Shot Blasting & Fettling",
                category="mechanical",
                fuel_type="none",
                fuel_consumption_amount=0.0,
                electricity_kwh=6800.0,
                raw_materials=[],
                waste_streams=[
                    WasteOutput(name="Metal Swarf & Burrs", amount_kg=1400.0, waste_type="metal_scrap", treatment_method="recycled_offsite"),
                ],
                operating_hours_per_month=380.0,
                monthly_production_output_kg=32500.0,
            ),
        ],
    ),
    "chemical": AuditInput(
        facility_name="Illustrative Pharma Intermediates Unit",
        industry_type="chemical",
        location="GIDC Ankleshwar, Gujarat, India",
        reporting_period="Illustrative Monthly Period",
        grid_region="INDIA_WEST",
        stages=[
            ProcessStage(
                id="stg-chm-01",
                name="Glass-Lined Reaction Synthesis",
                category="chemical",
                fuel_type="none",
                fuel_consumption_amount=0.0,
                electricity_kwh=14500.0,
                raw_materials=[
                    MaterialInput(name="organic_solvents", amount_kg=8500.0, cost_per_kg_inr=140.0),
                    MaterialInput(name="caustic_soda", amount_kg=3200.0, cost_per_kg_inr=44.0),
                ],
                waste_streams=[
                    WasteOutput(name="Volatile Solvent Vapors", amount_kg=1200.0, waste_type="solvent_vapor", treatment_method="vented"),
                ],
                operating_hours_per_month=500.0,
                monthly_production_output_kg=15000.0,
            ),
            ProcessStage(
                id="stg-chm-02",
                name="Thermic Fluid Boiler Heating",
                category="thermal",
                fuel_type="furnace_oil",
                fuel_consumption_amount=8200.0,
                fuel_unit="liters",
                electricity_kwh=2800.0,
                raw_materials=[],
                waste_streams=[
                    WasteOutput(name="High Temperature Flue Exhaust", amount_kg=1800.0, waste_type="thermal_loss", treatment_method="vented"),
                ],
                operating_hours_per_month=520.0,
                monthly_production_output_kg=14500.0,
            ),
            ProcessStage(
                id="stg-chm-03",
                name="Rotary Vacuum Filtration & Drying",
                category="mechanical",
                fuel_type="none",
                fuel_consumption_amount=0.0,
                electricity_kwh=8900.0,
                raw_materials=[],
                waste_streams=[
                    WasteOutput(name="Contaminated Aqueous Mother Liquor", amount_kg=6500.0, waste_type="toxic_effluent", treatment_method="incinerated"),
                ],
                operating_hours_per_month=480.0,
                monthly_production_output_kg=14000.0,
            ),
        ],
    ),
    "food_processing": AuditInput(
        facility_name="Illustrative Dairy & Nutrition Unit",
        industry_type="food_processing",
        location="Anand Agri Hub, Gujarat, India",
        reporting_period="Illustrative Monthly Period",
        grid_region="INDIA_WEST",
        stages=[
            ProcessStage(
                id="stg-fod-01",
                name="Chilling & Ammonia Refrigeration",
                category="electrical",
                fuel_type="none",
                fuel_consumption_amount=0.0,
                electricity_kwh=26000.0,
                raw_materials=[
                    MaterialInput(name="milk_raw", amount_kg=60000.0, cost_per_kg_inr=38.0),
                ],
                waste_streams=[],
                operating_hours_per_month=720.0,
                monthly_production_output_kg=55000.0,
            ),
            ProcessStage(
                id="stg-fod-02",
                name="Spray Drying & Milk Powder Tower",
                category="thermal",
                fuel_type="natural_gas",
                fuel_consumption_amount=7800.0,
                fuel_unit="m3",
                electricity_kwh=11500.0,
                raw_materials=[],
                waste_streams=[
                    WasteOutput(name="Warm Exhaust Air Loss", amount_kg=2200.0, waste_type="thermal_loss", treatment_method="vented"),
                ],
                operating_hours_per_month=580.0,
                monthly_production_output_kg=18000.0,
            ),
            ProcessStage(
                id="stg-fod-03",
                name="Clean-In-Place (CIP) Sanitation & Effluent",
                category="chemical",
                fuel_type="diesel",
                fuel_consumption_amount=950.0,
                fuel_unit="liters",
                electricity_kwh=4100.0,
                raw_materials=[
                    MaterialInput(name="caustic_soda", amount_kg=800.0, cost_per_kg_inr=42.0),
                ],
                waste_streams=[
                    WasteOutput(name="High-BOD Organic Dairy Washwater", amount_kg=35000.0, waste_type="organic_effluent", treatment_method="discharged"),
                ],
                operating_hours_per_month=450.0,
                monthly_production_output_kg=18000.0,
            ),
        ],
    ),
}
