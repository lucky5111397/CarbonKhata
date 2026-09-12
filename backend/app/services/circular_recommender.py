from typing import List, Dict, Any
from ..models.schemas import (
    AuditInput,
    AuditResult,
    CircularIntervention,
    ProcessStage,
)

INTERVENTION_TEMPLATES: List[Dict[str, Any]] = [
    # ------------------ TEXTILE SECTOR ------------------
    {
        "id": "INT-TEX-CRP-01",
        "sectors": ["textile", "all"],
        "category": "chemical",
        "leak_trigger": ["embedded_material_waste_stream"],
        "title": "Caustic Recovery Plant (CRP) for Mercerizing Effluent",
        "type": "water_closed_loop",
        "desc": "Install a triple-effect falling film Caustic Recovery Plant (CRP) to recover up to 85% of sodium hydroxide from scouring and mercerizing rinse effluent, cutting virgin caustic purchases and neutralizer acid demand.",
        "base_capex": 680000.0,
        "fuel_reduction_ratio": 0.0,
        "co2_reduction_ratio": 0.28,
        "annual_savings_factor": 58.0,
        "complexity": "medium_term",
        "feasibility": "High (Proven across Surat and Tirupur textile clusters)",
        "standards": ["CPCB ZLD Norms", "ISO 14046 Water Footprint", "BRSR Principle 6"],
    },
    {
        "id": "INT-TEX-STEAM-02",
        "sectors": ["textile", "all"],
        "category": "thermal",
        "leak_trigger": ["thermal_combustion_inefficiency"],
        "title": "Closed-Loop Steam Condensate Recovery & Flash Vessel",
        "type": "heat_recovery",
        "desc": "Capture 82% of high-pressure flash steam condensate from jet dyeing and stenter heat exchangers, returning 90C pressurized water directly to boiler feed, saving make-up water and fuel burn.",
        "base_capex": 320000.0,
        "fuel_reduction_ratio": 0.12,
        "co2_reduction_ratio": 0.14,
        "annual_savings_factor": 36.0,
        "complexity": "immediate_quick_win",
        "feasibility": "Very High (Minimal process downtime)",
        "standards": ["BEE Star Rating", "ISO 50001", "ISO 14064-2"],
    },
    {
        "id": "INT-TEX-HEAT-03",
        "sectors": ["textile", "all"],
        "category": "thermal",
        "leak_trigger": ["thermal_combustion_inefficiency"],
        "title": "Stenter & Boiler Flue Gas Heat Economizer",
        "type": "heat_recovery",
        "desc": "Install air-to-water shell-and-tube economizers on boiler and stenter exhaust stacks to preheat combustion air and boiler feed water, recovering waste heat and cutting fuel burn by 15-18%.",
        "base_capex": 480000.0,
        "fuel_reduction_ratio": 0.16,
        "co2_reduction_ratio": 0.16,
        "annual_savings_factor": 42.0,
        "complexity": "medium_term",
        "feasibility": "High (Standard industrial retrofit)",
        "standards": ["Energy Conservation Act 2001", "ISO 50001", "BRSR Core"],
    },
    {
        "id": "INT-TEX-FUEL-04",
        "sectors": ["textile", "all"],
        "category": "thermal",
        "leak_trigger": ["thermal_combustion_inefficiency"],
        "title": "Biomass Pellet Dual-Burner Fuel Substitution",
        "type": "material_substitution",
        "desc": "Retrofit coal and furnace oil burners to compressed agricultural biomass pellets (mustard husk / groundnut shell), transitioning Scope 1 fossil emissions to biogenic net-neutrality.",
        "base_capex": 620000.0,
        "fuel_reduction_ratio": 0.55,
        "co2_reduction_ratio": 0.65,
        "annual_savings_factor": 62.0,
        "complexity": "capital_project",
        "feasibility": "High in Gujarat and North India agri-belts",
        "standards": ["Clean Development Mechanism", "BRSR Core Scope 1"],
    },

    # ------------------ FOUNDRY / METAL SECTOR ------------------
    {
        "id": "INT-FND-SCRAP-01",
        "sectors": ["foundry", "all"],
        "category": "mechanical",
        "leak_trigger": ["embedded_material_waste_stream"],
        "title": "Secondary Metal Swarf Briquetting & In-House Re-Melting",
        "type": "material_substitution",
        "desc": "Deploy an in-house hydraulic briquetting press to compress cast iron and steel turnings into dense charge pucks (>85% solid density), replacing 30-35% virgin pig iron and cutting melt oxidation losses.",
        "base_capex": 540000.0,
        "fuel_reduction_ratio": 0.10,
        "co2_reduction_ratio": 0.32,
        "annual_savings_factor": 32.0,
        "complexity": "medium_term",
        "feasibility": "High (Direct foundry material yield uplift)",
        "standards": ["Circular Economy Action Plan", "BIS 2062", "BRSR Core"],
    },
    {
        "id": "INT-FND-SAND-02",
        "sectors": ["foundry", "all"],
        "category": "mechanical",
        "leak_trigger": ["embedded_material_waste_stream"],
        "title": "Closed-Loop Mechanical & Thermal Sand Reclamation",
        "type": "material_substitution",
        "desc": "Integrate an attrition sand reclamation scrubber with pneumatic air classification to recycle 78% of spent resin-bonded foundry sand back to coremaking, eliminating offsite disposal costs.",
        "base_capex": 720000.0,
        "fuel_reduction_ratio": 0.05,
        "co2_reduction_ratio": 0.24,
        "annual_savings_factor": 48.0,
        "complexity": "medium_term",
        "feasibility": "High in Rajkot and Coimbatore foundry clusters",
        "standards": ["CPCB Solid Waste Rules", "ISO 14001"],
    },
    {
        "id": "INT-FND-HEAT-03",
        "sectors": ["foundry", "all"],
        "category": "electrical",
        "leak_trigger": ["grid_electricity_overdraw", "thermal_combustion_inefficiency"],
        "title": "Induction Furnace Scrap Preheating & Lid Insulation",
        "type": "heat_recovery",
        "desc": "Use waste heat from melting furnace exhaust to preheat scrap metal charge to 350C before charging, reducing electricity draw by 45 kWh per tonne and eliminating thermal moisture explosion hazards.",
        "base_capex": 420000.0,
        "fuel_reduction_ratio": 0.0,
        "co2_reduction_ratio": 0.18,
        "annual_savings_factor": 12.0,
        "complexity": "immediate_quick_win",
        "feasibility": "Very High (Proven foundry retrofit)",
        "standards": ["BEE Perform Achieve Trade (PAT)", "ISO 50001"],
    },

    # ------------------ CHEMICAL SECTOR ------------------
    {
        "id": "INT-CHM-SOLV-01",
        "sectors": ["chemical", "all"],
        "category": "chemical",
        "leak_trigger": ["embedded_material_waste_stream"],
        "title": "Fractional Vacuum Solvent Recovery & Distillation Unit",
        "type": "material_substitution",
        "desc": "Install automated closed-circuit vacuum fractional distillation with vapor condensers to reclaim 92% of high-cost industrial solvents (toluene, IPA, acetone) for direct re-entry into batch synthesis.",
        "base_capex": 920000.0,
        "fuel_reduction_ratio": 0.06,
        "co2_reduction_ratio": 0.38,
        "annual_savings_factor": 82.0,
        "complexity": "medium_term",
        "feasibility": "High in GIDC Ankleshwar and Vapi chemical hubs",
        "standards": ["PESO Safety Regulations", "ISO 14001", "BRSR Core"],
    },
    {
        "id": "INT-CHM-THERM-02",
        "sectors": ["chemical", "all"],
        "category": "thermal",
        "leak_trigger": ["thermal_combustion_inefficiency"],
        "title": "Thermic Fluid Boiler Economizer & Oxygen Trim Tuning",
        "type": "process_optimization",
        "desc": "Equip thermic fluid heaters with zirconium oxide continuous flue gas O2 trim controllers and finned-tube economizers to reduce excess air losses and achieve 86%+ thermal combustion efficiency.",
        "base_capex": 380000.0,
        "fuel_reduction_ratio": 0.14,
        "co2_reduction_ratio": 0.14,
        "annual_savings_factor": 38.0,
        "complexity": "immediate_quick_win",
        "feasibility": "High (Plug-and-play burner retrofits)",
        "standards": ["ISO 50001", "BEE Star Rating"],
    },
    {
        "id": "INT-CHM-MVR-03",
        "sectors": ["chemical", "all"],
        "category": "chemical",
        "leak_trigger": ["embedded_material_waste_stream"],
        "title": "Mechanical Vapor Recompression (MVR) for Effluent ZLD",
        "type": "water_closed_loop",
        "desc": "Replace steam-heavy multiple effect evaporators with electrical MVR turbofans, recovering 90% condensate water with up to 70% lower specific energy consumption for high-COD mother liquor.",
        "base_capex": 1250000.0,
        "fuel_reduction_ratio": 0.25,
        "co2_reduction_ratio": 0.35,
        "annual_savings_factor": 75.0,
        "complexity": "capital_project",
        "feasibility": "Medium-High (Complies with Zero Liquid Discharge mandates)",
        "standards": ["CPCB ZLD Norms", "ISO 14046"],
    },

    # ------------------ FOOD PROCESSING & DAIRY SECTOR ------------------
    {
        "id": "INT-FOD-BIOGAS-01",
        "sectors": ["food_processing", "all"],
        "category": "chemical",
        "leak_trigger": ["embedded_material_waste_stream"],
        "title": "Anaerobic Whey Digester & Biogas Steam Cogeneration",
        "type": "renewable_energy",
        "desc": "Process high-BOD dairy washwater and whey in an Upflow Anaerobic Sludge Blanket (UASB) reactor, converting organic effluent into methane-rich biogas to displace 30% of boiler fossil fuel.",
        "base_capex": 1100000.0,
        "fuel_reduction_ratio": 0.30,
        "co2_reduction_ratio": 0.35,
        "annual_savings_factor": 68.0,
        "complexity": "capital_project",
        "feasibility": "High in dairy hubs (Anand, Mehsana, Banaskantha)",
        "standards": ["MNRE Biogas Scheme", "BRSR Core Scope 1"],
    },
    {
        "id": "INT-FOD-PHE-02",
        "sectors": ["food_processing", "all"],
        "category": "thermal",
        "leak_trigger": ["thermal_combustion_inefficiency"],
        "title": "Multi-Stage Plate Heat Exchanger Pasteurization Regenerator",
        "type": "heat_recovery",
        "desc": "Upgrade pasteurizer heat exchangers to 94% thermal regeneration efficiency, utilizing outgoing hot pasteurized milk to preheat incoming raw chilled milk and cutting direct steam load.",
        "base_capex": 340000.0,
        "fuel_reduction_ratio": 0.18,
        "co2_reduction_ratio": 0.18,
        "annual_savings_factor": 34.0,
        "complexity": "immediate_quick_win",
        "feasibility": "Very High (Standard sanitary dairy engineering)",
        "standards": ["FSSAI Hygienic Standards", "ISO 50001"],
    },
    {
        "id": "INT-FOD-CIP-03",
        "sectors": ["food_processing", "all"],
        "category": "chemical",
        "leak_trigger": ["embedded_material_waste_stream"],
        "title": "Automated CIP Caustic Recovery & Rinse Water Recycling",
        "type": "water_closed_loop",
        "desc": "Install conductivity-controlled automated Clean-In-Place routing valves to segregate and reclaim warm alkali cleaning solutions and final rinse water for pre-rinse cycles.",
        "base_capex": 280000.0,
        "fuel_reduction_ratio": 0.08,
        "co2_reduction_ratio": 0.15,
        "annual_savings_factor": 29.0,
        "complexity": "immediate_quick_win",
        "feasibility": "Very High (Quick payback on chemicals and hot water)",
        "standards": ["BEE Industrial Efficiency", "ISO 14001"],
    },

    # ------------------ CROSS-SECTOR ELECTRICAL & UTILITIES ------------------
    {
        "id": "INT-ELEC-VFD-01",
        "sectors": ["all"],
        "category": "electrical",
        "leak_trigger": ["grid_electricity_overdraw"],
        "title": "IE4 Super-Premium Induction Motors with VFD Controllers",
        "type": "process_optimization",
        "desc": "Replace aging IE1/IE2 induction motors driving heavy air compressors, blowers, and pumps with IE4 super-premium motors coupled with variable frequency drives (VFDs) to trim throttle losses.",
        "base_capex": 380000.0,
        "fuel_reduction_ratio": 0.0,
        "co2_reduction_ratio": 0.22,
        "annual_savings_factor": 9.5,
        "complexity": "immediate_quick_win",
        "feasibility": "Very High (Standard industrial retrofit)",
        "standards": ["IS 12615", "ISO 50001", "BEE Star Rating"],
    },
    {
        "id": "INT-ELEC-SOLAR-02",
        "sectors": ["all"],
        "category": "electrical",
        "leak_trigger": ["grid_electricity_overdraw"],
        "title": "Rooftop Solar PV Captive Installation & Net-Metering",
        "type": "renewable_energy",
        "desc": "Deploy 80-120 kWp captive rooftop solar photovoltaic arrays to offset up to 40% of daytime peak grid electricity demand at zero carbon intensity.",
        "base_capex": 3100000.0,
        "fuel_reduction_ratio": 0.0,
        "co2_reduction_ratio": 0.38,
        "annual_savings_factor": 9.2,
        "complexity": "capital_project",
        "feasibility": "High (Gujarat GUVNL Solar Policy & accelerated depreciation)",
        "standards": ["CEA Grid Norms", "BRSR Core Scope 2"],
    },
]

def generate_recommendations(audit: AuditInput, result: AuditResult) -> List[CircularIntervention]:
    recommendations: List[CircularIntervention] = []
    seen_template_ids = set()

    industry_clean = (audit.industry_type or "general").lower().replace(" ", "_")

    for hotspot in result.hotspots:
        matching_stage = next((s for s in audit.stages if s.id == hotspot.stage_id), None)
        if not matching_stage:
            continue

        stage_category = (matching_stage.category or "thermal").lower()
        leak_type = hotspot.leak_point_type

        for tmpl in INTERVENTION_TEMPLATES:
            if tmpl["id"] in seen_template_ids:
                continue

            # Check industry match
            is_sector_match = (
                "all" in tmpl["sectors"]
                or industry_clean in tmpl["sectors"]
                or any(sec in industry_clean for sec in tmpl["sectors"])
            )
            if not is_sector_match:
                continue

            # Check category or leak trigger match
            matches_category = tmpl["category"] == stage_category
            matches_trigger = leak_type in tmpl["leak_trigger"]

            if matches_category or matches_trigger:
                seen_template_ids.add(tmpl["id"])

                scale_factor = max(0.5, min(3.2, hotspot.total_co2e_kg / 16000.0))
                capex = round(tmpl["base_capex"] * (scale_factor ** 0.82), -3)

                co2_reduction_kg = round(hotspot.total_co2e_kg * tmpl["co2_reduction_ratio"], 2)
                co2_reduction_tonnes = round(co2_reduction_kg / 1000.0, 2)

                # Calculate annual OPEX savings
                if "thermal" in tmpl["category"] or tmpl["fuel_reduction_ratio"] > 0:
                    annual_savings = round(co2_reduction_kg * 15.2, -2)
                elif "electrical" in tmpl["category"]:
                    annual_kwh_avoided = matching_stage.electricity_kwh * 12.0 * tmpl["co2_reduction_ratio"]
                    annual_savings = round(annual_kwh_avoided * 8.50, -2)
                else:
                    annual_savings = round(capex * 0.44, -2)

                annual_savings = max(60000.0, annual_savings)
                payback_months = round((capex / annual_savings) * 12.0, 1)
                roi_pct = round((annual_savings / capex) * 100.0, 1)

                three_year_net = (annual_savings * 3.0) - capex
                mac = round((-three_year_net / max(1.0, co2_reduction_tonnes * 3.0)), 2)

                recommendations.append(CircularIntervention(
                    id=f"{tmpl['id']}-{hotspot.stage_id[:4]}",
                    target_stage_id=hotspot.stage_id,
                    target_stage_name=hotspot.stage_name,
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

    # If fewer than 2 recommendations produced, supplement with sector-appropriate quick wins
    if len(recommendations) < 2:
        for tmpl in INTERVENTION_TEMPLATES:
            if tmpl["id"] in seen_template_ids:
                continue
            is_sector_match = (
                "all" in tmpl["sectors"]
                or industry_clean in tmpl["sectors"]
                or any(sec in industry_clean for sec in tmpl["sectors"])
            )
            if is_sector_match:
                seen_template_ids.add(tmpl["id"])
                top_hotspot = result.hotspots[0] if result.hotspots else result.stage_breakdowns[0]
                capex = tmpl["base_capex"]
                co2_reduction_kg = round(top_hotspot.total_co2e_kg * tmpl["co2_reduction_ratio"], 2)
                co2_reduction_tonnes = round(co2_reduction_kg / 1000.0, 2)
                annual_savings = max(50000.0, round(capex * 0.40, -2))
                payback_months = round((capex / annual_savings) * 12.0, 1)
                roi_pct = round((annual_savings / capex) * 100.0, 1)
                mac = round(-((annual_savings * 3.0) - capex) / max(1.0, co2_reduction_tonnes * 3.0), 2)

                recommendations.append(CircularIntervention(
                    id=f"{tmpl['id']}-{top_hotspot.stage_id[:4]}",
                    target_stage_id=top_hotspot.stage_id,
                    target_stage_name=top_hotspot.stage_name,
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
                if len(recommendations) >= 4:
                    break

    recommendations.sort(key=lambda x: x.payback_period_months)
    return recommendations
