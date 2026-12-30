"""Buyer report strict allowlist builder, report lifecycle state machine,
multi-facility buyer rollup, and formula-safe CSV/JSON exporters.
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .emission_engine import round_decimal, to_decimal
from .ledger_service import export_rows_to_csv

_ZERO = Decimal("0")

BUYER_REPORT_DISCLAIMER = (
    "Illustrative/supplier-reported estimate; not regulatory compliance or external assurance."
)

# Exact 20 allowed fields on any buyer-facing payload or export
BUYER_ALLOWED_FIELDS: frozenset[str] = frozenset(
    {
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

# Defense-in-depth denylist for nested keys inside buyer summaries
_FORBIDDEN_KEY_SUBSTRINGS: Tuple[str, ...] = (
    "invoice",
    "issuer",
    "raw_doc",
    "raw_text",
    "excerpt",
    "private_note",
    "contact",
    "email",
    "phone",
    "price",
    "cost",
    "inr",
    "rupee",
    "tariff",
    "budget",
    "upgrade",
    "recommend",
    "capex",
    "opex",
    "payback",
    "roi",
    "npv",
    "irr",
    "password",
    "token",
    "secret",
    "account",
    "consumer",
    "bill_number",
    "document_number",
)

REPORT_STATUSES: frozenset[str] = frozenset(
    {
        "draft",
        "review_required",
        "ready_for_approval",
        "approved",
        "shared",
        "withdrawn",
        "superseded",
    }
)

REPORT_TRANSITIONS: Dict[str, frozenset[str]] = {
    "draft": frozenset({"review_required", "ready_for_approval", "withdrawn"}),
    "review_required": frozenset({"draft", "ready_for_approval", "withdrawn"}),
    "ready_for_approval": frozenset({"draft", "review_required", "approved", "withdrawn"}),
    "approved": frozenset({"shared", "review_required", "withdrawn", "superseded"}),
    "shared": frozenset({"review_required", "withdrawn", "superseded"}),
    "withdrawn": frozenset({"draft"}),
    "superseded": frozenset(),
}

_OWNER_ONLY_TARGETS = frozenset({"approved", "shared", "withdrawn", "superseded"})
_GATE_CHECK_TARGETS = frozenset({"ready_for_approval", "approved", "shared"})


class ReportTransitionError(ValueError):
    def __init__(self, current_status: str, target_status: str, reasons: List[str]) -> None:
        self.current_status = current_status
        self.target_status = target_status
        self.reasons = reasons
        super().__init__(
            f"Invalid report transition {current_status!r} -> {target_status!r}: {'; '.join(reasons)}"
        )


def _normalize_key_for_forbidden_check(key: Any) -> str:
    """Normalize snake/camel/Pascal/hyphenated keys so variants cannot evade the check."""
    import re

    text = str(key).strip()
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", text)
    text = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", text)
    text = re.sub(r"[^0-9A-Za-z]+", "_", text).strip("_").lower()
    return text


def _assert_no_forbidden_keys(obj: Any, path: str = "") -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            kl = _normalize_key_for_forbidden_check(k)
            compact = kl.replace("_", "")
            for pat in _FORBIDDEN_KEY_SUBSTRINGS:
                pnorm = _normalize_key_for_forbidden_check(pat)
                if pat in kl or pnorm in kl or pnorm.replace("_", "") in compact:
                    raise ValueError(f"Forbidden private key {k!r} detected at {path or 'root'}.")
            _assert_no_forbidden_keys(v, f"{path}.{k}" if path else str(k))
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            _assert_no_forbidden_keys(item, f"{path}[{i}]")


def _sanitize_factor_versions(raw_factors: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    safe: List[Dict[str, Any]] = []
    for f in raw_factors or []:
        if not isinstance(f, dict):
            continue
        safe.append(
            {
                "code": str(f.get("code") or ""),
                "activity": str(f.get("activity") or ""),
                "scope": f.get("scope"),
                "unit": str(f.get("unit") or ""),
                "year": f.get("year"),
                "value": str(f.get("value") or ""),
                "version_tag": str(f.get("version_tag") or ""),
                "geography": str(f.get("geography") or ""),
                "is_illustrative": bool(f.get("is_illustrative", False)),
                "source_citation": str(f.get("source_citation") or ""),
                "source_url": f.get("source_url") or None,
            }
        )
    return safe


def _build_inclusions_summary(inclusions: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    counts: Counter[str] = Counter()
    scope_counts: Counter[str] = Counter()
    for item in inclusions or []:
        if not isinstance(item, dict):
            continue
        act = str(item.get("activity") or "unspecified").strip().lower()
        counts[act] += 1
        sc = item.get("scope")
        if sc in (1, 2, 3):
            scope_counts[f"scope{sc}"] += 1
    return {
        "total_included_lines": sum(counts.values()),
        "by_activity": dict(sorted(counts.items())),
        "by_scope": dict(sorted(scope_counts.items())),
    }


def _build_exclusions_summary(exclusions: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    counts: Counter[str] = Counter()
    for item in exclusions or []:
        if not isinstance(item, dict):
            continue
        reason = str(item.get("reason") or "excluded").strip().lower()
        counts[reason] += 1
    return {
        "total_excluded_lines": sum(counts.values()),
        "by_reason": dict(sorted(counts.items())),
    }


def filter_buyer_allowlist(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Enforces exact buyer allowlist and rejects any nested forbidden private key."""
    filtered = {k: payload[k] for k in BUYER_ALLOWED_FIELDS if k in payload}
    filtered["disclaimer"] = BUYER_REPORT_DISCLAIMER
    _assert_no_forbidden_keys(filtered)
    return filtered


def build_buyer_report_payload(
    *,
    facility_label: str,
    period_label: str,
    calculation_result: Dict[str, Any],
    report_revision: int = 1,
    approval_date: Optional[str] = None,
    methodology: str = "Emissions calculated from recorded activity and applicable emission factors",
    boundary_note: Optional[str] = None,
    is_demo: bool = False,
    coverage_status: Optional[str] = None,
) -> Dict[str, Any]:
    """Builds a strictly allowlisted buyer-facing report payload.

    Excludes invoice numbers, issuer names, raw documents, excerpts, private
    notes, contacts, prices, rupee amounts, tariffs, budgets, upgrade
    recommendations, and internal commercial IDs.
    """
    is_partial = bool(calculation_result.get("is_partial", False))
    cov_status = coverage_status or ("partial" if is_partial else "complete")

    inclusions = calculation_result.get("inclusions") or []
    exclusions = calculation_result.get("exclusions") or []
    factor_versions = calculation_result.get("factor_versions_used") or calculation_result.get("factor_versions") or []

    payload: Dict[str, Any] = {
        "facility_label": str(facility_label or "").strip(),
        "period_label": str(period_label or "").strip(),
        "coverage_status": str(cov_status),
        "is_partial": is_partial,
        "scope1_tco2e": calculation_result.get("scope1_tco2e"),
        "scope2_tco2e": calculation_result.get("scope2_tco2e"),
        "scope3_tco2e": calculation_result.get("scope3_tco2e"),
        "total_tco2e": calculation_result.get("total_tco2e"),
        "intensity_per_unit": calculation_result.get("intensity_per_unit"),
        "production_unit": calculation_result.get("production_unit"),
        "methodology": str(methodology),
        "factor_versions": _sanitize_factor_versions(factor_versions),
        "exclusion_count": len(exclusions) if exclusions else int(calculation_result.get("exclusion_count") or 0),
        "inclusions_summary": _build_inclusions_summary(inclusions),
        "exclusions_summary": _build_exclusions_summary(exclusions),
        "approval_date": approval_date,
        "report_revision": int(report_revision),
        "boundary_note": (boundary_note or "Operational control boundary as reported by supplier.").strip(),
        "is_demo": bool(is_demo),
        "disclaimer": BUYER_REPORT_DISCLAIMER,
    }
    return filter_buyer_allowlist(payload)


def validate_report_transition(
    current_status: str,
    target_status: str,
    *,
    actor_role: str,
    has_conflicts: bool = False,
    missing_required_count: int = 0,
    missing_factor_count: int = 0,
    is_explicit_owner_approval: bool = False,
    is_explicit_share_action: bool = False,
) -> Dict[str, Any]:
    """Validates lifecycle transitions and approval/share governance gates."""
    cur = (current_status or "").strip().lower()
    tgt = (target_status or "").strip().lower()
    role = (actor_role or "").strip().lower()

    reasons: List[str] = []
    if cur not in REPORT_STATUSES:
        reasons.append(f"Unknown current status {current_status!r}.")
    if tgt not in REPORT_STATUSES:
        reasons.append(f"Unknown target status {target_status!r}.")
    if reasons:
        raise ReportTransitionError(cur, tgt, reasons)

    allowed_targets = REPORT_TRANSITIONS.get(cur, frozenset())
    if tgt not in allowed_targets:
        reasons.append(f"Transition from {cur!r} to {tgt!r} is not permitted.")

    if tgt in _OWNER_ONLY_TARGETS and role != "owner":
        reasons.append(f"Only an organisation owner can transition a report to {tgt!r}.")

    if cur == "withdrawn" and tgt == "draft" and role != "owner":
        reasons.append("Only an organisation owner can reopen a withdrawn report as a new draft.")

    if tgt == "approved" and not is_explicit_owner_approval:
        reasons.append("Explicit owner approval confirmation is required to approve a report.")

    if tgt == "shared" and (cur != "approved" or not is_explicit_share_action):
        reasons.append("Sharing requires an approved report and an explicit separate share action.")

    if tgt in _GATE_CHECK_TARGETS:
        if has_conflicts:
            reasons.append("Unresolved duplicate/quantity conflicts block approval and sharing.")
        if missing_required_count > 0:
            reasons.append(f"{missing_required_count} blank/missing required reading(s) block approval and sharing.")
        if missing_factor_count > 0:
            reasons.append(f"{missing_factor_count} missing emission factor(s) block approval and sharing.")

    if reasons:
        raise ReportTransitionError(cur, tgt, reasons)

    return {
        "valid": True,
        "previous_status": cur,
        "new_status": tgt,
        "actor_role": role,
    }


def build_multi_facility_buyer_rollup(
    shared_reports: Sequence[Dict[str, Any]],
    *,
    expected_facility_labels: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Aggregates allowlisted shared buyer reports across facilities safely.

    - Deduplicates by (facility_label, period_label), keeping highest report_revision.
    - Discloses missing facilities & overlapping reporting boundaries.
    - Never sums incompatible production units.
    - Never labels facility totals as buyer-specific allocated footprint.
    """
    deduped: Dict[Tuple[str, str], Dict[str, Any]] = {}
    superseded_skipped = 0
    boundary_conflicts: List[Dict[str, Any]] = []
    seen_boundaries: Dict[Tuple[str, str], str] = {}

    for raw in shared_reports:
        rep = filter_buyer_allowlist(raw)
        fac = str(rep.get("facility_label") or "").strip()
        per = str(rep.get("period_label") or "").strip()
        rev = int(rep.get("report_revision") or 1)
        b_note = str(rep.get("boundary_note") or "").strip()
        key = (fac.lower(), per.lower())

        if key in seen_boundaries and seen_boundaries[key] != b_note:
            boundary_conflicts.append(
                {
                    "facility_label": fac,
                    "period_label": per,
                    "boundary_a": seen_boundaries[key],
                    "boundary_b": b_note,
                }
            )
        seen_boundaries[key] = b_note

        if key not in deduped:
            deduped[key] = rep
        else:
            existing_rev = int(deduped[key].get("report_revision") or 1)
            if rev > existing_rev:
                deduped[key] = rep
                superseded_skipped += 1
            else:
                superseded_skipped += 1

    included = list(deduped.values())
    s1_total = _ZERO
    s2_total = _ZERO
    s3_total = _ZERO
    grand_total = _ZERO
    units: set[str] = set()
    partial_count = 0
    facility_labels_present: set[str] = set()
    periods_present: set[str] = set()

    for rep in included:
        s1_total += to_decimal(rep.get("scope1_tco2e")) or _ZERO
        s2_total += to_decimal(rep.get("scope2_tco2e")) or _ZERO
        s3_total += to_decimal(rep.get("scope3_tco2e")) or _ZERO
        grand_total += to_decimal(rep.get("total_tco2e")) or _ZERO
        if rep.get("is_partial"):
            partial_count += 1
        pu = (rep.get("production_unit") or "").strip().lower()
        if pu:
            units.add(pu)
        if rep.get("facility_label"):
            facility_labels_present.add(str(rep["facility_label"]))
        if rep.get("period_label"):
            periods_present.add(str(rep["period_label"]))

    expected_set = {f.strip() for f in (expected_facility_labels or []) if f and f.strip()}
    missing_facilities = sorted(
        f for f in expected_set if f.lower() not in {p.lower() for p in facility_labels_present}
    )

    overlapping_boundaries: List[str] = []
    if boundary_conflicts:
        overlapping_boundaries.append(
            "Multiple revisions for the same facility and period reported different boundary notes."
        )
    if len(periods_present) > 1:
        overlapping_boundaries.append(
            f"Rollup spans multiple reporting periods ({', '.join(sorted(periods_present))}); confirm periods do not overlap before comparing totals."
        )

    unit_warning: Optional[str] = None
    if len(units) > 1:
        unit_warning = (
            f"Incompatible production units across facilities ({', '.join(sorted(units))}); "
            "emission intensities are not summed or combined."
        )

    return {
        "included_report_count": len(included),
        "deduplicated_revisions_skipped": superseded_skipped,
        "facilities_included": sorted(facility_labels_present),
        "missing_facilities": missing_facilities,
        "periods_included": sorted(periods_present),
        "partial_report_count": partial_count,
        "scope1_tco2e": float(round_decimal(s1_total, 2)),
        "scope2_tco2e": float(round_decimal(s2_total, 2)),
        "scope3_tco2e": float(round_decimal(s3_total, 2)),
        "total_tco2e": float(round_decimal(grand_total, 2)),
        "combined_intensity_per_unit": None,
        "production_unit": next(iter(units)) if len(units) == 1 else None,
        "unit_compatibility_warning": unit_warning,
        "overlapping_boundaries": overlapping_boundaries,
        "boundary_conflicts": boundary_conflicts,
        "allocation_note": "Facility-level supplier totals only; not buyer-specific allocated footprint.",
        "disclaimer": BUYER_REPORT_DISCLAIMER,
        "reports": included,
    }


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def format_report_json(
    payload: Dict[str, Any],
    *,
    generated_at: Optional[str] = None,
    is_buyer_view: bool = True,
) -> str:
    """Exports report JSON with generation date separated from reporting period."""
    body = filter_buyer_allowlist(payload) if is_buyer_view else dict(payload)
    envelope = {
        "generated_at": generated_at or _now_iso(),
        "reporting_period": body.get("period_label") or body.get("period"),
        "report": body,
    }
    return json.dumps(envelope, indent=2, ensure_ascii=False, default=str)


def format_report_csv(
    payload: Dict[str, Any],
    *,
    generated_at: Optional[str] = None,
    is_buyer_view: bool = True,
) -> str:
    """Exports report CSV with formula-injection neutralization and separated metadata."""
    body = filter_buyer_allowlist(payload) if is_buyer_view else dict(payload)
    gen_ts = generated_at or _now_iso()
    period_val = body.get("period_label") or body.get("period") or ""

    headers = ["field", "value"]
    rows: List[List[Any]] = [
        ["generated_at", gen_ts],
        ["reporting_period", period_val],
    ]
    for key in sorted(body.keys()):
        val = body[key]
        if isinstance(val, (dict, list)):
            cell = json.dumps(val, ensure_ascii=False, default=str)
        else:
            cell = val
        rows.append([key, cell])
    return export_rows_to_csv(headers, rows)
