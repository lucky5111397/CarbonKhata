"""Implementation tracking lifecycle, immutable forecast freezing,
overlapping-measure deduplication, tariff-vs-physical savings separation,
and measured impact / variance analytics.

Uses exact ``Decimal`` arithmetic throughout. Preserves all legacy Phase 1
statuses (``planned``, ``in_progress``, ``completed``, ``paused``) via explicit
mapping onto the full Phase 2 workflow:
``recommended -> shortlisted -> approved -> scheduled -> implemented -> monitoring -> evaluated -> closed``
(with ``paused`` allowed from any active non-closed state with an audit reason).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal, localcontext
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from sqlalchemy import func, select
from sqlalchemy.orm import Session as ORMSession

from ..db.base import utc_now
from ..db.models import (
    ImplementationItem,
    ImplementationRevision,
    Scenario,
    UpgradeOption,
)
from .emission_engine import round_decimal, to_decimal

_ZERO = Decimal("0")
_TWELVE = Decimal("12")
_HUNDRED = Decimal("100")

LEGACY_STATUSES: frozenset[str] = frozenset({"planned", "in_progress", "completed", "paused"})
WORKFLOW_STATUSES: frozenset[str] = frozenset(
    {
        "recommended",
        "shortlisted",
        "approved",
        "scheduled",
        "implemented",
        "monitoring",
        "evaluated",
        "closed",
        "paused",
    }
)
ALL_IMPLEMENTATION_STATUSES: frozenset[str] = LEGACY_STATUSES | WORKFLOW_STATUSES

# Explicit mapping from legacy Phase 1 records to Phase 2 workflow stages.
LEGACY_TO_WORKFLOW_MAP: Dict[str, str] = {
    "planned": "scheduled",
    "in_progress": "monitoring",
    "completed": "evaluated",
    "paused": "paused",
}
LEGACY_WORKFLOW_EQUIVALENTS: Dict[str, List[str]] = {
    "planned": ["shortlisted", "scheduled"],
    "in_progress": ["monitoring"],
    "completed": ["evaluated", "closed"],
    "paused": ["paused"],
}

# Statuses at or beyond implementation where frozen_forecast_json MUST already be locked.
FREEZE_REQUIRED_STATUSES: frozenset[str] = frozenset(
    {"implemented", "monitoring", "evaluated", "closed", "in_progress", "completed"}
)

# Verification tier ranking for overlap_group deduplication priority.
_TIER_PRIORITY: Dict[str, int] = {
    "independently_verified": 3,
    "self_reported": 2,
    "estimated": 1,
    "": 0,
}

# Allowed transitions (supports full Phase 2 lifecycle + backward-compatible legacy edges).
ALLOWED_IMPLEMENTATION_TRANSITIONS: Dict[str, Set[str]] = {
    "recommended": {"shortlisted", "approved", "scheduled", "paused", "planned"},
    "shortlisted": {"approved", "scheduled", "paused", "planned"},
    "approved": {"scheduled", "implemented", "paused", "planned", "in_progress"},
    "scheduled": {"implemented", "monitoring", "paused", "in_progress"},
    "implemented": {"monitoring", "evaluated", "paused", "in_progress", "completed"},
    "monitoring": {"evaluated", "closed", "paused", "completed"},
    "evaluated": {"closed", "monitoring", "completed"},
    "closed": set(),
    # Legacy statuses explicitly mapped while keeping backward compatibility
    "planned": {"shortlisted", "approved", "scheduled", "implemented", "in_progress", "paused"},
    "in_progress": {"monitoring", "evaluated", "completed", "paused"},
    "completed": {"evaluated", "closed"},
    "paused": {
        "recommended",
        "shortlisted",
        "approved",
        "scheduled",
        "implemented",
        "monitoring",
        "planned",
        "in_progress",
    },
}

UNDERPERFORMANCE_RATIO_THRESHOLD = Decimal("0.80")
CAPEX_OVERRUN_RATIO_THRESHOLD = Decimal("1.10")
OPEX_OVERRUN_RATIO_THRESHOLD = Decimal("1.10")


class ImplementationError(Exception):
    """Domain error for implementation tracking operations."""

    def __init__(self, message: str, *, status_code: int = 422, code: str = "implementation_error") -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


def map_to_workflow_stage(status_val: str) -> str:
    st = (status_val or "").strip().lower()
    return LEGACY_TO_WORKFLOW_MAP.get(st, st)


def validate_implementation_transition(
    current_status: str,
    target_status: str,
    *,
    change_reason: Optional[str] = None,
) -> None:
    cur = (current_status or "").strip().lower()
    nxt = (target_status or "").strip().lower()
    if nxt not in ALL_IMPLEMENTATION_STATUSES:
        raise ImplementationError(f"Unsupported implementation status '{target_status}'.", status_code=422)
    if cur == nxt:
        return
    allowed = ALLOWED_IMPLEMENTATION_TRANSITIONS.get(cur, set())
    if nxt not in allowed:
        raise ImplementationError(
            f"Cannot transition implementation from '{cur}' to '{nxt}'.",
            status_code=409,
            code="invalid_implementation_transition",
        )
    if nxt == "paused" and not (change_reason and change_reason.strip()):
        raise ImplementationError(
            "A non-empty change_reason is required when pausing an implementation item.",
            status_code=422,
            code="pause_reason_required",
        )


def _dec_str(val: Optional[Decimal], places: int = 6) -> Optional[str]:
    if val is None:
        return None
    return str(round_decimal(val, places))


def _dec_float(val: Optional[Decimal], places: int = 2) -> Optional[float]:
    if val is None:
        return None
    return float(round_decimal(val, places))


def _build_frozen_forecast(
    item: ImplementationItem,
    *,
    upgrade_option: Optional[UpgradeOption] = None,
    scenario: Optional[Scenario] = None,
    frozen_before_status: str,
) -> Dict[str, Any]:
    monthly_kwh = (
        Decimal(str(item.expected_monthly_kwh_saved))
        if item.expected_monthly_kwh_saved is not None
        else (Decimal(str(upgrade_option.monthly_kwh_saved)) if (upgrade_option and upgrade_option.monthly_kwh_saved is not None) else None)
    )
    annual_kwh = (monthly_kwh * _TWELVE) if monthly_kwh is not None else None
    annual_savings_inr = (
        Decimal(str(item.expected_annual_savings_inr))
        if item.expected_annual_savings_inr is not None
        else None
    )
    planned_capex = (
        Decimal(str(item.planned_upfront_cost_inr))
        if item.planned_upfront_cost_inr is not None
        else (Decimal(str(upgrade_option.upfront_cost_inr)) if (upgrade_option and upgrade_option.upfront_cost_inr is not None) else None)
    )
    planned_extra = (
        Decimal(str(item.planned_annual_extra_cost_inr))
        if item.planned_annual_extra_cost_inr is not None
        else (Decimal(str(upgrade_option.annual_extra_cost_inr)) if (upgrade_option and upgrade_option.annual_extra_cost_inr is not None) else None)
    )
    baseline_tariff: Optional[Decimal] = None
    if upgrade_option is not None and upgrade_option.tariff_inr_per_kwh is not None:
        baseline_tariff = Decimal(str(upgrade_option.tariff_inr_per_kwh))
    elif scenario is not None and scenario.tariff_inr_per_kwh is not None:
        baseline_tariff = Decimal(str(scenario.tariff_inr_per_kwh))

    # Extract projected CO2e & factor version from linked scenario if available
    projected_tco2e: Optional[str] = None
    factor_version_tag: Optional[str] = None
    if scenario is not None:
        res = scenario.result_summary_json or {}
        if res.get("total_annual_avoided_tco2e") is not None:
            projected_tco2e = str(res["total_annual_avoided_tco2e"])
        ev = scenario.evidence_versions_json
        if isinstance(ev, dict) and ev.get("factor_version_tag"):
            factor_version_tag = str(ev["factor_version_tag"])
        elif isinstance(ev, list) and ev:
            first = ev[0]
            if isinstance(first, dict) and first.get("version_tag"):
                factor_version_tag = str(first["version_tag"])

    return {
        "is_immutable": True,
        "frozen_at": utc_now().isoformat(),
        "frozen_before_status": frozen_before_status,
        "source_upgrade_option_id": item.upgrade_option_id,
        "source_scenario_id": item.scenario_id,
        "overlap_group": item.overlap_group or (upgrade_option.overlap_group if upgrade_option else None),
        "expected_monthly_kwh_saved": str(monthly_kwh) if monthly_kwh is not None else None,
        "expected_annual_kwh_saved": str(annual_kwh) if annual_kwh is not None else None,
        "expected_annual_savings_inr": str(annual_savings_inr) if annual_savings_inr is not None else None,
        "planned_upfront_cost_inr": str(planned_capex) if planned_capex is not None else None,
        "planned_annual_extra_cost_inr": str(planned_extra) if planned_extra is not None else None,
        "baseline_tariff_inr_per_kwh": str(baseline_tariff) if baseline_tariff is not None else None,
        "projected_annual_avoided_tco2e": projected_tco2e,
        "factor_version_tag": factor_version_tag,
    }


def freeze_forecast_if_needed(
    item: ImplementationItem,
    *,
    db: Optional[ORMSession] = None,
    target_status: str,
) -> bool:
    """Freeze immutable ``frozen_forecast_json`` BEFORE entering implemented/monitoring.

    NEVER overwrites an existing frozen forecast.
    """
    if item.frozen_forecast_json is not None:
        return False
    if (target_status or "").strip().lower() not in FREEZE_REQUIRED_STATUSES:
        return False

    opt = db.get(UpgradeOption, item.upgrade_option_id) if (db is not None and item.upgrade_option_id) else None
    sc = db.get(Scenario, item.scenario_id) if (db is not None and item.scenario_id) else None
    item.frozen_forecast_json = _build_frozen_forecast(
        item,
        upgrade_option=opt,
        scenario=sc,
        frozen_before_status=item.status,
    )
    if not item.overlap_group and opt is not None and opt.overlap_group:
        item.overlap_group = opt.overlap_group
    if item.planned_upfront_cost_inr is None and opt is not None and opt.upfront_cost_inr is not None:
        item.planned_upfront_cost_inr = opt.upfront_cost_inr
    if item.planned_annual_extra_cost_inr is None and opt is not None and opt.annual_extra_cost_inr is not None:
        item.planned_annual_extra_cost_inr = opt.annual_extra_cost_inr
    return True


def assert_frozen_forecast_unchanged(
    item: ImplementationItem,
    attempted_changes: Dict[str, Any],
) -> None:
    """Block edits to planned forecast baseline fields once ``frozen_forecast_json`` is locked."""
    if item.frozen_forecast_json is None:
        return
    locked_fields = (
        "expected_monthly_kwh_saved",
        "expected_annual_savings_inr",
        "planned_upfront_cost_inr",
        "planned_annual_extra_cost_inr",
    )
    conflicts: List[str] = []
    for fld in locked_fields:
        if fld not in attempted_changes:
            continue
        new_val = to_decimal(attempted_changes[fld])
        old_val = to_decimal(getattr(item, fld, None))
        if new_val != old_val:
            conflicts.append(fld)
    if conflicts:
        raise ImplementationError(
            f"Forecast is frozen and immutable; cannot overwrite {', '.join(conflicts)}. "
            "Record actual_upfront_cost_inr, actual_annual_extra_cost_inr, or measured readings instead.",
            status_code=409,
            code="frozen_forecast_immutable",
        )


def _snapshot_implementation(item: ImplementationItem) -> Dict[str, Any]:
    return {
        "id": item.id,
        "org_id": item.org_id,
        "facility_id": item.facility_id,
        "target_id": item.target_id,
        "upgrade_option_id": item.upgrade_option_id,
        "scenario_id": item.scenario_id,
        "title": item.title,
        "status": item.status,
        "workflow_stage": map_to_workflow_stage(item.status),
        "overlap_group": item.overlap_group,
        "start_date": item.start_date.isoformat() if item.start_date else None,
        "implemented_date": item.implemented_date.isoformat() if item.implemented_date else None,
        "planned_upfront_cost_inr": str(item.planned_upfront_cost_inr) if item.planned_upfront_cost_inr is not None else None,
        "actual_upfront_cost_inr": str(item.actual_upfront_cost_inr) if item.actual_upfront_cost_inr is not None else None,
        "planned_annual_extra_cost_inr": str(item.planned_annual_extra_cost_inr) if item.planned_annual_extra_cost_inr is not None else None,
        "actual_annual_extra_cost_inr": str(item.actual_annual_extra_cost_inr) if item.actual_annual_extra_cost_inr is not None else None,
        "expected_monthly_kwh_saved": str(item.expected_monthly_kwh_saved) if item.expected_monthly_kwh_saved is not None else None,
        "expected_annual_savings_inr": str(item.expected_annual_savings_inr) if item.expected_annual_savings_inr is not None else None,
        "frozen_forecast_json": item.frozen_forecast_json,
        "readings_count": len(item.actual_readings_json or []),
        "evidence_document_ids": list(item.evidence_document_ids_json or []),
        "verification_tier": item.verification_tier,
        "notes": item.notes,
        "version": item.version,
    }


def record_implementation_revision(
    db: ORMSession,
    item: ImplementationItem,
    *,
    actor_user_id: Optional[str] = None,
    change_reason: Optional[str] = None,
) -> ImplementationRevision:
    """Append an immutable ImplementationRevision snapshot."""
    max_rev = db.scalar(
        select(func.max(ImplementationRevision.revision)).where(
            ImplementationRevision.implementation_id == item.id
        )
    )
    next_rev = int(max_rev or 0) + 1
    rev = ImplementationRevision(
        implementation_id=item.id,
        revision=next_rev,
        status_at_revision=item.status,
        snapshot_json=_snapshot_implementation(item),
        change_reason=change_reason,
        changed_by_user_id=actor_user_id,
    )
    db.add(rev)
    db.flush()
    return rev


# ---------------------------------------------------------------------------
# Overlapping measure deduplication (never double-count shared savings!)
# ---------------------------------------------------------------------------


def deduplicate_overlap_groups(
    entries: Sequence[Dict[str, Any]],
    *,
    metric_key: str = "measured_kwh_saved",
) -> Dict[str, Any]:
    """Deduplicate overlapping measures sharing an ``overlap_group`` tag.

    Two measures in the same non-empty ``overlap_group`` NEVER both contribute
    to ``joint_total_exact``. Within each group, the measure with the highest
    verification tier (then highest metric value, then deterministic ID order)
    is selected once and secondary measures are flagged ``overlap_deduplicated=True``.
    """
    annotated: List[Dict[str, Any]] = []
    by_group: Dict[str, List[int]] = {}

    for idx, entry in enumerate(entries):
        raw_grp = entry.get("overlap_group")
        grp_norm = str(raw_grp).strip().lower() if raw_grp and str(raw_grp).strip() else None
        val = to_decimal(entry.get(metric_key)) or _ZERO
        tier = str(entry.get("verification_tier") or "").strip().lower()
        row = {
            **entry,
            "overlap_group_normalized": grp_norm,
            "metric_value_exact": str(val),
            "counted_in_joint_total": True,
            "overlap_deduplicated": False,
            "overlap_group_note": None,
            "_sort_key": (_TIER_PRIORITY.get(tier, 0), val, str(entry.get("implementation_id") or entry.get("id") or "")),
        }
        annotated.append(row)
        if grp_norm:
            by_group.setdefault(grp_norm, []).append(idx)

    duplicate_groups: List[Dict[str, Any]] = []
    for grp_norm, indices in sorted(by_group.items()):
        if len(indices) <= 1:
            continue
        winner_idx = min(
            indices,
            key=lambda i: (
                -annotated[i]["_sort_key"][0],
                -annotated[i]["_sort_key"][1],
                annotated[i]["_sort_key"][2],
            ),
        )
        winner_id = annotated[winner_idx].get("implementation_id") or annotated[winner_idx].get("id")
        excluded_ids: List[str] = []
        for i in indices:
            if i == winner_idx:
                annotated[i]["overlap_group_note"] = (
                    f"Primary counted measure for overlap_group '{grp_norm}' (joint deduplication prevents double-counting)."
                )
            else:
                annotated[i]["counted_in_joint_total"] = False
                annotated[i]["overlap_deduplicated"] = True
                annotated[i]["overlap_group_note"] = (
                    f"Excluded from joint total because overlap_group '{grp_norm}' is already represented by '{winner_id}'."
                )
                excluded_ids.append(str(annotated[i].get("implementation_id") or annotated[i].get("id")))
        duplicate_groups.append(
            {
                "overlap_group": grp_norm,
                "counted_measure_id": winner_id,
                "deduplicated_measure_ids": excluded_ids,
                "group_joint_value_exact": annotated[winner_idx]["metric_value_exact"],
            }
        )

    joint_total = _ZERO
    raw_total = _ZERO
    for row in annotated:
        v = Decimal(row["metric_value_exact"])
        raw_total += v
        if row["counted_in_joint_total"]:
            joint_total += v
        row.pop("_sort_key", None)

    return {
        "metric_key": metric_key,
        "items": annotated,
        "raw_sum_exact": str(raw_total),
        "joint_total_exact": str(joint_total),
        "overlap_reduction_exact": str(raw_total - joint_total),
        "duplicate_groups": duplicate_groups,
        "has_overlaps": len(duplicate_groups) > 0,
    }


# ---------------------------------------------------------------------------
# Pure Measured Impact & Variance Calculation
# ---------------------------------------------------------------------------


def _reading_period_days(rd: Dict[str, Any]) -> Optional[int]:
    dur = rd.get("duration_days")
    if dur is not None:
        try:
            d = int(dur)
            if d > 0:
                return d
        except (TypeError, ValueError):
            pass
    p_start = rd.get("period_start")
    p_end = rd.get("period_end")
    if p_start and p_end:
        try:
            d1 = date.fromisoformat(str(p_start)[:10])
            d2 = date.fromisoformat(str(p_end)[:10])
            if d2 >= d1:
                return (d2 - d1).days + 1
        except ValueError:
            pass
    return None


def compute_implementation_impact_core(
    item_dict: Dict[str, Any],
    *,
    peer_items: Optional[Sequence[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Compute exact Decimal measured impact, variance, tariff split, and alerts."""
    frozen = item_dict.get("frozen_forecast_json") or {}
    has_frozen = bool(frozen)

    exp_monthly_kwh = to_decimal(
        frozen.get("expected_monthly_kwh_saved")
        if has_frozen
        else item_dict.get("expected_monthly_kwh_saved")
    )
    exp_annual_kwh = (exp_monthly_kwh * _TWELVE) if exp_monthly_kwh is not None else to_decimal(frozen.get("expected_annual_kwh_saved"))
    exp_annual_sav_inr = to_decimal(
        frozen.get("expected_annual_savings_inr")
        if has_frozen
        else item_dict.get("expected_annual_savings_inr")
    )
    planned_capex = to_decimal(
        frozen.get("planned_upfront_cost_inr")
        if has_frozen and frozen.get("planned_upfront_cost_inr") is not None
        else item_dict.get("planned_upfront_cost_inr")
    )
    actual_capex = to_decimal(item_dict.get("actual_upfront_cost_inr"))
    planned_extra = to_decimal(
        frozen.get("planned_annual_extra_cost_inr")
        if has_frozen and frozen.get("planned_annual_extra_cost_inr") is not None
        else item_dict.get("planned_annual_extra_cost_inr")
    )
    actual_extra = to_decimal(item_dict.get("actual_annual_extra_cost_inr"))
    baseline_tariff = to_decimal(frozen.get("baseline_tariff_inr_per_kwh"))
    baseline_factor_tag = str(frozen.get("factor_version_tag") or "").strip() or None

    readings: List[Dict[str, Any]] = [
        r for r in (item_dict.get("actual_readings_json") or item_dict.get("actual_readings") or [])
        if isinstance(r, dict)
    ]

    monthly_variance: List[Dict[str, Any]] = []
    tot_kwh = _ZERO
    tot_physical_sav_inr = _ZERO
    tot_tariff_effect_inr = _ZERO
    has_tariff_split = False
    tot_gross_sav_inr = _ZERO
    tot_op_cost_inr = _ZERO
    tot_tco2e = _ZERO
    has_kwh_obs = False
    has_sav_obs = False
    has_tco2e_obs = False
    comparable_count = 0
    non_comparable_count = 0
    estimated_count = 0
    total_days = 0
    obs_months = _ZERO
    factor_changed = False
    production_units_seen: Set[str] = set()
    prod_weighted_sum = _ZERO
    prod_kwh_sum = _ZERO
    has_prod_adj = False

    # First pass for compatible production reference (first valid reading with prod > 0)
    ref_prod_qty: Optional[Decimal] = None
    ref_prod_unit: Optional[str] = None
    for rd in readings:
        pq = to_decimal(rd.get("production_quantity"))
        pu = str(rd.get("production_unit") or "").strip().lower() or None
        if pq is not None and pq > _ZERO and pu:
            ref_prod_qty = pq
            ref_prod_unit = pu
            break

    for rd in readings:
        is_comp = True if rd.get("is_comparable") is None else bool(rd.get("is_comparable"))
        if is_comp:
            comparable_count += 1
        else:
            non_comparable_count += 1

        tier = str(rd.get("verification_tier") or item_dict.get("verification_tier") or "self_reported").lower()
        ds = str(rd.get("data_status") or ("estimated" if tier == "estimated" else "measured")).lower()
        if tier == "estimated" or ds == "estimated":
            estimated_count += 1

        dur_days = _reading_period_days(rd)
        if dur_days is not None:
            total_days += dur_days
            months_factor = Decimal(dur_days) / Decimal("30.4375")
        else:
            months_factor = Decimal("1")
        obs_months += months_factor

        mkwh = to_decimal(rd.get("measured_kwh_saved"))
        msav = to_decimal(rd.get("measured_savings_inr"))
        mtco2 = to_decimal(rd.get("measured_tco2e_saved"))
        op_cost = to_decimal(rd.get("actual_operating_cost_inr")) or _ZERO
        rd_tariff = to_decimal(rd.get("tariff_inr_per_kwh"))
        fv_tag = str(rd.get("factor_version_tag") or "").strip() or None
        if baseline_factor_tag and fv_tag and fv_tag != baseline_factor_tag:
            factor_changed = True

        # Strictly separate tariff price effect from physical energy reduction!
        phys_inr: Optional[Decimal] = None
        tariff_eff_inr: Optional[Decimal] = None
        if mkwh is not None:
            has_kwh_obs = True
            tot_kwh += mkwh
            if baseline_tariff is not None:
                phys_inr = mkwh * baseline_tariff
                tot_physical_sav_inr += phys_inr
                if rd_tariff is not None:
                    tariff_eff_inr = mkwh * (rd_tariff - baseline_tariff)
                    tot_tariff_effect_inr += tariff_eff_inr
                    has_tariff_split = True

        if msav is not None:
            has_sav_obs = True
            tot_gross_sav_inr += msav
        elif phys_inr is not None:
            if tariff_eff_inr is not None:
                has_sav_obs = True
                tot_gross_sav_inr += phys_inr + tariff_eff_inr
            else:
                has_sav_obs = True
                tot_gross_sav_inr += phys_inr

        tot_op_cost_inr += op_cost
        if mtco2 is not None:
            has_tco2e_obs = True
            tot_tco2e += mtco2

        exp_for_period: Optional[Decimal] = None
        kwh_var: Optional[Decimal] = None
        kwh_var_pct: Optional[Decimal] = None
        if exp_monthly_kwh is not None:
            with localcontext() as ctx:
                ctx.prec = 40
                exp_for_period = exp_monthly_kwh * months_factor
                if mkwh is not None:
                    kwh_var = mkwh - exp_for_period
                    if exp_for_period > _ZERO:
                        kwh_var_pct = (kwh_var / exp_for_period) * _HUNDRED

        pq = to_decimal(rd.get("production_quantity"))
        pu = str(rd.get("production_unit") or "").strip().lower() or None
        if pu:
            production_units_seen.add(pu)
        if mkwh is not None and pq is not None and pq > _ZERO and pu == ref_prod_unit and ref_prod_qty is not None:
            with localcontext() as ctx:
                ctx.prec = 40
                prod_weighted_sum += (mkwh / pq) * ref_prod_qty
                prod_kwh_sum += _ONE
                has_prod_adj = True

        monthly_variance.append(
            {
                "reading_date": rd.get("reading_date"),
                "period_label": rd.get("period_label"),
                "duration_days": dur_days,
                "measured_kwh_saved": _dec_float(mkwh, 2),
                "expected_kwh_for_period": _dec_float(exp_for_period, 2),
                "kwh_variance": _dec_float(kwh_var, 2),
                "kwh_variance_pct": _dec_float(kwh_var_pct, 2),
                "measured_savings_inr": _dec_float(msav, 2),
                "physical_energy_savings_inr": _dec_float(phys_inr, 2),
                "tariff_price_effect_inr": _dec_float(tariff_eff_inr, 2),
                "actual_spend_inr": _dec_float(to_decimal(rd.get("actual_spend_inr")), 2),
                "actual_operating_cost_inr": _dec_float(op_cost, 2),
                "measured_tco2e_saved": _dec_float(mtco2, 6),
                "production_quantity": _dec_float(pq, 4),
                "production_unit": rd.get("production_unit"),
                "tariff_inr_per_kwh": _dec_float(rd_tariff, 4),
                "factor_version_tag": fv_tag,
                "verification_tier": tier,
                "data_status": ds,
                "evidence_document_ids": list(rd.get("evidence_document_ids") or []),
                "is_comparable": is_comp,
            }
        )

    n_reads = len(readings)
    obs_monthly_kwh_avg: Optional[Decimal] = None
    annualized_kwh: Optional[Decimal] = None
    tot_net_sav_inr: Optional[Decimal] = (tot_gross_sav_inr - tot_op_cost_inr) if has_sav_obs else None
    annualized_net_sav_inr: Optional[Decimal] = None
    if has_kwh_obs and obs_months > _ZERO:
        with localcontext() as ctx:
            ctx.prec = 40
            obs_monthly_kwh_avg = tot_kwh / obs_months
            annualized_kwh = obs_monthly_kwh_avg * _TWELVE
    if tot_net_sav_inr is not None and obs_months > _ZERO:
        with localcontext() as ctx:
            ctx.prec = 40
            annualized_net_sav_inr = (tot_net_sav_inr / obs_months) * _TWELVE

    kwh_var_total_pct: Optional[Decimal] = None
    if exp_monthly_kwh is not None and exp_monthly_kwh > _ZERO and obs_monthly_kwh_avg is not None:
        with localcontext() as ctx:
            ctx.prec = 40
            kwh_var_total_pct = ((obs_monthly_kwh_avg - exp_monthly_kwh) / exp_monthly_kwh) * _HUNDRED

    fin_var_pct: Optional[Decimal] = None
    if exp_annual_sav_inr is not None and exp_annual_sav_inr > _ZERO and annualized_net_sav_inr is not None:
        with localcontext() as ctx:
            ctx.prec = 40
            fin_var_pct = ((annualized_net_sav_inr - exp_annual_sav_inr) / exp_annual_sav_inr) * _HUNDRED

    eff_capex = actual_capex if actual_capex is not None else planned_capex
    capex_var = (actual_capex - planned_capex) if (actual_capex is not None and planned_capex is not None) else None
    extra_var = (actual_extra - planned_extra) if (actual_extra is not None and planned_extra is not None) else None

    cum_net_recovery: Optional[Decimal] = None
    payback_progress_pct: Optional[Decimal] = None
    if tot_net_sav_inr is not None and eff_capex is not None:
        cum_net_recovery = tot_net_sav_inr - eff_capex
        if eff_capex > _ZERO:
            with localcontext() as ctx:
                ctx.prec = 40
                payback_progress_pct = (tot_net_sav_inr / eff_capex) * _HUNDRED

    # Production-adjusted average kWh saving per reading
    prod_adj_avg_kwh: Optional[Decimal] = None
    if has_prod_adj and prod_kwh_sum > _ZERO:
        with localcontext() as ctx:
            ctx.prec = 40
            prod_adj_avg_kwh = prod_weighted_sum / prod_kwh_sum

    # Joint overlap deduplication across sibling measures at the same facility
    overlap_entries: List[Dict[str, Any]] = []
    if peer_items is not None:
        for p in peer_items:
            p_kwh = _ZERO
            for r in (p.get("actual_readings_json") or p.get("actual_readings") or []):
                if isinstance(r, dict):
                    mv = to_decimal(r.get("measured_kwh_saved"))
                    if mv is not None:
                        p_kwh += mv
            overlap_entries.append(
                {
                    "implementation_id": p["id"],
                    "title": p.get("title"),
                    "overlap_group": p.get("overlap_group"),
                    "verification_tier": p.get("verification_tier") or "self_reported",
                    "measured_kwh_saved": p_kwh,
                }
            )
    else:
        overlap_entries.append(
            {
                "implementation_id": item_dict["id"],
                "title": item_dict.get("title"),
                "overlap_group": item_dict.get("overlap_group"),
                "verification_tier": item_dict.get("verification_tier") or "self_reported",
                "measured_kwh_saved": tot_kwh,
            }
        )
    overlap_summary = deduplicate_overlap_groups(overlap_entries, metric_key="measured_kwh_saved")
    this_overlap_row = next(
        (x for x in overlap_summary["items"] if x["implementation_id"] == item_dict["id"]),
        None,
    )

    # Data sufficiency assessment
    suff_reasons: List[str] = []
    if n_reads == 0:
        data_sufficiency = "insufficient_data"
        suff_reasons.append("No follow-up readings recorded yet.")
    elif comparable_count == 0:
        data_sufficiency = "insufficient_data"
        suff_reasons.append("All recorded readings are marked non-comparable.")
    elif estimated_count == n_reads:
        data_sufficiency = "partial"
        suff_reasons.append("All readings are estimated; measured meter data is needed for full verification.")
    elif not has_frozen:
        data_sufficiency = "partial"
        suff_reasons.append("Forecast baseline has not yet been frozen (item has not entered implemented state).")
    elif eff_capex is None:
        data_sufficiency = "partial"
        suff_reasons.append("Planned/actual capex missing; cumulative net recovery and payback progress omitted.")
    else:
        data_sufficiency = "sufficient"

    if len(production_units_seen) > 1:
        suff_reasons.append(f"Multiple production units seen across readings: {sorted(production_units_seen)}.")

    # Bilingual underperformance & data alerts
    alerts: List[Dict[str, str]] = []
    if (
        exp_monthly_kwh is not None
        and exp_monthly_kwh > _ZERO
        and obs_monthly_kwh_avg is not None
        and obs_monthly_kwh_avg < (exp_monthly_kwh * UNDERPERFORMANCE_RATIO_THRESHOLD)
    ):
        alerts.append(
            {
                "code": "kwh_underperformance",
                "severity": "warning",
                "message_en": (
                    f"Observed monthly energy savings ({round_decimal(obs_monthly_kwh_avg, 1)} kWh/mo) "
                    f"are below 80% of forecast ({round_decimal(exp_monthly_kwh, 1)} kWh/mo)."
                ),
                "message_hi": (
                    f"वास्तविक मासिक ऊर्जा बचत ({round_decimal(obs_monthly_kwh_avg, 1)} kWh/माह) "
                    f"अनुमानित बचत ({round_decimal(exp_monthly_kwh, 1)} kWh/माह) के 80% से कम है।"
                ),
            }
        )
    if (
        exp_annual_sav_inr is not None
        and exp_annual_sav_inr > _ZERO
        and annualized_net_sav_inr is not None
        and annualized_net_sav_inr < (exp_annual_sav_inr * UNDERPERFORMANCE_RATIO_THRESHOLD)
    ):
        alerts.append(
            {
                "code": "financial_underperformance",
                "severity": "warning",
                "message_en": (
                    f"Annualized net savings (₹{round_decimal(annualized_net_sav_inr, 2)}) are below 80% "
                    f"of forecast (₹{round_decimal(exp_annual_sav_inr, 2)})."
                ),
                "message_hi": (
                    f"वार्षिक शुद्ध बचत (₹{round_decimal(annualized_net_sav_inr, 2)}) अनुमानित बचत "
                    f"(₹{round_decimal(exp_annual_sav_inr, 2)}) के 80% से कम है।"
                ),
            }
        )
    if (
        actual_capex is not None
        and planned_capex is not None
        and planned_capex > _ZERO
        and actual_capex > (planned_capex * CAPEX_OVERRUN_RATIO_THRESHOLD)
    ):
        alerts.append(
            {
                "code": "capex_overrun",
                "severity": "warning",
                "message_en": f"Actual capex (₹{round_decimal(actual_capex, 2)}) exceeds 110% of planned capex (₹{round_decimal(planned_capex, 2)}).",
                "message_hi": f"वास्तविक पूंजी लागत (₹{round_decimal(actual_capex, 2)}) योजना से 10% से अधिक है।",
            }
        )
    if (
        actual_extra is not None
        and planned_extra is not None
        and planned_extra > _ZERO
        and actual_extra > (planned_extra * OPEX_OVERRUN_RATIO_THRESHOLD)
    ):
        alerts.append(
            {
                "code": "opex_overrun",
                "severity": "warning",
                "message_en": f"Actual annual extra cost (₹{round_decimal(actual_extra, 2)}) exceeds 110% of planned (₹{round_decimal(planned_extra, 2)}).",
                "message_hi": f"वास्तविक वार्षिक अतिरिक्त खर्च (₹{round_decimal(actual_extra, 2)}) योजना से 10% से अधिक है।",
            }
        )
    if this_overlap_row and this_overlap_row["overlap_deduplicated"]:
        alerts.append(
            {
                "code": "overlap_group_deduplication_applied",
                "severity": "info",
                "message_en": str(this_overlap_row["overlap_group_note"]),
                "message_hi": f"दोहरी गणना रोकने के लिए समूह '{this_overlap_row['overlap_group_normalized']}' की बचत संयुक्त योग में एक बार ही गिनी गई है।",
            }
        )
    if factor_changed:
        alerts.append(
            {
                "code": "factor_version_changed",
                "severity": "warning",
                "message_en": "Emission factor version on follow-up reading differs from frozen baseline; separate factor updates from physical savings.",
                "message_hi": "फॉलो-अप रीडिंग का उत्सर्जन कारक संस्करण आधार से अलग है; कारक परिवर्तन को भौतिक बचत से अलग देखें।",
            }
        )
    if non_comparable_count > 0:
        alerts.append(
            {
                "code": "non_comparable_reading",
                "severity": "info",
                "message_en": f"{non_comparable_count} reading(s) marked non-comparable; interpret variance with caution.",
                "message_hi": f"{non_comparable_count} रीडिंग अतुलनीय चिह्नित हैं; अंतर को सावधानी से जांचें।",
            }
        )
    if has_tariff_split and tot_tariff_effect_inr != _ZERO:
        alerts.append(
            {
                "code": "tariff_price_effect_separated",
                "severity": "info",
                "message_en": (
                    f"Tariff price effect (₹{round_decimal(tot_tariff_effect_inr, 2)}) is separated from "
                    f"physical energy savings at baseline tariff (₹{round_decimal(tot_physical_sav_inr, 2)})."
                ),
                "message_hi": (
                    f"टैरिफ मूल्य प्रभाव (₹{round_decimal(tot_tariff_effect_inr, 2)}) को आधार टैरिफ पर भौतिक "
                    f"ऊर्जा बचत (₹{round_decimal(tot_physical_sav_inr, 2)}) से अलग रखा गया है।"
                ),
            }
        )

    return {
        "implementation_id": item_dict["id"],
        "title": item_dict.get("title"),
        "status": item_dict.get("status"),
        "workflow_stage": map_to_workflow_stage(str(item_dict.get("status") or "")),
        "is_legacy_status": str(item_dict.get("status") or "") in LEGACY_STATUSES,
        "legacy_workflow_equivalents": LEGACY_WORKFLOW_EQUIVALENTS.get(str(item_dict.get("status") or "")),
        "is_forecast_frozen": has_frozen,
        "frozen_forecast": frozen if has_frozen else None,
        "overlap_group": item_dict.get("overlap_group"),
        "verification_tier": item_dict.get("verification_tier"),
        "evidence_document_ids": list(item_dict.get("evidence_document_ids_json") or item_dict.get("evidence_document_ids") or []),
        "planned_vs_actual_cost": {
            "planned_upfront_cost_inr": _dec_float(planned_capex, 2),
            "actual_upfront_cost_inr": _dec_float(actual_capex, 2),
            "upfront_cost_variance_inr": _dec_float(capex_var, 2),
            "planned_annual_extra_cost_inr": _dec_float(planned_extra, 2),
            "actual_annual_extra_cost_inr": _dec_float(actual_extra, 2),
            "extra_cost_variance_inr": _dec_float(extra_var, 2),
        },
        "forecast_vs_observed": {
            "forecast_monthly_kwh_saved": _dec_float(exp_monthly_kwh, 2),
            "forecast_annual_kwh_saved": _dec_float(exp_annual_kwh, 2),
            "observed_total_kwh_saved": _dec_float(tot_kwh, 2) if has_kwh_obs else None,
            "observed_monthly_kwh_saved_avg": _dec_float(obs_monthly_kwh_avg, 2) if obs_monthly_kwh_avg is not None else None,
            "observed_annualized_kwh_saved": _dec_float(annualized_kwh, 2) if annualized_kwh is not None else None,
            "kwh_variance_pct": _dec_float(kwh_var_total_pct, 2),
            "forecast_annual_savings_inr": _dec_float(exp_annual_sav_inr, 2),
            "observed_total_gross_savings_inr": _dec_float(tot_gross_sav_inr, 2) if has_sav_obs else None,
            "observed_total_operating_cost_inr": _dec_float(tot_op_cost_inr, 2),
            "observed_total_net_savings_inr": _dec_float(tot_net_sav_inr, 2) if tot_net_sav_inr is not None else None,
            "observed_annualized_net_savings_inr": _dec_float(annualized_net_sav_inr, 2) if annualized_net_sav_inr is not None else None,
            "financial_variance_pct": _dec_float(fin_var_pct, 2),
            "observed_total_tco2e_saved": _dec_float(tot_tco2e, 6) if has_tco2e_obs else None,
            "production_adjusted_avg_kwh_saved": _dec_float(prod_adj_avg_kwh, 2),
        },
        "tariff_vs_physical_separation": {
            "baseline_tariff_inr_per_kwh": _dec_float(baseline_tariff, 4),
            "physical_energy_savings_at_baseline_tariff_inr": _dec_float(tot_physical_sav_inr, 2) if (has_kwh_obs and baseline_tariff is not None) else None,
            "tariff_price_effect_inr": _dec_float(tot_tariff_effect_inr, 2) if has_tariff_split else None,
            "note": (
                "Tariff price effects are kept strictly separate from physical kWh energy reductions."
                if has_tariff_split
                else "Provide both frozen baseline tariff and reading tariff_inr_per_kwh to isolate tariff price effects."
            ),
        },
        "monthly_variance": monthly_variance,
        "cumulative_net_recovery_inr": _dec_float(cum_net_recovery, 2),
        "payback_progress_pct": _dec_float(payback_progress_pct, 2),
        "data_sufficiency": data_sufficiency,
        "data_sufficiency_reasons": suff_reasons,
        "underperformance_alerts": alerts,
        "joint_overlap_summary": overlap_summary,
    }


def get_implementation_impact_for_db(
    db: ORMSession,
    org_id: str,
    impl_id: str,
) -> Dict[str, Any]:
    """Compute measured impact & joint overlap summary for an ImplementationItem."""
    item = db.scalar(
        select(ImplementationItem).where(
            ImplementationItem.id == impl_id,
            ImplementationItem.org_id == org_id,
        )
    )
    if item is None:
        raise ImplementationError("Implementation item not found.", status_code=404, code="not_found")

    peers = list(
        db.scalars(
            select(ImplementationItem).where(
                ImplementationItem.org_id == org_id,
                ImplementationItem.facility_id == item.facility_id,
            )
        ).all()
    )

    def _as_dict(obj: ImplementationItem) -> Dict[str, Any]:
        return {
            "id": obj.id,
            "title": obj.title,
            "status": obj.status,
            "overlap_group": obj.overlap_group,
            "planned_upfront_cost_inr": obj.planned_upfront_cost_inr,
            "actual_upfront_cost_inr": obj.actual_upfront_cost_inr,
            "planned_annual_extra_cost_inr": obj.planned_annual_extra_cost_inr,
            "actual_annual_extra_cost_inr": obj.actual_annual_extra_cost_inr,
            "expected_monthly_kwh_saved": obj.expected_monthly_kwh_saved,
            "expected_annual_savings_inr": obj.expected_annual_savings_inr,
            "frozen_forecast_json": obj.frozen_forecast_json,
            "actual_readings_json": obj.actual_readings_json or [],
            "evidence_document_ids_json": obj.evidence_document_ids_json or [],
            "verification_tier": obj.verification_tier,
        }

    return compute_implementation_impact_core(
        _as_dict(item),
        peer_items=[_as_dict(p) for p in peers],
    )


def get_implementation_summary_for_cfo(
    db: ORMSession,
    org_id: str,
    *,
    facility_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Read-only summary helper importable by Carbon CFO (supplier owner/operator)."""
    stmt = select(ImplementationItem).where(ImplementationItem.org_id == org_id)
    if facility_id:
        stmt = stmt.where(ImplementationItem.facility_id == facility_id)
    items = list(db.scalars(stmt.order_by(ImplementationItem.created_at.desc())).all())
    impacts = [get_implementation_impact_for_db(db, org_id, i.id) for i in items]
    return {
        "count": len(impacts),
        "items": impacts,
    }
