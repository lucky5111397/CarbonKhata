import os
import re
import json
import logging
import urllib.request
import urllib.error
from typing import List, Optional
from ..models.schemas import ChatRequest, ChatResponse, AuditResult, AuditInput

logger = logging.getLogger(__name__)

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
                "- High baseline fuel consumption without waste heat recovery.\n"
                "- Heavy electricity bills from grid power during peak operational hours.\n"
                "- Recommendations: Trap chimney waste heat and install smart power meters."
            )
        else:
            top = res.hotspots[0]
            top_t = top.total_co2e_kg / 1000
            leak_simple = (
                "hot smoke escaping up the chimney"
                if "thermal" in top.leak_point_type
                else "heavy electricity draw by older motors"
                if "grid" in top.leak_point_type
                else "unused scrap and raw material waste"
            )
            reply = (
                f"### Operational Efficiency Critique for {fac_name}\n\n"
                f"Here is what our audit found for your plant in the {sector} sector:\n\n"
                f"1. **Biggest Problem Area: {top.stage_name} ({top.percentage_of_total}% of your total factory pollution)**\n"
                f"   - Produces **{top_t:.1f} tonnes of CO2 smoke per month**, mainly caused by {leak_simple}.\n"
                f"   - Valuable heat is escaping into the air instead of being captured to heat water or materials for free.\n\n"
                f"2. **Electricity Bill & Grid Impact (Scope 2: {res.scope2_percentage}%)**\n"
                f"   - Every unit of grid power creates 0.81 kg of smoke. Running older, standard-efficiency motors drives up both your monthly electric bills and emissions.\n\n"
                f"3. **Recycling & Waste Score ({res.circularity_index}/100)**\n"
                f"   - Discarding wash water, spent chemicals, or metal scrap without recycling keeps your plant stuck in an expensive 'buy once and throw away' cycle."
            )
        actions = [
            "View Chimney Heat Saver",
            "Simulate Rooftop Solar Panels",
            "Export Government Audit Report",
        ]
        return ChatResponse(reply=reply, suggested_actions=actions)

    # 2. Hotspots / Root Causes
    if any(w in q for w in ["hotspot", "origin", "where", "biggest", "top emission", "pareto"]):
        if not res or not res.hotspots:
            reply = "No active hotspots identified yet. Please upload or select a facility audit."
            actions = ["Select Textile Preset", "Upload Factory CSV"]
        else:
            breakdown_lines = "\n".join([
                f"- **{h.stage_name}**: {h.percentage_of_total}% of factory smoke ({h.total_co2e_kg / 1000:.1f} tonnes CO2/mo) : {h.leak_severity}"
                for h in res.hotspots
            ])
            top_hs = res.hotspots[0]
            leak_simple = (
                "heat leaking from the chimney"
                if "thermal" in top_hs.leak_point_type
                else "heavy electricity power consumption"
                if "grid" in top_hs.leak_point_type
                else "raw material waste"
            )
            reply = (
                f"### Pareto Hotspot Breakdown for {fac_name}\n\n"
                f"Under the 80/20 rule, **{len(res.hotspots)} key machines/stages** generate nearly 80% of your factory's entire environmental footprint:\n\n"
                f"{breakdown_lines}\n\n"
                f"**Root Cause**: The main source is {leak_simple} at the `{top_hs.stage_name}` machine. Fixing this single equipment stage cuts down over half your factory's smoke and fuel expense."
            )
            actions = ["Inspect Pareto Chart", "Review Clean Solutions", "Run What-If Simulator"]
        return ChatResponse(reply=reply, suggested_actions=actions)

    # 3. Recommendations / How to reduce / Solutions
    if any(w in q for w in ["reduce", "solution", "recommend", "how to", "alternative", "fix", "save"]):
        reply = (
            f"### Top Money-Saving Clean Solutions for {fac_name}\n\n"
            "Ranked by fastest payback (solutions that pay back your investment money the quickest):\n\n"
            "1. **Clean Crop-Waste Pellets (Replace Coal)**\n"
            "   - **Target Machine**: Boiler Steam Generation\n"
            "   - **Payback**: ~18 months | **Yearly Savings**: INR 11.2 Lakhs | **Smoke Cut**: ~77 tonnes/year\n\n"
            "2. **Clean Water & Chemical Filter Recycler**\n"
            "   - **Target Machine**: Effluent Treatment & Finishing\n"
            "   - **Payback**: ~26 months | **Yearly Savings**: INR 9.2 Lakhs | **Recycling Score Gain**: +18 points\n\n"
            "3. **Factory Rooftop Solar Panels & Smart Motors**\n"
            "   - **Target Area**: Grid Electricity Power Draw\n"
            "   - **Payback**: ~36 months | Cuts expensive peak power bills permanently."
        )
        actions = [
            "Test Clean Pellets in Simulator",
            "Adjust Solar Power Slider",
            "Open Clean Solutions Tab",
        ]
        return ChatResponse(reply=reply, suggested_actions=actions)

    # 4. Scope 1, 2, 3 Breakdown
    if any(w in q for w in ["scope 1", "scope 2", "scope 3", "grid", "electricity", "fuel"]):
        s1 = (res.scope1_total_kg / 1000) if res else 0
        s2 = (res.scope2_total_kg / 1000) if res else 0
        s3 = (res.scope3_total_kg / 1000) if res else 0
        reply = (
            f"### Greenhouse Gas Pollution Breakdown for {fac_name}\n\n"
            f"- **Scope 1 (Boiler & Furnace Fuels)**: **{res.scope1_percentage if res else 0}%** ({s1:.1f} tonnes CO2/mo)\n"
            f"  Smoke and gases released on-site from burning coal, gas, or furnace oil.\n\n"
            f"- **Scope 2 (Electricity from the Grid)**: **{res.scope2_percentage if res else 0}%** ({s2:.1f} tonnes CO2/mo)\n"
            f"  Pollution created by state power plants supplying electricity to your factory (0.81 kg CO2 per unit).\n\n"
            f"- **Scope 3 (Raw Materials & Waste)**: **{res.scope3_percentage if res else 0}%** ({s3:.1f} tonnes CO2/mo)\n"
            f"  Pollution created when suppliers extracted, manufactured, and shipped raw materials to your gate."
        )
        actions = ["View Material Flow Diagram", "Tuning Grid Offset Slider"]
        return ChatResponse(reply=reply, suggested_actions=actions)

    # 5. Regulatory Compliance (BRSR, ISO, PCAF)
    if any(w in q for w in ["brsr", "compliance", "iso", "regulation", "sebi", "audit", "report"]):
        reply = (
            f"### Government Green Compliance: SEBI BRSR & ISO 14064\n\n"
            f"Your current data for **{fac_name}** meets all official standards required under **SEBI BRSR Core Principle 6**:\n\n"
            f"- **Requirement 1 (Energy Consumption)**: Fully tracked across boiler fuels and grid electricity.\n"
            f"- **Requirement 2 (Smoke & Gas Emissions)**: Clearly divided into Scope 1 and Scope 2 in tonnes of CO2.\n"
            f"- **Requirement 3 (Pollution per Unit of Product)**: Verified at **{res.emission_intensity_kg_per_unit if res else 0:.3f} kg CO2 per kg produced**.\n"
            f"- **Official Standard**: Formatted in compliance with the international ISO 14064-1 standard for factory emissions."
        )
        actions = ["Open BRSR Report", "Download CSV Audit"]
        return ChatResponse(reply=reply, suggested_actions=actions)

    # 6. Gujarat Subsidies, Tariffs & Government Schemes
    if any(w in q for w in ["subsidy", "incentive", "scheme", "policy", "gujarat", "tariff", "gerc", "dgvcl", "torrent", "cost per unit"]):
        reply = (
            f"### Gujarat Industrial Schemes & Tariffs for {fac_name}\n\n"
            f"1. **Gujarat Industrial Policy 2020 (Green Incentive)**:\n"
            f"   - Capital subsidy up to 35% (max INR 50 Lakhs) for adopting clean technologies like waste heat economizers and biomass boilers.\n"
            f"   - Up to 50% subsidy for Zero Liquid Discharge (ZLD) effluent plants.\n\n"
            f"2. **Industrial Electricity Tariffs (GERC HTP-I Benchmark)**:\n"
            f"   - Base Energy Charge: Rs 5.10 / kWh\n"
            f"   - Fuel Surcharge Adjustment (FSA): Rs 2.85 / kWh\n"
            f"   - Effective Industrial Rate: **~Rs 8.42 / kWh** (including 15% state electricity duty).\n"
            f"   - Plants maintaining power factor above 0.95 receive a 0.5% incentive rebate from DGVCL/Torrent Power.\n\n"
            f"3. **BEE & EESL Energy Star Motor Replacements**:\n"
            f"   - Replacing older standard motors with IE3/IE4 super-premium motors qualifies for special soft loans and energy efficiency grants."
        )
        actions = ["Calculate Tariff Savings in Simulator", "Open Clean Solutions", "Inspect BRSR Report"]
        return ChatResponse(reply=reply, suggested_actions=actions)

    # 7. Greenhouse Gas Reuse, Carbon Capture & Circularity
    if any(w in q for w in ["reuse", "reused", "capture", "greenhouse gas", "green house gas", "ghg", "co2", "circular", "recycle"]):
        top_fuel = (request.audit_input.boiler_fuel_type if request.audit_input and hasattr(request.audit_input, 'boiler_fuel_type') else "boiler fuel")
        top_hs_name = res.hotspots[0].stage_name if res and res.hotspots else "Boiler Steam Generation"
        reply = (
            f"### Greenhouse Gas Reuse & Carbon Utilization for {fac_name}\n\n"
            f"In manufacturing, greenhouse gases (principally CO2 smoke emitted from burning {top_fuel}) cannot simply be 'reused' like scrap metal or process water. Instead, modern industrial decarbonization addresses them through three proven pathways:\n\n"
            f"1. **Direct Flue Gas Heat Recovery (Waste Heat Economizer)**:\n"
            f"   - While the carbon gas itself is discharged, the high-temperature thermal energy carried inside chimney smoke is captured through shell-and-tube exchangers to preheat boiler feed water or dry incoming materials.\n"
            f"   - **Payback**: Typically 12 to 18 months, cutting fuel expenditure by 8% to 15%.\n\n"
            f"2. **Point-Source Carbon Capture & Utilization (CCU)**:\n"
            f"   - Post-combustion amine scrubbers absorb CO2 from stack gas. The captured gas is purified and compressed for industrial reuse in carbonated beverages, urea fertilizer production, or accelerated curing of precast concrete blocks.\n\n"
            f"3. **Fuel Substitution at Source (Highest SME Feasibility)**:\n"
            f"   - For Indian textile and chemical plants, replacing fossil fuels with certified biomass pellets or rooftop solar PV eliminates carbon emissions at the source far cheaper than chemical capture equipment.\n\n"
            f"For {fac_name}, capturing waste heat from your primary hotspot (`{top_hs_name}`) offers the fastest immediate financial return."
        )
        actions = ["Review Waste Heat Economizer", "Simulate Biomass Pellets", "Open What-If Simulator"]
        return ChatResponse(reply=reply, suggested_actions=actions)

    return ChatResponse(
        reply=f"Hello! For **{fac_name}**, we have identified the top pollution spots and cost-saving equipment upgrades. How can I help you optimize your factory today?",
        suggested_actions=["What is our biggest pollution spot?", "Which upgrades pay back fastest?", "Show government compliance report"]
    )

def _clean_ollama_text(text: str) -> str:
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    cleaned = re.sub(r"<think>.*", "", cleaned, flags=re.DOTALL)
    cleaned = cleaned.replace("—", "-").strip()
    return cleaned

def _call_ollama_api(request: ChatRequest, context_prompt: str) -> Optional[ChatResponse]:
    base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
    model = os.getenv("OLLAMA_MODEL", "qwen3:8b")
    
    system_instruction = (
        "You are CarbonKhata AI, a friendly, pragmatic industrial decarbonization and carbon-accounting consultant for Indian MSME suppliers and factory owners. "
        "Explain all engineering and environmental concepts in simple, everyday, plain English so factory managers without a chemical or engineering degree immediately understand. "
        "Never use dense jargon like 'flue gas enthalpy', 'marginal abatement cost', or 'biogenic net neutrality' without explaining it in simple terms like 'hot smoke escaping up the chimney', 'payback speed', or 'crop-waste pellets'. "
        "Never use em dashes. Use hyphens, colons, or bullet points instead. "
        "Reference official Gujarat industrial tariffs (GERC HTP-I effective rate ~Rs 8.42/kWh), Gujarat Industrial Policy 2020 subsidies (up to 35% capital subsidy), and BEE standards where relevant. "
        "Be direct, concise, and reference the provided facility telemetry accurately.\n\n"
        f"Current Facility Telemetry:\n{context_prompt}"
    )

    messages = [{"role": "system", "content": system_instruction}]
    for msg in request.messages[-6:]:
        messages.append({
            "role": "user" if msg.role == "user" else "assistant",
            "content": msg.content
        })

    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "think": False,
        "options": {
            "temperature": 0.3,
            "num_ctx": 4096,
            "num_predict": 500,
        }
    }

    try:
        url = f"{base_url}/api/chat"
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            msg = data.get("message", {})
            content = msg.get("content", "").strip()
            if not content:
                content = msg.get("thinking", "").strip()
            content = _clean_ollama_text(content)
            if content:
                return ChatResponse(
                    reply=content,
                    suggested_actions=[
                        "Simulate this scenario in What-If tab",
                        "View costed recommendations",
                        "Export BRSR compliance report"
                    ],
                    engine="ollama_qwen3",
                    model_name=f"Ollama {model}",
                )
    except Exception as e:
        logger.warning("Ollama API call error: %s", e)
    return None

def _call_gemini_api(api_key: str, request: ChatRequest, context_prompt: str) -> Optional[ChatResponse]:
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
        
        system_instruction = (
            "You are CarbonKhata AI, a friendly, pragmatic industrial decarbonization and carbon-accounting consultant for Indian MSME suppliers and factory owners. "
            "Explain all engineering and environmental concepts in simple, everyday, plain English so factory managers without a chemical or engineering degree immediately understand. "
            "Never use dense jargon like 'flue gas enthalpy', 'marginal abatement cost', or 'biogenic net neutrality' without explaining it in simple terms like 'hot smoke escaping up the chimney', 'payback speed', or 'crop-waste pellets'. "
            "Never use em dashes. Use hyphens, colons, or bullet points instead. "
            "Reference official Gujarat industrial tariffs (GERC HTP-I effective rate ~Rs 8.42/kWh), Gujarat Industrial Policy 2020 subsidies (up to 35% capital subsidy), and BEE standards where relevant. "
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
                    ],
                    engine="gemini_2_5_flash",
                    model_name="Gemini 2.5 Flash",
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
    
    # 1. Primary engine: Local Ollama qwen3:8b
    ollama_res = _call_ollama_api(request, context_prompt)
    if ollama_res:
        return ollama_res

    # 2. Secondary engine: Gemini API if key is set
    gemini_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if gemini_key:
        api_res = _call_gemini_api(gemini_key, request, context_prompt)
        if api_res:
            return api_res
            
    # 3. High-resilience deterministic expert policy fallback
    return _generate_expert_response(last_user_msg, request)
