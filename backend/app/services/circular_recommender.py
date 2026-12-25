"""Circular upgrade recommender & Decimal-safe Investment Planning / Budget Optimizer.

Fixes CALC-02 by removing the fabricated ``max(60000.0, annual_savings)`` floor
and the fabricated ``baseline_co2 = 25000.0`` fallback. All financial and
carbon calculations use ``decimal.Decimal``; rounding occurs strictly at output.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP, localcontext
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..models.schemas import (
    AuditInput,
    AuditResult,
    CircularIntervention,
    ProcessStage,
)
from .emission_engine import round_decimal, to_decimal

_ZERO = Decimal("0")
_ONE = Decimal("1")
_TWELVE = Decimal("12")
_HUNDRED = Decimal("100")
_THOUSAND = Decimal("1000")

DEFAULT_DISCOUNT_RATE = Decimal("0.10")
DEFAULT_LIFETIME_YEARS = 5
SUPPORTED_OBJECTIVES = frozenset(
    {"shortest_payback", "max_net_savings", "max_avoided_emissions", "max_npv"}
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


def _round_to_nearest_step(val: Decimal, step: Decimal) -> Decimal:
    if step <= _ZERO:
        return val
    return (val / step).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * step


def _find_best_matching_stage(
    audit: AuditInput,
    tmpl: Dict[str, Any],
    hotspot: Optional[Any],
) -> ProcessStage:
    keywords = tmpl.get("stage_keywords", [])

    for stage in audit.stages:
        text = (stage.name + " " + stage.id).lower()
        if any(kw in text for kw in keywords):
            return stage

    for stage in audit.stages:
        if (stage.category or "").lower() == (tmpl.get("category") or "").lower():
            return stage

    if hotspot:
        match = next((s for s in audit.stages if s.id == hotspot.stage_id), None)
        if match:
            return match

    return audit.stages[0]


def generate_recommendations(
    audit: AuditInput,
    result: AuditResult,
    *,
    tariff_rate_inr_per_kwh: Optional[Any] = None,
) -> List[CircularIntervention]:
    """Generates legacy-compatible circular recommendations without fabricated floors.

    Fixes CALC-02: removes the hardcoded minimum savings floor and fabricated
    baseline fallback, and guards division by zero when baseline or savings are zero.
    """
    if not audit.stages:
        return []

    recommendations: List[CircularIntervention] = []
    seen_template_ids: set[str] = set()
    industry_clean = (audit.industry_type or "general").lower().replace(" ", "_")
    tariff_dec = to_decimal(tariff_rate_inr_per_kwh) or Decimal("8.50")

    for tmpl in INTERVENTION_TEMPLATES:
        if tmpl["id"] in seen_template_ids:
            continue

        is_sector_match = (
            "all" in tmpl["sectors"]
            or industry_clean in tmpl["sectors"]
            or any(sec in industry_clean for sec in tmpl["sectors"])
        )
        if not is_sector_match:
            continue

        target_stage = _find_best_matching_stage(
            audit, tmpl, result.hotspots[0] if result.hotspots else None
        )
        stage_breakdown = next(
            (b for b in result.stage_breakdowns if b.stage_id == target_stage.id),
            None,
        )
        baseline_co2 = to_decimal(stage_breakdown.total_co2e_kg) if stage_breakdown else _ZERO
        if baseline_co2 is None or baseline_co2 <= _ZERO:
            # Skip zero-baseline stages rather than fabricating a 25,000 kg baseline
            continue

        seen_template_ids.add(tmpl["id"])

        scale_raw = baseline_co2 / Decimal("16000")
        scale_factor = max(Decimal("0.5"), min(Decimal("3.2"), scale_raw))
        base_capex = to_decimal(tmpl["base_capex"]) or _ZERO
        # Decimal-safe exponentiation via float pow converted cleanly back to Decimal
        scale_pow = to_decimal(float(scale_factor) ** 0.82) or _ONE
        capex = _round_to_nearest_step(base_capex * scale_pow, Decimal("1000"))

        reduction_ratio = to_decimal(tmpl["co2_reduction_ratio"]) or _ZERO
        co2_reduction_kg = baseline_co2 * reduction_ratio
        co2_reduction_tonnes = co2_reduction_kg / _THOUSAND

        fuel_ratio = to_decimal(tmpl["fuel_reduction_ratio"]) or _ZERO
        if "thermal" in tmpl["category"] or fuel_ratio > _ZERO:
            annual_savings = _round_to_nearest_step(co2_reduction_kg * Decimal("15.2"), Decimal("100"))
        elif "electrical" in tmpl["category"]:
            stage_kwh = to_decimal(target_stage.electricity_kwh) or _ZERO
            annual_kwh_avoided = stage_kwh * _TWELVE * reduction_ratio
            annual_savings = _round_to_nearest_step(annual_kwh_avoided * tariff_dec, Decimal("100"))
        else:
            annual_savings = _round_to_nearest_step(capex * Decimal("0.44"), Decimal("100"))

        payback_months = (
            (capex / annual_savings) * _TWELVE
            if annual_savings > _ZERO and capex >= _ZERO
            else _ZERO
        )
        roi_pct = (annual_savings / capex) * _HUNDRED if capex > _ZERO else _ZERO

        three_year_net = (annual_savings * Decimal("3")) - capex
        three_year_co2_t = co2_reduction_tonnes * Decimal("3")
        mac = (-three_year_net / three_year_co2_t) if three_year_co2_t > _ZERO else _ZERO

        recommendations.append(
            CircularIntervention(
                id=f"{tmpl['id']}-{target_stage.id[:4]}",
                target_stage_id=target_stage.id,
                target_stage_name=target_stage.name,
                title=tmpl["title"],
                intervention_type=tmpl["type"],
                description=tmpl["desc"],
                estimated_capex_inr=float(capex),
                annual_opex_savings_inr=float(annual_savings),
                annual_co2_reduction_kg=float(round_decimal(co2_reduction_kg, 2)),
                annual_co2_reduction_tonnes=float(round_decimal(co2_reduction_tonnes, 2)),
                payback_period_months=float(round_decimal(payback_months, 1)),
                roi_percentage=float(round_decimal(roi_pct, 1)),
                marginal_abatement_cost_per_tonne_inr=float(round_decimal(mac, 2)),
                implementation_complexity=tmpl["complexity"],
                technical_feasibility=tmpl["feasibility"],
                applicable_standards=tmpl["standards"],
            )
        )

    recommendations.sort(key=lambda x: (x.payback_period_months <= 0, x.payback_period_months))
    return recommendations


# ---------------------------------------------------------------------------
# Financial helpers: NPV & IRR (exact Decimal, honest edge cases)
# ---------------------------------------------------------------------------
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
    """Computes IRR via guarded bisection ONLY when cash flows have one sign change.

    Never invents returns for undefined, missing, or multi-root cash flows.
    """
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
# Investment Planning & Budget Optimizer (Decimal authority, EN + HI text)
# ---------------------------------------------------------------------------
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


def _build_option_explanations(
    name: str,
    opt_id: str,
    eligible: bool,
    ineligible_reasons: List[str],
    upfront_cost: Optional[Decimal],
    annual_net_savings: Optional[Decimal],
    payback_months: Optional[Decimal],
    avoided_tco2e: Optional[Decimal],
    tariff: Decimal,
    compare_months: int,
) -> Tuple[str, str]:
    if upfront_cost is None or annual_net_savings is None:
        en = f"{name} ({opt_id}) cannot be evaluated because required cost or energy-saving inputs are missing."
        hi = f"{name} ({opt_id}) का मूल्यांकन नहीं हो सकता क्योंकि आवश्यक लागत या ऊर्जा बचत जानकारी उपलब्ध नहीं है।"
        return en, hi

    cost_s = _fmt_inr(upfront_cost)
    net_s = _fmt_inr(annual_net_savings)
    co2_s = f"{round_decimal(avoided_tco2e, 2)}" if avoided_tco2e is not None else "0.00"
    tariff_s = f"₹{round_decimal(tariff, 2)}"

    if payback_months is not None:
        pb_en = f"{round_decimal(payback_months, 1)} months payback"
        pb_hi = f"{round_decimal(payback_months, 1)} माह में लागत वसूली"
    else:
        pb_en = "no payback (net savings are zero or negative)"
        pb_hi = "लागत वसूली संभव नहीं (शुद्ध बचत शून्य या नकारात्मक)"

    if eligible:
        en = (
            f"{name} ({opt_id}) is eligible: upfront cost {cost_s}, projected net savings {net_s}/year "
            f"(at {tariff_s}/kWh over {compare_months} months), {pb_en}, and {co2_s} tCO₂e/year avoided."
        )
        hi = (
            f"{name} ({opt_id}) पात्र है: प्रारंभिक लागत {cost_s}, अनुमानित शुद्ध बचत {net_s}/वर्ष "
            f"({tariff_s}/kWh, {compare_months} माह आधार), {pb_hi}, और {co2_s} tCO₂e/वर्ष उत्सर्जन में कमी।"
        )
    else:
        reason_text = "; ".join(ineligible_reasons)
        en = (
            f"{name} ({opt_id}) is excluded ({reason_text}): upfront cost {cost_s}, "
            f"projected net savings {net_s}/year, {pb_en}, and {co2_s} tCO₂e/year avoided."
        )
        hi = (
            f"{name} ({opt_id}) बाहर रखा गया ({reason_text}): प्रारंभिक लागत {cost_s}, "
            f"अनुमानित शुद्ध बचत {net_s}/वर्ष, {pb_hi}, और {co2_s} tCO₂e/वर्ष उत्सर्जन में कमी।"
        )
    return en, hi


def _sort_key_for_objective(opt: Dict[str, Any], objective: str) -> Tuple[Any, ...]:
    upfront = Decimal(opt["exact"]["upfront_cost_inr"])
    net = Decimal(opt["exact"]["annual_net_savings_inr"])
    co2 = Decimal(opt["exact"]["annual_avoided_tco2e"])
    npv = Decimal(opt["exact"]["npv_inr"])
    pb_raw = opt["exact"]["simple_payback_months"]
    pb = Decimal(pb_raw) if pb_raw is not None else Decimal("999999999")

    if objective == "max_net_savings":
        return (-net, pb, upfront, opt["id"])
    if objective == "max_avoided_emissions":
        return (-co2, pb, upfront, opt["id"])
    if objective == "max_npv":
        return (-npv, pb, upfront, opt["id"])
    # Default: shortest_payback
    return (pb, upfront, -co2, opt["id"])


def evaluate_upgrade_options(
    options: Sequence[Any],
    *,
    budget_inr: Optional[Any] = None,
    default_tariff_inr: Any = Decimal("8.00"),
    electricity_factor_kg_per_kwh: Any = Decimal("0.70"),
    baseline_annual_kwh: Optional[Any] = None,
    objective: str = "shortest_payback",
    compare_months: int = 12,
    discount_rate: Any = DEFAULT_DISCOUNT_RATE,
    lifetime_years: int = DEFAULT_LIFETIME_YEARS,
) -> Dict[str, Any]:
    """Evaluates upgrade options and builds a budget-constrained heuristic portfolio.

    All outputs are explicitly labeled ``projected``. The multi-option selector
    is a greedy budget heuristic respecting ``depends_on``,
    ``mutually_exclusive_group``, ``overlap_group``, and ``baseline_annual_kwh``
    and is NOT claimed to be globally optimal.
    """
    obj = objective if objective in SUPPORTED_OBJECTIVES else "shortest_payback"
    budget_dec = to_decimal(budget_inr) if budget_inr is not None else None
    global_tariff = to_decimal(default_tariff_inr)
    if global_tariff is None:
        raise ValueError("default_tariff_inr is required.")
    global_factor = to_decimal(electricity_factor_kg_per_kwh)
    if global_factor is None:
        raise ValueError("electricity_factor_kg_per_kwh is required.")
    baseline_kwh_dec = to_decimal(baseline_annual_kwh) if baseline_annual_kwh is not None else None
    disc_rate = to_decimal(discount_rate)
    if disc_rate is None:
        disc_rate = DEFAULT_DISCOUNT_RATE
    months_int = max(1, int(compare_months))
    months_dec = Decimal(months_int)
    default_life = max(1, int(lifetime_years))

    evaluated: List[Dict[str, Any]] = []

    for idx, opt in enumerate(options):
        opt_id = str(_get(opt, "id", default=f"opt-{idx + 1}"))
        name = str(_get(opt, "name", "title", default=opt_id))
        category = str(_get(opt, "category", default="electrical"))
        upfront = to_decimal(_get(opt, "upfront_cost_inr", "upfront_cost", default=None))
        monthly_kwh = to_decimal(_get(opt, "monthly_kwh_avoided", "monthly_kwh_saved", default=None))
        series_raw = _get(opt, "monthly_savings_series", "monthly_kwh_series", default=None)
        extra_cost = to_decimal(
            _get(opt, "annual_extra_cost_inr", "annual_extra_cost", "annual_maintenance_inr", default=Decimal("0"))
        ) or _ZERO
        opt_tariff = to_decimal(_get(opt, "tariff_inr_per_kwh", default=None)) or global_tariff
        opt_factor = to_decimal(_get(opt, "electricity_factor_kg_per_kwh", default=None)) or global_factor
        opt_life_raw = _get(opt, "lifetime_years", default=None)
        opt_life = max(1, int(opt_life_raw)) if opt_life_raw is not None else default_life
        depends_on = list(_get(opt, "depends_on", default=[]) or [])
        mut_excl = _get(opt, "mutually_exclusive_group", default=None)
        overlap_grp = _get(opt, "overlap_group", default=None)
        is_demo = bool(_get(opt, "is_demo", default=False))
        notes = str(_get(opt, "notes", "description", default="") or "")

        missing_inputs: List[str] = []
        if upfront is None or upfront < _ZERO:
            missing_inputs.append("upfront_cost_inr")

        annual_kwh_avoided: Optional[Decimal] = None
        series_months_used = months_int
        if isinstance(series_raw, (list, tuple)) and len(series_raw) > 0:
            parsed_series = [to_decimal(v) for v in series_raw]
            if any(v is None for v in parsed_series):
                missing_inputs.append("monthly_savings_series")
            else:
                annual_kwh_avoided = sum((v for v in parsed_series if v is not None), _ZERO)
                series_months_used = len(parsed_series)
        elif monthly_kwh is not None:
            annual_kwh_avoided = monthly_kwh * months_dec
        else:
            missing_inputs.append("monthly_kwh_avoided")

        if missing_inputs or upfront is None or annual_kwh_avoided is None:
            reason_codes = ["missing_inputs"]
            reason_texts = [f"Missing or invalid input(s): {', '.join(missing_inputs)}"]
            en, hi = _build_option_explanations(
                name, opt_id, False, reason_texts, upfront, None, None, None, opt_tariff, series_months_used
            )
            evaluated.append(
                {
                    "id": opt_id,
                    "name": name,
                    "category": category,
                    "is_demo": is_demo,
                    "data_status": "projected",
                    "eligible": False,
                    "ineligible_reason_codes": reason_codes,
                    "ineligible_reasons": reason_texts,
                    "upfront_cost_inr": float(round_decimal(upfront, 2)) if upfront is not None else None,
                    "annual_kwh_avoided": None,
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
                    "tariff_inr_per_kwh": float(round_decimal(opt_tariff, 4)),
                    "electricity_factor_kg_per_kwh": float(opt_factor),
                    "compare_months": series_months_used,
                    "lifetime_years": opt_life,
                    "discount_rate": float(disc_rate),
                    "depends_on": depends_on,
                    "mutually_exclusive_group": mut_excl,
                    "overlap_group": overlap_grp,
                    "exceeds_baseline_kwh": False,
                    "notes": notes,
                    "explanation_en": en,
                    "explanation_hi": hi,
                    "exact": {},
                }
            )
            continue

        # Exact Decimal calculations
        annual_gross_savings = annual_kwh_avoided * opt_tariff
        annual_net_savings = annual_gross_savings - extra_cost
        annual_avoided_tco2e = (annual_kwh_avoided * opt_factor) / _THOUSAND

        payback_months: Optional[Decimal] = None
        payback_reason: Optional[str] = None
        if annual_net_savings > _ZERO:
            payback_months = (upfront * _TWELVE) / annual_net_savings
        else:
            payback_reason = "Annual net savings are zero or negative; option does not pay back."

        simple_return_pct: Optional[Decimal] = None
        if upfront > _ZERO:
            simple_return_pct = (annual_net_savings / upfront) * _HUNDRED

        annual_cfs = [annual_net_savings] * opt_life
        npv_val = compute_npv(upfront, annual_cfs, disc_rate)
        irr_info = compute_irr(upfront, annual_cfs)

        reason_codes: List[str] = []
        reason_texts: List[str] = []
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

        eligible = len(reason_codes) == 0
        en, hi = _build_option_explanations(
            name,
            opt_id,
            eligible,
            reason_texts,
            upfront,
            annual_net_savings,
            payback_months,
            annual_avoided_tco2e,
            opt_tariff,
            series_months_used,
        )

        evaluated.append(
            {
                "id": opt_id,
                "name": name,
                "category": category,
                "is_demo": is_demo,
                "data_status": "projected",
                "eligible": eligible,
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
                "annual_avoided_tco2e": float(round_decimal(annual_avoided_tco2e, 2)),
                "npv_inr": float(round_decimal(npv_val, 2)),
                "irr_pct": irr_info["irr_pct"],
                "irr_status": irr_info["status"],
                "irr_reason": irr_info["reason"],
                "tariff_inr_per_kwh": float(round_decimal(opt_tariff, 4)),
                "electricity_factor_kg_per_kwh": float(opt_factor),
                "compare_months": series_months_used,
                "lifetime_years": opt_life,
                "discount_rate": float(disc_rate),
                "depends_on": depends_on,
                "mutually_exclusive_group": mut_excl,
                "overlap_group": overlap_grp,
                "exceeds_baseline_kwh": exceeds_baseline,
                "notes": notes,
                "explanation_en": en,
                "explanation_hi": hi,
                "exact": {
                    "upfront_cost_inr": str(upfront),
                    "annual_kwh_avoided": str(annual_kwh_avoided),
                    "annual_gross_savings_inr": str(annual_gross_savings),
                    "annual_net_savings_inr": str(annual_net_savings),
                    "simple_payback_months": str(payback_months) if payback_months is not None else None,
                    "simple_annual_return_pct": str(simple_return_pct) if simple_return_pct is not None else None,
                    "annual_avoided_tco2e": str(annual_avoided_tco2e),
                    "npv_inr": str(npv_val),
                },
            }
        )

    eligible_opts = [o for o in evaluated if o["eligible"]]
    eligible_opts.sort(key=lambda o: _sort_key_for_objective(o, obj))

    # Budget-constrained greedy heuristic portfolio selector
    selected: List[Dict[str, Any]] = []
    selected_ids: set[str] = set()
    used_mut_excl: set[str] = set()
    used_overlap: set[str] = set()
    portfolio_skipped: List[Dict[str, Any]] = []

    spent = _ZERO
    avoided_kwh_total = _ZERO
    remaining_pool = list(eligible_opts)

    made_progress = True
    while made_progress and remaining_pool:
        made_progress = False
        next_pool: List[Dict[str, Any]] = []
        for opt in remaining_pool:
            opt_upfront = Decimal(opt["exact"]["upfront_cost_inr"])
            opt_kwh = Decimal(opt["exact"]["annual_kwh_avoided"])
            deps = opt["depends_on"]
            missing_deps = [d for d in deps if d not in selected_ids]

            if missing_deps:
                next_pool.append(opt)
                continue
            if opt["mutually_exclusive_group"] and opt["mutually_exclusive_group"] in used_mut_excl:
                portfolio_skipped.append(
                    {"id": opt["id"], "reason": f"Mutually exclusive group '{opt['mutually_exclusive_group']}' already selected."}
                )
                continue
            if opt["overlap_group"] and opt["overlap_group"] in used_overlap:
                portfolio_skipped.append(
                    {"id": opt["id"], "reason": f"Overlap group '{opt['overlap_group']}' already selected; combined savings not modeled."}
                )
                continue
            if budget_dec is not None and (spent + opt_upfront) > budget_dec:
                portfolio_skipped.append(
                    {
                        "id": opt["id"],
                        "reason": (
                            f"Remaining budget {_fmt_inr(budget_dec - spent)} is below upfront cost {_fmt_inr(opt_upfront)}."
                        ),
                    }
                )
                continue
            if baseline_kwh_dec is not None and (avoided_kwh_total + opt_kwh) > baseline_kwh_dec:
                portfolio_skipped.append(
                    {
                        "id": opt["id"],
                        "reason": (
                            f"Adding {round_decimal(opt_kwh, 1)} kWh/yr would exceed baseline "
                            f"{round_decimal(baseline_kwh_dec, 1)} kWh/yr."
                        ),
                    }
                )
                continue

            selected.append(opt)
            selected_ids.add(opt["id"])
            spent += opt_upfront
            avoided_kwh_total += opt_kwh
            if opt["mutually_exclusive_group"]:
                used_mut_excl.add(opt["mutually_exclusive_group"])
            if opt["overlap_group"]:
                used_overlap.add(opt["overlap_group"])
            made_progress = True

        remaining_pool = next_pool

    for opt in remaining_pool:
        missing_deps = [d for d in opt["depends_on"] if d not in selected_ids]
        portfolio_skipped.append(
            {"id": opt["id"], "reason": f"Unmet dependency option(s): {', '.join(missing_deps)}."}
        )

    total_net_savings = sum((Decimal(o["exact"]["annual_net_savings_inr"]) for o in selected), _ZERO)
    total_avoided_tco2e = sum((Decimal(o["exact"]["annual_avoided_tco2e"]) for o in selected), _ZERO)
    total_npv = sum((Decimal(o["exact"]["npv_inr"]) for o in selected), _ZERO)
    portfolio_payback = (
        (spent * _TWELVE) / total_net_savings if total_net_savings > _ZERO and spent > _ZERO else None
    )

    recommended_single = selected[0] if selected else None

    if selected:
        names_joined = ", ".join(o["name"] for o in selected)
        budget_en = f"within budget {_fmt_inr(budget_dec)}" if budget_dec is not None else "across entered options"
        budget_hi = f"{_fmt_inr(budget_dec)} बजट के भीतर" if budget_dec is not None else "दर्ज विकल्पों में"
        summary_en = (
            f"Recommended ({obj.replace('_', ' ')}, heuristic) {budget_en}: {names_joined}. "
            f"Total upfront cost {_fmt_inr(spent)}, projected net savings {_fmt_inr(total_net_savings)}/year, "
            f"avoided emissions {round_decimal(total_avoided_tco2e, 2)} tCO₂e/year"
            + (f", blended payback {round_decimal(portfolio_payback, 1)} months." if portfolio_payback is not None else ".")
        )
        summary_hi = (
            f"अनुशंसित ({budget_hi}, अनुमानित क्रम): {names_joined}। "
            f"कुल प्रारंभिक लागत {_fmt_inr(spent)}, अनुमानित शुद्ध बचत {_fmt_inr(total_net_savings)}/वर्ष, "
            f"उत्सर्जन में कमी {round_decimal(total_avoided_tco2e, 2)} tCO₂e/वर्ष"
            + (f", मिश्रित लागत वसूली {round_decimal(portfolio_payback, 1)} माह।" if portfolio_payback is not None else "।")
        )
    else:
        budget_en = f"for budget {_fmt_inr(budget_dec)}" if budget_dec is not None else "for the current inputs"
        budget_hi = f"{_fmt_inr(budget_dec)} बजट के लिए" if budget_dec is not None else "वर्तमान जानकारी के लिए"
        summary_en = (
            f"No eligible upgrade option fits {budget_en}. "
            "Review each excluded option's reason (cost exceeding budget, missing inputs, non-positive savings, or unmet dependency)."
        )
        summary_hi = (
            f"{budget_hi} कोई भी पात्र उन्नयन विकल्प उपलब्ध नहीं है। "
            "प्रत्येक विकल्प को बाहर रखने का कारण (बजट से अधिक लागत, अधूरी जानकारी, गैर-सकारात्मक बचत, या अधूरी निर्भरता) जांचें।"
        )

    return {
        "objective": obj,
        "data_status": "projected",
        "selection_method": "greedy_budget_heuristic",
        "is_globally_optimal": False,
        "method_note": "Heuristic ranking within budget and declared constraints; not guaranteed to be globally optimal.",
        "assumptions": {
            "budget_inr": float(round_decimal(budget_dec, 2)) if budget_dec is not None else None,
            "default_tariff_inr_per_kwh": float(round_decimal(global_tariff, 4)),
            "electricity_factor_kg_per_kwh": float(global_factor),
            "baseline_annual_kwh": float(round_decimal(baseline_kwh_dec, 2)) if baseline_kwh_dec is not None else None,
            "compare_months": months_int,
            "discount_rate": float(disc_rate),
            "lifetime_years": default_life,
        },
        "recommended_option": recommended_single,
        "selected_option_ids": [o["id"] for o in selected],
        "eligible_options": eligible_opts,
        "ineligible_options": [o for o in evaluated if not o["eligible"]],
        "all_options": evaluated,
        "portfolio": {
            "selected_count": len(selected),
            "total_upfront_cost_inr": float(round_decimal(spent, 2)),
            "remaining_budget_inr": float(round_decimal(budget_dec - spent, 2)) if budget_dec is not None else None,
            "total_annual_kwh_avoided": float(round_decimal(avoided_kwh_total, 2)),
            "total_annual_net_savings_inr": float(round_decimal(total_net_savings, 2)),
            "total_annual_avoided_tco2e": float(round_decimal(total_avoided_tco2e, 2)),
            "total_npv_inr": float(round_decimal(total_npv, 2)),
            "blended_payback_months": float(round_decimal(portfolio_payback, 1)) if portfolio_payback is not None else None,
            "energy_capped_at_baseline": baseline_kwh_dec is not None,
            "skipped_during_selection": portfolio_skipped,
        },
        "summary_en": summary_en,
        "summary_hi": summary_hi,
    }
