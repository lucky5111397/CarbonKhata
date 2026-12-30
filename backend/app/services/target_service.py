"""Buyer reduction targets, exact feasibility evaluation, privacy stripping,
and supplier-controlled counterproposal workflow.

Uses exact ``Decimal`` arithmetic throughout and reuses Phase 1's
``optimizer_service.optimize_portfolio`` for all three solver comparisons
(``min_investment_for_target``, ``max_net_savings``, ``max_avoided_emissions``).

Privacy invariant: buyer-facing responses are built strictly from an explicit
allowlist and never expose supplier budgets, INR costs, tariffs, revenue,
margins, invoices, financing terms, raw evidence, internal portfolios,
``supplier_private_plan_json``, ``linked_scenario_id``, or
``supplier_private_note``.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, localcontext
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from sqlalchemy import or_, select
from sqlalchemy.orm import Session as ORMSession

from ..db.base import utc_now
from ..db.models import (
    ActivityRecord,
    BuyerRelationship,
    BuyerRelationshipStatus,
    BuyerTarget,
    BuyerTargetRevision,
    CalculationSnapshot,
    DuplicateStatus,
    Facility,
    ImplementationItem,
    MemberRole,
    Organisation,
    ReportingPeriod,
    UpgradeOption,
)
from ..security.audit import log_audit_event
from .emission_engine import UnitConversionError, normalize_to_base_unit, round_decimal, to_decimal
from .optimizer_service import optimize_portfolio

_ZERO = Decimal("0")
_ONE = Decimal("1")
_HUNDRED = Decimal("100")
_THOUSAND = Decimal("1000")

TARGET_METRICS: frozenset[str] = frozenset({"absolute_tco2e", "intensity_kg_per_unit"})
TARGET_STATUSES: frozenset[str] = frozenset(
    {
        "draft",
        "proposed",
        "accepted",
        "counter_proposed",
        "rejected",
        "in_progress",
        "achieved",
        "expired",
        "withdrawn",
    }
)
TERMINAL_TARGET_STATUSES: frozenset[str] = frozenset({"rejected", "achieved", "expired", "withdrawn"})
EXPIRABLE_TARGET_STATUSES: frozenset[str] = frozenset({"draft", "proposed", "counter_proposed"})

# Explicit actor/role transition matrix (excluding automatic system expiry).
# Note: proposed -> counter_proposed must go through submit_counterproposal()
# with explicit_approval=True.
TARGET_TRANSITION_MATRIX: Dict[str, Dict[str, Set[str]]] = {
    MemberRole.BUYER_REVIEWER.value: {
        "draft": {"proposed", "withdrawn"},
        "proposed": {"withdrawn"},
        "counter_proposed": {"accepted", "rejected", "withdrawn"},
    },
    MemberRole.OWNER.value: {
        "proposed": {"accepted", "rejected", "counter_proposed"},
        "accepted": {"in_progress", "achieved"},
        "in_progress": {"achieved"},
    },
}

# Strict allowlist for buyer-visible counterproposal projections.
COUNTER_PROJECTION_ALLOWED_FIELDS: frozenset[str] = frozenset(
    {
        "data_status",
        "feasibility_status",
        "metric",
        "scopes",
        "baseline_period_label",
        "baseline_tco2e",
        "required_reduction_tco2e",
        "target_limit_tco2e",
        "proposed_reduction_tco2e",
        "proposed_reduction_pct",
        "proposed_target_limit_tco2e",
        "remaining_gap_tco2e",
        "proposed_deadline_date",
        "proposed_target_period_label",
        "expected_output_qty",
        "expected_output_unit",
        "output_effect",
        "earliest_completion_date",
        "binding_constraints",
        "infeasible_reasons",
        "plans_coincide",
        "caveat_en",
        "caveat_hi",
        "supplier_message",
        "approved_at",
    }
)

# Forbidden key substrings stripped recursively from any buyer-facing dict.
_FORBIDDEN_KEY_TOKENS: tuple[str, ...] = (
    "budget",
    "inr",
    "cost",
    "tariff",
    "revenue",
    "margin",
    "invoice",
    "loan",
    "emi",
    "subsidy",
    "grant",
    "financing",
    "option",
    "portfolio",
    "scenario",
    "private",
    "capex",
    "opex",
    "payback",
    "npv",
    "irr",
    "saving",
    "funding",
    "investment",
    "evidence",
    "document",
    "raw_",
    "secret",
    "token",
    "password",
)

# Safe human labels for binding constraints (zero INR / cost figures).
_SAFE_CONSTRAINT_LABELS: Dict[str, str] = {
    "budget_inr": "capital_constraint",
    "exceeds_budget": "capital_constraint",
    "exceeds_lead_time": "implementation_lead_time",
    "past_deadline": "deadline_constraint",
    "lead_time_misses_deadline": "implementation_lead_time",
    "deadline_passed": "deadline_passed",
    "exceeds_baseline_kwh": "baseline_energy_limit",
    "exceeds_downtime_hours": "operational_downtime_limit",
    "exceeds_payback_ceiling": "internal_feasibility_threshold",
    "exceeds_production_impact_limit": "production_continuity_limit",
    "overlap_group": "mutually_overlapping_actions",
    "mutually_exclusive_group": "mutually_exclusive_actions",
    "unmet_dependency": "prerequisite_dependency",
    "portfolio_capacity_below_target": "available_technical_capacity",
    "missing_production": "missing_production_output",
    "production_unit_mismatch": "production_unit_mismatch",
    "partial_baseline_snapshot": "incomplete_baseline_snapshot",
    "missing_baseline_snapshot": "missing_baseline_snapshot",
    "scope_mismatch": "scope_boundary_mismatch",
    "missing_carbon_factor": "missing_emission_factor",
    "missing_inputs": "incomplete_technical_inputs",
    "resource_cap": "site_resource_capacity",
}

_FINANCIAL_TEXT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("currency_symbol", re.compile(r"₹")),
    ("currency_code", re.compile(r"(?i)\b(?:inr|rs\.?|rupees?)\b")),
    ("indian_amount", re.compile(r"(?i)\b\d+(?:\.\d+)?\s*(?:lakh|lakhs|crore|crores)\b")),
    ("private_term", re.compile(r"(?i)\b(?:budget|margin|revenue|invoice|tariff|loan|emi|subsidy|grant|capex|opex|payback|npv|irr|financing)\b")),
)


class TargetError(Exception):
    """Base domain error for target workflow operations."""

    def __init__(self, message: str, *, status_code: int = 422, code: str = "target_error") -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


class TargetTransitionError(TargetError):
    """Invalid lifecycle transition for the current state or role."""

    def __init__(self, message: str, *, status_code: int = 422, code: str = "invalid_transition") -> None:
        super().__init__(message, status_code=status_code, code=code)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _norm_unit(unit: Optional[str]) -> Optional[str]:
    if not unit:
        return None
    cleaned = re.sub(r"\s+", " ", str(unit).strip()).lower()
    return cleaned or None


def _norm_scopes(scopes: Sequence[Any] | None) -> List[str]:
    if not scopes:
        return ["1", "2"]
    out: Set[str] = set()
    for s in scopes:
        tok = str(s).strip().lower().replace("scope", "").strip()
        if tok in ("1", "2", "3"):
            out.add(tok)
    return sorted(out)


def _dec_str(val: Optional[Decimal], places: int = 6) -> Optional[str]:
    if val is None:
        return None
    return str(round_decimal(val, places))


def _dec_float(val: Optional[Decimal], places: int = 6) -> Optional[float]:
    if val is None:
        return None
    return float(round_decimal(val, places))


def _is_forbidden_key(key: str) -> bool:
    lk = key.strip().lower()
    return any(tok in lk for tok in _FORBIDDEN_KEY_TOKENS)


def _scrub_nested(value: Any, *, stripped: List[str], prefix: str = "") -> Any:
    if isinstance(value, dict):
        cleaned: Dict[str, Any] = {}
        for k, v in value.items():
            ks = str(k)
            full_k = f"{prefix}.{ks}" if prefix else ks
            if _is_forbidden_key(ks):
                stripped.append(full_k)
                continue
            cleaned[ks] = _scrub_nested(v, stripped=stripped, prefix=full_k)
        return cleaned
    if isinstance(value, list):
        return [_scrub_nested(item, stripped=stripped, prefix=prefix) for item in value]
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def contains_sensitive_financial_text(text: Optional[str]) -> List[str]:
    """Detect private financial terms inside supplier-typed counterproposal messages."""
    if not text:
        return []
    hits: List[str] = []
    for label, pat in _FINANCIAL_TEXT_PATTERNS:
        if pat.search(text):
            hits.append(label)
    return hits


def _sanitize_constraint_list_for_buyer(raw_constraints: Any) -> List[str]:
    if not isinstance(raw_constraints, list):
        return []
    out: List[str] = []
    seen: Set[str] = set()
    for item in raw_constraints:
        tok = str(item).strip()
        if not tok:
            continue
        safe = _SAFE_CONSTRAINT_LABELS.get(tok.split(":")[0], None)
        if safe is None:
            if any(bad in tok.lower() for bad in _FORBIDDEN_KEY_TOKENS):
                safe = "capital_constraint"
            else:
                safe = tok
        if safe not in seen:
            seen.add(safe)
            out.append(safe)
    return out


def sanitize_counter_projection_for_buyer(
    raw_projection: Optional[Dict[str, Any]],
    *,
    stripped_fields: Optional[List[str]] = None,
) -> Optional[Dict[str, Any]]:
    """Apply a strict allowlist and recursive forbidden-key strip for buyer visibility."""
    if not isinstance(raw_projection, dict):
        return None
    stripped = stripped_fields if stripped_fields is not None else []
    out: Dict[str, Any] = {}
    for key, val in raw_projection.items():
        ks = str(key)
        if ks not in COUNTER_PROJECTION_ALLOWED_FIELDS or _is_forbidden_key(ks):
            stripped.append(ks)
            continue
        if ks in ("binding_constraints", "infeasible_reasons"):
            out[ks] = _sanitize_constraint_list_for_buyer(val)
        elif ks == "output_effect" and isinstance(val, dict):
            safe_eff: Dict[str, Any] = {}
            for ek in ("has_production_impact", "downtime_hours", "note"):
                if ek in val and val[ek] is not None:
                    safe_eff[ek] = val[ek]
            out[ks] = safe_eff
        else:
            out[ks] = _scrub_nested(val, stripped=stripped, prefix=ks)
    return out


def _infer_snapshot_scopes(snap_dict: Dict[str, Any]) -> Optional[List[str]]:
    explicit = snap_dict.get("scopes_included")
    if isinstance(explicit, (list, tuple, set)) and len(explicit) > 0:
        return _norm_scopes(list(explicit))
    lines = snap_dict.get("line_lineage")
    if isinstance(lines, list) and len(lines) > 0:
        found = sorted(
            {
                str(ln.get("scope")).strip()
                for ln in lines
                if isinstance(ln, dict) and str(ln.get("scope") or "").strip() in ("1", "2", "3")
            }
        )
        if found:
            return found
    s1 = to_decimal(snap_dict.get("scope1_tco2e")) or _ZERO
    s2 = to_decimal(snap_dict.get("scope2_tco2e")) or _ZERO
    s3 = to_decimal(snap_dict.get("scope3_tco2e")) or _ZERO
    active: List[str] = []
    if s1 > _ZERO:
        active.append("1")
    if s2 > _ZERO:
        active.append("2")
    if s3 > _ZERO:
        active.append("3")
    return active if active else None


def _compute_baseline_for_scopes(snap_dict: Dict[str, Any], scopes: List[str]) -> Decimal:
    has_scope_breakdown = any(
        snap_dict.get(k) is not None for k in ("scope1_tco2e", "scope2_tco2e", "scope3_tco2e")
    )
    if not has_scope_breakdown:
        return to_decimal(snap_dict.get("total_tco2e")) or _ZERO
    total = _ZERO
    if "1" in scopes:
        total += to_decimal(snap_dict.get("scope1_tco2e")) or _ZERO
    if "2" in scopes:
        total += to_decimal(snap_dict.get("scope2_tco2e")) or _ZERO
    if "3" in scopes:
        total += to_decimal(snap_dict.get("scope3_tco2e")) or _ZERO
    return total


def _parse_date(val: Any) -> Optional[date]:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    text = str(val).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _compute_compare_months(start_d: Optional[date], end_d: Optional[date]) -> Tuple[int, str]:
    if start_d is None or end_d is None or end_d < start_d:
        return (12, "Annual 12-month horizon assumed (no complete target start/end dates provided).")
    days = (end_d - start_d).days + 1
    if 360 <= days <= 366:
        return (12, f"Matched full-year target period ({days} days -> 12 months).")
    whole_months = max(1, (end_d.year - start_d.year) * 12 + (end_d.month - start_d.month) + 1)
    return (
        whole_months,
        f"Target period covers {days} days (~{whole_months} month(s)); monthly electricity savings scaled to {whole_months} month(s).",
    )


def _extract_output_effect(opt_result: Dict[str, Any]) -> Dict[str, Any]:
    chosen = opt_result.get("chosen_actions") or []
    total_dt = Decimal("0")
    notes: List[str] = []
    has_impact = False
    for act in chosen:
        dt = to_decimal(act.get("downtime_hours")) or _ZERO
        total_dt += dt
        if dt > _ZERO:
            has_impact = True
        pi = act.get("production_impact")
        if pi:
            txt = str(pi).strip()
            if txt and txt.lower() not in ("none", "zero", "no impact"):
                has_impact = True
            notes.append(f"{act.get('name', act.get('id'))}: {txt}")
    return {
        "has_production_impact": has_impact,
        "downtime_hours": float(round_decimal(total_dt, 2)),
        "note": "; ".join(notes) if notes else "No downtime or production impact reported on selected actions.",
    }


def _extract_earliest_completion_date(
    opt_result: Dict[str, Any],
    ref_date: date,
) -> Optional[str]:
    chosen = opt_result.get("chosen_actions") or []
    if not chosen:
        return None
    max_lt = 0
    for act in chosen:
        lt = act.get("lead_time_days")
        if lt is not None:
            max_lt = max(max_lt, int(lt))
    return (ref_date + timedelta(days=max_lt)).isoformat()


def _collect_binding_constraints(
    *,
    budget_dec: Optional[Decimal],
    min_investment: Optional[Decimal],
    run_min_inv: Dict[str, Any],
    run_max_co2: Dict[str, Any],
    deadline_passed: bool,
    extra_reasons: Sequence[str],
) -> List[str]:
    constraints: List[str] = list(extra_reasons)
    if deadline_passed and "deadline_passed" not in constraints:
        constraints.append("deadline_passed")
    if (
        budget_dec is not None
        and min_investment is not None
        and min_investment > budget_dec
        and "budget_inr" not in constraints
    ):
        constraints.append("budget_inr")
    for res in (run_max_co2, run_min_inv):
        for rej in res.get("rejected_actions") or []:
            for rc in rej.get("reason_codes") or []:
                if rc not in ("not_selected_by_objective",) and rc not in constraints:
                    constraints.append(rc)
        sr = str(res.get("status_reason") or "").lower()
        if "mandatory" in sr and "is_mandatory" not in constraints:
            constraints.append("is_mandatory")
        if "overlap" in sr and "overlap_group" not in constraints:
            constraints.append("overlap_group")
        if "mutually exclusive" in sr and "mutually_exclusive_group" not in constraints:
            constraints.append("mutually_exclusive_group")
    return constraints


def _summarize_plan(label: str, opt_result: Dict[str, Any], ref_date: date) -> Dict[str, Any]:
    recomp = ((opt_result.get("verification") or {}).get("recomputed")) or {}
    sel_ids = sorted(opt_result.get("selected_option_ids") or [])
    avoided_raw = recomp.get("total_annual_avoided_tco2e")
    avoided_dec = to_decimal(avoided_raw) if avoided_raw is not None else None
    spent_dec = to_decimal(recomp.get("total_upfront_cost_inr")) or _ZERO
    net_dec = to_decimal(recomp.get("total_annual_net_savings_inr")) or _ZERO
    pb_dec = to_decimal(recomp.get("blended_payback_months")) if recomp.get("blended_payback_months") is not None else None
    return {
        "plan_key": label,
        "objective": opt_result.get("objective"),
        "solver_status": opt_result.get("solver_status"),
        "is_globally_optimal": bool(opt_result.get("is_globally_optimal")),
        "timed_out": bool(opt_result.get("timed_out")),
        "verifier_passed": bool(opt_result.get("verifier_passed")),
        "selected_option_ids": sel_ids,
        "selected_options": [
            {"id": o["id"], "name": o["name"], "upfront_cost_inr": o.get("upfront_cost_inr"), "annual_avoided_tco2e": o.get("annual_avoided_tco2e")}
            for o in (opt_result.get("chosen_actions") or [])
        ],
        "total_upfront_cost_inr": _dec_float(spent_dec, 2),
        "total_upfront_cost_inr_exact": str(spent_dec),
        "total_annual_net_savings_inr": _dec_float(net_dec, 2),
        "total_annual_net_savings_inr_exact": str(net_dec),
        "total_annual_avoided_tco2e": _dec_float(avoided_dec, 6) if avoided_dec is not None else None,
        "total_annual_avoided_tco2e_exact": str(avoided_dec) if avoided_dec is not None else None,
        "blended_payback_months": _dec_float(pb_dec, 1) if pb_dec is not None else None,
        "earliest_completion_date": _extract_earliest_completion_date(opt_result, ref_date),
        "output_effect": _extract_output_effect(opt_result),
        "status_reason": opt_result.get("status_reason"),
    }


# ---------------------------------------------------------------------------
# Pure Lifecycle Validation
# ---------------------------------------------------------------------------


def validate_target_transition(
    current_status: str,
    target_status: str,
    actor_role: str,
    *,
    expires_at: Optional[datetime] = None,
    now: Optional[datetime] = None,
) -> None:
    """Validate actor/role permission and state-machine edge for target transitions."""
    cur = (current_status or "").strip().lower()
    nxt = (target_status or "").strip().lower()
    role = (actor_role or "").strip().lower()

    if nxt not in TARGET_STATUSES:
        raise TargetTransitionError(f"Unsupported target status '{target_status}'.", status_code=422)
    if cur not in TARGET_STATUSES:
        raise TargetTransitionError(f"Invalid current target status '{current_status}'.", status_code=422)

    check_now = _ensure_utc(now) or utc_now()
    exp_utc = _ensure_utc(expires_at)
    if cur in EXPIRABLE_TARGET_STATUSES and exp_utc is not None and exp_utc <= check_now:
        if nxt != "expired":
            raise TargetTransitionError(
                "This target has expired and cannot accept further state transitions.",
                status_code=409,
                code="target_expired",
            )

    if cur in TERMINAL_TARGET_STATUSES:
        raise TargetTransitionError(
            f"Target in terminal status '{cur}' cannot transition to '{nxt}'.",
            status_code=409,
            code="terminal_status",
        )

    if role == MemberRole.OPERATOR.value:
        raise TargetTransitionError(
            "Operators have read-only access to targets and cannot change target status.",
            status_code=403,
            code="operator_read_only",
        )

    allowed_by_state = TARGET_TRANSITION_MATRIX.get(role)
    if not allowed_by_state:
        raise TargetTransitionError(
            f"Role '{role}' is not permitted to transition buyer targets.",
            status_code=403,
            code="forbidden_role",
        )

    allowed_next = allowed_by_state.get(cur, set())
    if nxt not in allowed_next:
        raise TargetTransitionError(
            f"Role '{role}' cannot transition target from '{cur}' to '{nxt}'.",
            status_code=403 if cur in ("draft", "proposed", "counter_proposed") and role in (MemberRole.OWNER.value, MemberRole.BUYER_REVIEWER.value) and nxt in ("accepted", "rejected", "withdrawn", "proposed") else 409,
            code="invalid_transition",
        )


# ---------------------------------------------------------------------------
# Pure Feasibility Evaluator (reuses Phase 1 exact B&B solver!)
# ---------------------------------------------------------------------------


def evaluate_target_feasibility_core(
    target_spec: Dict[str, Any],
    baseline_spec: Optional[Dict[str, Any]],
    option_dicts: Sequence[Dict[str, Any]],
    *,
    budget_inr: Any = None,
    default_tariff_inr: Any = None,
    electricity_factor_kg_per_kwh: Any = None,
    baseline_annual_kwh: Any = None,
    discount_rate: Any = Decimal("0.10"),
    lifetime_years: int = 10,
    reference_date: Optional[date] = None,
    max_nodes: int = 250_000,
    time_limit_ms: int = 1500,
) -> Dict[str, Any]:
    """Compute exact Decimal target feasibility with 3 solver comparisons.

    Never fabricates production output, never coerces unknown costs to 0, and
    never marks an infeasible target as feasible.
    """
    ref_date = reference_date or date.today()
    scopes = _norm_scopes(target_spec.get("scopes") or target_spec.get("scopes_json"))
    metric = str(target_spec.get("metric") or "absolute_tco2e").strip()
    reduction_pct = to_decimal(target_spec.get("reduction_pct"))
    target_start = _parse_date(target_spec.get("target_start_date"))
    target_end = _parse_date(target_spec.get("target_end_date"))
    deadline_d = _parse_date(target_spec.get("deadline_date"))
    expected_output_qty = to_decimal(target_spec.get("expected_output_qty"))
    expected_output_unit_raw = (str(target_spec.get("expected_output_unit") or "").strip()) or None
    expected_output_unit = _norm_unit(expected_output_unit_raw)
    budget_dec = to_decimal(budget_inr) if budget_inr is not None else None
    compare_months, period_match_note = _compute_compare_months(target_start, target_end)

    def _insufficient(reasons: List[str], msg_en: str, msg_hi: str, *, baseline_t: Optional[Decimal] = None) -> Dict[str, Any]:
        return {
            "feasibility_status": "insufficient_data",
            "is_feasible": False,
            "data_status": "projected_evaluation",
            "metric": metric,
            "scopes": scopes,
            "reduction_pct": _dec_float(reduction_pct, 4) if reduction_pct is not None else None,
            "baseline_period_label": (baseline_spec or {}).get("period_label"),
            "baseline_tco2e": _dec_float(baseline_t, 6) if baseline_t is not None else None,
            "baseline_tco2e_exact": str(baseline_t) if baseline_t is not None else None,
            "required_reduction_tco2e": None,
            "required_reduction_tco2e_exact": None,
            "target_limit_tco2e": None,
            "target_limit_tco2e_exact": None,
            "best_achievable_under_budget_tco2e": None,
            "best_achievable_under_budget_tco2e_exact": None,
            "remaining_gap_tco2e": None,
            "remaining_gap_tco2e_exact": None,
            "budget_inr": _dec_float(budget_dec, 2) if budget_dec is not None else None,
            "min_investment_inr": None,
            "min_investment_inr_exact": None,
            "additional_funding_needed_inr": None,
            "additional_funding_needed_inr_exact": None,
            "annual_net_savings_inr": None,
            "payback_months": None,
            "output_effect": {"has_production_impact": False, "downtime_hours": 0.0, "note": "Insufficient data to evaluate."},
            "earliest_completion_date": None,
            "binding_constraints": list(reasons),
            "infeasible_reasons": list(reasons),
            "best_feasible_alternative": None,
            "plans": {},
            "plans_coincide": False,
            "plans_coincide_explanation_en": None,
            "plans_coincide_explanation_hi": None,
            "period_match_note": period_match_note,
            "compare_months": compare_months,
            "reference_date": ref_date.isoformat(),
            "deadline_date": deadline_d.isoformat() if deadline_d else None,
            "summary_en": msg_en,
            "summary_hi": msg_hi,
        }

    if reduction_pct is None or reduction_pct <= _ZERO or reduction_pct > _HUNDRED:
        return _insufficient(
            ["invalid_reduction_pct"],
            "Reduction percentage must be strictly between 0 and 100.",
            "कटौती प्रतिशत 0 से अधिक और 100 के बीच होना चाहिए।",
        )

    if metric not in TARGET_METRICS:
        return _insufficient(
            ["unsupported_metric"],
            f"Unsupported target metric '{metric}'.",
            f"असमर्थित लक्ष्य मीट्रिक '{metric}'।",
        )

    if not baseline_spec:
        return _insufficient(
            ["missing_baseline_snapshot"],
            "No calculation snapshot exists for the baseline period; calculate and approve a baseline first.",
            "आधार अवधि के लिए कोई गणना स्नैपशॉट उपलब्ध नहीं है; पहले बेसलाइन गणना करें।",
        )

    if bool(baseline_spec.get("is_partial")):
        return _insufficient(
            ["partial_baseline_snapshot"],
            "Baseline snapshot is partial (missing factors or unresolved records exist); resolve data gaps before committing to a target.",
            "आधार स्नैपशॉट आंशिक है (फैक्टर अनुपस्थित या अनिर्णीत रिकॉर्ड मौजूद हैं); पहले डेटा की कमी दूर करें।",
        )

    # Check scope comparability against baseline lines when lineage is available
    inferred_scopes = _infer_snapshot_scopes(baseline_spec)
    baseline_tco2e = _compute_baseline_for_scopes(baseline_spec, scopes)
    if inferred_scopes is not None and baseline_spec.get("line_lineage"):
        missing_scopes = [sc for sc in scopes if sc not in inferred_scopes]
        if missing_scopes and baseline_tco2e <= _ZERO:
            return _insufficient(
                ["scope_mismatch"],
                f"Baseline snapshot does not cover requested scope(s): {', '.join(missing_scopes)}.",
                f"आधार स्नैपशॉट में अनुरोधित स्कोप उपलब्ध नहीं हैं: {', '.join(missing_scopes)}।",
            )
        if missing_scopes:
            scope_totals = {
                "1": to_decimal(baseline_spec.get("scope1_tco2e")) or _ZERO,
                "2": to_decimal(baseline_spec.get("scope2_tco2e")) or _ZERO,
                "3": to_decimal(baseline_spec.get("scope3_tco2e")) or _ZERO,
            }
            absent_zero = [sc for sc in missing_scopes if scope_totals[sc] <= _ZERO]
            if absent_zero:
                return _insufficient(
                    ["scope_mismatch"],
                    f"Baseline snapshot has no recorded emissions/coverage for requested scope(s): {', '.join(absent_zero)}.",
                    f"आधार स्नैपशॉट में अनुरोधित स्कोप का डेटा दर्ज नहीं है: {', '.join(absent_zero)}।",
                    baseline_t=baseline_tco2e,
                )

    if baseline_tco2e <= _ZERO:
        return _insufficient(
            ["non_positive_baseline"],
            "Baseline emissions for the selected scope(s) are zero or missing.",
            "चयनित स्कोप के लिए आधार उत्सर्जन शून्य या अनुपलब्ध है।",
            baseline_t=baseline_tco2e,
        )

    # Compute exact required reduction & target limit
    baseline_intensity_kg: Optional[Decimal] = None
    target_intensity_kg: Optional[Decimal] = None
    effective_baseline_t = baseline_tco2e

    if metric == "intensity_kg_per_unit":
        b_prod = to_decimal(baseline_spec.get("production_qty"))
        b_unit_raw = (str(baseline_spec.get("production_unit") or "").strip()) or None
        b_unit = _norm_unit(b_unit_raw)
        if b_prod is None or b_prod <= _ZERO or not b_unit:
            return _insufficient(
                ["missing_production"],
                "Intensity target cannot be converted to tCO2e because baseline production output or unit is missing.",
                "तीव्रता लक्ष्य को tCO2e में नहीं बदला जा सकता क्योंकि आधार उत्पादन मात्रा या इकाई उपलब्ध नहीं है।",
                baseline_t=baseline_tco2e,
            )
        if expected_output_qty is None or expected_output_qty <= _ZERO or not expected_output_unit:
            return _insufficient(
                ["missing_production"],
                "Intensity target cannot be converted to total tCO2e reduction without expected_output_qty and expected_output_unit (never invented).",
                "अपेक्षित उत्पादन मात्रा और इकाई के बिना तीव्रता लक्ष्य को कुल tCO2e कटौती में नहीं बदला जा सकता।",
                baseline_t=baseline_tco2e,
            )
        if b_unit != expected_output_unit:
            return _insufficient(
                ["production_unit_mismatch"],
                f"Expected output unit '{expected_output_unit_raw}' does not match baseline production unit '{b_unit_raw}'.",
                f"अपेक्षित उत्पादन इकाई '{expected_output_unit_raw}' आधार इकाई '{b_unit_raw}' से मेल नहीं खाती।",
                baseline_t=baseline_tco2e,
            )
        with localcontext() as ctx:
            ctx.prec = 40
            baseline_intensity_kg = (baseline_tco2e * _THOUSAND) / b_prod
            target_intensity_kg = baseline_intensity_kg * (_ONE - (reduction_pct / _HUNDRED))
            effective_baseline_t = (baseline_intensity_kg * expected_output_qty) / _THOUSAND
            target_limit_t = (target_intensity_kg * expected_output_qty) / _THOUSAND
            required_reduction_t = effective_baseline_t - target_limit_t
    else:
        with localcontext() as ctx:
            ctx.prec = 40
            required_reduction_t = (baseline_tco2e * reduction_pct) / _HUNDRED
            target_limit_t = baseline_tco2e - required_reduction_t

    # Handle deadline already passed cleanly
    deadline_passed = bool(deadline_d is not None and deadline_d < ref_date)
    max_lead_days: Optional[int] = None
    if deadline_d is not None and not deadline_passed:
        max_lead_days = (deadline_d - ref_date).days

    if deadline_passed:
        return {
            "feasibility_status": "infeasible",
            "is_feasible": False,
            "data_status": "projected_evaluation",
            "metric": metric,
            "scopes": scopes,
            "reduction_pct": _dec_float(reduction_pct, 4),
            "baseline_period_label": baseline_spec.get("period_label"),
            "baseline_tco2e": _dec_float(effective_baseline_t, 6),
            "baseline_tco2e_exact": str(effective_baseline_t),
            "baseline_intensity_kg_per_unit": _dec_float(baseline_intensity_kg, 6),
            "target_intensity_kg_per_unit": _dec_float(target_intensity_kg, 6),
            "required_reduction_tco2e": _dec_float(required_reduction_t, 6),
            "required_reduction_tco2e_exact": str(required_reduction_t),
            "target_limit_tco2e": _dec_float(target_limit_t, 6),
            "target_limit_tco2e_exact": str(target_limit_t),
            "best_achievable_under_budget_tco2e": 0.0,
            "best_achievable_under_budget_tco2e_exact": "0",
            "remaining_gap_tco2e": _dec_float(required_reduction_t, 6),
            "remaining_gap_tco2e_exact": str(required_reduction_t),
            "budget_inr": _dec_float(budget_dec, 2),
            "min_investment_inr": None,
            "min_investment_inr_exact": None,
            "additional_funding_needed_inr": None,
            "additional_funding_needed_inr_exact": None,
            "annual_net_savings_inr": 0.0,
            "payback_months": None,
            "output_effect": {"has_production_impact": False, "downtime_hours": 0.0, "note": "Deadline has already passed."},
            "earliest_completion_date": None,
            "binding_constraints": ["deadline_passed"],
            "infeasible_reasons": ["deadline_passed"],
            "best_feasible_alternative": None,
            "plans": {},
            "plans_coincide": False,
            "plans_coincide_explanation_en": None,
            "plans_coincide_explanation_hi": None,
            "period_match_note": period_match_note,
            "compare_months": compare_months,
            "reference_date": ref_date.isoformat(),
            "deadline_date": deadline_d.isoformat() if deadline_d else None,
            "summary_en": (
                f"Target deadline ({deadline_d.isoformat()}) has already passed relative to {ref_date.isoformat()}. "
                f"Required reduction {round_decimal(required_reduction_t, 2)} tCO2e remains unmet."
            ),
            "summary_hi": (
                f"लक्ष्य की अंतिम तिथि ({deadline_d.isoformat()}) {ref_date.isoformat()} की तुलना में निकल चुकी है। "
                f"आवश्यक कटौती {round_decimal(required_reduction_t, 2)} tCO2e अधूरी है।"
            ),
        }

    # Check if electricity options exist without factor
    elec_factor_dec = to_decimal(electricity_factor_kg_per_kwh)
    has_elec_option = any(
        (o.get("monthly_kwh_saved") is not None or o.get("monthly_savings_series") is not None)
        and o.get("electricity_factor_kg_per_kwh") is None
        and not bool(o.get("is_tariff_shift_only"))
        for o in option_dicts
    )
    if has_elec_option and elec_factor_dec is None and len(option_dicts) > 0:
        return _insufficient(
            ["missing_carbon_factor"],
            "Grid electricity emission factor is required to evaluate electricity-saving options against a carbon target.",
            "बिजली-बचत विकल्पों के कार्बन प्रभाव के लिए ग्रिड उत्सर्जन कारक आवश्यक है।",
            baseline_t=effective_baseline_t,
        )

    common_kwargs: Dict[str, Any] = {
        "default_tariff_inr": default_tariff_inr,
        "electricity_factor_kg_per_kwh": electricity_factor_kg_per_kwh,
        "baseline_annual_kwh": baseline_annual_kwh,
        "compare_months": compare_months,
        "discount_rate": discount_rate,
        "lifetime_years": lifetime_years,
        "max_lead_time_days": max_lead_days,
        "max_deadline_date": deadline_d,
        "reference_date": ref_date,
        "max_nodes": max_nodes,
        "time_limit_ms": time_limit_ms,
        "include_checklists": False,
    }

    # 3 exact solver runs reusing Phase 1 optimizer_service.optimize_portfolio!
    run_min_inv = optimize_portfolio(
        option_dicts,
        budget_inr=None,
        planning_mode="target_constraint",
        objective="min_investment_for_target",
        target_tco2e_reduction=str(required_reduction_t),
        **common_kwargs,
    )
    run_max_net = optimize_portfolio(
        option_dicts,
        budget_inr=str(budget_dec) if budget_dec is not None else None,
        planning_mode="fixed_budget" if budget_dec is not None else "target_constraint",
        objective="max_net_savings",
        target_tco2e_reduction=None,
        **common_kwargs,
    )
    run_max_co2 = optimize_portfolio(
        option_dicts,
        budget_inr=str(budget_dec) if budget_dec is not None else None,
        planning_mode="fixed_budget" if budget_dec is not None else "target_constraint",
        objective="max_avoided_emissions",
        target_tco2e_reduction=None,
        **common_kwargs,
    )

    plan_min_inv = _summarize_plan("min_investment_for_target", run_min_inv, ref_date)
    plan_max_net = _summarize_plan("max_net_savings", run_max_net, ref_date)
    plan_max_co2 = _summarize_plan("max_avoided_emissions", run_max_co2, ref_date)

    # Extract exact Decimal metrics
    min_recomp = ((run_min_inv.get("verification") or {}).get("recomputed")) or {}
    co2_recomp = ((run_max_co2.get("verification") or {}).get("recomputed")) or {}
    net_recomp = ((run_max_net.get("verification") or {}).get("recomputed")) or {}

    best_co2_raw = co2_recomp.get("total_annual_avoided_tco2e")
    best_achievable_dec = to_decimal(best_co2_raw) if best_co2_raw is not None else _ZERO
    gap_dec = max(_ZERO, required_reduction_t - best_achievable_dec)

    unconstrained_target_met = run_min_inv.get("solver_status") == "optimal"
    min_inv_dec: Optional[Decimal] = None
    additional_funding_dec: Optional[Decimal] = None
    if unconstrained_target_met:
        min_inv_dec = to_decimal(min_recomp.get("total_upfront_cost_inr")) or _ZERO
        if budget_dec is not None:
            additional_funding_dec = max(_ZERO, min_inv_dec - budget_dec)
        else:
            additional_funding_dec = _ZERO

    any_timed_out = any(
        r.get("timed_out") or r.get("solver_status") == "timed_out"
        for r in (run_min_inv, run_max_net, run_max_co2)
    )
    any_missing = (
        run_min_inv.get("solver_status") == "missing_data"
        or (co2_recomp.get("missing_carbon_count", 0) > 0 and len(run_max_co2.get("selected_option_ids") or []) > 0)
    )

    infeasible_reasons: List[str] = []
    if any_timed_out:
        feasibility_status = "timed_out"
        is_feasible = False
        infeasible_reasons.append("solver_timed_out")
    elif any_missing:
        feasibility_status = "insufficient_data"
        is_feasible = False
        infeasible_reasons.append("missing_inputs_or_carbon_factor")
    elif unconstrained_target_met and (budget_dec is None or (min_inv_dec is not None and min_inv_dec <= budget_dec)):
        # Double-check exact target attainment under budget
        if gap_dec <= _ZERO or (
            min_inv_dec is not None
            and budget_dec is not None
            and min_inv_dec <= budget_dec
            and bool(run_min_inv.get("is_globally_optimal"))
        ):
            feasibility_status = "feasible"
            is_feasible = True
            gap_dec = _ZERO
        else:
            feasibility_status = "infeasible"
            is_feasible = False
            infeasible_reasons.append("budget_inr")
    else:
        feasibility_status = "infeasible"
        is_feasible = False
        if not unconstrained_target_met:
            infeasible_reasons.append("portfolio_capacity_below_target")
        elif budget_dec is not None and min_inv_dec is not None and min_inv_dec > budget_dec:
            infeasible_reasons.append("budget_inr")

    binding_constraints = _collect_binding_constraints(
        budget_dec=budget_dec,
        min_investment=min_inv_dec,
        run_min_inv=run_min_inv,
        run_max_co2=run_max_co2,
        deadline_passed=False,
        extra_reasons=infeasible_reasons,
    )

    # Primary headline plan metrics: min_investment_for_target when feasible, else best_feasible (max_avoided_emissions)
    headline_result = run_min_inv if is_feasible else run_max_co2
    headline_recomp = min_recomp if is_feasible else co2_recomp
    annual_net_savings_dec = to_decimal(headline_recomp.get("total_annual_net_savings_inr")) or _ZERO
    payback_dec = (
        to_decimal(headline_recomp.get("blended_payback_months"))
        if headline_recomp.get("blended_payback_months") is not None
        else None
    )

    # Check if the 3 solver plans coincide on the exact same subset
    s1 = tuple(plan_min_inv["selected_option_ids"])
    s2 = tuple(plan_max_net["selected_option_ids"])
    s3 = tuple(plan_max_co2["selected_option_ids"])
    plans_coincide = (s1 == s2 == s3) and len(s1) > 0
    coincide_en: Optional[str] = None
    coincide_hi: Optional[str] = None
    if plans_coincide:
        coincide_en = (
            "All three plans (minimum investment, maximum net savings, and maximum avoided emissions) "
            f"select the exact same subset ({', '.join(s1)}). Under the current candidate options, budget, "
            "and constraints, no alternative subset offers a lower cost, higher savings, or higher carbon reduction."
        )
        coincide_hi = (
            "तीनों योजनाएँ (न्यूनतम निवेश, अधिकतम शुद्ध बचत, और अधिकतम उत्सर्जन कटौती) "
            f"समान विकल्प समूह ({', '.join(s1)}) चुनती हैं। वर्तमान विकल्पों, बजट और शर्तों में "
            "कोई अन्य विकल्प इससे कम लागत, अधिक बचत या अधिक कटौती नहीं देता।"
        )

    best_alt_pct: Optional[Decimal] = None
    if effective_baseline_t > _ZERO:
        with localcontext() as ctx:
            ctx.prec = 40
            best_alt_pct = (best_achievable_dec / effective_baseline_t) * _HUNDRED

    best_feasible_alternative = {
        "achievable_reduction_tco2e": _dec_float(best_achievable_dec, 6),
        "achievable_reduction_tco2e_exact": str(best_achievable_dec),
        "achievable_reduction_pct": _dec_float(best_alt_pct, 4) if best_alt_pct is not None else None,
        "projected_target_limit_tco2e": _dec_float(effective_baseline_t - best_achievable_dec, 6),
        "remaining_gap_tco2e": _dec_float(gap_dec, 6),
        "upfront_cost_inr": plan_max_co2["total_upfront_cost_inr"],
        "annual_net_savings_inr": plan_max_co2["total_annual_net_savings_inr"],
        "payback_months": plan_max_co2["blended_payback_months"],
        "earliest_completion_date": plan_max_co2["earliest_completion_date"],
        "selected_option_ids": plan_max_co2["selected_option_ids"],
        "data_status": "projected",
    }

    if is_feasible:
        summary_en = (
            f"Target feasible (projected): baseline {round_decimal(effective_baseline_t, 2)} tCO2e, "
            f"required reduction {round_decimal(required_reduction_t, 2)} tCO2e ({round_decimal(reduction_pct, 2)}%), "
            f"target limit {round_decimal(target_limit_t, 2)} tCO2e. "
            f"Minimum investment needed is ₹{round_decimal(min_inv_dec or _ZERO, 2)}."
        )
        summary_hi = (
            f"लक्ष्य संभव (अनुमानित): आधार {round_decimal(effective_baseline_t, 2)} tCO2e, "
            f"आवश्यक कटौती {round_decimal(required_reduction_t, 2)} tCO2e ({round_decimal(reduction_pct, 2)}%), "
            f"लक्ष्य सीमा {round_decimal(target_limit_t, 2)} tCO2e। "
            f"न्यूनतम आवश्यक निवेश ₹{round_decimal(min_inv_dec or _ZERO, 2)}।"
        )
    elif feasibility_status == "timed_out":
        summary_en = (
            "Exact solver timed out before proving feasibility. "
            "Do not treat this target as feasible until re-run with a smaller option set or higher limit."
        )
        summary_hi = "सटीक सॉल्वर समय सीमा में व्यवहार्यता सिद्ध नहीं कर सका। इसे संभव न मानें।"
    elif feasibility_status == "insufficient_data":
        summary_en = (
            "Insufficient data to prove feasibility against the requested target. "
            "Resolve missing inputs or emission factors first."
        )
        summary_hi = "अनुरोधित लक्ष्य की व्यवहार्यता सिद्ध करने हेतु डेटा अपर्याप्त है।"
    else:
        summary_en = (
            f"Target NOT feasible under current constraints: baseline {round_decimal(effective_baseline_t, 2)} tCO2e, "
            f"required reduction {round_decimal(required_reduction_t, 2)} tCO2e (limit {round_decimal(target_limit_t, 2)} tCO2e). "
            f"Best achievable is {round_decimal(best_achievable_dec, 2)} tCO2e — remaining gap {round_decimal(gap_dec, 2)} tCO2e."
        )
        summary_hi = (
            f"वर्तमान शर्तों में लक्ष्य संभव नहीं है: आधार {round_decimal(effective_baseline_t, 2)} tCO2e, "
            f"आवश्यक कटौती {round_decimal(required_reduction_t, 2)} tCO2e (सीमा {round_decimal(target_limit_t, 2)} tCO2e)। "
            f"सर्वोत्तम संभव कटौती {round_decimal(best_achievable_dec, 2)} tCO2e — शेष अंतर {round_decimal(gap_dec, 2)} tCO2e।"
        )

    return {
        "feasibility_status": feasibility_status,
        "is_feasible": is_feasible,
        "data_status": "projected_evaluation",
        "metric": metric,
        "scopes": scopes,
        "reduction_pct": _dec_float(reduction_pct, 4),
        "baseline_period_label": baseline_spec.get("period_label"),
        "baseline_tco2e": _dec_float(effective_baseline_t, 6),
        "baseline_tco2e_exact": str(effective_baseline_t),
        "baseline_intensity_kg_per_unit": _dec_float(baseline_intensity_kg, 6),
        "target_intensity_kg_per_unit": _dec_float(target_intensity_kg, 6),
        "required_reduction_tco2e": _dec_float(required_reduction_t, 6),
        "required_reduction_tco2e_exact": str(required_reduction_t),
        "target_limit_tco2e": _dec_float(target_limit_t, 6),
        "target_limit_tco2e_exact": str(target_limit_t),
        "best_achievable_under_budget_tco2e": _dec_float(best_achievable_dec, 6),
        "best_achievable_under_budget_tco2e_exact": str(best_achievable_dec),
        "remaining_gap_tco2e": _dec_float(gap_dec, 6),
        "remaining_gap_tco2e_exact": str(gap_dec),
        "budget_inr": _dec_float(budget_dec, 2),
        "min_investment_inr": _dec_float(min_inv_dec, 2) if min_inv_dec is not None else None,
        "min_investment_inr_exact": str(min_inv_dec) if min_inv_dec is not None else None,
        "additional_funding_needed_inr": _dec_float(additional_funding_dec, 2) if additional_funding_dec is not None else None,
        "additional_funding_needed_inr_exact": str(additional_funding_dec) if additional_funding_dec is not None else None,
        "annual_net_savings_inr": _dec_float(annual_net_savings_dec, 2),
        "annual_net_savings_inr_exact": str(annual_net_savings_dec),
        "payback_months": _dec_float(payback_dec, 1) if payback_dec is not None else None,
        "output_effect": _extract_output_effect(headline_result),
        "earliest_completion_date": _extract_earliest_completion_date(headline_result, ref_date),
        "binding_constraints": binding_constraints,
        "infeasible_reasons": infeasible_reasons,
        "best_feasible_alternative": best_feasible_alternative,
        "plans": {
            "min_investment_for_target": plan_min_inv,
            "max_net_savings": plan_max_net,
            "max_avoided_emissions": plan_max_co2,
        },
        "plans_coincide": plans_coincide,
        "plans_coincide_explanation_en": coincide_en,
        "plans_coincide_explanation_hi": coincide_hi,
        "period_match_note": period_match_note,
        "compare_months": compare_months,
        "reference_date": ref_date.isoformat(),
        "deadline_date": deadline_d.isoformat() if deadline_d else None,
        "summary_en": summary_en,
        "summary_hi": summary_hi,
    }


def build_counterproposal_preview(
    evaluation: Dict[str, Any],
    *,
    target_dict: Dict[str, Any],
    proposed_reduction_pct: Optional[float] = None,
    proposed_deadline_date: Optional[date] = None,
    proposed_target_period_label: Optional[str] = None,
    supplier_message: Optional[str] = None,
) -> Dict[str, Any]:
    """Build strict buyer-allowlisted counterproposal preview stripping private fields."""
    best_alt = evaluation.get("best_feasible_alternative") or {}
    baseline_t = to_decimal(evaluation.get("baseline_tco2e_exact") or evaluation.get("baseline_tco2e"))
    default_prop_red = to_decimal(best_alt.get("achievable_reduction_tco2e_exact") or best_alt.get("achievable_reduction_tco2e"))

    prop_pct_dec = to_decimal(proposed_reduction_pct) if proposed_reduction_pct is not None else None
    if prop_pct_dec is not None and baseline_t is not None and baseline_t > _ZERO:
        with localcontext() as ctx:
            ctx.prec = 40
            prop_red_dec = (baseline_t * prop_pct_dec) / _HUNDRED
            prop_limit_dec = baseline_t - prop_red_dec
    elif default_prop_red is not None and baseline_t is not None and baseline_t > _ZERO:
        prop_red_dec = default_prop_red
        prop_limit_dec = baseline_t - default_prop_red
        with localcontext() as ctx:
            ctx.prec = 40
            prop_pct_dec = (default_prop_red / baseline_t) * _HUNDRED
    else:
        prop_red_dec = None
        prop_limit_dec = None

    req_red_dec = to_decimal(evaluation.get("required_reduction_tco2e_exact") or evaluation.get("required_reduction_tco2e"))
    gap_dec: Optional[Decimal] = None
    if req_red_dec is not None and prop_red_dec is not None:
        gap_dec = max(_ZERO, req_red_dec - prop_red_dec)

    raw_for_buyer = {
        **evaluation,
        "data_status": "projected_counterproposal",
        "proposed_reduction_tco2e": _dec_float(prop_red_dec, 6) if prop_red_dec is not None else None,
        "proposed_reduction_pct": _dec_float(prop_pct_dec, 4) if prop_pct_dec is not None else None,
        "proposed_target_limit_tco2e": _dec_float(prop_limit_dec, 6) if prop_limit_dec is not None else None,
        "remaining_gap_tco2e": _dec_float(gap_dec, 6) if gap_dec is not None else evaluation.get("remaining_gap_tco2e"),
        "proposed_deadline_date": (
            proposed_deadline_date.isoformat()
            if proposed_deadline_date
            else target_dict.get("deadline_date")
        ),
        "proposed_target_period_label": proposed_target_period_label or target_dict.get("target_period_label"),
        "expected_output_qty": target_dict.get("expected_output_qty"),
        "expected_output_unit": target_dict.get("expected_output_unit"),
        "supplier_message": (supplier_message or "").strip() or None,
        "caveat_en": (
            "Projected counterproposal prepared by supplier. Actual reductions depend on implementation "
            "and measured evidence; projected plans alone do not mark a target achieved."
        ),
        "caveat_hi": (
            "आपूर्तिकर्ता द्वारा तैयार अनुमानित प्रति-प्रस्ताव। वास्तविक कटौती कार्यान्वयन और मापे गए "
            "साक्ष्य पर निर्भर करेगी; केवल अनुमानित योजना से लक्ष्य प्राप्त नहीं माना जाता।"
        ),
    }

    stripped_fields: List[str] = []
    buyer_preview = sanitize_counter_projection_for_buyer(raw_for_buyer, stripped_fields=stripped_fields) or {}

    warnings: List[str] = []
    msg_hits = contains_sensitive_financial_text(supplier_message)
    if msg_hits:
        warnings.append(
            f"supplier_message contains potentially sensitive financial terms ({', '.join(msg_hits)}); "
            "remove INR, budget, tariff, margin, invoice, or financing details before approving."
        )

    return {
        "buyer_visible_preview": buyer_preview,
        "stripped_private_fields": sorted(set(stripped_fields)),
        "warnings": warnings,
        "explicit_approval_required": True,
        "note": (
            "Nothing has been sent to the buyer yet. Review buyer_visible_preview carefully and submit "
            "POST /api/targets/{id}/counter with explicit_approval=true to send."
        ),
    }


# ---------------------------------------------------------------------------
# Serialization (strict buyer vs supplier separation)
# ---------------------------------------------------------------------------


def serialize_target_for_buyer(
    target: BuyerTarget,
    *,
    supplier_org_name: Optional[str] = None,
    facility_name: Optional[str] = None,
    baseline_period_label: Optional[str] = None,
) -> Dict[str, Any]:
    """Serialize target strictly for buyers — NEVER includes private supplier fields."""
    return {
        "id": target.id,
        "supplier_org_id": target.supplier_org_id,
        "supplier_org_name": supplier_org_name,
        "buyer_org_id": target.buyer_org_id,
        "buyer_relationship_id": target.buyer_relationship_id,
        "facility_id": target.facility_id,
        "facility_name": facility_name,
        "baseline_period_id": target.baseline_period_id,
        "baseline_period_label": baseline_period_label,
        "title": target.title,
        "target_period_label": target.target_period_label,
        "target_start_date": target.target_start_date.isoformat() if target.target_start_date else None,
        "target_end_date": target.target_end_date.isoformat() if target.target_end_date else None,
        "scopes": list(target.scopes_json or []),
        "metric": target.metric,
        "reduction_pct": float(target.reduction_pct),
        "deadline_date": target.deadline_date.isoformat() if target.deadline_date else None,
        "measurement_method": target.measurement_method,
        "production_requirement_note": target.production_requirement_note,
        "expected_output_qty": float(target.expected_output_qty) if target.expected_output_qty is not None else None,
        "expected_output_unit": target.expected_output_unit,
        "status": target.status,
        "current_revision": target.current_revision,
        "proposed_by_role": target.proposed_by_role,
        "expires_at": target.expires_at.isoformat() if target.expires_at else None,
        "accepted_at": target.accepted_at.isoformat() if target.accepted_at else None,
        "achieved_at": target.achieved_at.isoformat() if target.achieved_at else None,
        "shared_counter_projection": sanitize_counter_projection_for_buyer(target.shared_counter_projection_json),
        "linked_passport_id": target.linked_passport_id,
        "version": target.version,
        "created_at": target.created_at.isoformat() if target.created_at else None,
        "updated_at": target.updated_at.isoformat() if target.updated_at else None,
    }


def serialize_target_for_supplier(
    target: BuyerTarget,
    *,
    buyer_label: Optional[str] = None,
    facility_name: Optional[str] = None,
    baseline_period_label: Optional[str] = None,
    include_private: bool = True,
) -> Dict[str, Any]:
    """Serialize target for supplier owner (full) or operator (read-only, private plan stripped)."""
    data = serialize_target_for_buyer(
        target,
        supplier_org_name=None,
        facility_name=facility_name,
        baseline_period_label=baseline_period_label,
    )
    data.pop("supplier_org_name", None)
    data["buyer_label"] = buyer_label
    if include_private:
        data["supplier_private_plan_json"] = target.supplier_private_plan_json
        data["linked_scenario_id"] = target.linked_scenario_id
    return data


def serialize_revision_for_buyer(rev: BuyerTargetRevision) -> Dict[str, Any]:
    payload = dict(rev.buyer_visible_payload_json or {})
    if isinstance(payload.get("shared_counter_projection"), dict):
        payload["shared_counter_projection"] = sanitize_counter_projection_for_buyer(
            payload["shared_counter_projection"]
        )
    # Double-check no private keys slipped into revision snapshot
    stripped: List[str] = []
    safe_payload = _scrub_nested(payload, stripped=stripped)
    return {
        "id": rev.id,
        "target_id": rev.target_id,
        "revision": rev.revision,
        "status_at_revision": rev.status_at_revision,
        "actor_role": rev.actor_role,
        "buyer_visible_payload": safe_payload,
        "change_reason": rev.change_reason,
        "created_at": rev.created_at.isoformat() if rev.created_at else None,
    }


def serialize_revision_for_supplier(
    rev: BuyerTargetRevision,
    *,
    include_private: bool = True,
) -> Dict[str, Any]:
    out = {
        "id": rev.id,
        "target_id": rev.target_id,
        "revision": rev.revision,
        "status_at_revision": rev.status_at_revision,
        "actor_role": rev.actor_role,
        "actor_user_id": rev.actor_user_id,
        "buyer_visible_payload": rev.buyer_visible_payload_json or {},
        "change_reason": rev.change_reason,
        "created_at": rev.created_at.isoformat() if rev.created_at else None,
    }
    if include_private:
        out["supplier_private_note"] = rev.supplier_private_note
    return out


# ---------------------------------------------------------------------------
# DB Helpers: Expiry, Revision Writing, Baseline & Option Loaders, Evidence
# ---------------------------------------------------------------------------


def maybe_expire_target(db: ORMSession, target: BuyerTarget, *, now: Optional[datetime] = None) -> bool:
    """Automatically transition expired pending targets to ``expired`` with revision & audit."""
    check_now = _ensure_utc(now) or utc_now()
    exp_utc = _ensure_utc(target.expires_at)
    if target.status not in EXPIRABLE_TARGET_STATUSES or exp_utc is None or exp_utc > check_now:
        return False

    target.status = "expired"
    target.current_revision += 1
    target.version += 1
    record_target_revision(
        db,
        target,
        actor_role="system",
        actor_user_id=None,
        change_reason="Target expired automatically after expires_at timestamp.",
    )
    log_audit_event(
        db,
        action="target.expired",
        entity_type="buyer_target",
        entity_id=target.id,
        org_id=target.supplier_org_id,
        facility_id=target.facility_id,
        actor_user_id=None,
        summary_safe="Buyer target automatically marked expired after expiry timestamp.",
        metadata={"revision": target.current_revision},
    )
    db.flush()
    return True


def record_target_revision(
    db: ORMSession,
    target: BuyerTarget,
    *,
    actor_role: str,
    actor_user_id: Optional[str],
    supplier_private_note: Optional[str] = None,
    change_reason: Optional[str] = None,
) -> BuyerTargetRevision:
    """Persist an immutable BuyerTargetRevision row for the target's current state."""
    buyer_payload = serialize_target_for_buyer(target)
    rev = BuyerTargetRevision(
        target_id=target.id,
        revision=target.current_revision,
        status_at_revision=target.status,
        actor_role=actor_role,
        actor_user_id=actor_user_id,
        buyer_visible_payload_json=buyer_payload,
        supplier_private_note=supplier_private_note,
        change_reason=change_reason,
    )
    db.add(rev)
    db.flush()
    return rev


def _load_baseline_spec(db: ORMSession, target: BuyerTarget) -> Optional[Dict[str, Any]]:
    period = db.get(ReportingPeriod, target.baseline_period_id)
    if period is None:
        return None
    snap = db.scalar(
        select(CalculationSnapshot)
        .where(
            CalculationSnapshot.org_id == target.supplier_org_id,
            CalculationSnapshot.period_id == period.id,
        )
        .order_by(CalculationSnapshot.computed_at.desc())
        .limit(1)
    )
    if snap is None:
        return None
    bd = snap.breakdown_json or {}
    return {
        "snapshot_id": snap.id,
        "period_id": period.id,
        "period_label": period.label,
        "facility_id": period.facility_id,
        "start_date": period.start_date.isoformat(),
        "end_date": period.end_date.isoformat(),
        "scope1_tco2e": str(snap.scope1_tco2e),
        "scope2_tco2e": str(snap.scope2_tco2e),
        "scope3_tco2e": str(snap.scope3_tco2e),
        "total_tco2e": str(snap.total_tco2e),
        "production_qty": str(period.production_quantity) if period.production_quantity is not None else None,
        "production_unit": period.production_unit,
        "is_partial": bool(snap.is_partial),
        "line_lineage": list(bd.get("line_lineage") or []),
    }


def _load_supplier_options(db: ORMSession, org_id: str, facility_id: str) -> List[Dict[str, Any]]:
    rows = list(
        db.scalars(
            select(UpgradeOption)
            .where(
                UpgradeOption.org_id == org_id,
                or_(UpgradeOption.facility_id == facility_id, UpgradeOption.facility_id.is_(None)),
            )
            .order_by(UpgradeOption.created_at.asc())
        ).all()
    )
    out: List[Dict[str, Any]] = []
    for opt in rows:
        series = None
        if isinstance(opt.monthly_savings_json, list):
            series = opt.monthly_savings_json
        elif isinstance(opt.monthly_savings_json, dict) and isinstance(opt.monthly_savings_json.get("series"), list):
            series = opt.monthly_savings_json["series"]
        out.append(
            {
                "id": opt.id,
                "name": opt.name,
                "category": opt.category,
                "action_type": opt.action_type,
                "description": opt.description or "",
                "upfront_cost_inr": str(opt.upfront_cost_inr) if opt.upfront_cost_inr is not None else None,
                "annual_extra_cost_inr": str(opt.annual_extra_cost_inr),
                "monthly_kwh_saved": str(opt.monthly_kwh_saved) if opt.monthly_kwh_saved is not None else None,
                "monthly_savings_series": series,
                "tariff_inr_per_kwh": str(opt.tariff_inr_per_kwh) if opt.tariff_inr_per_kwh is not None else None,
                "lifetime_years": opt.lifetime_years,
                "depends_on": opt.depends_on_json or [],
                "mutually_exclusive_group": opt.mutually_exclusive_group,
                "overlap_group": opt.overlap_group,
                "compatibility_group": opt.compatibility_group,
                "is_zero_investment_candidate": bool(opt.is_zero_investment_candidate),
                "is_mandatory": bool(opt.is_mandatory),
                "lead_time_days": opt.lead_time_days,
                "deadline_date": opt.deadline_date.isoformat() if opt.deadline_date else None,
                "downtime_hours": str(opt.downtime_hours) if opt.downtime_hours is not None else None,
                "production_impact_note": opt.production_impact_note,
                "resource_caps_json": opt.resource_caps_json,
                "avoided_fuel_json": opt.avoided_fuel_json,
                "avoided_material_json": opt.avoided_material_json,
                "payback_ceiling_months": str(opt.payback_ceiling_months) if opt.payback_ceiling_months is not None else None,
                "is_tariff_shift_only": bool(opt.is_tariff_shift_only),
                "is_demo": opt.is_demo,
            }
        )
    return out


def _derive_baseline_annual_kwh_for_period(db: ORMSession, org_id: str, period_id: str) -> Optional[Decimal]:
    recs = list(
        db.scalars(
            select(ActivityRecord).where(
                ActivityRecord.org_id == org_id,
                ActivityRecord.period_id == period_id,
                ActivityRecord.record_kind == "electricity",
                ActivityRecord.duplicate_status.notin_(
                    [
                        DuplicateStatus.EXCLUDED.value,
                        DuplicateStatus.EXACT_DUPLICATE.value,
                        DuplicateStatus.CONFLICT.value,
                    ]
                ),
            )
        ).all()
    )
    total = _ZERO
    found = False
    for r in recs:
        if r.normalised_quantity is not None and (r.normalised_unit or "").lower() == "kwh":
            total += Decimal(str(r.normalised_quantity))
            found = True
        elif r.quantity is not None and r.original_unit:
            try:
                nq, nu = normalize_to_base_unit(Decimal(str(r.quantity)), r.original_unit)
                if nu.lower() == "kwh":
                    total += nq
                    found = True
            except UnitConversionError:
                continue
    return total if found else None


def evaluate_target_for_supplier(
    db: ORMSession,
    target: BuyerTarget,
    *,
    budget_inr: Optional[Any] = None,
    electricity_tariff_inr_per_kwh: Optional[Any] = None,
    electricity_factor_kg_per_kwh: Optional[Any] = None,
    discount_rate: Any = Decimal("0.10"),
    lifetime_years: int = 10,
    reference_date: Optional[date] = None,
    persist_private: bool = True,
    actor_user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Run supplier-private feasibility evaluation on a BuyerTarget (DB-backed)."""
    org = db.get(Organisation, target.supplier_org_id)
    eff_budget = budget_inr
    if eff_budget is None and org is not None and org.available_budget_inr is not None:
        eff_budget = str(org.available_budget_inr)
    eff_tariff = electricity_tariff_inr_per_kwh
    if eff_tariff is None and org is not None and org.electricity_tariff_inr is not None:
        eff_tariff = str(org.electricity_tariff_inr)

    baseline_spec = _load_baseline_spec(db, target)
    option_dicts = _load_supplier_options(db, target.supplier_org_id, target.facility_id)
    baseline_kwh = _derive_baseline_annual_kwh_for_period(db, target.supplier_org_id, target.baseline_period_id)

    target_spec = {
        "scopes_json": target.scopes_json,
        "metric": target.metric,
        "reduction_pct": str(target.reduction_pct),
        "target_start_date": target.target_start_date,
        "target_end_date": target.target_end_date,
        "deadline_date": target.deadline_date,
        "expected_output_qty": str(target.expected_output_qty) if target.expected_output_qty is not None else None,
        "expected_output_unit": target.expected_output_unit,
    }

    result = evaluate_target_feasibility_core(
        target_spec,
        baseline_spec,
        option_dicts,
        budget_inr=eff_budget,
        default_tariff_inr=eff_tariff,
        electricity_factor_kg_per_kwh=electricity_factor_kg_per_kwh,
        baseline_annual_kwh=str(baseline_kwh) if baseline_kwh is not None else None,
        discount_rate=discount_rate,
        lifetime_years=lifetime_years,
        reference_date=reference_date,
    )
    result["target_id"] = target.id
    result["evaluated_at"] = utc_now().isoformat()
    result["is_private_supplier_only"] = True

    if persist_private:
        target.supplier_private_plan_json = result
        target.version += 1
        if actor_user_id:
            log_audit_event(
                db,
                action="target.evaluated_private",
                entity_type="buyer_target",
                entity_id=target.id,
                org_id=target.supplier_org_id,
                facility_id=target.facility_id,
                actor_user_id=actor_user_id,
                summary_safe=f"Private supplier feasibility evaluation completed ({result['feasibility_status']}).",
                metadata={"feasibility_status": result["feasibility_status"]},
            )
        db.flush()

    return result


def verify_measured_target_achievement(
    db: ORMSession,
    target: BuyerTarget,
    *,
    evidence_snapshot_id: Optional[str] = None,
    evidence_period_id: Optional[str] = None,
    evidence_implementation_ids: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Verify measured evidence before permitting a target to transition to ``achieved``.

    A projected scenario/plan alone can NEVER satisfy this check.
    """
    baseline_spec = _load_baseline_spec(db, target)
    if not baseline_spec:
        raise TargetError(
            "Cannot mark target achieved without a baseline calculation snapshot.",
            status_code=422,
            code="missing_baseline_snapshot",
        )

    scopes = _norm_scopes(target.scopes_json)
    baseline_t = _compute_baseline_for_scopes(baseline_spec, scopes)
    reduction_pct = Decimal(str(target.reduction_pct))
    if baseline_t <= _ZERO:
        raise TargetError(
            "Cannot verify target achievement against a zero baseline.",
            status_code=422,
            code="non_positive_baseline",
        )

    with localcontext() as ctx:
        ctx.prec = 40
        required_reduction_t = (baseline_t * reduction_pct) / _HUNDRED
        target_limit_t = baseline_t - required_reduction_t

    # Path 1: Non-partial measured calculation snapshot for the target period
    snap: Optional[CalculationSnapshot] = None
    if evidence_snapshot_id:
        snap = db.scalar(
            select(CalculationSnapshot).where(
                CalculationSnapshot.id == evidence_snapshot_id,
                CalculationSnapshot.org_id == target.supplier_org_id,
                CalculationSnapshot.facility_id == target.facility_id,
            )
        )
        if snap is None:
            raise TargetError("Referenced evidence snapshot not found for this facility.", status_code=404)
    elif evidence_period_id:
        snap = db.scalar(
            select(CalculationSnapshot)
            .where(
                CalculationSnapshot.org_id == target.supplier_org_id,
                CalculationSnapshot.facility_id == target.facility_id,
                CalculationSnapshot.period_id == evidence_period_id,
            )
            .order_by(CalculationSnapshot.computed_at.desc())
            .limit(1)
        )
        if snap is None:
            raise TargetError("No calculation snapshot found for the specified evidence period.", status_code=422)

    if snap is not None:
        if snap.period_id == target.baseline_period_id or snap.id == baseline_spec.get("snapshot_id"):
            raise TargetError(
                "Evidence snapshot must come from a post-baseline measured period, not the baseline itself.",
                status_code=422,
                code="baseline_not_evidence",
            )
        if snap.is_partial:
            raise TargetError(
                "Partial snapshots cannot verify target achievement; resolve missing factors or conflicts first.",
                status_code=422,
                code="partial_evidence_snapshot",
            )
        ev_recs = list(
            db.scalars(
                select(ActivityRecord).where(
                    ActivityRecord.org_id == target.supplier_org_id,
                    ActivityRecord.period_id == snap.period_id,
                    ActivityRecord.duplicate_status.notin_(
                        [
                            DuplicateStatus.EXCLUDED.value,
                            DuplicateStatus.EXACT_DUPLICATE.value,
                            DuplicateStatus.CONFLICT.value,
                        ]
                    ),
                )
            ).all()
        )
        if not ev_recs:
            raise TargetError(
                "Evidence snapshot period has no included measured activity records.",
                status_code=422,
                code="no_measured_records",
            )
        if all((r.estimation_status or "").lower() in ("estimated", "unknown") for r in ev_recs):
            raise TargetError(
                "Only estimated/unknown records exist in the evidence period; measured evidence is required to mark achieved.",
                status_code=422,
                code="estimated_only_not_measured",
            )

        ev_period = db.get(ReportingPeriod, snap.period_id)
        snap_dict = {
            "scope1_tco2e": str(snap.scope1_tco2e),
            "scope2_tco2e": str(snap.scope2_tco2e),
            "scope3_tco2e": str(snap.scope3_tco2e),
            "total_tco2e": str(snap.total_tco2e),
        }
        actual_t = _compute_baseline_for_scopes(snap_dict, scopes)

        if target.metric == "intensity_kg_per_unit":
            b_prod = to_decimal(baseline_spec.get("production_qty"))
            b_unit = _norm_unit(baseline_spec.get("production_unit"))
            c_prod = Decimal(str(ev_period.production_quantity)) if (ev_period and ev_period.production_quantity is not None) else None
            c_unit = _norm_unit(ev_period.production_unit if ev_period else None)
            if not b_prod or b_prod <= _ZERO or not b_unit or not c_prod or c_prod <= _ZERO or b_unit != c_unit:
                raise TargetError(
                    "Compatible production output is required on both baseline and evidence periods to verify an intensity target.",
                    status_code=422,
                    code="missing_production",
                )
            with localcontext() as ctx:
                ctx.prec = 40
                b_int = (baseline_t * _THOUSAND) / b_prod
                target_int = b_int * (_ONE - reduction_pct / _HUNDRED)
                c_int = (actual_t * _THOUSAND) / c_prod
            if c_int > target_int:
                raise TargetError(
                    f"Measured intensity ({round_decimal(c_int, 4)} kg/{c_unit}) does not meet target intensity ({round_decimal(target_int, 4)} kg/{c_unit}).",
                    status_code=422,
                    code="target_not_met",
                )
            return {
                "basis": "measured_period_snapshot",
                "snapshot_id": snap.id,
                "period_id": snap.period_id,
                "measured_intensity_kg_per_unit": str(round_decimal(c_int, 6)),
                "target_intensity_kg_per_unit": str(round_decimal(target_int, 6)),
            }

        if actual_t > target_limit_t:
            raise TargetError(
                f"Measured emissions ({round_decimal(actual_t, 4)} tCO2e) exceed target limit ({round_decimal(target_limit_t, 4)} tCO2e).",
                status_code=422,
                code="target_not_met",
            )
        return {
            "basis": "measured_period_snapshot",
            "snapshot_id": snap.id,
            "period_id": snap.period_id,
            "measured_tco2e": str(round_decimal(actual_t, 6)),
            "target_limit_tco2e": str(round_decimal(target_limit_t, 6)),
        }

    # Path 2: Measured implementation readings (deduplicated by overlap_group!)
    impl_stmt = select(ImplementationItem).where(
        ImplementationItem.org_id == target.supplier_org_id,
        ImplementationItem.facility_id == target.facility_id,
    )
    if evidence_implementation_ids:
        impl_stmt = impl_stmt.where(ImplementationItem.id.in_(list(evidence_implementation_ids)))
    else:
        impl_stmt = impl_stmt.where(ImplementationItem.target_id == target.id)
    impl_items = list(db.scalars(impl_stmt).all())

    from .implementation_service import deduplicate_overlap_groups

    entries: List[Dict[str, Any]] = []
    for item in impl_items:
        measured_t = _ZERO
        has_measured = False
        for rd in item.actual_readings_json or []:
            if not isinstance(rd, dict):
                continue
            ds = str(rd.get("data_status") or "").lower()
            tier = str(rd.get("verification_tier") or item.verification_tier or "self_reported").lower()
            if ds != "measured" or tier == "estimated":
                continue
            mt = to_decimal(rd.get("measured_tco2e_saved"))
            if mt is not None and mt >= _ZERO:
                measured_t += mt
                has_measured = True
        if has_measured:
            entries.append(
                {
                    "implementation_id": item.id,
                    "title": item.title,
                    "overlap_group": item.overlap_group,
                    "verification_tier": item.verification_tier or "self_reported",
                    "measured_tco2e_saved": measured_t,
                }
            )

    if not entries:
        raise TargetError(
            "Projected plans alone cannot mark a target achieved; provide a non-partial measured period snapshot "
            "or measured implementation readings (non-estimated) meeting the target reduction.",
            status_code=422,
            code="achieved_requires_measured_evidence",
        )

    dedup = deduplicate_overlap_groups(entries, metric_key="measured_tco2e_saved")
    total_measured_t = Decimal(dedup["joint_total_exact"])
    if total_measured_t < required_reduction_t:
        raise TargetError(
            f"Deduplicated measured implementation savings ({round_decimal(total_measured_t, 4)} tCO2e) "
            f"are below required target reduction ({round_decimal(required_reduction_t, 4)} tCO2e).",
            status_code=422,
            code="target_not_met",
        )
    return {
        "basis": "measured_implementation_readings",
        "deduplicated_measured_tco2e_saved": str(round_decimal(total_measured_t, 6)),
        "required_reduction_tco2e": str(round_decimal(required_reduction_t, 6)),
        "counted_implementation_ids": [e["implementation_id"] for e in dedup["items"] if e["counted_in_joint_total"]],
    }


def load_target_context_labels(db: ORMSession, target: BuyerTarget) -> Dict[str, Optional[str]]:
    sup = db.get(Organisation, target.supplier_org_id)
    fac = db.get(Facility, target.facility_id)
    per = db.get(ReportingPeriod, target.baseline_period_id)
    rel = db.get(BuyerRelationship, target.buyer_relationship_id) if target.buyer_relationship_id else None
    return {
        "supplier_org_name": sup.name if sup else None,
        "facility_name": fac.name if fac else None,
        "baseline_period_label": per.label if per else None,
        "buyer_label": rel.buyer_label if rel else None,
    }


def get_approved_relationship_for_buyer_target(
    db: ORMSession,
    rel_id: str,
    *,
    supplier_org_id: str,
    buyer_org_ids: Set[str],
    accepted_rel_ids: Set[str],
) -> BuyerRelationship:
    rel = db.get(BuyerRelationship, rel_id)
    if rel is None:
        raise TargetError("Buyer relationship not found.", status_code=404, code="relationship_not_found")
    if rel.supplier_org_id != supplier_org_id:
        raise TargetError("Buyer relationship does not belong to the target supplier.", status_code=403)
    if rel.status != BuyerRelationshipStatus.APPROVED.value:
        raise TargetError(
            "An approved buyer-supplier relationship is required to create or access targets.",
            status_code=403,
            code="relationship_not_approved",
        )
    if rel.buyer_org_id not in buyer_org_ids and rel.id not in accepted_rel_ids:
        raise TargetError("You are not authorised for this buyer-supplier relationship.", status_code=403)
    return rel


def get_buyer_target_summary_for_cfo(
    db: ORMSession,
    *,
    org_id: str,
    role: str,
    target_id: Optional[str] = None,
    approved_rel_ids: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    """Read-only summary helper importable by Carbon CFO (role-scoped & privacy-safe)."""
    if role == MemberRole.BUYER_REVIEWER.value:
        if not approved_rel_ids:
            return {"targets": [], "count": 0}
        stmt = select(BuyerTarget).where(BuyerTarget.buyer_relationship_id.in_(approved_rel_ids))
        if target_id:
            stmt = stmt.where(BuyerTarget.id == target_id)
        rows = list(db.scalars(stmt.order_by(BuyerTarget.updated_at.desc())).all())
        out = []
        for t in rows:
            maybe_expire_target(db, t)
            labels = load_target_context_labels(db, t)
            out.append(
                serialize_target_for_buyer(
                    t,
                    supplier_org_name=labels["supplier_org_name"],
                    facility_name=labels["facility_name"],
                    baseline_period_label=labels["baseline_period_label"],
                )
            )
        return {"targets": out, "count": len(out)}

    stmt = select(BuyerTarget).where(BuyerTarget.supplier_org_id == org_id)
    if target_id:
        stmt = stmt.where(BuyerTarget.id == target_id)
    rows = list(db.scalars(stmt.order_by(BuyerTarget.updated_at.desc())).all())
    include_priv = role == MemberRole.OWNER.value
    out = []
    for t in rows:
        maybe_expire_target(db, t)
        labels = load_target_context_labels(db, t)
        out.append(
            serialize_target_for_supplier(
                t,
                buyer_label=labels["buyer_label"],
                facility_name=labels["facility_name"],
                baseline_period_label=labels["baseline_period_label"],
                include_private=include_priv,
            )
        )
    return {"targets": out, "count": len(out)}
