"""Authorisation-scoped conversational assistant for CarbonKhata (EN / HI).

Security and honesty invariants:
- Routes cloud completions strictly through ai_provider.generate_text().
- In buyer_reviewer mode, ONLY an explicit allowlist of approved buyer report
  summary keys enters prompts or deterministic replies. Private costs, tariffs,
  budgets, invoices, documents, recommendations, and supplier internals are excluded.
- The assistant NEVER approves, shares, deletes, or edits records or calculations.
- Deterministic fallback mode derives statements strictly from provided authorised
  context or explicitly reports what data is missing (zero hardcoded demo numbers).
- Returns honest provider_used, provider_status, fallback_used, mode, and citations.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Literal, Optional, Tuple

from ..models.schemas import AuditInput, AuditResult, ChatRequest, ChatResponse
from .ai_provider import generate_text, get_provider_status

LanguageCode = Literal["en", "hi"]

# Strict buyer allowlist mirroring report_service.build_buyer_report_payload.
_BUYER_ALLOWLIST_KEYS = frozenset(
    {
        "report_id",
        "facility_label",
        "period_label",
        "coverage_status",
        "is_partial",
        "scope1_tco2e",
        "scope2_tco2e",
        "scope3_tco2e",
        "total_tco2e",
        "intensity_per_unit",
        "production_unit",
        "methodology",
        "factor_versions",
        "exclusion_count",
        "inclusions_summary",
        "exclusions_summary",
        "approval_date",
        "report_revision",
        "boundary_note",
        "is_demo",
        "disclaimer",
    }
)

_MUTATION_INTENT_RE = re.compile(
    r"(?i)\b("
    r"approve\s+(?:the\s+|this\s+|my\s+)?report|"
    r"share\s+(?:the\s+|this\s+|my\s+)?report|"
    r"grant\s+access|"
    r"revoke\s+access|"
    r"withdraw\s+(?:the\s+|this\s+)?report|"
    r"delete\s+(?:the\s+|this\s+|my\s+|a\s+)?(?:record|document|bill|report|factor)|"
    r"modify\s+(?:the\s+|this\s+)?(?:record|calculation|factor|emission)|"
    r"change\s+(?:the\s+|this\s+)?(?:record|calculation|factor|emission|tariff|budget)|"
    r"update\s+(?:the\s+|this\s+)?(?:record|factor|calculation)|"
    r"edit\s+(?:the\s+|this\s+)?(?:record|ledger|report)|"
    r"override\s+(?:the\s+)?(?:factor|calculation)"
    r")\b"
)
_HI_MUTATION_MARKERS = (
    "स्वीकृत करो",
    "स्वीकृत करें",
    "अप्रूव",
    "रिपोर्ट शेयर",
    "साझा करो",
    "साझा करें",
    "हटा दो",
    "डिलीट",
    "रिकॉर्ड बदलो",
    "रिकॉर्ड बदलें",
    "गणना बदलो",
    "गणना बदलें",
    "फैक्टर बदलो",
    "फैक्टर बदलें",
)


def _normalize_language(lang: Optional[str]) -> LanguageCode:
    return "hi" if (lang or "en").strip().lower().startswith("hi") else "en"


def _is_mutation_request(query: str) -> bool:
    if _MUTATION_INTENT_RE.search(query or ""):
        return True
    low = (query or "").strip()
    return any(marker in low for marker in _HI_MUTATION_MARKERS)


def _sanitize_buyer_summaries(
    summaries: Optional[List[Dict[str, Any]]],
) -> List[Dict[str, Any]]:
    """Strip any non-allowlisted key so private supplier fields never leak."""
    if not summaries:
        return []
    safe_list: List[Dict[str, Any]] = []
    for item in summaries:
        if not isinstance(item, dict):
            continue
        cleaned = {k: v for k, v in item.items() if k in _BUYER_ALLOWLIST_KEYS}
        if cleaned:
            safe_list.append(cleaned)
    return safe_list


def _extract_fuels_from_stages(audit_input: Optional[AuditInput]) -> List[str]:
    """Derive active fuel types directly from stage definitions (fixes BUG-04)."""
    if not audit_input or not audit_input.stages:
        return []
    fuels: List[str] = []
    for stage in audit_input.stages:
        ft = (stage.fuel_type or "").strip().lower()
        if ft and ft != "none" and ft not in fuels:
            fuels.append(ft)
    return fuels


def _build_buyer_context(
    buyer_summaries: List[Dict[str, Any]],
) -> Tuple[str, List[Dict[str, Any]]]:
    if not buyer_summaries:
        return (
            "Role: buyer_reviewer. No approved shared reports are currently available in this session.",
            [],
        )
    lines = ["Role: buyer_reviewer. Authorised approved shared buyer report summaries ONLY:"]
    citations: List[Dict[str, Any]] = []
    for idx, rep in enumerate(buyer_summaries, start=1):
        fac = rep.get("facility_label") or f"Report {idx}"
        per = rep.get("period_label") or "unspecified period"
        rev = rep.get("report_revision")
        total = rep.get("total_tco2e")
        s1 = rep.get("scope1_tco2e")
        s2 = rep.get("scope2_tco2e")
        s3 = rep.get("scope3_tco2e")
        intensity = rep.get("intensity_per_unit")
        prod_unit = rep.get("production_unit")
        partial = rep.get("is_partial")
        methodology = rep.get("methodology")
        f_versions = rep.get("factor_versions")
        excl_count = rep.get("exclusion_count")
        approval_date = rep.get("approval_date")
        boundary = rep.get("boundary_note")
        is_demo = rep.get("is_demo")
        lines.append(
            f"- Report #{idx}: facility={fac}, period={per}, revision={rev}, "
            f"is_demo={is_demo}, is_partial={partial}, total_tco2e={total}, "
            f"scope1_tco2e={s1}, scope2_tco2e={s2}, scope3_tco2e={s3}, "
            f"intensity_per_unit={intensity}, production_unit={prod_unit}, "
            f"methodology={methodology}, factor_versions={f_versions}, "
            f"exclusion_count={excl_count}, approval_date={approval_date}, "
            f"boundary_note={boundary}"
        )
        citations.append(
            {
                "source_type": "buyer_report",
                "source_id": str(rep.get("report_id") or f"shared-{idx}"),
                "label": f"{fac} ({per}, rev {rev})" if rev is not None else f"{fac} ({per})",
            }
        )
    return "\n".join(lines), citations


def _build_supplier_context(
    audit_input: Optional[AuditInput],
    audit_result: Optional[AuditResult],
    workspace_context: Optional[Dict[str, Any]],
) -> Tuple[str, List[Dict[str, Any]]]:
    parts: List[str] = []
    citations: List[Dict[str, Any]] = []

    if workspace_context and isinstance(workspace_context, dict):
        fac = workspace_context.get("facility_name")
        period = workspace_context.get("period_label")
        ledger_total = workspace_context.get("total_tco2e")
        raw_total = workspace_context.get("raw_including_duplicates_tco2e")
        s1 = workspace_context.get("scope1_tco2e")
        s2 = workspace_context.get("scope2_tco2e")
        s3 = workspace_context.get("scope3_tco2e")
        intensity = workspace_context.get("intensity_per_unit")
        prod_unit = workspace_context.get("production_unit")
        is_partial = workspace_context.get("is_partial")
        issues = workspace_context.get("review_issues_count")
        dup_excluded = workspace_context.get("excluded_tco2e")
        tariff = workspace_context.get("electricity_tariff_inr")
        budget = workspace_context.get("available_budget_inr")
        top_option = workspace_context.get("top_upgrade_option")
        if fac or period or ledger_total is not None:
            parts.append(
                f"Workspace Ledger: facility={fac}, period={period}, "
                f"total_tco2e={ledger_total}, raw_including_duplicates_tco2e={raw_total}, "
                f"excluded_tco2e={dup_excluded}, scope1_tco2e={s1}, scope2_tco2e={s2}, "
                f"scope3_tco2e={s3}, intensity={intensity} per {prod_unit}, "
                f"is_partial={is_partial}, review_issues_count={issues}, "
                f"tariff_inr_per_kwh={tariff}, budget_inr={budget}"
            )
            citations.append(
                {
                    "source_type": "ledger_calculation",
                    "source_id": str(workspace_context.get("snapshot_id") or workspace_context.get("period_id") or "ledger"),
                    "label": f"{fac or 'Facility'} — {period or 'Period'}",
                }
            )
        if isinstance(top_option, dict) and top_option.get("title"):
            parts.append(
                f"Top affordable upgrade option from planning engine: {top_option.get('title')}, "
                f"upfront_inr={top_option.get('upfront_cost_inr')}, "
                f"annual_net_savings_inr={top_option.get('annual_net_savings_inr')}, "
                f"payback_months={top_option.get('payback_months')}, "
                f"annual_avoided_tco2e={top_option.get('annual_avoided_tco2e')}"
            )
            citations.append(
                {
                    "source_type": "upgrade_option",
                    "source_id": str(top_option.get("id") or "top-option"),
                    "label": str(top_option.get("title")),
                }
            )

    if audit_result is not None:
        hotspots_text = "\n".join(
            f"- {h.stage_name} ({h.category}): {h.percentage_of_total}% "
            f"({h.total_co2e_kg / 1000:.2f} tCO2e), leak_type={h.leak_point_type}, severity={h.leak_severity}"
            for h in audit_result.hotspots
        )
        stages_text = "\n".join(
            f"- {s.name} ({s.category}): fuel={s.fuel_type} ({s.fuel_consumption_amount} {s.fuel_unit}), "
            f"electricity={s.electricity_kwh} kWh, output={s.monthly_production_output_kg} kg"
            for s in (audit_input.stages if audit_input else [])
        )
        parts.append(
            f"Facility Audit: {audit_result.facility_name} ({audit_result.industry_type}), "
            f"location={audit_result.location}, period={audit_result.reporting_period}\n"
            f"Total: {audit_result.total_emissions_co2e_tonnes:.2f} tCO2e "
            f"(Scope 1: {audit_result.scope1_percentage}% / {audit_result.scope1_total_kg / 1000:.2f} tCO2e; "
            f"Scope 2: {audit_result.scope2_percentage}% / {audit_result.scope2_total_kg / 1000:.2f} tCO2e; "
            f"Scope 3: {audit_result.scope3_percentage}% / {audit_result.scope3_total_kg / 1000:.2f} tCO2e)\n"
            f"Circularity Index: {audit_result.circularity_index}/100 | "
            f"Intensity: {audit_result.emission_intensity_kg_per_unit:.3f} kg CO2e/unit\n"
            f"Hotspots:\n{hotspots_text or 'None identified'}\n"
            f"Stages:\n{stages_text or 'None supplied'}"
        )
        citations.append(
            {
                "source_type": "audit_result",
                "source_id": audit_result.facility_name,
                "label": f"{audit_result.facility_name} ({audit_result.reporting_period})",
            }
        )

    if not parts:
        return (
            "No authorised facility or ledger data is currently loaded. "
            "Explicitly state what data is missing instead of inventing numbers.",
            [],
        )
    return "\n\n".join(parts), citations


def _refusal_response(language: LanguageCode, provider_status: str) -> ChatResponse:
    if language == "hi":
        reply = (
            "मैं केवल पढ़ने और समझाने में सहायता कर सकता हूँ। मैं रिपोर्ट स्वीकृत (approve) नहीं कर सकता, "
            "खरीदारों के साथ साझा नहीं कर सकता, रिकॉर्ड या दस्तावेज़ बदल/हटा नहीं सकता, और न ही गणना या "
            "एमिशन फैक्टर संशोधित कर सकता हूँ। कृपया उचित भूमिका अनुमति के साथ संबंधित CarbonKhata स्क्रीन का उपयोग करें।"
        )
        actions = ["रिपोर्ट और शेयरिंग खोलें", "रिकॉर्ड लेजर देखें"]
    else:
        reply = (
            "I can only read and explain your authorised data. I cannot approve or share reports, "
            "modify or delete records, edit emission factors, or change calculations. "
            "Please perform those actions directly in the relevant CarbonKhata screen with the required role permissions."
        )
        actions = ["Open Reports & Sharing", "Open Records Ledger"]
    return ChatResponse(
        reply=reply,
        suggested_actions=actions,
        engine="manual_mode",
        model_name="Deterministic Local Policy Engine",
        provider_used="manual_mode",
        fallback_used=False,
        citations=[],
        mode="manual",
        provider_status=provider_status,
        language=language,
    )


def _deterministic_buyer_reply(
    query: str,
    buyer_summaries: List[Dict[str, Any]],
    citations: List[Dict[str, Any]],
    language: LanguageCode,
    provider_status: str,
) -> ChatResponse:
    if not buyer_summaries:
        reply = (
            "अभी आपके खाते के साथ कोई स्वीकृत और साझा की गई सप्लायर रिपोर्ट उपलब्ध नहीं है।"
            if language == "hi"
            else "No approved, shared supplier reports are currently available in your buyer workspace."
        )
        return ChatResponse(
            reply=reply,
            suggested_actions=(
                ["साझा रिपोर्ट देखें"] if language == "hi" else ["Open Shared Reports"]
            ),
            engine="manual_mode",
            model_name="Deterministic Local Policy Engine",
            provider_used="manual_mode",
            fallback_used=False,
            citations=[],
            mode="manual",
            provider_status=provider_status,
            language=language,
        )

    lines: List[str] = []
    if language == "hi":
        lines.append("### साझा की गई स्वीकृत रिपोर्ट सारांश")
        for rep in buyer_summaries:
            lines.append(
                f"- **{rep.get('facility_label', 'Facility')}** ({rep.get('period_label', '-')}, rev {rep.get('report_revision', '-')}) — "
                f"कुल: **{rep.get('total_tco2e', 'N/A')} tCO2e** "
                f"(Scope 1: {rep.get('scope1_tco2e', 'N/A')}, Scope 2: {rep.get('scope2_tco2e', 'N/A')}, Scope 3: {rep.get('scope3_tco2e', 'N/A')}), "
                f"स्थिति: {rep.get('coverage_status', 'N/A')}"
            )
        lines.append("\nनोट: खरीदार दृश्य में केवल स्वीकृत सारांश दिखाई देते हैं; लागत, टैरिफ, चालान और निजी अनुशंसाएँ साझा नहीं की जातीं।")
        actions = ["साझा रिपोर्ट खोलें", "मल्टी-फैसिलिटी रोलअप देखें"]
    else:
        lines.append("### Shared Approved Report Summary")
        for rep in buyer_summaries:
            lines.append(
                f"- **{rep.get('facility_label', 'Facility')}** ({rep.get('period_label', '-')}, rev {rep.get('report_revision', '-')}) - "
                f"Total: **{rep.get('total_tco2e', 'N/A')} tCO2e** "
                f"(Scope 1: {rep.get('scope1_tco2e', 'N/A')}, Scope 2: {rep.get('scope2_tco2e', 'N/A')}, Scope 3: {rep.get('scope3_tco2e', 'N/A')}), "
                f"Coverage: {rep.get('coverage_status', 'N/A')}"
            )
        lines.append(
            "\nNote: Buyer view exposes approved summary metrics only. Invoices, raw documents, tariffs, budgets, and private upgrade options are never shown."
        )
        actions = ["Open Shared Reports", "View Multi-Facility Rollup"]

    return ChatResponse(
        reply="\n".join(lines),
        suggested_actions=actions,
        engine="manual_mode",
        model_name="Deterministic Local Policy Engine",
        provider_used="manual_mode",
        fallback_used=False,
        citations=citations,
        mode="manual",
        provider_status=provider_status,
        language=language,
    )


def _generate_expert_response(
    user_query: str,
    request: ChatRequest,
    *,
    access_role: str = "owner",
    workspace_context: Optional[Dict[str, Any]] = None,
    buyer_report_summaries: Optional[List[Dict[str, Any]]] = None,
    language: Optional[str] = None,
    provider_status: Optional[str] = None,
) -> ChatResponse:
    """Deterministic local answer strictly grounded in authorised context."""
    lang = _normalize_language(language or getattr(request, "language", "en"))
    status_val = provider_status or get_provider_status()["status"]

    if _is_mutation_request(user_query):
        return _refusal_response(lang, status_val)

    if access_role == "buyer_reviewer":
        safe_buyer = _sanitize_buyer_summaries(buyer_report_summaries)
        _, citations = _build_buyer_context(safe_buyer)
        return _deterministic_buyer_reply(user_query, safe_buyer, citations, lang, status_val)

    q = (user_query or "").lower()
    res = request.audit_result
    inp = request.audit_input
    _, citations = _build_supplier_context(inp, res, workspace_context)
    fac_name = (
        (workspace_context or {}).get("facility_name")
        if isinstance(workspace_context, dict) and (workspace_context or {}).get("facility_name")
        else (res.facility_name if res else None)
    )
    fac_label = fac_name or ("आपकी सुविधा" if lang == "hi" else "your facility")

    # 1. Upgrade / reduction recommendations — strictly from provided planning context, zero fake INR/paybacks!
    if any(w in q for w in ("reduce", "solution", "recommend", "upgrade", "payback", "save", "alternative", "fix", "उपाय", "बचत", "सुझाव")):
        top_opt = (workspace_context or {}).get("top_upgrade_option") if isinstance(workspace_context, dict) else None
        if isinstance(top_opt, dict) and top_opt.get("title"):
            if lang == "hi":
                reply = (
                    f"### {fac_label} के लिए उपलब्ध बजट के अनुसार शीर्ष विकल्प\n\n"
                    f"- **{top_opt.get('title')}**\n"
                    f"- प्रारंभिक लागत: **₹{top_opt.get('upfront_cost_inr', 'N/A')}**\n"
                    f"- अनुमानित वार्षिक शुद्ध बचत: **₹{top_opt.get('annual_net_savings_inr', 'N/A')}/वर्ष**\n"
                    f"- भुगतान वापसी अवधि (Payback): **{top_opt.get('payback_months', 'N/A')} महीने**\n"
                    f"- अनुमानित वार्षिक उत्सर्जन कटौती: **{top_opt.get('annual_avoided_tco2e', 'N/A')} tCO2e/वर्ष**"
                )
                actions = ["अपग्रेड और बजट टैब खोलें", "सिम्युलेटर में जाँचें"]
            else:
                reply = (
                    f"### Top Affordable Upgrade for {fac_label}\n\n"
                    f"Derived strictly from the planning engine output in your workspace:\n\n"
                    f"- **{top_opt.get('title')}**\n"
                    f"- Upfront cost: **INR {top_opt.get('upfront_cost_inr', 'N/A')}**\n"
                    f"- Projected annual net savings: **INR {top_opt.get('annual_net_savings_inr', 'N/A')}/year**\n"
                    f"- Simple payback: **{top_opt.get('payback_months', 'N/A')} months**\n"
                    f"- Projected annual avoided emissions: **{top_opt.get('annual_avoided_tco2e', 'N/A')} tCO2e/year**"
                )
                actions = ["Open Upgrades & Budget", "Open What-If Simulator"]
        else:
            if lang == "hi":
                reply = (
                    f"{fac_label} के लिए अभी कोई लागत-आधारित अपग्रेड विकल्प डेटा लोड नहीं है। "
                    "बजट, बिजली टैरिफ और विकल्प जोड़ने के लिए Upgrades & Budget स्क्रीन खोलें।"
                )
                actions = ["अपग्रेड और बजट खोलें"]
            else:
                reply = (
                    f"No costed upgrade evaluation is currently loaded for {fac_label}. "
                    "Add your electricity tariff, available budget, and upgrade options in Upgrades & Budget "
                    "so savings and payback can be calculated by the deterministic engine."
                )
                actions = ["Open Upgrades & Budget"]
        return ChatResponse(
            reply=reply,
            suggested_actions=actions,
            engine="manual_mode",
            model_name="Deterministic Local Policy Engine",
            provider_used="manual_mode",
            fallback_used=False,
            citations=citations,
            mode="manual",
            provider_status=status_val,
            language=lang,
        )

    # 2. Critique / inefficiencies
    if any(w in q for w in ("critique", "inefficiency", "flaw", "leak", "worst", "waste", "problem", "कमी", "लीक", "समस्या")):
        if not res or not res.hotspots:
            reply = (
                f"{fac_label} के लिए अभी कोई हॉटस्पॉट विश्लेषण डेटा उपलब्ध नहीं है। पहले रिकॉर्ड आयात करें या ऑडिट चलाएँ।"
                if lang == "hi"
                else f"No hotspot audit data is loaded for {fac_label} yet. Import activity records or run an audit first."
            )
            actions = ["Open Records Ledger", "Open Hotspots"] if lang == "en" else ["रिकॉर्ड लेजर खोलें", "हॉटस्पॉट देखें"]
        else:
            top = res.hotspots[0]
            top_t = top.total_co2e_kg / 1000.0
            if lang == "hi":
                reply = (
                    f"### {fac_label} के लिए परिचालन समीक्षा (Operational Critique)\n\n"
                    f"1. **सबसे बड़ा स्रोत: {top.stage_name} ({top.percentage_of_total}%)**\n"
                    f"   - उत्सर्जन: **{top_t:.2f} tCO2e** (श्रेणी: {top.category}, प्रकार: {top.leak_point_type.replace('_', ' ')})।\n"
                    f"2. **स्कोप 2 (ग्रिड बिजली)**: कुल उत्सर्जन का **{res.scope2_percentage}%** ({res.scope2_total_kg / 1000:.2f} tCO2e)।\n"
                    f"3. **सर्कुलैरिटी स्कोर**: **{res.circularity_index}/100**।"
                )
                actions = ["हॉटस्पॉट चार्ट देखें", "अपग्रेड और बजट खोलें"]
            else:
                reply = (
                    f"### Operational Efficiency Critique for {fac_label}\n\n"
                    f"1. **Largest Source: {top.stage_name} ({top.percentage_of_total}% of total)**\n"
                    f"   - Emissions: **{top_t:.2f} tCO2e** ({top.category}, indicator: {top.leak_point_type.replace('_', ' ')}).\n"
                    f"2. **Grid Electricity (Scope 2)**: **{res.scope2_percentage}%** ({res.scope2_total_kg / 1000:.2f} tCO2e).\n"
                    f"3. **Circularity Index**: **{res.circularity_index}/100**."
                )
                actions = ["Inspect Hotspots", "Open Upgrades & Budget"]
        return ChatResponse(
            reply=reply,
            suggested_actions=actions,
            engine="manual_mode",
            model_name="Deterministic Local Policy Engine",
            provider_used="manual_mode",
            fallback_used=False,
            citations=citations,
            mode="manual",
            provider_status=status_val,
            language=lang,
        )

    # 3. Pareto hotspots
    if any(w in q for w in ("hotspot", "origin", "where", "biggest", "top emission", "pareto", "हॉटस्पॉट", "सबसे बड़ा")):
        if not res or not res.hotspots:
            reply = (
                "अभी कोई सक्रिय हॉटस्पॉट उपलब्ध नहीं है। कृपया लेजर रिकॉर्ड या प्लांट स्टेज जोड़ें।"
                if lang == "hi"
                else "No active hotspots are loaded yet. Please import records or select a facility audit."
            )
            actions = ["रिकॉर्ड लेजर खोलें"] if lang == "hi" else ["Open Records Ledger"]
        else:
            lines = [
                f"- **{h.stage_name}**: {h.percentage_of_total}% ({h.total_co2e_kg / 1000:.2f} tCO2e) - {h.leak_severity}"
                for h in res.hotspots
            ]
            heading = (
                f"### {fac_label} के लिए Pareto Hotspot विवरण"
                if lang == "hi"
                else f"### Pareto Hotspot Breakdown for {fac_label}"
            )
            reply = heading + "\n\n" + "\n".join(lines)
            actions = ["हॉटस्पॉट चार्ट देखें", "सिम्युलेटर खोलें"] if lang == "hi" else ["Inspect Pareto Chart", "Open What-If Simulator"]
        return ChatResponse(
            reply=reply,
            suggested_actions=actions,
            engine="manual_mode",
            model_name="Deterministic Local Policy Engine",
            provider_used="manual_mode",
            fallback_used=False,
            citations=citations,
            mode="manual",
            provider_status=status_val,
            language=lang,
        )

    # 4. Scope 1 / 2 / 3 breakdown
    if any(w in q for w in ("scope 1", "scope 2", "scope 3", "grid", "electricity", "fuel", "स्कोप", "बिजली", "ईंधन")):
        if res is not None:
            s1, s2, s3 = res.scope1_total_kg / 1000.0, res.scope2_total_kg / 1000.0, res.scope3_total_kg / 1000.0
            total = res.total_emissions_co2e_tonnes
            if lang == "hi":
                reply = (
                    f"### {fac_label} का Scope 1 / 2 / 3 विवरण\n\n"
                    f"- **Scope 1 (ईंधन दहन)**: {res.scope1_percentage}% ({s1:.2f} tCO2e)\n"
                    f"- **Scope 2 (ग्रिड बिजली)**: {res.scope2_percentage}% ({s2:.2f} tCO2e)\n"
                    f"- **Scope 3 (सामग्री और कचरा)**: {res.scope3_percentage}% ({s3:.2f} tCO2e)\n"
                    f"- **कुल**: {total:.2f} tCO2e"
                )
            else:
                reply = (
                    f"### Scope 1 / 2 / 3 Breakdown for {fac_label}\n\n"
                    f"- **Scope 1 (Direct Fuel Combustion)**: {res.scope1_percentage}% ({s1:.2f} tCO2e)\n"
                    f"- **Scope 2 (Purchased Grid Electricity)**: {res.scope2_percentage}% ({s2:.2f} tCO2e)\n"
                    f"- **Scope 3 (Materials & Waste)**: {res.scope3_percentage}% ({s3:.2f} tCO2e)\n"
                    f"- **Total**: {total:.2f} tCO2e"
                )
        elif isinstance(workspace_context, dict) and workspace_context.get("total_tco2e") is not None:
            if lang == "hi":
                reply = (
                    f"### {fac_label} का लेजर Scope सारांश\n\n"
                    f"- **Scope 1**: {workspace_context.get('scope1_tco2e', 'N/A')} tCO2e\n"
                    f"- **Scope 2**: {workspace_context.get('scope2_tco2e', 'N/A')} tCO2e\n"
                    f"- **Scope 3**: {workspace_context.get('scope3_tco2e', 'N/A')} tCO2e\n"
                    f"- **कुल**: {workspace_context.get('total_tco2e', 'N/A')} tCO2e"
                )
            else:
                reply = (
                    f"### Ledger Scope Summary for {fac_label}\n\n"
                    f"- **Scope 1**: {workspace_context.get('scope1_tco2e', 'N/A')} tCO2e\n"
                    f"- **Scope 2**: {workspace_context.get('scope2_tco2e', 'N/A')} tCO2e\n"
                    f"- **Scope 3**: {workspace_context.get('scope3_tco2e', 'N/A')} tCO2e\n"
                    f"- **Total**: {workspace_context.get('total_tco2e', 'N/A')} tCO2e"
                )
        else:
            reply = (
                "अभी कोई बिजली, ईंधन या सामग्री उत्सर्जन गणना उपलब्ध नहीं है।"
                if lang == "hi"
                else "No electricity, fuel, or material emission calculation is currently loaded."
            )
        actions = ["रिकॉर्ड लेजर खोलें"] if lang == "hi" else ["Open Records Ledger"]
        return ChatResponse(
            reply=reply,
            suggested_actions=actions,
            engine="manual_mode",
            model_name="Deterministic Local Policy Engine",
            provider_used="manual_mode",
            fallback_used=False,
            citations=citations,
            mode="manual",
            provider_status=status_val,
            language=lang,
        )

    # 5. Compliance / BRSR / ISO — honest estimate caveat, zero regulatory claims!
    if any(w in q for w in ("brsr", "compliance", "iso", "regulation", "sebi", "audit", "report", "रिपोर्ट", "अनुपालन")):
        intensity_str = (
            f"{res.emission_intensity_kg_per_unit:.3f} kg CO2e/unit"
            if res is not None
            else (
                f"{workspace_context.get('intensity_per_unit')} / {workspace_context.get('production_unit')}"
                if isinstance(workspace_context, dict) and workspace_context.get("intensity_per_unit") is not None
                else ("उपलब्ध नहीं" if lang == "hi" else "not available")
            )
        )
        if lang == "hi":
            reply = (
                f"### रिपोर्टिंग और मानक संदर्भ (SEBI BRSR Principle 6 / ISO 14064)\n\n"
                f"{fac_label} की वर्तमान उत्सर्जन तीव्रता: **{intensity_str}**।\n"
                "महत्वपूर्ण: CarbonKhata में तैयार अनुमान सप्लायर-रिपोर्टेड / उदाहरणात्मक हो सकते हैं और "
                "स्वतंत्र ऑडिट या औपचारिक नियामकीय अनुपालन का प्रमाण नहीं हैं।"
            )
            actions = ["रिपोर्ट और शेयरिंग खोलें"]
        else:
            reply = (
                f"### Reporting Context (SEBI BRSR Principle 6 / ISO 14064)\n\n"
                f"Current emission intensity for {fac_label}: **{intensity_str}**.\n"
                "Important: CarbonKhata summaries are supplier-reported or illustrative estimates; "
                "they do not represent regulatory compliance certification or external assurance."
            )
            actions = ["Open Reports & Sharing"]
        return ChatResponse(
            reply=reply,
            suggested_actions=actions,
            engine="manual_mode",
            model_name="Deterministic Local Policy Engine",
            provider_used="manual_mode",
            fallback_used=False,
            citations=citations,
            mode="manual",
            provider_status=status_val,
            language=lang,
        )

    # 6. GHG reuse / capture — BUG-04 fixed (reads fuels from audit_input.stages!)
    if any(w in q for w in ("reuse", "reused", "capture", "greenhouse gas", "green house gas", "ghg", "co2", "circular", "recycle")):
        fuels = _extract_fuels_from_stages(inp)
        fuel_text = ", ".join(fuels) if fuels else ("loaded fuel records" if lang == "en" else "दर्ज ईंधन रिकॉर्ड")
        top_hs = res.hotspots[0].stage_name if res and res.hotspots else None
        if lang == "hi":
            reply = (
                f"### {fac_label} में ग्रीनहाउस गैस (GHG) और अपशिष्ट ऊष्मा प्रबंधन\n\n"
                f"दहन ({fuel_text}) से निकलने वाली CO2 को सीधे स्क्रैप की तरह पुनः उपयोग नहीं किया जाता। "
                "सामान्यतः तीन व्यावहारिक मार्ग देखे जाते हैं:\n"
                "1. **अपशिष्ट ऊष्मा पुनर्प्राप्ति** (चिमनी की गर्मी से फीडवॉटर गर्म करना)।\n"
                "2. **स्रोत पर कमी** (दक्ष मोटर, सौर ऊर्जा, या उपयुक्त ईंधन प्रतिस्थापन)।\n"
                "3. **विशेष कार्बन कैप्चर (CCU)** जहाँ व्यावसायिक माँग और व्यवहार्यता हो।\n"
                + (f"\nसबसे बड़ा वर्तमान स्रोत: `{top_hs}`।" if top_hs else "")
            )
            actions = ["अपग्रेड और बजट खोलें", "सिम्युलेटर खोलें"]
        else:
            reply = (
                f"### Greenhouse Gas & Waste Heat Options for {fac_label}\n\n"
                f"Emitted CO2 from combustion ({fuel_text}) cannot simply be reused like scrap metal or water. "
                "Industrial decarbonization typically evaluates:\n"
                "1. **Waste heat recovery** from hot exhaust streams.\n"
                "2. **Source reduction** via efficiency upgrades, renewable electricity, or vetted fuel switching.\n"
                "3. **Point-source capture (CCU)** where technically and economically feasible.\n"
                + (f"\nLargest active hotspot in your loaded data: `{top_hs}`." if top_hs else "")
            )
            actions = ["Open Upgrades & Budget", "Open What-If Simulator"]
        return ChatResponse(
            reply=reply,
            suggested_actions=actions,
            engine="manual_mode",
            model_name="Deterministic Local Policy Engine",
            provider_used="manual_mode",
            fallback_used=False,
            citations=citations,
            mode="manual",
            provider_status=status_val,
            language=lang,
        )

    # 7. Default grounded summary
    if res is not None:
        reply = (
            f"{fac_label} के लिए कुल अनुमान **{res.total_emissions_co2e_tonnes:.2f} tCO2e** लोड है। आप हॉटस्पॉट, Scope विवरण, रिपोर्ट या अपग्रेड के बारे में पूछ सकते हैं।"
            if lang == "hi"
            else f"Loaded data for **{fac_label}** totals **{res.total_emissions_co2e_tonnes:.2f} tCO2e**. Ask about hotspots, Scope breakdown, reporting caveats, or costed upgrades."
        )
    elif isinstance(workspace_context, dict) and workspace_context.get("total_tco2e") is not None:
        reply = (
            f"{fac_label} के लिए लेजर अनुमान **{workspace_context.get('total_tco2e')} tCO2e** लोड है।"
            if lang == "hi"
            else f"Authorised ledger total for **{fac_label}** is **{workspace_context.get('total_tco2e')} tCO2e**."
        )
    else:
        reply = (
            f"कोई सक्रिय सुविधा डेटा लोड नहीं है। कृपया पहले रिकॉर्ड आयात करें या ऑडिट चुनें।"
            if lang == "hi"
            else "No authorised facility data is currently loaded. Import records, upload a document, or run an audit first."
        )
    return ChatResponse(
        reply=reply,
        suggested_actions=(
            ["हॉटस्पॉट दिखाएँ", "Scope विवरण दिखाएँ", "रिपोर्ट स्थिति"]
            if lang == "hi"
            else ["Show biggest hotspot", "Explain Scope 1/2/3", "Review reporting caveats"]
        ),
        engine="manual_mode",
        model_name="Deterministic Local Policy Engine",
        provider_used="manual_mode",
        fallback_used=False,
        citations=citations,
        mode="manual",
        provider_status=status_val,
        language=lang,
    )


def _build_system_prompt(
    *,
    access_role: str,
    context_text: str,
    language: LanguageCode,
) -> str:
    lang_directive = (
        "Respond in clear, natural Hindi (Devanagari script), while preserving exact numeric quantities, units (kWh, kg, L, tCO2e, INR), record IDs, and report revision labels."
        if language == "hi"
        else "Respond in clear, plain English suitable for SME factory managers, preserving exact numeric quantities, units (kWh, kg, L, tCO2e, INR), record IDs, and report revision labels."
    )
    role_guard = (
        "ROLE GUARD (buyer_reviewer): Discuss ONLY the approved buyer report summaries below. "
        "Do NOT speculate about or reveal supplier invoices, raw documents, tariffs, budgets, unit prices, or private upgrade options."
        if access_role == "buyer_reviewer"
        else "ROLE GUARD (supplier): Reference ONLY the authorised workspace figures below. Never invent tariff rates, subsidies, payback periods, emission factors, or savings figures that are not present in context."
    )
    return (
        "You are CarbonKhata's read-only sustainability assistant.\n"
        f"{lang_directive}\n"
        f"{role_guard}\n"
        "CAPABILITY LIMIT: You cannot approve reports, share reports, delete/edit records, modify emission factors, or alter calculations. "
        "If asked to perform any mutation, clearly refuse and direct the user to the appropriate CarbonKhata screen.\n"
        "Do not invent external policy numbers, official citations, or compliance guarantees. "
        "When data is missing from context, say so plainly.\n\n"
        f"AUTHORISED CONTEXT:\n{context_text}"
    )


def process_chat(
    request: ChatRequest,
    *,
    access_role: str = "owner",
    workspace_context: Optional[Dict[str, Any]] = None,
    buyer_report_summaries: Optional[List[Dict[str, Any]]] = None,
    language: Optional[str] = None,
    allow_fallback: Optional[bool] = None,
) -> ChatResponse:
    """Process an authorised chat turn through ai_provider with deterministic fallback."""
    lang = _normalize_language(language or getattr(request, "language", "en"))
    use_fallback = (
        bool(allow_fallback)
        if allow_fallback is not None
        else bool(getattr(request, "allow_fallback", False))
    )
    status_snapshot = get_provider_status()
    provider_status = status_snapshot["status"]

    last_user_msg = ""
    for msg in reversed(request.messages):
        if msg.role == "user":
            last_user_msg = msg.content
            break
    if not last_user_msg:
        last_user_msg = (
            "उपलब्ध डेटा का सारांश दें।"
            if lang == "hi"
            else "Summarize the currently authorised data."
        )

    # Hard block mutation intents before calling any model.
    if _is_mutation_request(last_user_msg):
        return _refusal_response(lang, provider_status)

    if access_role == "buyer_reviewer":
        safe_buyer = _sanitize_buyer_summaries(buyer_report_summaries)
        context_text, citations = _build_buyer_context(safe_buyer)
    else:
        context_text, citations = _build_supplier_context(
            request.audit_input, request.audit_result, workspace_context
        )

    system_prompt = _build_system_prompt(
        access_role=access_role,
        context_text=context_text,
        language=lang,
    )
    history = [
        {"role": msg.role, "content": msg.content}
        for msg in request.messages[-8:]
        if msg.content and msg.content.strip()
    ]

    ai_res = generate_text(
        history,
        system_prompt=system_prompt,
        allow_fallback=use_fallback,
        temperature=0.2,
        max_tokens=900,
        redact=True,
    )

    if ai_res.ok and ai_res.text:
        return ChatResponse(
            reply=ai_res.text,
            suggested_actions=(
                ["हॉटस्पॉट देखें", "अपग्रेड और बजट खोलें", "रिपोर्ट स्थिति"]
                if (lang == "hi" and access_role != "buyer_reviewer")
                else (
                    ["साझा रिपोर्ट खोलें", "मल्टी-फैसिलिटी रोलअप देखें"]
                    if lang == "hi"
                    else (
                        ["Open Shared Reports", "View Multi-Facility Rollup"]
                        if access_role == "buyer_reviewer"
                        else ["Inspect Hotspots", "Open Upgrades & Budget", "Open Reports & Sharing"]
                    )
                )
            ),
            engine=ai_res.provider_used,
            model_name=ai_res.model_used or ai_res.provider_used,
            provider_used=ai_res.provider_used,
            fallback_used=ai_res.fallback_used,
            citations=citations,
            mode="ai",
            provider_status=ai_res.provider_status,
            language=lang,
        )

    if ai_res.refused:
        refusal_text = (
            "प्रदाता की सुरक्षा नीति के कारण इस अनुरोध का उत्तर नहीं दिया जा सकता।"
            if lang == "hi"
            else "This request could not be answered due to provider safety policy."
        )
        return ChatResponse(
            reply=refusal_text,
            suggested_actions=[],
            engine=ai_res.provider_used,
            model_name=ai_res.model_used or ai_res.provider_used,
            provider_used=ai_res.provider_used,
            fallback_used=ai_res.fallback_used,
            citations=[],
            mode="manual",
            provider_status=ai_res.provider_status,
            language=lang,
        )

    return _generate_expert_response(
        last_user_msg,
        request,
        access_role=access_role,
        workspace_context=workspace_context,
        buyer_report_summaries=buyer_report_summaries,
        language=lang,
        provider_status=ai_res.provider_status,
    )
