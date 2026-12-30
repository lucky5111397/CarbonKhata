"""Ledger identity, duplicate/conflict detection, Indian number parsing,
RFC-4180 CSV import/export (formula-injection safe), and approval invalidation.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .emission_engine import UnitConversionError, normalize_to_base_unit, to_decimal
from .factor_registry import normalize_activity_key

_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_VALID_ENTRY_METHODS = frozenset({
    "manual",
    "voice_local",
    "document_extraction",
    "csv_ledger",
    "csv_stage",
    "tally_xml",
    "tally_csv",
})
_VALID_ESTIMATION_STATUSES = frozenset({
    "measured",
    "estimated",
    "supplier_reported",
    "unknown",
})


def format_unit_conversion_note(
    quantity: Optional[Decimal],
    original_unit: Optional[str],
    normalised_quantity: Optional[Decimal],
    normalised_unit: Optional[str],
) -> Optional[str]:
    """Build a concise human-readable unit conversion note for audit lineage."""
    if quantity is None:
        return None
    orig_u = (original_unit or "").strip()
    norm_u = (normalised_unit or "").strip()
    if not orig_u:
        return None
    if normalised_quantity is None or not norm_u:
        return f"Unit '{orig_u}' could not be converted automatically."[:255]
    if orig_u == norm_u and quantity == normalised_quantity:
        return None
    q_str = format(quantity.normalize(), "f") if quantity != Decimal("0") else "0"
    n_str = format(normalised_quantity.normalize(), "f") if normalised_quantity != Decimal("0") else "0"
    return f"Converted {q_str} {orig_u} -> {n_str} {norm_u}."[:255]


def normalize_entry_method(raw: Optional[str], *, default: str = "manual") -> str:
    val = (raw or "").strip().lower()
    return val if val in _VALID_ENTRY_METHODS else default


def normalize_estimation_status(raw: Optional[str], *, default: str = "unknown") -> str:
    val = (raw or "").strip().lower()
    return val if val in _VALID_ESTIMATION_STATUSES else default
_MATERIAL_EDIT_FIELDS = (
    "quantity",
    "unit",
    "activity_type",
    "activity_name",
    "fuel_or_material_type",
    "activity",
    "record_kind",
    "duplicate_status",
    "is_excluded",
    "factor_code",
    "factor_version_tag",
    "locked_factor_value",
    "locked_factor_unit",
    "scope",
    "period_id",
    "period",
    "facility_id",
    "issuer",
    "document_type",
    "document_number",
    "line_number",
    "linked_consumption_id",
)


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


def normalize_identity_token(value: Optional[Any]) -> str:
    """Normalizes whitespace, case, and punctuation while callers retain original text."""
    if value is None:
        return ""
    text = str(value).strip().lower()
    text = re.sub(r"[\s\-_/.,:;]+", "", text)
    text = re.sub(r"[^a-z0-9]", "", text)
    return text


def build_duplicate_identity_key(
    org_id: Optional[Any],
    facility_id: Optional[Any],
    issuer: Optional[Any],
    document_type: Optional[Any],
    document_number: Optional[Any],
    line_number: Optional[Any],
    period_or_fy: Optional[Any],
) -> str:
    """Builds canonical duplicate identity key retaining deterministic structure."""
    line_str = str(line_number).strip() if line_number is not None and str(line_number).strip() != "" else ""
    if line_str.isdigit():
        line_str = str(int(line_str))
    parts = [
        normalize_identity_token(org_id),
        normalize_identity_token(facility_id),
        normalize_identity_token(issuer),
        normalize_identity_token(document_type),
        normalize_identity_token(document_number),
        normalize_identity_token(line_str),
        normalize_identity_token(period_or_fy),
    ]
    return "|".join(parts)


def hash_duplicate_identity_key(identity_key: str) -> str:
    return hashlib.sha256(identity_key.encode("utf-8")).hexdigest()


def parse_indian_number(raw: Any) -> Optional[Decimal]:
    """Parses Indian-formatted numbers like ``₹ 1,00,000.50``, ``(1,200)``, ``500 CR``.

    Returns ``None`` for blank/missing values and raises ``ValueError`` on invalid text.
    """
    if raw is None:
        return None
    if isinstance(raw, bool):
        raise ValueError("Boolean is not a valid number.")
    if isinstance(raw, Decimal):
        if not raw.is_finite():
            raise ValueError("Enter a finite number.")
        return raw
    if isinstance(raw, (int, float)):
        return to_decimal(raw)

    text = str(raw).strip()
    if text == "":
        return None

    # Normalize unicode spaces and dashes
    text = text.replace("\u00a0", " ").replace("\u2212", "-").replace("–", "-")
    text = text.strip()

    negative = False
    # Parentheses accounting negative format: (1,000.50)
    if text.startswith("(") and text.endswith(")"):
        negative = True
        text = text[1:-1].strip()

    # Trailing CR / DR markers
    upper = text.upper()
    if upper.endswith(" CR"):
        negative = True
        text = text[:-3].strip()
    elif upper.endswith(" DR"):
        text = text[:-3].strip()
    elif re.match(r"^[0-9,.\s₹RsINR]+CR$", upper):
        negative = True
        text = re.sub(r"CR$", "", text, flags=re.IGNORECASE).strip()

    # Strip currency symbols & labels
    text = re.sub(r"₹|Rs\.?|INR", "", text, flags=re.IGNORECASE).strip()
    text = text.replace(" ", "")

    if text.startswith("-"):
        negative = not negative
        text = text[1:]
    elif text.startswith("+"):
        text = text[1:]

    # Remove Indian/international grouping commas
    text = text.replace(",", "")
    if not text or not re.fullmatch(r"\d+(\.\d+)?", text):
        raise ValueError(f"Unparseable numeric string: {raw!r}.")

    try:
        dec = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid numeric string: {raw!r}.") from exc

    if not dec.is_finite():
        raise ValueError("Non-finite numeric value is not allowed.")
    return -dec if negative and dec != Decimal("0") else dec


def sanitize_csv_cell(value: Any) -> str:
    """Neutralizes spreadsheet formula injection by prefixing leading dangerous chars."""
    if value is None:
        return ""
    text = str(value)
    if not text:
        return ""
    stripped = text.lstrip(" ")
    if text.startswith(_CSV_FORMULA_PREFIXES) or (stripped and stripped.startswith(_CSV_FORMULA_PREFIXES)):
        return "'" + text
    return text


def export_rows_to_csv(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    """Exports rows to RFC-4180 CSV with formula-injection neutralization."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n", quoting=csv.QUOTE_MINIMAL)
    writer.writerow([sanitize_csv_cell(h) for h in headers])
    for row in rows:
        writer.writerow([sanitize_csv_cell(cell) for cell in row])
    return buf.getvalue()


def _normalized_qty_and_unit(rec: Any) -> Tuple[Optional[Decimal], Optional[str], bool]:
    raw_qty = _get(rec, "quantity", default=None)
    raw_unit = _get(rec, "unit", default="")
    try:
        dec_qty = parse_indian_number(raw_qty) if isinstance(raw_qty, str) else to_decimal(raw_qty)
    except ValueError:
        return None, None, False
    if dec_qty is None:
        return None, str(raw_unit or "").strip() or None, False
    unit_str = str(raw_unit or "").strip()
    if not unit_str:
        return dec_qty, None, False
    try:
        norm_qty, norm_unit = normalize_to_base_unit(dec_qty, unit_str)
        return norm_qty, norm_unit, True
    except UnitConversionError:
        return dec_qty, unit_str.lower(), False


def _quantities_match(
    rec_a: Any,
    rec_b: Any,
    tolerance_ratio: Decimal,
) -> Tuple[bool, str]:
    qa, ua, oka = _normalized_qty_and_unit(rec_a)
    qb, ub, okb = _normalized_qty_and_unit(rec_b)
    if qa is None or qb is None:
        return False, "Missing or unparseable quantity."
    if not oka or not okb:
        if ua == ub and qa == qb:
            return True, "Matched raw quantity and unit."
        return False, "Unconvertible or mismatched units."
    if ua != ub:
        return False, f"Unit mismatch ({ua} vs {ub})."
    if qa == qb:
        return True, "Exact normalized quantity and unit match."
    denom = max(abs(qa), abs(qb))
    if denom == Decimal("0"):
        return True, "Both quantities are zero."
    diff_ratio = abs(qa - qb) / denom
    if diff_ratio <= tolerance_ratio:
        return True, f"Normalized quantities match within {tolerance_ratio * 100}% tolerance."
    return False, f"Quantity mismatch ({qa} {ua} vs {qb} {ub})."


def detect_duplicates_and_conflicts(
    incoming_records: Sequence[Any],
    existing_records: Optional[Sequence[Any]] = None,
    *,
    exact_tolerance_ratio: Decimal = Decimal("0"),
    near_duplicate_tolerance_ratio: Decimal = Decimal("0.05"),
) -> Dict[str, Any]:
    """Classifies incoming records as unique, exact_duplicate, conflict, or near_duplicate.

    - Exact repeat across CSV/PDF imports -> ``exact_duplicate`` / ``excluded``
      (keeps excluded evidence visible).
    - Same identity with materially different quantity or unit -> ``conflict``
      (blocks approval until resolved).
    - Same facility/issuer/activity/date-or-period with qty ±5% or similar doc no
      -> ``near_duplicate`` for review (never deletes).
    """
    existing = list(existing_records or [])
    by_key: Dict[str, List[Tuple[str, Any]]] = {}
    pool: List[Tuple[str, Any]] = []

    def _index_record(rec: Any, source_label: str) -> str:
        key = build_duplicate_identity_key(
            _get(rec, "org_id", default=""),
            _get(rec, "facility_id", default=""),
            _get(rec, "issuer", default=""),
            _get(rec, "document_type", default=""),
            _get(rec, "document_number", default=""),
            _get(rec, "line_number", default=""),
            _get(rec, "period_id", "period", "period_or_fy", default=""),
        )
        # Only use strict identity indexing when issuer or doc_number is present
        has_doc_identity = bool(
            normalize_identity_token(_get(rec, "document_number", default=""))
        )
        if has_doc_identity:
            by_key.setdefault(key, []).append((source_label, rec))
        pool.append((source_label, rec))
        return key

    for rec in existing:
        _index_record(rec, "existing")

    results: List[Dict[str, Any]] = []
    affected_existing_conflict_ids: set[str] = set()

    for idx, rec in enumerate(incoming_records):
        rec_id = str(_get(rec, "id", default=f"incoming-{idx + 1}"))
        key = build_duplicate_identity_key(
            _get(rec, "org_id", default=""),
            _get(rec, "facility_id", default=""),
            _get(rec, "issuer", default=""),
            _get(rec, "document_type", default=""),
            _get(rec, "document_number", default=""),
            _get(rec, "line_number", default=""),
            _get(rec, "period_id", "period", "period_or_fy", default=""),
        )
        has_doc_identity = bool(
            normalize_identity_token(_get(rec, "document_number", default=""))
        )

        outcome: Dict[str, Any] = {
            "index": idx,
            "record_id": rec_id,
            "duplicate_identity_key": key,
            "duplicate_identity_hash": hash_duplicate_identity_key(key),
            "duplicate_status": "unique",
            "review_status": "pending",
            "matched_record_id": None,
            "blocks_approval": False,
            "reason": "No duplicate or conflict detected.",
        }

        if has_doc_identity and key in by_key:
            matched_src, matched_rec = by_key[key][0]
            matched_id = str(_get(matched_rec, "id", default=""))
            same_qty, detail = _quantities_match(rec, matched_rec, exact_tolerance_ratio)
            if same_qty:
                outcome.update(
                    {
                        "duplicate_status": "exact_duplicate",
                        "review_status": "excluded",
                        "matched_record_id": matched_id,
                        "blocks_approval": False,
                        "reason": f"Exact repeat of {matched_id or matched_src}; kept as excluded evidence.",
                    }
                )
            else:
                outcome.update(
                    {
                        "duplicate_status": "conflict",
                        "review_status": "conflict",
                        "matched_record_id": matched_id,
                        "blocks_approval": True,
                        "reason": f"Same document identity as {matched_id or matched_src} with differing values: {detail}",
                    }
                )
                if matched_src == "existing" and matched_id:
                    affected_existing_conflict_ids.add(matched_id)
        else:
            # Near-duplicate check across existing + earlier incoming records
            org_tok = normalize_identity_token(_get(rec, "org_id", default=""))
            fac_tok = normalize_identity_token(_get(rec, "facility_id", default=""))
            iss_tok = normalize_identity_token(_get(rec, "issuer", default=""))
            act_tok = normalize_activity_key(
                str(_get(rec, "fuel_or_material_type", "activity_type", "activity_name", "activity", default=""))
            )
            date_tok = str(_get(rec, "activity_date", "period_id", "period", default="")).strip().lower()
            doc_tok = normalize_identity_token(_get(rec, "document_number", default=""))

            for cand_src, cand in pool:
                if normalize_identity_token(_get(cand, "org_id", default="")) != org_tok:
                    continue
                if normalize_identity_token(_get(cand, "facility_id", default="")) != fac_tok:
                    continue
                cand_act = normalize_activity_key(
                    str(_get(cand, "fuel_or_material_type", "activity_type", "activity_name", "activity", default=""))
                )
                if not act_tok or cand_act != act_tok:
                    continue
                cand_iss = normalize_identity_token(_get(cand, "issuer", default=""))
                cand_date = str(_get(cand, "activity_date", "period_id", "period", default="")).strip().lower()
                cand_doc = normalize_identity_token(_get(cand, "document_number", default=""))

                same_issuer = (iss_tok == cand_iss) if (iss_tok or cand_iss) else True
                same_when = bool(date_tok and cand_date and date_tok == cand_date)
                doc_similar = False
                if doc_tok and cand_doc and doc_tok != cand_doc:
                    sim = SequenceMatcher(None, doc_tok, cand_doc).ratio()
                    doc_similar = sim >= 0.80

                within_5pct, _ = _quantities_match(rec, cand, near_duplicate_tolerance_ratio)
                if same_issuer and ((same_when and within_5pct) or (doc_similar and within_5pct)):
                    cand_id = str(_get(cand, "id", default=""))
                    outcome.update(
                        {
                            "duplicate_status": "near_duplicate",
                            "review_status": "needs_review",
                            "matched_record_id": cand_id,
                            "blocks_approval": False,
                            "reason": (
                                f"Possible near duplicate of {cand_id or cand_src} "
                                "(similar issuer/activity/date or document number within ±5% quantity)."
                            ),
                        }
                    )
                    break

        results.append(outcome)
        # Index incoming record (except conflicts already tied to the same key so 3rd copy still compares)
        _index_record(rec, "incoming")

    return {
        "results": results,
        "affected_existing_conflict_ids": sorted(affected_existing_conflict_ids),
        "exact_duplicate_count": sum(1 for r in results if r["duplicate_status"] == "exact_duplicate"),
        "conflict_count": sum(1 for r in results if r["duplicate_status"] == "conflict"),
        "near_duplicate_count": sum(1 for r in results if r["duplicate_status"] == "near_duplicate"),
        "blocks_approval": any(r["blocks_approval"] for r in results),
    }


def link_fuel_purchase_and_consumption(records: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Links fuel_purchase rows to matching fuel_consumption logs to avoid double counting."""
    consumption_index: Dict[Tuple[str, str, str], List[str]] = {}
    for rec in records:
        rk = normalize_activity_key(str(rec.get("record_kind") or ""))
        dup_status = normalize_activity_key(str(rec.get("duplicate_status") or "unique"))
        if rk != "fuel_consumption" or dup_status in ("exact_duplicate", "excluded", "superseded"):
            continue
        key = (
            str(rec.get("org_id") or ""),
            str(rec.get("facility_id") or ""),
            normalize_activity_key(
                str(rec.get("fuel_or_material_type") or rec.get("activity_type") or rec.get("activity_name") or rec.get("activity") or "")
            ),
        )
        rec_id = str(rec.get("id") or "")
        if rec_id:
            consumption_index.setdefault(key, []).append(rec_id)

    links: List[Dict[str, Any]] = []
    warnings: List[str] = []
    updated: List[Dict[str, Any]] = []

    for rec in records:
        copy = dict(rec)
        rk = normalize_activity_key(str(copy.get("record_kind") or ""))
        if rk == "fuel_purchase" and not copy.get("linked_consumption_id"):
            key = (
                str(copy.get("org_id") or ""),
                str(copy.get("facility_id") or ""),
                normalize_activity_key(
                    str(copy.get("fuel_or_material_type") or copy.get("activity_type") or copy.get("activity_name") or copy.get("activity") or "")
                ),
            )
            matches = consumption_index.get(key) or []
            if matches:
                copy["linked_consumption_id"] = matches[0]
                copy["double_count_status"] = "covered_by_consumption"
                links.append(
                    {
                        "purchase_record_id": str(copy.get("id") or ""),
                        "consumption_record_id": matches[0],
                        "activity": copy.get("activity_name") or copy.get("activity_type") or copy.get("activity"),
                    }
                )
            else:
                copy["double_count_status"] = "unlinked_purchase"
                warnings.append(
                    f"Fuel purchase record {copy.get('id') or copy.get('document_number') or ''} "
                    "has no linked fuel consumption log; verify before including in Scope 1."
                )
        updated.append(copy)

    return {"records": updated, "links": links, "warnings": warnings}


# ---------------------------------------------------------------------------
# RFC-4180 CSV parser supporting distinct csv_ledger and csv_stage formats
# ---------------------------------------------------------------------------
_LEDGER_COLUMN_ALIASES: Dict[str, str] = {
    "issuer": "issuer",
    "vendor": "issuer",
    "supplier": "issuer",
    "party": "issuer",
    "utility": "issuer",
    "document_type": "document_type",
    "doc_type": "document_type",
    "voucher_type": "document_type",
    "document_number": "document_number",
    "doc_no": "document_number",
    "doc_number": "document_number",
    "invoice_number": "document_number",
    "invoice_no": "document_number",
    "bill_no": "document_number",
    "voucher_no": "document_number",
    "line_number": "line_number",
    "line_no": "line_number",
    "line": "line_number",
    "period": "period",
    "reporting_period": "period",
    "period_or_fy": "period",
    "billing_period": "period",
    "fy": "period",
    "activity_date": "activity_date",
    "date": "activity_date",
    "invoice_date": "activity_date",
    "issue_date": "activity_date",
    "record_kind": "record_kind",
    "entry_kind": "record_kind",
    "kind": "record_kind",
    "activity_name": "activity_name",
    "activity_type": "activity_type",
    "fuel_or_material_type": "fuel_or_material_type",
    "activity": "activity_type",
    "item": "activity_type",
    "fuel_type": "fuel_or_material_type",
    "material": "fuel_or_material_type",
    "waste_type": "fuel_or_material_type",
    "description": "activity_name",
    "scope": "scope",
    "quantity": "quantity",
    "qty": "quantity",
    "consumption": "quantity",
    "amount_qty": "quantity",
    "unit": "unit",
    "original_unit": "unit",
    "uom": "unit",
    "amount_inr": "amount_inr",
    "cost_inr": "amount_inr",
    "total_inr": "amount_inr",
    "bill_amount_inr": "amount_inr",
    "rupees": "amount_inr",
    "geography": "geography",
    "grid_region": "geography",
    "treatment_method": "treatment_method",
    "factor_version_tag": "factor_version_tag",
    "factor_code": "factor_code",
    "entry_method": "entry_method",
    "estimation_status": "estimation_status",
    "unit_conversion_note": "unit_conversion_note",
    "notes": "notes",
}


def parse_stage_subitems(
    raw: Any,
    *,
    kind: str,
    default_treatment: str = "discharged",
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Parse ``raw_materials`` or ``waste_streams`` from JSON list or ``name:qty[:unit][:treatment]`` text."""
    items: List[Dict[str, Any]] = []
    errors: List[str] = []
    if raw is None or raw == "":
        return items, errors

    parsed_entries: List[Any]
    if isinstance(raw, list):
        parsed_entries = raw
    elif isinstance(raw, str):
        text = raw.strip()
        if not text:
            return items, errors
        if text.startswith("["):
            try:
                loaded = json.loads(text)
            except ValueError:
                return [], [f"Invalid JSON in {kind}."]
            if not isinstance(loaded, list):
                return [], [f"{kind} JSON must be a list."]
            parsed_entries = loaded
        else:
            parsed_entries = [part.strip() for part in text.split(";") if part.strip()]
    else:
        return [], [f"Unsupported format for {kind}."]

    for idx, entry in enumerate(parsed_entries, start=1):
        if isinstance(entry, dict):
            name = str(entry.get("name") or entry.get("material_name") or entry.get("waste_name") or "").strip()
            raw_qty = entry.get("amount_kg")
            if raw_qty is None:
                raw_qty = entry.get("quantity")
            unit = str(entry.get("unit") or "kg").strip() or "kg"
            treatment = str(entry.get("treatment_method") or default_treatment).strip() or default_treatment
        elif isinstance(entry, str):
            parts = [p.strip() for p in entry.split(":")]
            if len(parts) < 2:
                errors.append(f"Invalid {kind} entry #{idx} ({entry!r}); expected name:qty.")
                continue
            name = parts[0]
            raw_qty = parts[1]
            unit = "kg"
            treatment = default_treatment
            if kind == "waste_streams":
                if len(parts) == 3:
                    # name:qty:treatment OR name:qty:unit
                    try:
                        normalize_to_base_unit(Decimal("1"), parts[2])
                        unit = parts[2]
                    except UnitConversionError:
                        treatment = parts[2]
                elif len(parts) >= 4:
                    unit = parts[2] or "kg"
                    treatment = parts[3] or default_treatment
            elif len(parts) >= 3 and parts[2]:
                unit = parts[2]
        else:
            errors.append(f"Invalid {kind} entry #{idx}.")
            continue

        if not name:
            errors.append(f"Missing name in {kind} entry #{idx}.")
            continue
        try:
            qty_dec = parse_indian_number(raw_qty)
        except ValueError as exc:
            errors.append(f"Invalid quantity in {kind} entry '{name}': {exc}")
            continue
        if qty_dec is None:
            errors.append(f"Missing quantity in {kind} entry '{name}'.")
            continue
        if qty_dec < Decimal("0"):
            errors.append(f"Negative quantity not allowed in {kind} entry '{name}'.")
            continue
        try:
            normalize_to_base_unit(Decimal("1"), unit)
        except UnitConversionError as exc:
            errors.append(f"Unsupported unit {unit!r} in {kind} entry '{name}': {exc.reason}")
            continue

        items.append(
            {
                "name": name,
                "quantity": str(qty_dec),
                "unit": unit,
                "treatment_method": treatment if kind == "waste_streams" else None,
            }
        )
    return items, errors


def parse_ledger_csv(
    csv_text: str,
    *,
    format_type: str = "csv_ledger",
    org_id: str = "",
    facility_id: str = "",
    period_id: str = "",
) -> Dict[str, Any]:
    """Parses RFC-4180 CSV into normalized ledger or stage records with row-level errors."""
    if format_type not in ("csv_ledger", "csv_stage"):
        raise ValueError(f"Unsupported CSV format_type: {format_type!r}.")

    cleaned = csv_text.lstrip("\ufeff")
    if not cleaned.strip():
        return {
            "format_type": format_type,
            "rows": [],
            "errors": [{"row": 0, "messages": ["CSV file is empty."]}],
            "warnings": [],
            "summary": {
                "total_rows": 0,
                "valid_rows": 0,
                "error_rows": 1,
                "blank_quantity_rows": 0,
                "missing_physical_quantity_rows": 0,
            },
        }

    reader = csv.DictReader(io.StringIO(cleaned))
    if not reader.fieldnames:
        return {
            "format_type": format_type,
            "rows": [],
            "errors": [{"row": 0, "messages": ["CSV header row is missing."]}],
            "warnings": [],
            "summary": {
                "total_rows": 0,
                "valid_rows": 0,
                "error_rows": 1,
                "blank_quantity_rows": 0,
                "missing_physical_quantity_rows": 0,
            },
        }

    rows: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []
    warnings: List[str] = []
    blank_qty_count = 0
    missing_phys_qty_count = 0
    total_rows = 0

    for row_num, raw_row in enumerate(reader, start=2):
        if not any(v is not None and str(v).strip() != "" for v in raw_row.values()):
            continue
        total_rows += 1

        if format_type == "csv_ledger":
            mapped: Dict[str, Any] = {}
            for k, v in raw_row.items():
                if k is None:
                    continue
                col = normalize_activity_key(k)
                target = _LEDGER_COLUMN_ALIASES.get(col, col)
                mapped[target] = v.strip() if isinstance(v, str) else v

            row_errors: List[str] = []
            activity_name = str(
                mapped.get("activity_name")
                or mapped.get("activity_type")
                or mapped.get("fuel_or_material_type")
                or ""
            ).strip()
            activity_type = str(
                mapped.get("fuel_or_material_type")
                or mapped.get("activity_type")
                or activity_name
            ).strip()
            if not activity_name:
                row_errors.append("Missing activity_name/activity_type.")

            qty_raw = mapped.get("quantity")
            qty_dec: Optional[Decimal] = None
            if qty_raw is not None and str(qty_raw).strip() != "":
                try:
                    qty_dec = parse_indian_number(qty_raw)
                except ValueError as exc:
                    row_errors.append(f"Invalid quantity {qty_raw!r}: {exc}")

            amt_raw = mapped.get("amount_inr")
            amt_dec: Optional[Decimal] = None
            if amt_raw is not None and str(amt_raw).strip() != "":
                try:
                    amt_dec = parse_indian_number(amt_raw)
                except ValueError as exc:
                    row_errors.append(f"Invalid amount_inr {amt_raw!r}: {exc}")

            doc_type = str(mapped.get("document_type") or "ledger_entry").strip()
            is_credit = normalize_activity_key(doc_type) in ("credit_note", "return")
            if qty_dec is not None and qty_dec < Decimal("0") and not is_credit:
                row_errors.append("Negative quantity is only allowed for credit_note/return documents.")

            scope_val: Optional[int] = None
            raw_scope = mapped.get("scope")
            if raw_scope is not None and str(raw_scope).strip() != "":
                try:
                    parsed_scope = int(str(raw_scope).strip())
                    if parsed_scope not in (1, 2, 3):
                        row_errors.append(f"Invalid scope {parsed_scope}; expected 1, 2, or 3.")
                    else:
                        scope_val = parsed_scope
                except ValueError:
                    row_errors.append(f"Invalid scope {raw_scope!r}; expected 1, 2, or 3.")

            unit_str = str(mapped.get("unit") or "").strip()
            review_status = "pending"
            if qty_dec is None:
                blank_qty_count += 1
                if amt_dec is not None:
                    missing_phys_qty_count += 1
                    review_status = "needs_physical_quantity"
                    warnings.append(
                        f"Row {row_num}: rupee amount provided without physical quantity; "
                        "cannot convert INR directly to kg/L/kWh."
                    )
                else:
                    review_status = "missing_data"
            elif not unit_str:
                row_errors.append("Quantity provided without unit.")
            else:
                try:
                    normalize_to_base_unit(Decimal("1"), unit_str)
                except UnitConversionError as exc:
                    row_errors.append(f"Unsupported unit {unit_str!r}: {exc.reason}")

            if row_errors:
                errors.append({"row": row_num, "messages": row_errors})
                continue

            row_period = str(mapped.get("period") or period_id or "").strip()
            line_no_raw = str(mapped.get("line_number") or "1").strip() or "1"
            issuer_raw = str(mapped.get("issuer") or "").strip()
            doc_no_raw = str(mapped.get("document_number") or "").strip()

            identity_key = build_duplicate_identity_key(
                org_id, facility_id, issuer_raw, doc_type, doc_no_raw, line_no_raw, row_period
            )

            rows.append(
                {
                    "row_number": row_num,
                    "org_id": org_id,
                    "facility_id": facility_id,
                    "period_id": row_period,
                    "issuer": issuer_raw,
                    "document_type": doc_type,
                    "document_number": doc_no_raw,
                    "line_number": line_no_raw,
                    "activity_date": str(mapped.get("activity_date") or "").strip() or None,
                    "record_kind": str(mapped.get("record_kind") or ("credit_note" if is_credit else "material_purchase")).strip().lower(),
                    "activity_name": activity_name,
                    "activity_type": activity_type,
                    "fuel_or_material_type": str(mapped.get("fuel_or_material_type") or "").strip() or None,
                    "scope": scope_val,
                    "quantity": str(qty_dec) if qty_dec is not None else None,
                    "unit": unit_str or None,
                    "amount_inr": str(amt_dec) if amt_dec is not None else None,
                    "geography": str(mapped.get("geography") or "").strip() or None,
                    "treatment_method": str(mapped.get("treatment_method") or "").strip() or None,
                    "factor_version_tag": str(mapped.get("factor_version_tag") or "").strip() or None,
                    "factor_code": str(mapped.get("factor_code") or "").strip() or None,
                    "entry_method": str(mapped.get("entry_method") or "").strip() or None,
                    "estimation_status": str(mapped.get("estimation_status") or "").strip() or None,
                    "unit_conversion_note": str(mapped.get("unit_conversion_note") or "").strip() or None,
                    "notes": str(mapped.get("notes") or "").strip() or None,
                    "is_credit_adjustment": is_credit,
                    "review_status": review_status,
                    "duplicate_identity_key": identity_key,
                    "duplicate_identity_hash": hash_duplicate_identity_key(identity_key),
                }
            )
        else:
            # csv_stage format
            mapped = {
                normalize_activity_key(k): (v.strip() if isinstance(v, str) else v)
                for k, v in raw_row.items()
                if k is not None
            }
            stage_name = str(mapped.get("stage_name") or mapped.get("name") or "").strip()
            row_errors = []
            if not stage_name:
                row_errors.append("Missing stage_name.")

            def _opt_num(field: str) -> Optional[Decimal]:
                val = mapped.get(field)
                if val is None or str(val).strip() == "":
                    return None
                try:
                    num = parse_indian_number(val)
                except ValueError as exc:
                    row_errors.append(f"Invalid {field} {val!r}: {exc}")
                    return None
                if num is not None and num < Decimal("0"):
                    row_errors.append(f"{field} cannot be negative.")
                return num

            elec = _opt_num("electricity_kwh")
            fuel_amt = _opt_num("fuel_consumption_amount") if mapped.get("fuel_consumption_amount") not in (None, "") else _opt_num("fuel_amount")
            prod_out = _opt_num("monthly_production_output_kg") if mapped.get("monthly_production_output_kg") not in (None, "") else _opt_num("monthly_output_kg")
            op_hours = _opt_num("operating_hours_per_month") if mapped.get("operating_hours_per_month") not in (None, "") else _opt_num("operating_hours")
            mat_amt = _opt_num("material_amount_kg")
            waste_amt = _opt_num("waste_amount_kg")
            fuel_type_str = str(mapped.get("fuel_type") or "none").strip()
            fuel_unit_str = str(mapped.get("fuel_unit") or "kg").strip()
            if fuel_amt is not None and fuel_type_str.lower() != "none":
                try:
                    normalize_to_base_unit(Decimal("1"), fuel_unit_str)
                except UnitConversionError as exc:
                    row_errors.append(f"Unsupported fuel_unit {fuel_unit_str!r}: {exc.reason}")
            raw_mats_val = mapped.get("raw_materials")
            _, raw_mat_errs = parse_stage_subitems(raw_mats_val, kind="raw_materials")
            row_errors.extend(raw_mat_errs)
            waste_streams_val = mapped.get("waste_streams")
            default_treat = str(mapped.get("treatment_method") or "discharged").strip() or "discharged"
            _, waste_errs = parse_stage_subitems(waste_streams_val, kind="waste_streams", default_treatment=default_treat)
            row_errors.extend(waste_errs)

            if row_errors:
                errors.append({"row": row_num, "messages": row_errors})
                continue

            rows.append(
                {
                    "row_number": row_num,
                    "org_id": org_id,
                    "facility_id": facility_id,
                    "period_id": period_id,
                    "record_kind": "process_stage",
                    "stage_id": str(mapped.get("stage_id") or f"stg-csv-{row_num}").strip(),
                    "stage_name": stage_name,
                    "activity_name": stage_name,
                    "activity_type": fuel_type_str if fuel_type_str.lower() != "none" else stage_name,
                    "category": str(mapped.get("category") or "thermal").strip(),
                    "fuel_type": fuel_type_str,
                    "fuel_consumption_amount": str(fuel_amt) if fuel_amt is not None else None,
                    "fuel_unit": fuel_unit_str,
                    "electricity_kwh": str(elec) if elec is not None else None,
                    "operating_hours_per_month": str(op_hours) if op_hours is not None else None,
                    "monthly_production_output_kg": str(prod_out) if prod_out is not None else None,
                    "material_name": str(mapped.get("material_name") or "").strip() or None,
                    "material_amount_kg": str(mat_amt) if mat_amt is not None else None,
                    "raw_materials": str(raw_mats_val or "").strip() or None,
                    "waste_name": str(mapped.get("waste_name") or "").strip() or None,
                    "waste_amount_kg": str(waste_amt) if waste_amt is not None else None,
                    "waste_streams": str(waste_streams_val or "").strip() or None,
                    "treatment_method": default_treat,
                    "document_number": str(mapped.get("document_number") or mapped.get("stage_id") or f"stg-csv-{row_num}").strip(),
                    "line_number": str(mapped.get("line_number") or "1").strip() or "1",
                    "period": str(mapped.get("period") or period_id or "").strip(),
                }
            )

    return {
        "format_type": format_type,
        "rows": rows,
        "errors": errors,
        "warnings": warnings,
        "summary": {
            "total_rows": total_rows,
            "valid_rows": len(rows),
            "error_rows": len(errors),
            "blank_quantity_rows": blank_qty_count,
            "missing_physical_quantity_rows": missing_phys_qty_count,
        },
    }


def evaluate_approval_invalidation(
    previous_record: Any,
    edited_record: Any,
    linked_reports: Sequence[Any],
) -> Dict[str, Any]:
    """Marks approved/ready/shared reports as review_required when a source record changes materially."""
    changed_fields: List[str] = []
    for field in _MATERIAL_EDIT_FIELDS:
        old_val = _get(previous_record, field, default=None)
        new_val = _get(edited_record, field, default=None)
        if str(old_val) != str(new_val):
            changed_fields.append(field)

    if not changed_fields:
        return {
            "is_material_change": False,
            "changed_fields": [],
            "reports_to_invalidate": [],
        }

    to_invalidate: List[Dict[str, Any]] = []
    for rep in linked_reports:
        status = str(_get(rep, "status", default="")).strip().lower()
        if status in ("ready_for_approval", "approved", "shared"):
            rep_id = str(_get(rep, "id", default=""))
            to_invalidate.append(
                {
                    "report_id": rep_id,
                    "previous_status": status,
                    "new_status": "review_required",
                    "invalidated_reason": (
                        f"Source activity record modified materially ({', '.join(changed_fields)}). "
                        "Re-calculation and re-approval are required."
                    ),
                }
            )

    return {
        "is_material_change": True,
        "changed_fields": changed_fields,
        "reports_to_invalidate": to_invalidate,
    }
