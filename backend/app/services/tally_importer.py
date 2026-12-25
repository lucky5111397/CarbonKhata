"""TallyPrime XML and configurable accounting CSV importer for CarbonKhata.

Security & data-integrity guarantees:
- XML parsing uses defusedxml.ElementTree exclusively (disables XXE, DTD, external entities).
- Byte size and row counts are strictly bounded.
- Financial amounts (amount_inr) are ALWAYS stored separately from physical quantities.
  A rupee amount alone NEVER establishes kg, litres, or kWh; such rows are flagged
  as needs_physical_quantity for explicit review.
- Decimal arithmetic is used throughout quantity conversion and money handling.
- TallyConnectorConfig validates an optional read-only loopback endpoint and NEVER
  probes or connects automatically.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Iterable, List, Literal, Optional, Sequence, Tuple
from urllib.parse import urlsplit

from defusedxml import ElementTree as DefusedET
from defusedxml.common import DefusedXmlException
from pydantic import BaseModel, Field

from ..config import get_settings

MAX_IMPORT_BYTES = 10 * 1024 * 1024  # 10 MiB
MAX_IMPORT_ROWS = 5000

VoucherType = Literal["normal", "credit_note", "return"]
ImportRowStatus = Literal[
    "ready",
    "exact_duplicate",
    "conflict",
    "needs_physical_quantity",
    "error",
]
MappingPresetName = Literal["tallyprime", "generic_accounting"]

_TAX_OR_ROUNDING_TOKENS = (
    "cgst",
    "sgst",
    "igst",
    "utgst",
    "cess",
    "tds",
    "tcs",
    "round off",
    "round-off",
    "rounding",
    "gst output",
    "gst input",
)

_QTY_UNIT_RE = re.compile(
    r"^\s*([+-]?\d[\d,]*(?:\.\d+)?)\s*([A-Za-z][A-Za-z0-9./\- ]*)?\s*$"
)
_INDIAN_NUM_RE = re.compile(r"^[+-]?\d[\d,]*(?:\.\d+)?$")
_WHITESPACE_RE = re.compile(r"\s+")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]+")


class TallyImportError(Exception):
    """Typed error raised when XML/CSV import input is invalid or unsafe."""

    def __init__(self, message: str, *, code: str = "tally_import_error"):
        super().__init__(message)
        self.code = code


# ---------------------------------------------------------------------------
# Public Pydantic schemas
# ---------------------------------------------------------------------------


class TallyImportRow(BaseModel):
    row_number: int
    voucher_type: VoucherType = "normal"
    is_credit_note: bool = False
    issuer: Optional[str] = None
    document_type: str = "voucher"
    document_number: Optional[str] = None
    line_number: int = 1
    voucher_date: Optional[str] = None
    period_label: Optional[str] = None
    fiscal_year: Optional[str] = None
    description: Optional[str] = None
    activity_kind: Optional[str] = None
    quantity_raw: Optional[Decimal] = None
    unit_raw: Optional[str] = None
    normalised_quantity: Optional[Decimal] = None
    normalised_unit: Optional[str] = None
    amount_inr: Optional[Decimal] = None
    needs_physical_quantity: bool = False
    duplicate_status: Literal["unique", "exact_duplicate", "conflict"] = "unique"
    duplicate_key: str = ""
    matched_existing_id: Optional[str] = None
    row_status: ImportRowStatus = "ready"
    messages: List[str] = Field(default_factory=list)
    guid: Optional[str] = None


class TallyReconciliationSummary(BaseModel):
    total_rows: int = 0
    ready: int = 0
    duplicates: int = 0
    conflicts: int = 0
    missing_quantity: int = 0
    credit_notes: int = 0
    errors: int = 0
    skipped_tax_or_cancelled: int = 0


class TallyImportPreview(BaseModel):
    source_format: Literal["tallyprime_xml", "csv"]
    preset_used: Optional[str] = None
    mapping_used: Optional[Dict[str, str]] = None
    rows: List[TallyImportRow] = Field(default_factory=list)
    summary: TallyReconciliationSummary = Field(default_factory=TallyReconciliationSummary)
    warnings: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Reusable CSV mapping presets
# ---------------------------------------------------------------------------

CSV_MAPPING_PRESETS: Dict[str, Dict[str, List[str]]] = {
    "tallyprime": {
        "date": ["date", "voucher date", "vch date", "inv date"],
        "voucher_type": ["voucher type", "vch type", "type"],
        "document_number": ["voucher no.", "voucher no", "vch no.", "vch no", "reference", "ref no.", "invoice no"],
        "issuer": ["particulars", "party name", "party ledger", "supplier", "vendor", "buyer/supplier"],
        "description": ["stock item", "item name", "item", "ledger", "ledger name", "description"],
        "quantity": ["billed quantity", "actual quantity", "quantity", "qty"],
        "unit": ["unit", "uom", "units"],
        "amount_inr": ["amount", "gross total", "value", "total", "debit", "credit", "amount (inr)", "amount_inr"],
        "line_number": ["line no", "line number", "line", "sl no", "sr no"],
        "period": ["period", "billing period", "month"],
        "activity_kind": ["activity kind", "category", "record kind"],
        "notes": ["narration", "notes", "remarks"],
    },
    "generic_accounting": {
        "date": ["date", "invoice_date", "doc_date", "voucher_date"],
        "voucher_type": ["voucher_type", "doc_type", "type"],
        "document_number": ["document_number", "invoice_number", "invoice_no", "voucher_no", "doc_number", "bill_no"],
        "issuer": ["issuer", "vendor", "supplier", "party", "party_name"],
        "description": ["description", "item", "item_name", "material", "fuel", "particulars"],
        "quantity": ["quantity", "qty", "physical_qty", "amount_qty"],
        "unit": ["unit", "uom"],
        "amount_inr": ["amount_inr", "amount", "invoice_amount", "value_inr", "total_inr"],
        "line_number": ["line_number", "line_no", "line", "sr_no"],
        "period": ["period", "billing_period", "reporting_period", "month"],
        "activity_kind": ["activity_kind", "record_kind", "kind", "category"],
        "notes": ["notes", "narration", "remarks"],
    },
}

_CANONICAL_CSV_FIELDS = frozenset(CSV_MAPPING_PRESETS["generic_accounting"].keys())


# ---------------------------------------------------------------------------
# Optional read-only local Tally connector config (never auto-probed)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TallyConnectorConfig:
    """Validated read-only loopback connector configuration. Never probes or connects."""

    url: Optional[str]
    configured: bool
    status: Literal["not_configured", "configured_unverified", "invalid_url"]
    read_only: bool = True
    auto_probe: bool = False
    error_reason: Optional[str] = None

    @classmethod
    def from_url(cls, raw_url: Optional[str]) -> "TallyConnectorConfig":
        cleaned = (raw_url or "").strip()
        if not cleaned:
            return cls(url=None, configured=False, status="not_configured")

        parts = urlsplit(cleaned)
        if parts.scheme not in ("http", "https"):
            return cls(
                url=None,
                configured=False,
                status="invalid_url",
                error_reason="Connector URL must use http or https scheme.",
            )
        if parts.username or parts.password:
            return cls(
                url=None,
                configured=False,
                status="invalid_url",
                error_reason="Embedded credentials are not permitted in connector URL.",
            )
        hostname = (parts.hostname or "").lower()
        if hostname not in ("127.0.0.1", "localhost", "::1"):
            return cls(
                url=None,
                configured=False,
                status="invalid_url",
                error_reason="Only trusted loopback hosts (localhost, 127.0.0.1, ::1) are allowed.",
            )
        if ".." in (parts.path or ""):
            return cls(
                url=None,
                configured=False,
                status="invalid_url",
                error_reason="Path traversal is not permitted in connector URL.",
            )
        try:
            port = parts.port
        except ValueError:
            return cls(
                url=None,
                configured=False,
                status="invalid_url",
                error_reason="Connector URL port is invalid.",
            )
        if port is not None and not (1 <= port <= 65535):
            return cls(
                url=None,
                configured=False,
                status="invalid_url",
                error_reason="Connector URL port must be between 1 and 65535.",
            )

        return cls(
            url=cleaned.rstrip("/"),
            configured=True,
            status="configured_unverified",
            read_only=True,
            auto_probe=False,
        )

    @classmethod
    def from_settings(cls) -> "TallyConnectorConfig":
        return cls.from_url(get_settings().tally_connector_url)

    def to_status_dict(self) -> Dict[str, Any]:
        return {
            "configured": self.configured,
            "status": self.status,
            "read_only": self.read_only,
            "auto_probe": self.auto_probe,
            "url": self.url,
            "error_reason": self.error_reason,
            "note": (
                "Optional read-only local endpoint configuration only. "
                "CarbonKhata never probes or connects automatically."
            ),
        }


# ---------------------------------------------------------------------------
# Normalization, unit conversion, and duplicate-key helpers
# ---------------------------------------------------------------------------


def _clean_text(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = _CONTROL_RE.sub(" ", str(value))
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip()
    return cleaned or None


def _parse_decimal(raw: Optional[str]) -> Optional[Decimal]:
    cleaned = _clean_text(raw)
    if cleaned is None:
        return None
    # Strip leading INR/Rs symbols if present in currency column
    cleaned = re.sub(r"(?i)^(?:inr|rs\.?|₹)\s*", "", cleaned).strip()
    cleaned = cleaned.replace(" ", "")
    if not cleaned:
        return None
    # Strip trailing Dr/Cr suffixes used in accounting exports
    cleaned = re.sub(r"(?i)(?:dr|cr)\.?$", "", cleaned).strip()
    if not _INDIAN_NUM_RE.match(cleaned):
        return None
    try:
        return Decimal(cleaned.replace(",", ""))
    except InvalidOperation:
        return None


def _parse_qty_and_unit(raw_qty: Optional[str], raw_unit: Optional[str] = None) -> Tuple[Optional[Decimal], Optional[str]]:
    qty_text = _clean_text(raw_qty)
    unit_text = _clean_text(raw_unit)
    if qty_text is None:
        return None, unit_text

    # Handle Tally strings like "1,000.00 kg" or "500.00 L" or "1,000 kg = 1 MT"
    primary_segment = qty_text.split("=", 1)[0].strip()
    # Preserve sign indicator before matching
    m = _QTY_UNIT_RE.match(primary_segment)
    if not m:
        return None, unit_text
    try:
        num = Decimal(m.group(1).replace(",", ""))
    except InvalidOperation:
        return None, unit_text
    embedded_unit = _clean_text(m.group(2))
    return num, unit_text or embedded_unit


def normalize_unit(raw_unit: Optional[str]) -> Optional[str]:
    """Normalize common Indian and SI units without guessing missing units."""
    cleaned = _clean_text(raw_unit)
    if not cleaned:
        return None
    token = cleaned.lower().rstrip(".")
    mapping = {
        "wh": "Wh",
        "kwh": "kWh",
        "kw-h": "kWh",
        "mwh": "MWh",
        "ml": "mL",
        "l": "L",
        "ltr": "L",
        "ltrs": "L",
        "litre": "L",
        "litres": "L",
        "liter": "L",
        "liters": "L",
        "kl": "kL",
        "m3": "m3",
        "cum": "m3",
        "scm": "m3",
        "nm3": "m3",
        "g": "g",
        "gm": "g",
        "gms": "g",
        "gram": "g",
        "grams": "g",
        "kg": "kg",
        "kgs": "kg",
        "kilogram": "kg",
        "kilograms": "kg",
        "qtl": "qtl",
        "quintal": "qtl",
        "quintals": "qtl",
        "t": "tonne",
        "mt": "tonne",
        "tonne": "tonne",
        "tonnes": "tonne",
        "metric tonne": "tonne",
        "metric tonnes": "tonne",
        "nos": "nos",
        "no": "nos",
        "pcs": "nos",
        "piece": "nos",
        "pieces": "nos",
    }
    return mapping.get(token, cleaned)


def convert_quantity(
    qty: Optional[Decimal],
    raw_unit: Optional[str],
    *,
    activity_hint: Optional[str] = None,
) -> Tuple[Optional[Decimal], Optional[str], Optional[str]]:
    """Convert physical quantity to canonical unit (kWh, L, m3, kg, nos) using Decimal."""
    if qty is None:
        return None, None, None
    unit_norm = normalize_unit(raw_unit)
    if unit_norm is None:
        return qty, None, "Missing physical unit; review required before calculation."

    # Handle electricity "unit"/"units" only when activity clearly indicates electricity
    if unit_norm.lower() in ("unit", "units"):
        hint = (activity_hint or "").lower()
        if any(tok in hint for tok in ("electric", "power", "grid", "kwh", "discom")):
            unit_norm = "kWh"
        else:
            return qty, unit_norm, "Ambiguous unit label ('unit'); confirm whether kWh, L, or kg."

    conversions: Dict[str, Tuple[str, Decimal]] = {
        "Wh": ("kWh", Decimal("0.001")),
        "kWh": ("kWh", Decimal("1")),
        "MWh": ("kWh", Decimal("1000")),
        "mL": ("L", Decimal("0.001")),
        "L": ("L", Decimal("1")),
        "kL": ("L", Decimal("1000")),
        "m3": ("m3", Decimal("1")),
        "g": ("kg", Decimal("0.001")),
        "kg": ("kg", Decimal("1")),
        "qtl": ("kg", Decimal("100")),
        "tonne": ("kg", Decimal("1000")),
        "nos": ("nos", Decimal("1")),
    }
    if unit_norm not in conversions:
        return qty, unit_norm, f"Unrecognized physical unit '{unit_norm}'; manual mapping required."

    target_unit, factor = conversions[unit_norm]
    return qty * factor, target_unit, None


def _parse_date_fields(raw_date: Optional[str]) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """Parse Tally YYYYMMDD or common date strings into (iso_date, period_YYYY_MM, FY)."""
    cleaned = _clean_text(raw_date)
    if not cleaned:
        return None, None, None

    parsed: Optional[date] = None
    for fmt in ("%Y%m%d", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y", "%d %b %Y"):
        try:
            parsed = datetime.strptime(cleaned, fmt).date()
            break
        except ValueError:
            continue

    if parsed is None:
        return cleaned, None, None

    iso_date = parsed.isoformat()
    period_label = f"{parsed.year:04d}-{parsed.month:02d}"
    fy_start = parsed.year if parsed.month >= 4 else parsed.year - 1
    fy_end_short = (fy_start + 1) % 100
    fy_label = f"FY{fy_start}-{fy_end_short:02d}"
    return iso_date, period_label, fy_label


def _normalize_voucher_type(raw_vtype: Optional[str]) -> VoucherType:
    text = (_clean_text(raw_vtype) or "").lower()
    if "credit note" in text or "cr note" in text or "credit_note" in text or text == "cn":
        return "credit_note"
    if "return" in text or "debit note" in text or "dr note" in text or text == "dn":
        return "return"
    return "normal"


def _infer_activity_kind(description: Optional[str], unit_norm: Optional[str]) -> Optional[str]:
    text = (description or "").lower()
    if unit_norm == "kWh" or any(tok in text for tok in ("electric", "power", "grid", "discom")):
        return "electricity"
    if any(tok in text for tok in ("diesel", "coal", "natural gas", "biomass", "furnace oil", "lpg", "fuel")):
        return "fuel_purchase"
    if any(tok in text for tok in ("steel", "cotton", "yarn", "chemical", "resin", "aluminium", "aluminum", "copper", "plastic", "cement")):
        return "material_purchase"
    return None


def _is_tax_or_rounding_ledger(name: Optional[str]) -> bool:
    if not name:
        return False
    low = name.lower()
    return any(tok in low for tok in _TAX_OR_ROUNDING_TOKENS)


def build_duplicate_key(
    *,
    org_id: Optional[str],
    facility_id: Optional[str],
    issuer: Optional[str],
    doc_type: Optional[str],
    document_number: Optional[str],
    line_number: int,
    period_or_fy: Optional[str],
) -> Tuple[str, ...]:
    """Build canonical tuple compatible with ledger_service duplicate identity."""
    def _norm(val: Optional[str]) -> str:
        return _WHITESPACE_RE.sub(" ", (val or "").strip().lower())

    return (
        _norm(org_id),
        _norm(facility_id),
        _norm(issuer),
        _norm(doc_type),
        _norm(document_number),
        str(max(1, int(line_number))),
        _norm(period_or_fy),
    )


def format_duplicate_key(parts: Tuple[str, ...]) -> str:
    """Deterministic digest-free canonical string key for preview & comparison."""
    joined = "|".join(parts)
    # Include short hash suffix only when key is unusually long
    if len(joined) > 220:
        digest = hashlib.sha256(joined.encode("utf-8")).hexdigest()[:16]
        return f"{joined[:180]}#{digest}"
    return joined


def _index_existing_keys(
    existing_keys: Optional[Iterable[Dict[str, Any]]],
) -> Dict[str, Dict[str, Any]]:
    indexed: Dict[str, Dict[str, Any]] = {}
    if not existing_keys:
        return indexed
    for item in existing_keys:
        key_val = item.get("duplicate_key")
        if isinstance(key_val, (tuple, list)):
            key_str = format_duplicate_key(tuple(str(x).strip().lower() for x in key_val))
        elif isinstance(key_val, str) and key_val.strip():
            key_str = key_val.strip().lower()
        else:
            key_str = format_duplicate_key(
                build_duplicate_key(
                    org_id=item.get("org_id"),
                    facility_id=item.get("facility_id"),
                    issuer=item.get("issuer"),
                    doc_type=item.get("doc_type") or item.get("document_type"),
                    document_number=item.get("document_number"),
                    line_number=int(item.get("line_number") or 1),
                    period_or_fy=item.get("period_or_fy") or item.get("period_label") or item.get("fiscal_year"),
                )
            )
        indexed[key_str] = item
    return indexed


def _reconcile_rows(
    rows: List[TallyImportRow],
    *,
    existing_keys: Optional[Iterable[Dict[str, Any]]] = None,
    skipped_tax_or_cancelled: int = 0,
) -> TallyReconciliationSummary:
    existing_map = _index_existing_keys(existing_keys)
    seen_in_batch: Dict[str, TallyImportRow] = {}
    summary = TallyReconciliationSummary(skipped_tax_or_cancelled=skipped_tax_or_cancelled)

    for row in rows:
        summary.total_rows += 1
        if row.is_credit_note:
            summary.credit_notes += 1

        if row.row_status == "error":
            summary.errors += 1
            continue

        key = row.duplicate_key
        has_doc_identity = bool(row.document_number and row.issuer)

        if has_doc_identity and key in existing_map:
            ex = existing_map[key]
            ex_qty_raw = ex.get("normalised_quantity")
            ex_qty = Decimal(str(ex_qty_raw)) if ex_qty_raw is not None else None
            ex_unit = ex.get("normalised_unit")
            row.matched_existing_id = str(ex.get("record_id") or "") or None
            if ex_qty == row.normalised_quantity and (ex_unit or None) == (row.normalised_unit or None):
                row.duplicate_status = "exact_duplicate"
                row.row_status = "exact_duplicate"
                row.messages.append("Exact duplicate of an existing ledger record.")
                summary.duplicates += 1
                continue
            row.duplicate_status = "conflict"
            row.row_status = "conflict"
            row.messages.append(
                "Duplicate document identity with conflicting quantity or unit; manual resolution required."
            )
            summary.conflicts += 1
            continue

        if has_doc_identity and key in seen_in_batch:
            prev = seen_in_batch[key]
            if (
                prev.normalised_quantity == row.normalised_quantity
                and (prev.normalised_unit or None) == (row.normalised_unit or None)
            ):
                row.duplicate_status = "exact_duplicate"
                row.row_status = "exact_duplicate"
                row.messages.append(f"Exact repeat of import row {prev.row_number}.")
                summary.duplicates += 1
                continue
            row.duplicate_status = "conflict"
            row.row_status = "conflict"
            row.messages.append(
                f"Conflicting quantity/unit with import row {prev.row_number} sharing the same voucher identity."
            )
            summary.conflicts += 1
            continue

        if has_doc_identity:
            seen_in_batch[key] = row

        if row.needs_physical_quantity:
            row.row_status = "needs_physical_quantity"
            summary.missing_quantity += 1
        else:
            row.row_status = "ready"
            summary.ready += 1

    return summary


# ---------------------------------------------------------------------------
# TallyPrime XML importer (defusedxml only)
# ---------------------------------------------------------------------------


def _local_tag(tag: str) -> str:
    return tag.split("}", 1)[-1].upper() if "}" in tag else tag.upper()


def _child_text(elem: Any, *tag_names: str) -> Optional[str]:
    targets = {t.upper() for t in tag_names}
    for child in elem:
        if _local_tag(child.tag) in targets:
            return _clean_text(child.text)
    return None


def _children_by_tags(elem: Any, *tag_names: str) -> List[Any]:
    targets = {t.upper() for t in tag_names}
    return [child for child in elem if _local_tag(child.tag) in targets]


def _find_vouchers(root: Any) -> List[Any]:
    vouchers: List[Any] = []
    if _local_tag(root.tag) == "VOUCHER":
        return [root]
    for node in root.iter():
        if _local_tag(node.tag) == "VOUCHER":
            vouchers.append(node)
    return vouchers


def import_tally_xml(
    content_bytes: bytes,
    *,
    org_id: Optional[str] = None,
    facility_id: Optional[str] = None,
    default_period: Optional[str] = None,
    existing_keys: Optional[Iterable[Dict[str, Any]]] = None,
) -> TallyImportPreview:
    """Safely parse TallyPrime XML vouchers using defusedxml (no XXE/DTD/external entities)."""
    if not content_bytes:
        raise TallyImportError("Uploaded XML file is empty.", code="empty_import")
    if len(content_bytes) > MAX_IMPORT_BYTES:
        raise TallyImportError(
            f"XML file exceeds maximum allowed size of {MAX_IMPORT_BYTES // (1024 * 1024)} MiB.",
            code="import_too_large",
        )

    try:
        root = DefusedET.fromstring(
            content_bytes,
            forbid_dtd=True,
            forbid_entities=True,
            forbid_external=True,
        )
    except DefusedXmlException as exc:
        raise TallyImportError(
            "XML rejected because it contains disallowed DTD, entity, or external references.",
            code="unsafe_xml",
        ) from exc
    except Exception as exc:
        raise TallyImportError("Malformed XML document.", code="malformed_xml") from exc

    vouchers = _find_vouchers(root)
    rows: List[TallyImportRow] = []
    warnings: List[str] = []
    skipped = 0
    row_counter = 0

    for voucher in vouchers:
        is_cancelled = (_child_text(voucher, "ISCANCELLED") or "").lower() == "yes"
        is_optional = (_child_text(voucher, "ISOPTIONAL") or "").lower() == "yes"
        if is_cancelled or is_optional:
            skipped += 1
            continue

        raw_vtype = _child_text(voucher, "VOUCHERTYPENAME") or voucher.attrib.get("VCHTYPE")
        voucher_type = _normalize_voucher_type(raw_vtype)
        is_credit = voucher_type in ("credit_note", "return")

        issuer = _child_text(voucher, "PARTYLEDGERNAME", "PARTYNAME", "BASICBUYERNAME")
        doc_no = _child_text(voucher, "REFERENCE", "VOUCHERNUMBER")
        guid = _child_text(voucher, "GUID")
        raw_date = _child_text(voucher, "DATE", "REFERENCEDATE")
        iso_date, period_label, fy_label = _parse_date_fields(raw_date)
        resolved_period = period_label or _clean_text(default_period)
        period_for_key = fy_label or resolved_period

        inv_entries = _children_by_tags(
            voucher,
            "ALLINVENTORYENTRIES.LIST",
            "INVENTORYENTRIES.LIST",
            "INVENTORYENTRIESIN.LIST",
            "INVENTORYENTRIESOUT.LIST",
        )

        if inv_entries:
            for line_idx, entry in enumerate(inv_entries, start=1):
                row_counter += 1
                if row_counter > MAX_IMPORT_ROWS:
                    warnings.append(f"Row limit reached ({MAX_IMPORT_ROWS}); remaining entries were not imported.")
                    break
                description = _child_text(entry, "STOCKITEMNAME", "ITEMNAME")
                raw_qty = _child_text(entry, "ACTUALQTY", "BILLEDQTY")
                raw_amt = _child_text(entry, "AMOUNT")
                qty_val, unit_val = _parse_qty_and_unit(raw_qty)
                amount_inr = _parse_decimal(raw_amt)
                if amount_inr is not None:
                    amount_inr = abs(amount_inr) if not is_credit else -abs(amount_inr)

                norm_qty, norm_unit, conv_err = convert_quantity(
                    qty_val, unit_val, activity_hint=description
                )
                messages: List[str] = []
                needs_phys = False
                if norm_qty is None:
                    needs_phys = True
                    if amount_inr is not None:
                        messages.append(
                            "Rupee amount present without physical quantity; supply kg, L, m3, or kWh."
                        )
                    else:
                        messages.append("Physical quantity missing.")
                elif conv_err:
                    needs_phys = True
                    messages.append(conv_err)
                elif norm_unit is None:
                    needs_phys = True
                    messages.append("Physical unit missing.")
                if is_credit:
                    messages.append(f"Voucher type is {voucher_type}; review sign and original invoice link.")

                dup_key = format_duplicate_key(
                    build_duplicate_key(
                        org_id=org_id,
                        facility_id=facility_id,
                        issuer=issuer,
                        doc_type=voucher_type,
                        document_number=doc_no,
                        line_number=line_idx,
                        period_or_fy=period_for_key,
                    )
                )
                rows.append(
                    TallyImportRow(
                        row_number=row_counter,
                        voucher_type=voucher_type,
                        is_credit_note=is_credit,
                        issuer=issuer,
                        document_type=voucher_type,
                        document_number=doc_no,
                        line_number=line_idx,
                        voucher_date=iso_date,
                        period_label=resolved_period,
                        fiscal_year=fy_label,
                        description=description,
                        activity_kind=_infer_activity_kind(description, norm_unit),
                        quantity_raw=qty_val,
                        unit_raw=unit_val,
                        normalised_quantity=norm_qty,
                        normalised_unit=norm_unit,
                        amount_inr=amount_inr,
                        needs_physical_quantity=needs_phys,
                        duplicate_key=dup_key,
                        messages=messages,
                        guid=guid,
                    )
                )
        else:
            ledger_entries = _children_by_tags(
                voucher,
                "ALLLEDGERENTRIES.LIST",
                "LEDGERENTRIES.LIST",
            )
            line_idx = 0
            for entry in ledger_entries:
                ledger_name = _child_text(entry, "LEDGERNAME")
                if not ledger_name:
                    continue
                if issuer and ledger_name.lower() == issuer.lower():
                    continue
                if _is_tax_or_rounding_ledger(ledger_name):
                    skipped += 1
                    continue
                line_idx += 1
                row_counter += 1
                if row_counter > MAX_IMPORT_ROWS:
                    warnings.append(f"Row limit reached ({MAX_IMPORT_ROWS}); remaining entries were not imported.")
                    break
                amount_inr = _parse_decimal(_child_text(entry, "AMOUNT"))
                if amount_inr is not None:
                    amount_inr = abs(amount_inr) if not is_credit else -abs(amount_inr)

                messages = [
                    "Ledger-only voucher line contains financial amount without physical quantity; "
                    "cannot derive kg, litres, or kWh from rupees alone."
                ]
                if is_credit:
                    messages.append(f"Voucher type is {voucher_type}; review sign and original invoice link.")

                dup_key = format_duplicate_key(
                    build_duplicate_key(
                        org_id=org_id,
                        facility_id=facility_id,
                        issuer=issuer,
                        doc_type=voucher_type,
                        document_number=doc_no,
                        line_number=line_idx,
                        period_or_fy=period_for_key,
                    )
                )
                rows.append(
                    TallyImportRow(
                        row_number=row_counter,
                        voucher_type=voucher_type,
                        is_credit_note=is_credit,
                        issuer=issuer,
                        document_type=voucher_type,
                        document_number=doc_no,
                        line_number=line_idx,
                        voucher_date=iso_date,
                        period_label=resolved_period,
                        fiscal_year=fy_label,
                        description=ledger_name,
                        activity_kind=_infer_activity_kind(ledger_name, None),
                        quantity_raw=None,
                        unit_raw=None,
                        normalised_quantity=None,
                        normalised_unit=None,
                        amount_inr=amount_inr,
                        needs_physical_quantity=True,
                        duplicate_key=dup_key,
                        messages=messages,
                        guid=guid,
                    )
                )
        if row_counter > MAX_IMPORT_ROWS:
            break

    if not vouchers:
        warnings.append("No TallyPrime <VOUCHER> elements were found in the uploaded XML.")

    summary = _reconcile_rows(
        rows, existing_keys=existing_keys, skipped_tax_or_cancelled=skipped
    )
    return TallyImportPreview(
        source_format="tallyprime_xml",
        preset_used="tallyprime",
        rows=rows,
        summary=summary,
        warnings=warnings,
    )


# ---------------------------------------------------------------------------
# Configurable accounting CSV importer
# ---------------------------------------------------------------------------


def validate_csv_mapping(custom_mapping: Optional[Dict[str, str]]) -> Dict[str, str]:
    """Validate user-provided canonical_field -> csv_column_header mapping."""
    if not custom_mapping:
        return {}
    cleaned: Dict[str, str] = {}
    for canonical, header in custom_mapping.items():
        c_key = str(canonical or "").strip().lower()
        h_val = str(header or "").strip()
        if c_key not in _CANONICAL_CSV_FIELDS:
            raise TallyImportError(
                f"Unknown mapping target field '{canonical}'.", code="invalid_mapping"
            )
        if h_val:
            cleaned[c_key] = h_val
    return cleaned


def _resolve_header_mapping(
    fieldnames: Sequence[str],
    preset: MappingPresetName,
    custom_mapping: Optional[Dict[str, str]],
) -> Dict[str, str]:
    header_lookup = {h.strip().lower(): h for h in fieldnames if h and h.strip()}
    preset_aliases = CSV_MAPPING_PRESETS.get(preset, CSV_MAPPING_PRESETS["generic_accounting"])
    resolved: Dict[str, str] = {}

    for canonical, aliases in preset_aliases.items():
        for alias in aliases:
            if alias.lower() in header_lookup:
                resolved[canonical] = header_lookup[alias.lower()]
                break

    for canonical, header in validate_csv_mapping(custom_mapping).items():
        if header.lower() in header_lookup:
            resolved[canonical] = header_lookup[header.lower()]
        else:
            resolved[canonical] = header

    return resolved


def import_accounting_csv(
    content_bytes: bytes,
    *,
    preset: MappingPresetName = "generic_accounting",
    custom_mapping: Optional[Dict[str, str]] = None,
    org_id: Optional[str] = None,
    facility_id: Optional[str] = None,
    default_period: Optional[str] = None,
    existing_keys: Optional[Iterable[Dict[str, Any]]] = None,
) -> TallyImportPreview:
    """Parse accounting/Tally CSV with reusable presets and strict physical-quantity separation."""
    if not content_bytes:
        raise TallyImportError("Uploaded CSV file is empty.", code="empty_import")
    if len(content_bytes) > MAX_IMPORT_BYTES:
        raise TallyImportError(
            f"CSV file exceeds maximum allowed size of {MAX_IMPORT_BYTES // (1024 * 1024)} MiB.",
            code="import_too_large",
        )
    if b"\x00" in content_bytes:
        raise TallyImportError("Binary bytes are not permitted in CSV imports.", code="invalid_csv")

    try:
        decoded = content_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise TallyImportError("CSV file must be encoded as UTF-8.", code="invalid_encoding") from exc

    reader = csv.DictReader(io.StringIO(decoded))
    if not reader.fieldnames:
        raise TallyImportError("CSV file is missing a header row.", code="missing_headers")

    mapping = _resolve_header_mapping(reader.fieldnames, preset, custom_mapping)
    rows: List[TallyImportRow] = []
    warnings: List[str] = []

    def _get_cell(raw_row: Dict[str, Any], field_name: str) -> Optional[str]:
        col = mapping.get(field_name)
        if not col:
            return None
        val = raw_row.get(col)
        return _clean_text(val) if val is not None else None

    for idx, raw_row in enumerate(reader, start=1):
        if idx > MAX_IMPORT_ROWS:
            warnings.append(f"Row limit reached ({MAX_IMPORT_ROWS}); remaining rows were not imported.")
            break

        # Skip completely blank lines
        if not any(_clean_text(v) for v in raw_row.values() if v is not None):
            continue

        messages: List[str] = []
        raw_vtype = _get_cell(raw_row, "voucher_type")
        voucher_type = _normalize_voucher_type(raw_vtype)
        is_credit = voucher_type in ("credit_note", "return")

        issuer = _get_cell(raw_row, "issuer")
        doc_no = _get_cell(raw_row, "document_number")
        description = _get_cell(raw_row, "description")
        raw_line = _get_cell(raw_row, "line_number")
        line_number = 1
        if raw_line is not None:
            try:
                line_number = max(1, int(Decimal(raw_line)))
            except (InvalidOperation, ValueError):
                messages.append(f"Invalid line number '{raw_line}'; defaulted to 1.")

        raw_date = _get_cell(raw_row, "date")
        iso_date, period_from_date, fy_label = _parse_date_fields(raw_date)
        period_label = _get_cell(raw_row, "period") or period_from_date or _clean_text(default_period)
        period_for_key = fy_label or period_label

        raw_qty = _get_cell(raw_row, "quantity")
        raw_unit = _get_cell(raw_row, "unit")
        qty_val, unit_val = _parse_qty_and_unit(raw_qty, raw_unit)
        if raw_qty is not None and qty_val is None:
            rows.append(
                TallyImportRow(
                    row_number=idx,
                    voucher_type=voucher_type,
                    is_credit_note=is_credit,
                    issuer=issuer,
                    document_type=voucher_type,
                    document_number=doc_no,
                    line_number=line_number,
                    voucher_date=iso_date,
                    period_label=period_label,
                    fiscal_year=fy_label,
                    description=description,
                    row_status="error",
                    messages=[f"Could not parse quantity '{raw_qty}'."],
                )
            )
            continue

        raw_amt = _get_cell(raw_row, "amount_inr")
        amount_inr = _parse_decimal(raw_amt)
        if raw_amt is not None and amount_inr is None:
            messages.append(f"Could not parse amount_inr '{raw_amt}'; financial value left blank.")

        norm_qty, norm_unit, conv_err = convert_quantity(
            qty_val, unit_val, activity_hint=description
        )
        needs_phys = False
        if norm_qty is None:
            needs_phys = True
            if amount_inr is not None:
                messages.append(
                    "Rupee amount alone cannot establish kg, litres, or kWh; enter physical quantity."
                )
            else:
                messages.append("Physical quantity is missing.")
        elif conv_err:
            needs_phys = True
            messages.append(conv_err)
        elif norm_unit is None:
            needs_phys = True
            messages.append("Physical unit is missing.")

        if is_credit:
            messages.append(f"Voucher type is {voucher_type}; verify sign and linked original invoice.")

        activity_kind = _get_cell(raw_row, "activity_kind") or _infer_activity_kind(
            description, norm_unit
        )
        dup_key = format_duplicate_key(
            build_duplicate_key(
                org_id=org_id,
                facility_id=facility_id,
                issuer=issuer,
                doc_type=voucher_type,
                document_number=doc_no,
                line_number=line_number,
                period_or_fy=period_for_key,
            )
        )

        rows.append(
            TallyImportRow(
                row_number=idx,
                voucher_type=voucher_type,
                is_credit_note=is_credit,
                issuer=issuer,
                document_type=voucher_type,
                document_number=doc_no,
                line_number=line_number,
                voucher_date=iso_date,
                period_label=period_label,
                fiscal_year=fy_label,
                description=description,
                activity_kind=activity_kind,
                quantity_raw=qty_val,
                unit_raw=unit_val,
                normalised_quantity=norm_qty,
                normalised_unit=norm_unit,
                amount_inr=amount_inr,
                needs_physical_quantity=needs_phys,
                duplicate_key=dup_key,
                messages=messages,
            )
        )

    summary = _reconcile_rows(rows, existing_keys=existing_keys)
    return TallyImportPreview(
        source_format="csv",
        preset_used=preset,
        mapping_used=mapping,
        rows=rows,
        summary=summary,
        warnings=warnings,
    )
