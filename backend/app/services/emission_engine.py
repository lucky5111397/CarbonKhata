"""Decimal-safe emission calculation engine.

All numerical arithmetic uses ``decimal.Decimal``; rounding occurs strictly at
display/export serialization boundaries. Legacy ``AuditInput`` / ``run_audit``
compatibility is preserved while fixing CALC-04 (water factor) and CALC-05
(recycled waste factor + circularity credit).
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..models.schemas import (
    AuditInput,
    AuditResult,
    ProcessStage,
    StageEmissionBreakdown,
)
from .factor_registry import (
    FactorEntry,
    LEGACY_GENERAL_MATERIAL_VALUE,
    MissingFactorError,
    REFERENCE_PRESET_FACTORS,
    REFERENCE_PRESET_VERSION,
    normalize_activity_key,
    resolve_factor,
    snapshot_factor_ref,
)

# ---------------------------------------------------------------------------
# Decimal helpers (round ONLY at output serialization)
# ---------------------------------------------------------------------------
_ZERO = Decimal("0")
_ONE = Decimal("1")
_HUNDRED = Decimal("100")
_THOUSAND = Decimal("1000")


def to_decimal(value: Any) -> Optional[Decimal]:
    """Converts numeric/string input to a finite Decimal; preserves None for blank."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("Boolean value is not a valid decimal quantity.")
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("Non-finite Decimal value is not allowed.")
        return value
    text = str(value).strip()
    if text == "":
        return None
    try:
        dec = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid numeric value: {value!r}.") from exc
    if not dec.is_finite():
        raise ValueError("Non-finite numeric value is not allowed.")
    return dec


def round_decimal(val: Decimal, places: int = 2) -> Decimal:
    quant = Decimal("1") if places <= 0 else Decimal("1." + ("0" * places))
    return val.quantize(quant, rounding=ROUND_HALF_UP)


def quantize_tco2e(val: Decimal, places: int = 2) -> Decimal:
    return round_decimal(val, places)


def quantize_intensity(val: Decimal, places: int = 4) -> Decimal:
    return round_decimal(val, places)


def format_decimal_str(val: Optional[Decimal], places: int = 2) -> Optional[str]:
    if val is None:
        return None
    return str(round_decimal(val, places))


# ---------------------------------------------------------------------------
# Unit conversion table (same-dimension conversions ONLY; no guessed density)
# ---------------------------------------------------------------------------
class UnitConversionError(ValueError):
    def __init__(self, from_unit: str, to_unit: Optional[str], reason: str) -> None:
        self.from_unit = from_unit
        self.to_unit = to_unit
        self.reason = reason
        super().__init__(
            f"Cannot convert unit {from_unit!r} to {to_unit!r}: {reason}"
        )


# Maps alias -> (dimension, canonical_unit, multiplier_to_canonical)
_UNIT_CONVERSION_TABLE: Dict[str, Tuple[str, str, Decimal]] = {
    # Energy -> kWh
    "wh": ("energy", "kWh", Decimal("0.001")),
    "watt_hour": ("energy", "kWh", Decimal("0.001")),
    "watt_hours": ("energy", "kWh", Decimal("0.001")),
    "kwh": ("energy", "kWh", Decimal("1")),
    "kw_h": ("energy", "kWh", Decimal("1")),
    "kilowatt_hour": ("energy", "kWh", Decimal("1")),
    "kilowatt_hours": ("energy", "kWh", Decimal("1")),
    "unit": ("energy", "kWh", Decimal("1")),
    "units": ("energy", "kWh", Decimal("1")),
    "mwh": ("energy", "kWh", Decimal("1000")),
    "megawatt_hour": ("energy", "kWh", Decimal("1000")),
    "megawatt_hours": ("energy", "kWh", Decimal("1000")),
    # Liquid volume -> L
    "ml": ("volume", "L", Decimal("0.001")),
    "millilitre": ("volume", "L", Decimal("0.001")),
    "millilitres": ("volume", "L", Decimal("0.001")),
    "milliliter": ("volume", "L", Decimal("0.001")),
    "milliliters": ("volume", "L", Decimal("0.001")),
    "l": ("volume", "L", Decimal("1")),
    "lt": ("volume", "L", Decimal("1")),
    "ltr": ("volume", "L", Decimal("1")),
    "ltrs": ("volume", "L", Decimal("1")),
    "litre": ("volume", "L", Decimal("1")),
    "litres": ("volume", "L", Decimal("1")),
    "liter": ("volume", "L", Decimal("1")),
    "liters": ("volume", "L", Decimal("1")),
    "kl": ("volume", "L", Decimal("1000")),
    "kilolitre": ("volume", "L", Decimal("1000")),
    "kilolitres": ("volume", "L", Decimal("1000")),
    "kiloliter": ("volume", "L", Decimal("1000")),
    "kiloliters": ("volume", "L", Decimal("1000")),
    # Mass -> kg
    "g": ("mass", "kg", Decimal("0.001")),
    "gm": ("mass", "kg", Decimal("0.001")),
    "gms": ("mass", "kg", Decimal("0.001")),
    "gram": ("mass", "kg", Decimal("0.001")),
    "grams": ("mass", "kg", Decimal("0.001")),
    "kg": ("mass", "kg", Decimal("1")),
    "kgs": ("mass", "kg", Decimal("1")),
    "kilogram": ("mass", "kg", Decimal("1")),
    "kilograms": ("mass", "kg", Decimal("1")),
    "q": ("mass", "kg", Decimal("100")),
    "quintal": ("mass", "kg", Decimal("100")),
    "quintals": ("mass", "kg", Decimal("100")),
    "t": ("mass", "kg", Decimal("1000")),
    "ton": ("mass", "kg", Decimal("1000")),
    "tons": ("mass", "kg", Decimal("1000")),
    "tonne": ("mass", "kg", Decimal("1000")),
    "tonnes": ("mass", "kg", Decimal("1000")),
    "mt": ("mass", "kg", Decimal("1000")),
    "metric_ton": ("mass", "kg", Decimal("1000")),
    "metric_tonne": ("mass", "kg", Decimal("1000")),
    "metric_tonnes": ("mass", "kg", Decimal("1000")),
    # Gas volume -> m3
    "m3": ("gas_volume", "m3", Decimal("1")),
    "m_3": ("gas_volume", "m3", Decimal("1")),
    "cbm": ("gas_volume", "m3", Decimal("1")),
    "cum": ("gas_volume", "m3", Decimal("1")),
    "scm": ("gas_volume", "m3", Decimal("1")),
    "nm3": ("gas_volume", "m3", Decimal("1")),
    "cubic_meter": ("gas_volume", "m3", Decimal("1")),
    "cubic_meters": ("gas_volume", "m3", Decimal("1")),
    "cubic_metre": ("gas_volume", "m3", Decimal("1")),
    "cubic_metres": ("gas_volume", "m3", Decimal("1")),
}


def _lookup_unit(unit: str) -> Tuple[str, str, Decimal]:
    raw = (unit or "").strip().lower().replace("³", "3")
    raw = raw.replace("-", "_").replace(" ", "_")
    spec = _UNIT_CONVERSION_TABLE.get(raw)
    if spec is None:
        raise UnitConversionError(unit, None, f"Unrecognized unit {unit!r}.")
    return spec


def convert_unit(
    quantity: Decimal | int | float | str,
    from_unit: str,
    to_unit: Optional[str] = None,
) -> Tuple[Decimal, str]:
    """Converts ``quantity`` from ``from_unit`` to canonical unit or ``to_unit``."""
    dec_qty = to_decimal(quantity)
    if dec_qty is None:
        raise UnitConversionError(from_unit, to_unit, "Quantity is blank.")
    src_dim, src_base, src_mul = _lookup_unit(from_unit)
    base_qty = dec_qty * src_mul
    if to_unit is None:
        return base_qty, src_base
    dst_dim, dst_base, dst_mul = _lookup_unit(to_unit)
    if src_dim != dst_dim:
        raise UnitConversionError(
            from_unit,
            to_unit,
            f"Incompatible dimensions ({src_dim} vs {dst_dim}); no density assumption applied.",
        )
    return base_qty / dst_mul, dst_base


def normalize_to_base_unit(
    quantity: Decimal | int | float | str,
    unit: str,
) -> Tuple[Decimal, str]:
    """Alias for converting a quantity to its dimension's base unit (kWh, L, kg, m3)."""
    return convert_unit(quantity, unit, to_unit=None)


# ---------------------------------------------------------------------------
# Legacy factor dicts (re-exported by audit_engine.py for backward compatibility)
# ---------------------------------------------------------------------------
FUEL_EMISSION_FACTORS: Dict[str, float] = {
    e.activity: float(e.value)
    for e in REFERENCE_PRESET_FACTORS
    if e.category == "fuel"
}

GRID_EMISSION_FACTORS: Dict[str, float] = {
    e.activity: float(e.value)
    for e in REFERENCE_PRESET_FACTORS
    if e.category == "grid"
}

MATERIAL_EMISSION_FACTORS: Dict[str, float] = {
    e.activity: float(e.value)
    for e in REFERENCE_PRESET_FACTORS
    if e.category in ("material", "water")
}
MATERIAL_EMISSION_FACTORS["general"] = float(LEGACY_GENERAL_MATERIAL_VALUE)

WASTE_EMISSION_FACTORS: Dict[str, float] = {
    e.activity: float(e.value)
    for e in REFERENCE_PRESET_FACTORS
    if e.category == "waste"
}

_RECYCLED_KEYWORDS = ("recycled", "recycling", "scrap", "reused", "recovered")


def resolve_material_factor(
    material_name: str,
    *,
    allow_legacy_general: bool = True,
) -> float:
    """Resolves a material factor using the versioned reference registry.

    Fixes CALC-04 (Softened Water, Boiler Softened Feedwater, treated_water,
    water -> ``process_water`` 0.0003) and orders ``recycled_polyester`` before
    ``polyester``. ``allow_legacy_general=False`` enforces strict missing-factor
    errors.
    """
    norm = normalize_activity_key(material_name)
    if norm == "general":
        if allow_legacy_general:
            return float(LEGACY_GENERAL_MATERIAL_VALUE)
        raise MissingFactorError(
            material_name,
            unit="kg",
            reason="Unspecified 'general' placeholder is forbidden in strict mode.",
        )

    matched = resolve_factor(
        material_name,
        category="material",
        factors=REFERENCE_PRESET_FACTORS,
        allow_substring=True,
        raise_on_missing=not allow_legacy_general,
    )
    if matched is not None:
        return float(matched.value)
    return float(LEGACY_GENERAL_MATERIAL_VALUE)


def resolve_material_factor_decimal(
    material_name: str,
    *,
    allow_legacy_general: bool = True,
) -> Tuple[Decimal, Optional[FactorEntry], bool]:
    """Returns ``(value_decimal, factor_entry_or_none, used_legacy_fallback)``."""
    norm = normalize_activity_key(material_name)
    if norm == "general" and allow_legacy_general:
        return LEGACY_GENERAL_MATERIAL_VALUE, None, True
    matched = resolve_factor(
        material_name,
        category="material",
        factors=REFERENCE_PRESET_FACTORS,
        allow_substring=True,
        raise_on_missing=not allow_legacy_general,
    )
    if matched is not None:
        return matched.value, matched, False
    return LEGACY_GENERAL_MATERIAL_VALUE, None, True


def resolve_waste_factor(
    treatment: str,
    *,
    allow_legacy_default: bool = True,
) -> float:
    """Resolves a waste treatment factor.

    Fixes CALC-05: ``recycled`` normalizes to ``recycled_offsite`` (0.09).
    """
    raw = (treatment or "").strip() or "discharged"
    matched = resolve_factor(
        raw,
        category="waste",
        factors=REFERENCE_PRESET_FACTORS,
        allow_substring=True,
        raise_on_missing=not allow_legacy_default,
    )
    if matched is not None:
        return float(matched.value)
    # Legacy fallback matches discharged (0.45) rather than previous 0.40 mismatch
    return float(WASTE_EMISSION_FACTORS["discharged"])


def resolve_waste_factor_decimal(
    treatment: str,
    *,
    allow_legacy_default: bool = True,
) -> Tuple[Decimal, Optional[FactorEntry]]:
    raw = (treatment or "").strip() or "discharged"
    matched = resolve_factor(
        raw,
        category="waste",
        factors=REFERENCE_PRESET_FACTORS,
        allow_substring=True,
        raise_on_missing=not allow_legacy_default,
    )
    if matched is not None:
        return matched.value, matched
    fallback = resolve_factor(
        "discharged",
        category="waste",
        factors=REFERENCE_PRESET_FACTORS,
        raise_on_missing=True,
    )
    assert fallback is not None
    return fallback.value, fallback


def _resolve_grid_factor_decimal(grid_region: str) -> Decimal:
    matched = resolve_factor(
        grid_region or "INDIA_WEST",
        category="grid",
        factors=REFERENCE_PRESET_FACTORS,
        raise_on_missing=False,
    )
    if matched is not None:
        return matched.value
    default_entry = resolve_factor(
        "INDIA_WEST",
        category="grid",
        factors=REFERENCE_PRESET_FACTORS,
        raise_on_missing=True,
    )
    assert default_entry is not None
    return default_entry.value


def _calculate_stage_emissions_decimal(
    stage: ProcessStage,
    grid_factor: Decimal,
) -> Tuple[Decimal, Decimal, Decimal]:
    fuel_key = normalize_activity_key(stage.fuel_type or "none") or "none"
    fuel_entry = resolve_factor(
        fuel_key,
        category="fuel",
        factors=REFERENCE_PRESET_FACTORS,
        raise_on_missing=False,
    )
    fuel_factor = fuel_entry.value if fuel_entry is not None else _ZERO

    fuel_amt = to_decimal(stage.fuel_consumption_amount) or _ZERO
    scope1 = fuel_amt * fuel_factor

    elec_kwh = to_decimal(stage.electricity_kwh) or _ZERO
    scope2 = elec_kwh * grid_factor

    scope3_materials = _ZERO
    for mat in stage.raw_materials:
        mat_amt = to_decimal(mat.amount_kg) or _ZERO
        mat_factor, _, _ = resolve_material_factor_decimal(mat.name, allow_legacy_general=True)
        scope3_materials += mat_amt * mat_factor

    scope3_waste = _ZERO
    for waste in stage.waste_streams:
        waste_amt = to_decimal(waste.amount_kg) or _ZERO
        waste_factor, _ = resolve_waste_factor_decimal(
            waste.treatment_method or "discharged",
            allow_legacy_default=True,
        )
        scope3_waste += waste_amt * waste_factor

    return scope1, scope2, scope3_materials + scope3_waste


def calculate_stage_emissions(
    stage: ProcessStage,
    grid_factor: float,
) -> Tuple[float, float, float]:
    """Legacy-compatible stage emissions breakdown computed with Decimal internally."""
    gf_dec = to_decimal(grid_factor)
    if gf_dec is None:
        gf_dec = _ZERO
    s1, s2, s3 = _calculate_stage_emissions_decimal(stage, gf_dec)
    return float(s1), float(s2), float(s3)


def _is_recycled_treatment(treatment: Optional[str]) -> bool:
    norm = normalize_activity_key(treatment or "")
    return any(tok in norm for tok in ("recycled", "recycling", "reused", "recovered"))


def compute_circularity_index(audit: AuditInput) -> float:
    """Computes circularity index (5..95), crediting recycled/recycled_offsite waste (CALC-05)."""
    total_materials = _ZERO
    total_waste = _ZERO
    recycled_waste = _ZERO
    recycled_input = _ZERO

    for stage in audit.stages:
        for mat in stage.raw_materials:
            amt = to_decimal(mat.amount_kg) or _ZERO
            total_materials += amt
            if any(k in (mat.name or "").lower() for k in _RECYCLED_KEYWORDS):
                recycled_input += amt
        for waste in stage.waste_streams:
            amt = to_decimal(waste.amount_kg) or _ZERO
            total_waste += amt
            if _is_recycled_treatment(waste.treatment_method):
                recycled_waste += amt

    if total_materials == _ZERO and total_waste == _ZERO:
        return 50.0

    mat_circ = (recycled_input / total_materials * Decimal("50")) if total_materials > _ZERO else _ZERO
    waste_circ = (recycled_waste / total_waste * Decimal("50")) if total_waste > _ZERO else _ZERO
    score = max(Decimal("5"), min(Decimal("95"), mat_circ + waste_circ))
    return float(round_decimal(score, 1))


def run_audit(audit: AuditInput) -> AuditResult:
    """Runs legacy multi-stage process audit using Decimal math throughout."""
    grid_factor = _resolve_grid_factor_decimal(audit.grid_region)

    stage_data: List[Dict[str, Any]] = []
    total_scope1 = _ZERO
    total_scope2 = _ZERO
    total_scope3 = _ZERO

    for stage in audit.stages:
        s1, s2, s3 = _calculate_stage_emissions_decimal(stage, grid_factor)
        stage_total = s1 + s2 + s3
        total_scope1 += s1
        total_scope2 += s2
        total_scope3 += s3
        stage_data.append(
            {
                "stage": stage,
                "s1": s1,
                "s2": s2,
                "s3": s3,
                "total": stage_total,
            }
        )

    grand_total_kg = total_scope1 + total_scope2 + total_scope3
    grand_total_safe = grand_total_kg if grand_total_kg > _ZERO else _ONE

    stage_data.sort(key=lambda x: x["total"], reverse=True)

    running_cumulative = _ZERO
    breakdowns: List[StageEmissionBreakdown] = []

    for item in stage_data:
        stg: ProcessStage = item["stage"]
        s_total: Decimal = item["total"]
        pct = (s_total / grand_total_safe) * _HUNDRED
        prev_cumulative = running_cumulative
        running_cumulative += pct

        is_hotspot = (prev_cumulative < Decimal("80")) or (pct >= Decimal("20")) or (len(breakdowns) == 0)

        if pct >= Decimal("35"):
            severity = "Critical Hotspot"
        elif pct >= Decimal("18"):
            severity = "High Hotspot"
        elif pct >= Decimal("8"):
            severity = "Moderate Leak"
        else:
            severity = "Low / Baseline"

        s1, s2, s3 = item["s1"], item["s2"], item["s3"]
        if s1 >= s2 and s1 >= s3 and s1 > _ZERO:
            leak_type = "thermal_combustion_inefficiency"
        elif s2 >= s1 and s2 >= s3 and s2 > _ZERO:
            leak_type = "grid_electricity_overdraw"
        elif s3 > _ZERO:
            leak_type = "embedded_material_waste_stream"
        else:
            leak_type = "nominal_operational"

        efficiency = max(Decimal("10"), min(Decimal("95"), _HUNDRED - pct * Decimal("1.5")))

        breakdowns.append(
            StageEmissionBreakdown(
                stage_id=stg.id,
                stage_name=stg.name,
                category=stg.category,
                scope1_co2e_kg=float(round_decimal(s1, 2)),
                scope2_co2e_kg=float(round_decimal(s2, 2)),
                scope3_co2e_kg=float(round_decimal(s3, 2)),
                total_co2e_kg=float(round_decimal(s_total, 2)),
                percentage_of_total=float(round_decimal(pct, 2)),
                cumulative_percentage=float(round_decimal(min(_HUNDRED, running_cumulative), 2)),
                is_pareto_hotspot=is_hotspot,
                leak_point_type=leak_type,
                leak_severity=severity,
                efficiency_score=float(round_decimal(efficiency, 1)),
            )
        )

    hotspots = [b for b in breakdowns if b.is_pareto_hotspot]
    total_output = sum((to_decimal(s.monthly_production_output_kg) or _ZERO) for s in audit.stages)
    intensity = (grand_total_kg / total_output) if total_output > _ZERO else _ZERO
    circularity = compute_circularity_index(audit)

    return AuditResult(
        facility_name=audit.facility_name,
        industry_type=audit.industry_type,
        location=audit.location,
        reporting_period=audit.reporting_period,
        grid_region=audit.grid_region,
        total_emissions_co2e_kg=float(round_decimal(grand_total_kg, 2)),
        total_emissions_co2e_tonnes=float(round_decimal(grand_total_kg / _THOUSAND, 3)),
        scope1_total_kg=float(round_decimal(total_scope1, 2)),
        scope2_total_kg=float(round_decimal(total_scope2, 2)),
        scope3_total_kg=float(round_decimal(total_scope3, 2)),
        scope1_percentage=float(round_decimal((total_scope1 / grand_total_safe) * _HUNDRED, 1)),
        scope2_percentage=float(round_decimal((total_scope2 / grand_total_safe) * _HUNDRED, 1)),
        scope3_percentage=float(round_decimal((total_scope3 / grand_total_safe) * _HUNDRED, 1)),
        total_production_output_kg=float(round_decimal(total_output, 2)),
        emission_intensity_kg_per_unit=float(round_decimal(intensity, 3)),
        circularity_index=circularity,
        stage_breakdowns=breakdowns,
        hotspots=hotspots,
    )


calculate_audit = run_audit


# ---------------------------------------------------------------------------
# Strict Decimal-safe Ledger Calculation Authority
# ---------------------------------------------------------------------------
def _get_field(obj: Any, *names: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        for n in names:
            if n in obj and obj[n] is not None:
                return obj[n]
        for n in names:
            if n in obj:
                return obj[n]
        return default
    for n in names:
        if hasattr(obj, n):
            val = getattr(obj, n)
            if val is not None:
                return val
    return default


def _infer_scope_and_category(
    record_kind: str,
    activity: str,
    explicit_scope: Optional[int],
) -> Tuple[Optional[int], Optional[str]]:
    rk = normalize_activity_key(record_kind)
    act = normalize_activity_key(activity)
    if explicit_scope in (1, 2, 3):
        cat_map = {1: "fuel", 2: "grid", 3: "material"}
        if rk in ("electricity", "grid"):
            return 2, None
        if rk in ("waste", "waste_stream"):
            return 3, "waste"
        return explicit_scope, cat_map.get(explicit_scope)
    if rk in ("electricity", "grid", "purchased_electricity") or "electricity" in act:
        return 2, None
    if rk in ("fuel_consumption", "fuel_purchase", "fuel", "combustion"):
        return 1, "fuel"
    if rk in ("waste", "waste_stream"):
        return 3, "waste"
    if rk in ("water", "process_water"):
        return 3, "water"
    return None, None


def calculate_ledger_emissions(
    records: Sequence[Any],
    factors: Optional[Sequence[Any]] = None,
    period: Optional[str] = None,
    production_qty: Optional[Any] = None,
    production_unit: Optional[str] = None,
    *,
    allow_process_stage_overlap: bool = False,
    approved_only: bool = False,
    allow_illustrative_factors: bool = True,
) -> Dict[str, Any]:
    """Calculates authoritative ledger emissions strictly in Decimal.

    Rules enforced:
    - ``tonnes = (normalised_quantity * factor_value) / Decimal("1000")``.
    - Excludes ``exact_duplicate``, ``excluded``, ``resolved_exclude``,
      ``superseded``, and ``fuel_purchase`` rows covered by ``fuel_consumption``.
    - When ``approved_only=True``, excludes ``draft`` / ``needs_review`` /
      unapproved records from totals and marks ``can_finalize=False``.
    - When ``allow_illustrative_factors=False``, rejects illustrative or
      ``reference_unverified`` factors from entering real calculations.
    - Never sums both ``process_stage`` and ledger records for the same activity.
    - Blank required reading (``None`` / ``""``), unresolved ``conflict``, unit
      conversion error, or missing factor marks ``is_partial=True`` and blocks
      finalisation (``can_finalize=False``). Explicit ``0`` IS valid.
    - Never falls back to ``general: 1.50`` or zero.
    """
    active_scope1_kg = _ZERO
    active_scope2_kg = _ZERO
    active_scope3_kg = _ZERO
    excluded_kg = _ZERO
    duplicate_excluded_kg = _ZERO

    inclusions: List[Dict[str, Any]] = []
    exclusions: List[Dict[str, Any]] = []
    unresolved: List[Dict[str, Any]] = []
    missing_factors: List[Dict[str, Any]] = []
    line_lineage: List[Dict[str, Any]] = []
    factor_versions_map: Dict[str, Dict[str, Any]] = {}
    warnings: List[str] = []

    # Pre-scan ledger activities & fuel_consumption coverage to prevent double counting
    ledger_activity_keys: set[Tuple[str, str, str]] = set()
    consumption_keys: set[Tuple[str, str, str]] = set()
    consumption_ids: set[str] = set()

    for rec in records:
        rid = str(_get_field(rec, "id", default=""))
        rk = normalize_activity_key(str(_get_field(rec, "record_kind", "entry_kind", default="ledger")))
        dup_status = normalize_activity_key(str(_get_field(rec, "duplicate_status", default="unique")))
        rev_status = normalize_activity_key(str(_get_field(rec, "review_status", default="approved")))
        is_excl = bool(_get_field(rec, "is_excluded", default=False))
        if is_excl or dup_status in ("exact_duplicate", "excluded", "resolved_exclude", "superseded") or rev_status == "excluded":
            continue
        fac_id = str(_get_field(rec, "facility_id", default=""))
        per_id = str(_get_field(rec, "period_id", "period", default=period or ""))
        act_key = normalize_activity_key(
            str(_get_field(rec, "fuel_or_material_type", "activity_type", "activity_name", "activity", "category", default=""))
        )
        if rk != "process_stage" and act_key:
            ledger_activity_keys.add((fac_id, per_id, act_key))
        if rk == "fuel_consumption":
            if rid:
                consumption_ids.add(rid)
            if act_key:
                consumption_keys.add((fac_id, per_id, act_key))

    for rec in records:
        rec_id = str(_get_field(rec, "id", default=""))
        facility_id = str(_get_field(rec, "facility_id", default=""))
        rec_period = str(_get_field(rec, "period_id", "period", default=period or ""))
        record_kind = str(_get_field(rec, "record_kind", "entry_kind", default="ledger"))
        rk_norm = normalize_activity_key(record_kind)
        activity = str(
            _get_field(rec, "fuel_or_material_type", "activity_type", "activity_name", "activity", "category", default="")
        ).strip()
        activity_label = str(
            _get_field(rec, "activity_name", "activity", "activity_type", "category", default=activity)
        ).strip() or activity
        act_norm = normalize_activity_key(activity)
        unit_raw = _get_field(rec, "unit", default="")
        unit_str = str(unit_raw).strip() if unit_raw is not None else ""
        qty_raw = _get_field(rec, "quantity", default=None)
        geo = _get_field(rec, "geography", "grid_region", default=None)
        explicit_scope_raw = _get_field(rec, "scope", default=None)
        explicit_scope = int(explicit_scope_raw) if explicit_scope_raw in (1, 2, 3, "1", "2", "3") else None
        dup_status = normalize_activity_key(str(_get_field(rec, "duplicate_status", default="unique")))
        rev_status = normalize_activity_key(str(_get_field(rec, "review_status", default="pending")))
        is_excluded_flag = bool(_get_field(rec, "is_excluded", default=False))
        linked_cons_id = _get_field(rec, "linked_consumption_id", "covered_by_consumption_id", "covered_by_record_id", default=None)
        eff_date = _get_field(rec, "effective_date", "activity_date", default=None)
        is_credit = bool(_get_field(rec, "is_credit_adjustment", default=False)) or rk_norm == "credit_note"
        factor_ver_req = _get_field(rec, "factor_version_tag", default=None)
        source_doc_id = _get_field(rec, "source_document_id", "document_id", default=None)
        source_page = _get_field(rec, "source_page", default=None)
        source_excerpt = _get_field(rec, "source_excerpt", default=None)
        doc_number = _get_field(rec, "document_number", default=None)
        issuer = _get_field(rec, "issuer", default=None)
        line_number = _get_field(rec, "line_number", default=None)

        # Locked historical factor snapshot (prevents future registry updates rewriting history)
        locked_val_raw = _get_field(rec, "locked_factor_value", default=None)
        locked_unit = _get_field(rec, "locked_factor_unit", default=None)
        locked_version = _get_field(rec, "locked_factor_version", default=None)
        locked_code = _get_field(rec, "locked_factor_code", "factor_code", default=None)

        def _compute_line_emission() -> Tuple[Optional[Decimal], Optional[str], Optional[Decimal], Optional[Dict[str, Any]], Optional[int], Optional[str]]:
            """Returns (emissions_kg, norm_unit, norm_qty, factor_ref, scope, error_reason)."""
            try:
                qty_dec = to_decimal(qty_raw)
            except ValueError as exc:
                return None, None, None, None, None, f"invalid_quantity:{exc}"
            if qty_dec is None:
                return None, None, None, None, None, "missing_required_reading"
            if qty_dec < _ZERO and not is_credit:
                return None, None, None, None, None, "invalid_negative_quantity"
            if not unit_str:
                return None, None, None, None, None, "missing_required_unit"

            try:
                norm_qty, norm_unit = normalize_to_base_unit(qty_dec, unit_str)
            except UnitConversionError as exc:
                return None, None, None, None, None, f"unit_conversion_error:{exc.reason}"

            if locked_val_raw is not None:
                try:
                    locked_val = to_decimal(locked_val_raw)
                except ValueError:
                    return None, norm_unit, norm_qty, None, None, "invalid_locked_factor_value"
                if locked_val is None:
                    return None, norm_unit, norm_qty, None, None, "missing_factor"
                if locked_unit:
                    try:
                        _, locked_base_unit = normalize_to_base_unit(Decimal("1"), str(locked_unit))
                    except UnitConversionError:
                        return None, norm_unit, norm_qty, None, None, "locked_factor_unit_mismatch"
                    if locked_base_unit != norm_unit:
                        return None, norm_unit, norm_qty, None, None, "locked_factor_unit_mismatch"
                inferred_scope, _ = _infer_scope_and_category(record_kind, activity, explicit_scope)
                line_scope = inferred_scope if inferred_scope in (1, 2, 3) else 3
                f_ref = {
                    "code": str(locked_code or f"locked_{act_norm}"),
                    "activity": activity,
                    "scope": line_scope,
                    "unit": norm_unit,
                    "value": str(locked_val),
                    "version_tag": str(locked_version or "locked_snapshot"),
                    "is_illustrative": bool(_get_field(rec, "is_demo", default=False)),
                    "source_url": None,
                    "review_status": "locked_historical",
                }
                return norm_qty * locked_val, norm_unit, norm_qty, f_ref, line_scope, None

            inferred_scope, inferred_cat = _infer_scope_and_category(record_kind, activity, explicit_scope)
            # First try exact/strict resolution without falling back to general
            try:
                f_entry = resolve_factor(
                    activity,
                    unit=norm_unit,
                    scope=inferred_scope,
                    category=inferred_cat,
                    geography=str(geo) if geo else None,
                    version_tag=str(factor_ver_req) if factor_ver_req else None,
                    factors=factors,
                    effective_date=str(eff_date) if eff_date else None,
                    allow_substring=True,
                    raise_on_missing=True,
                )
            except MissingFactorError as exc:
                # If activity is e.g. electricity mapped to grid geography, retry using geo as activity
                if inferred_scope == 2 and geo:
                    try:
                        f_entry = resolve_factor(
                            str(geo),
                            unit=norm_unit,
                            scope=2,
                            category="grid",
                            geography=str(geo),
                            version_tag=str(factor_ver_req) if factor_ver_req else None,
                            factors=factors,
                            effective_date=str(eff_date) if eff_date else None,
                            allow_substring=True,
                            raise_on_missing=True,
                        )
                    except MissingFactorError:
                        return None, norm_unit, norm_qty, None, None, f"missing_factor:{exc.reason}"
                else:
                    return None, norm_unit, norm_qty, None, None, f"missing_factor:{exc.reason}"

            assert f_entry is not None
            if not allow_illustrative_factors and (
                f_entry.is_illustrative
                or f_entry.review_status in ("reference_unverified", "illustrative_demo", "draft")
            ):
                return (
                    None,
                    norm_unit,
                    norm_qty,
                    None,
                    None,
                    (
                        f"missing_factor:Factor '{f_entry.code}' ({f_entry.version_tag}) is "
                        f"illustrative or unverified ({f_entry.review_status}); an approved verified factor is required."
                    ),
                )
            return norm_qty * f_entry.value, norm_unit, norm_qty, snapshot_factor_ref(f_entry), f_entry.scope, None

        # 1. Conflict rows block finalisation until explicitly resolved
        if dup_status == "conflict" or rev_status == "conflict":
            unresolved.append(
                {
                    "record_id": rec_id,
                    "activity": activity_label,
                    "reason": "conflict_unresolved",
                    "detail": "Duplicate identity with materially different quantity or unit requires resolution.",
                    "document_number": doc_number,
                    "line_number": line_number,
                }
            )
            continue

        # 2. Explicit exclusions / exact duplicates / superseded rows
        if (
            is_excluded_flag
            or dup_status in ("exact_duplicate", "excluded", "resolved_exclude", "superseded")
            or rev_status == "excluded"
        ):
            reason = (
                "exact_duplicate"
                if dup_status == "exact_duplicate"
                else ("superseded" if dup_status == "superseded" else "excluded")
            )
            em_kg, norm_unit, norm_qty, f_ref, line_scope, err = _compute_line_emission()
            ex_tco2e = (em_kg / _THOUSAND) if em_kg is not None else _ZERO
            if em_kg is not None:
                excluded_kg += em_kg
                if dup_status in ("exact_duplicate", "resolved_exclude"):
                    duplicate_excluded_kg += em_kg
            exclusions.append(
                {
                    "record_id": rec_id,
                    "activity": activity_label,
                    "record_kind": record_kind,
                    "reason": reason,
                    "excluded_tco2e": float(quantize_tco2e(ex_tco2e, 2)),
                    "excluded_tco2e_exact": str(ex_tco2e),
                    "document_number": doc_number,
                    "line_number": line_number,
                    "note": (
                        "Reporting correction (duplicate excluded); no physical emissions reduction."
                        if reason == "exact_duplicate"
                        else "Excluded from active inventory total."
                    ),
                }
            )
            continue

        # 2b. Finalized / approved-only runs exclude draft/needs_review records
        if approved_only and rev_status != "approved":
            unresolved.append(
                {
                    "record_id": rec_id,
                    "activity": activity_label,
                    "reason": "unapproved_record",
                    "detail": f"Record review_status is '{rev_status}'; only approved records enter finalized reports.",
                    "document_number": doc_number,
                    "line_number": line_number,
                }
            )
            continue

        # 3. Fuel purchase covered by fuel_consumption log (never double-count!)
        if rk_norm == "fuel_purchase":
            is_covered = bool(linked_cons_id) and (
                str(linked_cons_id) in consumption_ids or not consumption_ids
            )
            if is_covered:
                em_kg, _, _, _, _, _ = _compute_line_emission()
                ex_tco2e = (em_kg / _THOUSAND) if em_kg is not None else _ZERO
                if em_kg is not None:
                    excluded_kg += em_kg
                exclusions.append(
                    {
                        "record_id": rec_id,
                        "activity": activity,
                        "record_kind": record_kind,
                        "reason": "fuel_purchase_covered_by_consumption",
                        "covered_by_consumption_id": str(linked_cons_id),
                        "excluded_tco2e": float(quantize_tco2e(ex_tco2e, 2)),
                        "excluded_tco2e_exact": str(ex_tco2e),
                        "note": "Excluded to prevent double-counting fuel purchase alongside fuel consumption.",
                    }
                )
                continue
            if (facility_id, rec_period, act_norm) in consumption_keys:
                unresolved.append(
                    {
                        "record_id": rec_id,
                        "activity": activity,
                        "reason": "fuel_purchase_consumption_overlap",
                        "detail": (
                            "Both unlinked fuel_purchase and fuel_consumption records exist for the same "
                            "facility, period, and fuel. Link or exclude one to avoid double counting."
                        ),
                    }
                )
                continue

        # 4. Prevent summing both process_stage and ledger records for the same activity
        if (
            rk_norm == "process_stage"
            and not allow_process_stage_overlap
            and (facility_id, rec_period, act_norm) in ledger_activity_keys
        ):
            em_kg, _, _, _, _, _ = _compute_line_emission()
            ex_tco2e = (em_kg / _THOUSAND) if em_kg is not None else _ZERO
            if em_kg is not None:
                excluded_kg += em_kg
            exclusions.append(
                {
                    "record_id": rec_id,
                    "activity": activity,
                    "record_kind": record_kind,
                    "reason": "process_stage_overlaps_ledger",
                    "excluded_tco2e": float(quantize_tco2e(ex_tco2e, 2)),
                    "excluded_tco2e_exact": str(ex_tco2e),
                    "note": "Process stage record excluded because ledger records already cover this activity.",
                }
            )
            continue

        # 5. Active line calculation (strict!)
        em_kg, norm_unit, norm_qty, f_ref, line_scope, err = _compute_line_emission()
        if err is not None:
            if err.startswith("missing_factor"):
                reason_text = err.split(":", 1)[1] if ":" in err else "No matching emission factor."
                missing_item = {
                    "record_id": rec_id,
                    "activity": activity,
                    "unit": unit_str,
                    "geography": geo,
                    "version_tag": factor_ver_req,
                    "reason": reason_text,
                }
                missing_factors.append(missing_item)
                unresolved.append(
                    {
                        "record_id": rec_id,
                        "activity": activity,
                        "reason": "missing_factor",
                        "detail": reason_text,
                    }
                )
            else:
                reason_code = err.split(":", 1)[0]
                detail = err.split(":", 1)[1] if ":" in err else err
                unresolved.append(
                    {
                        "record_id": rec_id,
                        "activity": activity,
                        "reason": reason_code,
                        "detail": detail,
                    }
                )
            continue

        assert em_kg is not None and f_ref is not None and norm_qty is not None and norm_unit is not None and line_scope is not None
        em_tco2e = em_kg / _THOUSAND

        if line_scope == 1:
            active_scope1_kg += em_kg
        elif line_scope == 2:
            active_scope2_kg += em_kg
        else:
            active_scope3_kg += em_kg

        fv_key = f"{f_ref['code']}@{f_ref['version_tag']}"
        factor_versions_map[fv_key] = f_ref

        if dup_status == "near_duplicate":
            warnings.append(
                f"Record {rec_id or activity} is flagged as near_duplicate and remains pending review."
            )

        inclusion_item = {
            "record_id": rec_id,
            "activity": activity_label,
            "activity_name": activity_label,
            "activity_type": activity,
            "record_kind": record_kind,
            "scope": line_scope,
            "original_quantity": str(qty_raw),
            "original_unit": unit_str,
            "normalised_quantity": str(norm_qty),
            "normalised_unit": norm_unit,
            "factor_code": f_ref["code"],
            "factor_version_tag": f_ref["version_tag"],
            "factor_value": f_ref["value"],
            "emissions_kg": str(em_kg),
            "emissions_tco2e": float(quantize_tco2e(em_tco2e, 2)),
            "emissions_tco2e_exact": str(em_tco2e),
            "duplicate_status": dup_status,
            "review_status": rev_status,
        }
        inclusions.append(inclusion_item)

        line_lineage.append(
            {
                "record_id": rec_id,
                "facility_id": facility_id,
                "period": rec_period,
                "source_document_id": source_doc_id,
                "source_page": source_page,
                "source_excerpt": source_excerpt,
                "issuer": issuer,
                "document_number": doc_number,
                "line_number": line_number,
                "activity": activity_label,
                "activity_name": activity_label,
                "activity_type": activity,
                "scope": line_scope,
                "original_quantity": str(qty_raw),
                "original_unit": unit_str,
                "normalised_quantity": str(norm_qty),
                "normalised_unit": norm_unit,
                "factor": f_ref,
                "formula": f"({norm_qty} * {f_ref['value']}) / 1000 = {em_tco2e} tCO2e",
                "emissions_kg": str(em_kg),
                "emissions_tco2e_exact": str(em_tco2e),
                "emissions_tco2e": float(quantize_tco2e(em_tco2e, 2)),
            }
        )

    total_kg = active_scope1_kg + active_scope2_kg + active_scope3_kg
    total_tco2e = total_kg / _THOUSAND
    s1_tco2e = active_scope1_kg / _THOUSAND
    s2_tco2e = active_scope2_kg / _THOUSAND
    s3_tco2e = active_scope3_kg / _THOUSAND
    excluded_tco2e = excluded_kg / _THOUSAND
    duplicate_excl_tco2e = duplicate_excluded_kg / _THOUSAND
    raw_including_dups_tco2e = total_tco2e + duplicate_excl_tco2e

    is_partial = bool(unresolved or missing_factors)
    can_finalize = not is_partial

    intensity_per_unit: Optional[Decimal] = None
    intensity_kg_per_unit: Optional[Decimal] = None
    prod_qty_dec: Optional[Decimal] = None
    if production_qty is not None:
        try:
            prod_qty_dec = to_decimal(production_qty)
        except ValueError:
            warnings.append("Invalid production_qty; emission intensity omitted.")
    if prod_qty_dec is not None and prod_qty_dec > _ZERO and (production_unit or "").strip():
        intensity_per_unit = total_tco2e / prod_qty_dec
        intensity_kg_per_unit = total_kg / prod_qty_dec

    dup_explanation: Optional[str] = None
    if duplicate_excl_tco2e > _ZERO:
        dup_explanation = (
            f"Difference of {format_decimal_str(duplicate_excl_tco2e, 2)} tCO2e between raw "
            f"({format_decimal_str(raw_including_dups_tco2e, 2)} tCO2e) and active unique "
            f"({format_decimal_str(total_tco2e, 2)} tCO2e) is a reporting correction, no physical reduction."
        )

    return {
        "period": period,
        "coverage_status": "partial" if is_partial else "complete",
        "is_partial": is_partial,
        "can_finalize": can_finalize,
        "scope1_tco2e": float(quantize_tco2e(s1_tco2e, 2)),
        "scope2_tco2e": float(quantize_tco2e(s2_tco2e, 2)),
        "scope3_tco2e": float(quantize_tco2e(s3_tco2e, 2)),
        "total_tco2e": float(quantize_tco2e(total_tco2e, 2)),
        "raw_including_duplicates_tco2e": float(quantize_tco2e(raw_including_dups_tco2e, 2)),
        "excluded_tco2e": float(quantize_tco2e(excluded_tco2e, 2)),
        "duplicate_excluded_tco2e": float(quantize_tco2e(duplicate_excl_tco2e, 2)),
        "duplicate_delta_explanation": dup_explanation,
        "exact_totals": {
            "scope1_kg": str(active_scope1_kg),
            "scope2_kg": str(active_scope2_kg),
            "scope3_kg": str(active_scope3_kg),
            "total_kg": str(total_kg),
            "scope1_tco2e": str(s1_tco2e),
            "scope2_tco2e": str(s2_tco2e),
            "scope3_tco2e": str(s3_tco2e),
            "total_tco2e": str(total_tco2e),
            "raw_including_duplicates_tco2e": str(raw_including_dups_tco2e),
            "excluded_tco2e": str(excluded_tco2e),
            "duplicate_excluded_tco2e": str(duplicate_excl_tco2e),
        },
        "intensity_per_unit": float(quantize_intensity(intensity_per_unit, 4)) if intensity_per_unit is not None else None,
        "intensity_per_unit_exact": str(intensity_per_unit) if intensity_per_unit is not None else None,
        "intensity_kg_per_unit": float(round_decimal(intensity_kg_per_unit, 3)) if intensity_kg_per_unit is not None else None,
        "production_qty": str(prod_qty_dec) if prod_qty_dec is not None else None,
        "production_unit": (production_unit or "").strip() or None,
        "inclusions": inclusions,
        "exclusions": exclusions,
        "exclusion_count": len(exclusions),
        "unresolved": unresolved,
        "missing_factors": missing_factors,
        "factor_versions_used": list(factor_versions_map.values()),
        "line_lineage": line_lineage,
        "warnings": warnings,
        "data_status": "measured" if not is_partial else "partial_measured",
    }
