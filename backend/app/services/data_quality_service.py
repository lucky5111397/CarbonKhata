"""Pure-Python carbon data quality, evidence coverage, self-assessment scoring,
and transparent statistical anomaly detection service.

Uses ``decimal.Decimal`` and stdlib ``statistics`` only — zero external dependencies,
zero AI calls, and zero silent mutation of evidence records.
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from statistics import median
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------
# Public constants & documented policies
# ---------------------------------------------------------------------------

SELF_ASSESSMENT_DISCLAIMER = (
    "Internal self-assessment indicator only; not certification, verification, or external assurance."
)

SCORING_WEIGHTS: Dict[str, int] = {
    "period_expected_completeness": 25,
    "document_backed_evidence": 20,
    "record_completeness": 20,
    "approved_factor_coverage": 20,
    "conflict_duplicate_cleanliness": 15,
}
assert sum(SCORING_WEIGHTS.values()) == 100

CANONICAL_SOURCE_TYPES: Tuple[str, ...] = (
    "document_extraction",
    "csv_ledger",
    "csv_stage",
    "tally_xml",
    "tally_csv",
    "manual",
    "voice_local",
)

CANONICAL_ESTIMATION_STATUSES: Tuple[str, ...] = (
    "measured",
    "supplier_reported",
    "estimated",
    "unknown",
)

CANONICAL_REVIEW_STATUSES: Tuple[str, ...] = (
    "approved",
    "needs_review",
    "draft",
    "conflict",
    "excluded",
)

CANONICAL_DUPLICATE_STATUSES: Tuple[str, ...] = (
    "unique",
    "exact_duplicate",
    "conflict",
    "near_duplicate",
    "excluded",
)

VALID_RECORD_KINDS: frozenset[str] = frozenset(
    {
        "electricity",
        "fuel_purchase",
        "fuel_consumption",
        "material_purchase",
        "process_stage",
        "waste",
    }
)

# Aliases accepted when configuring or matching expected evidence categories.
_CATEGORY_ALIASES: Dict[str, frozenset[str]] = {
    "electricity": frozenset({"electricity"}),
    "grid": frozenset({"electricity"}),
    "fuel": frozenset({"fuel_consumption", "fuel_purchase"}),
    "fuel_consumption": frozenset({"fuel_consumption"}),
    "fuel_purchase": frozenset({"fuel_purchase"}),
    "material": frozenset({"material_purchase"}),
    "material_purchase": frozenset({"material_purchase"}),
    "process_stage": frozenset({"process_stage"}),
    "waste": frozenset({"waste"}),
}

_EXCLUDED_DUP_STATUSES: frozenset[str] = frozenset(
    {"exact_duplicate", "excluded", "resolved_exclude", "superseded"}
)

_UNVERIFIED_FACTOR_STATES: frozenset[str] = frozenset(
    {"reference_unverified", "unverified", "illustrative", "illustrative_demo"}
)

# Anomaly detection thresholds (documented and returned with every check).
ANOMALY_RULES: Dict[str, Any] = {
    "mad_min_history": 4,
    "mad_modified_z_scale": "0.6745",
    "mad_warning_threshold": "3.5",
    "mad_critical_threshold": "5.0",
    "iqr_multiplier": "1.5",
    "zero_spread_shift_ratio": "0.50",
    "repeated_value_min_periods": 3,
    "repeated_value_warning_periods": 4,
    "production_jump_ratio": "0.40",
    "flat_energy_ratio": "0.10",
    "emissions_or_intensity_shift_ratio": "0.35",
    "seasonal_min_months": 12,
    "max_gap_span_months": 36,
}

_ZERO = Decimal("0")
_ONE = Decimal("1")
_HUNDRED = Decimal("100")
_MOD_Z_CONST = Decimal("0.6745")
_MAD_WARN = Decimal("3.5")
_MAD_CRIT = Decimal("5.0")
_IQR_MULT = Decimal("1.5")
_ZERO_SPREAD_SHIFT = Decimal("0.50")
_PROD_JUMP = Decimal("0.40")
_FLAT_ENERGY = Decimal("0.10")
_EMISSIONS_SHIFT = Decimal("0.35")

_SAFE_KEY_RE = re.compile(r"[^A-Za-z0-9:._-]+")


# ---------------------------------------------------------------------------
# Internal Decimal & normalization helpers
# ---------------------------------------------------------------------------


def _dec(value: Any) -> Optional[Decimal]:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        return value if value.is_finite() else None
    text = str(value).strip()
    if not text:
        return None
    try:
        d = Decimal(text)
    except InvalidOperation:
        return None
    return d if d.is_finite() else None


def _q2(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _q4(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _fmt_num(value: Optional[Decimal], places: int = 2) -> Optional[str]:
    if value is None:
        return None
    quant = Decimal("1") if places <= 0 else Decimal("1." + ("0" * places))
    return str(value.quantize(quant, rounding=ROUND_HALF_UP))


def _ratio_block(
    numerator: int,
    denominator: int,
    *,
    formula: str,
    description: str,
    missing_penalty: int = 0,
) -> Dict[str, Any]:
    if denominator <= 0:
        return {
            "numerator": numerator,
            "denominator": denominator,
            "missing_penalty": missing_penalty,
            "ratio": None,
            "ratio_exact": None,
            "pct": None,
            "formula": formula,
            "description": description,
        }
    ratio_dec = Decimal(numerator) / Decimal(denominator)
    pct_dec = ratio_dec * _HUNDRED
    return {
        "numerator": numerator,
        "denominator": denominator,
        "missing_penalty": missing_penalty,
        "ratio": float(_q4(ratio_dec)),
        "ratio_exact": str(ratio_dec),
        "pct": float(_q2(pct_dec)),
        "formula": formula,
        "description": description,
    }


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


def _parse_dt(val: Any) -> Optional[datetime]:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val if val.tzinfo is not None else val.replace(tzinfo=timezone.utc)
    text = str(val).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _norm_token(val: Any) -> str:
    text = str(val or "").strip().lower()
    text = re.sub(r"[^a-z0-9]+", "_", text)
    return re.sub(r"_+", "_", text).strip("_")


def _safe_alert_key(parts: Sequence[str]) -> str:
    joined = ":".join(_SAFE_KEY_RE.sub("_", str(p or "none").strip())[:48] for p in parts)
    if len(joined) <= 200:
        return joined
    digest = hashlib.sha256(joined.encode("utf-8")).hexdigest()[:16]
    return f"{joined[:180]}:{digest}"


def _decimal_median(values: Sequence[Decimal]) -> Decimal:
    if not values:
        raise ValueError("Cannot compute median of empty sequence.")
    return _dec(median(sorted(values))) or _ZERO


def _decimal_quantile(sorted_vals: Sequence[Decimal], q: Decimal) -> Decimal:
    """Linear-interpolation quantile (R-7 / numpy default) using Decimal arithmetic."""
    n = len(sorted_vals)
    if n == 0:
        raise ValueError("Cannot compute quantile of empty sequence.")
    if n == 1:
        return sorted_vals[0]
    pos = q * Decimal(n - 1)
    lo = int(pos)
    hi = min(lo + 1, n - 1)
    frac = pos - Decimal(lo)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * frac


def _seasonal_caveat(history_count: int, same_month_values: Sequence[Decimal], current_val: Decimal) -> Tuple[Optional[str], Optional[str]]:
    if history_count < int(ANOMALY_RULES["seasonal_min_months"]):
        return (
            (
                f"Seasonal caveat: only {history_count} prior periods available (< 12 months); "
                "seasonal demand or weather shifts may explain part of this variation."
            ),
            (
                f"मौसमी चेतावनी: केवल {history_count} पिछली अवधियाँ उपलब्ध हैं (< 12 महीने); "
                "मौसमी मांग या तापमान बदलाव से यह अंतर आ सकता है।"
            ),
        )
    if same_month_values:
        sm_med = _decimal_median(same_month_values)
        if sm_med != _ZERO:
            pct = ((current_val - sm_med) / abs(sm_med)) * _HUNDRED
            return (
                (
                    f"Same-month comparison available ({len(same_month_values)} prior matching month(s)); "
                    f"deviation vs same-month median ({_fmt_num(sm_med)}) is {_fmt_num(pct)}%."
                ),
                (
                    f"उसी महीने की तुलना उपलब्ध है ({len(same_month_values)} पिछला समान महीना); "
                    f"समान-माह माध्यिका ({_fmt_num(sm_med)}) से अंतर {_fmt_num(pct)}% है।"
                ),
            )
    return None, None


# ---------------------------------------------------------------------------
# Expected evidence config parsing
# ---------------------------------------------------------------------------


def normalize_expected_evidence_config(raw: Any) -> Optional[Dict[str, Any]]:
    """Validates and normalizes an ``expected_evidence_json`` payload.

    Returns ``None`` when unconfigured (``raw is None``). Never invents defaults.
    Accepts:
      - ``list[str]`` e.g. ``["electricity", "fuel_consumption"]``
      - ``dict`` with keys ``categories`` (or ``expected_categories`` / ``record_kinds``),
        optional ``min_docs`` (>= 0), optional ``min_records_by_category`` (dict[str, int]),
        optional ``note``.
    """
    if raw is None:
        return None

    categories_raw: Any = None
    min_docs: Optional[int] = None
    min_by_cat_raw: Any = None
    note: Optional[str] = None

    if isinstance(raw, list):
        categories_raw = raw
    elif isinstance(raw, Mapping):
        for key in ("categories", "expected_categories", "record_kinds"):
            if key in raw and raw[key] is not None:
                categories_raw = raw[key]
                break
        if categories_raw is None:
            categories_raw = []
        raw_min_docs = raw.get("min_docs")
        if raw_min_docs is not None:
            min_docs_val = int(raw_min_docs)
            if min_docs_val < 0:
                raise ValueError("min_docs must be >= 0.")
            min_docs = min_docs_val
        min_by_cat_raw = raw.get("min_records_by_category")
        if raw.get("note") is not None:
            note = str(raw["note"]).strip()[:500] or None
    else:
        raise ValueError("expected_evidence_json must be a list of categories or a configuration object.")

    if not isinstance(categories_raw, list):
        raise ValueError("Expected categories must be a list of strings.")

    categories: List[str] = []
    seen: set[str] = set()
    for item in categories_raw:
        token = _norm_token(item)
        if not token:
            continue
        if token not in _CATEGORY_ALIASES:
            raise ValueError(
                f"Unsupported expected evidence category {item!r}. "
                f"Allowed: {sorted(_CATEGORY_ALIASES.keys())}."
            )
        if token not in seen:
            seen.add(token)
            categories.append(token)

    min_records_by_category: Dict[str, int] = {}
    if isinstance(min_by_cat_raw, Mapping):
        for k, v in min_by_cat_raw.items():
            tok = _norm_token(k)
            if tok not in _CATEGORY_ALIASES:
                raise ValueError(f"Unsupported category in min_records_by_category: {k!r}.")
            cnt = int(v)
            if cnt < 1:
                raise ValueError(f"min_records_by_category[{k!r}] must be >= 1.")
            min_records_by_category[tok] = cnt

    return {
        "categories": categories,
        "min_docs": min_docs,
        "min_records_by_category": min_records_by_category,
        "note": note,
    }


def resolve_expected_evidence(
    period_expected_raw: Any,
    facility_expected_raw: Any,
) -> Dict[str, Any]:
    """Period config overrides facility config when not ``None``. Never invents expectations."""
    if period_expected_raw is not None:
        try:
            cfg = normalize_expected_evidence_config(period_expected_raw)
        except ValueError:
            cfg = {"categories": [], "min_docs": None, "min_records_by_category": {}, "note": "Invalid config"}
        return {"configured": True, "source": "period", **(cfg or {"categories": []})}

    if facility_expected_raw is not None:
        try:
            cfg = normalize_expected_evidence_config(facility_expected_raw)
        except ValueError:
            cfg = {"categories": [], "min_docs": None, "min_records_by_category": {}, "note": "Invalid config"}
        return {"configured": True, "source": "facility", **(cfg or {"categories": []})}

    return {
        "configured": False,
        "source": "none",
        "categories": [],
        "min_docs": None,
        "min_records_by_category": {},
        "note": None,
    }


# ---------------------------------------------------------------------------
# Classification helpers for records
# ---------------------------------------------------------------------------


def classify_record_source(
    rec: Mapping[str, Any],
    import_batches_by_id: Mapping[str, Mapping[str, Any]] | None = None,
) -> Tuple[str, bool]:
    """Returns ``(source_type, is_explicit)`` using canonical buckets."""
    entry_method = _norm_token(rec.get("entry_method"))
    if entry_method in CANONICAL_SOURCE_TYPES:
        return entry_method, True

    batch_id = rec.get("import_batch_id")
    if batch_id and import_batches_by_id and batch_id in import_batches_by_id:
        src = _norm_token(import_batches_by_id[batch_id].get("source_type"))
        if src in CANONICAL_SOURCE_TYPES:
            return src, False

    if rec.get("document_id"):
        return "document_extraction", False

    if rec.get("import_batch_id"):
        return "csv_ledger", False

    return "manual", False


def classify_estimation_status(rec: Mapping[str, Any]) -> str:
    est = _norm_token(rec.get("estimation_status"))
    if est in CANONICAL_ESTIMATION_STATUSES:
        return est
    return "unknown"


def _is_excluded_record(rec: Mapping[str, Any]) -> bool:
    dup = _norm_token(rec.get("duplicate_status"))
    rev = _norm_token(rec.get("review_status"))
    return dup in _EXCLUDED_DUP_STATUSES or rev == "excluded"


def _has_active_document(
    rec: Mapping[str, Any],
    documents_by_id: Mapping[str, Mapping[str, Any]] | None,
) -> Tuple[bool, bool]:
    """Returns ``(has_active_document, references_deleted_document)``."""
    doc_id = rec.get("document_id")
    if not doc_id:
        return False, False
    if documents_by_id is None:
        return True, False
    doc = documents_by_id.get(str(doc_id))
    if doc is None:
        return False, True
    if _norm_token(doc.get("storage_status")) == "deleted":
        return False, True
    return True, False


def _has_date_or_period(rec: Mapping[str, Any]) -> bool:
    return bool(
        rec.get("period_id")
        and (
            rec.get("issue_date")
            or rec.get("billing_period_start")
            or rec.get("billing_period_end")
        )
    )


def _has_source_ref(
    rec: Mapping[str, Any],
    documents_by_id: Mapping[str, Mapping[str, Any]] | None,
) -> bool:
    has_doc, _ = _has_active_document(rec, documents_by_id)
    if has_doc:
        return True
    if rec.get("import_batch_id"):
        return True
    for field in ("document_number", "internal_ref", "source_note", "source_excerpt"):
        if str(rec.get(field) or "").strip():
            return True
    return False


def _extract_lineage_by_record_id(
    latest_snapshot: Mapping[str, Any] | None,
) -> Tuple[Dict[str, Mapping[str, Any]], set[str], Dict[str, str]]:
    """Extracts ``(lineage_by_id, missing_factor_record_ids, unresolved_reason_by_id)``."""
    lineage_by_id: Dict[str, Mapping[str, Any]] = {}
    missing_factor_ids: set[str] = set()
    unresolved_by_id: Dict[str, str] = {}
    if not latest_snapshot:
        return lineage_by_id, missing_factor_ids, unresolved_by_id

    breakdown = latest_snapshot.get("breakdown_json")
    if isinstance(breakdown, Mapping):
        for item in breakdown.get("line_lineage") or []:
            if isinstance(item, Mapping) and item.get("record_id"):
                lineage_by_id[str(item["record_id"])] = item

    for item in latest_snapshot.get("missing_factor_items_json") or []:
        if isinstance(item, Mapping) and item.get("record_id"):
            missing_factor_ids.add(str(item["record_id"]))
            unresolved_by_id[str(item["record_id"])] = str(item.get("reason") or "missing_factor")

    return lineage_by_id, missing_factor_ids, unresolved_by_id


def _classify_factor_state(factor_ref: Mapping[str, Any] | None) -> str:
    """Returns one of: 'approved_verified', 'illustrative', 'unverified', 'missing'."""
    if not factor_ref:
        return "missing"
    is_ill = bool(factor_ref.get("is_illustrative"))
    ver_state = _norm_token(factor_ref.get("verification_state"))
    rev_state = _norm_token(factor_ref.get("review_status"))

    if is_ill or ver_state in ("illustrative", "illustrative_demo") or rev_state == "illustrative_demo":
        return "illustrative"
    if ver_state in ("reference_unverified", "unverified") or rev_state in ("draft", "pending_review", "reference_unverified", "rejected"):
        return "unverified"
    if rev_state == "approved" or ver_state in ("verified_primary", "supplier_epd", "org_custom"):
        return "approved_verified"
    return "unverified"


# ---------------------------------------------------------------------------
# Public API 1: Evidence Coverage, Lineage Breakdown & Self-Assessment Score
# ---------------------------------------------------------------------------


def compute_data_evidence_summary(
    *,
    records: Sequence[Mapping[str, Any]],
    documents_by_id: Mapping[str, Mapping[str, Any]] | None = None,
    import_batches_by_id: Mapping[str, Mapping[str, Any]] | None = None,
    latest_snapshot: Mapping[str, Any] | None = None,
    period_expected_evidence: Any = None,
    facility_expected_evidence: Any = None,
    facility_id: Optional[str] = None,
    period_id: Optional[str] = None,
    as_of_date: Optional[date] = None,
) -> Dict[str, Any]:
    """Computes transparent evidence coverage ratios, lineage breakdowns, and a
    strictly monotone 0–100 internal self-assessment indicator.
    """
    today = as_of_date or datetime.now(timezone.utc).date()
    expected_cfg = resolve_expected_evidence(period_expected_evidence, facility_expected_evidence)
    lineage_by_id, missing_factor_ids, _ = _extract_lineage_by_record_id(latest_snapshot)

    # Identify fuel_purchase records covered by fuel_consumption (not double-counted).
    covered_purchase_ids: set[str] = {
        str(r["linked_purchase_record_id"])
        for r in records
        if _norm_token(r.get("record_kind")) == "fuel_consumption"
        and not _is_excluded_record(r)
        and r.get("linked_purchase_record_id")
    }

    # Separate breakdown counters (across all records vs active records).
    source_counts_all: Dict[str, int] = {k: 0 for k in CANONICAL_SOURCE_TYPES}
    source_counts_active: Dict[str, int] = {k: 0 for k in CANONICAL_SOURCE_TYPES}
    source_inferred_count = 0

    estimation_counts_all: Dict[str, int] = {k: 0 for k in CANONICAL_ESTIMATION_STATUSES}
    estimation_counts_active: Dict[str, int] = {k: 0 for k in CANONICAL_ESTIMATION_STATUSES}

    review_counts: Dict[str, int] = {k: 0 for k in CANONICAL_REVIEW_STATUSES}
    duplicate_counts: Dict[str, int] = {k: 0 for k in CANONICAL_DUPLICATE_STATUSES}

    active_records: List[Mapping[str, Any]] = []
    excluded_records: List[Mapping[str, Any]] = []

    doc_backed_ids: List[str] = []
    manual_ids: List[str] = []
    voice_local_ids: List[str] = []
    estimated_ids: List[str] = []
    deleted_doc_ref_ids: List[str] = []

    complete_ids: List[str] = []
    incomplete_ids: List[str] = []
    missing_quantity_ids: List[str] = []
    missing_unit_ids: List[str] = []
    missing_date_ids: List[str] = []
    missing_source_ref_ids: List[str] = []

    open_conflict_ids: List[str] = []
    near_duplicate_ids: List[str] = []
    excluded_duplicate_ids: List[str] = []
    unapproved_ids: List[str] = []
    clean_ids: List[str] = []

    calc_eligible_ids: List[str] = []
    known_emissions_ids: List[str] = []
    approved_factor_ids: List[str] = []
    unverified_factor_ids: List[str] = []
    illustrative_factor_ids: List[str] = []
    missing_factor_record_ids: List[str] = []
    verified_primary_factor_ids: List[str] = []
    supplier_epd_factor_ids: List[str] = []
    org_custom_factor_ids: List[str] = []

    active_doc_ids_unique: set[str] = set()
    active_kind_counts: Counter[str] = Counter()
    latest_rec_date: Optional[date] = None

    for rec in records:
        rid = str(rec.get("id") or "")
        src_type, is_explicit_src = classify_record_source(rec, import_batches_by_id)
        if not is_explicit_src:
            source_inferred_count += 1
        est_status = classify_estimation_status(rec)
        rev_status = _norm_token(rec.get("review_status")) or "draft"
        dup_status = _norm_token(rec.get("duplicate_status")) or "unique"
        rk = _norm_token(rec.get("record_kind"))

        source_counts_all[src_type] = source_counts_all.get(src_type, 0) + 1
        estimation_counts_all[est_status] = estimation_counts_all.get(est_status, 0) + 1
        if rev_status in review_counts:
            review_counts[rev_status] += 1
        else:
            review_counts[rev_status] = review_counts.get(rev_status, 0) + 1

        dup_bucket = dup_status if dup_status in duplicate_counts else (
            "excluded" if dup_status in _EXCLUDED_DUP_STATUSES else dup_status
        )
        duplicate_counts[dup_bucket] = duplicate_counts.get(dup_bucket, 0) + 1

        if _is_excluded_record(rec):
            excluded_records.append(rec)
            if dup_status in ("exact_duplicate", "resolved_exclude"):
                excluded_duplicate_ids.append(rid)
            continue

        active_records.append(rec)
        active_kind_counts[rk] += 1
        source_counts_active[src_type] = source_counts_active.get(src_type, 0) + 1
        estimation_counts_active[est_status] = estimation_counts_active.get(est_status, 0) + 1

        # Freshness tracking across active records.
        for dfield in ("billing_period_end", "issue_date", "created_at"):
            dval = _parse_date(rec.get(dfield))
            if dval is not None and (latest_rec_date is None or dval > latest_rec_date):
                latest_rec_date = dval

        # Source backing.
        has_doc, ref_deleted_doc = _has_active_document(rec, documents_by_id)
        if has_doc:
            doc_backed_ids.append(rid)
            active_doc_ids_unique.add(str(rec["document_id"]))
        elif ref_deleted_doc:
            deleted_doc_ref_ids.append(rid)

        if src_type == "manual":
            manual_ids.append(rid)
        elif src_type == "voice_local":
            voice_local_ids.append(rid)

        if est_status == "estimated":
            estimated_ids.append(rid)

        # Record completeness checks (quantity is NOT None; explicit 0 is valid!).
        qty = _dec(rec.get("quantity"))
        unit_str = str(rec.get("original_unit") or rec.get("normalised_unit") or "").strip()
        has_date = _has_date_or_period(rec)
        has_src = _has_source_ref(rec, documents_by_id)

        rec_ok = True
        if qty is None:
            missing_quantity_ids.append(rid)
            rec_ok = False
        if not unit_str:
            missing_unit_ids.append(rid)
            rec_ok = False
        if not has_date:
            missing_date_ids.append(rid)
            rec_ok = False
        if not has_src:
            missing_source_ref_ids.append(rid)
            rec_ok = False

        if rec_ok:
            complete_ids.append(rid)
        else:
            incomplete_ids.append(rid)

        # Conflict / duplicate / review hygiene.
        is_conflict = dup_status == "conflict" or rev_status == "conflict"
        is_near_dup = dup_status == "near_duplicate"
        if is_conflict:
            open_conflict_ids.append(rid)
        if is_near_dup:
            near_duplicate_ids.append(rid)
        if rev_status in ("draft", "needs_review"):
            unapproved_ids.append(rid)
        if not is_conflict and not is_near_dup:
            clean_ids.append(rid)

        # Calculation & factor lineage coverage (exclude covered fuel_purchase lines).
        is_covered_purchase = rk == "fuel_purchase" and rid in covered_purchase_ids
        if not is_covered_purchase:
            calc_eligible_ids.append(rid)
            lineage = lineage_by_id.get(rid)
            factor_ref = lineage.get("factor") if isinstance(lineage, Mapping) else None
            if qty is None or not unit_str or is_conflict:
                pass
            elif rid in missing_factor_ids or not isinstance(factor_ref, Mapping):
                missing_factor_record_ids.append(rid)
            else:
                fstate = _classify_factor_state(factor_ref)
                ver_state = _norm_token(factor_ref.get("verification_state"))
                if fstate == "approved_verified":
                    approved_factor_ids.append(rid)
                    if ver_state == "verified_primary":
                        verified_primary_factor_ids.append(rid)
                    elif ver_state == "supplier_epd":
                        supplier_epd_factor_ids.append(rid)
                    elif ver_state == "org_custom":
                        org_custom_factor_ids.append(rid)
                    if (
                        rev_status == "approved"
                        and dup_status == "unique"
                        and qty is not None
                        and bool(unit_str)
                    ):
                        known_emissions_ids.append(rid)
                elif fstate == "illustrative":
                    illustrative_factor_ids.append(rid)
                else:
                    unverified_factor_ids.append(rid)

    active_count = len(active_records)
    calc_eligible_count = len(calc_eligible_ids)

    # Expected evidence check (NEVER invented when unconfigured!).
    expected_categories: List[str] = list(expected_cfg.get("categories") or [])
    min_docs: Optional[int] = expected_cfg.get("min_docs")
    min_by_cat: Dict[str, int] = dict(expected_cfg.get("min_records_by_category") or {})
    present_expected: List[str] = []
    missing_expected: List[Dict[str, Any]] = []
    missing_record_slots = 0

    if expected_cfg["configured"]:
        for cat in expected_categories:
            allowed_kinds = _CATEGORY_ALIASES.get(cat, frozenset({cat}))
            actual_cnt = sum(active_kind_counts.get(k, 0) for k in allowed_kinds)
            req_cnt = int(min_by_cat.get(cat, 1))
            if actual_cnt >= req_cnt:
                present_expected.append(cat)
            else:
                deficit = req_cnt - actual_cnt
                missing_record_slots += deficit
                missing_expected.append(
                    {
                        "category": cat,
                        "required_min_records": req_cnt,
                        "actual_active_records": actual_cnt,
                        "deficit": deficit,
                    }
                )
        docs_requirement_met: Optional[bool] = None
        if min_docs is not None and min_docs > 0:
            docs_requirement_met = len(active_doc_ids_unique) >= min_docs
            if not docs_requirement_met:
                missing_expected.append(
                    {
                        "category": "supporting_documents",
                        "required_min_docs": min_docs,
                        "actual_linked_docs": len(active_doc_ids_unique),
                        "deficit": min_docs - len(active_doc_ids_unique),
                    }
                )
    else:
        docs_requirement_met = None

    expected_item_denom = len(expected_categories) + (1 if (expected_cfg["configured"] and min_docs and min_docs > 0) else 0)
    expected_item_num = len(present_expected) + (1 if docs_requirement_met is True else 0)

    # Freshness metrics.
    days_since_latest_record = (today - latest_rec_date).days if latest_rec_date is not None else None
    latest_snap_dt = _parse_dt(latest_snapshot.get("computed_at")) if latest_snapshot else None
    days_since_latest_snapshot = (today - latest_snap_dt.date()).days if latest_snap_dt is not None else None

    # Coverage ratios (raw record-level ratios with explicit numerator & denominator).
    known_emissions_coverage = _ratio_block(
        len(known_emissions_ids),
        calc_eligible_count,
        formula="approved_unique_records_with_valid_approved_factor / active_calculation_eligible_records",
        description=(
            "Share of currently entered active calculation-eligible record lines backed by "
            "approved, unique records with valid non-illustrative approved factors. "
            "Explicitly separate from period completeness."
        ),
    )
    known_emissions_coverage["is_separate_from_period_completeness"] = True
    known_emissions_coverage["covered_fuel_purchase_excluded_from_denominator"] = len(covered_purchase_ids)

    document_backed_coverage = _ratio_block(
        len(doc_backed_ids),
        active_count,
        formula="active_records_with_non_deleted_document_id / active_records",
        description="Share of active records linked to a stored uploaded document.",
    )
    manual_coverage = _ratio_block(
        len(manual_ids) + len(voice_local_ids),
        active_count,
        formula="(manual_records + voice_local_records) / active_records",
        description="Share of active records entered manually or via local voice draft parser.",
    )
    manual_coverage["manual_only_count"] = len(manual_ids)
    manual_coverage["voice_local_count"] = len(voice_local_ids)

    estimated_coverage = _ratio_block(
        len(estimated_ids),
        active_count,
        formula="active_records_with_estimation_status_estimated / active_records",
        description="Share of active records explicitly marked as estimated.",
    )
    record_completeness = _ratio_block(
        len(complete_ids),
        active_count,
        formula="active_records_with_qty_and_unit_and_date_and_source_ref / active_records",
        description="Share of active records having non-null quantity, unit, date/period, and source reference.",
    )
    approved_factor_coverage = _ratio_block(
        len(approved_factor_ids),
        calc_eligible_count,
        formula="active_calc_eligible_records_with_approved_non_illustrative_factor / active_calc_eligible_records",
        description="Share of active calculation-eligible lines matched to an approved non-illustrative factor.",
    )
    period_expected_completeness = _ratio_block(
        expected_item_num,
        expected_item_denom,
        formula="satisfied_expected_items / configured_expected_items",
        description="Share of configured expected evidence categories (and optional min_docs) satisfied by active records.",
    )

    # Next inputs checklist (actionable even when score is null).
    next_inputs: List[Dict[str, str]] = []
    if not expected_cfg["configured"]:
        next_inputs.append(
            {
                "code": "configure_expected_evidence",
                "action_en": "Configure expected evidence categories for this facility or reporting period (PUT /api/evidence/expectations).",
                "action_hi": "इस प्लांट या रिपोर्टिंग अवधि के लिए अपेक्षित प्रमाण श्रेणियाँ सेट करें।",
            }
        )
    elif not expected_categories and not (min_docs and min_docs > 0):
        next_inputs.append(
            {
                "code": "populate_expected_categories",
                "action_en": "Add at least one expected evidence category or minimum document count to compute a completeness score.",
                "action_hi": "स्कोर की गणना के लिए कम से कम एक अपेक्षित प्रमाण श्रेणी जोड़ें।",
            }
        )
    if active_count == 0:
        next_inputs.append(
            {
                "code": "add_activity_records",
                "action_en": "Add or import at least one active activity record for this scope.",
                "action_hi": "इस अवधि के लिए कम से कम एक सक्रिय गतिविधि रिकॉर्ड जोड़ें या आयात करें।",
            }
        )
    for miss in missing_expected:
        cat = miss["category"]
        next_inputs.append(
            {
                "code": f"missing_{cat}",
                "action_en": f"Upload or enter missing expected evidence for '{cat}' (deficit: {miss['deficit']}).",
                "action_hi": f"'{cat}' के लिए छूटा हुआ अपेक्षित प्रमाण जोड़ें या अपलोड करें (कमी: {miss['deficit']})।",
            }
        )
    if missing_quantity_ids:
        next_inputs.append(
            {
                "code": "resolve_amount_only",
                "action_en": f"Add physical quantities for {len(missing_quantity_ids)} amount-only/blank record(s).",
                "action_hi": f"{len(missing_quantity_ids)} केवल-राशि या खाली रिकॉर्ड में भौतिक मात्रा भरें।",
            }
        )
    if open_conflict_ids:
        next_inputs.append(
            {
                "code": "resolve_conflicts",
                "action_en": f"Resolve {len(open_conflict_ids)} conflicting duplicate record(s).",
                "action_hi": f"{len(open_conflict_ids)} विरोधाभासी डुप्लिकेट रिकॉर्ड हल करें।",
            }
        )
    if missing_factor_record_ids:
        next_inputs.append(
            {
                "code": "run_calculation_or_assign_factors",
                "action_en": f"Assign approved emission factors / run calculation snapshot for {len(missing_factor_record_ids)} record(s).",
                "action_hi": f"{len(missing_factor_record_ids)} रिकॉर्ड के लिए स्वीकृत एमिशन फैक्टर लागू करें और गणना चलाएँ।",
            }
        )
    if unverified_factor_ids or illustrative_factor_ids:
        next_inputs.append(
            {
                "code": "replace_unverified_factors",
                "action_en": (
                    f"Replace or verify {len(unverified_factor_ids)} unverified and "
                    f"{len(illustrative_factor_ids)} illustrative factor usage(s)."
                ),
                "action_hi": (
                    f"{len(unverified_factor_ids)} असत्यापित और {len(illustrative_factor_ids)} "
                    "उदाहरणार्थ फैक्टर की जाँच करें या बदलें।"
                ),
            }
        )
    if unapproved_ids:
        next_inputs.append(
            {
                "code": "review_draft_records",
                "action_en": f"Review and approve {len(unapproved_ids)} draft/needs_review record(s).",
                "action_hi": f"{len(unapproved_ids)} ड्राफ्ट या समीक्षा-लंबित रिकॉर्ड की जाँच कर स्वीकृत करें।",
            }
        )

    # ------------------------------------------------------------------
    # 0–100 Internal Self-Assessment Score (STRICTLY monotone in missing slots!)
    # ------------------------------------------------------------------
    # Denominator of record-quality components includes ``missing_record_slots``
    # so dropping an expected record (even a poor one) strictly lowers or never
    # improves the score.
    insufficient_reasons: List[str] = []
    if not expected_cfg["configured"]:
        insufficient_reasons.append("expected_inventory_not_configured")
    elif expected_item_denom == 0:
        insufficient_reasons.append("expected_inventory_empty")
    if active_count == 0:
        insufficient_reasons.append("no_active_records")

    components: Dict[str, Dict[str, Any]] = {}
    if insufficient_reasons:
        score_value: Optional[float] = None
        score_exact: Optional[str] = None
        score_status = "insufficient_information"
        for comp_name, weight in SCORING_WEIGHTS.items():
            components[comp_name] = {
                "weight": weight,
                "score": None,
                "numerator": None,
                "denominator": None,
                "missing_record_slots_penalty": missing_record_slots if comp_name != "period_expected_completeness" else 0,
                "formula": f"unavailable ({', '.join(insufficient_reasons)})",
            }
    else:
        monotone_denom = active_count + missing_record_slots
        monotone_calc_denom = calc_eligible_count + missing_record_slots

        raw_specs: List[Tuple[str, int, int, str]] = [
            (
                "period_expected_completeness",
                expected_item_num,
                expected_item_denom,
                f"({expected_item_num} / {expected_item_denom}) * {SCORING_WEIGHTS['period_expected_completeness']}",
            ),
            (
                "document_backed_evidence",
                len(doc_backed_ids),
                monotone_denom,
                (
                    f"({len(doc_backed_ids)} / ({active_count} active + {missing_record_slots} missing expected)) "
                    f"* {SCORING_WEIGHTS['document_backed_evidence']}"
                ),
            ),
            (
                "record_completeness",
                len(complete_ids),
                monotone_denom,
                (
                    f"({len(complete_ids)} / ({active_count} active + {missing_record_slots} missing expected)) "
                    f"* {SCORING_WEIGHTS['record_completeness']}"
                ),
            ),
            (
                "approved_factor_coverage",
                len(approved_factor_ids),
                monotone_calc_denom,
                (
                    f"({len(approved_factor_ids)} / ({calc_eligible_count} calc-eligible + {missing_record_slots} missing expected)) "
                    f"* {SCORING_WEIGHTS['approved_factor_coverage']}"
                ),
            ),
            (
                "conflict_duplicate_cleanliness",
                len(clean_ids),
                monotone_denom,
                (
                    f"({len(clean_ids)} / ({active_count} active + {missing_record_slots} missing expected)) "
                    f"* {SCORING_WEIGHTS['conflict_duplicate_cleanliness']}"
                ),
            ),
        ]

        total_dec = _ZERO
        for comp_name, num, den, formula_str in raw_specs:
            weight = SCORING_WEIGHTS[comp_name]
            if den <= 0:
                comp_dec = _ZERO
            else:
                comp_dec = (Decimal(num) / Decimal(den)) * Decimal(weight)
            total_dec += comp_dec
            components[comp_name] = {
                "weight": weight,
                "score": float(_q2(comp_dec)),
                "score_exact": str(comp_dec),
                "numerator": num,
                "denominator": den,
                "missing_record_slots_penalty": 0 if comp_name == "period_expected_completeness" else missing_record_slots,
                "formula": formula_str,
            }

        score_value = float(_q2(total_dec))
        score_exact = str(total_dec)
        if total_dec >= Decimal("85"):
            score_status = "strong"
        elif total_dec >= Decimal("60"):
            score_status = "moderate"
        else:
            score_status = "needs_attention"

    return {
        "facility_id": facility_id,
        "period_id": period_id,
        "as_of_date": today.isoformat(),
        "expected_inventory_configured": expected_cfg["configured"],
        "expected_evidence_source": expected_cfg["source"],
        "expected_evidence": expected_cfg,
        "counts": {
            "total_records": len(records),
            "active_records": active_count,
            "excluded_records": len(excluded_records),
            "calculation_eligible_records": calc_eligible_count,
            "covered_fuel_purchase_records": len(covered_purchase_ids),
            "unique_linked_documents": len(active_doc_ids_unique),
            "deleted_document_references": len(deleted_doc_ref_ids),
            "open_conflicts": len(open_conflict_ids),
            "near_duplicates": len(near_duplicate_ids),
            "excluded_duplicates": len(excluded_duplicate_ids),
            "pending_physical_quantity": len(missing_quantity_ids),
            "missing_unit": len(missing_unit_ids),
            "missing_date_or_period": len(missing_date_ids),
            "missing_source_ref": len(missing_source_ref_ids),
            "unapproved_records": len(unapproved_ids),
            "approved_verified_factor_count": len(approved_factor_ids),
            "verified_primary_factor_count": len(verified_primary_factor_ids),
            "supplier_epd_factor_count": len(supplier_epd_factor_ids),
            "org_custom_factor_count": len(org_custom_factor_ids),
            "unverified_factor_count": len(unverified_factor_ids),
            "illustrative_factor_count": len(illustrative_factor_ids),
            "missing_factor_count": len(missing_factor_record_ids),
            "source_type_inferred_count": source_inferred_count,
        },
        "breakdowns": {
            "source_type_all": source_counts_all,
            "source_type_active": source_counts_active,
            "estimation_status_all": estimation_counts_all,
            "estimation_status_active": estimation_counts_active,
            "review_status": review_counts,
            "duplicate_status": duplicate_counts,
            "missing_expected_records": missing_expected,
            "present_expected_categories": present_expected,
        },
        "coverage": {
            "known_emissions_coverage": known_emissions_coverage,
            "document_backed_coverage": document_backed_coverage,
            "manual_coverage": manual_coverage,
            "estimated_coverage": estimated_coverage,
            "record_completeness": record_completeness,
            "approved_factor_coverage": approved_factor_coverage,
            "period_expected_completeness": period_expected_completeness,
        },
        "freshness": {
            "as_of_date": today.isoformat(),
            "latest_record_date": latest_rec_date.isoformat() if latest_rec_date else None,
            "days_since_latest_record": days_since_latest_record,
            "latest_snapshot_at": latest_snap_dt.isoformat() if latest_snap_dt else None,
            "days_since_latest_snapshot": days_since_latest_snapshot,
            "snapshot_id": latest_snapshot.get("id") if latest_snapshot else None,
        },
        "missing_evidence": missing_expected,
        "open_conflicts": len(open_conflict_ids),
        "pending_physical_quantity": len(missing_quantity_ids),
        "self_assessment": {
            "score": score_value,
            "score_exact": score_exact,
            "scale_max": 100,
            "status": score_status,
            "insufficient_reasons": insufficient_reasons,
            "weights": dict(SCORING_WEIGHTS),
            "components": components,
            "monotonicity_guarantee": (
                "Active record quality denominators include missing_record_slots so a missing "
                "expected record strictly lowers or never improves the score."
            ),
            "disclaimer": SELF_ASSESSMENT_DISCLAIMER,
        },
        "next_inputs": next_inputs,
        "drilldown_ids": {
            "known_emissions_coverage": known_emissions_ids,
            "document_backed_coverage": doc_backed_ids,
            "manual_coverage": manual_ids + voice_local_ids,
            "estimated_coverage": estimated_ids,
            "record_completeness": complete_ids,
            "incomplete_records": incomplete_ids,
            "missing_quantity": missing_quantity_ids,
            "missing_unit": missing_unit_ids,
            "missing_date": missing_date_ids,
            "missing_source_ref": missing_source_ref_ids,
            "open_conflicts": open_conflict_ids,
            "near_duplicates": near_duplicate_ids,
            "excluded_duplicates": excluded_duplicate_ids,
            "approved_factor_coverage": approved_factor_ids,
            "unverified_factors": unverified_factor_ids,
            "illustrative_factors": illustrative_factor_ids,
            "missing_factors": missing_factor_record_ids,
            "unapproved_records": unapproved_ids,
            "deleted_document_references": deleted_doc_ref_ids,
        },
    }


# ---------------------------------------------------------------------------
# Public API 2: Transparent Statistical Anomaly Detection
# ---------------------------------------------------------------------------


def _build_alert(
    *,
    alert_key: str,
    metric_type: str,
    severity: str,
    facility_id: str,
    period_id: Optional[str],
    title_en: str,
    title_hi: str,
    observed_value: Optional[str],
    expected_value: Optional[str],
    method: str,
    history_count: int,
    threshold: Optional[str],
    evidence_ids: Sequence[str],
    document_ids: Sequence[str],
    suggested_action_en: str,
    suggested_action_hi: str,
    explanation_en: str,
    explanation_hi: str,
    seasonal_caveat_en: Optional[str] = None,
    seasonal_caveat_hi: Optional[str] = None,
) -> Dict[str, Any]:
    return {
        "alert_key": alert_key,
        "metric_type": str(metric_type)[:80],
        "severity": severity,
        "facility_id": facility_id,
        "period_id": period_id,
        "title_en": title_en,
        "title_hi": title_hi,
        "observed_value": observed_value,
        "expected_value": expected_value,
        "method": method,
        "history_count": history_count,
        "threshold": threshold,
        "seasonal_caveat_en": seasonal_caveat_en,
        "seasonal_caveat_hi": seasonal_caveat_hi,
        "evidence_ids": sorted({str(x) for x in evidence_ids if x}),
        "document_ids": sorted({str(x) for x in document_ids if x}),
        "suggested_action_en": suggested_action_en,
        "suggested_action_hi": suggested_action_hi,
        "explanation_en": explanation_en,
        "explanation_hi": explanation_hi,
        "review_status": "open",
        "reason": None,
        "reviewed_by_user_id": None,
        "reviewed_at": None,
    }


def _period_sort_key(p: Mapping[str, Any]) -> Tuple[int, int, str, str]:
    y = int(p.get("year") or 0)
    m = int(p.get("month") or 0)
    sd = str(p.get("start_date") or "")
    pid = str(p.get("id") or "")
    return (y, m, sd, pid)


def _ym_to_index(year: int, month: int) -> int:
    return year * 12 + (month - 1)


def _index_to_ym(idx: int) -> Tuple[int, int]:
    return (idx // 12, (idx % 12) + 1)


def _detect_series_outlier(
    *,
    metric_label: str,
    unit_label: str,
    history_points: Sequence[Tuple[Mapping[str, Any], Decimal, List[str], List[str]]],
    current_period: Mapping[str, Any],
    current_val: Decimal,
    current_rec_ids: List[str],
    current_doc_ids: List[str],
    facility_id: str,
) -> Optional[Dict[str, Any]]:
    """Checks ``current_val`` against prior period values using rolling median + MAD
    with IQR fallback and safe zero-spread handling.
    """
    hist_count = len(history_points)
    min_hist = int(ANOMALY_RULES["mad_min_history"])
    if hist_count < min_hist:
        return None

    hist_vals = [pt[1] for pt in history_points]
    med = _decimal_median(hist_vals)
    abs_devs = [abs(v - med) for v in hist_vals]
    mad = _decimal_median(abs_devs)

    curr_month = current_period.get("month")
    same_month_vals = [
        pt[1]
        for pt in history_points
        if curr_month is not None and pt[0].get("month") == curr_month
    ]
    seas_en, seas_hi = _seasonal_caveat(hist_count, same_month_vals, current_val)
    pid = str(current_period.get("id") or "")

    # 1. Primary: Rolling Median + MAD modified Z-score
    if mad > _ZERO:
        mod_z = (_MOD_Z_CONST * (current_val - med)) / mad
        abs_z = abs(mod_z)
        if abs_z <= _MAD_WARN:
            return None
        severity = "critical" if abs_z > _MAD_CRIT else "warning"
        direction_en = "higher" if current_val > med else "lower"
        direction_hi = "अधिक" if current_val > med else "कम"
        return _build_alert(
            alert_key=_safe_alert_key(["outlier", facility_id, pid, metric_label]),
            metric_type=f"statistical_outlier:{metric_label}",
            severity=severity,
            facility_id=facility_id,
            period_id=pid,
            title_en=f"Unusual {metric_label} value ({direction_en} than baseline)",
            title_hi=f"{metric_label} में असामान्य मान (बेसलाइन से {direction_hi})",
            observed_value=f"{_fmt_num(current_val)} {unit_label}".strip(),
            expected_value=f"median {_fmt_num(med)} {unit_label} (MAD {_fmt_num(mad)})".strip(),
            method="rolling_median_mad",
            history_count=hist_count,
            threshold=f"|modified_z| > {_MAD_WARN} (critical > {_MAD_CRIT})",
            evidence_ids=current_rec_ids,
            document_ids=current_doc_ids,
            suggested_action_en=(
                f"Verify source invoices, meter readings, and unit conversions for {metric_label}. "
                "Add a note or dismiss with reason if explained by operations."
            ),
            suggested_action_hi=(
                f"{metric_label} के लिए बिल, मीटर रीडिंग और यूनिट कन्वर्ज़न की जाँच करें। "
                "यदि परिचालन कारण हो तो कारण सहित समीक्षा दर्ज करें।"
            ),
            explanation_en=(
                f"Observed {_fmt_num(current_val)} {unit_label} has modified Z-score {_fmt_num(mod_z)} "
                f"against the rolling median of {hist_count} prior period(s) ({_fmt_num(med)} {unit_label}, "
                f"MAD {_fmt_num(mad)}). This statistical flag indicates a reviewable deviation, not misconduct."
            ),
            explanation_hi=(
                f"दर्ज मान {_fmt_num(current_val)} {unit_label} का संशोधित Z-स्कोर {_fmt_num(mod_z)} है, "
                f"जो पिछली {hist_count} अवधियों की माध्यिका ({_fmt_num(med)} {unit_label}, MAD {_fmt_num(mad)}) "
                "के विरुद्ध असामान्य है। यह केवल समीक्षा संकेत है, कोई आरोप नहीं।"
            ),
            seasonal_caveat_en=seas_en,
            seasonal_caveat_hi=seas_hi,
        )

    # 2. Zero-MAD fallback: IQR fence
    sorted_vals = sorted(hist_vals)
    q1 = _decimal_quantile(sorted_vals, Decimal("0.25"))
    q3 = _decimal_quantile(sorted_vals, Decimal("0.75"))
    iqr = q3 - q1
    if iqr > _ZERO:
        lo = q1 - _IQR_MULT * iqr
        hi = q3 + _IQR_MULT * iqr
        if lo <= current_val <= hi:
            return None
        return _build_alert(
            alert_key=_safe_alert_key(["outlier_iqr", facility_id, pid, metric_label]),
            metric_type=f"statistical_outlier:{metric_label}",
            severity="warning",
            facility_id=facility_id,
            period_id=pid,
            title_en=f"Unusual {metric_label} value outside IQR range",
            title_hi=f"{metric_label} का मान IQR सीमा से बाहर है",
            observed_value=f"{_fmt_num(current_val)} {unit_label}".strip(),
            expected_value=f"[{_fmt_num(lo)}, {_fmt_num(hi)}] {unit_label} (median {_fmt_num(med)})".strip(),
            method="iqr_zero_mad_fallback",
            history_count=hist_count,
            threshold=f"[Q1 - 1.5*IQR, Q3 + 1.5*IQR]",
            evidence_ids=current_rec_ids,
            document_ids=current_doc_ids,
            suggested_action_en=(
                f"Confirm {metric_label} documents and units; MAD was zero so IQR fences were used instead."
            ),
            suggested_action_hi=(
                f"{metric_label} के दस्तावेज़ और यूनिट सत्यापित करें; MAD शून्य होने के कारण IQR सीमा उपयोग की गई।"
            ),
            explanation_en=(
                f"MAD of prior {hist_count} periods was 0, so the IQR method was applied without dividing by zero. "
                f"Observed {_fmt_num(current_val)} {unit_label} falls outside [{_fmt_num(lo)}, {_fmt_num(hi)}]."
            ),
            explanation_hi=(
                f"पिछली {hist_count} अवधियों का MAD शून्य था, इसलिए शून्य से भाग किए बिना IQR विधि लागू की गई। "
                f"दर्ज मान {_fmt_num(current_val)} {unit_label} सीमा [{_fmt_num(lo)}, {_fmt_num(hi)}] से बाहर है।"
            ),
            seasonal_caveat_en=seas_en,
            seasonal_caveat_hi=seas_hi,
        )

    # 3. Both MAD == 0 and IQR == 0 (constant prior history — zero spread).
    if med == _ZERO:
        if current_val == _ZERO:
            return None
        return _build_alert(
            alert_key=_safe_alert_key(["zero_spread", facility_id, pid, metric_label]),
            metric_type=f"statistical_outlier:{metric_label}",
            severity="info",
            facility_id=facility_id,
            period_id=pid,
            title_en=f"New non-zero {metric_label} after constant zero history",
            title_hi=f"लगातार शून्य इतिहास के बाद {metric_label} में नया गैर-शून्य मान",
            observed_value=f"{_fmt_num(current_val)} {unit_label}".strip(),
            expected_value=f"0 {unit_label} (zero spread)".strip(),
            method="zero_spread_from_zero",
            history_count=hist_count,
            threshold="any non-zero value after >=4 zero periods",
            evidence_ids=current_rec_ids,
            document_ids=current_doc_ids,
            suggested_action_en=f"Confirm whether {metric_label} activity started in this period or was misclassified.",
            suggested_action_hi=f"पुष्टि करें कि {metric_label} इस अवधि में नया शुरू हुआ है या गलत श्रेणी में दर्ज हुआ है।",
            explanation_en=(
                f"Prior {hist_count} periods were all 0 (MAD=0, IQR=0). Division was skipped; "
                f"observed {_fmt_num(current_val)} {unit_label} is flagged for informational review."
            ),
            explanation_hi=(
                f"पिछली {hist_count} अवधियों में मान शून्य था (MAD=0, IQR=0)। शून्य से भाग छोड़ा गया; "
                f"दर्ज मान {_fmt_num(current_val)} {unit_label} सूचना के लिए चिह्नित है।"
            ),
            seasonal_caveat_en=seas_en,
            seasonal_caveat_hi=seas_hi,
        )

    rel_shift = abs(current_val - med) / abs(med)
    if rel_shift <= _ZERO_SPREAD_SHIFT:
        return None
    shift_pct = ((current_val - med) / abs(med)) * _HUNDRED
    return _build_alert(
        alert_key=_safe_alert_key(["zero_spread_shift", facility_id, pid, metric_label]),
        metric_type=f"statistical_outlier:{metric_label}",
        severity="warning",
        facility_id=facility_id,
        period_id=pid,
        title_en=f"Material shift in {metric_label} from constant baseline",
        title_hi=f"स्थिर बेसलाइन से {metric_label} में बड़ा बदलाव",
        observed_value=f"{_fmt_num(current_val)} {unit_label}".strip(),
        expected_value=f"{_fmt_num(med)} {unit_label} (constant history, spread=0)".strip(),
        method="zero_spread_relative_shift",
        history_count=hist_count,
        threshold=f"|relative_shift| > {_fmt_num(_ZERO_SPREAD_SHIFT * _HUNDRED, 0)}%",
        evidence_ids=current_rec_ids,
        document_ids=current_doc_ids,
        suggested_action_en=f"Verify {metric_label} reading and confirm whether this shift reflects real operations.",
        suggested_action_hi=f"{metric_label} रीडिंग की जाँच करें और पुष्टि करें कि यह वास्तविक बदलाव है।",
        explanation_en=(
            f"Prior {hist_count} periods were identical ({_fmt_num(med)} {unit_label}; MAD=0, IQR=0). "
            f"Using zero_spread_relative_shift without division by zero, observed value shifted by {_fmt_num(shift_pct)}%."
        ),
        explanation_hi=(
            f"पिछली {hist_count} अवधियों में समान मान ({_fmt_num(med)} {unit_label}; MAD=0, IQR=0) था। "
            f"शून्य से भाग किए बिना सापेक्ष बदलाव {_fmt_num(shift_pct)}% पाया गया।"
        ),
        seasonal_caveat_en=seas_en,
        seasonal_caveat_hi=seas_hi,
    )


def detect_anomalies(
    *,
    facility_id: str,
    periods: Sequence[Mapping[str, Any]],
    records: Sequence[Mapping[str, Any]],
    import_batches_by_id: Mapping[str, Mapping[str, Any]] | None = None,
    snapshots_by_period: Mapping[str, Mapping[str, Any]] | None = None,
    existing_reviews_by_key: Mapping[str, Mapping[str, Any]] | None = None,
    target_period_id: Optional[str] = None,
    include_resolved: bool = True,
) -> Dict[str, Any]:
    """Runs transparent statistical & data-hygiene anomaly checks across facility history.

    Never mutates records and avoids accusatory language. Merges persisted
    ``anomaly_reviews`` states by deterministic ``alert_key``.
    """
    sorted_periods = sorted(periods, key=_period_sort_key)
    period_by_id: Dict[str, Mapping[str, Any]] = {str(p["id"]): p for p in sorted_periods if p.get("id")}
    snaps = snapshots_by_period or {}

    alerts: List[Dict[str, Any]] = []
    cross_source_seen: set[str] = set()

    # ------------------------------------------------------------------
    # Checks 1, 2, 3: Duplicates/near-duplicates, Conflicts, Unit/qty anomalies
    # ------------------------------------------------------------------
    records_by_period: Dict[str, List[Mapping[str, Any]]] = defaultdict(list)
    cross_source_groups: Dict[Tuple[str, str, str, str, str], List[Mapping[str, Any]]] = defaultdict(list)

    for rec in records:
        pid = str(rec.get("period_id") or "")
        records_by_period[pid].append(rec)
        rid = str(rec.get("id") or "")
        dup_status = _norm_token(rec.get("duplicate_status")) or "unique"
        rev_status = _norm_token(rec.get("review_status")) or "draft"
        doc_ids = [str(rec["document_id"])] if rec.get("document_id") else []
        in_scope = target_period_id is None or pid == target_period_id

        # Check 2: Contradictory quantities (conflict)
        if (dup_status == "conflict" or rev_status == "conflict") and rev_status != "excluded":
            if in_scope:
                alerts.append(
                    _build_alert(
                        alert_key=_safe_alert_key(["conflict", facility_id, pid, rid]),
                        metric_type="contradictory_quantity",
                        severity="critical",
                        facility_id=facility_id,
                        period_id=pid or None,
                        title_en="Conflicting duplicate record requires resolution",
                        title_hi="विरोधाभासी डुप्लिकेट रिकॉर्ड का समाधान आवश्यक है",
                        observed_value=f"{rec.get('quantity')} {rec.get('original_unit') or ''}".strip() or None,
                        expected_value="single consistent value per document line",
                        method="duplicate_identity_conflict_check",
                        history_count=0,
                        threshold="exact quantity/unit mismatch on same identity key",
                        evidence_ids=[rid] + ([str(rec["duplicate_of_record_id"])] if rec.get("duplicate_of_record_id") else []),
                        document_ids=doc_ids,
                        suggested_action_en="Compare both source entries and resolve via POST /api/ledger/records/{id}/resolve.",
                        suggested_action_hi="दोनों स्रोत प्रविष्टियों की तुलना करें और सही मान चुनकर विवाद हल करें।",
                        explanation_en=(
                            f"Record '{rec.get('activity_name') or rid}' shares an identity key with another entry "
                            "but reports a materially different quantity or unit. Calculations exclude unresolved conflicts from final approval."
                        ),
                        explanation_hi=(
                            f"रिकॉर्ड '{rec.get('activity_name') or rid}' की पहचान कुंजी दूसरे रिकॉर्ड से मिलती है, "
                            "पर मात्रा या यूनिट अलग है। समाधान होने तक यह अंतिम स्वीकृति को रोकता है।"
                        ),
                    )
                )

        # Check 1a: Exact duplicate / near duplicate flags
        if dup_status == "near_duplicate" and rev_status != "excluded" and in_scope:
            alerts.append(
                _build_alert(
                    alert_key=_safe_alert_key(["near_dup", facility_id, pid, rid]),
                    metric_type="near_duplicate",
                    severity="warning",
                    facility_id=facility_id,
                    period_id=pid or None,
                    title_en="Potential near-duplicate entry detected",
                    title_hi="संभावित लगभग-डुप्लिकेट प्रविष्टि मिली",
                    observed_value=f"{rec.get('quantity')} {rec.get('original_unit') or ''}".strip() or None,
                    expected_value="unique source line",
                    method="near_duplicate_similarity_check",
                    history_count=0,
                    threshold="similar document identity or quantity within +/-5%",
                    evidence_ids=[rid] + ([str(rec["duplicate_of_record_id"])] if rec.get("duplicate_of_record_id") else []),
                    document_ids=doc_ids,
                    suggested_action_en="Confirm whether this is a distinct transaction or should be excluded as a duplicate.",
                    suggested_action_hi="पुष्टि करें कि यह अलग लेनदेन है या इसे डुप्लिकेट मानकर बाहर रखना है।",
                    explanation_en=(
                        f"Record '{rec.get('activity_name') or rid}' resembles an existing entry. "
                        "Nothing was altered automatically; please review both items."
                    ),
                    explanation_hi=(
                        f"रिकॉर्ड '{rec.get('activity_name') or rid}' एक मौजूदा प्रविष्टि जैसा दिखता है। "
                        "स्वतः कोई बदलाव नहीं किया गया है; कृपया दोनों की जाँच करें।"
                    ),
                )
            )
        elif dup_status == "exact_duplicate" and in_scope:
            alerts.append(
                _build_alert(
                    alert_key=_safe_alert_key(["exact_dup", facility_id, pid, rid]),
                    metric_type="exact_duplicate",
                    severity="info",
                    facility_id=facility_id,
                    period_id=pid or None,
                    title_en="Exact duplicate entry excluded from totals",
                    title_hi="सटीक डुप्लिकेट प्रविष्टि कुल से बाहर रखी गई",
                    observed_value=f"{rec.get('quantity')} {rec.get('original_unit') or ''}".strip() or None,
                    expected_value="1 active occurrence",
                    method="duplicate_identity_exact_check",
                    history_count=0,
                    threshold="identical normalized identity key, quantity, and unit",
                    evidence_ids=[rid] + ([str(rec["duplicate_of_record_id"])] if rec.get("duplicate_of_record_id") else []),
                    document_ids=doc_ids,
                    suggested_action_en="Keep excluded entry for audit trail or verify import source did not double-send bills.",
                    suggested_action_hi="ऑडिट ट्रेल के लिए इसे बाहर रखें और देखें कि स्रोत से बिल दोबारा तो नहीं आया।",
                    explanation_en=(
                        f"Record '{rec.get('activity_name') or rid}' matches another entry exactly and is kept visible "
                        "as excluded evidence (reporting correction, not a physical reduction)."
                    ),
                    explanation_hi=(
                        f"रिकॉर्ड '{rec.get('activity_name') or rid}' दूसरे रिकॉर्ड से पूरी तरह मेल खाता है "
                        "और इसे बाहर रखे गए प्रमाण के रूप में सहेजा गया है।"
                    ),
                )
            )

        if _is_excluded_record(rec):
            continue

        # Collect for cross-source duplicate heuristic (same period, kind, normalized activity, normalized qty/unit)
        norm_qty = _dec(rec.get("normalised_quantity"))
        norm_unit = _norm_token(rec.get("normalised_unit") or rec.get("original_unit"))
        norm_act = _norm_token(rec.get("fuel_or_material_type") or rec.get("activity_name"))
        if pid and norm_qty is not None and norm_unit and norm_act:
            gkey = (pid, _norm_token(rec.get("record_kind")), norm_act, str(norm_qty.normalize()), norm_unit)
            cross_source_groups[gkey].append(rec)

        # Check 3: Unit/dimension anomalies & missing physical quantity
        if not in_scope:
            continue
        raw_qty = _dec(rec.get("quantity"))
        orig_unit = str(rec.get("original_unit") or "").strip()
        voucher_type = _norm_token(rec.get("voucher_type")) or "normal"
        amt = _dec(rec.get("amount_inr"))

        if raw_qty is None:
            amt_txt = f"INR {_fmt_num(amt)}" if amt is not None else "no amount"
            alerts.append(
                _build_alert(
                    alert_key=_safe_alert_key(["missing_qty", facility_id, pid, rid]),
                    metric_type="missing_physical_quantity",
                    severity="warning",
                    facility_id=facility_id,
                    period_id=pid or None,
                    title_en="Amount-only or blank physical quantity",
                    title_hi="केवल राशि या खाली भौतिक मात्रा",
                    observed_value=f"quantity=NULL ({amt_txt})",
                    expected_value="non-null physical quantity and unit",
                    method="physical_quantity_completeness_check",
                    history_count=0,
                    threshold="quantity must not be NULL",
                    evidence_ids=[rid],
                    document_ids=doc_ids,
                    suggested_action_en="Enter the physical consumption quantity (e.g., kWh, L, kg) from the bill or meter.",
                    suggested_action_hi="बिल या मीटर से भौतिक मात्रा (जैसे kWh, L, kg) दर्ज करें।",
                    explanation_en=(
                        f"Record '{rec.get('activity_name') or rid}' has no physical quantity and cannot be "
                        "included accurately in emissions totals using rupee spend alone."
                    ),
                    explanation_hi=(
                        f"रिकॉर्ड '{rec.get('activity_name') or rid}' में भौतिक मात्रा नहीं है; "
                        "केवल रुपये के खर्च से सटीक उत्सर्जन गणना नहीं की जा सकती।"
                    ),
                )
            )
        else:
            if not orig_unit:
                alerts.append(
                    _build_alert(
                        alert_key=_safe_alert_key(["missing_unit", facility_id, pid, rid]),
                        metric_type="unit_anomaly",
                        severity="warning",
                        facility_id=facility_id,
                        period_id=pid or None,
                        title_en="Missing physical unit",
                        title_hi="भौतिक यूनिट गायब है",
                        observed_value=f"{_fmt_num(raw_qty)} (no unit)",
                        expected_value="explicit physical unit (kWh, L, kg, m3, etc.)",
                        method="unit_dimension_check",
                        history_count=0,
                        threshold="non-empty unit required",
                        evidence_ids=[rid],
                        document_ids=doc_ids,
                        suggested_action_en="Specify the physical unit matching the invoice or meter reading.",
                        suggested_action_hi="बिल या मीटर रीडिंग के अनुसार सही भौतिक यूनिट दर्ज करें।",
                        explanation_en=f"Record '{rec.get('activity_name') or rid}' provides quantity {_fmt_num(raw_qty)} without a unit.",
                        explanation_hi=f"रिकॉर्ड '{rec.get('activity_name') or rid}' में मात्रा {_fmt_num(raw_qty)} है पर यूनिट नहीं है।",
                    )
                )
            elif norm_qty is None:
                alerts.append(
                    _build_alert(
                        alert_key=_safe_alert_key(["unconv_unit", facility_id, pid, rid]),
                        metric_type="unit_anomaly",
                        severity="warning",
                        facility_id=facility_id,
                        period_id=pid or None,
                        title_en="Unrecognized or unconvertible unit",
                        title_hi="अमान्य या अपरिवर्तनीय यूनिट",
                        observed_value=f"{_fmt_num(raw_qty)} {orig_unit}",
                        expected_value="standard energy/volume/mass/gas unit",
                        method="unit_dimension_check",
                        history_count=0,
                        threshold="must map to canonical dimension without guessing density",
                        evidence_ids=[rid],
                        document_ids=doc_ids,
                        suggested_action_en="Check unit spelling or convert using verified supplier specs (no density is guessed).",
                        suggested_action_hi="यूनिट की वर्तनी जाँचें या प्रमाणित विनिर्देश से मानक यूनिट में बदलें।",
                        explanation_en=(
                            f"Unit '{orig_unit}' on record '{rec.get('activity_name') or rid}' could not be normalized automatically."
                        ),
                        explanation_hi=(
                            f"रिकॉर्ड '{rec.get('activity_name') or rid}' की यूनिट '{orig_unit}' स्वतः सामान्यीकृत नहीं हो सकी।"
                        ),
                    )
                )
            if raw_qty < _ZERO and voucher_type not in ("credit_note", "return"):
                alerts.append(
                    _build_alert(
                        alert_key=_safe_alert_key(["neg_qty", facility_id, pid, rid]),
                        metric_type="unit_anomaly",
                        severity="warning",
                        facility_id=facility_id,
                        period_id=pid or None,
                        title_en="Negative quantity on normal voucher",
                        title_hi="सामान्य वाउचर पर ऋणात्मक मात्रा",
                        observed_value=f"{_fmt_num(raw_qty)} {orig_unit}".strip(),
                        expected_value=">= 0 for normal vouchers",
                        method="sign_convention_check",
                        history_count=0,
                        threshold="negative values allowed only on credit_note or return",
                        evidence_ids=[rid],
                        document_ids=doc_ids,
                        suggested_action_en="Confirm whether this should be marked as a credit_note/return or corrected to positive.",
                        suggested_action_hi="जाँचें कि यह क्रेडिट नोट/रिटर्न है या मात्रा को धनात्मक होना चाहिए।",
                        explanation_en=(
                            f"Record '{rec.get('activity_name') or rid}' has negative quantity {_fmt_num(raw_qty)} "
                            f"with voucher_type='{voucher_type}'."
                        ),
                        explanation_hi=(
                            f"रिकॉर्ड '{rec.get('activity_name') or rid}' में सामान्य वाउचर पर ऋणात्मक मात्रा {_fmt_num(raw_qty)} है।"
                        ),
                    )
                )

    # Check 1b: Cross-source duplicates among active records
    for gkey, grp in cross_source_groups.items():
        if len(grp) < 2:
            continue
        pid = gkey[0]
        if target_period_id is not None and pid != target_period_id:
            continue
        sources = {classify_record_source(r, import_batches_by_id)[0] for r in grp}
        batches = {str(r.get("import_batch_id") or "") for r in grp if r.get("import_batch_id")}
        docs = {str(r.get("document_id") or "") for r in grp if r.get("document_id")}
        if len(sources) > 1 or len(batches) > 1 or len(docs) > 1:
            rec_ids = sorted(str(r.get("id") or "") for r in grp if r.get("id"))
            pair_hash = hashlib.sha256("|".join(rec_ids).encode("utf-8")).hexdigest()[:16]
            akey = _safe_alert_key(["xsrc_dup", facility_id, pid, pair_hash])
            if akey in cross_source_seen:
                continue
            cross_source_seen.add(akey)
            doc_ids = sorted(docs)
            alerts.append(
                _build_alert(
                    alert_key=akey,
                    metric_type="cross_source_duplicate",
                    severity="warning",
                    facility_id=facility_id,
                    period_id=pid,
                    title_en="Possible duplicate across different entry sources",
                    title_hi="अलग-अलग स्रोतों में संभावित डुप्लिकेट रिकॉर्ड",
                    observed_value=f"{len(grp)} records ({gkey[3]} {gkey[4]})",
                    expected_value="1 active record per transaction",
                    method="cross_source_activity_quantity_match",
                    history_count=0,
                    threshold="matching period, kind, activity, and normalized quantity/unit across >=2 sources",
                    evidence_ids=rec_ids,
                    document_ids=doc_ids,
                    suggested_action_en="Check whether the same bill was entered via multiple sources (e.g., PDF + CSV/Tally) and exclude extras.",
                    suggested_action_hi="जाँचें कि क्या एक ही बिल कई स्रोतों (जैसे PDF और CSV/Tally) से दर्ज हुआ है।",
                    explanation_en=(
                        f"{len(grp)} active records in period {pid} share activity '{gkey[2]}' and quantity "
                        f"{gkey[3]} {gkey[4]} across sources {sorted(sources)}."
                    ),
                    explanation_hi=(
                        f"{len(grp)} सक्रिय रिकॉर्ड में समान गतिविधि '{gkey[2]}' और मात्रा {gkey[3]} {gkey[4]} "
                        f"विभिन्न स्रोतों {sorted(sources)} से दर्ज हैं।"
                    ),
                )
            )

    # ------------------------------------------------------------------
    # Check 4: Missing monthly utility/fuel bills across chronological span
    # ------------------------------------------------------------------
    monthly_periods = [
        p for p in sorted_periods
        if isinstance(p.get("year"), int) and isinstance(p.get("month"), int) and 1 <= int(p["month"]) <= 12
    ]
    monthly_by_ym: Dict[Tuple[int, int], Mapping[str, Any]] = {
        (int(p["year"]), int(p["month"])): p for p in monthly_periods
    }
    if len(monthly_by_ym) >= 2:
        all_indices = sorted(_ym_to_index(y, m) for y, m in monthly_by_ym)
        span = all_indices[-1] - all_indices[0] + 1
        if span <= int(ANOMALY_RULES["max_gap_span_months"]):
            present_set = set(all_indices)
            missing_yms = [_index_to_ym(i) for i in range(all_indices[0], all_indices[-1] + 1) if i not in present_set]
            for (my, mm) in missing_yms:
                if target_period_id is not None:
                    continue
                label = f"{my:04d}-{mm:02d}"
                alerts.append(
                    _build_alert(
                        alert_key=_safe_alert_key(["missing_month", facility_id, label]),
                        metric_type="missing_monthly_period",
                        severity="warning",
                        facility_id=facility_id,
                        period_id=None,
                        title_en=f"Missing monthly reporting period ({label})",
                        title_hi=f"मासिक रिपोर्टिंग अवधि गायब है ({label})",
                        observed_value=f"{label} absent",
                        expected_value="continuous monthly timeline",
                        method="chronological_month_gap_check",
                        history_count=len(monthly_by_ym),
                        threshold="gap between earliest and latest monthly period (<= 36 mo span)",
                        evidence_ids=[],
                        document_ids=[],
                        suggested_action_en=f"Create reporting period {label} and upload utility/fuel bills, or note plant shutdown.",
                        suggested_action_hi=f"{label} की अवधि बनाएँ और बिजली/ईंधन बिल जोड़ें, या शटडाउन कारण दर्ज करें।",
                        explanation_en=(
                            f"No reporting period exists for {label} between the earliest and latest monthly periods for this facility."
                        ),
                        explanation_hi=(
                            f"इस प्लांट की सबसे पुरानी और नवीनतम मासिक अवधि के बीच {label} के लिए कोई अवधि नहीं मिली।"
                        ),
                    )
                )

    # Check recurring utility/fuel bills within existing periods (only inferred when >=2 prior periods had that category).
    seen_category_periods: Dict[str, int] = Counter()
    for p in sorted_periods:
        pid = str(p["id"])
        active_in_p = [r for r in records_by_period.get(pid, []) if not _is_excluded_record(r)]
        cats_present = {_norm_token(r.get("record_kind")) for r in active_in_p}
        in_scope = target_period_id is None or pid == target_period_id
        if in_scope:
            for tracked_cat in ("electricity", "fuel_consumption"):
                if seen_category_periods[tracked_cat] >= 2 and tracked_cat not in cats_present:
                    alerts.append(
                        _build_alert(
                            alert_key=_safe_alert_key(["missing_bill", facility_id, pid, tracked_cat]),
                            metric_type="missing_recurring_bill",
                            severity="warning",
                            facility_id=facility_id,
                            period_id=pid,
                            title_en=f"No active {tracked_cat} bill in {p.get('label') or pid}",
                            title_hi=f"{p.get('label') or pid} में {tracked_cat} का कोई सक्रिय बिल नहीं",
                            observed_value="0 active records",
                            expected_value=f">= 1 {tracked_cat} record (historical continuity)",
                            method="historical_continuity_check",
                            history_count=seen_category_periods[tracked_cat],
                            threshold="category present in >= 2 prior periods",
                            evidence_ids=[],
                            document_ids=[],
                            suggested_action_en=f"Upload the missing {tracked_cat} record or note zero usage / shutdown.",
                            suggested_action_hi=f"छूटा हुआ {tracked_cat} बिल जोड़ें या शून्य उपयोग / शटडाउन नोट करें।",
                            explanation_en=(
                                f"'{tracked_cat}' appeared in {seen_category_periods[tracked_cat]} prior period(s) "
                                f"but has no active records in {p.get('label') or pid}."
                            ),
                            explanation_hi=(
                                f"'{tracked_cat}' पिछली {seen_category_periods[tracked_cat]} अवधियों में था, "
                                f"परंतु {p.get('label') or pid} में कोई सक्रिय रिकॉर्ड नहीं है।"
                            ),
                        )
                    )
        for tracked_cat in ("electricity", "fuel_consumption"):
            if tracked_cat in cats_present:
                seen_category_periods[tracked_cat] += 1

    # ------------------------------------------------------------------
    # Build aggregated chronological series per period (no unit mixing!)
    # ------------------------------------------------------------------
    series_points: Dict[str, List[Tuple[Mapping[str, Any], Decimal, List[str], List[str]]]] = defaultdict(list)
    series_units: Dict[str, str] = {}
    period_elec_kwh: Dict[str, Decimal] = {}
    period_energy_docs: Dict[str, List[str]] = defaultdict(list)
    period_energy_recs: Dict[str, List[str]] = defaultdict(list)

    for p in sorted_periods:
        pid = str(p["id"])
        active_in_p = [r for r in records_by_period.get(pid, []) if not _is_excluded_record(r)]

        elec_sum = _ZERO
        elec_count = 0
        elec_amt_for_tariff = _ZERO
        elec_kwh_for_tariff = _ZERO
        elec_recs: List[str] = []
        elec_docs: List[str] = []
        tariff_recs: List[str] = []
        tariff_docs: List[str] = []

        bucket_sums: Dict[Tuple[str, str], Decimal] = defaultdict(lambda: _ZERO)
        bucket_recs: Dict[Tuple[str, str], List[str]] = defaultdict(list)
        bucket_docs: Dict[Tuple[str, str], List[str]] = defaultdict(list)

        for r in active_in_p:
            rid = str(r.get("id") or "")
            did = str(r["document_id"]) if r.get("document_id") else None
            rk = _norm_token(r.get("record_kind"))
            norm_q = _dec(r.get("normalised_quantity"))
            if norm_q is None:
                norm_q = _dec(r.get("quantity"))
            norm_u = str(r.get("normalised_unit") or r.get("original_unit") or "").strip()
            amt = _dec(r.get("amount_inr"))
            if norm_q is None or not norm_u:
                continue

            if rk == "electricity" and _norm_token(norm_u) in ("kwh", "unit", "units"):
                elec_sum += norm_q
                elec_count += 1
                elec_recs.append(rid)
                period_energy_recs[pid].append(rid)
                if did:
                    elec_docs.append(did)
                    period_energy_docs[pid].append(did)
                if amt is not None and amt > _ZERO and norm_q > _ZERO:
                    elec_amt_for_tariff += amt
                    elec_kwh_for_tariff += norm_q
                    tariff_recs.append(rid)
                    if did:
                        tariff_docs.append(did)
            elif rk in ("fuel_consumption", "material_purchase"):
                mat_tok = _norm_token(r.get("fuel_or_material_type") or r.get("activity_name")) or rk
                prefix = "fuel" if rk == "fuel_consumption" else "material"
                key_label = f"{prefix}:{mat_tok}"
                bkey = (key_label, norm_u)
                bucket_sums[bkey] += norm_q
                bucket_recs[bkey].append(rid)
                bucket_docs[bkey].extend([did] if did else [])
                if rk == "fuel_consumption":
                    period_energy_recs[pid].append(rid)
                    if did:
                        period_energy_docs[pid].append(did)

        if elec_count > 0:
            period_elec_kwh[pid] = elec_sum
            skey = "electricity_kwh"
            series_units[skey] = "kWh"
            in_scope = target_period_id is None or pid == target_period_id
            if in_scope:
                hit = _detect_series_outlier(
                    metric_label=skey,
                    unit_label="kWh",
                    history_points=series_points[skey],
                    current_period=p,
                    current_val=elec_sum,
                    current_rec_ids=elec_recs,
                    current_doc_ids=elec_docs,
                    facility_id=facility_id,
                )
                if hit:
                    alerts.append(hit)
            series_points[skey].append((p, elec_sum, elec_recs, elec_docs))

        if elec_kwh_for_tariff > _ZERO and elec_amt_for_tariff > _ZERO:
            tariff = elec_amt_for_tariff / elec_kwh_for_tariff
            skey = "electricity_tariff_inr_per_kwh"
            series_units[skey] = "INR/kWh"
            in_scope = target_period_id is None or pid == target_period_id
            if in_scope:
                hit = _detect_series_outlier(
                    metric_label=skey,
                    unit_label="INR/kWh",
                    history_points=series_points[skey],
                    current_period=p,
                    current_val=tariff,
                    current_rec_ids=tariff_recs,
                    current_doc_ids=tariff_docs,
                    facility_id=facility_id,
                )
                if hit:
                    alerts.append(hit)
            series_points[skey].append((p, tariff, tariff_recs, tariff_docs))

        for (key_label, unit_str), total_q in sorted(bucket_sums.items()):
            skey = f"{key_label}({unit_str})"
            series_units[skey] = unit_str
            in_scope = target_period_id is None or pid == target_period_id
            if in_scope:
                hit = _detect_series_outlier(
                    metric_label=skey,
                    unit_label=unit_str,
                    history_points=series_points[skey],
                    current_period=p,
                    current_val=total_q,
                    current_rec_ids=bucket_recs[(key_label, unit_str)],
                    current_doc_ids=bucket_docs[(key_label, unit_str)],
                    facility_id=facility_id,
                )
                if hit:
                    alerts.append(hit)
            series_points[skey].append((p, total_q, bucket_recs[(key_label, unit_str)], bucket_docs[(key_label, unit_str)]))

    # ------------------------------------------------------------------
    # Check 6: Repeated identical non-zero values (>= 3 consecutive periods)
    # ------------------------------------------------------------------
    rep_min = int(ANOMALY_RULES["repeated_value_min_periods"])
    rep_warn = int(ANOMALY_RULES["repeated_value_warning_periods"])
    for skey, pts in series_points.items():
        if len(pts) < rep_min:
            continue
        unit_label = series_units.get(skey, "")
        run: List[Tuple[Mapping[str, Any], Decimal, List[str], List[str]]] = []
        runs: List[List[Tuple[Mapping[str, Any], Decimal, List[str], List[str]]]] = []
        for pt in pts:
            val = pt[1]
            if val == _ZERO:
                if len(run) >= rep_min:
                    runs.append(run)
                run = []
                continue
            if not run or pt[1] == run[-1][1]:
                run.append(pt)
            else:
                if len(run) >= rep_min:
                    runs.append(run)
                run = [pt]
        if len(run) >= rep_min:
            runs.append(run)

        for rgroup in runs:
            last_p = rgroup[-1][0]
            last_pid = str(last_p.get("id") or "")
            if target_period_id is not None and not any(str(x[0].get("id") or "") == target_period_id for x in rgroup):
                continue
            all_rids = [rid for x in rgroup for rid in x[2]]
            all_dids = [did for x in rgroup for did in x[3]]
            p_labels = [str(x[0].get("label") or x[0].get("id")) for x in rgroup]
            val_txt = f"{_fmt_num(rgroup[0][1])} {unit_label}".strip()
            alerts.append(
                _build_alert(
                    alert_key=_safe_alert_key(["repeat", facility_id, last_pid, skey, str(len(rgroup))]),
                    metric_type=f"repeated_identical_value:{skey}",
                    severity="warning" if len(rgroup) >= rep_warn else "info",
                    facility_id=facility_id,
                    period_id=last_pid or None,
                    title_en=f"Identical {skey} repeated for {len(rgroup)} consecutive periods",
                    title_hi=f"{skey} का समान मान लगातार {len(rgroup)} अवधियों में दोहराया गया",
                    observed_value=f"{val_txt} x{len(rgroup)} periods",
                    expected_value="meter-based period variation",
                    method="repeated_identical_nonzero_run",
                    history_count=len(rgroup),
                    threshold=f">= {rep_min} consecutive identical non-zero periods",
                    evidence_ids=all_rids,
                    document_ids=all_dids,
                    suggested_action_en="Verify these are actual meter/invoice readings rather than carried-forward estimates.",
                    suggested_action_hi="पुष्टि करें कि ये वास्तविक मीटर/बिल रीडिंग हैं, न कि कॉपी किए गए अनुमानित मान।",
                    explanation_en=(
                        f"'{skey}' recorded the exact value {val_txt} across consecutive periods: {', '.join(p_labels)}. "
                        "This is a quality check prompt, not an accusation."
                    ),
                    explanation_hi=(
                        f"'{skey}' में लगातार अवधियों ({', '.join(p_labels)}) के दौरान बिल्कुल समान मान {val_txt} दर्ज हुआ है। "
                        "यह केवल डेटा सत्यापन संकेत है।"
                    ),
                )
            )

    # ------------------------------------------------------------------
    # Check 7: Production output mismatches
    # ------------------------------------------------------------------
    prev_prod_by_unit: Dict[str, Tuple[Mapping[str, Any], Decimal]] = {}
    for p in sorted_periods:
        pid = str(p["id"])
        prod_q = _dec(p.get("production_quantity"))
        prod_u = _norm_token(p.get("production_unit"))
        elec_q = period_elec_kwh.get(pid)
        has_pos_energy = bool((elec_q is not None and elec_q > _ZERO) or bool(period_energy_recs.get(pid)))
        in_scope = target_period_id is None or pid == target_period_id

        if prod_q is not None and prod_q == _ZERO and has_pos_energy and in_scope:
            alerts.append(
                _build_alert(
                    alert_key=_safe_alert_key(["prod_zero", facility_id, pid]),
                    metric_type="production_output_mismatch",
                    severity="warning",
                    facility_id=facility_id,
                    period_id=pid,
                    title_en="Zero production output with positive energy consumption",
                    title_hi="शून्य उत्पादन के साथ धनात्मक ऊर्जा खपत",
                    observed_value=f"production=0, electricity={_fmt_num(elec_q)} kWh" if elec_q is not None else "production=0 with active fuel/energy",
                    expected_value="positive output or shutdown/maintenance note",
                    method="zero_output_with_consumption_check",
                    history_count=0,
                    threshold="production_quantity == 0 while energy > 0",
                    evidence_ids=period_energy_recs.get(pid, []),
                    document_ids=period_energy_docs.get(pid, []),
                    suggested_action_en="Verify production quantity or record baseload/maintenance shutdown context.",
                    suggested_action_hi="उत्पादन मात्रा जाँचें या मेंटेनेंस/बेसलोड शटडाउन का विवरण जोड़ें।",
                    explanation_en=(
                        f"Period {p.get('label') or pid} logs zero production output alongside active energy use."
                    ),
                    explanation_hi=(
                        f"अवधि {p.get('label') or pid} में शून्य उत्पादन दर्ज है जबकि ऊर्जा खपत सक्रिय है।"
                    ),
                )
            )
        elif prod_q is not None and prod_q > _ZERO and prod_u:
            prev = prev_prod_by_unit.get(prod_u)
            if prev is not None and in_scope:
                prev_p, prev_q = prev
                if prev_q > _ZERO:
                    prod_delta = (prod_q - prev_q) / prev_q
                    if abs(prod_delta) > _PROD_JUMP:
                        prev_pid = str(prev_p["id"])
                        prev_elec = period_elec_kwh.get(prev_pid)
                        energy_note_en = ""
                        energy_note_hi = ""
                        if prev_elec is not None and prev_elec > _ZERO and elec_q is not None:
                            elec_delta = (elec_q - prev_elec) / prev_elec
                            if abs(elec_delta) < _FLAT_ENERGY:
                                energy_note_en = (
                                    f" Meanwhile electricity stayed relatively flat ({_fmt_num(elec_delta * _HUNDRED)}%)."
                                )
                                energy_note_hi = (
                                    f" जबकि बिजली खपत लगभग स्थिर रही ({_fmt_num(elec_delta * _HUNDRED)}%)।"
                                )
                        alerts.append(
                            _build_alert(
                                alert_key=_safe_alert_key(["prod_jump", facility_id, pid, prod_u]),
                                metric_type="production_output_mismatch",
                                severity="warning",
                                facility_id=facility_id,
                                period_id=pid,
                                title_en=f"Large production output shift ({_fmt_num(prod_delta * _HUNDRED)}%)",
                                title_hi=f"उत्पादन मात्रा में बड़ा बदलाव ({_fmt_num(prod_delta * _HUNDRED)}%)",
                                observed_value=f"{_fmt_num(prod_q)} {p.get('production_unit')}",
                                expected_value=f"prior {_fmt_num(prev_q)} {prev_p.get('production_unit')}",
                                method="period_over_period_production_check",
                                history_count=1,
                                threshold=f"|change| > {_fmt_num(_PROD_JUMP * _HUNDRED, 0)}% (same unit)",
                                evidence_ids=period_energy_recs.get(pid, []),
                                document_ids=period_energy_docs.get(pid, []),
                                suggested_action_en="Confirm production unit consistency, product mix changes, or data entry typos.",
                                suggested_action_hi="उत्पादन यूनिट, उत्पाद मिश्रण बदलाव या टाइपिंग त्रुटि की जाँच करें।",
                                explanation_en=(
                                    f"Production output changed from {_fmt_num(prev_q)} to {_fmt_num(prod_q)} "
                                    f"{p.get('production_unit')} ({_fmt_num(prod_delta * _HUNDRED)}%) vs {prev_p.get('label') or prev_pid}."
                                    + energy_note_en
                                ),
                                explanation_hi=(
                                    f"उत्पादन {_fmt_num(prev_q)} से बदलकर {_fmt_num(prod_q)} {p.get('production_unit')} "
                                    f"({_fmt_num(prod_delta * _HUNDRED)}%) हुआ ({prev_p.get('label') or prev_pid} की तुलना में)।"
                                    + energy_note_hi
                                ),
                            )
                        )
            prev_prod_by_unit[prod_u] = (p, prod_q)

    # ------------------------------------------------------------------
    # Check 8: Unusual intensity jumps or sharp emissions drops (>35%)
    # ------------------------------------------------------------------
    prior_totals: List[Decimal] = []
    prior_intensities_by_unit: Dict[str, List[Decimal]] = defaultdict(list)

    for p in sorted_periods:
        pid = str(p["id"])
        snap = snaps.get(pid)
        if not snap:
            continue
        tot = _dec(snap.get("total_tco2e"))
        inten = _dec(snap.get("intensity_per_unit"))
        inten_u = _norm_token(snap.get("production_unit"))
        in_scope = target_period_id is None or pid == target_period_id

        if tot is not None and prior_totals and in_scope:
            ref_tot = _decimal_median(prior_totals) if len(prior_totals) >= 4 else prior_totals[-1]
            ref_label = "median" if len(prior_totals) >= 4 else "prior period"
            if ref_tot > _ZERO:
                delta_ratio = (tot - ref_tot) / ref_tot
                if abs(delta_ratio) > _EMISSIONS_SHIFT:
                    direction_en = "drop" if delta_ratio < _ZERO else "jump"
                    direction_hi = "गिरावट" if delta_ratio < _ZERO else "उछाल"
                    alerts.append(
                        _build_alert(
                            alert_key=_safe_alert_key(["emissions_shift", facility_id, pid]),
                            metric_type="emissions_shift",
                            severity="warning",
                            facility_id=facility_id,
                            period_id=pid,
                            title_en=f"Sharp emissions {direction_en} ({_fmt_num(delta_ratio * _HUNDRED)}%)",
                            title_hi=f"उत्सर्जन में तेज़ {direction_hi} ({_fmt_num(delta_ratio * _HUNDRED)}%)",
                            observed_value=f"{_fmt_num(tot)} tCO2e",
                            expected_value=f"{ref_label} {_fmt_num(ref_tot)} tCO2e",
                            method="emissions_median_or_prior_shift",
                            history_count=len(prior_totals),
                            threshold=f"|change| > {_fmt_num(_EMISSIONS_SHIFT * _HUNDRED, 0)}%",
                            evidence_ids=period_energy_recs.get(pid, []),
                            document_ids=period_energy_docs.get(pid, []),
                            suggested_action_en="Check for missing bills, factor version changes, duplicate exclusions, or real output shifts.",
                            suggested_action_hi="छूटे बिल, फैक्टर संस्करण बदलाव, डुप्लिकेट बहिष्करण या उत्पादन बदलाव की जाँच करें।",
                            explanation_en=(
                                f"Total emissions ({_fmt_num(tot)} tCO2e) shifted by {_fmt_num(delta_ratio * _HUNDRED)}% "
                                f"relative to {ref_label} ({_fmt_num(ref_tot)} tCO2e). Note: a sharp drop may be caused by missing bills "
                                "or reporting corrections rather than physical reduction."
                            ),
                            explanation_hi=(
                                f"कुल उत्सर्जन ({_fmt_num(tot)} tCO2e) में {ref_label} ({_fmt_num(ref_tot)} tCO2e) की तुलना में "
                                f"{_fmt_num(delta_ratio * _HUNDRED)}% बदलाव है। ध्यान दें: तेज़ गिरावट छूटे बिल या सुधार के कारण भी हो सकती है।"
                            ),
                        )
                    )
        if tot is not None:
            prior_totals.append(tot)

        if inten is not None and inten_u:
            prior_int = prior_intensities_by_unit[inten_u]
            if prior_int and in_scope:
                ref_int = _decimal_median(prior_int) if len(prior_int) >= 4 else prior_int[-1]
                ref_label = "median" if len(prior_int) >= 4 else "prior period"
                if ref_int > _ZERO:
                    delta_ratio = (inten - ref_int) / ref_int
                    if abs(delta_ratio) > _EMISSIONS_SHIFT:
                        alerts.append(
                            _build_alert(
                                alert_key=_safe_alert_key(["intensity_shift", facility_id, pid, inten_u]),
                                metric_type="intensity_shift",
                                severity="warning",
                                facility_id=facility_id,
                                period_id=pid,
                                title_en=f"Unusual emissions intensity shift ({_fmt_num(delta_ratio * _HUNDRED)}%)",
                                title_hi=f"उत्सर्जन तीव्रता में असामान्य बदलाव ({_fmt_num(delta_ratio * _HUNDRED)}%)",
                                observed_value=f"{_fmt_num(inten, 4)} tCO2e/{snap.get('production_unit')}",
                                expected_value=f"{ref_label} {_fmt_num(ref_int, 4)} tCO2e/{snap.get('production_unit')}",
                                method="intensity_median_or_prior_shift",
                                history_count=len(prior_int),
                                threshold=f"|change| > {_fmt_num(_EMISSIONS_SHIFT * _HUNDRED, 0)}% (compatible unit)",
                                evidence_ids=period_energy_recs.get(pid, []),
                                document_ids=period_energy_docs.get(pid, []),
                                suggested_action_en="Verify denominator production output, product mix, energy bills, and emission factor versions.",
                                suggested_action_hi="उत्पादन मात्रा, उत्पाद मिश्रण, ऊर्जा बिल और एमिशन फैक्टर संस्करण की जाँच करें।",
                                explanation_en=(
                                    f"Emissions intensity ({_fmt_num(inten, 4)} tCO2e/{snap.get('production_unit')}) shifted by "
                                    f"{_fmt_num(delta_ratio * _HUNDRED)}% vs {ref_label} ({_fmt_num(ref_int, 4)})."
                                ),
                                explanation_hi=(
                                    f"उत्सर्जन तीव्रता ({_fmt_num(inten, 4)} tCO2e/{snap.get('production_unit')}) में "
                                    f"{ref_label} ({_fmt_num(ref_int, 4)}) से {_fmt_num(delta_ratio * _HUNDRED)}% बदलाव है।"
                                ),
                            )
                        )
            prior_int.append(inten)

    # ------------------------------------------------------------------
    # Merge persisted anomaly_reviews states
    # ------------------------------------------------------------------
    reviews = existing_reviews_by_key or {}
    merged: List[Dict[str, Any]] = []
    for alert in alerts:
        rev = reviews.get(alert["alert_key"])
        if rev:
            alert["review_status"] = str(rev.get("status") or "open")
            alert["reason"] = rev.get("reason")
            alert["reviewed_by_user_id"] = rev.get("reviewed_by_user_id")
            r_at = rev.get("reviewed_at")
            alert["reviewed_at"] = r_at.isoformat() if isinstance(r_at, datetime) else (str(r_at) if r_at else None)
        if not include_resolved and alert["review_status"] in ("resolved", "dismissed"):
            continue
        merged.append(alert)

    # Sort critical -> warning -> info, then by alert_key for determinism.
    sev_rank = {"critical": 0, "warning": 1, "info": 2}
    merged.sort(key=lambda a: (sev_rank.get(a["severity"], 9), a["alert_key"]))

    counts_by_severity = Counter(a["severity"] for a in merged)
    counts_by_status = Counter(a["review_status"] for a in merged)

    return {
        "facility_id": facility_id,
        "period_id": target_period_id,
        "alert_count": len(merged),
        "counts_by_severity": {
            "critical": counts_by_severity.get("critical", 0),
            "warning": counts_by_severity.get("warning", 0),
            "info": counts_by_severity.get("info", 0),
        },
        "counts_by_status": {
            "open": counts_by_status.get("open", 0),
            "acknowledged": counts_by_status.get("acknowledged", 0),
            "resolved": counts_by_status.get("resolved", 0),
            "dismissed": counts_by_status.get("dismissed", 0),
        },
        "rules": dict(ANOMALY_RULES),
        "disclaimer": (
            "Statistical and completeness anomaly prompts are for internal review only; "
            "they never accuse fraud or silently alter activity records."
        ),
        "alerts": merged,
    }
