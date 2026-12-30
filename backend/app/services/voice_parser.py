"""Deterministic local voice-transcript parser for English, Hindi, and Hinglish.

Invariants:
- Pure Python stdlib + local unit conversion helper. ZERO external API calls.
- Never accepts, stores, or logs raw audio.
- Never auto-creates or auto-approves ledger records; returns editable draft items
  with ``entry_method="voice_local"`` and explicit review flags.
- Never invents facility IDs, period IDs, missing quantities, or unsupported unit factors.
- Preserves explicit zero (0) as distinct from missing (None).
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .emission_engine import UnitConversionError, normalize_to_base_unit

MAX_TRANSCRIPT_CHARS = 4000

PRIVACY_NOTICE = (
    "Parsed locally using deterministic rules. No external AI API was called and no raw audio "
    "was stored. Review all fields before saving as draft ledger records."
)

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

# Split compound utterances across English, Hinglish, and Hindi connectors.
# Commas are split only when NOT between two digits so Indian grouping (1,20,000) stays intact.
_CLAUSE_SPLIT_RE = re.compile(
    r"(?:\s+(?:aur|and|tatha|evam|or)\s+|\s+(?:और|तथा|एवं|व)\s+|(?<!\d),(?!\d)|;|\s*\+\s*)",
    flags=re.IGNORECASE,
)

# Multipliers (word -> factor)
_MULTIPLIER_PATTERNS: Tuple[Tuple[re.Pattern[str], Decimal, str], ...] = (
    (re.compile(r"^(?:crore|crores|करोड़|करोड|cr)(?=\s|$|[,;])", flags=re.IGNORECASE), Decimal("10000000"), "crore"),
    (re.compile(r"^(?:lakh|lakhs|lac|lacs|लाख)(?=\s|$|[,;])", flags=re.IGNORECASE), Decimal("100000"), "lakh"),
    (re.compile(r"^(?:hazaar|hazar|thousand|हज़ार|हजार)(?=\s|$|[,;])", flags=re.IGNORECASE), Decimal("1000"), "thousand"),
    (re.compile(r"^(?:sau|hundred|सौ)(?=\s|$|[,;])", flags=re.IGNORECASE), Decimal("100"), "hundred"),
)

# Unambiguous spoken fractional/small Hindi words (never match English "do"!)
_SPOKEN_NUM_PATTERNS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?<!\w)(?:डेढ़|dedh)(?!\w)", flags=re.IGNORECASE), "1.5"),
    (re.compile(r"(?<!\w)(?:ढाई|dhai)(?!\w)", flags=re.IGNORECASE), "2.5"),
    (re.compile(r"(?<!\w)(?:आधा|aadha)(?!\w)", flags=re.IGNORECASE), "0.5"),
    (re.compile(r"(?<!\w)एक(?!\w)"), "1"),
    (re.compile(r"(?<!\w)दो(?!\w)"), "2"),
    (re.compile(r"(?<!\w)तीन(?!\w)"), "3"),
    (re.compile(r"(?<!\w)चार(?!\w)"), "4"),
    (re.compile(r"(?<!\w)(?:पांच|पाँच)(?!\w)"), "5"),
    (re.compile(r"(?<!\w)दस(?!\w)"), "10"),
)

# Supported unit aliases -> canonical input unit (conversion uses emission_engine.normalize_to_base_unit)
_UNIT_TOKEN_SPECS: Tuple[Tuple[re.Pattern[str], str, bool], ...] = (
    # (pattern, canonical_unit, is_currency)
    (re.compile(r"(?i)(?<![A-Za-z])(?:inr|rs\.?|rupees?|rupaye|rupaiya|रुपये|रुपए|₹)(?![A-Za-z])"), "INR", True),
    (re.compile(r"(?i)(?<![A-Za-z])(?:mwh|megawatt[\s\-]?hours?)(?![A-Za-z])"), "MWh", False),
    (re.compile(r"(?i)(?<![A-Za-z])(?:kwh|kilowatt[\s\-]?hours?|केडब्ल्यूएच)(?![A-Za-z])|किलोवाट\s*घंटा"), "kWh", False),
    (re.compile(r"(?i)(?<![A-Za-z])(?:wh|watt[\s\-]?hours?)(?![A-Za-z])"), "Wh", False),
    (re.compile(r"(?i)(?<![A-Za-z])(?:units?)(?![A-Za-z])|यूनिट"), "kWh", False),
    (re.compile(r"(?i)(?<![A-Za-z])(?:kl|kilolitres?|kiloliters?)(?![A-Za-z])|किलोलीटर"), "kL", False),
    (re.compile(r"(?i)(?<![A-Za-z])(?:ml|millilitres?|milliliters?)(?![A-Za-z])|मिलीलीटर"), "mL", False),
    (re.compile(r"(?i)(?<![A-Za-z])(?:litres?|liters?|ltrs?|ltr|lt|l)(?![A-Za-z])|लीटर|लिटर"), "L", False),
    (re.compile(r"(?i)(?<![A-Za-z])(?:metric[\s\-]?tonnes?|metric[\s\-]?tons?|tonnes?|tons?|mt)(?![A-Za-z])|मीट्रिक\s*टन|टन"), "tonne", False),
    (re.compile(r"(?i)(?<![A-Za-z])(?:quintals?)(?![A-Za-z])|क्विंटल"), "quintal", False),
    (re.compile(r"(?i)(?<![A-Za-z])(?:kgs?|kilograms?|kilos?)(?![A-Za-z])|किलोग्राम|किग्रा|किलो"), "kg", False),
    (re.compile(r"(?i)(?<![A-Za-z])(?:gms?|grams?|gm|g)(?![A-Za-z])|ग्राम"), "g", False),
    (re.compile(r"(?i)(?<![A-Za-z])(?:m3|m³|nm3|scm|cbm|cum|cubic[\s\-]?metres?|cubic[\s\-]?meters?)(?![A-Za-z])|घन\s*मीटर"), "m3", False),
)

_UNSUPPORTED_UNIT_RE = re.compile(
    r"(?i)(?<![A-Za-z])(cylinders?|drums?|bags?|tankers?|boxes?|box|pieces?|pcs|bottles?|cans?|barrels?)(?![A-Za-z])|(सिलेंडर|ड्रम|बोरी|टैंकर|डिब्बा|बोतल)"
)

# Material/fuel/activity taxonomy (ordered specific-first!)
_ACTIVITY_SPECS: Tuple[Tuple[re.Pattern[str], str, str, str, bool], ...] = (
    # (pattern, canonical_type, default_kind, display_label, is_ambiguous_fuel)
    (re.compile(r"(?i)(?<![A-Za-z])(?:natural[\s\-]?gas|png|cng)(?![A-Za-z])|प्राकृतिक\s*गैस|पीएनजी|सीएनजी"), "natural_gas", "fuel_consumption", "Natural gas", False),
    (re.compile(r"(?i)(?<![A-Za-z])(?:furnace[\s\-]?oil|lshs)(?![A-Za-z])|फर्नेस\s*ऑयल"), "furnace_oil", "fuel_consumption", "Furnace oil", False),
    (re.compile(r"(?i)(?<![A-Za-z])(?:bijli|electricity|electric|power|grid[\s\-]?power)(?![A-Za-z])|बिजली|विद्युत"), "electricity", "electricity", "Electricity", False),
    (re.compile(r"(?i)(?<![A-Za-z])(?:diesel|hsd)(?![A-Za-z])|डीज़ल|डीजल"), "diesel", "fuel_consumption", "Diesel", False),
    (re.compile(r"(?i)(?<![A-Za-z])(?:petrol|gasoline|motor[\s\-]?spirit)(?![A-Za-z])|पेट्रोल"), "petrol", "fuel_consumption", "Petrol", False),
    (re.compile(r"(?i)(?<![A-Za-z])(?:steam[\s\-]?coal|coal|coke)(?![A-Za-z])|कोयला"), "coal", "fuel_consumption", "Coal", False),
    (re.compile(r"(?i)(?<![A-Za-z])(?:lpg|cooking[\s\-]?gas)(?![A-Za-z])|एलपीजी|रसोई\s*गैस"), "lpg", "fuel_consumption", "LPG", False),
    (re.compile(r"(?i)(?<![A-Za-z])(?:biomass|briquettes?|pellets?)(?![A-Za-z])|बायोमास|ब्रिकेट"), "biomass", "fuel_consumption", "Biomass", False),
    (re.compile(r"(?i)(?<![A-Za-z])(?:recycled[\s\-]?steel)(?![A-Za-z])"), "recycled_steel", "material_purchase", "Recycled steel", False),
    (re.compile(r"(?i)(?<![A-Za-z])(?:steel|iron)(?![A-Za-z])|स्टील|इस्पात|लोहा"), "steel", "material_purchase", "Purchased steel", False),
    (re.compile(r"(?i)(?<![A-Za-z])(?:scrap)(?![A-Za-z])|स्क्रैप|कबाड़"), "scrap", "material_purchase", "Scrap metal", False),
    (re.compile(r"(?i)(?<![A-Za-z])(?:aluminium|aluminum)(?![A-Za-z])|एल्युमिनियम|अल्युमिनियम"), "aluminium", "material_purchase", "Aluminium", False),
    (re.compile(r"(?i)(?<![A-Za-z])(?:cement)(?![A-Za-z])|सीमेंट"), "cement", "material_purchase", "Cement", False),
    (re.compile(r"(?i)(?<![A-Za-z])(?:waste|effluent|sludge|garbage|kachra)(?![A-Za-z])|कचरा|कूड़ा"), "waste", "waste", "Waste", False),
    (re.compile(r"(?i)(?<![A-Za-z])(?:water|paani)(?![A-Za-z])|पानी|जल"), "water", "material_purchase", "Process water", False),
    (re.compile(r"(?i)(?<![A-Za-z])(?:gas)(?![A-Za-z])|गैस"), "natural_gas", "fuel_consumption", "Gas (confirm type)", True),
)

_FUEL_TYPES = frozenset({"diesel", "petrol", "coal", "lpg", "natural_gas", "furnace_oil", "biomass"})

_UNSUPPORTED_MATERIAL_RE = re.compile(
    r"(?i)(?<![A-Za-z])(plastic|paper|cardboard|cotton|yarn|fabric|chemical|paint|solvent|oil|wood|charcoal)(?![A-Za-z])|(प्लास्टिक|कागज|कपास|धागा|कपड़ा|रसायन|लकड़ी|पेंट)"
)

_CONSUMPTION_RE = re.compile(
    r"(?i)(?:\b(?:use\s+hua|use\s+hui|use\s+kiya|used|using|consume\s+hua|consume\s+hui|consumed|consume|khatam|jala|jalaya|burned|burnt|spent|consumption|khapat|utilised|utilized|boiler\s+mein|dg\s+mein|generator\s+mein)\b|(?:इस्तेमाल|उपयोग|खपत|जलाया|जला|चलाया|खर्च\s*हुआ|खर्च\s*हुई))"
)
_PURCHASE_RE = re.compile(
    r"(?i)(?:\b(?:khareeda|kharida|khareedi|kharidi|bought|purchased|purchase|procured|bill|invoice|challan|delivery|received|order|mangaya|mangwaya|liya)\b|(?:खरीदा|खरीदी|खरीद|बिल|चालान|इनवॉइस|प्राप्त|मंगवाया|लिया))"
)

_ISO_DATE_RE = re.compile(r"\b(20\d{2}|19\d{2})-(0?[1-9]|1[0-2])-(0?[1-9]|[12]\d|3[01])\b")
_DMY_DATE_RE = re.compile(r"\b(0?[1-9]|[12]\d|3[01])[\/\-.](0?[1-9]|1[0-2])[\/\-.](20\d{2}|19\d{2})\b")

_HINDI_MONTHS: Dict[str, int] = {
    "january": 1, "jan": 1, "जनवरी": 1,
    "february": 2, "feb": 2, "फरवरी": 2,
    "march": 3, "mar": 3, "मार्च": 3,
    "april": 4, "apr": 4, "अप्रैल": 4,
    "may": 5, "मई": 5,
    "june": 6, "jun": 6, "जून": 6,
    "july": 7, "jul": 7, "जुलाई": 7,
    "august": 8, "aug": 8, "अगस्त": 8,
    "september": 9, "sep": 9, "sept": 9, "सितंबर": 9, "सितम्बर": 9,
    "october": 10, "oct": 10, "अक्टूबर": 10,
    "november": 11, "nov": 11, "नवंबर": 11, "नवम्बर": 11,
    "december": 12, "dec": 12, "दिसंबर": 12, "दिसम्बर": 12,
}

# Match numbers including Indian grouping commas (e.g. 1,20,000.50 or 50 or 1.5)
_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9/])(\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?![A-Za-z0-9/])")

_DEVANAGARI_BLOCK_RE = re.compile(r"[\u0900-\u097F]")
_HINGLISH_HINT_RE = re.compile(
    r"(?i)\b(?:aaj|kal|parso|aur|mein|me|hua|hui|kiya|khareeda|kharida|bijli|litre|use\s+hua|consume\s+hui|kilo|lakh|crore)\b"
)
_NOISE_ONLY_RE = re.compile(
    r"(?i)^[\s.,!?\-:;]*(?:please|thanks|thank\s+you|dhanyawad|shukriya|ok|okay|haan|ji|namaste|hello|hi)?[\s.,!?\-:;]*$"
)


def _detect_language(text: str) -> str:
    has_dev = bool(_DEVANAGARI_BLOCK_RE.search(text))
    has_latin = bool(re.search(r"[A-Za-z]", text))
    if has_dev and has_latin:
        return "hinglish"
    if has_dev:
        return "hi"
    if _HINGLISH_HINT_RE.search(text):
        return "hinglish"
    return "en"


def _normalize_digits(text: str) -> str:
    out = text.translate(_DEVANAGARI_DIGITS)
    for pat, repl in _SPOKEN_NUM_PATTERNS:
        out = pat.sub(repl, out)
    return out


def _parse_date_info(text: str, ref_date: date) -> Tuple[Optional[date], bool, List[str], Optional[str]]:
    """Return (suggested_date, is_ambiguous, possible_dates_iso, matched_label)."""
    m_iso = _ISO_DATE_RE.search(text)
    if m_iso:
        try:
            dt = date(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))
            return dt, False, [], m_iso.group(0)
        except ValueError:
            pass

    m_dmy = _DMY_DATE_RE.search(text)
    if m_dmy:
        try:
            dt = date(int(m_dmy.group(3)), int(m_dmy.group(2)), int(m_dmy.group(1)))
            return dt, False, [], m_dmy.group(0)
        except ValueError:
            pass

    low = text.lower()
    if re.search(r"(?:बीते\s*कल|बीता\s*कल|pichle\s+din|\byesterday\b)", low):
        return ref_date - timedelta(days=1), False, [], "yesterday"
    if re.search(r"(?:आने\s*वाले\s*कल|आने\s*वाला\s*कल|agle\s+din|\btomorrow\b)", low):
        return ref_date + timedelta(days=1), False, [], "tomorrow"
    if re.search(r"(?:\bday\s+before\s+yesterday\b)", low):
        return ref_date - timedelta(days=2), False, [], "day_before_yesterday"
    if re.search(r"(?:\baaj\b|\btoday\b|आज)", low):
        return ref_date, False, [], "today"
    if re.search(r"(?:\bparso\b|परसों)", low):
        past = ref_date - timedelta(days=2)
        future = ref_date + timedelta(days=2)
        return past, True, [past.isoformat(), future.isoformat()], "parso"
    if re.search(r"(?:\bkal\b|(?<!\w)कल(?!\w))", low):
        yesterday = ref_date - timedelta(days=1)
        tomorrow = ref_date + timedelta(days=1)
        return yesterday, True, [yesterday.isoformat(), tomorrow.isoformat()], "kal"
    return None, False, [], None


def _extract_number_with_multiplier(text: str, start: int, end: int) -> Tuple[Optional[Decimal], int, Optional[str]]:
    raw = text[start:end].replace(",", "")
    try:
        base = Decimal(raw)
    except InvalidOperation:
        return None, end, None
    tail = text[end:].lstrip()
    ws_len = len(text[end:]) - len(tail)
    for pat, mult, label in _MULTIPLIER_PATTERNS:
        m = pat.match(tail)
        if m:
            return base * mult, end + ws_len + m.end(), label
    return base, end, None


def _match_unit_after(text: str, pos: int) -> Tuple[Optional[str], bool, bool, int]:
    """Return (unit_str, is_currency, is_unsupported, end_pos)."""
    slice_text = text[pos : pos + 32]
    stripped = slice_text.lstrip()
    ws = len(slice_text) - len(stripped)
    if not stripped:
        return None, False, False, pos
    for pat, canon, is_curr in _UNIT_TOKEN_SPECS:
        m = pat.match(stripped)
        if m:
            return canon, is_curr, False, pos + ws + m.end()
    m_unsup = _UNSUPPORTED_UNIT_RE.match(stripped)
    if m_unsup:
        return m_unsup.group(0).strip(), False, True, pos + ws + m_unsup.end()
    return None, False, False, pos


def _match_currency_before(text: str, pos: int) -> bool:
    prefix = text[max(0, pos - 12) : pos].rstrip()
    return bool(re.search(r"(?i)(?:₹|rs\.?|inr|रुपये|रुपए)$", prefix))


def _match_facility(
    text: str,
    facilities: Sequence[Dict[str, Any]],
) -> Tuple[Optional[str], Optional[str], bool, List[str]]:
    """Match transcript text strictly against caller's actual org facilities."""
    if not facilities:
        return None, None, False, []
    low = text.lower()
    matched: List[Dict[str, Any]] = []
    for fac in facilities:
        fid = str(fac.get("id") or "")
        fname = str(fac.get("name") or "").strip()
        fcode = str(fac.get("code") or "").strip()
        if not fid or not fname:
            continue
        hit = False
        if fcode and len(fcode) >= 2 and re.search(rf"(?<![A-Za-z0-9]){re.escape(fcode.lower())}(?![A-Za-z0-9])", low):
            hit = True
        elif fname.lower() in low:
            hit = True
        if hit:
            matched.append(fac)
    if len(matched) == 1:
        return str(matched[0]["id"]), str(matched[0].get("name") or ""), False, []
    if len(matched) > 1:
        return None, None, True, [str(f.get("name") or f.get("id")) for f in matched]
    return None, None, False, []


def _match_period(
    text: str,
    issue_date: Optional[date],
    periods: Sequence[Dict[str, Any]],
) -> Tuple[Optional[str], Optional[str], bool]:
    """Match transcript text or resolved date strictly against caller's actual org periods."""
    if not periods:
        return None, None, False
    low = text.lower()
    # 1. Explicit label match
    label_hits = [p for p in periods if str(p.get("label") or "").strip().lower() in low and str(p.get("label") or "").strip()]
    if len(label_hits) == 1:
        return str(label_hits[0]["id"]), str(label_hits[0].get("label") or ""), False
    if len(label_hits) > 1:
        return None, None, True

    # 2. Month + optional year match (EN/HI)
    for token, month_num in _HINDI_MONTHS.items():
        if re.search(rf"(?<![A-Za-z]){re.escape(token)}(?![A-Za-z])" if token.isascii() else re.escape(token), low):
            m_year = re.search(r"\b(20\d{2}|19\d{2})\b", low)
            year_val = int(m_year.group(1)) if m_year else None
            hits = []
            for p in periods:
                p_month = p.get("month")
                p_year = p.get("year")
                if p_month == month_num and (year_val is None or p_year == year_val):
                    hits.append(p)
            if len(hits) == 1:
                return str(hits[0]["id"]), str(hits[0].get("label") or ""), False
            if len(hits) > 1:
                return None, None, True

    # 3. Date falling within [start_date, end_date]
    if issue_date is not None:
        date_hits = []
        for p in periods:
            sd = p.get("start_date")
            ed = p.get("end_date")
            try:
                s_dt = sd if isinstance(sd, date) else (date.fromisoformat(str(sd)) if sd else None)
                e_dt = ed if isinstance(ed, date) else (date.fromisoformat(str(ed)) if ed else None)
            except ValueError:
                continue
            if s_dt and e_dt and s_dt <= issue_date <= e_dt:
                date_hits.append(p)
        if len(date_hits) == 1:
            return str(date_hits[0]["id"]), str(date_hits[0].get("label") or ""), False
    return None, None, False


def _decimal_to_clean_str(val: Decimal) -> str:
    norm = val.normalize()
    text = format(norm, "f")
    return text if text != "-0" else "0"


def _extract_facility_hint(clause: str) -> Optional[str]:
    m = re.search(r"(?i)\b(?:in|at)\s+(?:the\s+)?([A-Za-z0-9][A-Za-z0-9\-\s]{1,40}?)\s+(?:factory|plant|unit|mein|me)\b", clause)
    if m:
        return m.group(1).strip()
    m2 = re.search(r"(?i)\b([A-Za-z0-9][A-Za-z0-9\-]{1,30})\s+(?:plant|unit|factory)\b", clause)
    if m2:
        return m2.group(0).strip()
    if re.search(r"(?i)\b(?:factory|plant|unit)\b|फैक्ट्री|प्लांट|यूनिट", clause):
        return "factory/plant"
    return None


def _parse_single_clause(
    clause: str,
    *,
    idx: int,
    ref_date: date,
    inherited_date: Tuple[Optional[date], bool, List[str], Optional[str]],
    inherited_facility: Tuple[Optional[str], Optional[str], bool, List[str]],
    facilities: Sequence[Dict[str, Any]],
    periods: Sequence[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    cleaned = clause.strip(" .,;:-")
    if not cleaned or _NOISE_ONLY_RE.match(cleaned):
        return None

    norm_text = _normalize_digits(cleaned)

    # 1. Activity / fuel / material detection
    activity_type: Optional[str] = None
    record_kind: Optional[str] = None
    activity_label: Optional[str] = None
    ambiguous_fuel = False
    unsupported_material_tok: Optional[str] = None

    for pat, a_type, def_kind, disp_label, is_amb_fuel in _ACTIVITY_SPECS:
        if pat.search(norm_text):
            activity_type = a_type
            record_kind = def_kind
            activity_label = disp_label
            ambiguous_fuel = is_amb_fuel
            break

    if activity_type is None:
        m_unsup_mat = _UNSUPPORTED_MATERIAL_RE.search(norm_text)
        if m_unsup_mat:
            unsupported_material_tok = m_unsup_mat.group(0).strip()
            activity_type = unsupported_material_tok.lower()
            record_kind = "material_purchase"
            activity_label = unsupported_material_tok.title()

    # 2. Numeric quantities & INR amounts (skip digits inside explicit ISO/DMY dates!)
    date_spans: List[Tuple[int, int]] = []
    for dpat in (_ISO_DATE_RE, _DMY_DATE_RE):
        for dm in dpat.finditer(norm_text):
            date_spans.append((dm.start(), dm.end()))

    def _in_date_span(start: int, end: int) -> bool:
        return any(not (end <= ds or start >= de) for ds, de in date_spans)

    qty_dec: Optional[Decimal] = None
    orig_unit: Optional[str] = None
    unsupported_unit = False
    amt_dec: Optional[Decimal] = None
    bare_num_fallback: Optional[Decimal] = None
    multiplier_used: Optional[str] = None

    for m in _NUMBER_RE.finditer(norm_text):
        if _in_date_span(m.start(), m.end()):
            continue
        val, after_pos, mult_label = _extract_number_with_multiplier(norm_text, m.start(), m.end())
        if val is None:
            continue
        unit_tok, is_curr, is_unsup, _ = _match_unit_after(norm_text, after_pos)
        if not is_curr and _match_currency_before(norm_text, m.start()):
            is_curr = True
            unit_tok = "INR"
        if is_curr:
            if amt_dec is None:
                amt_dec = val
            continue
        if unit_tok is not None and qty_dec is None:
            qty_dec = val
            orig_unit = unit_tok
            unsupported_unit = is_unsup
            multiplier_used = mult_label
            continue
        if bare_num_fallback is None:
            bare_num_fallback = val
            if mult_label and multiplier_used is None:
                multiplier_used = mult_label

    if qty_dec is None and bare_num_fallback is not None:
        qty_dec = bare_num_fallback

    # Skip pure connector/noise clauses that have neither activity nor quantity nor amount
    if activity_type is None and qty_dec is None and amt_dec is None:
        return None

    # 3. Date resolution (clause overrides inherited sentence-level date)
    dt, dt_ambig, possible_dts, dt_label = _parse_date_info(norm_text, ref_date)
    if dt is None:
        dt, dt_ambig, possible_dts, dt_label = inherited_date

    # 4. Purchase vs consumption distinction
    has_cons = bool(_CONSUMPTION_RE.search(norm_text))
    has_purch = bool(_PURCHASE_RE.search(norm_text))
    pvc = "not_applicable"
    pvc_ambiguous = False
    if activity_type in _FUEL_TYPES:
        if has_cons and not has_purch:
            record_kind = "fuel_consumption"
            pvc = "consumption"
        elif has_purch and not has_cons:
            record_kind = "fuel_purchase"
            pvc = "purchase"
        else:
            record_kind = "fuel_consumption"
            pvc = "ambiguous"
            pvc_ambiguous = True
    elif activity_type == "electricity":
        record_kind = "electricity"
        pvc = "consumption" if has_cons and not has_purch else ("purchase" if has_purch and not has_cons else "consumption")
    elif activity_type == "waste":
        record_kind = "waste"
        pvc = "not_applicable"
    elif record_kind == "material_purchase":
        pvc = "purchase" if has_purch else ("consumption" if has_cons else "purchase")

    # Friendly activity label refinement
    if activity_type in _FUEL_TYPES:
        suffix = "purchase" if record_kind == "fuel_purchase" else "consumption"
        activity_label = f"{activity_label} {suffix}"
    elif activity_type == "electricity":
        activity_label = "Electricity consumption"

    # 5. Facility & period hint matching (never invent IDs)
    fac_id, fac_name, fac_ambig, fac_candidates = _match_facility(cleaned, facilities)
    if fac_id is None and not fac_ambig:
        fac_id, fac_name, fac_ambig, fac_candidates = inherited_facility
    fac_hint = _extract_facility_hint(cleaned)

    period_id, period_label, period_ambig = _match_period(cleaned, dt, periods)

    # 6. Unit normalisation & conversion note (via emission_engine authority)
    norm_qty: Optional[Decimal] = None
    norm_unit: Optional[str] = None
    conv_note: Optional[str] = None
    flags: List[str] = []
    warnings: List[str] = []

    if unsupported_material_tok is not None:
        flags.append("unsupported_material")
        warnings.append(
            f"Material '{unsupported_material_tok}' is not in the standard taxonomy; select record kind and verify emission factor."
        )
    if activity_type is None:
        flags.append("missing_activity")
        warnings.append("Could not identify fuel, electricity, or material type in this phrase.")
    if ambiguous_fuel:
        flags.append("ambiguous_fuel_type")
        warnings.append("Mentioned generic 'gas'; confirm whether this is natural gas/PNG, CNG, or LPG.")

    if qty_dec is None:
        if amt_dec is not None:
            flags.append("amount_only_needs_physical_quantity")
            warnings.append(
                f"INR amount ({_decimal_to_clean_str(amt_dec)}) captured without physical quantity; rupee spend cannot be converted to kg/L/kWh."
            )
        else:
            flags.append("missing_quantity")
            warnings.append("No physical quantity found; enter the measured quantity before saving.")
    elif orig_unit is None:
        flags.append("missing_unit")
        warnings.append(
            f"Quantity {_decimal_to_clean_str(qty_dec)} has no unit; specify kWh, L, kg, tonne, or m3."
        )
    elif unsupported_unit:
        flags.append("unsupported_unit")
        warnings.append(
            f"Unit '{orig_unit}' cannot be converted automatically to kg/L/kWh/m3 without a verified weight or volume per unit."
        )
    else:
        try:
            norm_qty, norm_unit = normalize_to_base_unit(qty_dec, orig_unit)
            if orig_unit != norm_unit or qty_dec != norm_qty:
                conv_note = (
                    f"Converted {_decimal_to_clean_str(qty_dec)} {orig_unit} -> "
                    f"{_decimal_to_clean_str(norm_qty)} {norm_unit}."
                )
            elif multiplier_used:
                conv_note = f"Expanded multiplier ({multiplier_used}) to {_decimal_to_clean_str(qty_dec)} {orig_unit}."
        except UnitConversionError as exc:
            flags.append("unsupported_unit")
            warnings.append(exc.reason)

    if dt_ambig:
        flags.append("ambiguous_date")
        warnings.append(
            f"Date term '{dt_label}' is ambiguous (yesterday vs tomorrow / 2 days ago vs ahead); "
            f"suggested {dt.isoformat() if dt else ''}, please confirm from {possible_dts}."
        )
    if pvc_ambiguous:
        flags.append("ambiguous_purchase_vs_consumption")
        warnings.append(
            "Unclear whether fuel was purchased (fuel_purchase) or consumed (fuel_consumption); please confirm to prevent double counting."
        )
    if fac_ambig:
        flags.append("ambiguous_facility")
        warnings.append(
            f"Multiple facilities matched ({', '.join(fac_candidates)}); select the target facility explicitly."
        )
    if period_ambig:
        flags.append("ambiguous_period")
        warnings.append("Multiple reporting periods matched; select the target period explicitly.")

    blocking_flags = {
        "missing_activity",
        "missing_quantity",
        "amount_only_needs_physical_quantity",
        "missing_unit",
        "unsupported_unit",
        "unsupported_material",
        "ambiguous_date",
        "ambiguous_purchase_vs_consumption",
        "ambiguous_fuel_type",
        "ambiguous_facility",
        "ambiguous_period",
    }
    ready_to_save = not any(f in blocking_flags for f in flags)

    return {
        "draft_index": idx,
        "source_clause": cleaned,
        "record_kind": record_kind,
        "activity_name": activity_label or cleaned[:80],
        "fuel_or_material_type": activity_type,
        "quantity": float(qty_dec) if qty_dec is not None else None,
        "quantity_exact": _decimal_to_clean_str(qty_dec) if qty_dec is not None else None,
        "original_unit": orig_unit,
        "normalised_quantity": float(norm_qty) if norm_qty is not None else None,
        "normalised_quantity_exact": _decimal_to_clean_str(norm_qty) if norm_qty is not None else None,
        "normalised_unit": norm_unit,
        "unit_conversion_note": conv_note,
        "amount_inr": float(amt_dec) if amt_dec is not None else None,
        "amount_inr_exact": _decimal_to_clean_str(amt_dec) if amt_dec is not None else None,
        "issue_date": dt.isoformat() if dt is not None else None,
        "date_is_ambiguous": dt_ambig,
        "possible_dates": possible_dts,
        "purchase_vs_consumption": pvc,
        "facility_id": fac_id,
        "facility_name": fac_name,
        "facility_hint": fac_hint,
        "period_id": period_id,
        "period_label": period_label,
        "entry_method": "voice_local",
        "estimation_status": "unknown",
        "review_status": "draft",
        "flags": flags,
        "warnings": warnings,
        "ready_to_save": ready_to_save,
    }


def parse_voice_transcript(
    transcript: str,
    *,
    reference_date: Optional[date] = None,
    language_hint: Optional[str] = None,
    facilities: Optional[Sequence[Dict[str, Any]]] = None,
    periods: Optional[Sequence[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Parse an editable Hindi/English/Hinglish transcript into draft ledger entries.

    Pure local deterministic parsing: zero network calls, zero DB writes, zero audio storage.
    """
    ref_dt = reference_date or date.today()
    raw = (transcript or "").strip()
    if len(raw) > MAX_TRANSCRIPT_CHARS:
        raw = raw[:MAX_TRANSCRIPT_CHARS]
    detected_lang = (language_hint or "").strip().lower() or _detect_language(raw)
    if detected_lang not in ("en", "hi", "hinglish"):
        detected_lang = _detect_language(raw)

    if not raw:
        return {
            "transcript": "",
            "language": detected_lang,
            "reference_date": ref_dt.isoformat(),
            "drafts": [],
            "draft_count": 0,
            "requires_review": True,
            "auto_approved": False,
            "auto_saved": False,
            "raw_audio_stored": False,
            "external_api_called": False,
            "privacy_notice": PRIVACY_NOTICE,
            "unresolved_warnings": ["Transcript is empty; speak or type an activity entry."],
        }

    fac_list = list(facilities or [])
    per_list = list(periods or [])

    # Sentence-level defaults inherited only when a split clause omits its own date/facility.
    norm_full = _normalize_digits(raw)
    inherited_date = _parse_date_info(norm_full, ref_dt)
    inherited_facility = _match_facility(raw, fac_list)

    raw_clauses = [part.strip() for part in _CLAUSE_SPLIT_RE.split(raw) if part and part.strip()]
    drafts: List[Dict[str, Any]] = []
    for clause in raw_clauses:
        item = _parse_single_clause(
            clause,
            idx=len(drafts) + 1,
            ref_date=ref_dt,
            inherited_date=inherited_date,
            inherited_facility=inherited_facility,
            facilities=fac_list,
            periods=per_list,
        )
        if item is not None:
            drafts.append(item)

    unresolved_warnings: List[str] = []
    if not drafts:
        unresolved_warnings.append(
            "No structured activity entries could be identified; enter the record manually or include quantity, unit, and fuel/electricity/material name."
        )

    return {
        "transcript": raw,
        "language": detected_lang,
        "reference_date": ref_dt.isoformat(),
        "drafts": drafts,
        "draft_count": len(drafts),
        "requires_review": True,
        "auto_approved": False,
        "auto_saved": False,
        "raw_audio_stored": False,
        "external_api_called": False,
        "privacy_notice": PRIVACY_NOTICE,
        "unresolved_warnings": unresolved_warnings,
    }
