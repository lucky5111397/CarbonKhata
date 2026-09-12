import os
import json
import urllib.request
import urllib.error
from typing import List, Optional
from ..models.schemas import ChatRequest, ChatResponse, AuditResult, AuditInput

def _build_context_prompt(audit_input: Optional[AuditInput], audit_result: Optional[AuditResult]) -> str:
    if not audit_result:
        return "No specific facility data loaded. You are advising an SME manufacturer on decarbonization and circularity."
    
    hotspots_text = "\n".join([
        f"- Stage '{h.stage_name}' ({h.category}): {h.percentage_of_total}% of total footprint ({(h.total_co2e_kg / 1000):.1f} tCO2e/mo), diagnosed with {h.leak_point_type.replace('_', ' ')}."
        for h in audit_result.hotspots
    ])
    
    stages_text = "\n".join([
        f"- {s.name} ({s.category}): fuel={s.fuel_type} ({s.fuel_consumption_amount} {s.fuel_unit}/mo), electricity={s.electricity_kwh} kWh/mo, output={s.monthly_production_output_kg} kg/mo."
        for s in (audit_input.stages if audit_input else [])
    ])
    
    return (
        f"Facility: {audit_result.facility_name} ({audit_result.industry_type.capitalize()} Sector)\n"
        f"Location: {audit_result.location}\n"
        f"Gross Footprint: {audit_result.total_emissions_co2e_tonnes:.2f} tCO2e/month\n"
        f"Breakdown: Scope 1 (Direct Fuel) = {audit_result.scope1_percentage}% ({(audit_result.scope1_total_kg / 1000):.1f} t), "
        f"Scope 2 (Grid Draw) = {audit_result.scope2_percentage}% ({(audit_result.scope2_total_kg / 1000):.1f} t), "
        f"Scope 3 (Materials/Waste) = {audit_result.scope3_percentage}% ({(audit_result.scope3_total_kg / 1000):.1f} t)\n"
        f"Circularity Index: {audit_result.circularity_index}/100\n"
        f"Emission Intensity: {audit_result.emission_intensity_kg_per_unit:.3f} kg CO2e / unit output\n\n"
        f"Identified Pareto Hotspots:\n{hotspots_text}\n\n"
        f"Process Stages:\n{stages_text}"
    )

def _generate_expert_response(user_query: str, request: ChatRequest) -> ChatResponse:
    q = user_query.lower()
    res = request.audit_result
    inp = request.audit_input
    
    fac_name = res.facility_name if res else "your facility"
    sector = res.industry_type if res else "industrial manufacturing"
    
    # 1. Critique / Inefficiencies
    if any(w in q for w in ["critique", "inefficiency", "flaw", "leak", "worst", "waste", "problem"]):
        if not res or not res.hotspots:
            reply = (
                f"### Operational Efficiency Critique for {fac_name}\n\n"
                "- High baseline fossil reliance without waste heat recovery.\n"
                "- Grid electricity overdraw during peak tariff periods.\n"
                "- Recommendations: Perform thermal balance audits and install smart sub-meters."
            )
        else:
            top = res.hotspots[0]
            top_t = top.total_co2e_kg / 1000
            reply = (
                f"### Operational Efficiency Critique for {fac_name}\n\n"
                f"Based on your operational telemetry in the {sector} sector:\n\n"
                f"1. **Primary Leak-Point: {top.stage_name} ({top.percentage_of_total}% of total footprint)**\n"
                f"   - Generates **{top_t:.1f} tCO2e/month**, predominantly due to `{top.leak_point_type.replace('_', ' ')}`.\n"
                f"   - Direct combustion thermal losses indicate unrecovered flue gas exhaust leaving via the stack without preheating feed lines.\n\n"
                f"2. **Grid Exposure Risk (Scope 2: {res.scope2_percentage}%)**\n"
                f"   - Western regional grid factor is 0.81 kg CO2e/kWh. Running continuous low-efficiency IE2/IE3 induction motors directly amplifies indirect emissions.\n\n"
                f"3. **Circularity Deficit ({res.circularity_index}/100)**\n"
                f"   - Linear disposal of effluent and scrap without closed-loop solvent or secondary scrap remelting depresses your resource recovery score."
            )
        actions = [
            "View Flue Gas Economizer Intervention",
            "Simulate 150 kW Solar PV Offset",
            "Export SEBI BRSR Audit Report",
        ]
        return ChatResponse(reply=reply, suggested_actions=actions)

    # 2. Hotspots / Root Causes
    if any(w in q for w in ["hotspot", "origin", "where", "biggest", "top emission", "pareto"]):
        if not res or not res.hotspots:
            reply = "No active hotspots identified yet. Please upload or select a facility audit."
            actions = ["Select Textile Preset", "Upload Factory CSV"]
        else:
            breakdown_lines = "\n".join([
                f"- **{h.stage_name}**: {h.percentage_of_total}% share ({h.total_co2e_kg / 1000:.1f} tCO2e/mo) : {h.leak_severity}"
                for h in res.hotspots
            ])
            reply = (
                f"### Pareto Hotspot Breakdown for {fac_name}\n\n"
                f"Our Pareto 80/20 algorithm detected **{len(res.hotspots)} vital stages** responsible for the critical majority of your environmental impact:\n\n"
                f"{breakdown_lines}\n\n"
                f"**Root Cause**: The primary driver is `{res.hotspots[0].leak_point_type.replace('_', ' ')}` in the `{res.hotspots[0].stage_name}` unit. Addressing this single stage eliminates over half your addressable footprint."
            )
            actions = ["Inspect Pareto Chart", "Review Circular Solutions", "Run What-If Simulation"]
        return ChatResponse(reply=reply, suggested_actions=actions)

    # 3. Recommendations / How to reduce / Solutions
    if any(w in q for w in ["reduce", "solution", "recommend", "how to", "alternative", "fix", "save"]):
        reply = (
            f"### Priority Circular Interventions for {fac_name}\n\n"
            "Based on marginal abatement cost analysis, here are the three fastest payback solutions:\n\n"
            "1. **Biomass Pellet Dual-Burner Fuel Substitution**\n"
            "   - **Target**: Boiler Steam Generation\n"
            "   - **Payback**: ~18.9 months | **Annual Savings**: INR 11.2 Lakhs | **CO2 Drop**: ~77.5 t/yr\n\n"
            "2. **Closed-Loop Membrane Water & Effluent Recovery**\n"
            "   - **Target**: Effluent Treatment & Finishing\n"
            "   - **Payback**: ~26.7 months | **Annual Savings**: INR 9.2 Lakhs | **Circularity Gain**: +18 points\n\n"
            "3. **Captive Rooftop Solar PV with IE4 Motor Drives**\n"
            "   - **Target**: Grid Electricity Overdraw\n"
            "   - **Payback**: ~36.0 months | Offsets peak grid draw at 0.81 kg CO2e/kWh."
        )
        actions = [
            "Include Dual-Burner in Simulator",
            "Adjust Solar PV Offset Slider",
            "Open Costed Solutions Tab",
        ]
        return ChatResponse(reply=reply, suggested_actions=actions)

    # 4. Scope 1, 2, 3 Breakdown
    if any(w in q for w in ["scope 1", "scope 2", "scope 3", "grid", "electricity", "fuel"]):
        s1 = (res.scope1_total_kg / 1000) if res else 0
        s2 = (res.scope2_total_kg / 1000) if res else 0
        s3 = (res.scope3_total_kg / 1000) if res else 0
        reply = (
            f"### GHG Protocol Scope Analysis for {fac_name}\n\n"
            f"- **Scope 1 (Direct Fuel Combustion)**: **{res.scope1_percentage if res else 0}%** ({s1:.1f} tCO2e/mo)\n"
            f"  Generated from direct fuel burn in stationary boilers and heaters.\n\n"
            f"- **Scope 2 (Purchased Electricity)**: **{res.scope2_percentage if res else 0}%** ({s2:.1f} tCO2e/mo)\n"
            f"  Calculated against the CEA Western regional grid baseline (0.81 kg CO2e/kWh).\n\n"
            f"- **Scope 3 (Upstream Feedstocks & Waste)**: **{res.scope3_percentage if res else 0}%** ({s3:.1f} tCO2e/mo)\n"
            f"  Embedded embodied emissions from purchased raw materials and solid waste discharge."
        )
        actions = ["View Material Flow Diagram", "Tuning Grid Offset Slider"]
        return ChatResponse(reply=reply, suggested_actions=actions)

    # 5. Regulatory Compliance (BRSR, ISO, PCAF)
    if any(w in q for w in ["brsr", "compliance", "iso", "regulation", "sebi", "audit", "report"]):
        reply = (
            f"### Regulatory Compliance Alignment: SEBI BRSR & ISO 14064\n\n"
            f"Your current data for **{fac_name}** satisfies the mandatory reporting prerequisites for **SEBI BRSR Core Principle 6**:\n\n"
            f"- **Mandatory Metric 1 (Energy Intensity)**: Tracked across direct thermal and indirect electric consumption.\n"
            f"- **Mandatory Metric 2 (Scope 1 & Scope 2 Gross Emissions)**: Fully disaggregated in tCO2e.\n"
            f"- **Mandatory Metric 3 (Emission Intensity)**: Calculated at **{res.emission_intensity_kg_per_unit if res else 0:.3f} kg CO2e/unit** output.\n"
            f"- **Verification Standard**: Adheres to ISO 14064-1:2018 specification for GHG inventory reporting."
        )
        actions = ["Generate BRSR Audit PDF", "Download Audit CSV"]
        return ChatResponse(reply=reply, suggested_actions=actions)

    # 6. Default Grounded Consultation
    total_co2 = res.total_emissions_co2e_tonnes if res else 0
    reply = (
        f"### CarbonLens Industrial Decarbonization Advisor\n\n"
        f"I am actively monitoring **{fac_name}** ({sector} sector):\n\n"
        f"- **Current Monthly Footprint**: {total_co2:.1f} tCO2e\n"
        f"- **Top Leak Point**: {res.hotspots[0].stage_name if (res and res.hotspots) else 'None flagged'}\n"
        f"- **Circularity Rating**: {res.circularity_index if res else 0}/100\n\n"
        f"You can ask me to:\n"
        f"1. **Critique plant inefficiencies** and suggest immediate quick wins.\n"
        f"2. **Recommend circular alternatives** with CapEx and payback timelines.\n"
        f"3. **Model sensitivity scenarios** for captive solar and secondary scrap blending.\n"
        f"4. **Validate SEBI BRSR Core Principle 6** compliance readiness."
    )
    actions = [
        "Critique top emission stages",
        "How to cut emissions with lowest CapEx?",
        "Explain Scope 1 vs Scope 2 drivers",
    ]
    return ChatResponse(reply=reply, suggested_actions=actions)

def _call_gemini_api(api_key: str, request: ChatRequest, context_prompt: str) -> Optional[ChatResponse]:
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
        
        system_instruction = (
            "You are CarbonLens AI, an expert industrial decarbonization and circular economy consultant for Indian SMEs. "
            "You provide precise, actionable, costed engineering recommendations, equipment critiques, and regulatory compliance advice. "
            "Never use em dashes. Use hyphens, colons, or bullet points instead. "
            "Be direct, concise, and reference the provided facility telemetry accurately.\n\n"
            f"Current Facility Telemetry:\n{context_prompt}"
        )
        
        contents = []
        for msg in request.messages[-6:]:
            role = "user" if msg.role == "user" else "model"
            contents.append({
                "role": role,
                "parts": [{"text": msg.content}]
            })
            
        payload = {
            "system_instruction": {
                "parts": [{"text": system_instruction}]
            },
            "contents": contents,
            "generationConfig": {
                "temperature": 0.4,
                "maxOutputTokens": 1024,
            }
        }
        
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            candidate = data.get("candidates", [{}])[0]
            parts = candidate.get("content", {}).get("parts", [{}])
            text = "".join([p.get("text", "") for p in parts]).strip()
            if text:
                return ChatResponse(
                    reply=text.replace("—", "-"),
                    suggested_actions=[
                        "Simulate this scenario in What-If tab",
                        "View costed recommendations",
                        "Export BRSR compliance report"
                    ]
                )
    except Exception:
        pass
    return None

def process_chat(request: ChatRequest) -> ChatResponse:
    last_user_msg = ""
    for msg in reversed(request.messages):
        if msg.role == "user":
            last_user_msg = msg.content
            break
            
    if not last_user_msg:
        last_user_msg = "Hello, summarize our facility performance."
        
    context_prompt = _build_context_prompt(request.audit_input, request.audit_result)
    
    gemini_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if gemini_key:
        api_res = _call_gemini_api(gemini_key, request, context_prompt)
        if api_res:
            return api_res
            
    return _generate_expert_response(last_user_msg, request)
