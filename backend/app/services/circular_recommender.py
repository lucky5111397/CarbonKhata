from typing import List, Dict, Any, Optional
from ..models.schemas import (
    AuditInput,
    AuditResult,
    CircularIntervention,
    ProcessStage,
)

INTERVENTION_TEMPLATES: List[Dict[str, Any]] = [
    # ------------------ TEXTILE SECTOR ------------------
    {
        "id": "INT-TEX-FUEL-01",
        "sectors": ["textile"],
        "category": "thermal",
        "stage_keywords": ["boiler", "steam"],
        "leak_trigger": ["thermal_combustion_inefficiency"],
        "title": "Clean Crop-Waste Fuel Pellets (Replace Coal)",
        "type": "material_substitution",
        "desc": "Replace dirty coal with clean pellets made from farm crop waste (like peanut shells and mustard husk). Burns in your existing boiler, cuts fuel bills by 15%, and stops thick black smoke.",
        "base_capex": 620000.0,
        "fuel_reduction_ratio": 0.55,
        "co2_reduction_ratio": 0.65,
        "annual_savings_factor": 62.0,
        "complexity": "quick_win",
        "feasibility": "Easy to source across Gujarat and Maharashtra farm belts",
        "standards": ["Clean Fuel Standard", "SEBI BRSR Scope 1"],
    },
    {
        "id": "INT-TEX-HEAT-02",
        "sectors": ["textile"],
        "category": "thermal",
        "stage_keywords": ["stenter", "dryer", "curing", "boiler"],
        "leak_trigger": ["thermal_combustion_inefficiency"],
        "title": "Chimney Heat Saver (Boiler & Dryer Economizer)",
        "type": "heat_recovery",
        "desc": "Traps scorching hot exhaust gas before it escapes up the chimney, using that wasted heat to pre-heat water for the boiler. Because water enters already warm, you burn 15% to 18% less coal.",
        "base_capex": 480000.0,
        "fuel_reduction_ratio": 0.16,
        "co2_reduction_ratio": 0.16,
        "annual_savings_factor": 42.0,
        "complexity": "quick_win",
        "feasibility": "Standard factory retrofit with zero downtime",
        "standards": ["BEE Energy Star", "ISO 50001 Energy Saver"],
    },
    {
        "id": "INT-TEX-STEAM-03",
        "sectors": ["textile"],
        "category": "thermal",
        "stage_keywords": ["dyeing", "bath", "wash"],
        "leak_trigger": ["thermal_combustion_inefficiency"],
        "title": "Hot Steam & Water Recycler (Condensate Return)",
        "type": "heat_recovery",
        "desc": "Instead of dumping boiling water and steam down the drain after dyeing, this unit catches it and pumps 90°C clean hot water right back into the boiler, saving huge fuel and fresh water bills.",
        "base_capex": 320000.0,
        "fuel_reduction_ratio": 0.12,
        "co2_reduction_ratio": 0.14,
        "annual_savings_factor": 36.0,
        "complexity": "quick_win",
        "feasibility": "Very easy to install on steam pipe returns",
        "standards": ["BEE Star Rating", "ISO 14064-2"],
    },
    {
        "id": "INT-TEX-CRP-04",
        "sectors": ["textile"],
        "category": "chemical",
        "stage_keywords": ["effluent", "etp", "dyeing", "waste"],
        "leak_trigger": ["embedded_material_waste_stream"],
        "title": "Fabric Washing Chemical Recycler (Caustic Recovery)",
        "type": "water_closed_loop",
        "desc": "Filters and recovers up to 85% of expensive washing soda and chemicals from fabric rinsing water so you can reuse them over and over, saving lakhs on fresh chemical purchases.",
        "base_capex": 680000.0,
        "fuel_reduction_ratio": 0.0,
        "co2_reduction_ratio": 0.28,
        "annual_savings_factor": 58.0,
        "complexity": "medium_term",
        "feasibility": "Widely proven across Surat and Tirupur textile clusters",
        "standards": ["Zero Liquid Discharge", "SEBI BRSR Principle 6"],
    },

    # ------------------ FOUNDRY / METAL SECTOR ------------------
    {
        "id": "INT-FND-SCRAP-01",
        "sectors": ["foundry"],
        "category": "mechanical",
        "stage_keywords": ["furnace", "melting", "induction"],
        "leak_trigger": ["embedded_material_waste_stream"],
        "title": "Scrap Metal Crusher & Re-Melter (Briquette Press)",
        "type": "material_substitution",
        "desc": "A hydraulic press squashes loose metal shavings, turnings, and cutting scraps into dense solid metal blocks so you can melt them right back into the furnace, replacing expensive raw iron.",
        "base_capex": 540000.0,
        "fuel_reduction_ratio": 0.10,
        "co2_reduction_ratio": 0.32,
        "annual_savings_factor": 32.0,
        "complexity": "quick_win",
        "feasibility": "High payoff: reuses waste you already produce",
        "standards": ["Circular Economy Standard", "BIS 2062"],
    },
    {
        "id": "INT-FND-HEAT-02",
        "sectors": ["foundry"],
        "category": "electrical",
        "stage_keywords": ["furnace", "melting"],
        "leak_trigger": ["grid_electricity_overdraw", "thermal_combustion_inefficiency"],
        "title": "Furnace Exhaust Scrap Preheater",
        "type": "heat_recovery",
        "desc": "Uses the blistering waste heat from the furnace chimney to warm up scrap metal before loading it into the furnace, melting metal much faster with significantly less electric power.",
        "base_capex": 420000.0,
        "fuel_reduction_ratio": 0.0,
        "co2_reduction_ratio": 0.18,
        "annual_savings_factor": 12.0,
        "complexity": "quick_win",
        "feasibility": "Very safe: eliminates moisture explosion risks",
        "standards": ["BEE Perform Achieve Trade", "ISO 50001"],
    },
    {
        "id": "INT-FND-SAND-03",
        "sectors": ["foundry"],
        "category": "mechanical",
        "stage_keywords": ["mould", "sand", "casting"],
        "leak_trigger": ["embedded_material_waste_stream"],
        "title": "Moulding Sand Cleaner & Recycler",
        "type": "material_substitution",
        "desc": "Scrubs and cleans burnt moulding sand so 78% can be used to make new casting moulds, eliminating offsite disposal fees and fresh silica sand purchasing costs.",
        "base_capex": 720000.0,
        "fuel_reduction_ratio": 0.05,
        "co2_reduction_ratio": 0.24,
        "annual_savings_factor": 48.0,
        "complexity": "medium_term",
        "feasibility": "Proven across Rajkot and Coimbatore foundry hubs",
        "standards": ["CPCB Solid Waste Rules", "ISO 14001"],
    },

    # ------------------ CHEMICAL SECTOR ------------------
    {
        "id": "INT-CHM-SOLV-01",
        "sectors": ["chemical"],
        "category": "chemical",
        "stage_keywords": ["distill", "solvent", "reactor"],
        "leak_trigger": ["embedded_material_waste_stream"],
        "title": "Chemical Solvent Purifier (Vacuum Distillation)",
        "type": "material_substitution",
        "desc": "Boils dirty cleaning solvents (like acetone, IPA, and toluene) under vacuum, purifying 92% of the solvent so you can reuse it in manufacturing instead of buying new drums every month.",
        "base_capex": 920000.0,
        "fuel_reduction_ratio": 0.06,
        "co2_reduction_ratio": 0.38,
        "annual_savings_factor": 82.0,
        "complexity": "medium_term",
        "feasibility": "Huge money-saver in Ankleshwar and Vapi chemical hubs",
        "standards": ["Safety Regulations", "ISO 14001"],
    },
    {
        "id": "INT-CHM-THERM-02",
        "sectors": ["chemical"],
        "category": "thermal",
        "stage_keywords": ["heater", "boiler", "thermic"],
        "leak_trigger": ["thermal_combustion_inefficiency"],
        "title": "Heater Chimney Heat Saver & Smart Air Tuner",
        "type": "process_optimization",
        "desc": "Captures waste chimney heat to warm up incoming air and automatically tunes the burner oxygen so every drop of fuel oil burns cleanly with zero unburnt smoke.",
        "base_capex": 380000.0,
        "fuel_reduction_ratio": 0.14,
        "co2_reduction_ratio": 0.14,
        "annual_savings_factor": 38.0,
        "complexity": "quick_win",
        "feasibility": "Plug-and-play burner retrofit with rapid payback",
        "standards": ["ISO 50001", "BEE Star Rating"],
    },
    {
        "id": "INT-CHM-MVR-03",
        "sectors": ["chemical"],
        "category": "chemical",
        "stage_keywords": ["effluent", "evaporat", "etp", "waste"],
        "leak_trigger": ["embedded_material_waste_stream"],
        "title": "Zero-Waste Water Recycler (Electric MVR Evaporator)",
        "type": "water_closed_loop",
        "desc": "Recovers 90% of pure clean water from dirty chemical wastewater using electric fans instead of steam boilers, complying with pollution rules without massive fuel bills.",
        "base_capex": 1250000.0,
        "fuel_reduction_ratio": 0.25,
        "co2_reduction_ratio": 0.35,
        "annual_savings_factor": 75.0,
        "complexity": "capital_project",
        "feasibility": "Satisfies Zero Liquid Discharge government mandates",
        "standards": ["CPCB ZLD Norms", "ISO 14046"],
    },

    # ------------------ FOOD PROCESSING & DAIRY SECTOR ------------------
    {
        "id": "INT-FOD-PHE-01",
        "sectors": ["food_processing", "dairy", "food"],
        "category": "thermal",
        "stage_keywords": ["pasteur", "milk", "homogen"],
        "leak_trigger": ["thermal_combustion_inefficiency"],
        "title": "Milk Pasteurizer Heat Recycler",
        "type": "heat_recovery",
        "desc": "Uses the warmth of hot freshly pasteurized milk to pre-warm cold incoming milk from refrigerated storage, slashing steam boiler fuel use by nearly 20%.",
        "base_capex": 340000.0,
        "fuel_reduction_ratio": 0.18,
        "co2_reduction_ratio": 0.18,
        "annual_savings_factor": 34.0,
        "complexity": "quick_win",
        "feasibility": "Standard hygienic sanitary dairy equipment",
        "standards": ["FSSAI Food Hygiene", "ISO 50001"],
    },
    {
        "id": "INT-FOD-CIP-02",
        "sectors": ["food_processing", "dairy", "food"],
        "category": "chemical",
        "stage_keywords": ["cip", "wash", "tank", "clean"],
        "leak_trigger": ["embedded_material_waste_stream"],
        "title": "Automated Tank Washing Water Recycler",
        "type": "water_closed_loop",
        "desc": "Sensors automatically detect when rinse water still has active cleaning chemicals and save it for the next tank wash cycle, saving water and expensive cleaning detergent.",
        "base_capex": 280000.0,
        "fuel_reduction_ratio": 0.08,
        "co2_reduction_ratio": 0.15,
        "annual_savings_factor": 29.0,
        "complexity": "quick_win",
        "feasibility": "Fast payback on saved cleaning chemicals and hot water",
        "standards": ["BEE Industrial Efficiency", "ISO 14001"],
    },
    {
        "id": "INT-FOD-BIOGAS-03",
        "sectors": ["food_processing", "dairy", "food"],
        "category": "chemical",
        "stage_keywords": ["effluent", "whey", "etp", "waste"],
        "leak_trigger": ["embedded_material_waste_stream"],
        "title": "Dairy Waste to Fuel Gas (Biogas Generator)",
        "type": "renewable_energy",
        "desc": "Turns sour milk whey and organic wastewater into clean methane gas in a covered digestion tank, generating free fuel to replace 30% of your boiler coal or gas.",
        "base_capex": 1100000.0,
        "fuel_reduction_ratio": 0.30,
        "co2_reduction_ratio": 0.35,
        "annual_savings_factor": 68.0,
        "complexity": "capital_project",
        "feasibility": "Proven across dairy belts in Anand and Mehsana",
        "standards": ["MNRE Clean Biogas", "SEBI BRSR Scope 1"],
    },

    # ------------------ CROSS-SECTOR ELECTRICAL & UTILITIES ------------------
    {
        "id": "INT-ELEC-VFD-01",
        "sectors": ["all"],
        "category": "electrical",
        "stage_keywords": ["utilit", "compressor", "motor", "pump", "power", "loom", "fettling"],
        "leak_trigger": ["grid_electricity_overdraw"],
        "title": "Smart Energy-Saving Motors & Controllers (VFD)",
        "type": "process_optimization",
        "desc": "Replaces old power-hungry electric motors on air compressors and pumps with smart motors that automatically slow down when the machine is idle, cutting electric bills by 20% to 25%.",
        "base_capex": 380000.0,
        "fuel_reduction_ratio": 0.0,
        "co2_reduction_ratio": 0.22,
        "annual_savings_factor": 9.5,
        "complexity": "quick_win",
        "feasibility": "Very easy standard plug-and-play upgrade",
        "standards": ["IS 12615", "ISO 50001", "BEE Star Rating"],
    },
    {
        "id": "INT-ELEC-SOLAR-02",
        "sectors": ["all"],
        "category": "electrical",
        "stage_keywords": ["power", "grid", "utilit", "compressor"],
        "leak_trigger": ["grid_electricity_overdraw"],
        "title": "Factory Rooftop Solar Panels (100 kW)",
        "type": "renewable_energy",
        "desc": "Installs solar panels on your factory rooftop to generate free clean electricity during daytime manufacturing shifts, directly slashing expensive commercial electricity bills.",
        "base_capex": 3100000.0,
        "fuel_reduction_ratio": 0.0,
        "co2_reduction_ratio": 0.38,
        "annual_savings_factor": 9.2,
        "complexity": "capital_project",
        "feasibility": "Eligible for government solar subsidies and accelerated tax depreciation",
        "standards": ["CEA Grid Norms", "SEBI BRSR Scope 2"],
    },
]

def _find_best_matching_stage(audit: AuditInput, tmpl: Dict[str, Any], hotspot: Optional[Any]) -> ProcessStage:
    keywords = tmpl.get("stage_keywords", [])
    
    # 1. Try keyword match in stage name or ID
    for stage in audit.stages:
        text = (stage.name + " " + stage.id).lower()
        if any(kw in text for kw in keywords):
            return stage
            
    # 2. Try category match
    for stage in audit.stages:
        if (stage.category or "").lower() == (tmpl.get("category") or "").lower():
            return stage
            
    # 3. Fallback to the hotspot stage if available
    if hotspot:
        match = next((s for s in audit.stages if s.id == hotspot.stage_id), None)
        if match:
            return match
            
    # 4. Default to first stage
    return audit.stages[0]

def generate_recommendations(audit: AuditInput, result: AuditResult) -> List[CircularIntervention]:
    recommendations: List[CircularIntervention] = []
    seen_template_ids = set()

    industry_clean = (audit.industry_type or "general").lower().replace(" ", "_")

    # Pass 1: Match sector-specific templates
    for tmpl in INTERVENTION_TEMPLATES:
        if tmpl["id"] in seen_template_ids:
            continue

        # Strictly check industry match
        is_sector_match = (
            "all" in tmpl["sectors"]
            or industry_clean in tmpl["sectors"]
            or any(sec in industry_clean for sec in tmpl["sectors"])
        )
        if not is_sector_match:
            continue

        # Find the specific stage in this facility that this solution targets
        target_stage = _find_best_matching_stage(audit, tmpl, result.hotspots[0] if result.hotspots else None)
        
        # Calculate emissions baseline for the target stage
        stage_breakdown = next((b for b in result.stage_breakdowns if b.stage_id == target_stage.id), None)
        baseline_co2 = stage_breakdown.total_co2e_kg if stage_breakdown else 25000.0

        seen_template_ids.add(tmpl["id"])

        scale_factor = max(0.5, min(3.2, baseline_co2 / 16000.0))
        capex = round(tmpl["base_capex"] * (scale_factor ** 0.82), -3)

        co2_reduction_kg = round(baseline_co2 * tmpl["co2_reduction_ratio"], 2)
        co2_reduction_tonnes = round(co2_reduction_kg / 1000.0, 2)

        # Calculate annual OPEX savings in INR
        if "thermal" in tmpl["category"] or tmpl["fuel_reduction_ratio"] > 0:
            annual_savings = round(co2_reduction_kg * 15.2, -2)
        elif "electrical" in tmpl["category"]:
            annual_kwh_avoided = target_stage.electricity_kwh * 12.0 * tmpl["co2_reduction_ratio"]
            annual_savings = round(annual_kwh_avoided * 8.50, -2)
        else:
            annual_savings = round(capex * 0.44, -2)

        annual_savings = max(60000.0, annual_savings)
        payback_months = round((capex / annual_savings) * 12.0, 1)
        roi_pct = round((annual_savings / capex) * 100.0, 1)

        three_year_net = (annual_savings * 3.0) - capex
        mac = round((-three_year_net / max(1.0, co2_reduction_tonnes * 3.0)), 2)

        recommendations.append(CircularIntervention(
            id=f"{tmpl['id']}-{target_stage.id[:4]}",
            target_stage_id=target_stage.id,
            target_stage_name=target_stage.name,
            title=tmpl["title"],
            intervention_type=tmpl["type"],
            description=tmpl["desc"],
            estimated_capex_inr=capex,
            annual_opex_savings_inr=annual_savings,
            annual_co2_reduction_kg=co2_reduction_kg,
            annual_co2_reduction_tonnes=co2_reduction_tonnes,
            payback_period_months=payback_months,
            roi_percentage=roi_pct,
            marginal_abatement_cost_per_tonne_inr=mac,
            implementation_complexity=tmpl["complexity"],
            technical_feasibility=tmpl["feasibility"],
            applicable_standards=tmpl["standards"],
        ))

    recommendations.sort(key=lambda x: x.payback_period_months)
    return recommendations