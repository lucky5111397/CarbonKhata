"""Historical trend snapshots, exact consumption vs factor bridge decomposition,
and explainable rolling-average / seasonal-naive baseline forecasts.

Never invents accuracy scores or uncertainty intervals. All forecast points are
strictly labeled ``projected``.
"""

from __future__ import annotations

import calendar
import re
from decimal import Decimal
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .emission_engine import round_decimal, to_decimal

_ZERO = Decimal("0")
_THOUSAND = Decimal("1000")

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


def build_monthly_history(snapshots: Sequence[Any]) -> Dict[str, Any]:
    """Builds chronologically sorted monthly historical series with missing-month flags."""
    parsed_items: List[Tuple[Tuple[int, int], Dict[str, Any]]] = []
    unparsed: List[str] = []

    for snap in snapshots:
        period_raw = str(_get(snap, "period", "period_label", default="") or "").strip()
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
        prod_qty = to_decimal(_get(snap, "production_qty", default=None))
        prod_unit = (_get(snap, "production_unit", default=None) or "").strip() or None
        is_partial = bool(_get(snap, "is_partial", default=False))

        intensity: Optional[Decimal] = None
        if prod_qty is not None and prod_qty > _ZERO and prod_unit:
            intensity = total_t / prod_qty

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
                    "intensity_per_unit": float(round_decimal(intensity, 4)) if intensity is not None else None,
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

    return {
        "history": history,
        "missing_months": missing_months,
        "unparsed_periods": unparsed,
        "month_count": len(history),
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
        # Sums quantity and tracks weighted average factor = total_kg / total_qty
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

    return {
        "total_consumption_change_tco2e": float(round_decimal(tot_consumption_kg / _THOUSAND, 4)),
        "total_factor_update_change_tco2e": float(round_decimal(tot_factor_kg / _THOUSAND, 4)),
        "total_delta_tco2e": float(round_decimal(tot_delta_kg / _THOUSAND, 4)),
        "bridge_reconciles": (tot_consumption_kg + tot_factor_kg) == tot_delta_kg,
        "by_activity": by_activity,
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

    if use_seasonal:
        # Check if prior-year months exist for forecast horizon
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
    }
