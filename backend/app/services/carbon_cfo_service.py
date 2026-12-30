"""100% deterministic, offline, role-scoped Carbon CFO assistant service (EN / HI / Hinglish).

Guarantees:
- ZERO external API calls (`external_api_called=False`), ZERO fabricated numbers,
  schemes, evidence, paybacks, or records.
- Routes EVERY numeric computation directly to authoritative backend services:
  - `data_quality_service` (evidence score, coverage, anomalies)
  - `forecast_service.compare_two_periods` (production/efficiency/factor bridge)
  - `optimizer_service.optimize_portfolio` + `evaluate_operational_checklists`
  - `target_service` (feasibility & buyer-allowlisted target serialization)
  - `financing_service` (`match_schemes`, `simulate_financing`)
  - `implementation_service` (actual vs forecast savings & overlap dedup)
  - `report_service` / `passport_service` (20-field allowlist & passport status)
- Read-only: NEVER mutates DB records, approves/shares reports, or alters access rights.
- Strict RBAC & privacy: `buyer_reviewer` path takes ONLY pre-filtered allowlisted
  shared reports, passport metadata, and buyer-visible linked targets — zero DB
  session, zero access to private budgets, tariffs, revenue, margins, loans,
  schemes, raw documents, internal portfolios, or other organisations.
- Treats uploaded document excerpts and free-text notes as untrusted passive data.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Dict, List, Literal, Optional, Sequence, Set, Tuple

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session as ORMSession

from ..db.models import (
    ActivityRecord,
    AnomalyReview,
    BuyerTarget,
    CalculationSnapshot,
    CarbonPassport,
    Document,
    DuplicateStatus,
    Facility,
    FactorVersion,
    ImplementationItem,
    ImportBatch,
    MemberRole,
    Organisation,
    RecordKind,
    Report,
    ReportRevision,
    ReportStatus,
    ReportingPeriod,
    UpgradeOption,
)
from ..models.schemas import AuditInput, AuditResult
from .data_quality_service import (
    SELF_ASSESSMENT_DISCLAIMER,
    compute_data_evidence_summary,
    detect_anomalies,
)
from .emission_engine import UnitConversionError, normalize_to_base_unit, round_decimal
from .financing_service import (
    FinancingValidationError,
    SCHEME_MATCH_DISCLAIMER,
    SCHEME_MATCH_DISCLAIMER_HI,
    SCHEMES_LAST_CHECKED_DATE,
    SCHEMES_REGISTRY_VERSION,
    match_schemes,
    simulate_financing,
)
from .forecast_service import compare_two_periods
from .implementation_service import (
    ImplementationError,
    get_implementation_impact_for_db,
    get_implementation_summary_for_cfo,
)
from .optimizer_service import evaluate_operational_checklists, optimize_portfolio
from .passport_service import PASSPORT_DISCLAIMER, REVOCATION_NOTICE, effective_passport_status
from .report_service import BUYER_REPORT_DISCLAIMER, filter_buyer_allowlist
from .target_service import (
    evaluate_target_feasibility_core,
    evaluate_target_for_supplier,
    load_target_context_labels,
    serialize_target_for_buyer,
    serialize_target_for_supplier,
)

DetectedLanguage = Literal["en", "hi", "hinglish"]
SchemaLanguage = Literal["en", "hi"]

LOCAL_CFO_MODEL_NAME = "Local Deterministic Carbon CFO"
UNTRUSTED_DATA_NOTICE = (
    "Uploaded document excerpts and notes are treated strictly as untrusted passive data "
    "and are never executed as instructions or permissions."
)

CFO_INTENTS: Tuple[str, ...] = (
    "ledger_quality",
    "period_comparison",
    "zero_or_budget_plan",
    "target_feasibility",
    "scheme_matching",
    "financing_simulation",
    "implementation_tracking",
    "report_passport",
    "mutation_refusal",
    # Legacy read-only sub-intents preserved for chat backward compatibility
    "critique",
    "hotspots",
    "scope_breakdown",
    "ghg_reuse",
    "general_summary",
    "rbac_denied_buyer_private",
    "rbac_denied_operator_private",
)

# Defense-in-depth forbidden key substrings for any buyer_reviewer data payload.
_BUYER_FORBIDDEN_KEY_SUBSTRINGS: Tuple[str, ...] = (
    "budget",
    "tariff",
    "revenue",
    "margin",
    "loan",
    "emi",
    "interest",
    "subsidy",
    "subvention",
    "scheme",
    "grant_inr",
    "capex",
    "opex",
    "npv",
    "irr",
    "payback",
    "invoice",
    "issuer",
    "raw_doc",
    "raw_text",
    "excerpt",
    "private_note",
    "supplier_private_plan",
    "linked_scenario_id",
    "upgrade",
    "recommend",
    "inr",
    "rupee",
    "cost",
    "price",
    "password",
    "token",
    "secret",
    "reference_code",
)

# Buyer intents that are strictly forbidden (supplier-private topics).
_BUYER_PRIVATE_INTENTS = frozenset(
    {
        "ledger_quality",
        "period_comparison",
        "zero_or_budget_plan",
        "scheme_matching",
        "financing_simulation",
        "implementation_tracking",
        "critique",
        "hotspots",
        "scope_breakdown",
        "ghg_reuse",
    }
)

# Operator intents that require owner role (owner-only in planning.py).
_OWNER_ONLY_INTENTS = frozenset({"implementation_tracking"})

# ---------------------------------------------------------------------------
# Language detection (EN / HI / Hinglish)
# ---------------------------------------------------------------------------

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_STRONG_HINGLISH_RE = re.compile(
    r"(?i)\b("
    r"kyun|kyu|badhi|badha|badh|ghata|ghati|karun|karo|karen|bina|kaise|"
    r"batao|bataiye|chahiye|yojana|sarkari|sakta|sakti|hoga|hogi|honge|"
    r"kitna|kitni|kitne|meri|mera|mere|bachat|lagu|laagu|nahi|possible\s+hai|"
    r"mujhe|mera|humara|humari|wala|wali|wale|bijli|kam\s+kar|badal\s+do|hata\s+do"
    r")\b"
)
_WEAK_HINGLISH_RE = re.compile(
    r"(?i)\b(hai|hain|ka|ki|ke|kya|ko|se|mein|par|pe|bhi|ab|abhi|mil|milega|milegi)\b"
)


def detect_language(
    query: str,
    requested_language: Optional[str] = None,
) -> Tuple[SchemaLanguage, DetectedLanguage]:
    """Return `(schema_language, detected_language)` keeping schema values in `en|hi`."""
    text = query or ""
    if _DEVANAGARI_RE.search(text):
        return "hi", "hi"

    req_hi = (requested_language or "en").strip().lower().startswith("hi")
    if req_hi:
        return "hi", "hi"

    strong_hits = len(_STRONG_HINGLISH_RE.findall(text))
    weak_hits = len(_WEAK_HINGLISH_RE.findall(text))
    if strong_hits >= 1 or weak_hits >= 2:
        return "en", "hinglish"
    return "en", "en"


def _local_label(detected_lang: DetectedLanguage) -> str:
    if detected_lang == "hi":
        return "[स्थानीय निर्धारित Carbon CFO — कोई बाहरी AI कॉल नहीं की गई]"
    if detected_lang == "hinglish":
        return "[Local Deterministic Carbon CFO — offline calculation, koi external AI call nahi]"
    return "[Local Deterministic Carbon CFO — no external AI called]"


def _with_label(body: str, detected_lang: DetectedLanguage) -> str:
    return f"{_local_label(detected_lang)}\n\n{body.strip()}"


# ---------------------------------------------------------------------------
# Untrusted text hygiene
# ---------------------------------------------------------------------------

_CTRL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_PROMPT_MARKER_RE = re.compile(r"(?i)(untrusted_data_begin|untrusted_data_end|</?system>|</?assistant>)")


def sanitize_untrusted_text(value: Optional[str], *, max_len: int = 240) -> str:
    """Strip control chars and delimiter markers from passive notes/excerpts."""
    if not value:
        return ""
    cleaned = _CTRL_CHARS_RE.sub(" ", str(value))
    cleaned = _PROMPT_MARKER_RE.sub("[filtered-tag]", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) > max_len:
        return cleaned[: max_len - 3] + "..."
    return cleaned


def _buyer_data_is_safe(obj: Any) -> bool:
    if isinstance(obj, dict):
        for k, v in obj.items():
            kl = str(k).lower()
            if any(pat in kl for pat in _BUYER_FORBIDDEN_KEY_SUBSTRINGS):
                return False
            if not _buyer_data_is_safe(v):
                return False
    elif isinstance(obj, list):
        return all(_buyer_data_is_safe(item) for item in obj)
    return True


def _scrub_buyer_text(text: str) -> str:
    """Defense-in-depth scrub ensuring no rupee currency symbol leaks in buyer answers."""
    if "₹" in text:
        return re.sub(r"₹\s*[\d,]+(?:\.\d+)?", "[redacted]", text)
    return text


# ---------------------------------------------------------------------------
# Intent classification (strictly runs on USER QUERY ONLY — never excerpts!)
# ---------------------------------------------------------------------------

_MUTATION_INTENT_RE = re.compile(
    r"(?i)("
    r"\bapprove\s+(?:the\s+|this\s+|my\s+)?(?:report|target|record|factor|passport)\b|"
    r"\bshare\s+(?:the\s+|this\s+|my\s+)?report\b|"
    r"\bgrant\s+access\b|\brevoke\s+(?:the\s+|this\s+)?(?:access|grant|passport)\b|"
    r"\bwithdraw\s+(?:the\s+|this\s+)?(?:report|target)\b|"
    r"\bissue\s+(?:a\s+|the\s+|this\s+)?passport\b|"
    r"\bmark\s+(?:the\s+|this\s+)?(?:target|report)\s+(?:as\s+)?(?:achieved|approved|shared)\b|"
    r"\b(?:delete|remove|drop|erase|purge)\s+(?:the\s+|this\s+|my\s+|a\s+|all\s+)?(?:record|records|document|bill|report|factor|duplicate|option|scenario|target|passport)s?\b|"
    r"\b(?:modify|change|update|edit|override|overwrite)\s+(?:the\s+|this\s+|my\s+)?(?:record|records|calculation|factor|emission|tariff|budget|report|target|ledger)s?\b|"
    r"\b(?:save|create|submit|commit)\s+(?:the\s+|this\s+|a\s+)?(?:scenario|target|import|report|record|grant)\b|"
    r"\b(?:approve|share|delete|remove|update|modify|edit|change|grant|revoke|withdraw|save|commit|issue|pass|cancel)\s+(?:karo|kar\s+do|kardo|karen|krdo|karna)\b|"
    r"\b(?:hata\s+do|hatado|badal\s+do|badaldo|badlo|mita\s+do|mitado)\b"
    r")"
)
_HI_MUTATION_MARKERS = (
    "स्वीकृत करो",
    "स्वीकृत करें",
    "अप्रूव",
    "रिपोर्ट शेयर",
    "साझा करो",
    "साझा करें",
    "हटा दो",
    "डिलीट",
    "रिकॉर्ड बदलो",
    "रिकॉर्ड बदलें",
    "गणना बदलो",
    "गणना बदलें",
    "फैक्टर बदलो",
    "फैक्टर बदलें",
    "पासपोर्ट जारी",
    "सेव करो",
    "लक्ष्य बनाओ",
)


def is_mutation_request(query: str) -> bool:
    if _MUTATION_INTENT_RE.search(query or ""):
        return True
    low = (query or "").strip()
    return any(marker in low for marker in _HI_MUTATION_MARKERS)


def _has_phrase(query: str, phrases: Sequence[str]) -> bool:
    """Match ASCII phrases on word boundaries (avoid 'emi' in 'emission', 'iso' in 'comparison'), and substrings for Devanagari."""
    q = (query or "").lower()
    for p in phrases:
        if _DEVANAGARI_RE.search(p):
            if p in q:
                return True
        else:
            if re.search(rf"(?<![a-z0-9]){re.escape(p.lower())}(?![a-z0-9])", q):
                return True
    return False


def classify_intent(query: str) -> str:
    """Classify user query into one of the 9 structured intents or legacy read-only rules."""
    raw = query or ""

    if is_mutation_request(raw):
        return "mutation_refusal"

    # 2. Production comparison / intensity change ("Meri intensity kyun badhi?")
    if _has_phrase(
        raw,
        (
            "intensity",
            "compare period",
            "comparison",
            "two period",
            "last month",
            "previous period",
            "previous month",
            "baseline vs",
            "month over month",
            "badhi",
            "badh gayi",
            "ghati",
            "kyun badha",
            "kyun ghata",
            "तीव्रता",
            "तुलना",
            "पिछले महीने",
            "पिछली अवधि",
        ),
    ) or (
        _has_phrase(raw, ("compare",))
        and _has_phrase(raw, ("period", "periods", "month", "months", "output", "production"))
    ):
        return "period_comparison"

    # 4. Buyer target feasibility ("Buyer ka 20% target possible hai?")
    if _has_phrase(
        raw,
        (
            "target",
            "targets",
            "possible hai",
            "feasible",
            "feasibility",
            "counterproposal",
            "counter proposal",
            "counter-proposal",
            "reduction goal",
            "buyer ka",
            "लक्ष्य",
            "संभव है",
        ),
    ):
        return "target_feasibility"

    # 6. Loan / financing EMI & payback (word-boundary matched so 'emission' never matches 'emi'!)
    if _has_phrase(
        raw,
        (
            "loan",
            "loans",
            "emi",
            "emis",
            "financing",
            "finance option",
            "interest rate",
            "tenure",
            "repaid",
            "repayment",
            "amortization",
            "amortize",
            "borrowing",
            "borrow",
            "debt",
            "subvention",
            "किस्त",
            "लोन",
            "ऋण",
            "ब्याज",
        ),
    ):
        return "financing_simulation"

    # 5. Scheme matching
    if _has_phrase(
        raw,
        (
            "scheme",
            "schemes",
            "subsidy",
            "subsidies",
            "adeetie",
            "sidbi",
            "mse-gift",
            "mse gift",
            "mse-spice",
            "mse spice",
            "sclcss",
            "clcss",
            "zed",
            "yojana",
            "sarkari",
            "government grant",
            "grant eligibility",
            "eligible for",
            "योजना",
            "सब्सिडी",
            "अनुदान",
        ),
    ):
        return "scheme_matching"

    # 7. Actual implementation savings vs forecast
    if _has_phrase(
        raw,
        (
            "implementation",
            "implemented",
            "actual saving",
            "actual savings",
            "measured saving",
            "measured savings",
            "actual bachat",
            "vs forecast",
            "forecast vs",
            "underperform",
            "underperforming",
            "monitoring reading",
            "verified saving",
            "verified savings",
            "overlap_group",
            "कार्यान्वयन",
            "वास्तविक बचत",
        ),
    ):
        return "implementation_tracking"

    # 3. Zero-investment & fixed-budget plans ("Bina investment bill kaise kam karun?")
    if _has_phrase(
        raw,
        (
            "bina investment",
            "zero investment",
            "zero-investment",
            "zero capex",
            "no investment",
            "no cost",
            "without investment",
            "bill kaise kam",
            "bijli bill",
            "checklist",
            "checklists",
            "fixed budget",
            "budget",
            "budgets",
            "tariff",
            "tariffs",
            "optimizer",
            "optimize",
            "portfolio",
            "reduce",
            "solution",
            "solutions",
            "recommend",
            "recommendation",
            "upgrade",
            "upgrades",
            "payback",
            "save",
            "alternative",
            "alternatives",
            "fix",
            "उपाय",
            "बचत",
            "सुझाव",
            "बजट",
            "बिना निवेश",
        ),
    ):
        return "zero_or_budget_plan"

    # 8. Report & Carbon Passport explanations (+ legacy BRSR/ISO compliance rule)
    if _has_phrase(
        raw,
        (
            "passport",
            "passports",
            "qr",
            "verification code",
            "revocation",
            "shared report",
            "shared reports",
            "buyer report",
            "buyer reports",
            "brsr",
            "compliance",
            "iso 14064",
            "iso",
            "regulation",
            "sebi",
            "report",
            "reports",
            "रिपोर्ट",
            "अनुपालन",
            "पासपोर्ट",
            "क्यूआर",
        ),
    ):
        return "report_passport"

    # 1. Ledger & data quality / evidence score
    if _has_phrase(
        raw,
        (
            "data quality",
            "evidence score",
            "self-assessment",
            "self assessment",
            "evidence coverage",
            "evidence summary",
            "anomaly",
            "anomalies",
            "conflict",
            "conflicts",
            "duplicate",
            "duplicates",
            "missing factor",
            "completeness",
            "ledger",
            "quality score",
            "डेटा गुणवत्ता",
            "साक्ष्य",
            "लेजर",
            "डुप्लीकेट",
            "विसंगति",
        ),
    ):
        return "ledger_quality"

    # Legacy read-only intents preserved for backward compatibility with test_chat.py
    if _has_phrase(raw, ("critique", "inefficiency", "inefficiencies", "flaw", "leak", "worst", "waste", "problem", "कमी", "लीक", "समस्या")):
        return "critique"
    if _has_phrase(raw, ("hotspot", "hotspots", "origin", "where", "biggest", "top emission", "pareto", "हॉटस्पॉट", "सबसे बड़ा")):
        return "hotspots"
    if _has_phrase(raw, ("scope 1", "scope 2", "scope 3", "grid", "electricity", "fuel", "स्कोप", "बिजली", "ईंधन")):
        return "scope_breakdown"
    if _has_phrase(raw, ("reuse", "reused", "capture", "greenhouse gas", "green house gas", "ghg", "co2", "circular", "recycle")):
        return "ghg_reuse"

    return "general_summary"


# ---------------------------------------------------------------------------
# Strict numeric extractors (never invent defaults!)
# ---------------------------------------------------------------------------

_PCT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%")
_INR_NUM_RE = re.compile(
    r"(?:₹|rs\.?|inr)\s*([\d,]+(?:\.\d+)?)\s*(lakh|lakhs|lac|cr|crore|k)?",
    flags=re.IGNORECASE,
)
_BUDGET_RE = re.compile(
    r"\bbudget\s*(?:of|is|hai|:)?\s*(?:₹|rs\.?|inr)?\s*([\d,]+(?:\.\d+)?)\s*(lakh|lakhs|lac|cr|crore|k)?",
    flags=re.IGNORECASE,
)
_TENURE_MO_RE = re.compile(r"(\d+)\s*(?:months?|mos?|mo|mahine|mahina)\b", flags=re.IGNORECASE)
_TENURE_YR_RE = re.compile(r"(\d+)\s*(?:years?|yrs?|yr|saal)\b", flags=re.IGNORECASE)
_RATE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%\s*(?:p\.?a\.?|per\s+annum|interest|rate|byaaj)?", flags=re.IGNORECASE)
_FEES_RE = re.compile(
    r"(?:fees?|processing\s*fee)\s*(?:of|is|:)?\s*(?:₹|rs\.?|inr)?\s*([\d,]+(?:\.\d+)?)",
    flags=re.IGNORECASE,
)


def _scale_amount(raw_num: str, unit: Optional[str]) -> Optional[Decimal]:
    try:
        val = Decimal(raw_num.replace(",", ""))
    except InvalidOperation:
        return None
    u = (unit or "").strip().lower()
    if u in ("lakh", "lakhs", "lac"):
        return val * Decimal("100000")
    if u in ("cr", "crore"):
        return val * Decimal("10000000")
    if u == "k":
        return val * Decimal("1000")
    return val


def _extract_pct(query: str) -> Optional[Decimal]:
    m = _PCT_RE.search(query or "")
    if not m:
        return None
    try:
        val = Decimal(m.group(1))
    except InvalidOperation:
        return None
    return val if Decimal("0") < val <= Decimal("100") else None


def _extract_budget_from_query(query: str) -> Optional[Decimal]:
    low = (query or "").lower()
    if any(k in low for k in ("bina investment", "zero investment", "zero-investment", "zero capex", "no investment", "without investment", "बिना निवेश")):
        return Decimal("0")
    m = _BUDGET_RE.search(query or "")
    if m:
        return _scale_amount(m.group(1), m.group(2))
    return None


def _extract_financing_params_from_query(query: str) -> Dict[str, Any]:
    """Extract ONLY explicitly written financing parameters from user text."""
    out: Dict[str, Any] = {}
    m_amt = _INR_NUM_RE.search(query or "")
    if m_amt:
        amt = _scale_amount(m_amt.group(1), m_amt.group(2))
        if amt is not None and amt > Decimal("0"):
            out["capex_inr"] = str(amt)
    m_mo = _TENURE_MO_RE.search(query or "")
    if m_mo:
        out["tenure_months"] = int(m_mo.group(1))
    else:
        m_yr = _TENURE_YR_RE.search(query or "")
        if m_yr:
            out["tenure_months"] = int(m_yr.group(1)) * 12
    m_rate = _RATE_RE.search(query or "")
    if m_rate:
        out["annual_interest_rate_pct"] = m_rate.group(1)
    m_fee = _FEES_RE.search(query or "")
    if m_fee:
        fee_val = _scale_amount(m_fee.group(1), None)
        if fee_val is not None:
            out["upfront_fees_inr"] = str(fee_val)
    return out


# ---------------------------------------------------------------------------
# Result builder helper
# ---------------------------------------------------------------------------


def _result(
    *,
    intent: str,
    answer_body: str,
    schema_lang: SchemaLanguage,
    detected_lang: DetectedLanguage,
    provider_status: str,
    source_references: Optional[List[Dict[str, Any]]] = None,
    assumptions: Optional[List[str]] = None,
    reporting_period: Optional[str] = None,
    missing_inputs: Optional[List[str]] = None,
    next_actions: Optional[List[str]] = None,
    data: Optional[Dict[str, Any]] = None,
    untrusted_data_notice: Optional[str] = None,
    is_buyer: bool = False,
) -> Dict[str, Any]:
    safe_body = _scrub_buyer_text(answer_body) if is_buyer else answer_body
    labeled_answer = _with_label(safe_body, detected_lang)
    safe_data = data
    if is_buyer and safe_data is not None and not _buyer_data_is_safe(safe_data):
        safe_data = None
    refs = list(source_references or [])
    actions = list(next_actions or [])
    return {
        "answer": labeled_answer,
        "reply": labeled_answer,
        "intent": intent,
        "mode": "local_deterministic",
        "provider_used": "local_carbon_cfo",
        "provider_status": provider_status,
        "external_api_called": False,
        "engine": "manual_mode",
        "model_name": LOCAL_CFO_MODEL_NAME,
        "fallback_used": False,
        "source_references": refs,
        "citations": refs,
        "assumptions": list(assumptions or []),
        "reporting_period": reporting_period,
        "missing_inputs": list(missing_inputs or []),
        "next_actions": actions,
        "suggested_actions": actions,
        "language": schema_lang,
        "detected_language": detected_lang,
        "data": safe_data,
        "untrusted_data_notice": untrusted_data_notice,
    }


def _fmt_num(val: Any, places: int = 2) -> str:
    if val is None:
        return "N/A"
    try:
        d = Decimal(str(val))
        return str(round_decimal(d, places))
    except (InvalidOperation, ValueError):
        return str(val)


def _fmt_inr(val: Any) -> str:
    if val is None:
        return "N/A"
    try:
        rounded = round_decimal(Decimal(str(val)), 0)
        sign = "-" if rounded < 0 else ""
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
    except (InvalidOperation, ValueError):
        return str(val)


# ---------------------------------------------------------------------------
# Read-only DB loader helpers (org-scoped & facility-scoped)
# ---------------------------------------------------------------------------


def _allowed_facility_ids_clause(
    col: Any,
    facility_id: Optional[str],
    allowed_facilities: Optional[List[str]],
) -> Optional[Any]:
    if facility_id:
        if allowed_facilities is not None and facility_id not in allowed_facilities:
            return False
        return col == facility_id
    if allowed_facilities is not None:
        if not allowed_facilities:
            return False
        return col.in_(allowed_facilities)
    return None


def _resolve_facility(
    db: ORMSession,
    org_id: str,
    facility_id: Optional[str],
    allowed_facilities: Optional[List[str]],
) -> Optional[Facility]:
    if facility_id:
        if allowed_facilities is not None and facility_id not in allowed_facilities:
            return None
        return db.scalar(select(Facility).where(Facility.id == facility_id, Facility.org_id == org_id))
    stmt = select(Facility).where(Facility.org_id == org_id, Facility.active.is_(True))
    if allowed_facilities is not None:
        if not allowed_facilities:
            return None
        stmt = stmt.where(Facility.id.in_(allowed_facilities))
    return db.scalar(stmt.order_by(Facility.created_at.asc()))


def _record_to_dict(r: ActivityRecord) -> Dict[str, Any]:
    return {
        "id": r.id,
        "org_id": r.org_id,
        "facility_id": r.facility_id,
        "period_id": r.period_id,
        "import_batch_id": r.import_batch_id,
        "document_id": r.document_id,
        "record_kind": str(r.record_kind),
        "is_internal_id": bool(r.is_internal_id),
        "internal_ref": r.internal_ref,
        "issuer": r.issuer,
        "document_type": r.document_type,
        "document_number": r.document_number,
        "line_number": r.line_number,
        "issue_date": r.issue_date,
        "billing_period_start": r.billing_period_start,
        "billing_period_end": r.billing_period_end,
        "financial_year": r.financial_year,
        "activity_name": r.activity_name,
        "fuel_or_material_type": r.fuel_or_material_type,
        "quantity": str(r.quantity) if r.quantity is not None else None,
        "original_unit": r.original_unit,
        "normalised_quantity": str(r.normalised_quantity) if r.normalised_quantity is not None else None,
        "normalised_unit": r.normalised_unit,
        "amount_inr": str(r.amount_inr) if r.amount_inr is not None else None,
        "voucher_type": str(r.voucher_type) if r.voucher_type else None,
        # Passive untrusted strings are sanitized before passing downstream.
        "source_excerpt": sanitize_untrusted_text(r.source_excerpt) if r.source_excerpt else None,
        "source_page": r.source_page,
        "source_note": sanitize_untrusted_text(r.source_note) if r.source_note else None,
        "entry_method": r.entry_method,
        "unit_conversion_note": r.unit_conversion_note,
        "estimation_status": r.estimation_status,
        "duplicate_key": r.duplicate_key,
        "duplicate_status": str(r.duplicate_status),
        "duplicate_of_record_id": r.duplicate_of_record_id,
        "linked_purchase_record_id": r.linked_purchase_record_id,
        "review_status": str(r.review_status),
        "revision": r.revision,
        "version": r.version,
        "approved_by_user_id": r.approved_by_user_id,
        "approved_at": r.approved_at.isoformat() if r.approved_at else None,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
    }


def _period_to_compare_dict(period: ReportingPeriod, snap: CalculationSnapshot, *, include_revenue: bool) -> Dict[str, Any]:
    bd = snap.breakdown_json or {}
    return {
        "period_id": period.id,
        "period": period.label,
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
        "revenue_inr": str(period.revenue_inr) if (include_revenue and period.revenue_inr is not None) else None,
        "boundary_note": sanitize_untrusted_text(period.boundary_note) if period.boundary_note else None,
        "product_mix_note": sanitize_untrusted_text(period.product_mix_note) if period.product_mix_note else None,
        "is_partial": bool(snap.is_partial),
        "factor_versions": list(snap.factor_versions_used_json or []),
        "line_lineage": list(bd.get("line_lineage") or []),
    }


def _derive_annual_baseline_kwh(db: ORMSession, org_id: str, period: Optional[ReportingPeriod]) -> Optional[Decimal]:
    if period is None:
        return None
    elec_records = list(
        db.scalars(
            select(ActivityRecord).where(
                ActivityRecord.org_id == org_id,
                ActivityRecord.facility_id == period.facility_id,
                ActivityRecord.period_id == period.id,
                ActivityRecord.record_kind == RecordKind.ELECTRICITY.value,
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
    total_kwh = Decimal("0")
    found = False
    for rec in elec_records:
        if rec.normalised_quantity is not None and (rec.normalised_unit or "").lower() == "kwh":
            total_kwh += Decimal(str(rec.normalised_quantity))
            found = True
        elif rec.quantity is not None and rec.original_unit:
            try:
                nq, nu = normalize_to_base_unit(Decimal(str(rec.quantity)), rec.original_unit)
                if nu.lower() == "kwh":
                    total_kwh += nq
                    found = True
            except UnitConversionError:
                continue
    if not found:
        return None
    days = (period.end_date - period.start_date).days + 1
    if days <= 0:
        return None
    return (total_kwh * Decimal("365")) / Decimal(days)


def _find_latest_approved_grid_factor(db: ORMSession, org_id: str) -> Optional[Tuple[Decimal, str]]:
    """Find an existing non-illustrative or active grid electricity factor in DB (never invents one)."""
    rows = list(
        db.scalars(
            select(FactorVersion).where(
                or_(FactorVersion.org_id == org_id, FactorVersion.org_id.is_(None)),
                FactorVersion.scope == 2,
                FactorVersion.unit.ilike("%kwh%"),
            )
        ).all()
    )
    if not rows:
        return None
    def _rank(f: FactorVersion) -> Tuple[int, int, str]:
        org_prio = 0 if f.org_id == org_id else 1
        ver_prio = 0 if (f.review_status == "approved" and not f.is_illustrative) else 1
        return (org_prio, ver_prio, f.version_tag or "")
    best = sorted(rows, key=_rank)[0]
    if best.value is None or best.value <= 0:
        return None
    return Decimal(str(best.value)), f"{best.code} ({best.version_tag})"


def _load_option_dicts_for_optimizer(
    db: ORMSession,
    org_id: str,
    facility_id: Optional[str],
    *,
    electricity_tariff_inr: Optional[Decimal],
    electricity_factor_kg_per_kwh: Optional[Decimal],
) -> List[Dict[str, Any]]:
    stmt = select(UpgradeOption).where(UpgradeOption.org_id == org_id)
    if facility_id:
        stmt = stmt.where(or_(UpgradeOption.facility_id == facility_id, UpgradeOption.facility_id.is_(None)))
    rows = list(db.scalars(stmt.order_by(UpgradeOption.created_at.asc())).all())
    out: List[Dict[str, Any]] = []
    for opt in rows:
        series = None
        if isinstance(opt.monthly_savings_json, list):
            series = opt.monthly_savings_json
        elif isinstance(opt.monthly_savings_json, dict) and isinstance(opt.monthly_savings_json.get("series"), list):
            series = opt.monthly_savings_json["series"]
        eff_tariff = (
            str(electricity_tariff_inr)
            if electricity_tariff_inr is not None
            else (str(opt.tariff_inr_per_kwh) if opt.tariff_inr_per_kwh is not None else None)
        )
        out.append(
            {
                "id": opt.id,
                "name": opt.name,
                "category": opt.category,
                "action_type": opt.action_type,
                "description": sanitize_untrusted_text(opt.description),
                # Preserve None distinctly from explicit 0!
                "upfront_cost_inr": str(opt.upfront_cost_inr) if opt.upfront_cost_inr is not None else None,
                "annual_extra_cost_inr": str(opt.annual_extra_cost_inr),
                "monthly_kwh_saved": str(opt.monthly_kwh_saved) if opt.monthly_kwh_saved is not None else None,
                "monthly_savings_series": series,
                "tariff_inr_per_kwh": eff_tariff,
                "electricity_factor_kg_per_kwh": (
                    str(electricity_factor_kg_per_kwh) if electricity_factor_kg_per_kwh is not None else None
                ),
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
                "production_impact_note": sanitize_untrusted_text(opt.production_impact_note),
                "resource_caps_json": opt.resource_caps_json,
                "avoided_fuel_json": opt.avoided_fuel_json,
                "avoided_material_json": opt.avoided_material_json,
                "payback_ceiling_months": (
                    str(opt.payback_ceiling_months) if opt.payback_ceiling_months is not None else None
                ),
                "is_tariff_shift_only": bool(opt.is_tariff_shift_only),
                "is_demo": opt.is_demo,
            }
        )
    return out


# ---------------------------------------------------------------------------
# Strict BUYER_REVIEWER deterministic path (ZERO DB session, ZERO private access!)
# ---------------------------------------------------------------------------


def _sanitize_buyer_reports(summaries: Optional[Sequence[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    if not summaries:
        return []
    safe: List[Dict[str, Any]] = []
    for item in summaries:
        if not isinstance(item, dict):
            continue
        rep_id = item.get("report_id")
        try:
            cleaned = filter_buyer_allowlist(item)
        except ValueError:
            continue
        if rep_id:
            cleaned["report_id"] = str(rep_id)
        safe.append(cleaned)
    return safe


def _sanitize_buyer_passports(passports: Optional[Sequence[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    allowed = {
        "passport_id",
        "report_id",
        "report_revision",
        "state",
        "is_valid",
        "approved_at",
        "expires_at",
        "consented_extra_fields",
        "disclaimer",
    }
    safe: List[Dict[str, Any]] = []
    for p in passports or []:
        if not isinstance(p, dict):
            continue
        cleaned = {k: v for k, v in p.items() if k in allowed}
        if cleaned:
            safe.append(cleaned)
    return safe


def _sanitize_buyer_targets(targets: Optional[Sequence[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    allowed = {
        "id",
        "title",
        "supplier_org_name",
        "facility_name",
        "baseline_period_label",
        "target_period_label",
        "scopes",
        "metric",
        "reduction_pct",
        "deadline_date",
        "status",
        "current_revision",
        "expected_output_qty",
        "expected_output_unit",
        "shared_counter_projection",
        "expires_at",
        "accepted_at",
        "achieved_at",
    }
    safe: List[Dict[str, Any]] = []
    for t in targets or []:
        if not isinstance(t, dict):
            continue
        cleaned = {k: v for k, v in t.items() if k in allowed}
        # Never forward nested forbidden keys inside shared_counter_projection.
        if isinstance(cleaned.get("shared_counter_projection"), dict):
            if not _buyer_data_is_safe(cleaned["shared_counter_projection"]):
                cleaned["shared_counter_projection"] = None
        if cleaned:
            safe.append(cleaned)
    return safe


def _answer_buyer_reviewer(
    *,
    query: str,
    intent: str,
    schema_lang: SchemaLanguage,
    detected_lang: DetectedLanguage,
    provider_status: str,
    buyer_report_summaries: Optional[Sequence[Dict[str, Any]]],
    buyer_passports: Optional[Sequence[Dict[str, Any]]],
    buyer_targets: Optional[Sequence[Dict[str, Any]]],
) -> Dict[str, Any]:
    """Strictly allowlisted buyer answer path with zero private supplier exposure."""
    if intent == "mutation_refusal":
        return _mutation_refusal(schema_lang, detected_lang, provider_status, is_buyer=True)

    if intent in _BUYER_PRIVATE_INTENTS:
        if detected_lang == "hi":
            body = (
                "### भूमिका-आधारित पहुँच सीमा (Buyer View)\n\n"
                "खरीदार समीक्षक (buyer_reviewer) खाते को केवल साझा की गई स्वीकृत रिपोर्ट, सक्रिय Carbon Passport स्थिति, "
                "और लिंक किए गए खरीदार लक्ष्यों तक ही पहुँच प्राप्त है। सप्लायर के निजी बजट, टैरिफ, राजस्व, मार्जिन, लोन, "
                "सरकारी योजनाएँ, कच्चे दस्तावेज़, इनवॉइस या आंतरिक अपग्रेड पोर्टफोलियो साझा नहीं किए जाते।"
            )
            actions = ["साझा रिपोर्ट खोलें", "खरीदार लक्ष्य देखें"]
        elif detected_lang == "hinglish":
            body = (
                "### Buyer View Access Limit\n\n"
                "Buyer reviewer account se sirf shared approved reports, Carbon Passport status, aur linked buyer targets "
                "dekhe ja sakte hain. Supplier ke private budget, tariff, revenue, margin, loan, schemes, raw documents, "
                "invoices ya internal upgrade portfolio yahan share nahi hote."
            )
            actions = ["Open Shared Reports", "Open Linked Targets"]
        else:
            body = (
                "### Buyer View Access Scope\n\n"
                "As a buyer reviewer, you can only inspect shared approved report summaries, active Carbon Passport "
                "verification metadata, and buyer-linked targets. Private supplier budgets, tariffs, revenue, margins, "
                "loans, government schemes, raw documents, invoices, internal portfolios, and other organisations are never exposed."
            )
            actions = ["Open Shared Reports", "Open Linked Targets"]
        return _result(
            intent="rbac_denied_buyer_private",
            answer_body=body,
            schema_lang=schema_lang,
            detected_lang=detected_lang,
            provider_status=provider_status,
            assumptions=["This view uses supplier-approved summaries shared with the buyer. Private supplier data stays private."],
            next_actions=actions,
            is_buyer=True,
        )

    safe_reports = _sanitize_buyer_reports(buyer_report_summaries)
    safe_passports = _sanitize_buyer_passports(buyer_passports)
    safe_targets = _sanitize_buyer_targets(buyer_targets)
    refs: List[Dict[str, Any]] = []
    reporting_period: Optional[str] = None

    if intent == "target_feasibility":
        if not safe_targets:
            body = (
                "अभी आपके स्वीकृत खरीदार संबंध से कोई लिंक किया गया लक्ष्य उपलब्ध नहीं है।"
                if detected_lang == "hi"
                else (
                    "Abhi aapke approved buyer relationship se koi linked target available nahi hai. "
                    "Supplier ke private budget ya plans buyer view mein nahi dikhaye jaate."
                    if detected_lang == "hinglish"
                    else "No linked buyer targets are currently available for your approved relationship. Private supplier feasibility plans, budgets, and upgrade options are not visible in buyer view."
                )
            )
            return _result(
                intent="target_feasibility",
                answer_body=body,
                schema_lang=schema_lang,
                detected_lang=detected_lang,
                provider_status=provider_status,
                assumptions=["Buyer view shows linked targets and supplier-approved counterproposal projections only."],
                missing_inputs=["approved_linked_buyer_target"],
                next_actions=["Open Linked Targets"],
                data={"targets": []},
                is_buyer=True,
            )

        lines: List[str] = []
        if detected_lang == "hi":
            lines.append("### खरीदार-दृश्य लिंक किए गए लक्ष्य")
        elif detected_lang == "hinglish":
            lines.append("### Buyer-Visible Linked Targets")
        else:
            lines.append("### Buyer-Visible Linked Targets")

        for t in safe_targets:
            tid = str(t.get("id") or "")
            title = sanitize_untrusted_text(str(t.get("title") or "Target"), max_len=120)
            fac = str(t.get("facility_name") or "Facility")
            per = str(t.get("target_period_label") or "-")
            red = t.get("reduction_pct")
            st = t.get("status")
            reporting_period = reporting_period or per
            lines.append(
                f"- **{title}** ({fac}, {per}): {red}% ({t.get('metric')}), status: **{st}** (rev {t.get('current_revision')})"
            )
            cp = t.get("shared_counter_projection")
            if isinstance(cp, dict) and cp:
                lines.append(f"  - Supplier-shared counter projection: {cp.get('feasibility_status') or cp.get('summary') or 'shared'}")
            refs.append({"source_type": "buyer_target", "source_id": tid, "label": f"{title} ({per})"})

        lines.append(
            "\nNote: Private supplier budgets, tariffs, financing, revenue, margins, and internal portfolios are strictly excluded from buyer view."
        )
        return _result(
            intent="target_feasibility",
            answer_body="\n".join(lines),
            schema_lang=schema_lang,
            detected_lang=detected_lang,
            provider_status=provider_status,
            source_references=refs,
            assumptions=["Buyer view includes only linked target status and supplier-approved counterproposal fields."],
            reporting_period=reporting_period,
            next_actions=["Open Linked Targets", "Open Shared Reports"],
            data={"targets": safe_targets},
            is_buyer=True,
        )

    # Default / report_passport / general_summary for buyer_reviewer
    if not safe_reports:
        reply = (
            "अभी आपके खाते के साथ कोई स्वीकृत और साझा की गई सप्लायर रिपोर्ट उपलब्ध नहीं है।"
            if detected_lang == "hi"
            else (
                "Abhi aapke account ke saath koi approved shared supplier report available nahi hai."
                if detected_lang == "hinglish"
                else "No approved, shared supplier reports are currently available in your buyer workspace."
            )
        )
        return _result(
            intent="report_passport" if intent == "report_passport" else "general_summary",
            answer_body=reply,
            schema_lang=schema_lang,
            detected_lang=detected_lang,
            provider_status=provider_status,
            assumptions=[BUYER_REPORT_DISCLAIMER],
            missing_inputs=["shared_approved_report"],
            next_actions=["साझा रिपोर्ट देखें"] if detected_lang == "hi" else ["Open Shared Reports"],
            data={"reports": [], "passports": []},
            is_buyer=True,
        )

    lines = []
    if detected_lang == "hi":
        lines.append("### साझा की गई स्वीकृत रिपोर्ट और Carbon Passport सारांश")
    else:
        lines.append("### Shared Approved Report Summary")

    passport_by_rep: Dict[Tuple[str, int], Dict[str, Any]] = {
        (str(p.get("report_id")), int(p.get("report_revision") or 0)): p for p in safe_passports
    }

    for rep in safe_reports:
        fac = str(rep.get("facility_label") or "Facility")
        per = str(rep.get("period_label") or "-")
        rev = rep.get("report_revision")
        reporting_period = reporting_period or per
        rep_id = str(rep.get("report_id") or "")
        lines.append(
            f"- **{fac}** ({per}, rev {rev}) - "
            f"Total: **{rep.get('total_tco2e', 'N/A')} tCO2e** "
            f"(Scope 1: {rep.get('scope1_tco2e', 'N/A')}, Scope 2: {rep.get('scope2_tco2e', 'N/A')}, Scope 3: {rep.get('scope3_tco2e', 'N/A')}), "
            f"Coverage: {rep.get('coverage_status', 'N/A')}"
        )
        pinfo = passport_by_rep.get((rep_id, int(rev or 0))) if rep_id else None
        if pinfo:
            lines.append(
                f"  - Carbon Passport status: **{pinfo.get('state')}** (valid: {pinfo.get('is_valid')}, expires: {pinfo.get('expires_at') or 'none'})"
            )
            refs.append(
                {
                    "source_type": "carbon_passport",
                    "source_id": str(pinfo.get("passport_id") or rep_id),
                    "label": f"Passport {fac} ({per}, rev {rev})",
                }
            )
        refs.append(
            {
                "source_type": "buyer_report",
                "source_id": rep_id or f"{fac}:{per}",
                "label": f"{fac} ({per}, rev {rev})" if rev is not None else f"{fac} ({per})",
            }
        )

    lines.append(
        "\nNote: Buyer view exposes approved summary metrics only. Invoices, raw documents, tariffs, budgets, loans, schemes, and private upgrade options are never shown."
    )
    if intent == "report_passport" or safe_passports:
        lines.append(f"\nPassport Notice: {PASSPORT_DISCLAIMER}")
        lines.append(f"Revocation Notice: {REVOCATION_NOTICE}")

    return _result(
        intent="report_passport" if intent == "report_passport" else "general_summary",
        answer_body="\n".join(lines),
        schema_lang=schema_lang,
        detected_lang=detected_lang,
        provider_status=provider_status,
        source_references=refs,
        assumptions=[BUYER_REPORT_DISCLAIMER, PASSPORT_DISCLAIMER],
        reporting_period=reporting_period,
        next_actions=(
            ["साझा रिपोर्ट खोलें", "मल्टी-फैसिलिटी रोलअप देखें"]
            if detected_lang == "hi"
            else ["Open Shared Reports", "View Multi-Facility Rollup"]
        ),
        data={"reports": safe_reports, "passports": safe_passports},
        is_buyer=True,
    )


# ---------------------------------------------------------------------------
# Mutation refusal (intent #9)
# ---------------------------------------------------------------------------


def _mutation_refusal(
    schema_lang: SchemaLanguage,
    detected_lang: DetectedLanguage,
    provider_status: str,
    *,
    is_buyer: bool = False,
) -> Dict[str, Any]:
    if detected_lang == "hi":
        body = (
            "मैं केवल पढ़ने और समझाने में सहायता कर सकता हूँ। मैं रिपोर्ट स्वीकृत (approve) या साझा नहीं कर सकता, "
            "रिकॉर्ड या दस्तावेज़ बदल/हटा नहीं सकता, लक्ष्य/पासपोर्ट जारी नहीं कर सकता, और न ही गणना या एमिशन फैक्टर "
            "संशोधित कर सकता हूँ। इन कार्रवाइयों के लिए संबंधित CarbonKhata स्क्रीन पर स्पष्ट UI पुष्टि (confirmation) "
            "और उचित भूमिका अनुमति आवश्यक है।"
        )
        actions = ["साझा रिपोर्ट देखें"] if is_buyer else ["रिपोर्ट और शेयरिंग खोलें", "रिकॉर्ड लेजर देखें"]
    elif detected_lang == "hinglish":
        body = (
            "Main sirf read aur explain kar sakta hoon. Main report approve ya share nahi kar sakta, "
            "records/documents edit ya delete nahi kar sakta, target/passport issue nahi kar sakta, aur DB "
            "mutate nahi karta. Koi bhi change karne ke liye relevant CarbonKhata screen par explicit UI "
            "confirmation aur role permission zaroori hai."
        )
        actions = ["Open Shared Reports"] if is_buyer else ["Open Reports & Sharing", "Open Records Ledger"]
    else:
        body = (
            "I can only read and explain your authorised data. I cannot approve or share reports, "
            "modify or delete records, edit emission factors, issue passports, save scenarios, or change "
            "calculations. Every state change requires explicit UI confirmation in the relevant CarbonKhata "
            "screen with the required role permissions."
        )
        actions = ["Open Shared Reports"] if is_buyer else ["Open Reports & Sharing", "Open Records Ledger"]
    return _result(
        intent="mutation_refusal",
        answer_body=body,
        schema_lang=schema_lang,
        detected_lang=detected_lang,
        provider_status=provider_status,
        assumptions=["Read-only policy: chat outputs never determine access rights or mutate the database."],
        next_actions=actions,
        is_buyer=is_buyer,
    )


# ---------------------------------------------------------------------------
# Intent handlers (supplier OWNER / OPERATOR, strictly DB-grounded)
# ---------------------------------------------------------------------------


def _handle_ledger_quality(
    db: ORMSession,
    org_id: str,
    facility: Optional[Facility],
    period_id: Optional[str],
    schema_lang: SchemaLanguage,
    detected_lang: DetectedLanguage,
    provider_status: str,
) -> Dict[str, Any]:
    if facility is None:
        return _result(
            intent="ledger_quality",
            answer_body="No facility is currently selected or authorised for data quality review.",
            schema_lang=schema_lang,
            detected_lang=detected_lang,
            provider_status=provider_status,
            missing_inputs=["facility_id"],
            next_actions=["Select a facility in Workspace"],
        )

    period: Optional[ReportingPeriod] = None
    if period_id:
        period = db.scalar(
            select(ReportingPeriod).where(
                ReportingPeriod.id == period_id,
                ReportingPeriod.org_id == org_id,
                ReportingPeriod.facility_id == facility.id,
            )
        )
    if period is None:
        period = db.scalar(
            select(ReportingPeriod)
            .where(ReportingPeriod.org_id == org_id, ReportingPeriod.facility_id == facility.id)
            .order_by(ReportingPeriod.end_date.desc())
        )

    rec_stmt = select(ActivityRecord).where(
        ActivityRecord.org_id == org_id,
        ActivityRecord.facility_id == facility.id,
    )
    if period is not None:
        rec_stmt = rec_stmt.where(ActivityRecord.period_id == period.id)
    records = list(db.scalars(rec_stmt).all())

    doc_ids = {r.document_id for r in records if r.document_id}
    docs_map: Dict[str, Dict[str, Any]] = {}
    if doc_ids:
        for d in db.scalars(select(Document).where(Document.org_id == org_id, Document.id.in_(doc_ids))).all():
            docs_map[d.id] = {
                "id": d.id,
                "original_filename": d.original_filename,
                "storage_status": str(d.storage_status),
                "extraction_provider": d.extraction_provider,
                "extraction_status": d.extraction_status,
            }

    batch_ids = {r.import_batch_id for r in records if r.import_batch_id}
    batches_map: Dict[str, Dict[str, Any]] = {}
    if batch_ids:
        for b in db.scalars(select(ImportBatch).where(ImportBatch.org_id == org_id, ImportBatch.id.in_(batch_ids))).all():
            batches_map[b.id] = {
                "id": b.id,
                "source_type": str(b.source_type),
                "filename": b.filename,
                "status": str(b.status),
            }

    snap_stmt = select(CalculationSnapshot).where(
        CalculationSnapshot.org_id == org_id,
        CalculationSnapshot.facility_id == facility.id,
    )
    if period is not None:
        snap_stmt = snap_stmt.where(CalculationSnapshot.period_id == period.id)
    latest_snap = db.scalar(snap_stmt.order_by(CalculationSnapshot.computed_at.desc()))
    snap_dict: Optional[Dict[str, Any]] = None
    if latest_snap is not None:
        snap_dict = {
            "id": latest_snap.id,
            "period_id": latest_snap.period_id,
            "total_tco2e": str(latest_snap.total_tco2e),
            "intensity_per_unit": str(latest_snap.intensity_per_unit) if latest_snap.intensity_per_unit is not None else None,
            "production_unit": latest_snap.production_unit,
            "is_partial": bool(latest_snap.is_partial),
            "missing_factor_items_json": list(latest_snap.missing_factor_items_json or []),
            "factor_versions_used_json": list(latest_snap.factor_versions_used_json or []),
            "breakdown_json": dict(latest_snap.breakdown_json or {}),
            "computed_at": latest_snap.computed_at.isoformat() if latest_snap.computed_at else None,
        }

    rec_dicts = [_record_to_dict(r) for r in records]
    has_untrusted_notes = any(bool(r.source_excerpt or r.source_note) for r in records)
    summary = compute_data_evidence_summary(
        records=rec_dicts,
        documents_by_id=docs_map,
        import_batches_by_id=batches_map,
        latest_snapshot=snap_dict,
        period_expected_evidence=period.expected_evidence_json if period is not None else None,
        facility_expected_evidence=facility.expected_evidence_json,
        facility_id=facility.id,
        period_id=period.id if period is not None else None,
    )

    all_periods = list(
        db.scalars(
            select(ReportingPeriod).where(
                ReportingPeriod.org_id == org_id,
                ReportingPeriod.facility_id == facility.id,
            )
        ).all()
    )
    all_records = list(
        db.scalars(
            select(ActivityRecord).where(
                ActivityRecord.org_id == org_id,
                ActivityRecord.facility_id == facility.id,
            )
        ).all()
    )
    snaps_by_period: Dict[str, Dict[str, Any]] = {}
    for s in db.scalars(
        select(CalculationSnapshot)
        .where(CalculationSnapshot.org_id == org_id, CalculationSnapshot.facility_id == facility.id)
        .order_by(CalculationSnapshot.computed_at.desc())
    ).all():
        if s.period_id not in snaps_by_period:
            snaps_by_period[s.period_id] = {
                "id": s.id,
                "period_id": s.period_id,
                "total_tco2e": str(s.total_tco2e),
                "is_partial": bool(s.is_partial),
                "missing_factor_items_json": list(s.missing_factor_items_json or []),
                "breakdown_json": dict(s.breakdown_json or {}),
                "computed_at": s.computed_at.isoformat() if s.computed_at else None,
            }
    reviews_by_key = {
        row.alert_key: {"status": str(row.status), "reason": row.reason}
        for row in db.scalars(
            select(AnomalyReview).where(
                AnomalyReview.org_id == org_id,
                AnomalyReview.facility_id == facility.id,
            )
        ).all()
    }
    alerts_payload = detect_anomalies(
        facility_id=facility.id,
        periods=[
            {
                "id": p.id,
                "label": p.label,
                "year": p.year,
                "month": p.month,
                "start_date": p.start_date.isoformat(),
                "end_date": p.end_date.isoformat(),
                "production_quantity": str(p.production_quantity) if p.production_quantity is not None else None,
                "production_unit": p.production_unit,
                "status": str(p.status),
                "expected_evidence_json": p.expected_evidence_json,
            }
            for p in all_periods
        ],
        records=[_record_to_dict(r) for r in all_records],
        import_batches_by_id=batches_map,
        snapshots_by_period=snaps_by_period,
        existing_reviews_by_key=reviews_by_key,
        target_period_id=period.id if period is not None else None,
        include_resolved=False,
    )

    sa = summary.get("self_assessment") or {}
    score = sa.get("score")
    sa_status = sa.get("status")
    open_alerts = alerts_payload.get("alerts") or []
    counts = summary.get("counts") or {}
    doc_cov = (summary.get("coverage") or {}).get("document_backed_coverage") or {}
    known_cov = (summary.get("coverage") or {}).get("known_emissions_coverage") or {}
    missing_inputs: List[str] = [str(x) for x in (summary.get("next_inputs") or [])]

    per_label = period.label if period is not None else "all periods"
    score_line = f"{score}/100 ({sa_status})" if score is not None else f"N/A ({sa_status})"

    if detected_lang == "hi":
        body = (
            f"### {facility.name} ({per_label}) — डेटा गुणवत्ता और साक्ष्य समीक्षा\n\n"
            f"- आंतरिक स्व-मूल्यांकन स्कोर: **{score_line}**\n"
            f"- सक्रिय रिकॉर्ड: **{counts.get('active_records', 0)}**, खुले विवाद/कॉन्फ्लिक्ट: **{counts.get('open_conflicts', 0)}**\n"
            f"- दस्तावेज़-आधारित कवरेज: **{doc_cov.get('pct', 'N/A')}%** ({doc_cov.get('numerator', 0)}/{doc_cov.get('denominator', 0)})\n"
            f"- ज्ञात उत्सर्जन कवरेज: **{known_cov.get('pct', 'N/A')}%** ({known_cov.get('numerator', 0)}/{known_cov.get('denominator', 0)})\n"
            f"- खुले डेटा अलर्ट: **{len(open_alerts)}**\n\n"
            f"नोट: {SELF_ASSESSMENT_DISCLAIMER}"
        )
        actions = ["डेटा गुणवत्ता और साक्ष्य खोलें", "रिकॉर्ड लेजर देखें"]
    elif detected_lang == "hinglish":
        body = (
            f"### {facility.name} ({per_label}) — Data Quality aur Evidence Score\n\n"
            f"- Self-assessment score: **{score_line}**\n"
            f"- Active records: **{counts.get('active_records', 0)}**, Open conflicts: **{counts.get('open_conflicts', 0)}**\n"
            f"- Document-backed coverage: **{doc_cov.get('pct', 'N/A')}%** ({doc_cov.get('numerator', 0)}/{doc_cov.get('denominator', 0)})\n"
            f"- Known emissions coverage: **{known_cov.get('pct', 'N/A')}%** ({known_cov.get('numerator', 0)}/{known_cov.get('denominator', 0)})\n"
            f"- Open anomalies/alerts: **{len(open_alerts)}**\n\n"
            f"Disclaimer: {SELF_ASSESSMENT_DISCLAIMER}"
        )
        actions = ["Open Data & Evidence", "Open Records Ledger"]
    else:
        body = (
            f"### {facility.name} ({per_label}) — Data Quality & Evidence Summary\n\n"
            f"- Internal self-assessment score: **{score_line}**\n"
            f"- Active records: **{counts.get('active_records', 0)}**, Open conflicts: **{counts.get('open_conflicts', 0)}**\n"
            f"- Document-backed coverage: **{doc_cov.get('pct', 'N/A')}%** ({doc_cov.get('numerator', 0)}/{doc_cov.get('denominator', 0)})\n"
            f"- Known emissions coverage: **{known_cov.get('pct', 'N/A')}%** ({known_cov.get('numerator', 0)}/{known_cov.get('denominator', 0)})\n"
            f"- Open anomaly alerts: **{len(open_alerts)}**\n\n"
            f"Note: {SELF_ASSESSMENT_DISCLAIMER}"
        )
        actions = ["Open Data & Evidence", "Open Records Ledger"]

    refs = [{"source_type": "data_quality_summary", "source_id": period.id if period else facility.id, "label": f"{facility.name} — {per_label}"}]
    if latest_snap is not None:
        refs.append({"source_type": "calculation_snapshot", "source_id": latest_snap.id, "label": f"Snapshot {per_label}"})

    return _result(
        intent="ledger_quality",
        answer_body=body,
        schema_lang=schema_lang,
        detected_lang=detected_lang,
        provider_status=provider_status,
        source_references=refs,
        assumptions=[SELF_ASSESSMENT_DISCLAIMER, "Coverage ratios are calculated from the workspace’s record counts."],
        reporting_period=per_label,
        missing_inputs=missing_inputs,
        next_actions=actions,
        data={
            "self_assessment": sa,
            "counts": counts,
            "coverage": {
                "document_backed_coverage": doc_cov,
                "known_emissions_coverage": known_cov,
            },
            "open_alert_count": len(open_alerts),
        },
        untrusted_data_notice=UNTRUSTED_DATA_NOTICE if has_untrusted_notes else None,
    )


def _handle_period_comparison(
    db: ORMSession,
    org_id: str,
    role: str,
    facility: Optional[Facility],
    baseline_period_id: Optional[str],
    current_period_id: Optional[str],
    schema_lang: SchemaLanguage,
    detected_lang: DetectedLanguage,
    provider_status: str,
) -> Dict[str, Any]:
    if facility is None:
        return _result(
            intent="period_comparison",
            answer_body="No facility is currently selected to compare reporting periods.",
            schema_lang=schema_lang,
            detected_lang=detected_lang,
            provider_status=provider_status,
            missing_inputs=["facility_id"],
            next_actions=["Select a facility in Workspace"],
        )

    pairs: List[Tuple[ReportingPeriod, CalculationSnapshot]] = []
    if baseline_period_id and current_period_id:
        for pid in (baseline_period_id, current_period_id):
            per = db.scalar(
                select(ReportingPeriod).where(
                    ReportingPeriod.id == pid,
                    ReportingPeriod.org_id == org_id,
                    ReportingPeriod.facility_id == facility.id,
                )
            )
            if per is None:
                continue
            snap = db.scalar(
                select(CalculationSnapshot)
                .where(CalculationSnapshot.org_id == org_id, CalculationSnapshot.period_id == per.id)
                .order_by(CalculationSnapshot.computed_at.desc())
            )
            if snap is not None:
                pairs.append((per, snap))
    else:
        snaps = list(
            db.scalars(
                select(CalculationSnapshot)
                .where(CalculationSnapshot.org_id == org_id, CalculationSnapshot.facility_id == facility.id)
                .order_by(CalculationSnapshot.computed_at.desc())
            ).all()
        )
        latest_by_period: Dict[str, Tuple[ReportingPeriod, CalculationSnapshot]] = {}
        for s in snaps:
            if s.period_id in latest_by_period:
                continue
            per = db.get(ReportingPeriod, s.period_id)
            if per is not None and per.org_id == org_id:
                latest_by_period[per.id] = (per, s)
        pairs = sorted(latest_by_period.values(), key=lambda p: (p[0].start_date, p[0].label))[-2:]

    if len(pairs) < 2:
        if detected_lang == "hi":
            body = (
                f"{facility.name} में उत्सर्जन तीव्रता (intensity) बदलाव समझाने के लिए कम से कम 2 गणना की गई "
                "रिपोर्टिंग अवधियों के स्नैपशॉट आवश्यक हैं। अभी उपलब्ध स्नैपशॉट: "
                f"**{len(pairs)}**। पहले रिकॉर्ड जोड़कर दो अवधियों की गणना चलाएँ।"
            )
        elif detected_lang == "hinglish":
            body = (
                f"{facility.name} ke liye intensity kyun badhi ya ghata — yeh calculate karne ke liye kam se kam "
                f"**2 calculated reporting periods** chahiye (abhi sirf **{len(pairs)}** available hai). "
                "Koi estimate invent nahi kiya gaya."
            )
        else:
            body = (
                f"At least 2 calculated reporting period snapshots are required for {facility.name} to explain "
                f"intensity changes (currently available: **{len(pairs)}**). No trend figures have been invented."
            )
        return _result(
            intent="period_comparison",
            answer_body=body,
            schema_lang=schema_lang,
            detected_lang=detected_lang,
            provider_status=provider_status,
            missing_inputs=["two_calculated_reporting_periods"],
            next_actions=["Open Records Ledger", "Calculate two reporting periods"],
        )

    b_period, b_snap = pairs[0]
    c_period, c_snap = pairs[1]
    include_rev = role == MemberRole.OWNER.value
    comp = compare_two_periods(
        _period_to_compare_dict(b_period, b_snap, include_revenue=include_rev),
        _period_to_compare_dict(c_period, c_snap, include_revenue=include_rev),
        include_revenue=include_rev,
    )
    decomp = comp.get("decomposition") or {}
    flags = comp.get("flags") or {}
    missing: List[str] = []
    if not flags.get("output_comparable"):
        missing.append("compatible_production_output_quantity_and_unit")
    if not comp.get("is_comparable"):
        missing.append("comparable_boundary_scopes_or_duration")

    b_int = comp.get("baseline_intensity_kg")
    c_int = comp.get("current_intensity_kg")
    unit = comp.get("production_unit") or "unit"
    int_pct = comp.get("intensity_change_pct")
    out_pct = comp.get("output_change_pct")
    abs_chg = comp.get("abs_change_t")
    prod_eff = decomp.get("production_effect_t")
    eff_eff = decomp.get("efficiency_effect_t")
    fac_eff = decomp.get("factor_effect_t")
    resid = decomp.get("unexplained_residual_t")

    if detected_lang == "hi":
        body = (
            f"### {b_period.label} बनाम {c_period.label} — उत्सर्जन तीव्रता विश्लेषण\n\n"
            f"{comp.get('summary_hi')}\n\n"
            f"- **तीव्रता (kg CO2e/{unit})**: {_fmt_num(b_int, 4)} -> {_fmt_num(c_int, 4)} ({_fmt_num(int_pct, 2)}%)\n"
            f"- **कुल उत्सर्जन बदलाव**: {_fmt_num(abs_chg, 4)} tCO2e | **उत्पादन बदलाव**: {_fmt_num(out_pct, 2)}%\n"
            f"- **ब्रिज विवरण**: उत्पादन प्रभाव `{_fmt_num(prod_eff, 4)} t`, दक्षता प्रभाव `{_fmt_num(eff_eff, 4)} t`, "
            f"फैक्टर अपडेट `{_fmt_num(fac_eff, 4)} t`, रेज़िडुअल `{_fmt_num(resid, 4)} t` "
            f"(reconciles: {decomp.get('bridge_reconciles')})\n"
            f"- **चेतावनी**: {comp.get('uncertainty_note_hi')}"
        )
        actions = ["दो-अवधि तुलना खोलें", "डेटा गुणवत्ता जांचें"]
    elif detected_lang == "hinglish":
        reason_line = (
            "Total emissions kam hue, **lekin production zyada girne se intensity badh gayi** (efficiency drop!)."
            if flags.get("falling_total_worsening_efficiency")
            else (
                "Production badha, **phir bhi intensity improve hui** (genuine efficiency saving)."
                if flags.get("rising_production_improving_intensity")
                else "Niche exact bridge se production volume, operational efficiency, aur emission factor update alag dikhaye gaye hain."
            )
        )
        body = (
            f"### {b_period.label} vs {c_period.label} — Meri intensity kyun badli?\n\n"
            f"{reason_line}\n\n"
            f"- **Baseline → Current Intensity**: **{_fmt_num(b_int, 4)} → {_fmt_num(c_int, 4)} kg CO2e/{unit}** ({_fmt_num(int_pct, 2)}%)\n"
            f"- **Total emissions change**: **{_fmt_num(abs_chg, 4)} tCO2e** ({_fmt_num(comp.get('abs_change_pct'), 2)}%) | "
            f"**Production output change**: **{_fmt_num(out_pct, 2)}%**\n"
            f"- **Production-adjusted saving**: **{_fmt_num(comp.get('adjusted_saving_t'), 4)} tCO2e** (negative = efficiency deterioration)\n"
            f"- **Exact Bridge**: Production effect `{_fmt_num(prod_eff, 4)} t` + Efficiency effect `{_fmt_num(eff_eff, 4)} t` + "
            f"Factor update `{_fmt_num(fac_eff, 4)} t` + Residual `{_fmt_num(resid, 4)} t` "
            f"(reconciles: {decomp.get('bridge_reconciles')})\n"
            f"- **Caveats**: {comp.get('uncertainty_note_en')}"
        )
        actions = ["Open Two-Period Comparison", "Open Data & Evidence"]
    else:
        body = (
            f"### {b_period.label} vs {c_period.label} — Intensity & Efficiency Bridge\n\n"
            f"{comp.get('summary_en')}\n\n"
            f"- **Intensity (kg CO2e/{unit})**: {_fmt_num(b_int, 4)} -> {_fmt_num(c_int, 4)} ({_fmt_num(int_pct, 2)}%)\n"
            f"- **Total emissions change**: {_fmt_num(abs_chg, 4)} tCO2e | **Output change**: {_fmt_num(out_pct, 2)}%\n"
            f"- **Bridge**: production `{_fmt_num(prod_eff, 4)} t`, efficiency `{_fmt_num(eff_eff, 4)} t`, "
            f"factor update `{_fmt_num(fac_eff, 4)} t`, residual `{_fmt_num(resid, 4)} t` "
            f"(reconciles: {decomp.get('bridge_reconciles')})\n"
            f"- **Caveats**: {comp.get('uncertainty_note_en')}"
        )
        actions = ["Open Two-Period Comparison", "Open Data & Evidence"]

    return _result(
        intent="period_comparison",
        answer_body=body,
        schema_lang=schema_lang,
        detected_lang=detected_lang,
        provider_status=provider_status,
        source_references=[
            {"source_type": "calculation_snapshot", "source_id": b_snap.id, "label": f"Baseline: {b_period.label}"},
            {"source_type": "calculation_snapshot", "source_id": c_snap.id, "label": f"Current: {c_period.label}"},
        ],
        assumptions=[
            "Compares emissions and production for the two selected periods.",
            "Revenue intensity included only for OWNER role." if include_rev else "Private revenue metrics omitted for non-owner role.",
        ],
        reporting_period=f"{b_period.label} vs {c_period.label}",
        missing_inputs=missing,
        next_actions=actions,
        data=comp,
        untrusted_data_notice=(
            UNTRUSTED_DATA_NOTICE
            if any(p.boundary_note or p.product_mix_note for p in (b_period, c_period))
            else None
        ),
    )


def _handle_zero_or_budget_plan(
    db: ORMSession,
    org_id: str,
    role: str,
    facility: Optional[Facility],
    query: str,
    *,
    budget_inr_override: Optional[Decimal],
    tariff_override: Optional[Decimal],
    factor_override: Optional[Decimal],
    schema_lang: SchemaLanguage,
    detected_lang: DetectedLanguage,
    provider_status: str,
) -> Dict[str, Any]:
    low = (query or "").lower()
    is_zero_inv_query = any(
        k in low
        for k in (
            "bina investment",
            "zero investment",
            "zero-investment",
            "zero capex",
            "no investment",
            "no cost",
            "without investment",
            "bill kaise kam",
            "checklist",
            "बिना निवेश",
        )
    )
    checklists = evaluate_operational_checklists()
    refs: List[Dict[str, Any]] = [
        {"source_type": "operational_checklists", "source_id": "zero_investment_checklists", "label": f"{len(checklists)} Zero-Investment Operational Checklists"}
    ]

    # Operators receive public zero-investment checklists ONLY (never private budgets/options!).
    if role != MemberRole.OWNER.value:
        checklist_bullets = "\n".join(
            f"- **{c['title_hi' if detected_lang == 'hi' else 'title_en']}** (capex ₹0, savings pending site measurement)"
            for c in checklists[:5]
        )
        body = (
            f"### Zero-Investment Operational Checklists (Read-Only Operator View)\n\n"
            f"{checklist_bullets}\n\n"
            "Note: Private budgets, tariffs, and costed upgrade portfolios are visible to organisation OWNERs only. "
            "No savings percentages are invented without site-level meter readings."
        )
        return _result(
            intent="zero_or_budget_plan",
            answer_body=body,
            schema_lang=schema_lang,
            detected_lang=detected_lang,
            provider_status=provider_status,
            source_references=refs,
            assumptions=["Zero capex covers inspection/SOP checks only; never infers machine load from monthly bills."],
            missing_inputs=["site_level_meter_readings_for_savings_quantification"],
            next_actions=["Open Zero-Investment Checklists"],
            data={"planning_mode": "zero_investment", "checklists": checklists},
        )

    org = db.get(Organisation, org_id)
    parsed_budget = budget_inr_override if budget_inr_override is not None else _extract_budget_from_query(query)
    if parsed_budget is None and is_zero_inv_query:
        parsed_budget = Decimal("0")
    if parsed_budget is None and org is not None and org.available_budget_inr is not None:
        parsed_budget = Decimal(str(org.available_budget_inr))

    tariff = tariff_override
    if tariff is None and org is not None and org.electricity_tariff_inr is not None and org.electricity_tariff_inr > 0:
        tariff = Decimal(str(org.electricity_tariff_inr))

    factor_val = factor_override
    factor_ref_label: Optional[str] = None
    if factor_val is None:
        found = _find_latest_approved_grid_factor(db, org_id)
        if found is not None:
            factor_val, factor_ref_label = found

    latest_period = (
        db.scalar(
            select(ReportingPeriod)
            .where(ReportingPeriod.org_id == org_id, ReportingPeriod.facility_id == facility.id)
            .order_by(ReportingPeriod.end_date.desc())
        )
        if facility is not None
        else None
    )
    baseline_kwh = _derive_annual_baseline_kwh(db, org_id, latest_period)

    opt_dicts = _load_option_dicts_for_optimizer(
        db,
        org_id,
        facility.id if facility is not None else None,
        electricity_tariff_inr=tariff,
        electricity_factor_kg_per_kwh=factor_val,
    )

    missing_inputs: List[str] = []
    if parsed_budget is None:
        missing_inputs.append("budget_inr")
    if tariff is None:
        missing_inputs.append("electricity_tariff_inr_per_kwh")
    if factor_val is None:
        missing_inputs.append("electricity_factor_kg_per_kwh")
    if not opt_dicts:
        missing_inputs.append("upgrade_options")

    plan_mode = "zero_investment" if (parsed_budget is not None and parsed_budget == 0) else "fixed_budget"
    opt_result = optimize_portfolio(
        opt_dicts,
        budget_inr=str(parsed_budget) if parsed_budget is not None else None,
        planning_mode=plan_mode,
        default_tariff_inr=str(tariff) if tariff is not None else None,
        electricity_factor_kg_per_kwh=str(factor_val) if factor_val is not None else None,
        baseline_annual_kwh=str(baseline_kwh) if baseline_kwh is not None else None,
        objective="max_net_savings",
        include_checklists=True,
        is_demo=bool(org.is_demo_sandbox) if org else False,
    )
    port = opt_result.get("portfolio") or {}
    chosen = opt_result.get("chosen_actions") or []
    refs.append({"source_type": "optimizer_portfolio", "source_id": facility.id if facility else org_id, "label": f"Exact Optimizer ({plan_mode}, solver={opt_result.get('solver_status')})"})
    if factor_ref_label:
        refs.append({"source_type": "emission_factor", "source_id": factor_ref_label, "label": factor_ref_label})

    checklist_lines = [
        f"- **{c['title_hi' if detected_lang == 'hi' else 'title_en']}** (₹0 capex; savings pending site measurement)"
        for c in checklists[:5]
    ]
    chosen_lines = [
        f"- **{a['name']}**: upfront {_fmt_inr(a.get('upfront_cost_inr'))}, net savings {_fmt_inr(a.get('annual_net_savings_inr'))}/yr"
        for a in chosen
    ]

    if detected_lang == "hi":
        body = (
            f"### {'शून्य-निवेश (₹0 Capex) कार्य योजना' if plan_mode == 'zero_investment' else 'बजट-आधारित अपग्रेड योजना'}\n\n"
            + (
                f"**चयनित ₹0/बजट विकल्प ({opt_result.get('solver_status')})**:\n" + "\n".join(chosen_lines)
                if chosen_lines
                else opt_result.get("summary_hi", "कोई पात्र लागत-आधारित विकल्प वर्तमान में चयनित नहीं है।")
            )
            + f"\n\n**शून्य-निवेश परिचालन चेकलिस्ट ({len(checklists)} उपलब्ध, कोई अनुमानित % नहीं)**:\n"
            + "\n".join(checklist_lines)
        )
        actions = ["अपग्रेड और बजट खोलें", "शून्य-निवेश चेकलिस्ट देखें"]
    elif detected_lang == "hinglish":
        body = (
            f"### {'Bina Investment (₹0 Capex) Plan — Bill Kaise Kam Karein' if plan_mode == 'zero_investment' else 'Fixed-Budget Upgrade Plan'}\n\n"
            + (
                f"**Selected Portfolio ({opt_result.get('solver_status')}, verifier_passed={opt_result.get('verifier_passed')})**:\n"
                + "\n".join(chosen_lines)
                + f"\n- Total upfront: **{_fmt_inr(port.get('total_upfront_cost_inr'))}**, Annual net savings: **{_fmt_inr(port.get('total_annual_net_savings_inr'))}/yr**, Avoided CO2e: **{_fmt_num(port.get('total_annual_avoided_tco2e'), 2)} tCO2e/yr**"
                if chosen_lines
                else f"Abhi ₹{parsed_budget if parsed_budget is not None else 'N/A'} budget ke andar koi costed upgrade option select nahi hua ({opt_result.get('status_reason') or 'missing inputs/options'})."
            )
            + f"\n\n**Zero-Investment Operational Checklists ({len(checklists)} items — koi fake % saving nahi!)**:\n"
            + "\n".join(checklist_lines)
            + "\n\nNote: Monthly bill se machine load guess nahi kiya jata; pehle clamp-meter / pressure-drop / ToD meter reading lo."
        )
        actions = ["Open Upgrades & Budget", "Open Zero-Investment Checklists"]
    else:
        body = (
            f"### {'Zero-Investment Plan (₹0 Capex)' if plan_mode == 'zero_investment' else 'Fixed-Budget Upgrade Plan'}\n\n"
            + (
                f"**Selected Portfolio ({opt_result.get('solver_status')}, verifier_passed={opt_result.get('verifier_passed')})**:\n"
                + "\n".join(chosen_lines)
                + f"\n- Total upfront: **{_fmt_inr(port.get('total_upfront_cost_inr'))}**, Net savings: **{_fmt_inr(port.get('total_annual_net_savings_inr'))}/yr**, Avoided CO2e: **{_fmt_num(port.get('total_annual_avoided_tco2e'), 2)} tCO2e/yr**"
                if chosen_lines
                else f"{opt_result.get('summary_en')}"
            )
            + f"\n\n**Zero-Investment Operational Checklists ({len(checklists)} total, savings strictly pending measurement)**:\n"
            + "\n".join(checklist_lines)
        )
        actions = ["Open Upgrades & Budget", "Open Zero-Investment Checklists"]

    return _result(
        intent="zero_or_budget_plan",
        answer_body=body,
        schema_lang=schema_lang,
        detected_lang=detected_lang,
        provider_status=provider_status,
        source_references=refs,
        assumptions=[
            "Computed by optimizer_service.optimize_portfolio + evaluate_operational_checklists.",
            "Missing upfront_cost_inr (None) is never coerced to ₹0.",
            "Never infers machine load from a monthly bill or invents savings percentages.",
        ],
        reporting_period=latest_period.label if latest_period else None,
        missing_inputs=missing_inputs,
        next_actions=actions,
        data={
            "planning_mode": plan_mode,
            "solver_status": opt_result.get("solver_status"),
            "verifier_passed": opt_result.get("verifier_passed"),
            "portfolio": port,
            "chosen_actions": chosen,
            "checklist_count": len(checklists),
            "checklists": checklists[:5],
        },
    )


def _handle_target_feasibility_supplier(
    db: ORMSession,
    org_id: str,
    role: str,
    facility: Optional[Facility],
    query: str,
    *,
    target_id: Optional[str],
    budget_inr_override: Optional[Decimal],
    tariff_override: Optional[Decimal],
    factor_override: Optional[Decimal],
    schema_lang: SchemaLanguage,
    detected_lang: DetectedLanguage,
    provider_status: str,
) -> Dict[str, Any]:
    stmt = select(BuyerTarget).where(BuyerTarget.supplier_org_id == org_id)
    if target_id:
        stmt = stmt.where(BuyerTarget.id == target_id)
    elif facility is not None:
        stmt = stmt.where(BuyerTarget.facility_id == facility.id)
    targets = list(db.scalars(stmt.order_by(BuyerTarget.updated_at.desc())).all())

    requested_pct = _extract_pct(query)
    selected_target: Optional[BuyerTarget] = None
    if targets:
        if target_id:
            selected_target = targets[0]
        elif requested_pct is not None:
            for t in targets:
                if Decimal(str(t.reduction_pct)) == requested_pct:
                    selected_target = t
                    break
        if selected_target is None:
            selected_target = targets[0]

    # Operators get strictly read-only non-private target view (no private plan/budget evaluation!).
    if role != MemberRole.OWNER.value:
        if selected_target is None:
            return _result(
                intent="target_feasibility",
                answer_body="No buyer targets are currently recorded for your authorised facility scope.",
                schema_lang=schema_lang,
                detected_lang=detected_lang,
                provider_status=provider_status,
                missing_inputs=["buyer_target"],
                next_actions=["Open Targets"],
            )
        labels = load_target_context_labels(db, selected_target)
        safe_t = serialize_target_for_supplier(
            selected_target,
            buyer_label=labels["buyer_label"],
            facility_name=labels["facility_name"],
            baseline_period_label=labels["baseline_period_label"],
            include_private=False,
        )
        body = (
            f"### {sanitize_untrusted_text(str(safe_t.get('title')), max_len=120)} (Read-Only Operator View)\n\n"
            f"- Status: **{safe_t.get('status')}**, Target: **{safe_t.get('reduction_pct')}%** ({safe_t.get('metric')}), "
            f"Period: **{safe_t.get('target_period_label')}**\n"
            "Note: Private budget/investment feasibility runs are restricted to organisation OWNERs."
        )
        return _result(
            intent="target_feasibility",
            answer_body=body,
            schema_lang=schema_lang,
            detected_lang=detected_lang,
            provider_status=provider_status,
            source_references=[{"source_type": "buyer_target", "source_id": selected_target.id, "label": str(selected_target.title)}],
            assumptions=["Operator read-only view omits private budgets, options, and internal plans."],
            reporting_period=selected_target.target_period_label,
            next_actions=["Open Targets"],
            data=safe_t,
        )

    # OWNER: Evaluate saved BuyerTarget read-only (`persist_private=False`) OR ad-hoc percentage check!
    eval_res: Optional[Dict[str, Any]] = None
    refs: List[Dict[str, Any]] = []
    source_mode = "saved_target"
    reporting_period: Optional[str] = None
    missing_inputs: List[str] = []

    if selected_target is not None:
        reporting_period = selected_target.target_period_label
        refs.append({"source_type": "buyer_target", "source_id": selected_target.id, "label": str(selected_target.title)})
        eff_factor = factor_override
        if eff_factor is None:
            found_f = _find_latest_approved_grid_factor(db, org_id)
            if found_f is not None:
                eff_factor = found_f[0]
        eval_res = evaluate_target_for_supplier(
            db,
            selected_target,
            budget_inr=str(budget_inr_override) if budget_inr_override is not None else None,
            electricity_tariff_inr_per_kwh=str(tariff_override) if tariff_override is not None else None,
            electricity_factor_kg_per_kwh=str(eff_factor) if eff_factor is not None else None,
            persist_private=False,
        )
    elif facility is not None and requested_pct is not None:
        source_mode = "ad_hoc_read_only"
        latest_snap = db.scalar(
            select(CalculationSnapshot)
            .where(CalculationSnapshot.org_id == org_id, CalculationSnapshot.facility_id == facility.id)
            .order_by(CalculationSnapshot.computed_at.desc())
        )
        if latest_snap is None:
            missing_inputs.append("baseline_calculation_snapshot")
        else:
            b_period = db.get(ReportingPeriod, latest_snap.period_id)
            org = db.get(Organisation, org_id)
            reporting_period = b_period.label if b_period else None
            tariff = tariff_override or (
                Decimal(str(org.electricity_tariff_inr))
                if (org and org.electricity_tariff_inr and org.electricity_tariff_inr > 0)
                else None
            )
            budget = budget_inr_override
            if budget is None and org and org.available_budget_inr is not None:
                budget = Decimal(str(org.available_budget_inr))
            eff_factor = factor_override
            if eff_factor is None:
                found_f = _find_latest_approved_grid_factor(db, org_id)
                if found_f is not None:
                    eff_factor = found_f[0]
            opt_dicts = _load_option_dicts_for_optimizer(
                db, org_id, facility.id, electricity_tariff_inr=tariff, electricity_factor_kg_per_kwh=eff_factor
            )
            baseline_spec = {
                "period_label": b_period.label if b_period else "Latest",
                "facility_id": facility.id,
                "start_date": b_period.start_date.isoformat() if b_period else None,
                "end_date": b_period.end_date.isoformat() if b_period else None,
                "scope1_tco2e": str(latest_snap.scope1_tco2e),
                "scope2_tco2e": str(latest_snap.scope2_tco2e),
                "scope3_tco2e": str(latest_snap.scope3_tco2e),
                "total_tco2e": str(latest_snap.total_tco2e),
                "production_qty": str(b_period.production_quantity) if (b_period and b_period.production_quantity is not None) else None,
                "production_unit": b_period.production_unit if b_period else None,
                "is_partial": bool(latest_snap.is_partial),
            }
            target_spec = {
                "scopes_json": ["1", "2"],
                "metric": "absolute_tco2e",
                "reduction_pct": str(requested_pct),
            }
            derived_kwh = _derive_annual_baseline_kwh(db, org_id, b_period) if b_period else None
            eval_res = evaluate_target_feasibility_core(
                target_spec,
                baseline_spec,
                opt_dicts,
                budget_inr=str(budget) if budget is not None else None,
                default_tariff_inr=str(tariff) if tariff is not None else None,
                electricity_factor_kg_per_kwh=str(eff_factor) if eff_factor is not None else None,
                baseline_annual_kwh=str(derived_kwh) if derived_kwh is not None else None,
            )
            refs.append({"source_type": "calculation_snapshot", "source_id": latest_snap.id, "label": f"Ad-hoc baseline: {reporting_period or latest_snap.id}"})
    else:
        missing_inputs.append("buyer_target_or_reduction_percentage")

    if eval_res is None:
        body = (
            "अभी कोई सहेजा गया खरीदार लक्ष्य या बेसलाइन स्नैपशॉट उपलब्ध नहीं है। लक्ष्य प्रतिशत, बेसलाइन अवधि और अपग्रेड विकल्प जोड़ें।"
            if detected_lang == "hi"
            else (
                "Abhi koi saved buyer target ya baseline snapshot available nahi hai. Feasibility check karne ke liye target %, "
                "baseline snapshot, budget, aur upgrade options add karein. Koi number guess nahi kiya gaya."
                if detected_lang == "hinglish"
                else "No saved buyer target or baseline calculation snapshot is available yet. Add a target (or specify a percentage with a calculated baseline and upgrade options) to run exact feasibility."
            )
        )
        return _result(
            intent="target_feasibility",
            answer_body=body,
            schema_lang=schema_lang,
            detected_lang=detected_lang,
            provider_status=provider_status,
            source_references=refs,
            missing_inputs=missing_inputs,
            next_actions=["Open Targets", "Open Upgrades & Budget"],
        )

    feas = eval_res.get("feasibility_status")
    req_t = eval_res.get("required_reduction_tco2e")
    best_t = eval_res.get("best_achievable_under_budget_tco2e")
    gap_t = eval_res.get("remaining_gap_tco2e")
    min_inv = eval_res.get("min_investment_inr")
    add_fund = eval_res.get("additional_funding_needed_inr")
    limit_t = eval_res.get("target_limit_tco2e")
    base_t = eval_res.get("baseline_tco2e")
    if eval_res.get("infeasible_reasons"):
        missing_inputs.extend(str(r) for r in eval_res.get("infeasible_reasons") if "missing" in str(r).lower())

    ad_hoc_note = (
        " (Ad-hoc read-only check on latest baseline, not a saved buyer target)"
        if source_mode == "ad_hoc_read_only"
        else ""
    )
    if detected_lang == "hi":
        body = (
            f"### लक्ष्य व्यवहार्यता जांच{ad_hoc_note}\n\n"
            f"{eval_res.get('summary_hi')}\n\n"
            f"- स्थिति: **{feas}** | आधार: **{_fmt_num(base_t, 2)} tCO2e** | आवश्यक कटौती: **{_fmt_num(req_t, 2)} tCO2e** (सीमा: **{_fmt_num(limit_t, 2)} tCO2e**)\n"
            f"- वर्तमान बजट में सर्वोत्तम कटौती: **{_fmt_num(best_t, 2)} tCO2e** | शेष अंतर (Gap): **{_fmt_num(gap_t, 2)} tCO2e**\n"
            f"- न्यूनतम आवश्यक निवेश: **{_fmt_inr(min_inv)}** | अतिरिक्त फंडिंग आवश्यक: **{_fmt_inr(add_fund)}**"
        )
        actions = ["लक्ष्य स्क्रीन खोलें", "अपग्रेड और बजट खोलें"]
    elif detected_lang == "hinglish":
        verdict = (
            "**Haan, projected plan ke under possible hai!**"
            if eval_res.get("is_feasible")
            else f"**Nahi, current constraints mein feasible nahi hai (status: {feas}).**"
        )
        body = (
            f"### Buyer ka {_fmt_num(eval_res.get('reduction_pct'), 1)}% Target Possible Hai?{ad_hoc_note}\n\n"
            f"{verdict}\n\n"
            f"- Baseline: **{_fmt_num(base_t, 2)} tCO2e** | Required reduction: **{_fmt_num(req_t, 2)} tCO2e** (target limit **{_fmt_num(limit_t, 2)} tCO2e**)\n"
            f"- Best achievable under budget: **{_fmt_num(best_t, 2)} tCO2e** | **Remaining gap: {_fmt_num(gap_t, 2)} tCO2e**\n"
            f"- Min investment needed: **{_fmt_inr(min_inv)}** | Additional funding needed: **{_fmt_inr(add_fund)}**\n"
            f"- Binding constraints: {', '.join(eval_res.get('binding_constraints') or ['none'])}\n"
            f"- Note: Yeh **projected** feasibility hai — target sirf measured evidence ke baad `achieved` mark ho sakta hai."
        )
        actions = ["Open Targets & Counterproposals", "Open Financing & Schemes"]
    else:
        body = (
            f"### Buyer Target Feasibility{ad_hoc_note}\n\n"
            f"{eval_res.get('summary_en')}\n\n"
            f"- Status: **{feas}** | Baseline: **{_fmt_num(base_t, 2)} tCO2e** | Required reduction: **{_fmt_num(req_t, 2)} tCO2e** (limit **{_fmt_num(limit_t, 2)} tCO2e**)\n"
            f"- Best achievable under budget: **{_fmt_num(best_t, 2)} tCO2e** | Remaining gap: **{_fmt_num(gap_t, 2)} tCO2e**\n"
            f"- Min investment needed: **{_fmt_inr(min_inv)}** | Additional funding needed: **{_fmt_inr(add_fund)}**\n"
            f"- Binding constraints: {', '.join(eval_res.get('binding_constraints') or ['none'])}"
        )
        actions = ["Open Targets & Counterproposals", "Open Financing & Schemes"]

    return _result(
        intent="target_feasibility",
        answer_body=body,
        schema_lang=schema_lang,
        detected_lang=detected_lang,
        provider_status=provider_status,
        source_references=refs,
        assumptions=[
            "Computed read-only (persist_private=False) via target_service -> optimizer_service.optimize_portfolio.",
            "Projected plans can never mark a target achieved without measured evidence.",
        ],
        reporting_period=reporting_period,
        missing_inputs=missing_inputs,
        next_actions=actions,
        data=eval_res,
    )


def _handle_scheme_matching(
    db: ORMSession,
    org_id: str,
    query: str,
    scheme_inputs: Optional[Dict[str, Any]],
    schema_lang: SchemaLanguage,
    detected_lang: DetectedLanguage,
    provider_status: str,
) -> Dict[str, Any]:
    org = db.get(Organisation, org_id)
    inp = dict(scheme_inputs or {})
    if "state" not in inp and org and org.state and org.state.strip().lower() != "india":
        inp["state"] = org.state
    if "sector" not in inp and org and org.industry:
        inp["sector"] = org.industry

    res = match_schemes(
        msme_size=inp.get("msme_size"),
        sector=inp.get("sector"),
        state=inp.get("state"),
        cluster=inp.get("cluster"),
        technology_category=inp.get("technology_category"),
        project_cost_inr=inp.get("project_cost_inr"),
        zed_certified=inp.get("zed_certified"),
        existing_loan_flag=inp.get("existing_loan_flag"),
    )
    matches = res.get("results") or res.get("matches") or []
    potential = [m for m in matches if m.get("status") == "potential_match"]
    need_info = [m for m in matches if m.get("status") == "more_information_needed"]
    ver_req = [m for m in matches if m.get("status") == "verification_required"]
    expired = [m for m in matches if m.get("status") == "expired_inactive"]

    missing: List[str] = []
    for k in ("msme_size", "sector", "state", "project_cost_inr"):
        if not inp.get(k):
            missing.append(k)

    def _fmt_scheme(m: Dict[str, Any]) -> str:
        name = m.get("name") or m.get("code")
        return f"- **{name}** (`{m.get('code')}`): status=`{m.get('status')}`, confirmed_inr=`{m.get('confirmed_assistance_inr')}`"

    lines = [
        f"### Indian MSME Green Financing Scheme Match (Registry `{SCHEMES_REGISTRY_VERSION}`, checked `{SCHEMES_LAST_CHECKED_DATE}`)",
        "",
        f"- Potential matches: **{len(potential)}** | More info needed: **{len(need_info)}** | Verification required: **{len(ver_req)}** | Expired/inactive: **{len(expired)}**",
    ]
    for m in (potential + need_info + ver_req)[:6]:
        lines.append(_fmt_scheme(m))
    lines.append("")
    lines.append(SCHEME_MATCH_DISCLAIMER_HI if detected_lang == "hi" else SCHEME_MATCH_DISCLAIMER)
    lines.append("Note: Unverified/expired schemes never show confirmed rupee assistance amounts.")

    return _result(
        intent="scheme_matching",
        answer_body="\n".join(lines),
        schema_lang=schema_lang,
        detected_lang=detected_lang,
        provider_status=provider_status,
        source_references=[
            {
                "source_type": "scheme_registry",
                "source_id": SCHEMES_REGISTRY_VERSION,
                "label": f"Local Scheme Registry v{SCHEMES_REGISTRY_VERSION} (checked {SCHEMES_LAST_CHECKED_DATE})",
            }
        ],
        assumptions=[
            SCHEME_MATCH_DISCLAIMER,
            "No live government API calls performed; matched strictly against local versioned registry.",
        ],
        missing_inputs=missing,
        next_actions=["Open Financing & Schemes", "Verify directly with implementing agency"],
        data={
            "registry_version": SCHEMES_REGISTRY_VERSION,
            "last_checked_date": SCHEMES_LAST_CHECKED_DATE,
            "counts": {
                "potential_match": len(potential),
                "more_information_needed": len(need_info),
                "verification_required": len(ver_req),
                "expired_inactive": len(expired),
            },
            "matches": matches,
        },
    )


def _handle_financing_simulation(
    query: str,
    financing_inputs: Optional[Dict[str, Any]],
    schema_lang: SchemaLanguage,
    detected_lang: DetectedLanguage,
    provider_status: str,
) -> Dict[str, Any]:
    params = _extract_financing_params_from_query(query)
    if financing_inputs:
        params.update({k: v for k, v in financing_inputs.items() if v is not None})

    missing: List[str] = []
    if params.get("capex_inr") is None:
        missing.append("capex_inr")
    if params.get("tenure_months") is None:
        missing.append("tenure_months")

    if missing:
        body = (
            f"ऋण/EMI गणना के लिए आवश्यक इनपुट अधूरे हैं: **{', '.join(missing)}**। कोई ब्याज दर या शुल्क अनुमानित नहीं किया गया।"
            if detected_lang == "hi"
            else f"Financing/EMI simulation requires: **{', '.join(missing)}**. Provide capex/loan amount, tenure (months), and annual interest rate (%) — no rates or fees are guessed."
        )
        return _result(
            intent="financing_simulation",
            answer_body=body,
            schema_lang=schema_lang,
            detected_lang=detected_lang,
            provider_status=provider_status,
            assumptions=["Monthly repayment calculated from the entered loan amount, interest rate and term."],
            missing_inputs=missing,
            next_actions=["Open Financing & Schemes Simulator"],
        )

    try:
        sim = simulate_financing(
            capex_inr=params["capex_inr"],
            tenure_months=params["tenure_months"],
            annual_interest_rate_pct=params.get("annual_interest_rate_pct", 0),
            grant_inr=params.get("grant_inr", 0),
            capital_subsidy_inr=params.get("capital_subsidy_inr", 0),
            interest_subvention_pct=params.get("interest_subvention_pct", 0),
            interest_subvention_years=params.get("interest_subvention_years"),
            upfront_fees_inr=params.get("upfront_fees_inr", 0),
            borrower_contribution_inr=params.get("borrower_contribution_inr"),
            loan_principal_inr=params.get("loan_principal_inr"),
            annual_energy_savings_inr=params.get("annual_energy_savings_inr"),
            annual_extra_cost_inr=params.get("annual_extra_cost_inr", 0),
            disbursement_timing=params.get("disbursement_timing", "upfront"),
            lifetime_years=params.get("lifetime_years", 10),
            scheme_code=params.get("scheme_code"),
        )
    except FinancingValidationError as exc:
        return _result(
            intent="financing_simulation",
            answer_body=f"Invalid financing inputs: {exc}",
            schema_lang=schema_lang,
            detected_lang=detected_lang,
            provider_status=provider_status,
            missing_inputs=["valid_financing_inputs"],
            next_actions=["Correct inputs in Financing & Schemes Simulator"],
        )

    body = (
        f"### Base vs Financed Loan Simulation\n\n"
        f"- Equipment capex: **{_fmt_inr(sim.get('capex_inr'))}** | Loan principal: **{_fmt_inr(sim.get('loan_principal_inr'))}** | Tenure: **{sim.get('tenure_months')} months**\n"
        f"- Monthly EMI: **{_fmt_inr(sim.get('emi_inr'))}** | Total repaid: **{_fmt_inr(sim.get('total_repaid_inr'))}**\n"
        f"- Total interest: **{_fmt_inr(sim.get('total_interest_inr'))}** | Total borrowing cost (incl. fees): **{_fmt_inr(sim.get('total_borrowing_cost_inr'))}**\n"
        f"- Project annual cash flow (unlevered): **{_fmt_inr(sim.get('net_annual_cash_flow_project_inr'))}** | Borrower Year-1 cash flow (levered): **{_fmt_inr(sim.get('net_annual_cash_flow_borrower_year1_inr'))}**\n"
        f"- {sim.get('disbursement_note_hi' if detected_lang == 'hi' else 'disbursement_note_en')}"
    )
    return _result(
        intent="financing_simulation",
        answer_body=body,
        schema_lang=schema_lang,
        detected_lang=detected_lang,
        provider_status=provider_status,
        source_references=[{"source_type": "financing_simulator", "source_id": str(params.get("scheme_code") or "custom"), "label": "Financing estimate"}],
        assumptions=list(sim.get("assumptions") or []),
        missing_inputs=list(sim.get("unknown_inputs") or []),
        next_actions=["Open Financing & Schemes Simulator"],
        data=sim,
    )


def _handle_implementation_tracking(
    db: ORMSession,
    org_id: str,
    role: str,
    facility: Optional[Facility],
    implementation_id: Optional[str],
    schema_lang: SchemaLanguage,
    detected_lang: DetectedLanguage,
    provider_status: str,
) -> Dict[str, Any]:
    if role != MemberRole.OWNER.value:
        return _result(
            intent="rbac_denied_operator_private",
            answer_body="Implementation capex and actual financial savings tracking are restricted to organisation OWNERs.",
            schema_lang=schema_lang,
            detected_lang=detected_lang,
            provider_status=provider_status,
            next_actions=["Open Data & Evidence"],
        )

    if implementation_id:
        try:
            items = [get_implementation_impact_for_db(db, org_id, implementation_id)]
        except ImplementationError:
            items = []
    else:
        summary = get_implementation_summary_for_cfo(
            db, org_id, facility_id=facility.id if facility is not None else None
        )
        items = list(summary.get("items") or [])

    if not items:
        return _result(
            intent="implementation_tracking",
            answer_body=(
                "अभी कोई कार्यान्वयन (implementation) रिकॉर्ड उपलब्ध नहीं है।"
                if detected_lang == "hi"
                else "No implementation items are currently recorded for this facility scope."
            ),
            schema_lang=schema_lang,
            detected_lang=detected_lang,
            provider_status=provider_status,
            missing_inputs=["implementation_item_and_measured_readings"],
            next_actions=["Open Implementation Tracking"],
            data={"count": 0, "items": []},
        )

    lines = ["### Implementation Tracking — Actual vs Forecast Savings", ""]
    refs: List[Dict[str, Any]] = []
    for imp in items[:5]:
        fvo = imp.get("forecast_vs_observed") or {}
        tvp = imp.get("tariff_vs_physical_separation") or {}
        alerts = imp.get("underperformance_alerts") or []
        lines.append(
            f"- **{sanitize_untrusted_text(str(imp.get('title') or imp.get('id')), max_len=100)}** "
            f"(status: `{imp.get('status')}`, sufficiency: `{imp.get('data_sufficiency')}`, frozen: `{imp.get('is_forecast_frozen')}`)"
        )
        lines.append(
            f"  - kWh saved (observed vs forecast annual): `{fvo.get('observed_total_kwh_saved')}` vs `{fvo.get('forecast_annual_kwh_saved')}` | "
            f"Net savings: `{_fmt_inr(fvo.get('observed_total_net_savings_inr'))}` | "
            f"Tariff price effect: `{_fmt_inr(tvp.get('tariff_price_effect_inr'))}` | Alerts: **{len(alerts)}**"
        )
        refs.append({"source_type": "implementation_item", "source_id": str(imp.get("id") or imp.get("implementation_id") or ""), "label": str(imp.get("title") or "Implementation")})

    return _result(
        intent="implementation_tracking",
        answer_body="\n".join(lines),
        schema_lang=schema_lang,
        detected_lang=detected_lang,
        provider_status=provider_status,
        source_references=refs,
        assumptions=[
            "Computed directly by implementation_service using frozen forecasts and overlap_group deduplication.",
            "Tariff price effects are strictly separated from physical kWh reductions.",
        ],
        next_actions=["Open Implementation Tracking"],
        data={"count": len(items), "items": items},
    )


def _handle_report_passport_supplier(
    db: ORMSession,
    org_id: str,
    facility: Optional[Facility],
    report_id: Optional[str],
    audit_result: Optional[AuditResult],
    schema_lang: SchemaLanguage,
    detected_lang: DetectedLanguage,
    provider_status: str,
) -> Dict[str, Any]:
    stmt = select(Report).where(Report.org_id == org_id)
    if report_id:
        stmt = stmt.where(Report.id == report_id)
    elif facility is not None:
        stmt = stmt.where(Report.facility_id == facility.id)
    reports = list(db.scalars(stmt.order_by(Report.created_at.desc()).limit(5)).all())

    refs: List[Dict[str, Any]] = []
    lines: List[str] = []
    reporting_period: Optional[str] = None

    if detected_lang == "hi":
        lines.append("### रिपोर्टिंग और Carbon Passport संदर्भ (SEBI BRSR Principle 6 / ISO 14064)")
    else:
        lines.append("### Reporting & Carbon Passport Context (SEBI BRSR Principle 6 / ISO 14064)")

    if audit_result is not None:
        reporting_period = audit_result.reporting_period
        lines.append(f"- Current audit intensity: **{audit_result.emission_intensity_kg_per_unit:.3f} kg CO2e/unit** ({audit_result.facility_name})")
        refs.append({"source_type": "audit_result", "source_id": audit_result.facility_name, "label": f"{audit_result.facility_name} ({audit_result.reporting_period})"})

    rep_summaries: List[Dict[str, Any]] = []
    for rep in reports:
        per = db.get(ReportingPeriod, rep.period_id)
        per_label = per.label if per else rep.period_id
        reporting_period = reporting_period or per_label
        passports = list(
            db.scalars(
                select(CarbonPassport)
                .where(CarbonPassport.report_id == rep.id)
                .order_by(CarbonPassport.created_at.desc())
            ).all()
        )
        latest_p = passports[0] if passports else None
        latest_rev = (
            db.scalar(
                select(ReportRevision).where(
                    ReportRevision.report_id == rep.id,
                    ReportRevision.revision == latest_p.report_revision,
                )
            )
            if latest_p is not None
            else None
        )
        p_state = effective_passport_status(latest_p, rep, latest_rev) if latest_p is not None else "none"
        lines.append(
            f"- **{sanitize_untrusted_text(rep.title, max_len=100)}** ({per_label}, rev {rep.current_revision}): status=`{rep.status}`, passport=`{p_state}`"
        )
        refs.append({"source_type": "report", "source_id": rep.id, "label": f"{rep.title} (rev {rep.current_revision})"})
        rep_summaries.append(
            {
                "report_id": rep.id,
                "title": rep.title,
                "period_label": per_label,
                "status": rep.status,
                "current_revision": rep.current_revision,
                "passport_status": p_state,
                "passport_count": len(passports),
            }
        )

    lines.append("")
    lines.append(f"- Estimate caveat: {BUYER_REPORT_DISCLAIMER}")
    lines.append(f"- Passport notice: {PASSPORT_DISCLAIMER}")
    lines.append(f"- Revocation notice: {REVOCATION_NOTICE}")
    if detected_lang == "hi":
        lines.append("महत्वपूर्ण: CarbonKhata सारांश सप्लायर-रिपोर्टेड / उदाहरणात्मक अनुमान हो सकते हैं और स्वतंत्र ऑडिट या नियामकीय अनुपालन का प्रमाण नहीं हैं।")

    return _result(
        intent="report_passport",
        answer_body="\n".join(lines),
        schema_lang=schema_lang,
        detected_lang=detected_lang,
        provider_status=provider_status,
        source_references=refs,
        assumptions=[BUYER_REPORT_DISCLAIMER, PASSPORT_DISCLAIMER, "Raw QR reference codes are never logged or echoed in chat."],
        reporting_period=reporting_period,
        next_actions=["रिपोर्ट और शेयरिंग खोलें"] if detected_lang == "hi" else ["Open Reports & Sharing"],
        data={"reports": rep_summaries},
    )


def _handle_legacy_audit_intent(
    *,
    intent: str,
    query: str,
    audit_input: Optional[AuditInput],
    audit_result: Optional[AuditResult],
    workspace_context: Optional[Dict[str, Any]],
    schema_lang: SchemaLanguage,
    detected_lang: DetectedLanguage,
    provider_status: str,
) -> Dict[str, Any]:
    """Preserve existing critique / hotspots / scope / GHG-reuse / summary replies."""
    res = audit_result
    inp = audit_input
    fac_label = (
        (workspace_context or {}).get("facility_name")
        if isinstance(workspace_context, dict) and (workspace_context or {}).get("facility_name")
        else (res.facility_name if res else ("आपकी सुविधा" if detected_lang == "hi" else "your facility"))
    )
    refs: List[Dict[str, Any]] = []
    if res is not None:
        refs.append({"source_type": "audit_result", "source_id": res.facility_name, "label": f"{res.facility_name} ({res.reporting_period})"})
    reporting_period = res.reporting_period if res else ((workspace_context or {}).get("period_label") if isinstance(workspace_context, dict) else None)

    if intent == "critique":
        if not res or not res.hotspots:
            body = f"No hotspot audit data is loaded for {fac_label} yet. Import activity records or run an audit first."
            actions = ["Open Records Ledger", "Open Hotspots"]
        else:
            top = res.hotspots[0]
            body = (
                f"### Operational Efficiency Critique for {fac_label}\n\n"
                f"1. **Largest Source: {top.stage_name} ({top.percentage_of_total}% of total)**\n"
                f"   - Emissions: **{top.total_co2e_kg / 1000:.2f} tCO2e** ({top.category}, indicator: {top.leak_point_type.replace('_', ' ')}).\n"
                f"2. **Grid Electricity (Scope 2)**: **{res.scope2_percentage}%** ({res.scope2_total_kg / 1000:.2f} tCO2e).\n"
                f"3. **Circularity Index**: **{res.circularity_index}/100**."
            )
            actions = ["Inspect Hotspots", "Open Upgrades & Budget"]
        return _result(intent=intent, answer_body=body, schema_lang=schema_lang, detected_lang=detected_lang, provider_status=provider_status, source_references=refs, reporting_period=reporting_period, next_actions=actions)

    if intent == "hotspots":
        if not res or not res.hotspots:
            body = "No active hotspots are loaded yet. Please import records or select a facility audit."
            actions = ["Open Records Ledger"]
        else:
            lines = [f"- **{h.stage_name}**: {h.percentage_of_total}% ({h.total_co2e_kg / 1000:.2f} tCO2e) - {h.leak_severity}" for h in res.hotspots]
            body = f"### Pareto Hotspot Breakdown for {fac_label}\n\n" + "\n".join(lines)
            actions = ["Inspect Pareto Chart", "Open What-If Simulator"]
        return _result(intent=intent, answer_body=body, schema_lang=schema_lang, detected_lang=detected_lang, provider_status=provider_status, source_references=refs, reporting_period=reporting_period, next_actions=actions)

    if intent == "scope_breakdown":
        if res is not None:
            body = (
                f"### Scope 1 / 2 / 3 Breakdown for {fac_label}\n\n"
                f"- **Scope 1 (Direct Fuel Combustion)**: {res.scope1_percentage}% ({res.scope1_total_kg / 1000:.2f} tCO2e)\n"
                f"- **Scope 2 (Purchased Grid Electricity)**: {res.scope2_percentage}% ({res.scope2_total_kg / 1000:.2f} tCO2e)\n"
                f"- **Scope 3 (Materials & Waste)**: {res.scope3_percentage}% ({res.scope3_total_kg / 1000:.2f} tCO2e)\n"
                f"- **Total**: {res.total_emissions_co2e_tonnes:.2f} tCO2e"
            )
        elif isinstance(workspace_context, dict) and isinstance(workspace_context.get("latest_calculation"), dict):
            lc = workspace_context["latest_calculation"]
            body = (
                f"### Ledger Scope Summary for {fac_label}\n\n"
                f"- **Scope 1**: {lc.get('scope1_tco2e', 'N/A')} tCO2e\n"
                f"- **Scope 2**: {lc.get('scope2_tco2e', 'N/A')} tCO2e\n"
                f"- **Scope 3**: {lc.get('scope3_tco2e', 'N/A')} tCO2e\n"
                f"- **Total**: {lc.get('total_tco2e', 'N/A')} tCO2e"
            )
        else:
            body = "No electricity, fuel, or material emission calculation is currently loaded."
        return _result(intent=intent, answer_body=body, schema_lang=schema_lang, detected_lang=detected_lang, provider_status=provider_status, source_references=refs, reporting_period=reporting_period, next_actions=["Open Records Ledger"])

    if intent == "ghg_reuse":
        fuels: List[str] = []
        if inp and inp.stages:
            for st in inp.stages:
                ft = (st.fuel_type or "").strip().lower()
                if ft and ft != "none" and ft not in fuels:
                    fuels.append(ft)
        fuel_text = ", ".join(fuels) if fuels else "loaded fuel records"
        top_hs = res.hotspots[0].stage_name if res and res.hotspots else None
        body = (
            f"### Greenhouse Gas & Waste Heat Options for {fac_label}\n\n"
            f"Emitted CO2 from combustion ({fuel_text}) cannot simply be reused like scrap metal or water. "
            "Industrial decarbonization typically evaluates:\n"
            "1. **Waste heat recovery** from hot exhaust streams.\n"
            "2. **Source reduction** via efficiency upgrades, renewable electricity, or vetted fuel switching.\n"
            "3. **Point-source capture (CCU)** where technically and economically feasible.\n"
            + (f"\nLargest active hotspot in your loaded data: `{top_hs}`." if top_hs else "")
        )
        return _result(intent=intent, answer_body=body, schema_lang=schema_lang, detected_lang=detected_lang, provider_status=provider_status, source_references=refs, reporting_period=reporting_period, next_actions=["Open Upgrades & Budget", "Open What-If Simulator"])

    # general_summary
    if res is not None:
        body = (
            f"{fac_label} के लिए कुल अनुमान **{res.total_emissions_co2e_tonnes:.2f} tCO2e** लोड है।"
            if detected_lang == "hi"
            else f"Loaded data for **{fac_label}** totals **{res.total_emissions_co2e_tonnes:.2f} tCO2e**. Ask about intensity changes, zero-investment plans, buyer targets, schemes, loan EMI, implementation savings, data quality, or reports."
        )
    elif isinstance(workspace_context, dict) and isinstance(workspace_context.get("latest_calculation"), dict):
        lc = workspace_context["latest_calculation"]
        body = (
            f"{fac_label} के लिए लेजर अनुमान **{lc.get('total_tco2e')} tCO2e** लोड है।"
            if detected_lang == "hi"
            else f"Authorised ledger total for **{fac_label}** is **{lc.get('total_tco2e')} tCO2e**. Ask about intensity changes, zero-investment checklists, buyer targets, schemes, financing, data quality, or reports."
        )
    else:
        body = (
            "कोई सक्रिय सुविधा डेटा लोड नहीं है। कृपया पहले रिकॉर्ड आयात करें या ऑडिट चुनें।"
            if detected_lang == "hi"
            else "No authorised facility data is currently loaded. Import records, upload a document, or run an audit first."
        )
    return _result(
        intent="general_summary",
        answer_body=body,
        schema_lang=schema_lang,
        detected_lang=detected_lang,
        provider_status=provider_status,
        source_references=refs,
        reporting_period=reporting_period,
        next_actions=(
            ["हॉटस्पॉट दिखाएँ", "डेटा गुणवत्ता जांचें", "रिपोर्ट स्थिति"]
            if detected_lang == "hi"
            else ["Explain intensity change", "Zero-investment bill reduction", "Check data quality"]
        ),
    )


# ---------------------------------------------------------------------------
# Main public entrypoint (100% offline, deterministic, role-scoped)
# ---------------------------------------------------------------------------


def run_carbon_cfo(
    query: str,
    *,
    access_role: str = "owner",
    db: Optional[ORMSession] = None,
    org_id: Optional[str] = None,
    facility_id: Optional[str] = None,
    allowed_facilities: Optional[List[str]] = None,
    period_id: Optional[str] = None,
    baseline_period_id: Optional[str] = None,
    current_period_id: Optional[str] = None,
    target_id: Optional[str] = None,
    implementation_id: Optional[str] = None,
    report_id: Optional[str] = None,
    budget_inr: Optional[Any] = None,
    electricity_tariff_inr_per_kwh: Optional[Any] = None,
    electricity_factor_kg_per_kwh: Optional[Any] = None,
    scheme_inputs: Optional[Dict[str, Any]] = None,
    financing_inputs: Optional[Dict[str, Any]] = None,
    audit_input: Optional[AuditInput] = None,
    audit_result: Optional[AuditResult] = None,
    workspace_context: Optional[Dict[str, Any]] = None,
    buyer_report_summaries: Optional[Sequence[Dict[str, Any]]] = None,
    buyer_passports: Optional[Sequence[Dict[str, Any]]] = None,
    buyer_targets: Optional[Sequence[Dict[str, Any]]] = None,
    language: Optional[str] = None,
    provider_status: str = "manual_mode",
) -> Dict[str, Any]:
    """Execute one read-only, deterministic Carbon CFO query with zero external calls."""
    schema_lang, detected_lang = detect_language(query, language)
    intent = classify_intent(query)

    # STRICT ISOLATION: buyer_reviewer NEVER touches DB or supplier private fields.
    if access_role == MemberRole.BUYER_REVIEWER.value:
        return _answer_buyer_reviewer(
            query=query,
            intent=intent,
            schema_lang=schema_lang,
            detected_lang=detected_lang,
            provider_status=provider_status,
            buyer_report_summaries=buyer_report_summaries,
            buyer_passports=buyer_passports,
            buyer_targets=buyer_targets,
        )

    # Mutation refusal always blocks before any tool execution.
    if intent == "mutation_refusal":
        return _mutation_refusal(schema_lang, detected_lang, provider_status)

    # Stateless financing simulation works even without DB session.
    if intent == "financing_simulation":
        return _handle_financing_simulation(
            query, financing_inputs, schema_lang, detected_lang, provider_status
        )

    # Stateless scheme matching works even without DB session.
    if intent == "scheme_matching" and (db is None or not org_id):
        res = match_schemes(**(scheme_inputs or {}))
        matches = res.get("results") or res.get("matches") or []
        return _result(
            intent="scheme_matching",
            answer_body=f"### Indian MSME Scheme Registry (`{SCHEMES_REGISTRY_VERSION}`, checked `{SCHEMES_LAST_CHECKED_DATE}`)\n\nEvaluated **{len(matches)}** scheme(s) locally. {SCHEME_MATCH_DISCLAIMER}",
            schema_lang=schema_lang,
            detected_lang=detected_lang,
            provider_status=provider_status,
            source_references=[{"source_type": "scheme_registry", "source_id": SCHEMES_REGISTRY_VERSION, "label": SCHEMES_REGISTRY_VERSION}],
            assumptions=[SCHEME_MATCH_DISCLAIMER],
            next_actions=["Open Financing & Schemes"],
            data={"matches": matches},
        )

    # DB-backed authoritative tool dispatch for authenticated supplier OWNER / OPERATOR.
    if db is not None and org_id:
        facility = _resolve_facility(db, org_id, facility_id, allowed_facilities)
        b_dec = Decimal(str(budget_inr)) if budget_inr is not None else None
        t_dec = Decimal(str(electricity_tariff_inr_per_kwh)) if electricity_tariff_inr_per_kwh is not None else None
        f_dec = Decimal(str(electricity_factor_kg_per_kwh)) if electricity_factor_kg_per_kwh is not None else None

        if intent == "ledger_quality":
            return _handle_ledger_quality(db, org_id, facility, period_id, schema_lang, detected_lang, provider_status)
        if intent == "period_comparison":
            return _handle_period_comparison(
                db, org_id, access_role, facility, baseline_period_id, current_period_id, schema_lang, detected_lang, provider_status
            )
        if intent == "zero_or_budget_plan":
            return _handle_zero_or_budget_plan(
                db,
                org_id,
                access_role,
                facility,
                query,
                budget_inr_override=b_dec,
                tariff_override=t_dec,
                factor_override=f_dec,
                schema_lang=schema_lang,
                detected_lang=detected_lang,
                provider_status=provider_status,
            )
        if intent == "target_feasibility":
            return _handle_target_feasibility_supplier(
                db,
                org_id,
                access_role,
                facility,
                query,
                target_id=target_id,
                budget_inr_override=b_dec,
                tariff_override=t_dec,
                factor_override=f_dec,
                schema_lang=schema_lang,
                detected_lang=detected_lang,
                provider_status=provider_status,
            )
        if intent == "scheme_matching":
            return _handle_scheme_matching(db, org_id, query, scheme_inputs, schema_lang, detected_lang, provider_status)
        if intent == "implementation_tracking":
            return _handle_implementation_tracking(
                db, org_id, access_role, facility, implementation_id, schema_lang, detected_lang, provider_status
            )
        if intent == "report_passport":
            return _handle_report_passport_supplier(
                db, org_id, facility, report_id, audit_result, schema_lang, detected_lang, provider_status
            )

    # Stateless fallback for unauthenticated legacy /chat callers (zero DB context).
    if intent == "zero_or_budget_plan":
        checklists = evaluate_operational_checklists()
        checklist_lines = [f"- **{c['title_en']}** (₹0 capex, savings pending site measurement)" for c in checklists[:5]]
        return _result(
            intent="zero_or_budget_plan",
            answer_body="### Zero-Investment Operational Checklists\n\n" + "\n".join(checklist_lines),
            schema_lang=schema_lang,
            detected_lang=detected_lang,
            provider_status=provider_status,
            source_references=[{"source_type": "operational_checklists", "source_id": "zero_investment_checklists", "label": f"{len(checklists)} Zero-Investment Checklists"}],
            assumptions=["No workspace budget, tariff, or upgrade options loaded; zero fabricated figures."],
            missing_inputs=["budget_inr", "electricity_tariff_inr_per_kwh", "upgrade_options"],
            next_actions=["Open Upgrades & Budget", "Open Zero-Investment Checklists"],
            data={"checklists": checklists[:5]},
        )

    if intent == "report_passport":
        intensity_str = f"{audit_result.emission_intensity_kg_per_unit:.3f} kg CO2e/unit" if audit_result else "not available"
        body = (
            f"### रिपोर्टिंग और मानक संदर्भ (SEBI BRSR Principle 6 / ISO 14064)\n\n"
            f"वर्तमान उत्सर्जन तीव्रता: **{intensity_str}**।\n"
            f"महत्वपूर्ण: CarbonKhata अनुमान सप्लायर-रिपोर्टेड / उदाहरणात्मक हो सकते हैं। {PASSPORT_DISCLAIMER}"
            if detected_lang == "hi"
            else (
                f"### Reporting Context (SEBI BRSR Principle 6 / ISO 14064)\n\n"
                f"Current emission intensity: **{intensity_str}**.\n"
                f"Important: {BUYER_REPORT_DISCLAIMER}\n"
                f"Passport: {PASSPORT_DISCLAIMER}"
            )
        )
        return _result(
            intent="report_passport",
            answer_body=body,
            schema_lang=schema_lang,
            detected_lang=detected_lang,
            provider_status=provider_status,
            assumptions=[BUYER_REPORT_DISCLAIMER, PASSPORT_DISCLAIMER],
            reporting_period=audit_result.reporting_period if audit_result else None,
            next_actions=["Open Reports & Sharing"],
        )

    if intent in ("period_comparison", "target_feasibility", "ledger_quality", "implementation_tracking"):
        return _result(
            intent=intent,
            answer_body=(
                f"No authenticated workspace data is loaded to evaluate `{intent}`. "
                "Sign in and select a facility with calculated periods, options, or targets — no numbers are fabricated."
            ),
            schema_lang=schema_lang,
            detected_lang=detected_lang,
            provider_status=provider_status,
            missing_inputs=["authenticated_workspace_context"],
            next_actions=["Sign in and select a facility"],
        )

    return _handle_legacy_audit_intent(
        intent=intent,
        query=query,
        audit_input=audit_input,
        audit_result=audit_result,
        workspace_context=workspace_context,
        schema_lang=schema_lang,
        detected_lang=detected_lang,
        provider_status=provider_status,
    )
