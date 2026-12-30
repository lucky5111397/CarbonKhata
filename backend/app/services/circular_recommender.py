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
from .optimizer_service import (
    DEFAULT_DISCOUNT_RATE,
    DEFAULT_LIFETIME_YEARS,
    SUPPORTED_OBJECTIVES,
    compute_irr,
    compute_npv,
    optimize_portfolio,
)

_ZERO = Decimal("0")
_ONE = Decimal("1")
_TWELVE = Decimal("12")
_HUNDRED = Decimal("100")
_THOUSAND = Decimal("1000")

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
        en = f"{name} cannot be evaluated because required cost or energy-saving inputs are missing."
        hi = f"{name} का मूल्यांकन नहीं हो सकता क्योंकि आवश्यक लागत या ऊर्जा बचत जानकारी उपलब्ध नहीं है।"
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
            f"{name} fits the current plan. It costs {cost_s} upfront and is projected to save {net_s} per year "
            f"(based on {tariff_s}/kWh and {compare_months} months of data). Estimated impact: {pb_en} and {co2_s} tCO₂e avoided per year."
        )
        hi = (
            f"{name} मौजूदा योजना में शामिल हो सकता है। शुरुआती लागत {cost_s} है और सालाना शुद्ध बचत का अनुमान {net_s} है "
            f"({tariff_s}/kWh और {compare_months} महीनों के आँकड़ों के आधार पर)। अनुमानित प्रभाव: {pb_hi} और सालाना {co2_s} tCO₂e कम उत्सर्जन।"
        )
    else:
        reason_text = "; ".join(ineligible_reasons)
        en = (
            f"{name} is outside the current plan. {reason_text} "
            f"At an upfront cost of {cost_s}, estimated net savings are {net_s} per year, with {pb_en} and {co2_s} tCO₂e avoided per year."
        )
        hi = (
            f"{name} मौजूदा योजना में शामिल नहीं है। "
            f"शुरुआती लागत {cost_s} और सालाना शुद्ध बचत का अनुमान {net_s} है। अनुमानित प्रभाव: {pb_hi} और सालाना {co2_s} tCO₂e कम उत्सर्जन।"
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
    planning_mode: Optional[str] = None,
    default_tariff_inr: Any = None,
    electricity_factor_kg_per_kwh: Any = None,
    baseline_annual_kwh: Optional[Any] = None,
    objective: str = "shortest_payback",
    compare_months: int = 12,
    discount_rate: Any = DEFAULT_DISCOUNT_RATE,
    lifetime_years: int = DEFAULT_LIFETIME_YEARS,
    target_tco2e_reduction: Optional[Any] = None,
    carbon_weight: Any = Decimal("0.5"),
    max_downtime_hours: Optional[Any] = None,
    max_lead_time_days: Optional[int] = None,
    max_deadline_date: Optional[Any] = None,
    max_payback_months: Optional[Any] = None,
    max_production_impact: Optional[Any] = None,
    resource_caps: Optional[Dict[str, Any]] = None,
    reference_date: Optional[Any] = None,
    overlap_mode: str = "disallow_multiple",
    max_nodes: int = 250_000,
    time_limit_ms: int = 1500,
    include_checklists: bool = True,
    checklist_evidence: Optional[Dict[str, Any]] = None,
    is_demo: bool = False,
) -> Dict[str, Any]:
    """Unified wrapper delegating to ``optimizer_service.optimize_portfolio``.

    Preserves legacy validation (non-demo evaluations requiring a tariff when
    electricity-saving options are evaluated without per-option tariffs) while
    returning proven exact branch-and-bound results, independent Decimal
    verification, zero-investment checklists, and all legacy response keys.
    """
    global_tariff = to_decimal(default_tariff_inr)
    if global_tariff is None and not is_demo:
        needs_global_tariff = False
        for opt in options:
            has_elec = (
                _get(opt, "monthly_kwh_avoided", "monthly_kwh_saved", default=None) is not None
                or _get(opt, "monthly_savings_series", "monthly_savings_json", "monthly_kwh_series", default=None) is not None
            )
            has_own_tariff = _get(opt, "tariff_inr_per_kwh", default=None) is not None
            if has_elec and not has_own_tariff:
                needs_global_tariff = True
                break
        if needs_global_tariff:
            raise ValueError("default_tariff_inr is required for non-demo evaluations.")

    return optimize_portfolio(
        options,
        budget_inr=budget_inr,
        planning_mode=planning_mode,
        default_tariff_inr=default_tariff_inr,
        electricity_factor_kg_per_kwh=electricity_factor_kg_per_kwh,
        baseline_annual_kwh=baseline_annual_kwh,
        objective=objective,
        compare_months=compare_months,
        discount_rate=discount_rate,
        lifetime_years=lifetime_years,
        target_tco2e_reduction=target_tco2e_reduction,
        carbon_weight=carbon_weight,
        max_downtime_hours=max_downtime_hours,
        max_lead_time_days=max_lead_time_days,
        max_deadline_date=max_deadline_date,
        max_payback_months=max_payback_months,
        max_production_impact=max_production_impact,
        resource_caps=resource_caps,
        reference_date=reference_date,
        overlap_mode=overlap_mode,
        max_nodes=max_nodes,
        time_limit_ms=time_limit_ms,
        include_checklists=include_checklists,
        checklist_evidence=checklist_evidence,
        is_demo=is_demo,
    )
