"""Historical trend snapshots, genuine efficiency comparison across two periods,
exact consumption vs factor vs production vs efficiency bridge decomposition,
and explainable rolling-average / seasonal-naive baseline forecasts.

Never invents accuracy scores or uncertainty intervals. All forecast points are
strictly labeled ``projected``. Private revenue intensity metrics are strictly
supplier-only and must never be included in buyer-facing payloads.
"""

from __future__ import annotations

import calendar
import re
from datetime import date, datetime
from decimal import Decimal, localcontext
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from .emission_engine import round_decimal, to_decimal

_ZERO = Decimal("0")
_ONE = Decimal("1")
_HUNDRED = Decimal("100")
_THOUSAND = Decimal("1000")
_LAKH = Decimal("100000")
_MICRO_QUANT = Decimal("0.000001")

_MONTH_NAMES: Dict[str, int] = {
    name.lower(): idx for idx, name in enumerate(calendar.month_name) if name
}
_MONTH_ABBRS: Dict[str, int] = {
    name.lower(): idx for idx, name in enumerate(calendar.month_abbr) if name
}


def _parse_year_month(period_label: Optional[str]) -> Optional[Tuple[int, int]]:
    if not period_label:
        return None
    text = str(period_label).strip()
    m_iso = re.fullmatch(r"(\d{4})[-/](\d{1,2})(?:[-/]\d{1,2})?", text)
    if m_iso:
        y, mo = int(m_iso.group(1)), int(m_iso.group(2))
        if 1 <= mo <= 12:
            return (y, mo)
    m_name = re.search(r"([A-Za-z]+)\s+(\d{4})", text)
    if m_name:
        token = m_name.group(1).lower()
        y = int(m_name.group(2))
        mo = _MONTH_NAMES.get(token) or _MONTH_ABBRS.get(token)
        if mo:
            return (y, mo)
    return None


def _month_add(ym: Tuple[int, int], delta_months: int) -> Tuple[int, int]:
    total = (ym[0] * 12 + (ym[1] - 1)) + delta_months
    return (total // 12, (total % 12) + 1)


def _fmt_ym(ym: Tuple[int, int]) -> str:
    return f"{ym[0]:04d}-{ym[1]:02d}"


def _months_between(start_ym: Tuple[int, int], end_ym: Tuple[int, int]) -> List[Tuple[int, int]]:
    res: List[Tuple[int, int]] = []
    cur = start_ym
    while cur <= end_ym:
        res.append(cur)
        cur = _month_add(cur, 1)
    return res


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


def _parse_date(value: Any) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _norm_unit(unit: Optional[str]) -> Optional[str]:
    if not unit:
        return None
    cleaned = re.sub(r"\s+", " ", str(unit).strip()).lower()
    return cleaned or None


def _norm_text(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = re.sub(r"\s+", " ", str(value).strip())
    return cleaned or None


def _q6(val: Decimal) -> Decimal:
    return val.quantize(_MICRO_QUANT)


def _extract_duration_days(snap: Any) -> Optional[int]:
    explicit = _get(snap, "duration_days", default=None)
    if explicit is not None:
        try:
            d = int(explicit)
            return d if d > 0 else None
        except (TypeError, ValueError):
            pass
    start_d = _parse_date(_get(snap, "start_date", default=None))
    end_d = _parse_date(_get(snap, "end_date", default=None))
    if start_d is not None and end_d is not None and end_d >= start_d:
        return (end_d - start_d).days + 1
    ym = _parse_year_month(str(_get(snap, "period", "period_label", "label", default="") or ""))
    if ym is not None:
        return calendar.monthrange(ym[0], ym[1])[1]
    return None


def _extract_energy_and_fuels_from_lines(
    lines: Sequence[Dict[str, Any]],
) -> Tuple[Optional[Decimal], Dict[Tuple[str, str], Dict[str, Any]]]:
    """Extracts total electricity (kWh) and per-(fuel_type, unit) totals from snapshot lines.

    Never combines incompatible fuels or incompatible units.
    """
    elec_kwh: Optional[Decimal] = None
    fuels: Dict[Tuple[str, str], Dict[str, Any]] = {}

    for ln in lines:
        if not isinstance(ln, dict):
            continue
        rec_kind = str(ln.get("record_kind") or ln.get("category") or "").strip().lower()
        act = str(
            ln.get("fuel_or_material_type")
            or ln.get("activity_type")
            or ln.get("activity_name")
            or ln.get("activity")
            or ""
        ).strip().lower()
        unit = str(ln.get("normalised_unit") or ln.get("unit") or "").strip()
        unit_l = unit.lower()
        qty = to_decimal(ln.get("normalised_quantity", ln.get("quantity")))
        if qty is None:
            continue

        # Scope 2 electricity strictly in kWh (or MWh converted cleanly)
        is_elec = (
            rec_kind == "electricity"
            or act in ("electricity", "grid_electricity", "grid", "power")
            or (str(ln.get("scope") or "") == "2" and unit_l in ("kwh", "mwh"))
        )
        if is_elec and unit_l in ("kwh", "mwh"):
            kwh_val = qty * _THOUSAND if unit_l == "mwh" else qty
            elec_kwh = (elec_kwh or _ZERO) + kwh_val
            continue

        is_fuel = rec_kind in ("fuel_consumption", "fuel") or (
            str(ln.get("scope") or "") == "1" and bool(act) and bool(unit)
        )
        if is_fuel and act and unit:
            key = (act, unit_l)
            if key not in fuels:
                fuels[key] = {
                    "fuel_type": act,
                    "unit": unit,
                    "quantity": _ZERO,
                }
            fuels[key]["quantity"] += qty

    return elec_kwh, fuels


def build_monthly_history(snapshots: Sequence[Any]) -> Dict[str, Any]:
    """Builds chronologically sorted monthly historical series with missing-month flags.

    Preserves all legacy keys while adding explicit kg/t intensity, optional private
    revenue intensity (INR 1 lakh basis), electricity/fuel per output unit, and
    output-unit mismatch flags.
    """
    parsed_items: List[Tuple[Tuple[int, int], Dict[str, Any]]] = []
    unparsed: List[str] = []
    output_units_seen: Set[str] = set()

    for snap in snapshots:
        period_raw = str(_get(snap, "period", "period_label", "label", default="") or "").strip()
        ym = _parse_year_month(period_raw)
        if ym is None:
            if period_raw:
                unparsed.append(period_raw)
            continue

        total_t = to_decimal(_get(snap, "total_tco2e", default=None))
        if total_t is None:
            continue
        s1 = to_decimal(_get(snap, "scope1_tco2e", default=_ZERO)) or _ZERO
        s2 = to_decimal(_get(snap, "scope2_tco2e", default=_ZERO)) or _ZERO
        s3 = to_decimal(_get(snap, "scope3_tco2e", default=_ZERO)) or _ZERO
        prod_qty = to_decimal(_get(snap, "production_qty", "production_quantity", default=None))
        prod_unit = (_get(snap, "production_unit", default=None) or "").strip() or None
        is_partial = bool(_get(snap, "is_partial", default=False))
        revenue_inr = to_decimal(_get(snap, "revenue_inr", default=None))
        duration_days = _extract_duration_days(snap)

        lines = list(_get(snap, "line_lineage", default=[]) or [])
        elec_raw = to_decimal(_get(snap, "electricity_kwh", default=None))
        elec_from_lines, fuels_from_lines = _extract_energy_and_fuels_from_lines(lines)
        elec_kwh = elec_raw if elec_raw is not None else elec_from_lines

        intensity_t: Optional[Decimal] = None
        intensity_kg: Optional[Decimal] = None
        elec_per_unit: Optional[Decimal] = None
        if prod_qty is not None and prod_qty > _ZERO and prod_unit:
            output_units_seen.add(_norm_unit(prod_unit) or prod_unit.lower())
            with localcontext() as ctx:
                ctx.prec = 40
                intensity_t = total_t / prod_qty
                intensity_kg = intensity_t * _THOUSAND
                if elec_kwh is not None:
                    elec_per_unit = elec_kwh / prod_qty

        rev_intensity_kg_per_lakh: Optional[Decimal] = None
        if revenue_inr is not None and revenue_inr > _ZERO:
            with localcontext() as ctx:
                ctx.prec = 40
                rev_lakhs = revenue_inr / _LAKH
                rev_intensity_kg_per_lakh = (total_t * _THOUSAND) / rev_lakhs

        fuel_totals: List[Dict[str, Any]] = []
        for (_ft, _u), info in sorted(fuels_from_lines.items()):
            fqty: Decimal = info["quantity"]
            per_unit_val: Optional[Decimal] = None
            if prod_qty is not None and prod_qty > _ZERO and prod_unit:
                with localcontext() as ctx:
                    ctx.prec = 40
                    per_unit_val = fqty / prod_qty
            fuel_totals.append(
                {
                    "fuel_type": info["fuel_type"],
                    "unit": info["unit"],
                    "quantity": float(round_decimal(fqty, 4)),
                    "quantity_exact": str(fqty),
                    "per_output_unit": (
                        float(round_decimal(per_unit_val, 6)) if per_unit_val is not None else None
                    ),
                    "output_unit": prod_unit,
                }
            )

        parsed_items.append(
            (
                ym,
                {
                    "period": _fmt_ym(ym),
                    "period_label": period_raw,
                    "scope1_tco2e": float(round_decimal(s1, 2)),
                    "scope2_tco2e": float(round_decimal(s2, 2)),
                    "scope3_tco2e": float(round_decimal(s3, 2)),
                    "total_tco2e": float(round_decimal(total_t, 2)),
                    "total_tco2e_exact": str(total_t),
                    "production_qty": str(prod_qty) if prod_qty is not None else None,
                    "production_unit": prod_unit,
                    # Legacy field preserved in tCO2e / unit for backwards compatibility
                    "intensity_per_unit": (
                        float(round_decimal(intensity_t, 4)) if intensity_t is not None else None
                    ),
                    "intensity_tco2e_per_unit": (
                        float(round_decimal(intensity_t, 6)) if intensity_t is not None else None
                    ),
                    "intensity_kg_per_unit": (
                        float(round_decimal(intensity_kg, 4)) if intensity_kg is not None else None
                    ),
                    "intensity_kg_per_unit_exact": (
                        str(intensity_kg) if intensity_kg is not None else None
                    ),
                    "revenue_inr": str(revenue_inr) if revenue_inr is not None else None,
                    "revenue_intensity_kg_per_lakh": (
                        float(round_decimal(rev_intensity_kg_per_lakh, 4))
                        if rev_intensity_kg_per_lakh is not None
                        else None
                    ),
                    "revenue_intensity_kg_per_lakh_exact": (
                        str(rev_intensity_kg_per_lakh)
                        if rev_intensity_kg_per_lakh is not None
                        else None
                    ),
                    "electricity_kwh": float(round_decimal(elec_kwh, 2)) if elec_kwh is not None else None,
                    "electricity_per_unit_kwh": (
                        float(round_decimal(elec_per_unit, 4)) if elec_per_unit is not None else None
                    ),
                    "fuel_totals": fuel_totals,
                    "duration_days": duration_days,
                    "is_partial": is_partial,
                    "data_status": "partial_measured" if is_partial else "measured",
                },
            )
        )

    parsed_items.sort(key=lambda t: t[0])
    # Deduplicate by year-month keeping last entry
    by_ym: Dict[Tuple[int, int], Dict[str, Any]] = {}
    for ym, row in parsed_items:
        by_ym[ym] = row

    sorted_yms = sorted(by_ym.keys())
    history = [by_ym[ym] for ym in sorted_yms]
    missing_months: List[str] = []
    if len(sorted_yms) >= 2:
        full_span = _months_between(sorted_yms[0], sorted_yms[-1])
        missing_months = [_fmt_ym(ym) for ym in full_span if ym not in by_ym]

    unit_mismatch = len(output_units_seen) > 1
    return {
        "history": history,
        "missing_months": missing_months,
        "unparsed_periods": unparsed,
        "month_count": len(history),
        "production_units_present": sorted(output_units_seen),
        "production_unit_mismatch": unit_mismatch,
    }


def decompose_emissions_change(
    q0: Any,
    f0: Any,
    q1: Any,
    f1: Any,
    *,
    unit: str = "unit",
) -> Dict[str, Any]:
    """Exact Decimal bridge separating consumption change vs factor update change.

    Formula:
        ``consumption_effect = (q1 - q0) * f0``
        ``factor_effect      = q1 * (f1 - f0)``
        ``total_delta        = consumption_effect + factor_effect == (q1 * f1) - (q0 * f0)``
    """
    q0_d = to_decimal(q0)
    f0_d = to_decimal(f0)
    q1_d = to_decimal(q1)
    f1_d = to_decimal(f1)
    if None in (q0_d, f0_d, q1_d, f1_d):
        raise ValueError("q0, f0, q1, and f1 are all required for emissions decomposition.")
    assert q0_d is not None and f0_d is not None and q1_d is not None and f1_d is not None

    base_kg = q0_d * f0_d
    curr_kg = q1_d * f1_d
    consumption_kg = (q1_d - q0_d) * f0_d
    factor_kg = q1_d * (f1_d - f0_d)
    total_delta_kg = curr_kg - base_kg

    reconciles = (consumption_kg + factor_kg) == total_delta_kg

    base_t = base_kg / _THOUSAND
    curr_t = curr_kg / _THOUSAND
    consumption_t = consumption_kg / _THOUSAND
    factor_t = factor_kg / _THOUSAND
    total_delta_t = total_delta_kg / _THOUSAND

    return {
        "unit": unit,
        "baseline_quantity": str(q0_d),
        "current_quantity": str(q1_d),
        "baseline_factor_kg_per_unit": str(f0_d),
        "current_factor_kg_per_unit": str(f1_d),
        "baseline_tco2e": float(round_decimal(base_t, 4)),
        "current_tco2e": float(round_decimal(curr_t, 4)),
        "consumption_change_tco2e": float(round_decimal(consumption_t, 4)),
        "factor_update_change_tco2e": float(round_decimal(factor_t, 4)),
        "total_delta_tco2e": float(round_decimal(total_delta_t, 4)),
        "exact": {
            "consumption_change_kg": str(consumption_kg),
            "factor_update_change_kg": str(factor_kg),
            "total_delta_kg": str(total_delta_kg),
            "consumption_change_tco2e": str(consumption_t),
            "factor_update_change_tco2e": str(factor_t),
            "total_delta_tco2e": str(total_delta_t),
        },
        "bridge_reconciles": reconciles,
        "explanation": (
            f"Total change {round_decimal(total_delta_t, 4)} tCO2e splits into "
            f"{round_decimal(consumption_t, 4)} tCO2e from activity/consumption change "
            f"((q1 - q0) * f0) and {round_decimal(factor_t, 4)} tCO2e from factor update (q1 * (f1 - f0))."
        ),
    }


def decompose_period_snapshots(
    prev_lines: Sequence[Dict[str, Any]],
    curr_lines: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    """Aggregates bridge decomposition across matched (activity, normalised_unit) pairs."""
    def _agg(lines: Sequence[Dict[str, Any]]) -> Dict[Tuple[str, str], Tuple[Decimal, Decimal]]:
        totals: Dict[Tuple[str, str], List[Decimal]] = {}
        for ln in lines:
            act = str(
                ln.get("fuel_or_material_type")
                or ln.get("activity_type")
                or ln.get("activity_name")
                or ln.get("activity")
                or ""
            ).strip().lower()
            unit = str(ln.get("normalised_unit") or ln.get("unit") or "").strip()
            qty = to_decimal(ln.get("normalised_quantity", ln.get("quantity")))
            fac_raw = ln.get("factor_value")
            if fac_raw is None and isinstance(ln.get("factor"), dict):
                fac_raw = ln["factor"].get("value")
            fac = to_decimal(fac_raw)
            if not act or qty is None or fac is None:
                continue
            key = (act, unit)
            if key not in totals:
                totals[key] = [_ZERO, _ZERO]
            totals[key][0] += qty
            totals[key][1] += qty * fac
        out: Dict[Tuple[str, str], Tuple[Decimal, Decimal]] = {}
        for key, (qty_sum, kg_sum) in totals.items():
            eff_f = (kg_sum / qty_sum) if qty_sum > _ZERO else _ZERO
            out[key] = (qty_sum, eff_f)
        return out

    prev_map = _agg(prev_lines)
    curr_map = _agg(curr_lines)
    all_keys = sorted(set(prev_map.keys()) | set(curr_map.keys()))

    by_activity: List[Dict[str, Any]] = []
    tot_consumption_kg = _ZERO
    tot_factor_kg = _ZERO
    tot_delta_kg = _ZERO

    for act, unit in all_keys:
        if (act, unit) in prev_map and (act, unit) in curr_map:
            q0, f0 = prev_map[(act, unit)]
            q1, f1 = curr_map[(act, unit)]
            bridge = decompose_emissions_change(q0, f0, q1, f1, unit=unit)
            tot_consumption_kg += Decimal(bridge["exact"]["consumption_change_kg"])
            tot_factor_kg += Decimal(bridge["exact"]["factor_update_change_kg"])
            tot_delta_kg += Decimal(bridge["exact"]["total_delta_kg"])
            by_activity.append({"activity": act, "status": "matched", **bridge})
        elif (act, unit) in curr_map:
            q1, f1 = curr_map[(act, unit)]
            delta_kg = q1 * f1
            tot_consumption_kg += delta_kg
            tot_delta_kg += delta_kg
            by_activity.append(
                {
                    "activity": act,
                    "status": "added_in_current",
                    "unit": unit,
                    "consumption_change_tco2e": float(round_decimal(delta_kg / _THOUSAND, 4)),
                    "factor_update_change_tco2e": 0.0,
                    "total_delta_tco2e": float(round_decimal(delta_kg / _THOUSAND, 4)),
                }
            )
        else:
            q0, f0 = prev_map[(act, unit)]
            delta_kg = -(q0 * f0)
            tot_consumption_kg += delta_kg
            tot_delta_kg += delta_kg
            by_activity.append(
                {
                    "activity": act,
                    "status": "removed_since_previous",
                    "unit": unit,
                    "consumption_change_tco2e": float(round_decimal(delta_kg / _THOUSAND, 4)),
                    "factor_update_change_tco2e": 0.0,
                    "total_delta_tco2e": float(round_decimal(delta_kg / _THOUSAND, 4)),
                }
            )

    prev_total_kg = sum((q * f for q, f in prev_map.values()), _ZERO)
    curr_total_kg = sum((q * f for q, f in curr_map.values()), _ZERO)

    return {
        "total_consumption_change_tco2e": float(round_decimal(tot_consumption_kg / _THOUSAND, 4)),
        "total_factor_update_change_tco2e": float(round_decimal(tot_factor_kg / _THOUSAND, 4)),
        "total_delta_tco2e": float(round_decimal(tot_delta_kg / _THOUSAND, 4)),
        "exact": {
            "baseline_lines_tco2e": str(prev_total_kg / _THOUSAND),
            "current_lines_tco2e": str(curr_total_kg / _THOUSAND),
            "consumption_change_tco2e": str(tot_consumption_kg / _THOUSAND),
            "factor_update_change_tco2e": str(tot_factor_kg / _THOUSAND),
            "total_delta_tco2e": str(tot_delta_kg / _THOUSAND),
        },
        "bridge_reconciles": (tot_consumption_kg + tot_factor_kg) == tot_delta_kg,
        "by_activity": by_activity,
    }


def _factor_map(factor_versions: Sequence[Any]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for fv in factor_versions or []:
        if not isinstance(fv, dict):
            continue
        code = str(fv.get("code") or fv.get("activity") or "").strip().lower()
        if not code:
            continue
        val = to_decimal(fv.get("value"))
        out[code] = {
            "code": code,
            "value": val,
            "version_tag": str(fv.get("version_tag") or "").strip() or None,
            "unit": str(fv.get("unit") or "").strip() or None,
            "scope": str(fv.get("scope") or "").strip() or None,
        }
    return out


def _infer_scopes(snap: Any) -> Optional[List[str]]:
    explicit = _get(snap, "scopes_included", default=None)
    if isinstance(explicit, (list, tuple, set)) and len(explicit) > 0:
        return sorted({str(s).strip() for s in explicit if str(s).strip()})
    lines = _get(snap, "line_lineage", default=None)
    if isinstance(lines, list) and len(lines) > 0:
        found = sorted({str(ln.get("scope")).strip() for ln in lines if isinstance(ln, dict) and ln.get("scope") is not None})
        if found:
            return found
    s1 = to_decimal(_get(snap, "scope1_tco2e", default=None))
    s2 = to_decimal(_get(snap, "scope2_tco2e", default=None))
    s3 = to_decimal(_get(snap, "scope3_tco2e", default=None))
    if any(v is not None for v in (s1, s2, s3)):
        active: List[str] = []
        if (s1 or _ZERO) > _ZERO:
            active.append("1")
        if (s2 or _ZERO) > _ZERO:
            active.append("2")
        if (s3 or _ZERO) > _ZERO:
            active.append("3")
        return active
    return None


def compare_two_periods(
    baseline: Any,
    current: Any,
    *,
    include_revenue: bool = True,
) -> Dict[str, Any]:
    """Compares baseline vs current reporting period using exact Decimal math.

    Distinguishes real efficiency improvement from output-driven emission drops,
    performs full comparability checks, reconciles a signed decomposition bridge
    exactly to ``current_total_t - baseline_total_t``, and returns EN + HI
    explanations and uncertainty notices.
    """
    b_label = str(_get(baseline, "period_label", "label", "period", default="Baseline") or "Baseline")
    c_label = str(_get(current, "period_label", "label", "period", default="Current") or "Current")
    b_total = to_decimal(_get(baseline, "total_tco2e", default=None))
    c_total = to_decimal(_get(current, "total_tco2e", default=None))
    if b_total is None or c_total is None:
        raise ValueError("Both baseline and current periods require total_tco2e.")

    b_s1 = to_decimal(_get(baseline, "scope1_tco2e", default=_ZERO)) or _ZERO
    b_s2 = to_decimal(_get(baseline, "scope2_tco2e", default=_ZERO)) or _ZERO
    b_s3 = to_decimal(_get(baseline, "scope3_tco2e", default=_ZERO)) or _ZERO
    c_s1 = to_decimal(_get(current, "scope1_tco2e", default=_ZERO)) or _ZERO
    c_s2 = to_decimal(_get(current, "scope2_tco2e", default=_ZERO)) or _ZERO
    c_s3 = to_decimal(_get(current, "scope3_tco2e", default=_ZERO)) or _ZERO

    b_prod = to_decimal(_get(baseline, "production_qty", "production_quantity", default=None))
    c_prod = to_decimal(_get(current, "production_qty", "production_quantity", default=None))
    b_unit_raw = _norm_text(_get(baseline, "production_unit", default=None))
    c_unit_raw = _norm_text(_get(current, "production_unit", default=None))
    b_unit = _norm_unit(b_unit_raw)
    c_unit = _norm_unit(c_unit_raw)

    b_fac_id = _norm_text(_get(baseline, "facility_id", default=None))
    c_fac_id = _norm_text(_get(current, "facility_id", default=None))
    b_boundary = _norm_text(_get(baseline, "boundary_note", default=None))
    c_boundary = _norm_text(_get(current, "boundary_note", default=None))
    b_mix = _norm_text(_get(baseline, "product_mix_note", default=None))
    c_mix = _norm_text(_get(current, "product_mix_note", default=None))
    b_days = _extract_duration_days(baseline)
    c_days = _extract_duration_days(current)
    b_partial = bool(_get(baseline, "is_partial", default=False))
    c_partial = bool(_get(current, "is_partial", default=False))

    b_scopes = _infer_scopes(baseline)
    c_scopes = _infer_scopes(current)
    b_lines = list(_get(baseline, "line_lineage", default=[]) or [])
    c_lines = list(_get(current, "line_lineage", default=[]) or [])
    b_fmap = _factor_map(list(_get(baseline, "factor_versions", default=[]) or []))
    c_fmap = _factor_map(list(_get(current, "factor_versions", default=[]) or []))

    # ------------------------------------------------------------------
    # Comparability checks
    # ------------------------------------------------------------------
    checks: List[Dict[str, Any]] = []
    warning_codes: List[str] = []
    warnings_en: List[str] = []
    warnings_hi: List[str] = []
    is_comparable = True

    def _add_check(
        code: str,
        status: str,
        msg_en: str,
        msg_hi: str,
        *,
        blocking: bool = False,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        nonlocal is_comparable
        checks.append(
            {
                "check": code,
                "status": status,  # ok | info | warning | mismatch
                "message_en": msg_en,
                "message_hi": msg_hi,
                "details": details or {},
            }
        )
        if status in ("warning", "mismatch"):
            warning_codes.append(code)
            warnings_en.append(msg_en)
            warnings_hi.append(msg_hi)
        if blocking:
            is_comparable = False

    if b_fac_id and c_fac_id and b_fac_id != c_fac_id:
        _add_check(
            "facility_mismatch",
            "mismatch",
            "Baseline and current periods belong to different facilities.",
            "आधार (बेसलाइन) और वर्तमान अवधि अलग-अलग संयंत्रों (फैसिलिटी) से संबंधित हैं।",
            blocking=True,
            details={"baseline_facility_id": b_fac_id, "current_facility_id": c_fac_id},
        )
    else:
        _add_check(
            "facility",
            "ok",
            "Facility matches across both periods.",
            "दोनों अवधियों में संयंत्र समान है।",
        )

    if b_scopes is not None and c_scopes is not None and b_scopes != c_scopes:
        _add_check(
            "scopes_mismatch",
            "warning",
            f"Included scopes differ (baseline: {b_scopes}, current: {c_scopes}).",
            f"शामिल स्कोप अलग-अलग हैं (आधार: {b_scopes}, वर्तमान: {c_scopes})।",
            blocking=True,
            details={"baseline_scopes": b_scopes, "current_scopes": c_scopes},
        )
    else:
        _add_check(
            "scopes",
            "ok",
            "Reported scopes are aligned across both periods.",
            "दोनों अवधियों में रिपोर्ट किए गए स्कोप समान हैं।",
        )

    if (b_boundary or "").lower() != (c_boundary or "").lower():
        if b_boundary and c_boundary:
            _add_check(
                "boundary_note_changed",
                "warning",
                f"Reporting boundary changed between periods ('{b_boundary}' -> '{c_boundary}').",
                f"रिपोर्टिंग सीमा (बाउंड्री) बदली है ('{b_boundary}' -> '{c_boundary}')।",
                blocking=True,
                details={"baseline": b_boundary, "current": c_boundary},
            )
        else:
            _add_check(
                "boundary_note_incomplete",
                "info",
                "Boundary note is recorded for only one period; confirm operational boundary did not change.",
                "सीमा (बाउंड्री) टिप्पणी केवल एक अवधि में दर्ज है; पुष्टि करें कि परिचालन सीमा नहीं बदली।",
                details={"baseline": b_boundary, "current": c_boundary},
            )

    if (b_mix or "").lower() != (c_mix or "").lower():
        if b_mix and c_mix:
            _add_check(
                "product_mix_changed",
                "warning",
                f"Product mix note changed ('{b_mix}' -> '{c_mix}'); intensity shifts may reflect product mix rather than process efficiency.",
                f"उत्पाद मिश्रण (प्रोडक्ट मिक्स) बदला है ('{b_mix}' -> '{c_mix}'); तीव्रता में बदलाव उत्पाद प्रकार के कारण भी हो सकता है।",
                details={"baseline": b_mix, "current": c_mix},
            )
        else:
            _add_check(
                "product_mix_incomplete",
                "info",
                "Product mix note is recorded for only one period.",
                "उत्पाद मिश्रण टिप्पणी केवल एक अवधि में दर्ज है।",
                details={"baseline": b_mix, "current": c_mix},
            )

    daily_b: Optional[Decimal] = None
    daily_c: Optional[Decimal] = None
    if b_days and c_days:
        with localcontext() as ctx:
            ctx.prec = 40
            daily_b = b_total / Decimal(b_days)
            daily_c = c_total / Decimal(c_days)
        if b_days != c_days:
            diff_days = abs(c_days - b_days)
            sev = "warning" if diff_days > 3 else "info"
            _add_check(
                "duration_mismatch",
                sev,
                f"Period durations differ ({b_days} days vs {c_days} days). Daily averages shown for reference ({round_decimal(daily_b, 4)} vs {round_decimal(daily_c, 4)} tCO2e/day); raw totals are NOT silently altered.",
                f"अवधि की लंबाई अलग है ({b_days} दिन बनाम {c_days} दिन)। संदर्भ हेतु दैनिक औसत ({round_decimal(daily_b, 4)} बनाम {round_decimal(daily_c, 4)} tCO2e/दिन) दिखाया गया है; मूल योग नहीं बदला गया।",
                blocking=(diff_days > 3),
                details={
                    "baseline_days": b_days,
                    "current_days": c_days,
                    "baseline_tco2e_per_day": float(round_decimal(daily_b, 6)),
                    "current_tco2e_per_day": float(round_decimal(daily_c, 6)),
                },
            )

    factor_changes: List[Dict[str, Any]] = []
    if b_fmap or c_fmap:
        all_codes = sorted(set(b_fmap.keys()) | set(c_fmap.keys()))
        for code in all_codes:
            bf = b_fmap.get(code)
            cf = c_fmap.get(code)
            if bf and cf:
                if (
                    bf["value"] != cf["value"]
                    or bf["version_tag"] != cf["version_tag"]
                    or (bf["unit"] or "").lower() != (cf["unit"] or "").lower()
                ):
                    factor_changes.append(
                        {
                            "code": code,
                            "status": "changed",
                            "baseline_value": str(bf["value"]) if bf["value"] is not None else None,
                            "current_value": str(cf["value"]) if cf["value"] is not None else None,
                            "baseline_version_tag": bf["version_tag"],
                            "current_version_tag": cf["version_tag"],
                            "baseline_unit": bf["unit"],
                            "current_unit": cf["unit"],
                        }
                    )
            elif cf:
                factor_changes.append(
                    {
                        "code": code,
                        "status": "added_in_current",
                        "current_value": str(cf["value"]) if cf["value"] is not None else None,
                        "current_version_tag": cf["version_tag"],
                    }
                )
            else:
                assert bf is not None
                factor_changes.append(
                    {
                        "code": code,
                        "status": "removed_since_baseline",
                        "baseline_value": str(bf["value"]) if bf["value"] is not None else None,
                        "baseline_version_tag": bf["version_tag"],
                    }
                )
        if factor_changes:
            _add_check(
                "factor_version_mismatch",
                "warning",
                f"{len(factor_changes)} emission factor version(s) differ between periods; separate factor updates from operational efficiency.",
                f"दोनों अवधियों में {len(factor_changes)} उत्सर्जन कारक (फैक्टर) संस्करण अलग हैं; फैक्टर बदलाव को परिचालन दक्षता से अलग देखें।",
                details={"changes": factor_changes},
            )
        else:
            _add_check(
                "factor_versions",
                "ok",
                "Emission factor versions and values match across both periods.",
                "दोनों अवधियों में उत्सर्जन कारक संस्करण और मान समान हैं।",
            )

    if b_partial or c_partial:
        _add_check(
            "partial_snapshot",
            "warning",
            "One or both period snapshots are partial (unresolved records or missing factors exist).",
            "एक या दोनों अवधि के स्नैपशॉट आंशिक हैं (अनिर्णीत रिकॉर्ड या अनुपलब्ध फैक्टर मौजूद हैं)।",
            details={"baseline_is_partial": b_partial, "current_is_partial": c_partial},
        )

    # Production unit & zero/missing output guards
    output_comparable = False
    if b_prod is None or c_prod is None or not b_unit or not c_unit:
        _add_check(
            "missing_production_output",
            "warning",
            "Production output quantity or unit is missing for one or both periods; physical intensity cannot be compared.",
            "एक या दोनों अवधियों के लिए उत्पादन मात्रा या इकाई उपलब्ध नहीं है; भौतिक तीव्रता की तुलना नहीं हो सकती।",
            blocking=True,
            details={
                "baseline_production_qty": str(b_prod) if b_prod is not None else None,
                "baseline_production_unit": b_unit_raw,
                "current_production_qty": str(c_prod) if c_prod is not None else None,
                "current_production_unit": c_unit_raw,
            },
        )
    elif b_unit != c_unit:
        _add_check(
            "production_unit_mismatch",
            "mismatch",
            f"Incompatible production units ('{b_unit_raw}' vs '{c_unit_raw}'); intensities are NOT compared across different units.",
            f"असंगत उत्पादन इकाइयाँ ('{b_unit_raw}' बनाम '{c_unit_raw}'); अलग इकाइयों में तीव्रता की तुलना नहीं की जाती।",
            blocking=True,
            details={"baseline_unit": b_unit_raw, "current_unit": c_unit_raw},
        )
    elif b_prod <= _ZERO or c_prod <= _ZERO:
        _add_check(
            "zero_production_output",
            "warning",
            "Production output is zero for one or both periods; division by zero avoided and intensity omitted.",
            "एक या दोनों अवधियों में उत्पादन मात्रा शून्य है; शून्य से विभाजन रोका गया और तीव्रता छोड़ी गई।",
            blocking=True,
            details={"baseline_production_qty": str(b_prod), "current_production_qty": str(c_prod)},
        )
    else:
        output_comparable = True
        _add_check(
            "production_output",
            "ok",
            f"Compatible production output available in '{b_unit_raw}'.",
            f"'{b_unit_raw}' में तुलना योग्य उत्पादन मात्रा उपलब्ध है।",
        )

    # ------------------------------------------------------------------
    # Absolute & intensity metrics (exact Decimal)
    # ------------------------------------------------------------------
    abs_change_t = c_total - b_total
    abs_change_pct: Optional[Decimal] = None
    if b_total > _ZERO:
        with localcontext() as ctx:
            ctx.prec = 40
            abs_change_pct = (abs_change_t / b_total) * _HUNDRED

    output_change_abs: Optional[Decimal] = None
    output_change_pct: Optional[Decimal] = None
    b_int_t: Optional[Decimal] = None
    c_int_t: Optional[Decimal] = None
    b_int_kg: Optional[Decimal] = None
    c_int_kg: Optional[Decimal] = None
    int_change_kg: Optional[Decimal] = None
    int_change_pct: Optional[Decimal] = None
    expected_emissions_t: Optional[Decimal] = None
    adjusted_saving_t: Optional[Decimal] = None

    if output_comparable and b_prod is not None and c_prod is not None:
        with localcontext() as ctx:
            ctx.prec = 40
            output_change_abs = c_prod - b_prod
            output_change_pct = (output_change_abs / b_prod) * _HUNDRED
            b_int_t = b_total / b_prod
            c_int_t = c_total / c_prod
            b_int_kg = b_int_t * _THOUSAND
            c_int_kg = c_int_t * _THOUSAND
            int_change_kg = c_int_kg - b_int_kg
            if b_int_kg > _ZERO:
                int_change_pct = (int_change_kg / b_int_kg) * _HUNDRED
            expected_emissions_t = b_int_t * c_prod
            # Positive = genuine efficiency saving; negative = efficiency deterioration
            adjusted_saving_t = expected_emissions_t - c_total

    # Insight / warning flags
    falling_total_worsening_efficiency = bool(
        abs_change_t < _ZERO and int_change_kg is not None and int_change_kg > _ZERO
    )
    rising_production_improving_intensity = bool(
        output_change_abs is not None
        and output_change_abs > _ZERO
        and int_change_kg is not None
        and int_change_kg < _ZERO
    )
    rising_total_improving_efficiency = bool(
        abs_change_t > _ZERO and int_change_kg is not None and int_change_kg < _ZERO
    )
    falling_total_improving_efficiency = bool(
        abs_change_t < _ZERO and int_change_kg is not None and int_change_kg < _ZERO
    )
    rising_total_worsening_efficiency = bool(
        abs_change_t > _ZERO and int_change_kg is not None and int_change_kg > _ZERO
    )

    if falling_total_worsening_efficiency:
        warning_codes.append("falling_total_worsening_efficiency")
    if rising_production_improving_intensity:
        warning_codes.append("rising_production_improving_intensity")

    # ------------------------------------------------------------------
    # Signed decomposition reconciling EXACTLY to c_total - b_total
    # ------------------------------------------------------------------
    has_line_bridge = len(b_lines) > 0 and len(c_lines) > 0
    line_bridge: Optional[Dict[str, Any]] = None
    prod_effect_t: Optional[Decimal] = None
    eff_effect_t: Optional[Decimal] = None
    factor_effect_t: Optional[Decimal] = None
    residual_t: Decimal = _ZERO
    decomp_method = "unavailable"
    decomp_note_en = ""
    decomp_note_hi = ""

    if has_line_bridge:
        line_bridge = decompose_period_snapshots(b_lines, c_lines)
        lb_exact = line_bridge["exact"]
        b_lines_t = Decimal(lb_exact["baseline_lines_tco2e"])
        c_lines_t = Decimal(lb_exact["current_lines_tco2e"])
        raw_factor_t = Decimal(lb_exact["factor_update_change_tco2e"])
        factor_effect_t = _q6(raw_factor_t)

        if output_comparable and b_prod is not None and c_prod is not None:
            decomp_method = "activity_factor_production_efficiency_bridge"
            with localcontext() as ctx:
                ctx.prec = 40
                expected_at_f0 = _q6((b_lines_t * c_prod) / b_prod)
                c_at_f0 = c_lines_t - raw_factor_t
                prod_effect_t = _q6(expected_at_f0 - b_lines_t)
                eff_effect_t = _q6(c_at_f0 - expected_at_f0)
            residual_t = abs_change_t - (prod_effect_t + eff_effect_t + factor_effect_t)
            decomp_note_en = (
                "Signed line-level bridge separating production volume change, operational efficiency "
                "change (at constant baseline emission factors), emission factor updates, and any "
                "unexplained/rounding residual. Reconciles exactly to current - baseline total."
            )
            decomp_note_hi = (
                "उत्पादन मात्रा बदलाव, परिचालन दक्षता बदलाव (स्थिर आधार फैक्टर पर), उत्सर्जन कारक "
                "अपडेट, और किसी शेष अंतर (रेज़िडुअल) को अलग करने वाला सटीक ब्रिज।"
            )
        else:
            decomp_method = "activity_factor_bridge_no_output"
            residual_t = abs_change_t - factor_effect_t
            decomp_note_en = (
                "Production output unavailable or incompatible; line-level factor effect is separated, "
                "while remaining consumption/volume change stays in unexplained_residual_t (see line_bridge)."
            )
            decomp_note_hi = (
                "उत्पादन मात्रा उपलब्ध नहीं या असंगत है; फैक्टर प्रभाव अलग किया गया है और शेष खपत/मात्रा "
                "परिवर्तन रेज़िडुअल में दर्शाया गया है।"
            )
    elif output_comparable and b_prod is not None and c_prod is not None:
        decomp_method = "aggregate_laspeyres_intensity_output"
        with localcontext() as ctx:
            ctx.prec = 40
            expected_q1 = _q6((b_total * c_prod) / b_prod)
            prod_effect_t = _q6(expected_q1 - b_total)
            eff_effect_t = _q6(c_total - expected_q1)
            factor_effect_t = _ZERO
        residual_t = abs_change_t - (prod_effect_t + eff_effect_t + factor_effect_t)
        decomp_note_en = (
            "Aggregate Laspeyres production/efficiency bridge (line-level activity records not provided). "
            "If emission factors changed between periods, that effect cannot be separated from efficiency_effect_t."
        )
        decomp_note_hi = (
            "समग्र उत्पादन/दक्षता ब्रिज (लाइन-स्तरीय गतिविधि डेटा उपलब्ध नहीं)। यदि फैक्टर बदले हैं तो उनका "
            "प्रभाव दक्षता प्रभाव से अलग नहीं किया जा सका।"
        )
    else:
        decomp_method = "total_only_unexplained"
        residual_t = abs_change_t
        decomp_note_en = (
            "Insufficient production and line-level detail to decompose total emissions change."
        )
        decomp_note_hi = (
            "कुल उत्सर्जन परिवर्तन को विभाजित करने हेतु पर्याप्त उत्पादन या गतिविधि विवरण उपलब्ध नहीं है।"
        )

    bridge_sum = (
        (prod_effect_t or _ZERO)
        + (eff_effect_t or _ZERO)
        + (factor_effect_t or _ZERO)
        + residual_t
    )
    bridge_reconciles = bridge_sum == abs_change_t

    # ------------------------------------------------------------------
    # Electricity & fuel per compatible output unit (never mix units!)
    # ------------------------------------------------------------------
    b_elec_raw = to_decimal(_get(baseline, "electricity_kwh", default=None))
    c_elec_raw = to_decimal(_get(current, "electricity_kwh", default=None))
    b_elec_lines, b_fuels = _extract_energy_and_fuels_from_lines(b_lines)
    c_elec_lines, c_fuels = _extract_energy_and_fuels_from_lines(c_lines)
    b_elec = b_elec_raw if b_elec_raw is not None else b_elec_lines
    c_elec = c_elec_raw if c_elec_raw is not None else c_elec_lines

    electricity_comparison: Optional[Dict[str, Any]] = None
    if b_elec is not None or c_elec is not None:
        elec_chg = (c_elec - b_elec) if (b_elec is not None and c_elec is not None) else None
        elec_chg_pct: Optional[Decimal] = None
        b_kwh_u: Optional[Decimal] = None
        c_kwh_u: Optional[Decimal] = None
        kwh_u_pct: Optional[Decimal] = None
        with localcontext() as ctx:
            ctx.prec = 40
            if elec_chg is not None and b_elec is not None and b_elec > _ZERO:
                elec_chg_pct = (elec_chg / b_elec) * _HUNDRED
            if output_comparable and b_prod and c_prod:
                if b_elec is not None:
                    b_kwh_u = b_elec / b_prod
                if c_elec is not None:
                    c_kwh_u = c_elec / c_prod
                if b_kwh_u is not None and c_kwh_u is not None and b_kwh_u > _ZERO:
                    kwh_u_pct = ((c_kwh_u - b_kwh_u) / b_kwh_u) * _HUNDRED
        electricity_comparison = {
            "unit": "kWh",
            "output_unit": b_unit_raw if output_comparable else None,
            "baseline_kwh": float(round_decimal(b_elec, 2)) if b_elec is not None else None,
            "current_kwh": float(round_decimal(c_elec, 2)) if c_elec is not None else None,
            "change_kwh": float(round_decimal(elec_chg, 2)) if elec_chg is not None else None,
            "change_pct": float(round_decimal(elec_chg_pct, 2)) if elec_chg_pct is not None else None,
            "baseline_kwh_per_unit": float(round_decimal(b_kwh_u, 4)) if b_kwh_u is not None else None,
            "current_kwh_per_unit": float(round_decimal(c_kwh_u, 4)) if c_kwh_u is not None else None,
            "intensity_change_pct": float(round_decimal(kwh_u_pct, 2)) if kwh_u_pct is not None else None,
        }

    # Fuel comparisons strictly per compatible (fuel_type, unit)
    fuel_comparisons: List[Dict[str, Any]] = []
    for fkey in sorted(set(b_fuels.keys()) | set(c_fuels.keys())):
        bf_info = b_fuels.get(fkey)
        cf_info = c_fuels.get(fkey)
        unit_label = (cf_info or bf_info)["unit"]  # type: ignore[index]
        fuel_type = (cf_info or bf_info)["fuel_type"]  # type: ignore[index]
        bq: Optional[Decimal] = bf_info["quantity"] if bf_info else None
        cq: Optional[Decimal] = cf_info["quantity"] if cf_info else None
        status = (
            "matched"
            if (bf_info and cf_info)
            else ("added_in_current" if cf_info else "removed_since_baseline")
        )
        chg_q = (cq - bq) if (bq is not None and cq is not None) else None
        chg_q_pct: Optional[Decimal] = None
        bq_u: Optional[Decimal] = None
        cq_u: Optional[Decimal] = None
        fu_pct: Optional[Decimal] = None
        with localcontext() as ctx:
            ctx.prec = 40
            if chg_q is not None and bq is not None and bq > _ZERO:
                chg_q_pct = (chg_q / bq) * _HUNDRED
            if output_comparable and b_prod and c_prod:
                if bq is not None:
                    bq_u = bq / b_prod
                if cq is not None:
                    cq_u = cq / c_prod
                if bq_u is not None and cq_u is not None and bq_u > _ZERO:
                    fu_pct = ((cq_u - bq_u) / bq_u) * _HUNDRED
        fuel_comparisons.append(
            {
                "fuel_type": fuel_type,
                "unit": unit_label,
                "output_unit": b_unit_raw if output_comparable else None,
                "status": status,
                "baseline_qty": float(round_decimal(bq, 4)) if bq is not None else None,
                "current_qty": float(round_decimal(cq, 4)) if cq is not None else None,
                "change_qty": float(round_decimal(chg_q, 4)) if chg_q is not None else None,
                "change_pct": float(round_decimal(chg_q_pct, 2)) if chg_q_pct is not None else None,
                "baseline_per_output_unit": float(round_decimal(bq_u, 6)) if bq_u is not None else None,
                "current_per_output_unit": float(round_decimal(cq_u, 6)) if cq_u is not None else None,
                "intensity_change_pct": float(round_decimal(fu_pct, 2)) if fu_pct is not None else None,
            }
        )

    # ------------------------------------------------------------------
    # Optional private revenue intensity (supplier-only, per INR 1 lakh)
    # ------------------------------------------------------------------
    revenue_section: Optional[Dict[str, Any]] = None
    if include_revenue:
        b_rev = to_decimal(_get(baseline, "revenue_inr", default=None))
        c_rev = to_decimal(_get(current, "revenue_inr", default=None))
        if b_rev is not None or c_rev is not None:
            b_rev_int: Optional[Decimal] = None
            c_rev_int: Optional[Decimal] = None
            rev_int_pct: Optional[Decimal] = None
            with localcontext() as ctx:
                ctx.prec = 40
                if b_rev is not None and b_rev > _ZERO:
                    b_rev_int = (b_total * _THOUSAND) / (b_rev / _LAKH)
                if c_rev is not None and c_rev > _ZERO:
                    c_rev_int = (c_total * _THOUSAND) / (c_rev / _LAKH)
                if b_rev_int is not None and c_rev_int is not None and b_rev_int > _ZERO:
                    rev_int_pct = ((c_rev_int - b_rev_int) / b_rev_int) * _HUNDRED
            revenue_section = {
                "is_private": True,
                "basis": "kg CO2e / INR 1 lakh",
                "baseline_revenue_inr": float(round_decimal(b_rev, 2)) if b_rev is not None else None,
                "current_revenue_inr": float(round_decimal(c_rev, 2)) if c_rev is not None else None,
                "baseline_intensity_kg_per_lakh": (
                    float(round_decimal(b_rev_int, 4)) if b_rev_int is not None else None
                ),
                "current_intensity_kg_per_lakh": (
                    float(round_decimal(c_rev_int, 4)) if c_rev_int is not None else None
                ),
                "intensity_change_pct": (
                    float(round_decimal(rev_int_pct, 2)) if rev_int_pct is not None else None
                ),
                "caveat_en": (
                    "Private supplier-only metric. Revenue intensity is affected by selling prices, "
                    "inflation, and product mix; do not treat it alone as physical efficiency."
                ),
                "caveat_hi": (
                    "निजी आपूर्तिकर्ता-केवल मीट्रिक। राजस्व तीव्रता बिक्री मूल्य, महंगाई और उत्पाद मिश्रण "
                    "से प्रभावित होती है; इसे अकेले भौतिक दक्षता न मानें।"
                ),
            }

    # ------------------------------------------------------------------
    # Bilingual explanations & uncertainty notices
    # ------------------------------------------------------------------
    pct_s = f"{round_decimal(abs_change_pct, 2)}%" if abs_change_pct is not None else "N/A"
    if falling_total_worsening_efficiency:
        assert output_change_pct is not None and int_change_pct is not None and adjusted_saving_t is not None
        assert b_int_kg is not None and c_int_kg is not None and expected_emissions_t is not None
        summary_en = (
            f"Warning: Total emissions fell {round_decimal(abs(abs_change_t), 2)} tCO₂e ({pct_s}), "
            f"but output fell {round_decimal(abs(output_change_pct), 2)}%, so emission intensity "
            f"worsened from {round_decimal(b_int_kg, 4)} to {round_decimal(c_int_kg, 4)} kg CO₂e/{b_unit_raw} "
            f"(+{round_decimal(int_change_pct, 2)}%). At current output, expected emissions were "
            f"{round_decimal(expected_emissions_t, 2)} tCO₂e vs actual {round_decimal(c_total, 2)} tCO₂e "
            f"(adjusted saving {round_decimal(adjusted_saving_t, 2)} tCO₂e — deterioration)."
        )
        summary_hi = (
            f"चेतावनी: कुल उत्सर्जन {round_decimal(abs(abs_change_t), 2)} tCO₂e ({pct_s}) घटा, "
            f"लेकिन उत्पादन {round_decimal(abs(output_change_pct), 2)}% गिरने से उत्सर्जन तीव्रता "
            f"{round_decimal(b_int_kg, 4)} से बढ़कर {round_decimal(c_int_kg, 4)} kg CO₂e/{b_unit_raw} "
            f"(+{round_decimal(int_change_pct, 2)}%) हो गई। वर्तमान उत्पादन पर अपेक्षित उत्सर्जन "
            f"{round_decimal(expected_emissions_t, 2)} tCO₂e था बनाम वास्तविक {round_decimal(c_total, 2)} tCO₂e "
            f"(समायोजित बचत {round_decimal(adjusted_saving_t, 2)} tCO₂e — दक्षता में गिरावट)।"
        )
    elif rising_production_improving_intensity:
        assert output_change_pct is not None and int_change_pct is not None and adjusted_saving_t is not None
        assert b_int_kg is not None and c_int_kg is not None
        summary_en = (
            f"Genuine efficiency improvement: production rose {round_decimal(output_change_pct, 2)}% "
            f"while emission intensity improved from {round_decimal(b_int_kg, 4)} to "
            f"{round_decimal(c_int_kg, 4)} kg CO₂e/{b_unit_raw} ({round_decimal(int_change_pct, 2)}%), "
            f"avoiding {round_decimal(adjusted_saving_t, 2)} tCO₂e relative to baseline intensity. "
            f"Absolute emissions changed by {round_decimal(abs_change_t, 2)} tCO₂e ({pct_s})."
        )
        summary_hi = (
            f"वास्तविक दक्षता सुधार: उत्पादन {round_decimal(output_change_pct, 2)}% बढ़ने के बावजूद "
            f"उत्सर्जन तीव्रता {round_decimal(b_int_kg, 4)} से घटकर {round_decimal(c_int_kg, 4)} kg CO₂e/{b_unit_raw} "
            f"({round_decimal(int_change_pct, 2)}%) हुई, जिससे आधार तीव्रता की तुलना में "
            f"{round_decimal(adjusted_saving_t, 2)} tCO₂e की बचत हुई। कुल उत्सर्जन परिवर्तन "
            f"{round_decimal(abs_change_t, 2)} tCO₂e ({pct_s})।"
        )
    elif output_comparable and b_int_kg is not None and c_int_kg is not None and int_change_pct is not None and adjusted_saving_t is not None:
        summary_en = (
            f"Total emissions changed from {round_decimal(b_total, 2)} to {round_decimal(c_total, 2)} tCO₂e "
            f"({pct_s}). Intensity moved from {round_decimal(b_int_kg, 4)} to {round_decimal(c_int_kg, 4)} "
            f"kg CO₂e/{b_unit_raw} ({round_decimal(int_change_pct, 2)}%), with production-adjusted saving "
            f"{round_decimal(adjusted_saving_t, 2)} tCO₂e."
        )
        summary_hi = (
            f"कुल उत्सर्जन {round_decimal(b_total, 2)} से {round_decimal(c_total, 2)} tCO₂e ({pct_s}) बदला। "
            f"तीव्रता {round_decimal(b_int_kg, 4)} से {round_decimal(c_int_kg, 4)} kg CO₂e/{b_unit_raw} "
            f"({round_decimal(int_change_pct, 2)}%) रही, और उत्पादन-समायोजित बचत {round_decimal(adjusted_saving_t, 2)} tCO₂e रही।"
        )
    else:
        summary_en = (
            f"Absolute emissions changed from {round_decimal(b_total, 2)} to {round_decimal(c_total, 2)} tCO₂e "
            f"({pct_s}). Genuine efficiency change could not be verified because compatible production "
            "output is missing, zero, or mismatched."
        )
        summary_hi = (
            f"कुल उत्सर्जन {round_decimal(b_total, 2)} से {round_decimal(c_total, 2)} tCO₂e ({pct_s}) बदला। "
            "तुलना योग्य उत्पादन मात्रा उपलब्ध न होने, शून्य होने या इकाई अलग होने के कारण वास्तविक दक्षता बदलाव "
            "की पुष्टि नहीं हो सकी।"
        )

    uncertainty_en = (
        "Comparison depends on complete activity records, consistent operational boundaries, "
        "identical product mix, and matched emission factor versions."
    )
    uncertainty_hi = (
        "यह तुलना पूर्ण गतिविधि रिकॉर्ड, समान परिचालन सीमा, समान उत्पाद मिश्रण और समान उत्सर्जन "
        "कारक संस्करणों पर निर्भर करती है।"
    )
    if warning_codes:
        uncertainty_en += f" Active caveats: {', '.join(warning_codes)}."
        uncertainty_hi += f" सक्रिय चेतावनियाँ: {', '.join(warning_codes)}।"

    return {
        "baseline_period": b_label,
        "current_period": c_label,
        "is_comparable": is_comparable,
        "comparability_checks": checks,
        "warning_codes": warning_codes,
        "warnings_en": warnings_en,
        "warnings_hi": warnings_hi,
        "flags": {
            "falling_total_worsening_efficiency": falling_total_worsening_efficiency,
            "rising_production_improving_intensity": rising_production_improving_intensity,
            "rising_total_improving_efficiency": rising_total_improving_efficiency,
            "falling_total_improving_efficiency": falling_total_improving_efficiency,
            "rising_total_worsening_efficiency": rising_total_worsening_efficiency,
            "output_comparable": output_comparable,
        },
        "absolute": {
            "baseline_tco2e": float(round_decimal(b_total, 4)),
            "current_tco2e": float(round_decimal(c_total, 4)),
            "abs_change_t": float(round_decimal(abs_change_t, 4)),
            "abs_change_pct": float(round_decimal(abs_change_pct, 2)) if abs_change_pct is not None else None,
            "baseline_daily_avg_t": float(round_decimal(daily_b, 6)) if daily_b is not None else None,
            "current_daily_avg_t": float(round_decimal(daily_c, 6)) if daily_c is not None else None,
            "by_scope": {
                "scope1": {"baseline_t": float(round_decimal(b_s1, 4)), "current_t": float(round_decimal(c_s1, 4)), "delta_t": float(round_decimal(c_s1 - b_s1, 4))},
                "scope2": {"baseline_t": float(round_decimal(b_s2, 4)), "current_t": float(round_decimal(c_s2, 4)), "delta_t": float(round_decimal(c_s2 - b_s2, 4))},
                "scope3": {"baseline_t": float(round_decimal(b_s3, 4)), "current_t": float(round_decimal(c_s3, 4)), "delta_t": float(round_decimal(c_s3 - b_s3, 4))},
            },
        },
        # Convenience top-level aliases matching Acceptance Test #2 contract
        "abs_change_t": float(round_decimal(abs_change_t, 4)),
        "abs_change_pct": float(round_decimal(abs_change_pct, 2)) if abs_change_pct is not None else None,
        "output_change_pct": float(round_decimal(output_change_pct, 2)) if output_change_pct is not None else None,
        "production_unit": b_unit_raw if output_comparable else None,
        "baseline_intensity_kg": float(round_decimal(b_int_kg, 4)) if b_int_kg is not None else None,
        "current_intensity_kg": float(round_decimal(c_int_kg, 4)) if c_int_kg is not None else None,
        "baseline_intensity_t": float(round_decimal(b_int_t, 6)) if b_int_t is not None else None,
        "current_intensity_t": float(round_decimal(c_int_t, 6)) if c_int_t is not None else None,
        "intensity_change_pct": float(round_decimal(int_change_pct, 2)) if int_change_pct is not None else None,
        "expected_emissions_t": float(round_decimal(expected_emissions_t, 4)) if expected_emissions_t is not None else None,
        "adjusted_saving_t": float(round_decimal(adjusted_saving_t, 4)) if adjusted_saving_t is not None else None,
        "production_and_intensity": {
            "baseline_qty": float(round_decimal(b_prod, 4)) if b_prod is not None else None,
            "current_qty": float(round_decimal(c_prod, 4)) if c_prod is not None else None,
            "output_change_abs": float(round_decimal(output_change_abs, 4)) if output_change_abs is not None else None,
            "output_change_pct": float(round_decimal(output_change_pct, 2)) if output_change_pct is not None else None,
            "baseline_unit": b_unit_raw,
            "current_unit": c_unit_raw,
            "baseline_intensity_kg_per_unit": float(round_decimal(b_int_kg, 4)) if b_int_kg is not None else None,
            "current_intensity_kg_per_unit": float(round_decimal(c_int_kg, 4)) if c_int_kg is not None else None,
            "baseline_intensity_t_per_unit": float(round_decimal(b_int_t, 6)) if b_int_t is not None else None,
            "current_intensity_t_per_unit": float(round_decimal(c_int_t, 6)) if c_int_t is not None else None,
            "intensity_change_kg_per_unit": float(round_decimal(int_change_kg, 4)) if int_change_kg is not None else None,
            "intensity_change_pct": float(round_decimal(int_change_pct, 2)) if int_change_pct is not None else None,
            "expected_emissions_t": float(round_decimal(expected_emissions_t, 4)) if expected_emissions_t is not None else None,
            "adjusted_saving_t": float(round_decimal(adjusted_saving_t, 4)) if adjusted_saving_t is not None else None,
            "adjusted_saving_sign_convention": "positive = genuine efficiency saving; negative = efficiency deterioration",
        },
        "decomposition": {
            "method": decomp_method,
            "production_effect_t": float(round_decimal(prod_effect_t, 6)) if prod_effect_t is not None else None,
            "efficiency_effect_t": float(round_decimal(eff_effect_t, 6)) if eff_effect_t is not None else None,
            "factor_effect_t": float(round_decimal(factor_effect_t, 6)) if factor_effect_t is not None else None,
            "unexplained_residual_t": float(round_decimal(residual_t, 6)),
            "total_change_t": float(round_decimal(abs_change_t, 6)),
            "bridge_reconciles": bridge_reconciles,
            "exact": {
                "production_effect_t": str(prod_effect_t) if prod_effect_t is not None else None,
                "efficiency_effect_t": str(eff_effect_t) if eff_effect_t is not None else None,
                "factor_effect_t": str(factor_effect_t) if factor_effect_t is not None else None,
                "unexplained_residual_t": str(residual_t),
                "total_change_t": str(abs_change_t),
            },
            "note_en": decomp_note_en,
            "note_hi": decomp_note_hi,
            "line_bridge": line_bridge,
        },
        "exact": {
            "baseline_total_t": str(b_total),
            "current_total_t": str(c_total),
            "abs_change_t": str(abs_change_t),
            "abs_change_pct": str(abs_change_pct) if abs_change_pct is not None else None,
            "output_change_pct": str(output_change_pct) if output_change_pct is not None else None,
            "baseline_intensity_kg": str(b_int_kg) if b_int_kg is not None else None,
            "current_intensity_kg": str(c_int_kg) if c_int_kg is not None else None,
            "baseline_intensity_t": str(b_int_t) if b_int_t is not None else None,
            "current_intensity_t": str(c_int_t) if c_int_t is not None else None,
            "intensity_change_pct": str(int_change_pct) if int_change_pct is not None else None,
            "expected_emissions_t": str(expected_emissions_t) if expected_emissions_t is not None else None,
            "adjusted_saving_t": str(adjusted_saving_t) if adjusted_saving_t is not None else None,
        },
        "electricity_intensity": electricity_comparison,
        "fuel_intensities": fuel_comparisons,
        "revenue_intensity": revenue_section,
        "factor_changes": factor_changes,
        "summary_en": summary_en,
        "summary_hi": summary_hi,
        "uncertainty_note_en": uncertainty_en,
        "uncertainty_note_hi": uncertainty_hi,
    }


def forecast_emissions(
    snapshots: Sequence[Any],
    *,
    horizon_months: int = 6,
    method: str = "auto",
    min_trend_months: int = 6,
    min_seasonal_months: int = 12,
) -> Dict[str, Any]:
    """Produces explainable rolling-average or seasonal-naive baseline forecast.

    Returns ``status: "Insufficient history"`` when below threshold. Never
    invents accuracy scores or uncertainty intervals. All points labeled ``projected``.
    """
    hist_info = build_monthly_history(snapshots)
    history = hist_info["history"]
    missing_months = hist_info["missing_months"]
    n = len(history)
    horizon = max(1, min(24, int(horizon_months)))

    if n < min_trend_months:
        return {
            "status": "Insufficient history",
            "sufficient_history": False,
            "data_status": "projected",
            "method_used": None,
            "history_months": n,
            "min_trend_months": min_trend_months,
            "min_seasonal_months": min_seasonal_months,
            "missing_months": missing_months,
            "seasonality_modeled": False,
            "accuracy_score": None,
            "uncertainty_interval": None,
            "history": history,
            "forecast": [],
            "explanation": (
                f"Insufficient history: {n} valid monthly snapshot(s) available; "
                f"at least {min_trend_months} months are required for a rolling-average baseline "
                f"and {min_seasonal_months} months for seasonal-naive forecasting."
            ),
            "explanation_hi": (
                f"अपर्याप्त डेटा: केवल {n} माह के वैध स्नैपशॉट उपलब्ध हैं; "
                f"रोलिंग-औसत के लिए कम से कम {min_trend_months} माह और मौसमी पूर्वानुमान के लिए "
                f"{min_seasonal_months} माह आवश्यक हैं।"
            ),
        }

    last_ym = _parse_year_month(history[-1]["period"])
    assert last_ym is not None
    values = [Decimal(row["total_tco2e_exact"]) for row in history]
    by_ym_val: Dict[Tuple[int, int], Decimal] = {}
    for row in history:
        ym = _parse_year_month(row["period"])
        if ym is not None:
            by_ym_val[ym] = Decimal(row["total_tco2e_exact"])

    use_seasonal = (method == "seasonal_naive" and n >= min_seasonal_months) or (
        method == "auto" and n >= min_seasonal_months
    )

    forecast_points: List[Dict[str, Any]] = []
    seasonality_modeled = False
    method_used = "rolling_average"
    warnings: List[str] = []

    if missing_months:
        warnings.append(
            f"Missing calendar month(s) detected in history: {', '.join(missing_months)}."
        )
    if hist_info.get("production_unit_mismatch"):
        warnings.append(
            "Multiple incompatible production units detected across history; do not compare intensities across different units."
        )

    if use_seasonal:
        method_used = "seasonal_naive"
        seasonality_modeled = True
        rolling_window = values[-min(6, n) :]
        rolling_avg = sum(rolling_window, _ZERO) / Decimal(len(rolling_window))
        for step in range(1, horizon + 1):
            target_ym = _month_add(last_ym, step)
            prior_year_ym = _month_add(target_ym, -12)
            if prior_year_ym in by_ym_val:
                proj_val = by_ym_val[prior_year_ym]
                basis = f"Same month prior year ({_fmt_ym(prior_year_ym)})"
            else:
                proj_val = rolling_avg
                basis = f"Fallback trailing {len(rolling_window)}-month rolling average (prior year missing)"
                warnings.append(f"Prior-year snapshot missing for {_fmt_ym(prior_year_ym)}; used rolling average.")
            forecast_points.append(
                {
                    "period": _fmt_ym(target_ym),
                    "projected_tco2e": float(round_decimal(proj_val, 2)),
                    "projected_tco2e_exact": str(proj_val),
                    "data_status": "projected",
                    "basis": basis,
                }
            )
        explanation = (
            f"Seasonal-naive baseline projected over {horizon} month(s) from {n} historical snapshots. "
            "No accuracy score or uncertainty interval is claimed."
        )
        explanation_hi = (
            f"{n} ऐतिहासिक स्नैपशॉट से {horizon} माह का मौसमी-आधारित (सीज़नल-नाइव) पूर्वानुमान। "
            "कोई सटीकता स्कोर या अनिश्चितता अंतराल दावा नहीं किया गया है।"
        )
    else:
        window_size = min(6, n)
        window_vals = values[-window_size:]
        avg_val = sum(window_vals, _ZERO) / Decimal(window_size)
        for step in range(1, horizon + 1):
            target_ym = _month_add(last_ym, step)
            forecast_points.append(
                {
                    "period": _fmt_ym(target_ym),
                    "projected_tco2e": float(round_decimal(avg_val, 2)),
                    "projected_tco2e_exact": str(avg_val),
                    "data_status": "projected",
                    "basis": f"Trailing {window_size}-month simple rolling average",
                }
            )
        if n < min_seasonal_months:
            warnings.append(
                f"Seasonality not modeled: {n} months available (minimum {min_seasonal_months} required)."
            )
        explanation = (
            f"Explainable trailing {window_size}-month rolling-average baseline projected over {horizon} month(s). "
            "Seasonality is not modeled below 12 months. No accuracy score or uncertainty interval is claimed."
        )
        explanation_hi = (
            f"पिछले {window_size} माह के सरल रोलिंग-औसत से {horizon} माह का अनुमान। "
            "12 माह से कम डेटा पर मौसमी प्रभाव मॉडल नहीं किया जाता।"
        )

    return {
        "status": "ok",
        "sufficient_history": True,
        "data_status": "projected",
        "method_used": method_used,
        "history_months": n,
        "min_trend_months": min_trend_months,
        "min_seasonal_months": min_seasonal_months,
        "missing_months": missing_months,
        "seasonality_modeled": seasonality_modeled,
        "accuracy_score": None,
        "uncertainty_interval": None,
        "warnings": warnings,
        "history": history,
        "forecast": forecast_points,
        "explanation": explanation,
        "explanation_hi": explanation_hi,
    }
