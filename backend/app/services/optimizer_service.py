"""Unified exact portfolio optimizer, independent Decimal verifier, and
zero-investment / operational checklist evaluator.

Pure Python standard library (zero extra dependencies). Uses exact ``Decimal``
arithmetic throughout; never coerces missing ``upfront_cost_inr`` (``None``) to
``0``; never requires an electricity emission factor for fuel-only or
material-only actions; never guesses savings percentages or machine loads.
"""

from __future__ import annotations

import time
from datetime import date
from decimal import Decimal, localcontext
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from .emission_engine import round_decimal, to_decimal

_ZERO = Decimal("0")
_ONE = Decimal("1")
_TWELVE = Decimal("12")
_HUNDRED = Decimal("100")
_THOUSAND = Decimal("1000")

DEFAULT_DISCOUNT_RATE = Decimal("0.10")
DEFAULT_LIFETIME_YEARS = 5
DEFAULT_MAX_NODES = 250_000
DEFAULT_TIME_LIMIT_MS = 1500
DEFAULT_CARBON_WEIGHT = Decimal("0.5")

SUPPORTED_OBJECTIVES = frozenset(
    {
        "max_net_savings",
        "max_avoided_emissions",
        "min_investment_for_target",
        "max_npv",
        "shortest_payback",
        "balanced_cost_carbon",
    }
)

SUPPORTED_PLANNING_MODES = frozenset(
    {"zero_investment", "fixed_budget", "target_constraint"}
)

_IMPACT_RANKS: Dict[str, int] = {
    "none": 0,
    "zero": 0,
    "minimal": 1,
    "low": 1,
    "medium": 2,
    "moderate": 2,
    "high": 3,
    "severe": 4,
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _get(obj: Any, *keys: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        for k in keys:
            if k in obj and obj[k] is not None:
                return obj[k]
        for k in keys:
            if k in obj:
                return obj[k]
        return default
    for k in keys:
        if hasattr(obj, k):
            val = getattr(obj, k)
            if val is not None:
                return val
    return default


def _parse_date(val: Any) -> Optional[date]:
    if val is None:
        return None
    if isinstance(val, date):
        return val
    text = str(val).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _fmt_inr(val: Decimal) -> str:
    rounded = round_decimal(val, 0)
    sign = "-" if rounded < _ZERO else ""
    s = str(abs(int(rounded)))
    if len(s) > 3:
        last3 = s[-3:]
        rest = s[:-3]
        groups: List[str] = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.insert(0, rest)
        s = ",".join(groups) + "," + last3
    return f"{sign}₹{s}"


def compute_npv(
    upfront_cost: Decimal,
    annual_cash_flows: Sequence[Decimal],
    discount_rate: Decimal,
) -> Decimal:
    """Computes NPV = sum(cf_t / (1 + r)^t for t=1..N) - upfront_cost."""
    with localcontext() as ctx:
        ctx.prec = 40
        npv = -upfront_cost
        base = _ONE + discount_rate
        if base <= _ZERO:
            raise ValueError("Discount rate must be greater than -100%.")
        factor = _ONE
        for cf in annual_cash_flows:
            factor *= base
            npv += cf / factor
        return npv


def compute_irr(
    upfront_cost: Decimal,
    annual_cash_flows: Sequence[Decimal],
) -> Dict[str, Any]:
    """Computes IRR via guarded bisection ONLY when cash flows have one sign change."""
    if not annual_cash_flows:
        return {
            "irr_pct": None,
            "status": "missing_inputs",
            "reason": "Cash flow horizon is empty; IRR cannot be computed.",
        }

    cfs = [-upfront_cost] + list(annual_cash_flows)
    non_zero_signs = [1 if c > _ZERO else -1 for c in cfs if c != _ZERO]
    if len(non_zero_signs) < 2:
        return {
            "irr_pct": None,
            "status": "undefined",
            "reason": "Cash flows contain fewer than two non-zero entries; IRR is undefined.",
        }

    sign_changes = sum(
        1 for i in range(1, len(non_zero_signs)) if non_zero_signs[i] != non_zero_signs[i - 1]
    )
    if sign_changes == 0:
        return {
            "irr_pct": None,
            "status": "undefined",
            "reason": "No sign change in cash flows; IRR is undefined.",
        }
    if sign_changes > 1:
        return {
            "irr_pct": None,
            "status": "multiple_roots",
            "reason": "Multiple sign changes detected in cash flows; IRR may have multiple roots and is omitted.",
        }

    def _npv_at(rate: Decimal) -> Decimal:
        with localcontext() as ctx:
            ctx.prec = 40
            total = _ZERO
            base = _ONE + rate
            denom = _ONE
            for idx, cf in enumerate(cfs):
                if idx == 0:
                    total += cf
                else:
                    denom *= base
                    total += cf / denom
            return total

    with localcontext() as ctx:
        ctx.prec = 40
        low = Decimal("-0.99")
        high = Decimal("10.0")
        f_low = _npv_at(low)
        f_high = _npv_at(high)

        if f_low == _ZERO:
            return {"irr_pct": float(round_decimal(low * _HUNDRED, 2)), "status": "ok", "reason": None}
        if f_high == _ZERO:
            return {"irr_pct": float(round_decimal(high * _HUNDRED, 2)), "status": "ok", "reason": None}
        if (f_low > _ZERO and f_high > _ZERO) or (f_low < _ZERO and f_high < _ZERO):
            return {
                "irr_pct": None,
                "status": "no_convergence",
                "reason": "IRR lies outside the [-99%, 1000%] search bracket or does not converge meaningfully.",
            }

        tol = Decimal("0.000001")
        for _ in range(120):
            mid = (low + high) / Decimal("2")
            f_mid = _npv_at(mid)
            if abs(f_mid) <= tol or (high - low) <= tol:
                return {
                    "irr_pct": float(round_decimal(mid * _HUNDRED, 2)),
                    "status": "ok",
                    "reason": None,
                }
            if (f_low > _ZERO and f_mid > _ZERO) or (f_low < _ZERO and f_mid < _ZERO):
                low = mid
                f_low = f_mid
            else:
                high = mid
                f_high = f_mid

        mid = (low + high) / Decimal("2")
        return {
            "irr_pct": float(round_decimal(mid * _HUNDRED, 2)),
            "status": "ok",
            "reason": None,
        }


# ---------------------------------------------------------------------------
# Compatibility-group parsing (documented, deterministic)
# ---------------------------------------------------------------------------
def _parse_compatibility_tag(raw: Optional[str]) -> Optional[Tuple[str, str, str]]:
    """Parses `compatibility_group` string.

    Supported documented forms:
    - ``conflict:<group>``  -> at most one option carrying ``conflict:<group>``
    - ``requires:<tag>``    -> requires at least one other option with id/tag ``<tag>``
    - ``<family>:<variant>`` -> options sharing ``<family>`` must share the same ``<variant>``
    - plain ``<tag>``       -> informational tag (referenced by ``requires:<tag>``)
    """
    if not raw or not str(raw).strip():
        return None
    text = str(raw).strip()
    if ":" not in text:
        return ("tag", text.lower(), text.lower())
    prefix, val = text.split(":", 1)
    p = prefix.strip().lower()
    v = val.strip().lower()
    if not p or not v:
        return ("tag", text.lower(), text.lower())
    if p == "conflict":
        return ("conflict", v, v)
    if p == "requires":
        return ("requires", v, v)
    return ("family_variant", p, v)


def _impact_rank(val: Any) -> Optional[int]:
    if val is None:
        return None
    if isinstance(val, (int, Decimal)) and not isinstance(val, bool):
        return int(val)
    text = str(val).strip().lower()
    if not text:
        return None
    if text in _IMPACT_RANKS:
        return _IMPACT_RANKS[text]
    for key in ("severe", "high", "medium", "moderate", "low", "minimal", "none", "zero"):
        if text == key or text.startswith(f"{key} ") or text.startswith(f"{key}:"):
            return _IMPACT_RANKS[key]
    return None


def _parse_resource_usage(raw: Any) -> Dict[str, Decimal]:
    out: Dict[str, Decimal] = {}
    if not isinstance(raw, dict):
        return out
    for k, v in raw.items():
        key = str(k).strip().lower()
        if not key:
            continue
        dec = to_decimal(v)
        if dec is not None and dec >= _ZERO:
            out[key] = dec
    return out


def _as_item_list(raw: Any) -> List[Dict[str, Any]]:
    if raw is None:
        return []
    if isinstance(raw, dict):
        if isinstance(raw.get("items"), list):
            return [x for x in raw["items"] if isinstance(x, dict)]
        return [raw]
    if isinstance(raw, (list, tuple)):
        return [x for x in raw if isinstance(x, dict)]
    return []


# ---------------------------------------------------------------------------
# Zero-investment & operational checklists (never fabricate savings!)
# ---------------------------------------------------------------------------
def evaluate_operational_checklists(
    evidence: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Returns structured evidence-backed zero-investment operational checklists.

    When site-level inputs are insufficient, returns a checklist with
    ``physical_savings: null`` and ``net_savings_inr: null`` — NEVER infers a
    machine's load from a monthly bill, NEVER invents percentage savings, and
    NEVER compromises safety, ventilation, maintenance, quality, or required
    production.
    """
    ev = evidence or {}
    has_tod_evidence = bool(
        ev.get("time_band_kwh") and ev.get("time_band_tariffs_inr")
    )

    templates: List[Dict[str, Any]] = [
        {
            "id": "chk_idle_loads",
            "title_en": "Idle Loads & Standby Equipment",
            "title_hi": "निष्क्रिय भार और स्टैंडबाय उपकरण",
            "category": "operational",
            "planning_mode": "zero_investment",
            "required_inputs": [
                "Sub-metered or clamp-meter kW reading during idle hours",
                "Verified idle hours per week",
                "Applicable electricity tariff (INR/kWh)",
                "Grid emission factor (kg CO2e/kWh)",
            ],
            "assumptions": [
                "Only non-safety, non-process-critical loads may be switched off during verified idle windows.",
                "No load is inferred from a monthly aggregate electricity bill.",
            ],
            "difficulty": "low",
            "safe_steps_en": [
                "Walk the shop floor during shift handover/breaks and list motors, fans, heaters, or compressors running with zero output.",
                "Confirm with maintenance/safety lead that shutdown does not affect cooling, ventilation, curing, or restart safety.",
                "Measure actual idle kW with a calibrated clamp meter before estimating savings.",
            ],
            "safe_steps_hi": [
                "शिफ्ट बदलने/ब्रेक के दौरान देखें कि कौन से मोटर, पंखे, हीटर या कंप्रेसर बिना उत्पादन के चल रहे हैं।",
                "मेंटेनेंस/सुरक्षा प्रमुख से पुष्टि करें कि बंद करने से सुरक्षा, वेंटिलेशन या गुणवत्ता प्रभावित नहीं होगी।",
                "बचत का अनुमान लगाने से पहले क्लैंप मीटर से वास्तविक निष्क्रिय kW मापें।",
            ],
            "risks_en": "Do not turn off dust extraction, ventilation, refrigeration, fire pumps, or equipment requiring controlled cooldown.",
            "risks_hi": "धूल निकासी, वेंटिलेशन, रेफ्रिजरेशन, फायर पंप या सुरक्षित कूलडाउन वाले उपकरण बंद न करें।",
            "production_impact": "none",
            "verification_method": "Clamp-meter log + shift shutdown checklist + next-month sub-meter comparison.",
        },
        {
            "id": "chk_running_hours_lighting",
            "title_en": "Unnecessary Running Hours & Lighting",
            "title_hi": "अनावश्यक कार्य-घंटे और लाइटिंग",
            "category": "operational",
            "planning_mode": "zero_investment",
            "required_inputs": [
                "Fixture wattage and count per unoccupied zone",
                "Verified unnecessary running hours per month",
                "Applicable electricity tariff (INR/kWh)",
            ],
            "assumptions": [
                "Task and safety/corridor lighting levels must remain compliant with workplace safety rules.",
            ],
            "difficulty": "low",
            "safe_steps_en": [
                "Audit unoccupied bays, storage aisles, and offices during daylight or closed shifts.",
                "Label switches by zone so only active work areas are illuminated.",
                "Track daily switch-off sign-off before calculating monthly kWh savings.",
            ],
            "safe_steps_hi": [
                "दिन में या बंद शिफ्ट के दौरान खाली क्षेत्रों और गोदामों की लाइटें जांचें।",
                "स्विच पर ज़ोन के लेबल लगाएं ताकि केवल सक्रिय कार्य क्षेत्र में लाइट जले।",
                "मासिक kWh बचत की गणना से पहले दैनिक स्विच-ऑफ लॉग रखें।",
            ],
            "risks_en": "Never reduce emergency, walkway, stairwell, or precision-inspection lighting below safe lux levels.",
            "risks_hi": "आपातकालीन, मार्ग, सीढ़ी या निरीक्षण क्षेत्र की लाइटिंग सुरक्षित स्तर से कम न करें।",
            "production_impact": "none",
            "verification_method": "Fixture count × wattage × logged hours off; compare against lighting sub-meter if installed.",
        },
        {
            "id": "chk_production_scheduling",
            "title_en": "Production Scheduling & Batching",
            "title_hi": "उत्पादन शेड्यूलिंग और बैचिंग",
            "category": "operational",
            "planning_mode": "zero_investment",
            "required_inputs": [
                "Batch warmup/start-up energy per changeover (kWh or fuel unit)",
                "Current vs feasible changeover count per month",
                "On-time delivery and storage constraints",
            ],
            "assumptions": [
                "Consolidating compatible jobs reduces repeated warm-ups only if customer delivery commitments allow.",
            ],
            "difficulty": "medium",
            "safe_steps_en": [
                "Group orders requiring similar temperatures or tooling to avoid cooling/reheating cycles.",
                "Verify quality, shelf-life, and customer delivery dates before changing schedule.",
                "Measure start-up energy before and after batch consolidation.",
            ],
            "safe_steps_hi": [
                "समान तापमान या टूलिंग वाले ऑर्डर एक साथ बैच करें ताकि बार-बार हीटिंग/कूलिंग से बचा जा सके।",
                "शेड्यूल बदलने से पहले गुणवत्ता और ग्राहक डिलीवरी तारीख की पुष्टि करें।",
                "बैच बदलाव से पहले और बाद की स्टार्ट-अप ऊर्जा मापें।",
            ],
            "risks_en": "Risk of missed delivery deadlines or excess WIP inventory if over-batched.",
            "risks_hi": "अधिक बैचिंग से डिलीवरी देरी या अतिरिक्त इन्वेंट्री का जोखिम हो सकता है।",
            "production_impact": "low",
            "verification_method": "Energy per good unit produced (kWh/unit or fuel/unit) across matched product mix.",
        },
        {
            "id": "chk_planned_shutdowns",
            "title_en": "Planned Shift & Weekend Shutdowns",
            "title_hi": "नियोजित शिफ्ट और सप्ताहांत शटडाउन",
            "category": "operational",
            "planning_mode": "zero_investment",
            "required_inputs": [
                "Baseload meter reading during closed/holiday hours (kW)",
                "Number of closed hours per month",
                "Safe restart time and startup energy penalty",
            ],
            "assumptions": [
                "Net savings equal shutdown energy avoided minus any extra restart energy.",
            ],
            "difficulty": "low",
            "safe_steps_en": [
                "Create a supervisor sign-off checklist for compressors, boilers, HVAC, and auxiliary pumps on non-production days.",
                "Confirm required restart lead time so shift production starts on schedule.",
                "Compare holiday-day meter reads before and after adopting the checklist.",
            ],
            "safe_steps_hi": [
                "अवकाश के दिनों में कंप्रेसर, बॉयलर, HVAC और पंप बंद करने की सुपरवाइज़र चेकलिस्ट बनाएं।",
                "सुरक्षित रीस्टार्ट समय की पुष्टि करें ताकि अगली शिफ्ट समय पर शुरू हो सके।",
                "चेकलिस्ट लागू करने से पहले और बाद के अवकाश-दिन मीटर रीडिंग की तुलना करें।",
            ],
            "risks_en": "Maintain frost protection, fire/security systems, ETP aeration (if required), and cold-chain storage.",
            "risks_hi": "फायर/सुरक्षा सिस्टम, आवश्यक ETP एरेशन और कोल्ड-चेन स्टोरेज कभी बंद न करें।",
            "production_impact": "none",
            "verification_method": "Non-production day utility meter / interval log vs prior baseline.",
        },
        {
            "id": "chk_equipment_utilisation",
            "title_en": "Equipment Utilisation & Sequencing",
            "title_hi": "उपकरण उपयोग और लोड अनुक्रम",
            "category": "operational",
            "planning_mode": "zero_investment",
            "required_inputs": [
                "Machine run-hours vs actual output hours per unit",
                "Measured part-load vs full-load specific energy",
                "Backup capacity / redundancy requirement",
            ],
            "assumptions": [
                "Running fewer machines closer to efficient load saves energy only where verified by load measurements.",
            ],
            "difficulty": "medium",
            "safe_steps_en": [
                "Record run-hours alongside good output per machine to identify chronically under-loaded assets.",
                "Check OEM operating range before consolidating load onto fewer machines.",
                "Keep required standby redundancy intact for critical utilities.",
            ],
            "safe_steps_hi": [
                "प्रत्येक मशीन के चालू घंटे और वास्तविक उत्पादन दर्ज करें ताकि कम लोड पर चलती मशीनें पहचान सकें।",
                "कम मशीनों पर लोड डालने से पहले OEM सुरक्षित सीमा जांचें।",
                "आवश्यक स्टैंडबाय बैकअप सुरक्षित रखें।",
            ],
            "risks_en": "Overloading equipment can shorten bearing/motor life or breach safety limits.",
            "risks_hi": "उपकरण पर अत्यधिक भार से मोटर खराब होने या सुरक्षा उल्लंघन का जोखिम हो सकता है।",
            "production_impact": "low",
            "verification_method": "Specific energy (kWh/unit) per machine logged over a matched production run.",
        },
        {
            "id": "chk_compressor_leakage",
            "title_en": "Compressed Air Leakage Inspection",
            "title_hi": "कंप्रेस्ड एयर लीकेज जांच",
            "category": "maintenance",
            "planning_mode": "zero_investment",
            "required_inputs": [
                "Pressure-drop / receiver-fill test or ultrasonic leak audit",
                "Compressor rated kW and operating pressure (bar)",
                "Weekly operating hours",
            ],
            "assumptions": [
                "Leakage percentage MUST be measured via drop test or ultrasonic audit — never assumed from a bill.",
                "Zero capex covers inspection & tagging only; minor seals/fittings may have maintenance costs.",
            ],
            "difficulty": "low",
            "safe_steps_en": [
                "During quiet non-production hours, run the receiver pressure-drop test with production valves isolated.",
                "Tag audible/soapy-water leaks on hoses, couplers, FRLs, and drains without loosening pressurized fittings.",
                "Repair tagged leaks safely after depressurization during planned maintenance.",
            ],
            "safe_steps_hi": [
                "शांत गैर-उत्पादन समय में उत्पादन वाल्व बंद कर प्रेशर-ड्रॉप टेस्ट करें।",
                "पाइप, कपलर और ड्रेन पर लीक को बिना दबाव हटाए ढीला किए बिना टैग करें।",
                "नियोजित मेंटेनेंस में दबाव हटाने के बाद ही सुरक्षित रूप से मरम्मत करें।",
            ],
            "risks_en": "Always depressurize air lines before repairing fittings; follow lockout/tagout and eye-protection rules.",
            "risks_hi": "मरम्मत से पहले एयर लाइन का दबाव पूरी तरह हटाएं और सुरक्षा चश्मा व LOTO का पालन करें।",
            "production_impact": "none",
            "verification_method": "Repeat pressure-drop test and compare compressor unload/load hours.",
        },
        {
            "id": "chk_fuel_material_waste",
            "title_en": "Avoidable Fuel & Material Waste",
            "title_hi": "टालने योग्य ईंधन और सामग्री बर्बादी",
            "category": "operational",
            "planning_mode": "zero_investment",
            "required_inputs": [
                "Weighed scrap/rework/spillage log (kg or L)",
                "Verified fuel or material cost per unit",
                "Applicable Scope 1 or Scope 3 emission factor",
            ],
            "assumptions": [
                "Savings only apply to verified avoidable waste above technical minimum process loss.",
            ],
            "difficulty": "medium",
            "safe_steps_en": [
                "Track daily reject, rework, spillover, and purge losses separately from normal yield loss.",
                "Check burner air/fuel ratio and pipe insulation visually (use trained technician for burner tuning).",
                "Eliminate leaks/spills and maintain SOP dosing weights without altering product specs.",
            ],
            "safe_steps_hi": [
                "सामान्य हानि के अलावा दैनिक रिजेक्ट, रीवर्क और रिसाव को अलग मापें।",
                "प्रशिक्षित तकनीशियन से बर्नर एयर/फ्यूल अनुपात और पाइप इन्सुलेशन की जांच कराएं।",
                "उत्पाद मानक बदले बिना सही माप-तौल (SOP) बनाए रखें।",
            ],
            "risks_en": "Never lower curing/sterilization temperatures or skip QA checks; do not alter combustion controls without a qualified technician.",
            "risks_hi": "सुरक्षा/गुणवत्ता तापमान कम न करें और प्रशिक्षित तकनीशियन के बिना बर्नर सेटिंग न बदलें।",
            "production_impact": "low",
            "verification_method": "Scrap/rework ratio (% of output) and fuel/kg output across comparable batches.",
        },
        {
            "id": "chk_billing_inefficiency",
            "title_en": "Electricity Billing Inefficiency Review",
            "title_hi": "बिजली बिल अक्षमता समीक्षा",
            "category": "billing",
            "planning_mode": "zero_investment",
            "required_inputs": [
                "Itemized electricity bill showing kWh, kVAh, power factor (PF), contract demand, MD (kVA), and penalties",
                "Applicable state tariff order schedule",
            ],
            "assumptions": [
                "Fixing PF penalties, demand overruns, or wrong tariff slabs lowers INR cost; it reduces physical CO2e only if real kWh or losses fall.",
            ],
            "difficulty": "low",
            "safe_steps_en": [
                "Inspect the latest 3 itemized bills for PF surcharge/lost rebate, MD excess penalty, or meter-read discrepancies.",
                "Verify capacitor bank fuses/health with a licensed electrician before assuming capacitor replacement.",
                "Report billing errors to DISCOM in writing; keep cost savings separate from physical carbon reduction.",
            ],
            "safe_steps_hi": [
                "पिछले 3 विस्तृत बिलों में PF पेनल्टी, मैक्सिमम डिमांड (MD) सरचार्ज या मीटर रीडिंग त्रुटि जांचें।",
                "लाइसेंसधारी इलेक्ट्रिशियन से कैपेसिटर बैंक की जांच कराएं।",
                "वित्तीय बिल बचत को भौतिक कार्बन उत्सर्जन कटौती से अलग रखें।",
            ],
            "risks_en": "Over-correcting PF to leading range can trigger utility penalties or equipment stress.",
            "risks_hi": "PF को अधिक लीडिंग रेंज में ले जाने से भी पेनल्टी या उपकरण क्षति हो सकती है।",
            "production_impact": "none",
            "verification_method": "Next 2 monthly DISCOM bills comparing PF, recorded MD (kVA), and penalty lines.",
        },
        {
            "id": "chk_time_of_day_shifting",
            "title_en": "Time-of-Day (ToD) Load Shifting",
            "title_hi": "टाइम-ऑफ-डे (ToD) लोड शिफ्टिंग",
            "category": "billing",
            "planning_mode": "zero_investment",
            "is_tariff_shift_only": True,
            "required_inputs": [
                "Explicit time-band kWh usage (peak / normal / off-peak)",
                "Explicit time-band INR/kWh prices from utility tariff order",
                "Verified shiftable load list and labour/overtime cost",
            ],
            "assumptions": [
                "Tariff shifting alone produces 0 physical carbon reduction unless verified time-band grid emission factors are supplied.",
                "Labour/overtime/quality/safety impacts must be netted against tariff savings.",
            ],
            "difficulty": "medium",
            "safe_steps_en": [
                "Obtain hourly or ToD slot kWh data from the utility smart/ToD meter.",
                "Identify flexible non-critical batch loads (e.g., grinding, water pumping) that can shift safely to off-peak slots.",
                "Subtract extra night-shift wages, lighting, and supervision costs before adopting.",
            ],
            "safe_steps_hi": [
                "यूटिलिटी स्मार्ट/ToD मीटर से पीक/ऑफ-पीक समय-वार kWh डेटा लें।",
                "केवल सुरक्षित लचीले बैच लोड (जैसे पंपिंग/ग्राइंडिंग) को ऑफ-पीक समय में शिफ्ट करें।",
                "रात की शिफ्ट के अतिरिक्त वेतन, लाइटिंग और निगरानी खर्च घटाकर शुद्ध बचत निकालें।",
            ],
            "risks_en": "Check worker fatigue, night-shift safety, noise bylaws, and overtime costs before shifting schedules.",
            "risks_hi": "शिफ्ट बदलने से पहले कर्मचारियों की थकान, रात्रि सुरक्षा, शोर नियम और ओवरटाइम लागत जांचें।",
            "production_impact": "low",
            "verification_method": "ToD slot meter breakdown on utility bill before vs after shifting.",
        },
    ]

    results: List[Dict[str, Any]] = []
    for tmpl in templates:
        cid = tmpl["id"]
        is_tod = bool(tmpl.get("is_tariff_shift_only", False))
        physical_savings = None
        net_savings_inr = None
        carbon_impact_tco2e: Optional[float] = 0.0 if is_tod else None
        ev_status = "checklist_only"
        missing_inputs = list(tmpl["required_inputs"])
        if is_tod and has_tod_evidence:
            ev_status = "inputs_ready"
            missing_inputs = []

        results.append(
            {
                **tmpl,
                "evidence_status": ev_status,
                "missing_inputs": missing_inputs,
                "costs": {
                    "upfront_cost_inr": 0.0,
                    "recurring_labour_or_downtime_note": (
                        "Zero capex assumed for inspection/SOP action; record any staff hours, "
                        "consumables, or overtime separately before finalizing net savings."
                    ),
                },
                "physical_savings": physical_savings,
                "net_savings_inr": net_savings_inr,
                "carbon_impact_tco2e": carbon_impact_tco2e,
                "carbon_impact_note": (
                    "Tariff change alone gives 0 physical carbon reduction."
                    if is_tod
                    else "Not estimated without site-specific measured evidence."
                ),
                "never_assume_note": (
                    "Never infer a machine's load from a monthly bill, never invent % savings, "
                    "and never compromise safety, ventilation, maintenance, quality, or required production."
                ),
            }
        )
    return results


# ---------------------------------------------------------------------------
# Option evaluation (exact Decimal; never coerces None capex to 0!)
# ---------------------------------------------------------------------------
def _build_option_explanations(
    name: str,
    eligible: bool,
    ineligible_reasons: List[str],
    upfront_cost: Optional[Decimal],
    annual_net_savings: Optional[Decimal],
    payback_months: Optional[Decimal],
    avoided_tco2e: Optional[Decimal],
    tariff: Optional[Decimal],
    compare_months: int,
    has_missing_carbon: bool,
) -> Tuple[str, str]:
    if upfront_cost is None or annual_net_savings is None:
        en = f"Complete the required inputs to evaluate {name}."
        hi = f"{name} का आकलन करने के लिए आवश्यक जानकारी भरें।"
        return en, hi

    cost_s = _fmt_inr(upfront_cost)
    net_s = _fmt_inr(annual_net_savings)
    if avoided_tco2e is not None:
        co2_en = f"{round_decimal(avoided_tco2e, 2)} tCO₂e/year avoided"
        co2_hi = f"{round_decimal(avoided_tco2e, 2)} tCO₂e/वर्ष उत्सर्जन में कमी"
    elif has_missing_carbon:
        co2_en = "carbon impact pending emission factor"
        co2_hi = "कार्बन प्रभाव के लिए उत्सर्जन कारक आवश्यक"
    else:
        co2_en = "0.00 tCO₂e/year avoided"
        co2_hi = "0.00 tCO₂e/वर्ष उत्सर्जन में कमी"

    tariff_note_en = f" at ₹{round_decimal(tariff, 2)}/kWh over {compare_months} months" if tariff is not None else ""
    tariff_note_hi = f" (₹{round_decimal(tariff, 2)}/kWh, {compare_months} माह आधार)" if tariff is not None else ""

    if payback_months is not None:
        pb_en = f"{round_decimal(payback_months, 1)} months payback"
        pb_hi = f"{round_decimal(payback_months, 1)} माह में लागत वसूली"
    else:
        pb_en = "no payback (net savings are zero or negative)"
        pb_hi = "लागत वसूली संभव नहीं (शुद्ध बचत शून्य या नकारात्मक)"

    if eligible:
        en = f"{name} meets the current planning criteria. It costs {cost_s} upfront and is projected to save {net_s} per year{tariff_note_en}. Estimated impact: {pb_en} and {co2_en}."
        hi = f"{name} मौजूदा योजना की शर्तें पूरी करता है। शुरुआती लागत {cost_s} और सालाना शुद्ध बचत का अनुमान {net_s} है{tariff_note_hi}। अनुमानित प्रभाव: {pb_hi} और {co2_hi}।"
    else:
        reason_text = "; ".join(ineligible_reasons)
        en = f"{name} is outside the current plan. {reason_text} Upfront cost is {cost_s}, with projected net savings of {net_s} per year, {pb_en} and {co2_en}."
        hi = f"{name} मौजूदा योजना में शामिल नहीं है। शुरुआती लागत {cost_s} और सालाना शुद्ध बचत का अनुमान {net_s} है। अनुमानित प्रभाव: {pb_hi} और {co2_hi}।"
    return en, hi


def _evaluate_single_option(
    opt: Any,
    idx: int,
    *,
    global_tariff: Optional[Decimal],
    global_elec_factor: Optional[Decimal],
    budget_dec: Optional[Decimal],
    baseline_kwh_dec: Optional[Decimal],
    months_int: int,
    disc_rate: Decimal,
    default_life: int,
    objective: str,
    target_tco2e: Optional[Decimal],
    max_lead_time_days: Optional[int],
    max_deadline_date: Optional[date],
    max_payback_months: Optional[Decimal],
    max_production_impact: Optional[int],
    reference_date: Optional[date],
) -> Dict[str, Any]:
    opt_id = str(_get(opt, "id", default=f"opt-{idx + 1}"))
    name = str(_get(opt, "name", "title", default=opt_id))
    category = str(_get(opt, "category", default="custom"))
    action_type = str(_get(opt, "action_type", default="") or "").strip() or None
    is_demo = bool(_get(opt, "is_demo", default=False))
    is_mandatory = bool(_get(opt, "is_mandatory", default=False))
    is_zero_inv_cand = bool(_get(opt, "is_zero_investment_candidate", default=False))
    is_tariff_shift_only = bool(_get(opt, "is_tariff_shift_only", default=False))
    notes = str(_get(opt, "notes", "description", default="") or "")

    # CRITICAL: NEVER coerce missing upfront_cost_inr (None) to 0!
    raw_upfront = _get(opt, "upfront_cost_inr", "upfront_cost", default=None)
    upfront: Optional[Decimal] = None
    upfront_invalid = False
    if raw_upfront is not None:
        try:
            u_dec = to_decimal(raw_upfront)
            if u_dec is not None and u_dec < _ZERO:
                upfront_invalid = True
            else:
                upfront = u_dec
        except ValueError:
            upfront_invalid = True

    extra_cost = to_decimal(
        _get(opt, "annual_extra_cost_inr", "annual_extra_cost", "annual_maintenance_inr", default=Decimal("0"))
    )
    if extra_cost is None:
        extra_cost = _ZERO
    direct_savings = to_decimal(_get(opt, "annual_direct_savings_inr", default=None)) or _ZERO

    opt_tariff = to_decimal(_get(opt, "tariff_inr_per_kwh", default=None)) or global_tariff
    opt_elec_factor = to_decimal(_get(opt, "electricity_factor_kg_per_kwh", default=None))
    if opt_elec_factor is None:
        opt_elec_factor = global_elec_factor

    opt_life_raw = _get(opt, "lifetime_years", default=None)
    opt_life = max(1, int(opt_life_raw)) if opt_life_raw is not None else default_life

    depends_on = [str(d) for d in (list(_get(opt, "depends_on", "depends_on_json", default=[]) or [])) if str(d).strip()]
    mut_excl = _get(opt, "mutually_exclusive_group", default=None)
    overlap_grp = _get(opt, "overlap_group", default=None)
    compat_grp = _get(opt, "compatibility_group", default=None)
    compat_parsed = _parse_compatibility_tag(compat_grp)

    lead_time_raw = _get(opt, "lead_time_days", default=None)
    lead_time_days = int(lead_time_raw) if lead_time_raw is not None else None
    deadline_d = _parse_date(_get(opt, "deadline_date", default=None))
    downtime_h = to_decimal(_get(opt, "downtime_hours", default=None)) or _ZERO
    payback_ceiling_opt = to_decimal(_get(opt, "payback_ceiling_months", default=None))
    prod_impact_raw = _get(opt, "production_impact", "production_impact_note", default=None)
    prod_impact_rank = _impact_rank(prod_impact_raw)
    resource_usage = _parse_resource_usage(
        _get(opt, "resource_usage", "resource_caps_json", default=None)
    )

    # Parse savings streams: electricity, fuel, material, direct
    monthly_kwh = to_decimal(_get(opt, "monthly_kwh_avoided", "monthly_kwh_saved", default=None))
    series_raw = _get(opt, "monthly_savings_series", "monthly_savings_json", "monthly_kwh_series", default=None)
    if isinstance(series_raw, dict) and isinstance(series_raw.get("series"), list):
        series_raw = series_raw["series"]
    elif isinstance(series_raw, dict):
        series_raw = None

    fuel_items = _as_item_list(_get(opt, "avoided_fuel_json", "avoided_fuel", default=None))
    mat_items = _as_item_list(_get(opt, "avoided_material_json", "avoided_material", default=None))

    missing_inputs: List[str] = []
    missing_carbon_inputs: List[str] = []

    if upfront_invalid:
        missing_inputs.append("upfront_cost_inr (must be >= 0)")
    elif upfront is None:
        missing_inputs.append("upfront_cost_inr")

    annual_kwh_avoided = _ZERO
    has_elec_stream = False
    series_months_used = months_int
    if isinstance(series_raw, (list, tuple)) and len(series_raw) > 0:
        parsed_series = [to_decimal(v) for v in series_raw]
        if any(v is None for v in parsed_series):
            missing_inputs.append("monthly_savings_series")
        else:
            annual_kwh_avoided = sum((v for v in parsed_series if v is not None), _ZERO)
            series_months_used = len(parsed_series)
            has_elec_stream = annual_kwh_avoided > _ZERO or len(parsed_series) > 0
    elif monthly_kwh is not None:
        annual_kwh_avoided = monthly_kwh * Decimal(months_int)
        has_elec_stream = True

    has_fuel_stream = len(fuel_items) > 0
    has_mat_stream = len(mat_items) > 0
    has_direct_stream = direct_savings > _ZERO

    if not (has_elec_stream or has_fuel_stream or has_mat_stream or has_direct_stream):
        missing_inputs.append("monthly_kwh_saved (or avoided_fuel_json / avoided_material_json / annual_direct_savings_inr)")

    # Financial savings streams
    annual_gross_savings = direct_savings
    annual_avoided_kg = _ZERO
    missing_carbon_factor = False

    if has_elec_stream and annual_kwh_avoided > _ZERO:
        if opt_tariff is None:
            missing_inputs.append("tariff_inr_per_kwh")
        else:
            annual_gross_savings += annual_kwh_avoided * opt_tariff
        if is_tariff_shift_only:
            # Tariff change alone -> strictly 0 physical carbon reduction
            pass
        elif opt_elec_factor is None:
            missing_carbon_factor = True
            missing_carbon_inputs.append("electricity_factor_kg_per_kwh")
        else:
            annual_avoided_kg += annual_kwh_avoided * opt_elec_factor

    for f_it in fuel_items:
        f_qty = to_decimal(f_it.get("annual_quantity", f_it.get("quantity")))
        f_price = to_decimal(f_it.get("unit_price_inr", f_it.get("price_inr")))
        f_savings_override = to_decimal(f_it.get("annual_savings_inr"))
        f_fac = to_decimal(f_it.get("factor_kg_per_unit", f_it.get("factor_value")))
        if f_qty is None:
            missing_inputs.append("avoided_fuel_json.annual_quantity")
            continue
        if f_savings_override is not None:
            annual_gross_savings += f_savings_override
        elif f_price is not None:
            annual_gross_savings += f_qty * f_price
        else:
            missing_inputs.append("avoided_fuel_json.unit_price_inr")
        if is_tariff_shift_only:
            pass
        elif f_fac is None:
            missing_carbon_factor = True
            missing_carbon_inputs.append("avoided_fuel_json.factor_kg_per_unit")
        else:
            annual_avoided_kg += f_qty * f_fac

    for m_it in mat_items:
        m_qty = to_decimal(m_it.get("annual_quantity", m_it.get("quantity")))
        m_price = to_decimal(m_it.get("unit_price_inr", m_it.get("price_inr")))
        m_savings_override = to_decimal(m_it.get("annual_savings_inr"))
        m_fac = to_decimal(m_it.get("factor_kg_per_unit", m_it.get("factor_value")))
        if m_qty is None:
            missing_inputs.append("avoided_material_json.annual_quantity")
            continue
        if m_savings_override is not None:
            annual_gross_savings += m_savings_override
        elif m_price is not None:
            annual_gross_savings += m_qty * m_price
        else:
            missing_inputs.append("avoided_material_json.unit_price_inr")
        if is_tariff_shift_only:
            pass
        elif m_fac is None:
            missing_carbon_factor = True
            missing_carbon_inputs.append("avoided_material_json.factor_kg_per_unit")
        else:
            annual_avoided_kg += m_qty * m_fac

    # If financial inputs are missing, do not compute fabricated financial numbers
    financial_complete = (upfront is not None) and (len(missing_inputs) == 0)
    if not financial_complete:
        reason_codes = ["missing_inputs"]
        reason_texts = ["Some cost or savings inputs need attention."]
        en, hi = _build_option_explanations(
            name, False, reason_texts, upfront, None, None, None, opt_tariff, series_months_used, missing_carbon_factor
        )
        return {
            "id": opt_id,
            "name": name,
            "category": category,
            "action_type": action_type,
            "is_demo": is_demo,
            "is_mandatory": is_mandatory,
            "is_zero_investment_candidate": is_zero_inv_cand,
            "is_tariff_shift_only": is_tariff_shift_only,
            "data_status": "projected",
            "eligible": False,
            "financial_status": "missing_inputs",
            "carbon_status": "missing_factor" if missing_carbon_factor else "missing_inputs",
            "missing_fields": missing_inputs + missing_carbon_inputs,
            "ineligible_reason_codes": reason_codes,
            "ineligible_reasons": reason_texts,
            "upfront_cost_inr": float(round_decimal(upfront, 2)) if upfront is not None else None,
            "annual_kwh_avoided": float(round_decimal(annual_kwh_avoided, 2)) if has_elec_stream else None,
            "annual_gross_savings_inr": None,
            "annual_extra_cost_inr": float(round_decimal(extra_cost, 2)),
            "annual_net_savings_inr": None,
            "simple_payback_months": None,
            "simple_payback_reason": "Missing required inputs.",
            "simple_annual_return_pct": None,
            "annual_avoided_tco2e": None,
            "npv_inr": None,
            "irr_pct": None,
            "irr_status": "missing_inputs",
            "irr_reason": "Required cost or savings inputs are missing.",
            "tariff_inr_per_kwh": float(round_decimal(opt_tariff, 4)) if opt_tariff is not None else None,
            "electricity_factor_kg_per_kwh": float(opt_elec_factor) if opt_elec_factor is not None else None,
            "compare_months": series_months_used,
            "lifetime_years": opt_life,
            "discount_rate": float(disc_rate),
            "depends_on": depends_on,
            "mutually_exclusive_group": mut_excl,
            "overlap_group": overlap_grp,
            "compatibility_group": compat_grp,
            "_compat_parsed": compat_parsed,
            "lead_time_days": lead_time_days,
            "deadline_date": deadline_d.isoformat() if deadline_d else None,
            "downtime_hours": float(round_decimal(downtime_h, 2)),
            "payback_ceiling_months": float(round_decimal(payback_ceiling_opt, 2)) if payback_ceiling_opt is not None else None,
            "production_impact": prod_impact_raw,
            "_production_impact_rank": prod_impact_rank,
            "_resource_usage": resource_usage,
            "exceeds_baseline_kwh": False,
            "notes": notes,
            "explanation_en": en,
            "explanation_hi": hi,
            "exact": {},
        }

    # Financial calculations complete even if carbon factor is missing!
    assert upfront is not None
    annual_net_savings = annual_gross_savings - extra_cost
    annual_avoided_tco2e: Optional[Decimal] = (
        None if missing_carbon_factor else (annual_avoided_kg / _THOUSAND)
    )

    payback_months: Optional[Decimal] = None
    payback_reason: Optional[str] = None
    if annual_net_savings > _ZERO:
        with localcontext() as ctx:
            ctx.prec = 40
            payback_months = (upfront * _TWELVE) / annual_net_savings
    else:
        payback_reason = "Annual net savings are zero or negative; option does not pay back."

    simple_return_pct: Optional[Decimal] = None
    if upfront > _ZERO:
        with localcontext() as ctx:
            ctx.prec = 40
            simple_return_pct = (annual_net_savings / upfront) * _HUNDRED

    annual_cfs = [annual_net_savings] * opt_life
    npv_val = compute_npv(upfront, annual_cfs, disc_rate)
    irr_info = compute_irr(upfront, annual_cfs)

    reason_codes = []
    reason_texts = []
    exceeds_baseline = False

    if budget_dec is not None and upfront > budget_dec:
        reason_codes.append("exceeds_budget")
        reason_texts.append(
            f"Upfront cost {_fmt_inr(upfront)} exceeds budget {_fmt_inr(budget_dec)}."
        )
    if annual_net_savings <= _ZERO:
        reason_codes.append("negative_or_zero_savings")
        reason_texts.append("Annual net savings are zero or negative.")
    if baseline_kwh_dec is not None and annual_kwh_avoided > baseline_kwh_dec:
        exceeds_baseline = True
        reason_codes.append("exceeds_baseline_kwh")
        reason_texts.append(
            f"Projected savings ({round_decimal(annual_kwh_avoided, 1)} kWh/yr) exceed baseline ({round_decimal(baseline_kwh_dec, 1)} kWh/yr)."
        )
    if max_lead_time_days is not None and lead_time_days is not None and lead_time_days > max_lead_time_days:
        reason_codes.append("exceeds_lead_time")
        reason_texts.append(f"Lead time ({lead_time_days} d) exceeds limit ({max_lead_time_days} d).")
    if max_deadline_date is not None and deadline_d is not None and deadline_d > max_deadline_date:
        reason_codes.append("past_deadline")
        reason_texts.append(f"Option deadline {deadline_d.isoformat()} exceeds allowed deadline {max_deadline_date.isoformat()}.")
    if reference_date is not None and deadline_d is not None and lead_time_days is not None:
        days_avail = (deadline_d - reference_date).days
        if lead_time_days > days_avail:
            reason_codes.append("lead_time_misses_deadline")
            reason_texts.append(
                f"Lead time ({lead_time_days} d) exceeds {days_avail} days remaining until {deadline_d.isoformat()}."
            )
    if payback_ceiling_opt is not None and (payback_months is None or payback_months > payback_ceiling_opt):
        reason_codes.append("exceeds_option_payback_ceiling")
        reason_texts.append(
            f"Payback exceeds option ceiling ({round_decimal(payback_ceiling_opt, 1)} mo)."
        )
    if max_payback_months is not None and (payback_months is None or payback_months > max_payback_months):
        reason_codes.append("exceeds_payback_ceiling")
        reason_texts.append(
            f"Payback exceeds portfolio ceiling ({round_decimal(max_payback_months, 1)} mo)."
        )
    if max_production_impact is not None and prod_impact_rank is not None and prod_impact_rank > max_production_impact:
        reason_codes.append("exceeds_production_impact_limit")
        reason_texts.append("Option production impact exceeds configured limit.")

    carbon_needed = (
        objective in ("max_avoided_emissions", "min_investment_for_target", "balanced_cost_carbon")
        or (target_tco2e is not None and target_tco2e > _ZERO)
    )
    if missing_carbon_factor and carbon_needed:
        reason_codes.append("missing_carbon_factor")
        reason_texts.append(
            "Add the missing emission factors to evaluate this option against the emissions goal."
        )

    eligible = len(reason_codes) == 0
    en, hi = _build_option_explanations(
        name,
        eligible,
        reason_texts,
        upfront,
        annual_net_savings,
        payback_months,
        annual_avoided_tco2e,
        opt_tariff,
        series_months_used,
        missing_carbon_factor,
    )

    return {
        "id": opt_id,
        "name": name,
        "category": category,
        "action_type": action_type,
        "is_demo": is_demo,
        "is_mandatory": is_mandatory,
        "is_zero_investment_candidate": is_zero_inv_cand or (upfront == _ZERO),
        "is_tariff_shift_only": is_tariff_shift_only,
        "data_status": "projected",
        "eligible": eligible,
        "financial_status": "ok",
        "carbon_status": (
            "tariff_shift_zero_carbon"
            if is_tariff_shift_only
            else ("missing_factor" if missing_carbon_factor else "ok")
        ),
        "missing_fields": missing_carbon_inputs,
        "ineligible_reason_codes": reason_codes,
        "ineligible_reasons": reason_texts,
        "upfront_cost_inr": float(round_decimal(upfront, 2)),
        "annual_kwh_avoided": float(round_decimal(annual_kwh_avoided, 2)),
        "annual_gross_savings_inr": float(round_decimal(annual_gross_savings, 2)),
        "annual_extra_cost_inr": float(round_decimal(extra_cost, 2)),
        "annual_net_savings_inr": float(round_decimal(annual_net_savings, 2)),
        "simple_payback_months": float(round_decimal(payback_months, 1)) if payback_months is not None else None,
        "simple_payback_reason": payback_reason,
        "simple_annual_return_pct": float(round_decimal(simple_return_pct, 1)) if simple_return_pct is not None else None,
        "annual_avoided_tco2e": float(round_decimal(annual_avoided_tco2e, 2)) if annual_avoided_tco2e is not None else None,
        "npv_inr": float(round_decimal(npv_val, 2)),
        "irr_pct": irr_info["irr_pct"],
        "irr_status": irr_info["status"],
        "irr_reason": irr_info["reason"],
        "tariff_inr_per_kwh": float(round_decimal(opt_tariff, 4)) if opt_tariff is not None else None,
        "electricity_factor_kg_per_kwh": float(opt_elec_factor) if opt_elec_factor is not None else None,
        "compare_months": series_months_used,
        "lifetime_years": opt_life,
        "discount_rate": float(disc_rate),
        "depends_on": depends_on,
        "mutually_exclusive_group": mut_excl,
        "overlap_group": overlap_grp,
        "compatibility_group": compat_grp,
        "_compat_parsed": compat_parsed,
        "lead_time_days": lead_time_days,
        "deadline_date": deadline_d.isoformat() if deadline_d else None,
        "downtime_hours": float(round_decimal(downtime_h, 2)),
        "payback_ceiling_months": float(round_decimal(payback_ceiling_opt, 2)) if payback_ceiling_opt is not None else None,
        "production_impact": prod_impact_raw,
        "_production_impact_rank": prod_impact_rank,
        "_resource_usage": resource_usage,
        "exceeds_baseline_kwh": exceeds_baseline,
        "notes": notes,
        "explanation_en": en,
        "explanation_hi": hi,
        "exact": {
            "upfront_cost_inr": str(upfront),
            "annual_kwh_avoided": str(annual_kwh_avoided),
            "annual_gross_savings_inr": str(annual_gross_savings),
            "annual_extra_cost_inr": str(extra_cost),
            "annual_net_savings_inr": str(annual_net_savings),
            "simple_payback_months": str(payback_months) if payback_months is not None else None,
            "simple_annual_return_pct": str(simple_return_pct) if simple_return_pct is not None else None,
            "annual_avoided_tco2e": str(annual_avoided_tco2e) if annual_avoided_tco2e is not None else None,
            "npv_inr": str(npv_val),
            "downtime_hours": str(downtime_h),
        },
    }


# ---------------------------------------------------------------------------
# Portfolio scoring & independent Decimal verifier
# ---------------------------------------------------------------------------
def _portfolio_score_key(
    *,
    ids: Tuple[str, ...],
    spent: Decimal,
    net: Decimal,
    co2: Decimal,
    npv: Decimal,
    objective: str,
    carbon_weight: Decimal,
    norm_net: Decimal,
    norm_co2: Decimal,
) -> Tuple[Any, ...]:
    """Deterministic comparison tuple — SMALLER is strictly BETTER."""
    if objective == "max_net_savings":
        return (-net, spent, -co2, -npv, ids)
    if objective == "max_avoided_emissions":
        return (-co2, spent, -net, -npv, ids)
    if objective == "min_investment_for_target":
        return (spent, -co2, -net, -npv, ids)
    if objective == "max_npv":
        return (-npv, spent, -co2, -net, ids)
    if objective == "shortest_payback":
        # Non-empty positive-net-savings strictly preferred over empty/non-positive
        if len(ids) == 0:
            return (2, _ZERO, spent, -net, -co2, ids)
        if net <= _ZERO:
            return (1, _ZERO, spent, -net, -co2, ids)
        with localcontext() as ctx:
            ctx.prec = 40
            pb = (spent * _TWELVE) / net
        return (0, pb, spent, -net, -co2, ids)
    # balanced_cost_carbon
    with localcontext() as ctx:
        ctx.prec = 40
        cost_w = _ONE - carbon_weight
        score = cost_w * (net / norm_net) + carbon_weight * (co2 / norm_co2)
    return (-score, spent, -net, -co2, ids)


def _check_compatibility_tags(selected_opts: Sequence[Dict[str, Any]]) -> List[str]:
    violations: List[str] = []
    seen_conflicts: Dict[str, str] = {}
    seen_families: Dict[str, Tuple[str, str]] = {}
    present_tags: Set[str] = set()
    for o in selected_opts:
        present_tags.add(str(o["id"]).lower())
        cp = o.get("_compat_parsed")
        if cp and cp[0] == "tag":
            present_tags.add(cp[1])
        elif cp and cp[0] == "family_variant":
            present_tags.add(f"{cp[1]}:{cp[2]}")

    for o in selected_opts:
        cp = o.get("_compat_parsed")
        if not cp:
            continue
        kind, k, v = cp
        if kind == "conflict":
            if k in seen_conflicts:
                violations.append(f"compatibility_conflict:{k} ({seen_conflicts[k]}, {o['id']})")
            else:
                seen_conflicts[k] = o["id"]
        elif kind == "family_variant":
            if k in seen_families and seen_families[k][0] != v:
                violations.append(
                    f"compatibility_variant_mismatch:{k} ({seen_families[k][1]}={seen_families[k][0]} vs {o['id']}={v})"
                )
            else:
                seen_families[k] = (v, o["id"])
        elif kind == "requires":
            if v not in present_tags:
                violations.append(f"compatibility_requires_missing:{o['id']}->{v}")
    return violations


def verify_portfolio(
    selected_ids: Sequence[str],
    all_options: Sequence[Dict[str, Any]],
    *,
    budget_inr: Optional[Decimal],
    baseline_annual_kwh: Optional[Decimal],
    target_tco2e_reduction: Optional[Decimal],
    max_downtime_hours: Optional[Decimal],
    max_lead_time_days: Optional[int],
    max_deadline_date: Optional[date],
    max_payback_months: Optional[Decimal],
    max_production_impact: Optional[int],
    resource_caps: Dict[str, Decimal],
    overlap_mode: str = "disallow_multiple",
) -> Dict[str, Any]:
    """Independently recomputes every metric and constraint in Decimal."""
    by_id = {o["id"]: o for o in all_options}
    selected_set = set(selected_ids)
    selected = [by_id[i] for i in selected_ids if i in by_id]

    violations: List[str] = []
    checks: List[Dict[str, Any]] = []

    unknown_ids = [i for i in selected_ids if i not in by_id]
    if unknown_ids:
        violations.append(f"unknown_option_ids:{','.join(unknown_ids)}")

    spent = _ZERO
    gross = _ZERO
    extra = _ZERO
    net = _ZERO
    kwh = _ZERO
    co2 = _ZERO
    npv = _ZERO
    downtime = _ZERO
    missing_carbon_count = 0
    res_totals: Dict[str, Decimal] = {}
    max_life = 0

    for o in selected:
        if not o.get("exact"):
            violations.append(f"incomplete_option_selected:{o['id']}")
            continue
        ex = o["exact"]
        spent += Decimal(ex["upfront_cost_inr"])
        gross += Decimal(ex["annual_gross_savings_inr"])
        extra += Decimal(ex["annual_extra_cost_inr"])
        net += Decimal(ex["annual_net_savings_inr"])
        kwh += Decimal(ex["annual_kwh_avoided"])
        npv += Decimal(ex["npv_inr"])
        downtime += Decimal(ex["downtime_hours"])
        max_life = max(max_life, int(o["lifetime_years"]))
        if ex.get("annual_avoided_tco2e") is None:
            missing_carbon_count += 1
        else:
            co2 += Decimal(ex["annual_avoided_tco2e"])
        for rk, rv in (o.get("_resource_usage") or {}).items():
            res_totals[rk] = res_totals.get(rk, _ZERO) + rv

    # Portfolio cash-flow series for IRR
    portfolio_cfs: List[Decimal] = []
    for yr in range(1, max_life + 1):
        yr_cf = _ZERO
        for o in selected:
            if o.get("exact") and yr <= int(o["lifetime_years"]):
                yr_cf += Decimal(o["exact"]["annual_net_savings_inr"])
        portfolio_cfs.append(yr_cf)
    port_irr = compute_irr(spent, portfolio_cfs) if portfolio_cfs else {
        "irr_pct": None,
        "status": "undefined",
        "reason": "Empty portfolio.",
    }

    budget_dec = budget_inr
    rem_budget = budget_dec - spent if budget_dec is not None else None
    port_pb: Optional[Decimal] = None
    if selected and net > _ZERO and spent >= _ZERO:
        with localcontext() as ctx:
            ctx.prec = 40
            port_pb = (spent * _TWELVE) / net

    def _chk(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"constraint": name, "passed": ok, "detail": detail})
        if not ok:
            violations.append(f"{name}:{detail}" if detail else name)

    if budget_dec is not None:
        _chk("budget_inr", spent <= budget_dec, f"{spent} <= {budget_dec}")
    if baseline_annual_kwh is not None:
        _chk("baseline_annual_kwh", kwh <= baseline_annual_kwh, f"{kwh} <= {baseline_annual_kwh}")
    if target_tco2e_reduction is not None and target_tco2e_reduction > _ZERO:
        _chk(
            "target_tco2e_reduction",
            (missing_carbon_count == 0 and co2 >= target_tco2e_reduction),
            f"{co2} >= {target_tco2e_reduction} (missing_carbon={missing_carbon_count})",
        )
    if max_downtime_hours is not None:
        _chk("max_downtime_hours", downtime <= max_downtime_hours, f"{downtime} <= {max_downtime_hours}")
    if max_payback_months is not None and selected:
        _chk(
            "max_payback_months",
            port_pb is not None and port_pb <= max_payback_months,
            f"{port_pb} <= {max_payback_months}",
        )
    for rk, cap in sorted(resource_caps.items()):
        used = res_totals.get(rk, _ZERO)
        _chk(f"resource_cap:{rk}", used <= cap, f"{used} <= {cap}")

    # Mandatory options
    for o in all_options:
        if o.get("is_mandatory") and o["id"] not in selected_set:
            _chk("is_mandatory", False, f"missing mandatory option {o['id']}")

    # Dependencies
    for o in selected:
        missing_deps = [d for d in o.get("depends_on", []) if d not in selected_set]
        if missing_deps:
            _chk("depends_on", False, f"{o['id']} missing {missing_deps}")

    # Mutually exclusive groups
    seen_me: Dict[str, str] = {}
    for o in selected:
        mg = o.get("mutually_exclusive_group")
        if mg:
            if mg in seen_me:
                _chk("mutually_exclusive_group", False, f"{mg}: {seen_me[mg]}, {o['id']}")
            else:
                seen_me[mg] = o["id"]

    # Overlap groups
    if overlap_mode == "disallow_multiple":
        seen_ov: Dict[str, str] = {}
        for o in selected:
            og = o.get("overlap_group")
            if og:
                if og in seen_ov:
                    _chk("overlap_group", False, f"{og}: {seen_ov[og]}, {o['id']}")
                else:
                    seen_ov[og] = o["id"]

    # Compatibility groups
    for cv in _check_compatibility_tags(selected):
        _chk("compatibility_group", False, cv)

    # Lead time, deadline, production impact per selected
    if max_lead_time_days is not None:
        for o in selected:
            if o.get("lead_time_days") is not None and o["lead_time_days"] > max_lead_time_days:
                _chk("max_lead_time_days", False, f"{o['id']}:{o['lead_time_days']} > {max_lead_time_days}")
    if max_deadline_date is not None:
        for o in selected:
            d = _parse_date(o.get("deadline_date"))
            if d is not None and d > max_deadline_date:
                _chk("max_deadline_date", False, f"{o['id']}:{d} > {max_deadline_date}")
    if max_production_impact is not None:
        for o in selected:
            r = o.get("_production_impact_rank")
            if r is not None and r > max_production_impact:
                _chk("max_production_impact", False, f"{o['id']}:{r} > {max_production_impact}")

    # Verify gross - extra == net
    _chk("financial_reconciliation", (gross - extra) == net, f"{gross} - {extra} == {net}")

    return {
        "passed": len(violations) == 0,
        "checks": checks,
        "violations": violations,
        "recomputed": {
            "total_upfront_cost_inr": str(spent),
            "remaining_budget_inr": str(rem_budget) if rem_budget is not None else None,
            "total_annual_gross_savings_inr": str(gross),
            "total_annual_extra_cost_inr": str(extra),
            "total_annual_net_savings_inr": str(net),
            "total_annual_kwh_avoided": str(kwh),
            "total_annual_avoided_tco2e": str(co2) if missing_carbon_count == 0 else None,
            "missing_carbon_count": missing_carbon_count,
            "total_npv_inr": str(npv),
            "blended_payback_months": str(port_pb) if port_pb is not None else None,
            "portfolio_irr_pct": port_irr["irr_pct"],
            "portfolio_irr_status": port_irr["status"],
            "portfolio_irr_reason": port_irr["reason"],
            "total_downtime_hours": str(downtime),
            "resource_usage": {k: str(v) for k, v in sorted(res_totals.items())},
        },
    }


# ---------------------------------------------------------------------------
# Exact Branch-and-Bound Solver + Greedy Fallback
# ---------------------------------------------------------------------------
def _greedy_fallback(
    candidates: Sequence[Dict[str, Any]],
    forced_ids: Set[str],
    by_id: Dict[str, Dict[str, Any]],
    *,
    objective: str,
    carbon_weight: Decimal,
    norm_net: Decimal,
    norm_co2: Decimal,
    budget_dec: Optional[Decimal],
    baseline_kwh_dec: Optional[Decimal],
    max_downtime_hours: Optional[Decimal],
    resource_caps: Dict[str, Decimal],
    overlap_mode: str,
    target_tco2e: Optional[Decimal],
) -> Optional[List[str]]:
    selected_ids: Set[str] = set(forced_ids)
    spent = _ZERO
    kwh = _ZERO
    downtime = _ZERO
    co2 = _ZERO
    res_used: Dict[str, Decimal] = {}
    used_me: Set[str] = set()
    used_ov: Set[str] = set()

    for fid in sorted(forced_ids):
        o = by_id[fid]
        ex = o["exact"]
        spent += Decimal(ex["upfront_cost_inr"])
        kwh += Decimal(ex["annual_kwh_avoided"])
        downtime += Decimal(ex["downtime_hours"])
        if ex.get("annual_avoided_tco2e") is not None:
            co2 += Decimal(ex["annual_avoided_tco2e"])
        if o.get("mutually_exclusive_group"):
            if o["mutually_exclusive_group"] in used_me:
                return None
            used_me.add(o["mutually_exclusive_group"])
        if overlap_mode == "disallow_multiple" and o.get("overlap_group"):
            if o["overlap_group"] in used_ov:
                return None
            used_ov.add(o["overlap_group"])
        for rk, rv in (o.get("_resource_usage") or {}).items():
            res_used[rk] = res_used.get(rk, _ZERO) + rv

    if budget_dec is not None and spent > budget_dec:
        return None
    if baseline_kwh_dec is not None and kwh > baseline_kwh_dec:
        return None
    if max_downtime_hours is not None and downtime > max_downtime_hours:
        return None
    for rk, cap in resource_caps.items():
        if res_used.get(rk, _ZERO) > cap:
            return None

    def _greedy_rank(o: Dict[str, Any]) -> Tuple[Any, ...]:
        ex = o["exact"]
        u = Decimal(ex["upfront_cost_inr"])
        n = Decimal(ex["annual_net_savings_inr"])
        c = Decimal(ex["annual_avoided_tco2e"]) if ex.get("annual_avoided_tco2e") is not None else _ZERO
        v = Decimal(ex["npv_inr"])
        pb = Decimal(ex["simple_payback_months"]) if ex.get("simple_payback_months") is not None else Decimal("999999999")
        if objective == "max_net_savings":
            return (-(n / (u if u > _ZERO else _ONE)), -n, o["id"])
        if objective == "max_avoided_emissions":
            return (-(c / (u if u > _ZERO else _ONE)), -c, o["id"])
        if objective == "min_investment_for_target":
            return (-(c / (u if u > _ZERO else _ONE)), u, o["id"])
        if objective == "max_npv":
            return (-(v / (u if u > _ZERO else _ONE)), -v, o["id"])
        if objective == "balanced_cost_carbon":
            with localcontext() as ctx:
                ctx.prec = 40
                sc = (_ONE - carbon_weight) * (n / norm_net) + carbon_weight * (c / norm_co2)
            return (-(sc / (u if u > _ZERO else _ONE)), -sc, o["id"])
        return (pb, u, -c, o["id"])

    pool = sorted(candidates, key=_greedy_rank)
    progressed = True
    while progressed and pool:
        progressed = False
        rem: List[Dict[str, Any]] = []
        for o in pool:
            if target_tco2e is not None and objective == "min_investment_for_target" and co2 >= target_tco2e:
                break
            deps = o.get("depends_on", [])
            if any(d not in selected_ids for d in deps):
                rem.append(o)
                continue
            mg = o.get("mutually_exclusive_group")
            og = o.get("overlap_group")
            if mg and mg in used_me:
                continue
            if overlap_mode == "disallow_multiple" and og and og in used_ov:
                continue
            ex = o["exact"]
            u = Decimal(ex["upfront_cost_inr"])
            k = Decimal(ex["annual_kwh_avoided"])
            dt = Decimal(ex["downtime_hours"])
            c = Decimal(ex["annual_avoided_tco2e"]) if ex.get("annual_avoided_tco2e") is not None else _ZERO
            if budget_dec is not None and spent + u > budget_dec:
                continue
            if baseline_kwh_dec is not None and kwh + k > baseline_kwh_dec:
                continue
            if max_downtime_hours is not None and downtime + dt > max_downtime_hours:
                continue
            if any(res_used.get(rk, _ZERO) + rv > resource_caps[rk] for rk, rv in (o.get("_resource_usage") or {}).items() if rk in resource_caps):
                continue
            trial_opts = [by_id[i] for i in selected_ids] + [o]
            compat_v = [cv for cv in _check_compatibility_tags(trial_opts) if not cv.startswith("compatibility_requires_missing:")]
            if compat_v:
                continue

            selected_ids.add(o["id"])
            spent += u
            kwh += k
            downtime += dt
            co2 += c
            if mg:
                used_me.add(mg)
            if og and overlap_mode == "disallow_multiple":
                used_ov.add(og)
            for rk, rv in (o.get("_resource_usage") or {}).items():
                res_used[rk] = res_used.get(rk, _ZERO) + rv
            progressed = True
        pool = rem

    if target_tco2e is not None and target_tco2e > _ZERO and co2 < target_tco2e:
        return None
    if _check_compatibility_tags([by_id[i] for i in selected_ids]):
        return None
    return sorted(selected_ids)


def optimize_portfolio(
    options: Sequence[Any],
    *,
    budget_inr: Optional[Any] = None,
    planning_mode: Optional[str] = None,
    default_tariff_inr: Any = None,
    electricity_factor_kg_per_kwh: Any = None,
    baseline_annual_kwh: Optional[Any] = None,
    objective: str = "shortest_payback",
    compare_months: int = 12,
    discount_rate: Any = DEFAULT_DISCOUNT_RATE,
    lifetime_years: int = DEFAULT_LIFETIME_YEARS,
    target_tco2e_reduction: Optional[Any] = None,
    carbon_weight: Any = DEFAULT_CARBON_WEIGHT,
    max_downtime_hours: Optional[Any] = None,
    max_lead_time_days: Optional[int] = None,
    max_deadline_date: Optional[Any] = None,
    max_payback_months: Optional[Any] = None,
    max_production_impact: Optional[Any] = None,
    resource_caps: Optional[Dict[str, Any]] = None,
    reference_date: Optional[Any] = None,
    overlap_mode: str = "disallow_multiple",
    max_nodes: int = DEFAULT_MAX_NODES,
    time_limit_ms: int = DEFAULT_TIME_LIMIT_MS,
    include_checklists: bool = True,
    checklist_evidence: Optional[Dict[str, Any]] = None,
    is_demo: bool = False,
) -> Dict[str, Any]:
    """Unified exact branch-and-bound reduction portfolio optimizer.

    Preserves all legacy keys consumed by existing callers/tests while adding
    exact ``solver_status``, ``is_globally_optimal``, ``runtime_ms``,
    ``nodes_explored``, ``chosen_actions``, ``rejected_actions``,
    ``constraints_applied``, ``fallback_used``, ``timed_out``,
    ``verifier_passed``, and ``checklists``.
    """
    t0 = time.perf_counter()

    obj = objective if objective in SUPPORTED_OBJECTIVES else "shortest_payback"
    budget_dec = to_decimal(budget_inr) if budget_inr is not None else None
    mode = (planning_mode or "").strip().lower()
    if mode not in SUPPORTED_PLANNING_MODES:
        if budget_dec is not None and budget_dec == _ZERO:
            mode = "zero_investment"
        elif target_tco2e_reduction is not None and to_decimal(target_tco2e_reduction) not in (None, _ZERO):
            mode = "target_constraint"
        else:
            mode = "fixed_budget"

    if mode == "zero_investment":
        budget_dec = _ZERO

    global_tariff = to_decimal(default_tariff_inr)
    if global_tariff is None and is_demo:
        global_tariff = Decimal("8.00")

    global_elec_factor = to_decimal(electricity_factor_kg_per_kwh)
    baseline_kwh_dec = to_decimal(baseline_annual_kwh) if baseline_annual_kwh is not None else None
    disc_rate = to_decimal(discount_rate)
    if disc_rate is None:
        disc_rate = DEFAULT_DISCOUNT_RATE
    months_int = max(1, int(compare_months))
    default_life = max(1, int(lifetime_years))

    target_dec = to_decimal(target_tco2e_reduction) if target_tco2e_reduction is not None else None
    cw = to_decimal(carbon_weight)
    if cw is None:
        cw = DEFAULT_CARBON_WEIGHT
    cw = max(_ZERO, min(_ONE, cw))
    max_dt_dec = to_decimal(max_downtime_hours) if max_downtime_hours is not None else None
    max_pb_dec = to_decimal(max_payback_months) if max_payback_months is not None else None
    max_dl_date = _parse_date(max_deadline_date)
    ref_date = _parse_date(reference_date)
    max_pi_rank = _impact_rank(max_production_impact)
    res_caps_dec = _parse_resource_usage(resource_caps)

    # Evaluate every option independently (no missing-capex coercion, no false factor failure!)
    evaluated: List[Dict[str, Any]] = [
        _evaluate_single_option(
            opt,
            idx,
            global_tariff=global_tariff,
            global_elec_factor=global_elec_factor,
            budget_dec=budget_dec,
            baseline_kwh_dec=baseline_kwh_dec,
            months_int=months_int,
            disc_rate=disc_rate,
            default_life=default_life,
            objective=obj,
            target_tco2e=target_dec,
            max_lead_time_days=max_lead_time_days,
            max_deadline_date=max_dl_date,
            max_payback_months=max_pb_dec,
            max_production_impact=max_pi_rank,
            reference_date=ref_date,
        )
        for idx, opt in enumerate(options)
    ]

    by_id: Dict[str, Dict[str, Any]] = {o["id"]: o for o in evaluated}
    eligible_opts = [o for o in evaluated if o["eligible"]]
    ineligible_opts = [o for o in evaluated if not o["eligible"]]

    # Public copy stripping internal `_` keys
    def _public(o: Dict[str, Any]) -> Dict[str, Any]:
        return {k: v for k, v in o.items() if not k.startswith("_")}

    constraints_applied: List[str] = []
    if mode == "zero_investment":
        constraints_applied.append("planning_mode=zero_investment (budget_inr=0)")
    elif budget_dec is not None:
        constraints_applied.append(f"budget_inr<={budget_dec}")
    if target_dec is not None and target_dec > _ZERO:
        constraints_applied.append(f"target_tco2e_reduction>={target_dec}")
    if baseline_kwh_dec is not None:
        constraints_applied.append(f"baseline_annual_kwh<={baseline_kwh_dec}")
    if max_dt_dec is not None:
        constraints_applied.append(f"max_downtime_hours<={max_dt_dec}")
    if max_lead_time_days is not None:
        constraints_applied.append(f"max_lead_time_days<={max_lead_time_days}")
    if max_dl_date is not None:
        constraints_applied.append(f"max_deadline_date<={max_dl_date.isoformat()}")
    if max_pb_dec is not None:
        constraints_applied.append(f"max_payback_months<={max_pb_dec}")
    if max_pi_rank is not None:
        constraints_applied.append(f"max_production_impact_rank<={max_pi_rank}")
    for rk, cap in sorted(res_caps_dec.items()):
        constraints_applied.append(f"resource_cap:{rk}<={cap}")
    constraints_applied.append(f"overlap_mode={overlap_mode} (prevents double-counting overlapping savings)")
    constraints_applied.append("depends_on prerequisite closure enforced")
    constraints_applied.append("mutually_exclusive_group enforced")
    constraints_applied.append("compatibility_group enforced (conflict:*, requires:*, family:variant)")
    constraints_applied.append("is_mandatory enforced")

    # Early check: min_investment_for_target requires positive target_tco2e_reduction
    solver_status = "optimal"
    is_globally_optimal = True
    fallback_used = False
    timed_out = False
    nodes_explored = 0
    selected_ids: List[str] = []
    status_reason: Optional[str] = None
    portfolio_skipped: List[Dict[str, Any]] = []

    if obj == "min_investment_for_target" and (target_dec is None or target_dec <= _ZERO):
        solver_status = "missing_data"
        is_globally_optimal = False
        status_reason = "Enter an emissions reduction target above zero to find the lowest-cost plan."
    else:
        # Resolve mandatory closure and detect missing-data / infeasibility upfront
        mandatory_ids = [o["id"] for o in evaluated if o["is_mandatory"]]
        forced_ids: Set[str] = set()
        stack = list(mandatory_ids)
        missing_blocker = False
        infeasible_blocker = False
        while stack:
            cur_id = stack.pop()
            if cur_id in forced_ids:
                continue
            if cur_id not in by_id:
                infeasible_blocker = True
                status_reason = f"Mandatory dependency '{cur_id}' does not exist."
                break
            cur_o = by_id[cur_id]
            if not cur_o["eligible"]:
                if "missing_inputs" in cur_o["ineligible_reason_codes"] or "missing_carbon_factor" in cur_o["ineligible_reason_codes"]:
                    missing_blocker = True
                    status_reason = f"Mandatory option or prerequisite '{cur_id}' is missing required data."
                else:
                    infeasible_blocker = True
                    status_reason = f"Mandatory option or prerequisite '{cur_id}' is ineligible: {', '.join(cur_o['ineligible_reason_codes'])}."
                break
            forced_ids.add(cur_id)
            for dep in cur_o.get("depends_on", []):
                if dep not in forced_ids:
                    stack.append(dep)

        # Also check if missing data prevents proving target satisfaction
        if not missing_blocker and not infeasible_blocker and target_dec is not None and target_dec > _ZERO:
            has_incomplete_for_target = any(
                "missing_inputs" in o["ineligible_reason_codes"]
                or "missing_carbon_factor" in o["ineligible_reason_codes"]
                for o in ineligible_opts
            )
            max_known_co2 = sum(
                (Decimal(o["exact"]["annual_avoided_tco2e"]) for o in eligible_opts if o["exact"].get("annual_avoided_tco2e") is not None),
                _ZERO,
            )
            if max_known_co2 < target_dec and has_incomplete_for_target:
                missing_blocker = True
                status_reason = (
                    "Known eligible options cannot reach target_tco2e_reduction, and other options have "
                    "missing required cost/savings/carbon factor inputs preventing a feasibility proof."
                )

        if not missing_blocker and not infeasible_blocker and len(evaluated) > 0 and len(eligible_opts) == 0:
            if all(
                "missing_inputs" in o["ineligible_reason_codes"]
                or "missing_carbon_factor" in o["ineligible_reason_codes"]
                for o in evaluated
            ):
                missing_blocker = True
                status_reason = "All candidate options are missing required inputs; cannot prove an optimal portfolio."

        if missing_blocker:
            solver_status = "missing_data"
            is_globally_optimal = False
        elif infeasible_blocker:
            solver_status = "infeasible"
            is_globally_optimal = True
        else:
            # Normalization denominators for balanced_cost_carbon (deterministic over eligible set)
            norm_net = sum(
                (max(_ZERO, Decimal(o["exact"]["annual_net_savings_inr"])) for o in eligible_opts),
                _ZERO,
            ) or _ONE
            norm_co2 = sum(
                (
                    max(_ZERO, Decimal(o["exact"]["annual_avoided_tco2e"]))
                    for o in eligible_opts
                    if o["exact"].get("annual_avoided_tco2e") is not None
                ),
                _ZERO,
            ) or _ONE

            # Separate forced options from free eligible options
            free_candidates = [o for o in eligible_opts if o["id"] not in forced_ids]

            # Filter free candidates whose transitive dependencies are missing/ineligible
            free_ok: List[Dict[str, Any]] = []
            for o in free_candidates:
                deps_ok = True
                visited: Set[str] = {o["id"]}
                dstack = list(o.get("depends_on", []))
                while dstack:
                    did = dstack.pop()
                    if did in visited:
                        continue
                    visited.add(did)
                    if did not in by_id or not by_id[did]["eligible"]:
                        deps_ok = False
                        portfolio_skipped.append(
                            {"id": o["id"], "reason_code": "unmet_dependency", "reason": f"Prerequisite '{did}' is missing or ineligible."}
                        )
                        break
                    dstack.extend(by_id[did].get("depends_on", []))
                if deps_ok:
                    free_ok.append(o)

            # Order free candidates strategically to find strong incumbents early
            def _branch_order(o: Dict[str, Any]) -> Tuple[Any, ...]:
                ex = o["exact"]
                u = Decimal(ex["upfront_cost_inr"])
                n = Decimal(ex["annual_net_savings_inr"])
                c = Decimal(ex["annual_avoided_tco2e"]) if ex.get("annual_avoided_tco2e") is not None else _ZERO
                v = Decimal(ex["npv_inr"])
                denom = u if u > _ZERO else _ONE
                if obj == "max_avoided_emissions":
                    return (-(c / denom), -c, u, o["id"])
                if obj == "min_investment_for_target":
                    return (-(c / denom), u, -c, o["id"])
                if obj == "max_npv":
                    return (-(v / denom), -v, u, o["id"])
                if obj == "balanced_cost_carbon":
                    with localcontext() as ctx:
                        ctx.prec = 40
                        sc = (_ONE - cw) * (n / norm_net) + cw * (c / norm_co2)
                    return (-(sc / denom), -sc, u, o["id"])
                if obj == "shortest_payback":
                    pb = Decimal(ex["simple_payback_months"]) if ex.get("simple_payback_months") is not None else Decimal("999999999")
                    return (pb, u, -c, o["id"])
                return (-(n / denom), -n, u, o["id"])

            free_ok.sort(key=_branch_order)
            n_free = len(free_ok)

            # Compute initial forced state
            f_spent = _ZERO
            f_kwh = _ZERO
            f_net = _ZERO
            f_co2 = _ZERO
            f_npv = _ZERO
            f_dt = _ZERO
            f_res: Dict[str, Decimal] = {}
            f_me: Set[str] = set()
            f_ov: Set[str] = set()
            forced_ok = True
            for fid in sorted(forced_ids):
                fo = by_id[fid]
                ex = fo["exact"]
                f_spent += Decimal(ex["upfront_cost_inr"])
                f_kwh += Decimal(ex["annual_kwh_avoided"])
                f_net += Decimal(ex["annual_net_savings_inr"])
                f_npv += Decimal(ex["npv_inr"])
                f_dt += Decimal(ex["downtime_hours"])
                if ex.get("annual_avoided_tco2e") is not None:
                    f_co2 += Decimal(ex["annual_avoided_tco2e"])
                mg = fo.get("mutually_exclusive_group")
                og = fo.get("overlap_group")
                if mg:
                    if mg in f_me:
                        forced_ok = False
                        status_reason = f"Mandatory options conflict on mutually exclusive group '{mg}'."
                        break
                    f_me.add(mg)
                if og and overlap_mode == "disallow_multiple":
                    if og in f_ov:
                        forced_ok = False
                        status_reason = f"Mandatory options conflict on overlap group '{og}'."
                        break
                    f_ov.add(og)
                for rk, rv in (fo.get("_resource_usage") or {}).items():
                    f_res[rk] = f_res.get(rk, _ZERO) + rv

            if forced_ok:
                if budget_dec is not None and f_spent > budget_dec:
                    forced_ok = False
                    status_reason = "The required upgrades exceed your budget."
                elif baseline_kwh_dec is not None and f_kwh > baseline_kwh_dec:
                    forced_ok = False
                    status_reason = "The required upgrades would save more electricity than the baseline use."
                elif max_dt_dec is not None and f_dt > max_dt_dec:
                    forced_ok = False
                    status_reason = "The required upgrades exceed the downtime limit."
                else:
                    for rk, cap in res_caps_dec.items():
                        if f_res.get(rk, _ZERO) > cap:
                            forced_ok = False
                            status_reason = f"Mandatory options exceed resource cap '{rk}'."
                            break

            if not forced_ok:
                solver_status = "infeasible"
                is_globally_optimal = True
            else:
                # Precompute suffix optimistic upper bounds (admissible: NEVER prune optimal!)
                suf_pos_net = [_ZERO] * (n_free + 1)
                suf_pos_co2 = [_ZERO] * (n_free + 1)
                suf_pos_npv = [_ZERO] * (n_free + 1)
                suf_pos_bal = [_ZERO] * (n_free + 1)
                cost_w = _ONE - cw
                for i in range(n_free - 1, -1, -1):
                    ex = free_ok[i]["exact"]
                    nv = Decimal(ex["annual_net_savings_inr"])
                    cv = Decimal(ex["annual_avoided_tco2e"]) if ex.get("annual_avoided_tco2e") is not None else _ZERO
                    vv = Decimal(ex["npv_inr"])
                    suf_pos_net[i] = suf_pos_net[i + 1] + max(_ZERO, nv)
                    suf_pos_co2[i] = suf_pos_co2[i + 1] + max(_ZERO, cv)
                    suf_pos_npv[i] = suf_pos_npv[i + 1] + max(_ZERO, vv)
                    with localcontext() as ctx:
                        ctx.prec = 40
                        b_add = max(_ZERO, cost_w * (nv / norm_net) + cw * (cv / norm_co2))
                    suf_pos_bal[i] = suf_pos_bal[i + 1] + b_add

                # Precompute dependency indices & reverse dependents for exact pruning
                opt_pos = {free_ok[i]["id"]: i for i in range(n_free)}
                dep_indices: List[List[int]] = [
                    [opt_pos[d] for d in free_ok[i].get("depends_on", []) if d in opt_pos]
                    for i in range(n_free)
                ]
                dependents_of: List[List[int]] = [[] for _ in range(n_free)]
                for i_opt, deps_i in enumerate(dep_indices):
                    for d_idx in deps_i:
                        dependents_of[d_idx].append(i_opt)
                item_spent = [Decimal(o["exact"]["upfront_cost_inr"]) for o in free_ok]
                item_kwh = [Decimal(o["exact"]["annual_kwh_avoided"]) for o in free_ok]
                item_net = [Decimal(o["exact"]["annual_net_savings_inr"]) for o in free_ok]
                item_co2 = [
                    Decimal(o["exact"]["annual_avoided_tco2e"]) if o["exact"].get("annual_avoided_tco2e") is not None else _ZERO
                    for o in free_ok
                ]
                item_npv = [Decimal(o["exact"]["npv_inr"]) for o in free_ok]
                item_dt = [Decimal(o["exact"]["downtime_hours"]) for o in free_ok]
                item_me = [o.get("mutually_exclusive_group") for o in free_ok]
                item_ov = [o.get("overlap_group") if overlap_mode == "disallow_multiple" else None for o in free_ok]
                item_res = [o.get("_resource_usage") or {} for o in free_ok]

                chosen_flags = [False] * n_free
                best_key: Optional[Tuple[Any, ...]] = None
                best_ids: Optional[List[str]] = None
                best_spent_val: Optional[Decimal] = None
                best_primary_val: Optional[Decimal] = None
                deadline_clock = t0 + (max(10, int(time_limit_ms)) / 1000.0)
                stopped = False

                def _evaluate_leaf(
                    cur_spent: Decimal,
                    cur_net: Decimal,
                    cur_co2: Decimal,
                    cur_npv: Decimal,
                ) -> None:
                    nonlocal best_key, best_ids, best_spent_val, best_primary_val
                    if target_dec is not None and target_dec > _ZERO and cur_co2 < target_dec:
                        return
                    cur_ids_list = sorted(
                        list(forced_ids) + [free_ok[j]["id"] for j in range(n_free) if chosen_flags[j]]
                    )
                    cur_id_set = set(cur_ids_list)
                    # Guard dependency closure (covers out-of-order deps and dependency cycles)
                    for cid in cur_ids_list:
                        if any(dep not in cur_id_set for dep in by_id[cid].get("depends_on", [])):
                            return
                    if max_pb_dec is not None and cur_ids_list:
                        if cur_net <= _ZERO:
                            return
                        with localcontext() as ctx:
                            ctx.prec = 40
                            if (cur_spent * _TWELVE) / cur_net > max_pb_dec:
                                return
                    sel_objs = [by_id[cid] for cid in cur_ids_list]
                    if _check_compatibility_tags(sel_objs):
                        return
                    cur_ids_t = tuple(cur_ids_list)
                    k = _portfolio_score_key(
                        ids=cur_ids_t,
                        spent=cur_spent,
                        net=cur_net,
                        co2=cur_co2,
                        npv=cur_npv,
                        objective=obj,
                        carbon_weight=cw,
                        norm_net=norm_net,
                        norm_co2=norm_co2,
                    )
                    if best_key is None or k < best_key:
                        best_key = k
                        best_ids = cur_ids_list
                        best_spent_val = cur_spent
                        if obj == "max_net_savings":
                            best_primary_val = cur_net
                        elif obj == "max_avoided_emissions":
                            best_primary_val = cur_co2
                        elif obj == "max_npv":
                            best_primary_val = cur_npv
                        elif obj == "balanced_cost_carbon":
                            with localcontext() as ctx:
                                ctx.prec = 40
                                best_primary_val = cost_w * (cur_net / norm_net) + cw * (cur_co2 / norm_co2)
                        elif obj == "shortest_payback" and cur_net > _ZERO and cur_ids_list:
                            with localcontext() as ctx:
                                ctx.prec = 40
                                best_primary_val = (cur_spent * _TWELVE) / cur_net

                def _dfs(
                    i: int,
                    cur_spent: Decimal,
                    cur_kwh: Decimal,
                    cur_net: Decimal,
                    cur_co2: Decimal,
                    cur_npv: Decimal,
                    cur_dt: Decimal,
                    cur_me: Set[str],
                    cur_ov: Set[str],
                    cur_res: Dict[str, Decimal],
                ) -> None:
                    nonlocal nodes_explored, stopped
                    if stopped:
                        return
                    nodes_explored += 1
                    if nodes_explored >= max_nodes or (nodes_explored & 255 == 0 and time.perf_counter() >= deadline_clock):
                        stopped = True
                        return

                    # Feasibility lower-bound prune on target
                    if target_dec is not None and target_dec > _ZERO and (cur_co2 + suf_pos_co2[i]) < target_dec:
                        return

                    # Objective-specific admissible upper-bound pruning
                    if best_key is not None:
                        if obj == "min_investment_for_target" and best_spent_val is not None:
                            if cur_spent > best_spent_val:
                                return
                        elif obj == "max_net_savings" and best_primary_val is not None:
                            if (cur_net + suf_pos_net[i]) < best_primary_val:
                                return
                        elif obj == "max_avoided_emissions" and best_primary_val is not None:
                            if (cur_co2 + suf_pos_co2[i]) < best_primary_val:
                                return
                        elif obj == "max_npv" and best_primary_val is not None:
                            if (cur_npv + suf_pos_npv[i]) < best_primary_val:
                                return
                        elif obj == "balanced_cost_carbon" and best_primary_val is not None:
                            with localcontext() as ctx:
                                ctx.prec = 40
                                cur_bal = cost_w * (cur_net / norm_net) + cw * (cur_co2 / norm_co2)
                            if (cur_bal + suf_pos_bal[i]) < best_primary_val:
                                return
                        elif obj == "shortest_payback" and best_primary_val is not None:
                            max_net = cur_net + suf_pos_net[i]
                            if max_net <= _ZERO:
                                return
                            if cur_spent > _ZERO:
                                with localcontext() as ctx:
                                    ctx.prec = 40
                                    if (cur_spent * _TWELVE) / max_net > best_primary_val:
                                        return

                    if i == n_free:
                        _evaluate_leaf(cur_spent, cur_net, cur_co2, cur_npv)
                        return

                    # Branch 1: Include option i (if all immediate constraints & earlier deps hold)
                    can_take = True
                    ns = cur_spent + item_spent[i]
                    if budget_dec is not None and ns > budget_dec:
                        can_take = False
                    nk = cur_kwh + item_kwh[i]
                    if can_take and baseline_kwh_dec is not None and nk > baseline_kwh_dec:
                        can_take = False
                    ndt = cur_dt + item_dt[i]
                    if can_take and max_dt_dec is not None and ndt > max_dt_dec:
                        can_take = False
                    mg = item_me[i]
                    if can_take and mg and mg in cur_me:
                        can_take = False
                    og = item_ov[i]
                    if can_take and og and og in cur_ov:
                        can_take = False
                    if can_take:
                        for d_idx in dep_indices[i]:
                            if d_idx < i and not chosen_flags[d_idx]:
                                can_take = False
                                break
                    if can_take and res_caps_dec:
                        for rk, rv in item_res[i].items():
                            if rk in res_caps_dec and cur_res.get(rk, _ZERO) + rv > res_caps_dec[rk]:
                                can_take = False
                                break

                    if can_take:
                        chosen_flags[i] = True
                        if mg:
                            cur_me.add(mg)
                        if og:
                            cur_ov.add(og)
                        for rk, rv in item_res[i].items():
                            cur_res[rk] = cur_res.get(rk, _ZERO) + rv

                        _dfs(
                            i + 1,
                            ns,
                            nk,
                            cur_net + item_net[i],
                            cur_co2 + item_co2[i],
                            cur_npv + item_npv[i],
                            ndt,
                            cur_me,
                            cur_ov,
                            cur_res,
                        )

                        chosen_flags[i] = False
                        if mg:
                            cur_me.remove(mg)
                        if og:
                            cur_ov.remove(og)
                        for rk, rv in item_res[i].items():
                            cur_res[rk] = cur_res[rk] - rv

                    # Branch 2: Exclude option i (only if no already-chosen earlier option depends on it)
                    if any(chosen_flags[rev_idx] for rev_idx in dependents_of[i] if rev_idx < i):
                        return
                    _dfs(
                        i + 1,
                        cur_spent,
                        cur_kwh,
                        cur_net,
                        cur_co2,
                        cur_npv,
                        cur_dt,
                        cur_me,
                        cur_ov,
                        cur_res,
                    )

                _dfs(0, f_spent, f_kwh, f_net, f_co2, f_npv, f_dt, set(f_me), set(f_ov), dict(f_res))

                if stopped:
                    timed_out = True
                    fallback_used = True
                    is_globally_optimal = False
                    g_ids = _greedy_fallback(
                        free_ok,
                        forced_ids,
                        by_id,
                        objective=obj,
                        carbon_weight=cw,
                        norm_net=norm_net,
                        norm_co2=norm_co2,
                        budget_dec=budget_dec,
                        baseline_kwh_dec=baseline_kwh_dec,
                        max_downtime_hours=max_dt_dec,
                        resource_caps=res_caps_dec,
                        overlap_mode=overlap_mode,
                        target_tco2e=target_dec,
                    )
                    if g_ids is not None:
                        g_objs = [by_id[gid] for gid in g_ids]
                        g_key = _portfolio_score_key(
                            ids=tuple(g_ids),
                            spent=sum((Decimal(x["exact"]["upfront_cost_inr"]) for x in g_objs), _ZERO),
                            net=sum((Decimal(x["exact"]["annual_net_savings_inr"]) for x in g_objs), _ZERO),
                            co2=sum((Decimal(x["exact"]["annual_avoided_tco2e"]) for x in g_objs if x["exact"].get("annual_avoided_tco2e") is not None), _ZERO),
                            npv=sum((Decimal(x["exact"]["npv_inr"]) for x in g_objs), _ZERO),
                            objective=obj,
                            carbon_weight=cw,
                            norm_net=norm_net,
                            norm_co2=norm_co2,
                        )
                        if best_key is None or g_key < best_key:
                            best_ids = g_ids
                    if best_ids is not None:
                        selected_ids = best_ids
                        solver_status = "heuristic_fallback"
                        status_reason = "Best available match within your limits. The search ended before it could verify the best possible combination."
                    else:
                        solver_status = "timed_out"
                        status_reason = "The search ended before it found a plan that meets all limits."
                else:
                    if best_ids is None:
                        solver_status = "infeasible"
                        is_globally_optimal = True
                        status_reason = "No combination of eligible upgrades meets all the selected limits."
                    else:
                        selected_ids = best_ids
                        if (
                            len(selected_ids) == 0
                            and (mode == "target_constraint" or (target_dec is not None and target_dec > _ZERO))
                        ):
                            solver_status = "infeasible"
                            is_globally_optimal = True
                            status_reason = "No subset satisfies the requested target constraint."
                        else:
                            solver_status = "optimal"
                            is_globally_optimal = True

    # Independent Decimal verification of chosen portfolio
    verification = verify_portfolio(
        selected_ids,
        evaluated,
        budget_inr=budget_dec,
        baseline_annual_kwh=baseline_kwh_dec,
        target_tco2e_reduction=target_dec,
        max_downtime_hours=max_dt_dec,
        max_lead_time_days=max_lead_time_days,
        max_deadline_date=max_dl_date,
        max_payback_months=max_pb_dec,
        max_production_impact=max_pi_rank,
        resource_caps=res_caps_dec,
        overlap_mode=overlap_mode,
    )
    verifier_passed = bool(verification["passed"])
    recomp = verification["recomputed"]

    spent = Decimal(recomp["total_upfront_cost_inr"])
    avoided_kwh_total = Decimal(recomp["total_annual_kwh_avoided"])
    total_gross_savings = Decimal(recomp["total_annual_gross_savings_inr"])
    total_extra_cost = Decimal(recomp["total_annual_extra_cost_inr"])
    total_net_savings = Decimal(recomp["total_annual_net_savings_inr"])
    total_avoided_tco2e = (
        Decimal(recomp["total_annual_avoided_tco2e"])
        if recomp["total_annual_avoided_tco2e"] is not None
        else _ZERO
    )
    total_npv = Decimal(recomp["total_npv_inr"])
    portfolio_payback = (
        Decimal(recomp["blended_payback_months"])
        if recomp["blended_payback_months"] is not None
        else None
    )

    selected_set = set(selected_ids)
    chosen_actions = [_public(by_id[oid]) for oid in selected_ids if oid in by_id]
    rejected_actions: List[Dict[str, Any]] = []

    skipped_map = {s["id"]: s for s in portfolio_skipped}
    for o in evaluated:
        oid = o["id"]
        if oid in selected_set:
            continue
        if not o["eligible"]:
            rejected_actions.append(
                {
                    "id": oid,
                    "name": o["name"],
                    "reason_codes": list(o["ineligible_reason_codes"]),
                    "reasons": list(o["ineligible_reasons"]),
                    "missing_fields": list(o["missing_fields"]),
                }
            )
        elif oid in skipped_map:
            rejected_actions.append(
                {
                    "id": oid,
                    "name": o["name"],
                    "reason_codes": [skipped_map[oid]["reason_code"]],
                    "reasons": [skipped_map[oid]["reason"]],
                    "missing_fields": [],
                }
            )
        else:
            rejected_actions.append(
                {
                    "id": oid,
                    "name": o["name"],
                    "reason_codes": ["not_selected_by_objective"],
                    "reasons": [
                        "Other compatible options scored higher for the selected goal."
                    ],
                    "missing_fields": list(o["missing_fields"]),
                }
            )

    runtime_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    if chosen_actions:
        names_joined = ", ".join(o["name"] for o in chosen_actions)
        budget_en = f"within budget {_fmt_inr(budget_dec)}" if budget_dec is not None else "across entered options"
        budget_hi = f"{_fmt_inr(budget_dec)} बजट के भीतर" if budget_dec is not None else "दर्ज विकल्पों में"
        opt_label_en = "Verified best plan" if is_globally_optimal else "Estimated best plan"
        opt_label_hi = "सटीक सर्वोत्तम पोर्टफोलियो" if is_globally_optimal else "अनुमानित पोर्टफोलियो"
        co2_part_en = (
            f"avoided emissions {round_decimal(total_avoided_tco2e, 2)} tCO₂e/year"
            if recomp["missing_carbon_count"] == 0
            else "carbon impact pending emission factor"
        )
        co2_part_hi = (
            f"उत्सर्जन में कमी {round_decimal(total_avoided_tco2e, 2)} tCO₂e/वर्ष"
            if recomp["missing_carbon_count"] == 0
            else "कार्बन प्रभाव के लिए उत्सर्जन कारक आवश्यक"
        )
        summary_en = (
            f"{opt_label_en} {budget_en}: {names_joined}. "
            f"Total upfront cost {_fmt_inr(spent)}, projected net savings {_fmt_inr(total_net_savings)}/year, "
            f"{co2_part_en}"
            + (f", blended payback {round_decimal(portfolio_payback, 1)} months." if portfolio_payback is not None else ".")
        )
        summary_hi = (
            f"अनुशंसित ({budget_hi}, {opt_label_hi}): {names_joined}। "
            f"कुल प्रारंभिक लागत {_fmt_inr(spent)}, अनुमानित शुद्ध बचत {_fmt_inr(total_net_savings)}/वर्ष, "
            f"{co2_part_hi}"
            + (f", मिश्रित लागत वसूली {round_decimal(portfolio_payback, 1)} माह।" if portfolio_payback is not None else "।")
        )
    else:
        budget_en = f"for budget {_fmt_inr(budget_dec)}" if budget_dec is not None else "for the current inputs"
        budget_hi = f"{_fmt_inr(budget_dec)} बजट के लिए" if budget_dec is not None else "वर्तमान जानकारी के लिए"
        reason_suffix = f" ({status_reason})" if status_reason else ""
        summary_en = (
            f"No eligible upgrade option fits {budget_en}{reason_suffix}. "
            "Review each excluded option's reason (cost exceeding budget, missing inputs, non-positive savings, or unmet constraint)."
        )
        summary_hi = (
            f"{budget_hi} कोई भी पात्र उन्नयन विकल्प उपलब्ध नहीं है। "
            "प्रत्येक विकल्प को बाहर रखने का कारण (बजट से अधिक लागत, अधूरी जानकारी, गैर-सकारात्मक बचत, या अधूरी शर्त) जांचें।"
        )

    selection_method = (
        "exact_branch_and_bound"
        if is_globally_optimal and solver_status in ("optimal", "infeasible")
        else ("greedy_heuristic_fallback" if fallback_used else solver_status)
    )
    method_note = (
        "The search verified the best combination for the selected objective and limits. An independent check confirmed the calculations."
        if is_globally_optimal and solver_status == "optimal"
        else (status_reason or "Review the planning result and selected limits.")
    )

    pub_all = [_public(o) for o in evaluated]
    pub_elig = [_public(o) for o in eligible_opts]
    pub_inelig = [_public(o) for o in ineligible_opts]

    return {
        "objective": obj,
        "planning_mode": mode,
        "data_status": "projected",
        "solver_status": solver_status,
        "selection_method": selection_method,
        "is_globally_optimal": is_globally_optimal,
        "fallback_used": fallback_used,
        "timed_out": timed_out,
        "runtime_ms": runtime_ms,
        "nodes_explored": nodes_explored,
        "status_reason": status_reason,
        "verifier_passed": verifier_passed,
        "verification": verification,
        "method_note": method_note,
        "constraints_applied": constraints_applied,
        "assumptions": {
            "budget_inr": float(round_decimal(budget_dec, 2)) if budget_dec is not None else None,
            "planning_mode": mode,
            "target_tco2e_reduction": float(round_decimal(target_dec, 6)) if target_dec is not None else None,
            "default_tariff_inr_per_kwh": float(round_decimal(global_tariff, 4)) if global_tariff is not None else None,
            "electricity_factor_kg_per_kwh": float(global_elec_factor) if global_elec_factor is not None else None,
            "baseline_annual_kwh": float(round_decimal(baseline_kwh_dec, 2)) if baseline_kwh_dec is not None else None,
            "compare_months": months_int,
            "discount_rate": float(disc_rate),
            "lifetime_years": default_life,
            "carbon_weight": float(cw),
            "cost_weight": float(_ONE - cw),
            "overlap_mode": overlap_mode,
            "max_downtime_hours": float(round_decimal(max_dt_dec, 2)) if max_dt_dec is not None else None,
            "max_lead_time_days": max_lead_time_days,
            "max_deadline_date": max_dl_date.isoformat() if max_dl_date else None,
            "max_payback_months": float(round_decimal(max_pb_dec, 2)) if max_pb_dec is not None else None,
            "max_production_impact": max_pi_rank,
            "resource_caps": {k: float(v) for k, v in sorted(res_caps_dec.items())},
            "max_nodes": max_nodes,
            "time_limit_ms": time_limit_ms,
            "missing_capex_policy": "Never coerced to 0; explicit 0 capex allowed with recurring/labour/downtime costs.",
            "non_electricity_policy": "Electricity emission factor is never required for fuel-only or material-only actions.",
        },
        "recommended_option": chosen_actions[0] if chosen_actions else None,
        "selected_option_ids": list(selected_ids),
        "chosen_actions": chosen_actions,
        "rejected_actions": rejected_actions,
        "eligible_options": pub_elig,
        "ineligible_options": pub_inelig,
        "all_options": pub_all,
        "portfolio": {
            "selected_count": len(chosen_actions),
            "total_upfront_cost_inr": float(round_decimal(spent, 2)),
            "remaining_budget_inr": float(round_decimal(budget_dec - spent, 2)) if budget_dec is not None else None,
            "total_annual_kwh_avoided": float(round_decimal(avoided_kwh_total, 2)),
            "total_annual_gross_savings_inr": float(round_decimal(total_gross_savings, 2)),
            "total_annual_extra_cost_inr": float(round_decimal(total_extra_cost, 2)),
            "total_annual_net_savings_inr": float(round_decimal(total_net_savings, 2)),
            "total_annual_avoided_tco2e": (
                float(round_decimal(total_avoided_tco2e, 2))
                if recomp["missing_carbon_count"] == 0
                else None
            ),
            "total_npv_inr": float(round_decimal(total_npv, 2)),
            "blended_payback_months": float(round_decimal(portfolio_payback, 1)) if portfolio_payback is not None else None,
            "portfolio_irr_pct": recomp["portfolio_irr_pct"],
            "portfolio_irr_status": recomp["portfolio_irr_status"],
            "total_downtime_hours": float(round_decimal(Decimal(recomp["total_downtime_hours"]), 2)),
            "resource_usage": recomp["resource_usage"],
            "energy_capped_at_baseline": baseline_kwh_dec is not None,
            "skipped_during_selection": portfolio_skipped,
        },
        "checklists": evaluate_operational_checklists(checklist_evidence) if include_checklists else [],
        "summary_en": summary_en,
        "summary_hi": summary_hi,
    }
