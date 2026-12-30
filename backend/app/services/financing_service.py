"""Offline Indian MSME green financing scheme registry, deterministic matcher,
and exact Decimal Base vs Financed cash-flow simulator.

Design invariants:
- 100% offline: uses a versioned local registry grounded strictly in verified
  primary government / programme-owner publications. Zero network calls.
- Never fabricates URLs, active status, caps, interest rates, or eligibility.
  Unverified terms are explicitly marked ``verification_required`` and NEVER
  produce confirmed rupee assistance amounts (``estimated_assistance_inr=None``).
- Pure Python ``Decimal`` arithmetic throughout: zero-interest loans use
  ``EMI = principal / tenure_months`` with ``total_interest = 0``.
- Strictly separates unlevered project cash flows (capex + opex vs energy
  savings) from levered borrower cash flows (equity + fees + debt service -
  eligible benefits vs energy savings) and prevents subsidy/grant double-counting.
"""

from __future__ import annotations

import copy
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext
from typing import Any, Dict, List, Optional, Sequence, Tuple

SCHEMES_REGISTRY_VERSION = "2026.12.30-v1"
SCHEMES_LAST_CHECKED_DATE = "2026-12-30"

SCHEME_MATCH_DISCLAIMER = (
    "Never guarantees eligibility or approval; verify directly with implementing agency."
)
SCHEME_MATCH_DISCLAIMER_HI = (
    "यह पात्रता या स्वीकृति की गारंटी नहीं देता; लागू करने वाली एजेंसी से सीधे सत्यापित करें।"
)

VALID_VERIFICATION_STATUSES = frozenset(
    {"verified_active", "verification_required", "expired_inactive"}
)
VALID_ASSISTANCE_TYPES = frozenset(
    {
        "grant",
        "capital_subsidy",
        "interest_subvention",
        "concessional_debt",
        "audit_support",
    }
)
VALID_MSME_SIZES = frozenset({"micro", "small", "medium"})
VALID_DISBURSEMENT_TIMINGS = frozenset(
    {"upfront", "reimbursement", "annual_subvention"}
)

_Q2 = Decimal("0.01")
_Q4 = Decimal("0.0001")
_ZERO = Decimal("0")
_ONE = Decimal("1")
_TWELVE = Decimal("12")
_HUNDRED = Decimal("100")
_TWELVE_HUNDRED = Decimal("1200")


class FinancingValidationError(ValueError):
    """Raised when financing simulator or matcher inputs violate invariants (HTTP 422)."""


def _q2(value: Decimal) -> Decimal:
    return value.quantize(_Q2, rounding=ROUND_HALF_UP)


def _q4(value: Decimal) -> Decimal:
    return value.quantize(_Q4, rounding=ROUND_HALF_UP)


def _to_decimal(
    value: Any,
    field_name: str,
    *,
    allow_none: bool = False,
    min_value: Optional[Decimal] = None,
    max_value: Optional[Decimal] = None,
) -> Optional[Decimal]:
    if value is None:
        if allow_none:
            return None
        raise FinancingValidationError(f"{field_name} is required.")
    if isinstance(value, bool):
        raise FinancingValidationError(f"{field_name} must be a numeric value, not boolean.")
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise FinancingValidationError(f"{field_name} must be a valid number.") from exc
    if not dec.is_finite():
        raise FinancingValidationError(f"{field_name} must be finite (no NaN or Infinity).")
    if min_value is not None and dec < min_value:
        raise FinancingValidationError(f"{field_name} must be >= {min_value}.")
    if max_value is not None and dec > max_value:
        raise FinancingValidationError(f"{field_name} must be <= {max_value}.")
    return dec


def _to_positive_int(
    value: Any,
    field_name: str,
    *,
    allow_none: bool = False,
    min_value: int = 1,
    max_value: Optional[int] = None,
) -> Optional[int]:
    if value is None:
        if allow_none:
            return None
        raise FinancingValidationError(f"{field_name} is required.")
    if isinstance(value, bool):
        raise FinancingValidationError(f"{field_name} must be an integer, not boolean.")
    if isinstance(value, float):
        if not value.is_integer():
            raise FinancingValidationError(f"{field_name} must be an integer.")
        ival = int(value)
    elif isinstance(value, Decimal):
        if not value.is_finite() or value != value.to_integral_value():
            raise FinancingValidationError(f"{field_name} must be an integer.")
        ival = int(value)
    elif isinstance(value, int):
        ival = value
    elif isinstance(value, str):
        stripped = value.strip()
        if not stripped or any(ch in stripped for ch in (".", "e", "E")):
            raise FinancingValidationError(f"{field_name} must be an integer.")
        try:
            ival = int(stripped)
        except ValueError as exc:
            raise FinancingValidationError(f"{field_name} must be an integer.") from exc
    else:
        raise FinancingValidationError(f"{field_name} must be an integer.")
    if ival < min_value:
        raise FinancingValidationError(f"{field_name} must be >= {min_value}.")
    if max_value is not None and ival > max_value:
        raise FinancingValidationError(f"{field_name} must be <= {max_value}.")
    return ival


def _parse_reference_date(reference_date: Optional[date | str]) -> date:
    if reference_date is None:
        return date.today()
    if isinstance(reference_date, date):
        return reference_date
    try:
        return date.fromisoformat(str(reference_date).strip())
    except ValueError as exc:
        raise FinancingValidationError(
            "reference_date must be an ISO YYYY-MM-DD date."
        ) from exc


# ---------------------------------------------------------------------------
# Sector & technology normalization maps (strict, never guesses unknown values)
# ---------------------------------------------------------------------------

_SECTOR_ALIASES: Dict[str, str] = {
    "brass": "brass",
    "brick": "bricks",
    "bricks": "bricks",
    "brick kiln": "bricks",
    "ceramic": "ceramics",
    "ceramics": "ceramics",
    "chemical": "chemicals",
    "chemicals": "chemicals",
    "fishery": "fisheries",
    "fisheries": "fisheries",
    "food": "food_processing",
    "food processing": "food_processing",
    "food_processing": "food_processing",
    "forging": "forging",
    "forge": "forging",
    "foundry": "foundry",
    "casting": "foundry",
    "glass": "glass_refractory",
    "refractory": "glass_refractory",
    "glass & refractory": "glass_refractory",
    "glass_refractory": "glass_refractory",
    "leather": "leather",
    "tannery": "leather",
    "paper": "paper",
    "pulp & paper": "paper",
    "pharma": "pharmaceutical",
    "pharmaceutical": "pharmaceutical",
    "pharmaceuticals": "pharmaceutical",
    "steel": "steel_rerolling",
    "steel re-rolling": "steel_rerolling",
    "steel rerolling": "steel_rerolling",
    "steel_rerolling": "steel_rerolling",
    "textile": "textiles",
    "textiles": "textiles",
    "garment": "textiles",
    "plastic": "plastic_waste",
    "plastic waste": "plastic_waste",
    "plastic_waste": "plastic_waste",
    "rubber": "rubber_recycling",
    "rubber_recycling": "rubber_recycling",
    "e-waste": "e_waste",
    "ewaste": "e_waste",
    "e_waste": "e_waste",
    "electronic waste": "e_waste",
    "municipal waste": "municipal_waste",
    "solid waste": "municipal_waste",
    "waste management": "municipal_waste",
    "municipal_waste": "municipal_waste",
    "cbg": "compressed_biogas",
    "biogas": "compressed_biogas",
    "compressed biogas": "compressed_biogas",
    "compressed_biogas": "compressed_biogas",
    "li-ion": "li_ion_battery_recycling",
    "battery recycling": "li_ion_battery_recycling",
    "lithium-ion": "li_ion_battery_recycling",
    "li_ion_battery_recycling": "li_ion_battery_recycling",
    "elv": "end_of_life_vehicles",
    "end-of-life vehicles": "end_of_life_vehicles",
    "end_of_life_vehicles": "end_of_life_vehicles",
    "scrap metal": "scrap_metal",
    "metal recycling": "scrap_metal",
    "scrap_metal": "scrap_metal",
    "solar panel recycling": "solar_panel_recycling",
    "solar_panel_recycling": "solar_panel_recycling",
    "gypsum": "gypsum_waste",
    "gypsum_waste": "gypsum_waste",
    "hazardous waste": "industrial_hazardous_used_oil",
    "used oil": "industrial_hazardous_used_oil",
    "industrial_hazardous_used_oil": "industrial_hazardous_used_oil",
    "manufacturing": "manufacturing_general",
    "manufacturing_general": "manufacturing_general",
    "services": "services_general",
    "service": "services_general",
    "services_general": "services_general",
}

_TECH_ALIASES: Dict[str, str] = {
    "energy efficiency": "energy_efficiency",
    "energy_efficiency": "energy_efficiency",
    "ee": "energy_efficiency",
    "vfd": "energy_efficiency",
    "motor": "energy_efficiency",
    "compressor": "energy_efficiency",
    "lighting": "energy_efficiency",
    "led": "energy_efficiency",
    "heat recovery": "energy_efficiency",
    "waste heat recovery": "energy_efficiency",
    "furnace": "energy_efficiency",
    "boiler": "energy_efficiency",
    "renewable": "renewable_energy",
    "renewable energy": "renewable_energy",
    "renewable_energy": "renewable_energy",
    "solar": "renewable_energy",
    "rooftop solar": "renewable_energy",
    "wind": "renewable_energy",
    "biogas": "compressed_biogas",
    "cbg": "compressed_biogas",
    "compressed biogas": "compressed_biogas",
    "compressed_biogas": "compressed_biogas",
    "waste": "waste_management",
    "waste management": "waste_management",
    "waste_management": "waste_management",
    "waste_to_energy": "waste_management",
    "recycling": "circular_economy",
    "circular economy": "circular_economy",
    "circular_economy": "circular_economy",
    "circular": "circular_economy",
    "scrap": "circular_economy",
    "ev": "clean_transport_ev",
    "electric vehicle": "clean_transport_ev",
    "ev charging": "clean_transport_ev",
    "clean transport": "clean_transport_ev",
    "clean_transport_ev": "clean_transport_ev",
    "water": "water_wastewater",
    "wastewater": "water_wastewater",
    "water_wastewater": "water_wastewater",
    "etp": "water_wastewater",
    "stp": "water_wastewater",
    "pollution control": "pollution_control",
    "pollution_control": "pollution_control",
    "green building": "green_building",
    "green_building": "green_building",
    "machinery": "machinery_upgradation",
    "equipment": "machinery_upgradation",
    "machinery_upgradation": "machinery_upgradation",
    "certification": "certification_audit",
    "audit": "certification_audit",
    "zed": "certification_audit",
    "certification_audit": "certification_audit",
}

_ADEETIE_SECTORS = [
    "brass",
    "bricks",
    "ceramics",
    "chemicals",
    "fisheries",
    "food_processing",
    "forging",
    "foundry",
    "glass_refractory",
    "leather",
    "paper",
    "pharmaceutical",
    "steel_rerolling",
    "textiles",
]

_MSE_SPICE_SECTORS = [
    "plastic_waste",
    "rubber_recycling",
    "e_waste",
    "municipal_waste",
    "compressed_biogas",
    "li_ion_battery_recycling",
    "end_of_life_vehicles",
    "scrap_metal",
    "solar_panel_recycling",
    "gypsum_waste",
    "industrial_hazardous_used_oil",
]


def _normalize_token(raw: Optional[str], alias_map: Dict[str, str]) -> Optional[str]:
    if raw is None:
        return None
    cleaned = " ".join(str(raw).strip().lower().split())
    if not cleaned:
        return None
    if cleaned in alias_map:
        return alias_map[cleaned]
    return cleaned.replace(" ", "_").replace("-", "_")


# ---------------------------------------------------------------------------
# Versioned Local Registry — ONLY verbatim URLs returned by official searches
# Excluded after check: "PRASHAST" (NCERT/Ministry of Education disability
# screening tool, NOT a SIDBI MSME green financing scheme).
# ---------------------------------------------------------------------------

SCHEMES_REGISTRY: Tuple[Dict[str, Any], ...] = (
    {
        "code": "BEE_ADEETIE",
        "name": "ADEETIE — Assistance in Deploying Energy Efficient Technologies in Industries & Establishments",
        "short_name": "BEE ADEETIE",
        "authority": "Ministry of Power, Government of India / Bureau of Energy Efficiency (BEE)",
        "sources": [
            {
                "title": "ADEETIE Official Portal (Bureau of Energy Efficiency)",
                "source_url": "https://adeetie.beeindia.gov.in/",
                "published_date": "2025-07-15",
                "notes": "Official portal cited in Ministry of Power / PIB rollout release (Panipat, Haryana).",
            },
            {
                "title": "Bureau of Energy Efficiency (BEE) Official Website",
                "source_url": "https://www.beeindia.gov.in/",
                "published_date": None,
                "notes": "Implementing agency portal for 14 energy-intensive sectors and operational updates.",
            },
            {
                "title": "PIB Press Release — National Rollout of ADEETIE Scheme",
                "source_url": None,
                "published_date": "2025-07-15",
                "notes": "Direct PIB article URL not captured verbatim in search redirect; verify press release on pib.gov.in.",
            },
        ],
        "application_url": "https://adeetie.beeindia.gov.in/",
        "effective_date": "2025-07-15",
        "expiry_date": "2028-03-31",
        "last_checked_date": SCHEMES_LAST_CHECKED_DATE,
        "verification_status": "verified_active",
        "verification_notes": (
            "Active implementation period FY 2025-26 to FY 2027-28. Exact inclusion in the "
            "60 initial identified industrial clusters, participating banks/FIs list, and "
            "loan-level energy audit/MRV rules MUST be verified directly on adeetie.beeindia.gov.in. "
            "Note: PIB updates also cite committed liabilities managed through 2030-31."
        ),
        "eligible_sectors": _ADEETIE_SECTORS,
        "eligible_sectors_display": (
            "14 energy-intensive sectors: Brass, Bricks, Ceramics, Chemicals, Fisheries, "
            "Food Processing, Forging, Foundry, Glass & Refractory, Leather, Paper, "
            "Pharmaceutical, Steel Re-Rolling, Textiles."
        ),
        "msme_size_tiers": ["micro", "small", "medium"],
        "geography": "india_national",
        "clusters": [],
        "cluster_restricted": True,
        "clusters_note": "Initial rollout covers 60 identified industrial clusters across 14 sectors; full cluster list requires verification on adeetie.beeindia.gov.in.",
        "technology_restrictions": ["energy_efficiency"],
        "technology_restrictions_display": (
            "Energy-efficient technology upgrades delivering at least 10% verifiable energy savings "
            "sustained during tracking period."
        ),
        "brownfield_only": False,
        "limits": {
            "total_outlay_crore": "1000",
            "interest_subvention_budget_crore": "875",
            "min_loan_inr": "1000000",
            "max_loan_inr": "150000000",
            "max_debt_share_pct": "75",
            "interest_subvention_pct_micro_small": "5",
            "interest_subvention_pct_medium": "3",
            "interest_subvention_max_years": 3,
            "min_net_interest_rate_floor_pct": "2",
            "audit_support_cap_inr": "100000",
            "min_energy_savings_pct": "10",
            "mrv_cost_borne_by": "BEE",
        },
        "assistance_types": ["interest_subvention", "audit_support"],
        "summary_en": (
            "BEE Central Sector scheme offering 5% p.a. (Micro & Small) or 3% p.a. (Medium) "
            "interest subvention for up to 3 years (2% net rate floor) on eligible loans of "
            "INR 10 lakh to INR 15 crore (up to 75% debt share), plus up to INR 1 lakh "
            "reimbursement for IGEA/DPR preparation after loan sanction."
        ),
        "summary_hi": (
            "बीईई (BEE) की केंद्रीय क्षेत्र योजना: पात्र ₹10 लाख से ₹15 करोड़ के ऋण (अधिकतम 75% ऋण हिस्सा) पर "
            "3 वर्षों तक सूक्ष्म व लघु उद्यमों को 5% और मध्यम उद्यमों को 3% वार्षिक ब्याज सब्सिडी (न्यूनतम 2% शुद्ध ब्याज दर सीमा), "
            "तथा ऋण स्वीकृति पर IGEA/DPR हेतु ₹1 लाख तक की प्रतिपूर्ति।"
        ),
        "required_paperwork": [
            "Udyam Registration Certificate",
            "Expression of Interest (EoI) on adeetie.beeindia.gov.in",
            "Investment Grade Energy Audit (IGEA) by Certified Energy Auditor/Manager",
            "Bankable Detailed Project Report (DPR) showing >= 10% energy savings",
            "Term loan sanction from participating Bank / Financial Institution",
            "Declaration of non-NPA status and no overlapping refinancing scheme claim",
        ],
        "exclusions": [
            "Projects implemented prior to scheme approval",
            "Units receiving benefits under overlapping refinancing schemes",
            "Loan accounts classified as Non-Performing Assets (NPAs)",
            "Units outside designated clusters/sectors",
        ],
        "criteria": [
            {
                "id": "adeetie_size",
                "field": "msme_size",
                "description_en": "Udyam-registered Micro, Small, or Medium enterprise.",
                "description_hi": "उद्यम-पंजीकृत सूक्ष्म, लघु या मध्यम उद्यम।",
            },
            {
                "id": "adeetie_sector",
                "field": "sector",
                "description_en": "Operates in one of BEE's 14 designated energy-intensive sectors.",
                "description_hi": "बीईई के 14 चिन्हित ऊर्जा-गहन क्षेत्रों में से किसी एक में संचालित।",
            },
            {
                "id": "adeetie_cluster",
                "field": "cluster",
                "description_en": "Located in an identified ADEETIE industrial cluster (verify 60-cluster list on portal).",
                "description_hi": "चिन्हित ADEETIE औद्योगिक क्लस्टर में स्थित (पोर्टल पर 60-क्लस्टर सूची सत्यापित करें)।",
            },
            {
                "id": "adeetie_tech",
                "field": "technology_category",
                "description_en": "Energy-efficient technology upgrade targeting >= 10% verifiable energy savings.",
                "description_hi": "कम से कम 10% सत्यापित ऊर्जा बचत वाली ऊर्जा-दक्ष तकनीक उन्नयन।",
            },
            {
                "id": "adeetie_cost",
                "field": "project_cost_inr",
                "description_en": "Eligible loan amount between INR 10 lakh and INR 15 crore (debt up to 75% of project cost).",
                "description_hi": "पात्र ऋण राशि ₹10 लाख से ₹15 करोड़ के बीच (परियोजना लागत का अधिकतम 75% ऋण)।",
            },
            {
                "id": "adeetie_loan_overlap",
                "field": "existing_loan_flag",
                "description_en": "No overlapping refinancing scheme claim and account is not an NPA.",
                "description_hi": "कोई ओवरलैपिंग रिफाइनेंस योजना दावा नहीं और खाता NPA नहीं है।",
            },
        ],
    },
    {
        "code": "MSE_GIFT",
        "name": "MSE-GIFT — MSE Green Investment and Financing for Transformation",
        "short_name": "MSE-GIFT",
        "authority": "Ministry of MSME (MoMSME), GoI (RAMP sub-scheme); implemented by SIDBI",
        "sources": [
            {
                "title": "SIDBI MSE-GIFT operating circular",
                "source_url": "https://ramp.msme.gov.in/ramp/pdf-documents/scheme-guidelines/MSE-GIFT-Circular.pdf",
                "published_date": "2024-05-08",
                "notes": "The published circular gives 31 March 2026 as the original loan sanction cutoff.",
            },
            {
                "title": "Green MSME Portal",
                "source_url": "https://green.msme.gov.in",
                "published_date": None,
                "notes": "Digital portal for RAMP green sub-schemes (check live intake status).",
            },
            {
                "title": "SIDBI Official Website",
                "source_url": "https://www.sidbi.in",
                "published_date": None,
                "notes": "Implementing agency for MSE-GIFT interest subvention and risk-sharing facility.",
            },
            {
                "title": "PIB Press Release — Launch of RAMP Sub-Schemes",
                "source_url": None,
                "published_date": "2023-12-20",
                "notes": "Total outlay INR 478 crore (INR 350 cr subvention, INR 125 cr risk sharing, INR 3 cr IEC). Verbatim PIB URL not captured.",
            },
        ],
        "application_url": "https://green.msme.gov.in",
        "effective_date": "2023-12-20",
        "expiry_date": "2026-03-31",
        "last_checked_date": SCHEMES_LAST_CHECKED_DATE,
        "verification_status": "verification_required",
        "verification_notes": (
            "The published operating circular lists 31 March 2026. Confirm any later "
            "sanction window, funding availability, and eligible equipment with SIDBI "
            "or a participating lender before relying on this scheme."
        ),
        "eligible_sectors": ["all"],
        "eligible_sectors_display": (
            "Udyam-registered Micro and Small Enterprises across manufacturing and service sectors "
            "investing in eligible green/clean technologies."
        ),
        "msme_size_tiers": ["micro", "small"],
        "geography": "india_national",
        "clusters": [],
        "cluster_restricted": False,
        "clusters_note": "No cluster restriction specified in published scheme overview.",
        "technology_restrictions": [
            "renewable_energy",
            "energy_efficiency",
            "waste_management",
            "circular_economy",
            "compressed_biogas",
            "clean_transport_ev",
            "water_wastewater",
            "pollution_control",
            "green_building",
        ],
        "technology_restrictions_display": (
            "Renewable energy (solar, wind, biogas), energy efficiency, green buildings, "
            "waste management/recycling/CBG/e-waste, clean EV transport & charging, "
            "water/wastewater and pollution control."
        ),
        "brownfield_only": False,
        "limits": {
            "total_outlay_crore": "478",
            "interest_subvention_budget_crore": "350",
            "risk_sharing_budget_crore": "125",
            "iec_budget_crore": "3",
            "max_loan_inr": "20000000",
            "interest_subvention_pct": "2",
            "interest_subvention_max_years": 5,
            "risk_sharing_guarantee_pct": "75",
        },
        "assistance_types": ["interest_subvention", "concessional_debt"],
        "summary_en": (
            "MoMSME RAMP sub-scheme implemented by SIDBI providing 2% p.a. interest subvention "
            "for up to 5 years on eligible term loans up to INR 2 crore, alongside a 75% "
            "risk-sharing credit guarantee facility for participating lenders (MLIs)."
        ),
        "summary_hi": (
            "सिडबी द्वारा संचालित MoMSME RAMP उप-योजना: ₹2 करोड़ तक के पात्र सावधि ऋण पर अधिकतम 5 वर्षों के लिए "
            "2% वार्षिक ब्याज सब्सिडी तथा ऋणदाताओं (MLIs) हेतु 75% जोखिम-साझाकरण गारंटी सुविधा।"
        ),
        "required_paperwork": [
            "Udyam Registration Certificate (Micro or Small Enterprise)",
            "Project proposal / green technology vendor quotation aligned with eligible list",
            "Term loan application via participating MLI / Green MSME / JanSamarth channel",
            "Non-duplication declaration (not claiming MSE-SPICE for same project component)",
        ],
        "exclusions": [
            "Medium enterprises (MSE-GIFT covers Micro & Small Enterprises only)",
            "Dual-claiming overlapping benefits under MSE-SPICE for the same project component",
        ],
        "criteria": [
            {
                "id": "gift_size",
                "field": "msme_size",
                "description_en": "Udyam-registered Micro or Small Enterprise (Medium excluded).",
                "description_hi": "उद्यम-पंजीकृत सूक्ष्म या लघु उद्यम (मध्यम उद्यम पात्र नहीं)।",
            },
            {
                "id": "gift_tech",
                "field": "technology_category",
                "description_en": "Green investment (renewable energy, energy efficiency, waste/circular, EV, water, pollution control, green building).",
                "description_hi": "हरित निवेश (नवीकरणीय ऊर्जा, ऊर्जा दक्षता, अपशिष्ट/सर्कुलर, ईवी, जल, प्रदूषण नियंत्रण, ग्रीन बिल्डिंग)।",
            },
            {
                "id": "gift_cost",
                "field": "project_cost_inr",
                "description_en": "Interest subvention applies on eligible term loans up to INR 2 crore.",
                "description_hi": "ब्याज सब्सिडी ₹2 करोड़ तक के पात्र सावधि ऋण पर लागू है।",
            },
            {
                "id": "gift_overlap",
                "field": "existing_loan_flag",
                "description_en": "Must not dual-claim MSE-SPICE benefits for the same project component.",
                "description_hi": "एक ही परियोजना घटक के लिए MSE-SPICE का दोहरा दावा नहीं किया जा सकता।",
            },
        ],
    },
    {
        "code": "MSE_SPICE",
        "name": "MSE-SPICE — MSE Scheme for Promotion and Investment in Circular Economy",
        "short_name": "MSE-SPICE",
        "authority": "Ministry of MSME (MoMSME), GoI (RAMP sub-scheme); implemented by SIDBI",
        "sources": [
            {
                "title": "Ministry of MSME Portal",
                "source_url": "https://msme.gov.in",
                "published_date": None,
                "notes": "Credit-linked capital subsidy 25% of eligible plant & machinery capped at INR 12.5 lakh.",
            },
            {
                "title": "Green MSME Portal",
                "source_url": "https://green.msme.gov.in",
                "published_date": None,
                "notes": "Verify live scheme window and EPR requirements before applying.",
            },
            {
                "title": "SIDBI Official Website",
                "source_url": "https://www.sidbi.in",
                "published_date": None,
                "notes": "Implementing agency; brownfield projects only, 11 circular economy sectors.",
            },
            {
                "title": "PIB Press Release — Launch of MSE-SPICE (RAMP Sub-Scheme)",
                "source_url": None,
                "published_date": "2023-12-20",
                "notes": "Outlay INR 472.5 crore (FY 2023-24 to FY 2026-27). Verbatim PIB URL not captured.",
            },
        ],
        "application_url": "https://green.msme.gov.in",
        "effective_date": "2023-12-20",
        "expiry_date": "2027-03-31",
        "last_checked_date": SCHEMES_LAST_CHECKED_DATE,
        "verification_status": "verified_active",
        "verification_notes": (
            "4-year window FY 2023-24 to FY 2026-27 (closing 2027-03-31). Verify remaining "
            "budgetary allocation, extension orders, eligible plant & machinery valuation "
            "(INR 50 lakh admissible benchmark vs larger projects capped at INR 12.5 lakh), "
            "and EPR compliance rules on green.msme.gov.in."
        ),
        "eligible_sectors": _MSE_SPICE_SECTORS,
        "eligible_sectors_display": (
            "11 circular economy sectors: Plastic waste, Rubber, E-waste, Municipal solid/liquid waste, "
            "Compressed Biogas (CBG), Lithium-ion batteries, End-of-Life Vehicles (ELVs), Scrap metal, "
            "Solar panels recycling, Gypsum, Toxic/hazardous industrial waste & used oil."
        ),
        "msme_size_tiers": ["micro", "small"],
        "geography": "india_national",
        "clusters": [],
        "cluster_restricted": False,
        "clusters_note": "No cluster restriction specified in published scheme overview.",
        "technology_restrictions": [
            "circular_economy",
            "waste_management",
            "compressed_biogas",
        ],
        "technology_restrictions_display": (
            "Brownfield plant & machinery upgrades for circular economy, recycling, CBG, "
            "or waste recovery across 11 notified sectors (greenfield projects excluded)."
        ),
        "brownfield_only": True,
        "limits": {
            "total_outlay_crore": "472.5",
            "capital_subsidy_budget_crore": "450",
            "capital_subsidy_pct": "25",
            "capital_subsidy_cap_inr": "1250000",
            "standard_admissible_cost_benchmark_inr": "5000000",
        },
        "assistance_types": ["capital_subsidy"],
        "summary_en": (
            "MoMSME RAMP sub-scheme offering a 25% credit-linked capital subsidy on eligible "
            "plant & machinery (capped at INR 12.5 lakh per project) for brownfield circular "
            "economy upgrades by Micro and Small Enterprises across 11 designated sectors."
        ),
        "summary_hi": (
            "MoMSME RAMP उप-योजना: 11 चिन्हित सर्कुलर इकोनॉमी क्षेत्रों में मौजूदा (ब्राउनफील्ड) सूक्ष्म व लघु उद्यमों को "
            "पात्र प्लांट और मशीनरी लागत पर 25% क्रेडिट-लिंक्ड पूंजीगत सब्सिडी (अधिकतम ₹12.5 लाख प्रति परियोजना)।"
        ),
        "required_paperwork": [
            "Udyam Registration Certificate (existing brownfield Micro or Small Enterprise)",
            "Eligible plant & machinery quotations / invoices",
            "Extended Producer Responsibility (EPR) and waste-recycling compliance records",
            "Institutional term loan sanction documentation",
            "Non-duplication declaration (no overlapping MSE-GIFT claim on same component)",
        ],
        "exclusions": [
            "Greenfield projects (new units starting from scratch are ineligible)",
            "Medium enterprises (Micro & Small Enterprises only)",
            "Dual-claiming overlapping benefits under MSE-GIFT for the same project component",
        ],
        "criteria": [
            {
                "id": "spice_size",
                "field": "msme_size",
                "description_en": "Udyam-registered Micro or Small Enterprise (Medium excluded).",
                "description_hi": "उद्यम-पंजीकृत सूक्ष्म या लघु उद्यम (मध्यम उद्यम पात्र नहीं)।",
            },
            {
                "id": "spice_sector",
                "field": "sector",
                "description_en": "Falls within one of the 11 notified circular economy sectors.",
                "description_hi": "11 अधिसूचित सर्कुलर इकोनॉमी क्षेत्रों में से किसी एक से संबंधित।",
            },
            {
                "id": "spice_tech",
                "field": "technology_category",
                "description_en": "Brownfield circular economy / recycling / CBG / waste management machinery upgrade.",
                "description_hi": "ब्राउनफील्ड सर्कुलर इकोनॉमी / रीसाइक्लिंग / सीबीजी / अपशिष्ट प्रबंधन मशीनरी उन्नयन।",
            },
            {
                "id": "spice_overlap",
                "field": "existing_loan_flag",
                "description_en": "No dual-claim under MSE-GIFT for the same project component.",
                "description_hi": "उसी परियोजना घटक हेतु MSE-GIFT के अंतर्गत दोहरा दावा नहीं।",
            },
        ],
    },
    {
        "code": "MSME_ZED",
        "name": "MSME Sustainable (ZED) Certification Scheme",
        "short_name": "MSME ZED",
        "authority": "Ministry of MSME (MoMSME), Government of India",
        "sources": [
            {
                "title": "MSME Sustainable (ZED) Official Portal",
                "source_url": "https://zed.msme.gov.in",
                "published_date": None,
                "notes": "Official portal for free registration, ZED Pledge, Bronze/Silver/Gold certification, and subsidies.",
            },
            {
                "title": "Ministry of MSME Official Website",
                "source_url": "https://msme.gov.in",
                "published_date": None,
                "notes": "Published subsidy tiers (80%/60%/50%, 100% women, +10% SC/ST & special regions, +5% cluster), ₹10,000 joining reward, ₹2 lakh handholding, ₹3 lakh Zero Effect tech support.",
            },
        ],
        "application_url": "https://zed.msme.gov.in",
        "effective_date": None,
        "expiry_date": None,
        "last_checked_date": SCHEMES_LAST_CHECKED_DATE,
        "verification_status": "verified_active",
        "verification_notes": (
            "Portal and core subsidy tiers (Micro 80%, Small 60%, Medium 50%, Women 100%, "
            "additional 10% SC/ST or special regions, additional 5% SFURTI/MSE-CDP cluster, "
            "INR 10,000 joining reward, up to INR 2 lakh handholding, up to INR 3 lakh Zero Effect "
            "technology upgradation post-Bronze) are verified on msme.gov.in / zed.msme.gov.in. "
            "HOWEVER, base fee schedule revision (Addendum-2: INR 8,000/32,000/72,000 vs 2022 "
            "INR 10,000/40,000/90,000) and service-sector eligibility for Zero Effect tech "
            "upgradation MUST be verified directly on zed.msme.gov.in before budgeting."
        ),
        "eligible_sectors": ["all"],
        "eligible_sectors_display": (
            "All Udyam-registered manufacturing and service enterprises (verify manufacturing-only "
            "conditions for specific Zero Effect technology upgradation grants)."
        ),
        "msme_size_tiers": ["micro", "small", "medium"],
        "geography": "india_national",
        "clusters": [],
        "cluster_restricted": False,
        "clusters_note": "Units inside SFURTI or MSE-CDP clusters may qualify for an additional 5% certification subsidy.",
        "technology_restrictions": [
            "certification_audit",
            "energy_efficiency",
            "pollution_control",
            "waste_management",
        ],
        "technology_restrictions_display": (
            "ZED certification (Bronze/Silver/Gold), handholding consultancy, and post-Bronze "
            "Zero Effect solutions (pollution control, energy efficiency, waste management)."
        ),
        "brownfield_only": False,
        "limits": {
            "certification_subsidy_pct_micro": "80",
            "certification_subsidy_pct_small": "60",
            "certification_subsidy_pct_medium": "50",
            "certification_subsidy_pct_women_owned": "100",
            "additional_subsidy_sc_st_special_region_pct": "10",
            "additional_subsidy_cluster_pct": "5",
            "joining_reward_inr": "10000",
            "handholding_support_cap_inr": "200000",
            "zero_effect_tech_upgradation_cap_inr": "300000",
            "base_fee_note": "Verification required: 2022 fees INR 10k/40k/90k; Addendum-2 cited as INR 8k/32k/72k.",
        },
        "assistance_types": ["capital_subsidy", "grant", "audit_support"],
        "summary_en": (
            "Free registration & ZED Pledge with INR 10,000 joining reward and certification fee "
            "subsidy of 80% (Micro), 60% (Small), 50% (Medium), or 100% (women-owned MSMEs). "
            "Bronze certification unlocks up to INR 2 lakh handholding and up to INR 3 lakh "
            "assistance for Zero Effect clean-technology upgradation."
        ),
        "summary_hi": (
            "निःशुल्क पंजीकरण व ZED प्रतिज्ञा के साथ ₹10,000 जॉइनिंग रिवॉर्ड और प्रमाणन शुल्क पर सूक्ष्म 80%, "
            "लघु 60%, मध्यम 50% तथा महिला-स्वामित्व वाले MSME के लिए 100% सब्सिडी। ब्रॉन्ज प्रमाणन के बाद "
            "₹2 लाख तक हैंडहोल्डिंग और जीरो इफेक्ट तकनीक उन्नयन हेतु ₹3 लाख तक की सहायता।"
        ),
        "required_paperwork": [
            "Udyam Registration Certificate",
            "Online ZED Pledge on zed.msme.gov.in (free)",
            "Assessment documentation for Bronze / Silver / Gold level",
            "Category proof if claiming women-owned / SC-ST / special-region / cluster subsidy",
            "Empanelled consultant invoice for handholding / Zero Effect upgrade claims",
        ],
        "exclusions": [
            "Do not pay third-party fees for portal registration (official registration is free)",
            "Zero Effect tech upgradation & handholding require prior ZED Bronze certification",
        ],
        "criteria": [
            {
                "id": "zed_size",
                "field": "msme_size",
                "description_en": "Udyam-registered Micro, Small, or Medium enterprise.",
                "description_hi": "उद्यम-पंजीकृत सूक्ष्म, लघु या मध्यम उद्यम।",
            },
            {
                "id": "zed_certified_link",
                "field": "zed_certified",
                "description_en": "Bronze ZED certification unlocks INR 2 lakh handholding and INR 3 lakh Zero Effect upgrade support.",
                "description_hi": "ब्रॉन्ज ZED प्रमाणन के बाद ₹2 लाख हैंडहोल्डिंग और ₹3 लाख जीरो इफेक्ट सहायता खुलती है।",
            },
        ],
    },
    {
        "code": "SIDBI_4E",
        "name": "SIDBI 4E — End-to-End Energy Efficiency Scheme",
        "short_name": "SIDBI 4E",
        "authority": "Small Industries Development Bank of India (SIDBI)",
        "sources": [
            {
                "title": "SIDBI Official Website (4E Scheme Overview)",
                "source_url": "https://www.sidbi.in",
                "published_date": None,
                "notes": "Confirms programme scope (existing MSMEs >= 3 years operation, cash profits last 2 years, DPR/Energy Audit based). Exact live caps/rates require direct SIDBI circular verification.",
            },
        ],
        "application_url": "https://www.sidbi.in",
        "effective_date": None,
        "expiry_date": None,
        "last_checked_date": SCHEMES_LAST_CHECKED_DATE,
        "verification_status": "verification_required",
        "verification_notes": (
            "Core programme verified on sidbi.in, but exact current loan limits "
            "(secondary mirrors cite INR 10 lakh to INR 1.5 crore, up to 90% cost), "
            "tenure tiers (36/60/84 months), and risk-based interest rates (8.5%-10% indicative) "
            "could NOT be confirmed verbatim from a dated current SIDBI tariff circular. "
            "Verify live terms and credit line availability directly with SIDBI."
        ),
        "eligible_sectors": ["all"],
        "eligible_sectors_display": "Existing manufacturing or service MSMEs implementing energy efficiency / RE measures.",
        "msme_size_tiers": ["micro", "small", "medium"],
        "geography": "india_national",
        "clusters": [],
        "cluster_restricted": False,
        "clusters_note": "No cluster restriction published; requires >= 3 years vintage and cash profit track record.",
        "technology_restrictions": ["energy_efficiency", "renewable_energy"],
        "technology_restrictions_display": (
            "Energy-efficiency equipment upgrades, installation, civil works, commissioning, "
            "and renewable energy measures backed by DPR or Energy Audit Report."
        ),
        "brownfield_only": True,
        "limits": {
            "min_loan_inr": None,
            "max_loan_inr": None,
            "max_debt_share_pct": None,
            "unverified_secondary_note": (
                "Unverified secondary brochure references cite INR 10 lakh–1.5 crore loan, "
                "up to 90% project cost, 36–60 month tenure (variants up to 84 months); confirm directly with SIDBI."
            ),
        },
        "assistance_types": ["concessional_debt"],
        "summary_en": (
            "SIDBI term loan facility for existing MSMEs (>= 3 years operation, cash profits "
            "in last 2 years) funding energy efficiency and renewable energy projects backed "
            "by an Energy Audit Report or DPR. Current caps and rates require SIDBI verification."
        ),
        "summary_hi": (
            "मौजूदा MSME (कम से कम 3 वर्ष से संचालित, पिछले 2 वर्षों में नकद लाभ) के लिए ऊर्जा दक्षता और "
            "नवीकरणीय ऊर्जा परियोजनाओं हेतु सिडबी सावधि ऋण सुविधा। वर्तमान सीमा और ब्याज दर सिडबी से सत्यापित करें।"
        ),
        "required_paperwork": [
            "Udyam Registration Certificate",
            "Last 3 years audited financials proving >= 3 years operation & 2 years cash profits",
            "Detailed Project Report (DPR) or Energy Audit Report",
            "Equipment vendor quotations and KYC/banking statements",
        ],
        "exclusions": [
            "New/greenfield enterprises without 3 years operational track record",
            "Terms cannot be relied upon until current SIDBI circular is verified",
        ],
        "criteria": [
            {
                "id": "s4e_size",
                "field": "msme_size",
                "description_en": "Existing Micro, Small, or Medium enterprise (>= 3 yrs operation, 2 yrs cash profit).",
                "description_hi": "मौजूदा सूक्ष्म, लघु या मध्यम उद्यम (कम से कम 3 वर्ष संचालन, 2 वर्ष नकद लाभ)।",
            },
            {
                "id": "s4e_tech",
                "field": "technology_category",
                "description_en": "Energy efficiency or renewable energy capex backed by DPR / Energy Audit.",
                "description_hi": "DPR / एनर्जी ऑडिट समर्थित ऊर्जा दक्षता या नवीकरणीय ऊर्जा कैपेक्स।",
            },
        ],
    },
    {
        "code": "SIDBI_GFS",
        "name": "SIDBI Green Finance Scheme (GFS)",
        "short_name": "SIDBI GFS",
        "authority": "Small Industries Development Bank of India (SIDBI)",
        "sources": [
            {
                "title": "SIDBI Official Website (Green Finance Products)",
                "source_url": "https://www.sidbi.in",
                "published_date": None,
                "notes": "Confirms umbrella green term loan product. Exact ₹50 cr vs ₹100 cr variants, MCLR spread, and moratorium terms require direct SIDBI verification.",
            },
        ],
        "application_url": "https://www.sidbi.in",
        "effective_date": None,
        "expiry_date": None,
        "last_checked_date": SCHEMES_LAST_CHECKED_DATE,
        "verification_status": "verification_required",
        "verification_notes": (
            "Umbrella Green Finance Scheme confirmed on sidbi.in, but exact maximum loan cap "
            "(summaries cite INR 50 crore up to 75% project cost; some pages mention INR 100 crore "
            "for select profiles), MCLR-linked interest rate, and moratorium terms (up to 18 months) "
            "require direct verification from SIDBI's current product sheet."
        ),
        "eligible_sectors": ["all"],
        "eligible_sectors_display": "MSMEs, ESCOs, RESCOs, EPCs, and green value-chain aggregators with MSME linkages.",
        "msme_size_tiers": ["micro", "small", "medium"],
        "geography": "india_national",
        "clusters": [],
        "cluster_restricted": False,
        "clusters_note": "No cluster restriction published.",
        "technology_restrictions": [
            "energy_efficiency",
            "renewable_energy",
            "compressed_biogas",
            "water_wastewater",
            "waste_management",
            "clean_transport_ev",
            "circular_economy",
        ],
        "technology_restrictions_display": (
            "Renewable energy, energy efficiency, CBG, water & wastewater, solid waste management, "
            "e-mobility, and circular economy value-chain investments."
        ),
        "brownfield_only": False,
        "limits": {
            "min_loan_inr": None,
            "max_loan_inr": None,
            "max_debt_share_pct": None,
            "unverified_secondary_note": (
                "Published summaries cite up to INR 50 crore (75% project cost) and up to 10-year "
                "tenure; confirm exact current cap, interest rate, and moratorium directly with SIDBI."
            ),
        },
        "assistance_types": ["concessional_debt"],
        "summary_en": (
            "SIDBI umbrella green term loan facility for larger energy efficiency, renewable energy, "
            "CBG, waste, water, and e-mobility projects. Verify current loan limits, MCLR-linked "
            "interest rate, and bilateral credit-line terms directly with SIDBI."
        ),
        "summary_hi": (
            "बड़ी ऊर्जा दक्षता, नवीकरणीय ऊर्जा, सीबीजी, अपशिष्ट, जल व ई-मोबिलिटी परियोजनाओं के लिए सिडबी की "
            "ग्रीन फाइनेंस सावधि ऋण सुविधा। वर्तमान ऋण सीमा और ब्याज दर सिडबी से सीधे सत्यापित करें।"
        ),
        "required_paperwork": [
            "Udyam Registration (or MSME linkage proof for aggregators/ESCOs)",
            "Detailed Project Report (DPR) with environmental / energy-saving projections",
            "Audited financial statements and collateral / security details",
        ],
        "exclusions": [
            "Exact pricing and cap variants require direct SIDBI verification before modeling as confirmed",
        ],
        "criteria": [
            {
                "id": "gfs_size",
                "field": "msme_size",
                "description_en": "MSME or green value-chain service provider with MSME linkages.",
                "description_hi": "MSME या MSME लिंकेज वाला ग्रीन वैल्यू-चेन सेवा प्रदाता।",
            },
            {
                "id": "gfs_tech",
                "field": "technology_category",
                "description_en": "Renewable energy, energy efficiency, CBG, water/waste, circular economy, or e-mobility project.",
                "description_hi": "नवीकरणीय ऊर्जा, ऊर्जा दक्षता, सीबीजी, जल/अपशिष्ट, सर्कुलर इकोनॉमी या ई-मोबिलिटी परियोजना।",
            },
        ],
    },
    {
        "code": "SIDBI_SPEED",
        "name": "SIDBI SPEED — Scheme for Purchase of Equipment for Enterprise Development",
        "short_name": "SIDBI SPEED",
        "authority": "Small Industries Development Bank of India (SIDBI)",
        "sources": [
            {
                "title": "SIDBI Official Website (SPEED Product Disclosure)",
                "source_url": "https://www.sidbi.in",
                "published_date": None,
                "notes": "General machinery loan (not exclusively green). Exact NTB vs existing caps, FD margin, and rate benchmark require direct SIDBI verification.",
            },
        ],
        "application_url": "https://www.sidbi.in",
        "effective_date": None,
        "expiry_date": None,
        "last_checked_date": SCHEMES_LAST_CHECKED_DATE,
        "verification_status": "verification_required",
        "verification_notes": (
            "General brand-new machinery financing (not specifically green-incentivized). "
            "Verify exact customer-tier loan limits (NTB vs existing borrowers up to INR 15 cr "
            "direct branch framework), FD security margin (~25% cited), tenure (up to 84 months), "
            "and current interest benchmark directly on sidbi.in."
        ),
        "eligible_sectors": ["all"],
        "eligible_sectors_display": "Existing Udyam-registered manufacturing and eligible service MSMEs buying brand-new machinery.",
        "msme_size_tiers": ["micro", "small", "medium"],
        "geography": "india_national",
        "clusters": [],
        "cluster_restricted": False,
        "clusters_note": "No cluster restriction published.",
        "technology_restrictions": ["machinery_upgradation", "energy_efficiency"],
        "technology_restrictions_display": (
            "Brand-new original equipment/machinery from approved OEMs (second-hand / refurbished excluded)."
        ),
        "brownfield_only": True,
        "limits": {
            "min_loan_inr": None,
            "max_loan_inr": None,
            "unverified_secondary_note": (
                "General direct framework cites up to INR 15 crore (NTB capped lower) and up to 84 months "
                "tenure; FD/collateral margin and interest rate require direct SIDBI confirmation."
            ),
        },
        "assistance_types": ["concessional_debt"],
        "summary_en": (
            "SIDBI equipment finance loan for established MSMEs (>= 3 years operations, positive "
            "cash profits) purchasing brand-new machinery (can be used for efficient equipment). "
            "Not a green subsidy; verify live caps, FD margin, and rates directly with SIDBI."
        ),
        "summary_hi": (
            "स्थापित MSME (कम से कम 3 वर्ष संचालन, नकद लाभ) के लिए नई मशीनरी खरीदने हेतु सिडबी उपकरण ऋण। "
            "यह हरित सब्सिडी नहीं है; वर्तमान सीमा, FD मार्जिन और ब्याज दर सिडबी से सत्यापित करें।"
        ),
        "required_paperwork": [
            "Udyam Registration Certificate",
            "3 years operational history and positive cash-profit financials",
            "Proforma invoice from OEM for brand-new equipment",
        ],
        "exclusions": [
            "Second-hand or refurbished machinery",
            "New enterprises without 3 years operational vintage",
        ],
        "criteria": [
            {
                "id": "speed_size",
                "field": "msme_size",
                "description_en": "Existing Udyam-registered MSME (>= 3 years operations).",
                "description_hi": "मौजूदा उद्यम-पंजीकृत MSME (कम से कम 3 वर्ष संचालन)।",
            },
            {
                "id": "speed_tech",
                "field": "technology_category",
                "description_en": "Brand-new machinery/equipment upgrade (general or energy-efficient).",
                "description_hi": "नई मशीनरी/उपकरण उन्नयन (सामान्य या ऊर्जा-दक्ष)।",
            },
        ],
    },
    {
        "code": "SIDBI_MISSION_EVOLVE",
        "name": "SIDBI Mission EVOLVE / 50K-EV4ECO (Electric Vehicle Ecosystem)",
        "short_name": "Mission EVOLVE",
        "authority": "Small Industries Development Bank of India (SIDBI) (with NITI Aayog & World Bank)",
        "sources": [
            {
                "title": "SIDBI Official Website (Thematic Missions / EV Ecosystem)",
                "source_url": "https://www.sidbi.in",
                "published_date": "2023-06-05",
                "notes": "50K-EV4ECO pilot launched 2023-04-13; Mission EVOLVE launched 2023-06-05 (corroborated via press coverage; direct PIB URL not captured).",
            },
        ],
        "application_url": "https://www.sidbi.in",
        "effective_date": "2023-06-05",
        "expiry_date": None,
        "last_checked_date": SCHEMES_LAST_CHECKED_DATE,
        "verification_status": "verification_required",
        "verification_notes": (
            "Current FY 2026-27 active intake status, eligible EV vehicle/charging asset classes, "
            "direct vs NBFC-intermediated channel terms, interest rates, and tenor caps could NOT "
            "be confirmed verbatim from a dated current SIDBI circular. Verify directly with SIDBI."
        ),
        "eligible_sectors": ["all"],
        "eligible_sectors_display": "MSMEs, fleet operators, EV ecosystem participants, and EV-focused NBFCs.",
        "msme_size_tiers": ["micro", "small", "medium"],
        "geography": "india_national",
        "clusters": [],
        "cluster_restricted": False,
        "clusters_note": "No cluster restriction published.",
        "technology_restrictions": ["clean_transport_ev"],
        "technology_restrictions_display": "Commercial electric vehicles (EVs) and EV charging infrastructure.",
        "brownfield_only": False,
        "limits": {
            "min_loan_inr": None,
            "max_loan_inr": None,
            "unverified_secondary_note": "Verify current lending limits, interest terms, and active window directly with SIDBI.",
        },
        "assistance_types": ["concessional_debt"],
        "summary_en": (
            "SIDBI thematic EV-ecosystem financing initiative (with NITI Aayog & World Bank) "
            "supporting MSME EV adoption and charging infrastructure. Active FY 2026-27 terms "
            "and direct lending limits require verification with SIDBI."
        ),
        "summary_hi": (
            "MSME ईवी अपनाने और चार्जिंग इंफ्रास्ट्रक्चर को बढ़ावा देने हेतु सिडबी की थीमैटिक पहल (नीति आयोग व विश्व बैंक के साथ)। "
            "वित्त वर्ष 2026-27 की सक्रिय शर्तें व सीमाएं सिडबी से सत्यापित करें।"
        ),
        "required_paperwork": [
            "Udyam Registration Certificate",
            "EV / charging infrastructure OEM quotation and commercial deployment plan",
            "Standard lender KYC and financial statements",
        ],
        "exclusions": [
            "Non-EV projects",
            "Current intake and terms unverified as of 2026-12-30",
        ],
        "criteria": [
            {
                "id": "evolve_size",
                "field": "msme_size",
                "description_en": "Udyam-registered MSME / eligible EV ecosystem participant.",
                "description_hi": "उद्यम-पंजीकृत MSME / पात्र ईवी इकोसिस्टम प्रतिभागी।",
            },
            {
                "id": "evolve_tech",
                "field": "technology_category",
                "description_en": "Commercial EV adoption or EV charging infrastructure.",
                "description_hi": "वाणिज्यिक ईवी या ईवी चार्जिंग इंफ्रास्ट्रक्चर।",
            },
        ],
    },
    {
        "code": "MoMSME_SCLCSS",
        "name": "SCLCSS — Special Credit Linked Capital Subsidy Scheme (National SC-ST Hub)",
        "short_name": "SCLCSS (SC/ST)",
        "authority": "Ministry of MSME (MoMSME), Government of India (National SC-ST Hub)",
        "sources": [
            {
                "title": "SCLCSS Official MIS Portal",
                "source_url": "https://sclcss.msme.gov.in",
                "published_date": None,
                "notes": "25% upfront capital subsidy on eligible term loan up to INR 1 crore (subsidy cap INR 25 lakh) for >= 51% SC/ST-owned MSEs.",
            },
            {
                "title": "Ministry of MSME Official Website",
                "source_url": "https://msme.gov.in",
                "published_date": None,
                "notes": "Revised NSSH guidelines stated validity through 2026-03-31; verify FY 2026-27 continuation order.",
            },
        ],
        "application_url": "https://sclcss.msme.gov.in",
        "effective_date": None,
        "expiry_date": "2026-03-31",
        "last_checked_date": SCHEMES_LAST_CHECKED_DATE,
        "verification_status": "verification_required",
        "verification_notes": (
            "Published NSSH/SCLCSS revised guidelines ran through 2026-03-31 (prior to "
            "2026-12-30). While the MIS portal appears to continue processing claims subject "
            "to fund availability, NO formal FY 2026-27 extension notification URL was verified "
            "verbatim. Confirm active extension order AND SC/ST >= 51% ownership requirement "
            "directly on sclcss.msme.gov.in / msme.gov.in."
        ),
        "eligible_sectors": ["all"],
        "eligible_sectors_display": "Manufacturing and service MSEs with >= 51% SC/ST ownership.",
        "msme_size_tiers": ["micro", "small"],
        "geography": "india_national",
        "clusters": [],
        "cluster_restricted": False,
        "clusters_note": "No cluster restriction; majority (>= 51%) SC/ST ownership is mandatory.",
        "technology_restrictions": [
            "machinery_upgradation",
            "energy_efficiency",
            "renewable_energy",
            "pollution_control",
            "waste_management",
            "circular_economy",
        ],
        "technology_restrictions_display": (
            "Procurement of eligible new plant, machinery, or equipment via bank term loan "
            "(general technology upgradation, including cleaner/efficient machinery)."
        ),
        "brownfield_only": False,
        "limits": {
            "capital_subsidy_pct": "25",
            "max_eligible_loan_inr": "10000000",
            "capital_subsidy_cap_inr": "2500000",
            "min_sc_st_ownership_pct": "51",
        },
        "assistance_types": ["capital_subsidy"],
        "summary_en": (
            "Special 25% upfront capital subsidy (capped at INR 25 lakh on up to INR 1 crore "
            "term loan) strictly for Micro & Small Enterprises with >= 51% SC/ST ownership. "
            "Extension beyond 2026-03-31 requires verification on sclcss.msme.gov.in."
        ),
        "summary_hi": (
            "कम से कम 51% SC/ST स्वामित्व वाले सूक्ष्म व लघु उद्यमों हेतु ₹1 करोड़ तक के ऋण पर 25% "
            "पूंजीगत सब्सिडी (अधिकतम ₹25 लाख)। 31 मार्च 2026 के बाद विस्तार की पुष्टि sclcss.msme.gov.in पर करें।"
        ),
        "required_paperwork": [
            "Udyam Registration Certificate (Micro or Small Enterprise)",
            "SC/ST caste certificate & shareholding proof (>= 51% ownership)",
            "Term loan sanction from Prime Lending Institution (PLI)",
            "Claim uploaded by PLI / nodal agency on sclcss.msme.gov.in after installation",
        ],
        "exclusions": [
            "General/non-SC-ST owned enterprises",
            "Medium enterprises",
            "Continuation order post 2026-03-31 not yet verified verbatim",
        ],
        "criteria": [
            {
                "id": "sclcss_size",
                "field": "msme_size",
                "description_en": "Udyam-registered Micro or Small Enterprise (Medium excluded).",
                "description_hi": "उद्यम-पंजीकृत सूक्ष्म या लघु उद्यम (मध्यम उद्यम पात्र नहीं)।",
            },
            {
                "id": "sclcss_ownership",
                "field": "sc_st_ownership",
                "description_en": "At least 51% ownership by SC/ST entrepreneur(s) — verify separately (not captured in basic matcher).",
                "description_hi": "कम से कम 51% SC/ST स्वामित्व — अलग से सत्यापित करें।",
            },
            {
                "id": "sclcss_extension",
                "field": "extension_status",
                "description_en": "Verify official FY 2026-27 continuation order beyond 2026-03-31 on sclcss.msme.gov.in.",
                "description_hi": "31 मार्च 2026 के बाद आधिकारिक विस्तार आदेश sclcss.msme.gov.in पर सत्यापित करें।",
            },
        ],
    },
    {
        "code": "MoMSME_CLCSS_GENERAL",
        "name": "General CLCSS — Credit Linked Capital Subsidy Scheme (CLCS-TUS)",
        "short_name": "General CLCSS (Closed)",
        "authority": "Ministry of MSME (MoMSME), Government of India",
        "sources": [
            {
                "title": "Ministry of MSME Official Website",
                "source_url": "https://msme.gov.in",
                "published_date": None,
                "notes": "General CLCSS intake under 14th Finance Commission cycle concluded 2020-03-31. Included to prevent stale subsidy assumptions.",
            },
        ],
        "application_url": None,
        "effective_date": None,
        "expiry_date": "2020-03-31",
        "last_checked_date": SCHEMES_LAST_CHECKED_DATE,
        "verification_status": "expired_inactive",
        "verification_notes": (
            "General industrial CLCSS closed fresh applications on 2020-03-31. Do NOT budget "
            "a 15% CLCSS subsidy on new projects. SC/ST-owned MSEs should verify SCLCSS "
            "(MoMSME_SCLCSS); circular-economy MSEs should check MSE-SPICE; energy-efficiency "
            "MSMEs in designated clusters should check BEE ADEETIE or MSE-GIFT."
        ),
        "eligible_sectors": ["all"],
        "eligible_sectors_display": "Historically select notified manufacturing sub-sectors (scheme closed).",
        "msme_size_tiers": ["micro", "small"],
        "geography": "india_national",
        "clusters": [],
        "cluster_restricted": False,
        "clusters_note": "Closed scheme — no new intake.",
        "technology_restrictions": ["machinery_upgradation"],
        "technology_restrictions_display": "Historical technology upgradation scheme (closed 2020-03-31).",
        "brownfield_only": False,
        "limits": {
            "capital_subsidy_pct": None,
            "capital_subsidy_cap_inr": None,
        },
        "assistance_types": ["capital_subsidy"],
        "summary_en": (
            "EXPIRED / INACTIVE: General CLCSS concluded fresh intake on 31 March 2020. "
            "Included strictly to avoid outdated consultant claims. Explore BEE ADEETIE, "
            "MSE-GIFT, MSE-SPICE, or (if >= 51% SC/ST-owned) verify SCLCSS instead."
        ),
        "summary_hi": (
            "समाप्त / निष्क्रिय: सामान्य CLCSS योजना 31 मार्च 2020 को नए आवेदनों के लिए बंद हो चुकी है। "
            "कृपया इसके स्थान पर BEE ADEETIE, MSE-GIFT, MSE-SPICE या (51% SC/ST स्वामित्व होने पर) SCLCSS देखें।"
        ),
        "required_paperwork": [],
        "exclusions": ["Closed to new applications after 2020-03-31"],
        "criteria": [
            {
                "id": "clcss_closed",
                "field": "scheme_status",
                "description_en": "Scheme expired/closed to fresh intake on 2020-03-31.",
                "description_hi": "यह योजना 31 मार्च 2020 को समाप्त हो चुकी है।",
            },
        ],
    },
)

_SCHEMES_BY_CODE: Dict[str, Dict[str, Any]] = {s["code"]: s for s in SCHEMES_REGISTRY}


def _effective_scheme_status(scheme: Dict[str, Any], ref_date: date) -> str:
    raw_status = str(scheme.get("verification_status") or "verification_required")
    if raw_status == "expired_inactive":
        return "expired_inactive"
    expiry_str = scheme.get("expiry_date")
    if expiry_str:
        try:
            expiry_d = date.fromisoformat(str(expiry_str))
            if ref_date > expiry_d:
                # For schemes already marked verification_required (e.g. SCLCSS post-2026-03-31
                # where continuation may exist subject to portal verification), keep
                # verification_required rather than declaring falsely closed.
                if raw_status == "verified_active":
                    return "expired_inactive"
                return "verification_required"
        except ValueError:
            pass
    return raw_status


def list_schemes(
    *,
    status: Optional[str] = None,
    assistance_type: Optional[str] = None,
    search: Optional[str] = None,
    reference_date: Optional[date | str] = None,
) -> Dict[str, Any]:
    """Return filtered schemes from the offline versioned registry."""
    ref_date = _parse_reference_date(reference_date)
    status_filter = status.strip().lower() if status and status.strip() else None
    if status_filter and status_filter not in VALID_VERIFICATION_STATUSES:
        raise FinancingValidationError(
            f"status must be one of {sorted(VALID_VERIFICATION_STATUSES)}."
        )
    assist_filter = (
        assistance_type.strip().lower()
        if assistance_type and assistance_type.strip()
        else None
    )
    if assist_filter and assist_filter not in VALID_ASSISTANCE_TYPES:
        raise FinancingValidationError(
            f"assistance_type must be one of {sorted(VALID_ASSISTANCE_TYPES)}."
        )
    q = search.strip().lower() if search and search.strip() else None

    items: List[Dict[str, Any]] = []
    for raw in SCHEMES_REGISTRY:
        eff_status = _effective_scheme_status(raw, ref_date)
        if status_filter and eff_status != status_filter:
            continue
        if assist_filter and assist_filter not in raw["assistance_types"]:
            continue
        if q:
            haystack = " ".join(
                [
                    raw["code"],
                    raw["name"],
                    raw["short_name"],
                    raw["authority"],
                    raw["summary_en"],
                    raw["summary_hi"],
                    raw.get("eligible_sectors_display", ""),
                    raw.get("technology_restrictions_display", ""),
                ]
            ).lower()
            if q not in haystack:
                continue
        item = copy.deepcopy(raw)
        item["effective_status"] = eff_status
        items.append(item)

    return {
        "registry_version": SCHEMES_REGISTRY_VERSION,
        "last_checked_date": SCHEMES_LAST_CHECKED_DATE,
        "reference_date": ref_date.isoformat(),
        "total": len(items),
        "disclaimer": SCHEME_MATCH_DISCLAIMER,
        "disclaimer_hi": SCHEME_MATCH_DISCLAIMER_HI,
        "schemes": items,
    }


def get_scheme_by_code(code: str) -> Optional[Dict[str, Any]]:
    raw = _SCHEMES_BY_CODE.get(str(code or "").strip())
    return copy.deepcopy(raw) if raw is not None else None


# ---------------------------------------------------------------------------
# Deterministic Scheme Matcher
# ---------------------------------------------------------------------------


def _evaluate_scheme_match(
    scheme: Dict[str, Any],
    *,
    msme_size: Optional[str],
    sector_norm: Optional[str],
    state: Optional[str],
    cluster: Optional[str],
    tech_norm: Optional[str],
    project_cost: Optional[Decimal],
    zed_certified: Optional[bool],
    existing_loan_flag: Optional[bool],
    ref_date: date,
) -> Dict[str, Any]:
    eff_status = _effective_scheme_status(scheme, ref_date)
    code = scheme["code"]
    criterion_results: List[Dict[str, Any]] = []
    missing_inputs: List[str] = []

    def _add(
        cid: str,
        field: str,
        outcome: str,
        reason_en: str,
        reason_hi: str,
    ) -> None:
        criterion_results.append(
            {
                "criterion_id": cid,
                "field": field,
                "outcome": outcome,  # passed | failed | unknown
                "reason_en": reason_en,
                "reason_hi": reason_hi,
            }
        )

    if eff_status == "expired_inactive":
        _add(
            f"{code.lower()}_status",
            "scheme_status",
            "failed",
            f"Scheme expired or closed on {scheme.get('expiry_date') or 'an earlier date'}.",
            f"योजना {scheme.get('expiry_date') or 'पूर्व तिथि'} को समाप्त/बंद हो चुकी है।",
        )
        return {
            "code": code,
            "name": scheme["name"],
            "short_name": scheme["short_name"],
            "authority": scheme["authority"],
            "verification_status": eff_status,
            "status": "expired_inactive",
            "estimated_assistance_inr": None,
            "confirmed_assistance_inr": None,
            "is_confirmed_amount": False,
            "indicative_policy_rule": None,
            "criterion_results": criterion_results,
            "missing_inputs": [],
            "assistance_types": list(scheme["assistance_types"]),
            "application_url": scheme["application_url"],
            "last_checked_date": scheme["last_checked_date"],
            "expiry_date": scheme["expiry_date"],
            "verification_notes": scheme["verification_notes"],
            "required_paperwork": list(scheme["required_paperwork"]),
            "summary_en": scheme["summary_en"],
            "summary_hi": scheme["summary_hi"],
            "disclaimer": SCHEME_MATCH_DISCLAIMER,
            "disclaimer_hi": SCHEME_MATCH_DISCLAIMER_HI,
        }

    # 1. MSME size check
    tiers = scheme["msme_size_tiers"]
    if msme_size is None:
        missing_inputs.append("msme_size")
        _add(
            f"{code.lower()}_size",
            "msme_size",
            "unknown",
            f"Provide Udyam enterprise size (eligible: {', '.join(tiers)}).",
            f"उद्यम आकार दर्ज करें (पात्र: {', '.join(tiers)})।",
        )
    elif msme_size in tiers:
        _add(
            f"{code.lower()}_size",
            "msme_size",
            "passed",
            f"Enterprise size '{msme_size}' is within eligible tiers ({', '.join(tiers)}).",
            f"उद्यम आकार '{msme_size}' पात्र श्रेणी ({', '.join(tiers)}) में है।",
        )
    else:
        _add(
            f"{code.lower()}_size",
            "msme_size",
            "failed",
            f"Enterprise size '{msme_size}' is excluded; scheme covers {', '.join(tiers)} only.",
            f"उद्यम आकार '{msme_size}' पात्र नहीं है; यह योजना केवल {', '.join(tiers)} के लिए है।",
        )

    # 2. Sector check
    eligible_sectors = scheme["eligible_sectors"]
    if "all" not in eligible_sectors:
        if sector_norm is None:
            missing_inputs.append("sector")
            _add(
                f"{code.lower()}_sector",
                "sector",
                "unknown",
                f"Provide industrial sector ({scheme['eligible_sectors_display']}).",
                "औद्योगिक क्षेत्र दर्ज करें।",
            )
        elif sector_norm in eligible_sectors:
            _add(
                f"{code.lower()}_sector",
                "sector",
                "passed",
                f"Sector '{sector_norm}' matches the scheme's notified sector list.",
                f"क्षेत्र '{sector_norm}' योजना की अधिसूचित सूची से मेल खाता है।",
            )
        else:
            _add(
                f"{code.lower()}_sector",
                "sector",
                "failed",
                f"Sector '{sector_norm}' is not in the published eligible sector list for {scheme['short_name']}.",
                f"क्षेत्र '{sector_norm}' {scheme['short_name']} की पात्र सूची में नहीं है।",
            )

    # 3. Cluster check (strict: never pretend offline verification of the 60-cluster list)
    external_checks_pending = False
    if scheme.get("cluster_restricted"):
        if not cluster:
            missing_inputs.append("cluster")
            _add(
                f"{code.lower()}_cluster",
                "cluster",
                "unknown",
                "Provide industrial cluster name to check against BEE's designated clusters.",
                "बीईई के चिन्हित क्लस्टरों की जांच के लिए औद्योगिक क्लस्टर का नाम दें।",
            )
        else:
            external_checks_pending = True
            _add(
                f"{code.lower()}_cluster",
                "cluster",
                "unknown",
                f"Cluster '{cluster}' supplied — verify inclusion in BEE's official 60-cluster notification on adeetie.beeindia.gov.in.",
                f"क्लस्टर '{cluster}' दिया गया — adeetie.beeindia.gov.in पर आधिकारिक 60-क्लस्टर सूची में शामिल होने की पुष्टि करें।",
            )

    # 4. Technology category check
    tech_list = scheme["technology_restrictions"]
    if tech_list and code != "MSME_ZED":
        if tech_norm is None:
            missing_inputs.append("technology_category")
            _add(
                f"{code.lower()}_tech",
                "technology_category",
                "unknown",
                f"Provide technology category (eligible focus: {', '.join(tech_list)}).",
                "प्रौद्योगिकी श्रेणी दर्ज करें।",
            )
        elif tech_norm in tech_list:
            _add(
                f"{code.lower()}_tech",
                "technology_category",
                "passed",
                f"Technology category '{tech_norm}' aligns with scheme scope.",
                f"प्रौद्योगिकी श्रेणी '{tech_norm}' योजना के दायरे के अनुरूप है।",
            )
        else:
            _add(
                f"{code.lower()}_tech",
                "technology_category",
                "failed",
                f"Technology category '{tech_norm}' does not match published scope ({', '.join(tech_list)}).",
                f"प्रौद्योगिकी श्रेणी '{tech_norm}' प्रकाशित दायरे से मेल नहीं खाती।",
            )

    # 5. Project cost / loan-limit screening (never auto-claims approval)
    limits = scheme.get("limits") or {}
    if code == "BEE_ADEETIE":
        if project_cost is None:
            missing_inputs.append("project_cost_inr")
            _add(
                "adeetie_cost",
                "project_cost_inr",
                "unknown",
                "Provide project cost (eligible loans: INR 10 lakh to INR 15 crore, debt up to 75%).",
                "परियोजना लागत दर्ज करें (पात्र ऋण: ₹10 लाख से ₹15 करोड़, अधिकतम 75% ऋण)।",
            )
        else:
            max_possible_debt = project_cost * Decimal("0.75")
            if max_possible_debt < Decimal("1000000"):
                _add(
                    "adeetie_cost",
                    "project_cost_inr",
                    "failed",
                    f"At 75% max debt share, INR {_q2(max_possible_debt)} is below ADEETIE's INR 10 lakh minimum loan.",
                    f"75% अधिकतम ऋण पर ₹{_q2(max_possible_debt)} ADEETIE के न्यूनतम ₹10 लाख ऋण से कम है।",
                )
            elif max_possible_debt > Decimal("150000000"):
                _add(
                    "adeetie_cost",
                    "project_cost_inr",
                    "passed",
                    "Project exceeds INR 20 crore; confirm eligible loan cap (INR 15 crore) with lender/BEE.",
                    "परियोजना ₹20 करोड़ से अधिक है; ऋणदाता/बीईई के साथ ₹15 करोड़ ऋण सीमा की पुष्टि करें।",
                )
            else:
                _add(
                    "adeetie_cost",
                    "project_cost_inr",
                    "passed",
                    f"Up to 75% debt (INR {_q2(max_possible_debt)}) falls within INR 10 lakh–INR 15 crore loan band.",
                    f"75% ऋण सीमा (₹{_q2(max_possible_debt)}) ₹10 लाख–₹15 करोड़ के दायरे में है।",
                )
    elif code == "MSE_GIFT":
        if project_cost is None:
            missing_inputs.append("project_cost_inr")
            _add(
                "gift_cost",
                "project_cost_inr",
                "unknown",
                "Provide project cost (interest subvention applies on eligible term loans up to INR 2 crore).",
                "परियोजना लागत दर्ज करें (ब्याज सब्सिडी ₹2 करोड़ तक के सावधि ऋण पर)।",
            )
        else:
            if project_cost > Decimal("20000000"):
                external_checks_pending = True
                _add(
                    "gift_cost",
                    "project_cost_inr",
                    "passed",
                    "Project exceeds INR 2 crore; subvention typically applies only up to INR 2 crore eligible loan cap — verify with MLI/SIDBI.",
                    "परियोजना ₹2 करोड़ से अधिक है; सब्सिडी ₹2 करोड़ ऋण सीमा तक सीमित — MLI/सिडबी से सत्यापित करें।",
                )
            else:
                _add(
                    "gift_cost",
                    "project_cost_inr",
                    "passed",
                    f"Project cost INR {_q2(project_cost)} fits within the INR 2 crore headline loan cap (verify loan structure with MLI).",
                    f"परियोजना लागत ₹{_q2(project_cost)} ₹2 करोड़ की सीमा के भीतर है (MLI से ऋण संरचना सत्यापित करें)।",
                )
    elif code == "MSE_SPICE":
        if project_cost is not None and project_cost > Decimal("5000000"):
            external_checks_pending = True
            _add(
                "spice_cost",
                "project_cost_inr",
                "passed",
                "Projects above INR 50 lakh may qualify, but capital subsidy remains strictly capped at INR 12.5 lakh; confirm brownfield P&M valuation.",
                "₹50 लाख से अधिक की परियोजना पात्र हो सकती है, परंतु पूंजीगत सब्सिडी अधिकतम ₹12.5 लाख है।",
            )
        elif project_cost is not None:
            _add(
                "spice_cost",
                "project_cost_inr",
                "passed",
                f"Project cost INR {_q2(project_cost)} within standard INR 50 lakh benchmark; confirm brownfield P&M eligibility.",
                f"परियोजना लागत ₹{_q2(project_cost)} मानक ₹50 लाख बेंचमार्क के भीतर है; ब्राउनफील्ड प्लांट व मशीनरी पात्रता सत्यापित करें।",
            )
        else:
            missing_inputs.append("project_cost_inr")
            _add(
                "spice_cost",
                "project_cost_inr",
                "unknown",
                "Provide plant & machinery cost (25% subsidy benchmark capped at INR 12.5 lakh).",
                "प्लांट व मशीनरी लागत दर्ज करें (25% सब्सिडी, अधिकतम ₹12.5 लाख)।",
            )

    # 6. Scheme-specific extra checks
    if code == "MSME_ZED":
        if zed_certified is None:
            missing_inputs.append("zed_certified")
            _add(
                "zed_certified_link",
                "zed_certified",
                "unknown",
                "Specify whether unit already holds Bronze+ ZED certification (unlocks INR 2 lakh handholding & INR 3 lakh Zero Effect tech support).",
                "बताएं कि क्या इकाई के पास ब्रॉन्ज+ ZED प्रमाणन है (जिससे ₹2 लाख हैंडहोल्डिंग व ₹3 लाख तकनीक सहायता मिलती है)।",
            )
        elif zed_certified:
            _add(
                "zed_certified_link",
                "zed_certified",
                "passed",
                "Existing ZED certification noted — verify post-Bronze handholding (up to INR 2 lakh) & Zero Effect upgrade (up to INR 3 lakh) eligibility on zed.msme.gov.in.",
                "मौजूदा ZED प्रमाणन दर्ज — zed.msme.gov.in पर ₹2 लाख हैंडहोल्डिंग व ₹3 लाख जीरो इफेक्ट सहायता की पुष्टि करें।",
            )
        else:
            _add(
                "zed_certified_link",
                "zed_certified",
                "passed",
                "Eligible to register for free & take the ZED Pledge first (Bronze unlocks higher Zero Effect grants).",
                "निःशुल्क पंजीकरण और ZED प्रतिज्ञा हेतु पात्र (ब्रॉन्ज के बाद उच्च सहायता मिलती है)।",
            )

    if code == "MoMSME_SCLCSS":
        missing_inputs.append("sc_st_ownership_pct")
        _add(
            "sclcss_ownership",
            "sc_st_ownership",
            "unknown",
            "Requires >= 51% SC/ST ownership (not collected in basic matcher; verify directly).",
            "कम से कम 51% SC/ST स्वामित्व अनिवार्य है (बेसिक मैचर में एकत्र नहीं; सीधे सत्यापित करें)।",
        )
        _add(
            "sclcss_extension",
            "extension_status",
            "unknown",
            "Guidelines ran through 2026-03-31; confirm FY 2026-27 continuation order on sclcss.msme.gov.in.",
            "दिशानिर्देश 31 मार्च 2026 तक थे; sclcss.msme.gov.in पर वित्त वर्ष 2026-27 विस्तार आदेश सत्यापित करें।",
        )

    if existing_loan_flag is True and code in ("BEE_ADEETIE", "MSE_GIFT", "MSE_SPICE"):
        external_checks_pending = True
        _add(
            f"{code.lower()}_overlap",
            "existing_loan_flag",
            "unknown",
            "Existing loan reported — confirm no overlapping scheme/refinance claim on the same project component and account is not an NPA.",
            "मौजूदा ऋण दर्ज — पुष्टि करें कि उसी परियोजना घटक पर कोई ओवरलैपिंग योजना दावा नहीं है और खाता NPA नहीं है।",
        )
    elif existing_loan_flag is False and code in ("BEE_ADEETIE", "MSE_GIFT", "MSE_SPICE"):
        _add(
            f"{code.lower()}_overlap",
            "existing_loan_flag",
            "passed",
            "No existing overlapping loan flagged (still subject to bank/agency verification).",
            "कोई ओवरलैपिंग ऋण नहीं दर्शाया गया (बैंक/एजेंसी सत्यापन के अधीन)।",
        )

    if state:
        _add(
            f"{code.lower()}_state",
            "state",
            "passed",
            f"National scheme covers state '{state}' (check any state-specific RAMP/top-up circulars separately).",
            f"राष्ट्रीय योजना राज्य '{state}' को कवर करती है (राज्य-स्तरीय अतिरिक्त परिपत्र अलग से जांचें)।",
        )

    # Determine final deterministic status
    has_failure = any(c["outcome"] == "failed" for c in criterion_results)
    if has_failure:
        match_status = "does_not_match"
    elif eff_status == "verification_required":
        match_status = "verification_required"
    elif missing_inputs:
        match_status = "more_information_needed"
    else:
        match_status = "potential_match"

    # CRITICAL: NEVER produce confirmed rupee assistance amounts for unverified,
    # non-matching, missing-input, or agency-discretionary schemes!
    indicative_policy_rule: Optional[str] = None
    if match_status == "potential_match" and eff_status == "verified_active":
        if code == "BEE_ADEETIE":
            rate = (
                "5% p.a."
                if msme_size in ("micro", "small")
                else "3% p.a."
            )
            indicative_policy_rule = (
                f"Published headline: {rate} interest subvention for up to 3 years (2% net floor) "
                "+ up to INR 1 lakh IGEA/DPR reimbursement on loan sanction. Not confirmed — verify "
                "cluster membership and bank sanction."
            )
        elif code == "MSE_GIFT":
            indicative_policy_rule = (
                "Published headline: 2% p.a. interest subvention up to 5 years on eligible loans "
                "up to INR 2 crore (+ 75% lender risk-sharing). Not confirmed — verify with MLI/SIDBI."
            )
        elif code == "MSE_SPICE":
            indicative_policy_rule = (
                "Published headline: 25% of eligible brownfield P&M capped at INR 12.5 lakh. "
                "Not confirmed — verify brownfield P&M eligibility, EPR compliance, and fund availability."
            )
        elif code == "MSME_ZED":
            tier_pct = {"micro": "80%", "small": "60%", "medium": "50%"}.get(msme_size or "", "")
            indicative_policy_rule = (
                f"Published headline: {tier_pct} certification fee subsidy (+ INR 10,000 joining reward; "
                "100% women-owned); post-Bronze up to INR 2 lakh handholding & INR 3 lakh Zero Effect tech support. "
                "Verify revised Addendum-2 fee schedule on zed.msme.gov.in."
            )

    return {
        "code": code,
        "name": scheme["name"],
        "short_name": scheme["short_name"],
        "authority": scheme["authority"],
        "verification_status": eff_status,
        "status": match_status,
        "estimated_assistance_inr": None,
        "confirmed_assistance_inr": None,
        "is_confirmed_amount": False,
        "external_verification_required": external_checks_pending
        or eff_status == "verification_required",
        "indicative_policy_rule": indicative_policy_rule,
        "criterion_results": criterion_results,
        "missing_inputs": list(dict.fromkeys(missing_inputs)),
        "assistance_types": list(scheme["assistance_types"]),
        "application_url": scheme["application_url"],
        "last_checked_date": scheme["last_checked_date"],
        "expiry_date": scheme["expiry_date"],
        "verification_notes": scheme["verification_notes"],
        "required_paperwork": list(scheme["required_paperwork"]),
        "summary_en": scheme["summary_en"],
        "summary_hi": scheme["summary_hi"],
        "disclaimer": SCHEME_MATCH_DISCLAIMER,
        "disclaimer_hi": SCHEME_MATCH_DISCLAIMER_HI,
    }


def match_schemes(
    *,
    msme_size: Optional[str] = None,
    sector: Optional[str] = None,
    state: Optional[str] = None,
    cluster: Optional[str] = None,
    technology_category: Optional[str] = None,
    project_cost_inr: Optional[Any] = None,
    zed_certified: Optional[bool] = None,
    existing_loan_flag: Optional[bool] = None,
    reference_date: Optional[date | str] = None,
) -> Dict[str, Any]:
    """Deterministically match optional MSME inputs against the offline scheme registry."""
    ref_date = _parse_reference_date(reference_date)

    size_norm: Optional[str] = None
    if msme_size is not None and str(msme_size).strip():
        size_norm = str(msme_size).strip().lower()
        if size_norm not in VALID_MSME_SIZES:
            raise FinancingValidationError(
                f"msme_size must be one of {sorted(VALID_MSME_SIZES)}."
            )

    sector_norm = _normalize_token(sector, _SECTOR_ALIASES)
    tech_norm = _normalize_token(technology_category, _TECH_ALIASES)
    state_clean = state.strip() if state and state.strip() else None
    cluster_clean = cluster.strip() if cluster and cluster.strip() else None
    project_cost = _to_decimal(
        project_cost_inr,
        "project_cost_inr",
        allow_none=True,
        min_value=_ZERO,
    )
    if zed_certified is not None and not isinstance(zed_certified, bool):
        raise FinancingValidationError("zed_certified must be a boolean.")
    if existing_loan_flag is not None and not isinstance(existing_loan_flag, bool):
        raise FinancingValidationError("existing_loan_flag must be a boolean.")

    matches = [
        _evaluate_scheme_match(
            scheme,
            msme_size=size_norm,
            sector_norm=sector_norm,
            state=state_clean,
            cluster=cluster_clean,
            tech_norm=tech_norm,
            project_cost=project_cost,
            zed_certified=zed_certified,
            existing_loan_flag=existing_loan_flag,
            ref_date=ref_date,
        )
        for scheme in SCHEMES_REGISTRY
    ]

    order = {
        "potential_match": 0,
        "more_information_needed": 1,
        "verification_required": 2,
        "does_not_match": 3,
        "expired_inactive": 4,
    }
    matches.sort(key=lambda m: (order.get(m["status"], 9), m["code"]))

    summary_counts: Dict[str, int] = {k: 0 for k in order}
    for m in matches:
        summary_counts[m["status"]] = summary_counts.get(m["status"], 0) + 1

    return {
        "registry_version": SCHEMES_REGISTRY_VERSION,
        "last_checked_date": SCHEMES_LAST_CHECKED_DATE,
        "reference_date": ref_date.isoformat(),
        "inputs_received": {
            "msme_size": size_norm,
            "sector": sector_norm,
            "state": state_clean,
            "cluster": cluster_clean,
            "technology_category": tech_norm,
            "project_cost_inr": str(_q2(project_cost)) if project_cost is not None else None,
            "zed_certified": zed_certified,
            "existing_loan_flag": existing_loan_flag,
        },
        "summary_counts": summary_counts,
        "disclaimer": SCHEME_MATCH_DISCLAIMER,
        "disclaimer_hi": SCHEME_MATCH_DISCLAIMER_HI,
        "matches": matches,
    }


# ---------------------------------------------------------------------------
# Exact Decimal Base vs Financed Simulator
# ---------------------------------------------------------------------------


def _compute_exact_emi(principal: Decimal, annual_rate_pct: Decimal, tenure_months: int) -> Decimal:
    """Exact EMI using high-precision Decimal. Zero interest => principal / tenure_months."""
    if principal == _ZERO:
        return _ZERO
    with localcontext() as ctx:
        ctx.prec = 50
        n = Decimal(tenure_months)
        if annual_rate_pct == _ZERO:
            return principal / n
        r = annual_rate_pct / _TWELVE_HUNDRED
        factor = (_ONE + r) ** tenure_months
        return principal * r * factor / (factor - _ONE)


def simulate_financing(
    *,
    capex_inr: Any,
    tenure_months: Any,
    annual_interest_rate_pct: Any = 0,
    grant_inr: Any = 0,
    capital_subsidy_inr: Any = 0,
    interest_subvention_pct: Any = 0,
    interest_subvention_years: Optional[Any] = None,
    upfront_fees_inr: Any = 0,
    borrower_contribution_inr: Optional[Any] = None,
    loan_principal_inr: Optional[Any] = None,
    annual_energy_savings_inr: Optional[Any] = None,
    annual_extra_cost_inr: Any = 0,
    disbursement_timing: str = "upfront",
    lifetime_years: Any = 10,
    scheme_code: Optional[str] = None,
) -> Dict[str, Any]:
    """Run exact Decimal Base (unlevered) vs Financed (levered) simulation.

    Preserves ``capex_inr`` intact, prevents grant/subsidy/subvention double-counting,
    clamps effective annual interest rate >= 0%, handles zero interest exactly, and
    keeps project cash flows strictly separate from borrower cash flows.
    """
    capex = _to_decimal(capex_inr, "capex_inr", min_value=_ZERO)
    assert capex is not None
    grant = _to_decimal(grant_inr, "grant_inr", min_value=_ZERO)
    assert grant is not None
    subsidy = _to_decimal(capital_subsidy_inr, "capital_subsidy_inr", min_value=_ZERO)
    assert subsidy is not None
    subvention_pct = _to_decimal(
        interest_subvention_pct,
        "interest_subvention_pct",
        min_value=_ZERO,
        max_value=_HUNDRED,
    )
    assert subvention_pct is not None
    fees = _to_decimal(upfront_fees_inr, "upfront_fees_inr", min_value=_ZERO)
    assert fees is not None
    base_rate_pct = _to_decimal(
        annual_interest_rate_pct,
        "annual_interest_rate_pct",
        min_value=_ZERO,
        max_value=_HUNDRED,
    )
    assert base_rate_pct is not None
    tenure = _to_positive_int(tenure_months, "tenure_months", min_value=1, max_value=600)
    assert tenure is not None
    subv_years = _to_positive_int(
        interest_subvention_years,
        "interest_subvention_years",
        allow_none=True,
        min_value=1,
        max_value=50,
    )
    savings = _to_decimal(
        annual_energy_savings_inr,
        "annual_energy_savings_inr",
        allow_none=True,
        min_value=_ZERO,
    )
    extra_cost = _to_decimal(annual_extra_cost_inr, "annual_extra_cost_inr", min_value=_ZERO)
    assert extra_cost is not None
    life_yrs = _to_positive_int(lifetime_years, "lifetime_years", min_value=1, max_value=50)
    assert life_yrs is not None

    timing = str(disbursement_timing or "upfront").strip().lower()
    if timing not in VALID_DISBURSEMENT_TIMINGS:
        raise FinancingValidationError(
            f"disbursement_timing must be one of {sorted(VALID_DISBURSEMENT_TIMINGS)}."
        )

    raw_equity = _to_decimal(
        borrower_contribution_inr,
        "borrower_contribution_inr",
        allow_none=True,
        min_value=_ZERO,
    )
    raw_principal = _to_decimal(
        loan_principal_inr,
        "loan_principal_inr",
        allow_none=True,
        min_value=_ZERO,
    )

    total_capital_benefits = grant + subsidy
    if total_capital_benefits > capex:
        raise FinancingValidationError(
            "grant_inr + capital_subsidy_inr cannot exceed capex_inr (prevents over-crediting/double-counting)."
        )

    assumptions: List[str] = []
    unknown_inputs: List[str] = []
    if savings is None:
        unknown_inputs.append("annual_energy_savings_inr")

    # Scheme verification caveat if user attached a scheme code
    scheme_reference: Optional[Dict[str, Any]] = None
    if scheme_code and str(scheme_code).strip():
        found = get_scheme_by_code(scheme_code)
        if found is None:
            raise FinancingValidationError(f"Unknown scheme_code '{scheme_code}'.")
        eff_st = _effective_scheme_status(found, date.today())
        scheme_reference = {
            "code": found["code"],
            "name": found["name"],
            "verification_status": eff_st,
            "is_confirmed_terms": False,
            "last_checked_date": found["last_checked_date"],
            "warning": (
                "Scheme is expired/inactive — do NOT assume these incentives are available."
                if eff_st == "expired_inactive"
                else (
                    "Scheme terms require direct verification with implementing agency; figures modeled are user-entered assumptions."
                    if eff_st == "verification_required"
                    else "Indicative policy assumptions only — verify eligibility and sanction with implementing agency."
                )
            ),
        }
        assumptions.append(scheme_reference["warning"])

    # Anti-double-counting allocation of capex across benefits, equity, and loan principal
    if timing == "upfront":
        funding_target = capex - total_capital_benefits
        reimbursement_year1 = _ZERO
        rule_label = "upfront_deduction_once_from_funding_target"
        disbursement_note_en = (
            "Grant and capital subsidy are deducted once upfront from capex before sizing "
            "borrower equity and loan principal. They are not credited again in operating cash flows."
        )
        disbursement_note_hi = (
            "अनुदान और पूंजीगत सब्सिडी को ऋण व इक्विटी तय करने से पहले पूंजीगत लागत से केवल एक बार घटाया गया है। "
            "इन्हें परिचालन नकद प्रवाह में दोबारा नहीं जोड़ा गया है।"
        )
    elif timing == "reimbursement":
        funding_target = capex
        reimbursement_year1 = total_capital_benefits
        rule_label = "reimbursement_year1_full_capex_funded_initially"
        disbursement_note_en = (
            "Borrower funds full capex upfront (equity + loan); grant and capital subsidy are "
            "credited once as a Year-1 reimbursement (month 12) and are NOT subtracted from loan principal."
        )
        disbursement_note_hi = (
            "उधारकर्ता शुरुआत में पूरी पूंजीगत लागत (इक्विटी + ऋण) जुटाता है; अनुदान और पूंजीगत सब्सिडी को "
            "वर्ष-1 के अंत (माह 12) में केवल एक बार प्रतिपूर्ति के रूप में जोड़ा गया है और मूलधन से नहीं घटाया गया है।"
        )
    else:  # annual_subvention
        funding_target = capex
        reimbursement_year1 = total_capital_benefits
        rule_label = "annual_subvention_rebate_with_full_capex_funded_initially"
        disbursement_note_en = (
            "Scheduled bank EMI uses the full base interest rate; eligible interest subvention is "
            "credited back once annually at year-end. Any capital grant/subsidy is credited once at "
            "month 12 rather than reducing loan principal."
        )
        disbursement_note_hi = (
            "बैंक EMI पूर्ण मूल ब्याज दर पर गणना की गई है; पात्र ब्याज सब्सिडी प्रति वर्ष अंत में एक बार लौटाई जाती है। "
            "कोई भी पूंजीगत अनुदान/सब्सिडी मूलधन घटाने के बजाय माह 12 में एक बार जोड़ी जाती है।"
        )

    if raw_equity is None and raw_principal is None:
        principal = funding_target
        equity = _ZERO
        assumptions.append(
            "Neither borrower_contribution_inr nor loan_principal_inr was provided; "
            f"modeled 100% of funding target (INR {_q2(funding_target)}) as loan principal."
        )
    elif raw_equity is not None and raw_principal is None:
        if raw_equity > funding_target + _Q2:
            raise FinancingValidationError(
                f"borrower_contribution_inr ({_q2(raw_equity)}) exceeds required funding target ({_q2(funding_target)})."
            )
        equity = min(raw_equity, funding_target)
        principal = funding_target - equity
    elif raw_principal is not None and raw_equity is None:
        if raw_principal > funding_target + _Q2:
            raise FinancingValidationError(
                f"loan_principal_inr ({_q2(raw_principal)}) exceeds required funding target ({_q2(funding_target)}) "
                "(prevents borrowing more than capex minus upfront benefits)."
            )
        principal = min(raw_principal, funding_target)
        equity = funding_target - principal
    else:
        assert raw_equity is not None and raw_principal is not None
        if abs((raw_equity + raw_principal) - funding_target) > _Q2:
            raise FinancingValidationError(
                f"loan_principal_inr ({_q2(raw_principal)}) + borrower_contribution_inr ({_q2(raw_equity)}) "
                f"must equal funding target ({_q2(funding_target)}) to avoid double-counting or funding gaps."
            )
        equity = raw_equity
        principal = raw_principal

    # Effective annual interest rate clamped >= 0%
    if subvention_pct > base_rate_pct:
        assumptions.append(
            f"interest_subvention_pct ({subvention_pct}%) exceeds annual_interest_rate_pct ({base_rate_pct}%); "
            "effective annual interest rate clamped to 0.0000%."
        )
    effective_rate_pct = max(_ZERO, base_rate_pct - subvention_pct)
    applied_subvention_pct = base_rate_pct - effective_rate_pct
    subvention_months = (
        min(tenure, subv_years * 12) if subv_years is not None else tenure
    )

    # Choose bank amortization rate:
    # - For annual_subvention timing OR partial-tenure subvention, amortize at base_rate_pct
    #   and rebate exact monthly subvention interest on remaining balance for subvention_months.
    # - For upfront/reimbursement with full-tenure subvention, amortize directly at effective_rate_pct
    #   (mathematically identical single-rate loan, cleaner bank EMI presentation).
    rebate_mode = (
        applied_subvention_pct > _ZERO
        and (timing == "annual_subvention" or subvention_months < tenure)
    )
    if rebate_mode:
        contractual_rate_pct = base_rate_pct
        if subvention_months < tenure:
            assumptions.append(
                f"Interest subvention ({applied_subvention_pct}% p.a.) applied only for the first "
                f"{subvention_months} month(s) of the {tenure}-month loan."
            )
    else:
        contractual_rate_pct = effective_rate_pct

    base_emi_exact = _compute_exact_emi(principal, base_rate_pct, tenure)
    contractual_emi_exact = _compute_exact_emi(principal, contractual_rate_pct, tenure)
    effective_emi_display = _q2(
        _compute_exact_emi(principal, effective_rate_pct, tenure)
    )

    # Build exact month-by-month amortization schedule
    schedule_months: List[Dict[str, Decimal]] = []
    balance = principal
    total_repaid_bank = _ZERO
    total_interest_bank = _ZERO
    total_subvention_benefit = _ZERO
    emi_rounded = _q2(contractual_emi_exact)

    with localcontext() as ctx:
        ctx.prec = 50
        monthly_contract_rate = contractual_rate_pct / _TWELVE_HUNDRED
        monthly_subv_rate = applied_subvention_pct / _TWELVE_HUNDRED
        # If upfront/reimbursement applied full-tenure subvention directly to rate,
        # also track counterfactual interest saved vs base rate for transparency.
        base_balance_cf = principal
        base_monthly_rate_cf = base_rate_pct / _TWELVE_HUNDRED
        base_emi_rounded_cf = _q2(base_emi_exact)
        base_total_interest_cf = _ZERO

        for m in range(1, tenure + 1):
            if principal == _ZERO:
                schedule_months.append(
                    {
                        "opening": _ZERO,
                        "payment": _ZERO,
                        "principal": _ZERO,
                        "interest": _ZERO,
                        "subvention": _ZERO,
                        "closing": _ZERO,
                    }
                )
                continue

            opening = balance
            interest_m = (
                _ZERO
                if contractual_rate_pct == _ZERO
                else _q2(opening * monthly_contract_rate)
            )
            if m == tenure:
                principal_m = opening
                payment_m = principal_m + interest_m
            else:
                if contractual_rate_pct == _ZERO:
                    principal_m = _q2(principal / Decimal(tenure))
                    if principal_m > opening:
                        principal_m = opening
                    payment_m = principal_m
                else:
                    payment_m = emi_rounded
                    principal_m = payment_m - interest_m
                    if principal_m > opening:
                        principal_m = opening
                        payment_m = principal_m + interest_m

            closing = opening - principal_m
            if rebate_mode and m <= subvention_months:
                subv_m = _q2(opening * monthly_subv_rate)
            else:
                subv_m = _ZERO

            total_repaid_bank += payment_m
            total_interest_bank += interest_m
            total_subvention_benefit += subv_m
            balance = closing

            schedule_months.append(
                {
                    "opening": opening,
                    "payment": payment_m,
                    "principal": principal_m,
                    "interest": interest_m,
                    "subvention": subv_m,
                    "closing": closing,
                }
            )

            # Counterfactual base-rate interest (only used when subvention already lowered contractual rate)
            if not rebate_mode and applied_subvention_pct > _ZERO and base_balance_cf > _ZERO:
                cf_int = _q2(base_balance_cf * base_monthly_rate_cf)
                if m == tenure:
                    cf_prin = base_balance_cf
                else:
                    cf_prin = base_emi_rounded_cf - cf_int
                    if cf_prin > base_balance_cf:
                        cf_prin = base_balance_cf
                base_balance_cf -= cf_prin
                base_total_interest_cf += cf_int

        if not rebate_mode and applied_subvention_pct > _ZERO:
            total_subvention_benefit = max(_ZERO, base_total_interest_cf - total_interest_bank)
            net_interest_paid = total_interest_bank
        else:
            net_interest_paid = max(_ZERO, total_interest_bank - total_subvention_benefit)

    total_borrowing_cost = net_interest_paid + fees

    # Strictly separate Project (unlevered) cash flows
    net_annual_project_cf: Optional[Decimal] = None
    project_simple_payback_months: Optional[Decimal] = None
    if savings is not None:
        net_annual_project_cf = _q2(savings - extra_cost)
        if capex == _ZERO and net_annual_project_cf >= _ZERO:
            project_simple_payback_months = _ZERO
        elif net_annual_project_cf > _ZERO:
            with localcontext() as ctx:
                ctx.prec = 40
                project_simple_payback_months = _q2(
                    (capex / net_annual_project_cf) * _TWELVE
                )
        else:
            assumptions.append(
                "Project simple payback is undefined because annual net operating savings <= 0."
            )

    # Year-by-year summary & exact month-by-month borrower payback
    horizon_years = max(life_yrs, (tenure + 11) // 12)
    if horizon_years > life_yrs:
        assumptions.append(
            f"Loan tenure ({tenure} mo) exceeds lifetime_years ({life_yrs} yr); schedule extends through year {horizon_years}."
        )

    amortization_summary: List[Dict[str, Any]] = []
    borrower_day0_outlay = equity + fees
    cumulative_borrower = -borrower_day0_outlay
    borrower_payback_months: Optional[Decimal] = (
        _ZERO if (savings is not None and borrower_day0_outlay == _ZERO and (savings - extra_cost) >= _ZERO) else None
    )
    ever_negative = cumulative_borrower < _ZERO

    monthly_savings = (savings / _TWELVE) if savings is not None else None
    monthly_extra = extra_cost / _TWELVE

    year1_debt_service = _ZERO
    year1_subv_rebate = _ZERO

    # Month-level tracking for exact payback interpolation
    sim_cum = -borrower_day0_outlay
    if borrower_payback_months == _ZERO and savings is not None:
        # Check if early negative cash flow from debt service ever pushes cumulative < 0
        test_cum = _ZERO
        dipped = False
        for m in range(1, horizon_years * 12 + 1):
            pay_m = schedule_months[m - 1]["payment"] if m <= tenure else _ZERO
            test_cum += (monthly_savings - monthly_extra) - pay_m  # type: ignore[operator]
            if timing == "reimbursement" and m == 12:
                test_cum += reimbursement_year1
            if m % 12 == 0 and rebate_mode:
                yr_start = m - 12
                yr_subv = sum(
                    (schedule_months[idx]["subvention"] for idx in range(yr_start, min(m, tenure))),
                    _ZERO,
                )
                test_cum += yr_subv
            if test_cum < _ZERO:
                dipped = True
                break
        if dipped:
            borrower_payback_months = None
            ever_negative = True

    for yr in range(1, horizon_years + 1):
        m_start = (yr - 1) * 12
        m_end = min(yr * 12, tenure)
        if m_start < tenure:
            yr_rows = schedule_months[m_start:m_end]
            opening_yr = yr_rows[0]["opening"]
            closing_yr = yr_rows[-1]["closing"]
            pay_yr = sum((r["payment"] for r in yr_rows), _ZERO)
            prin_yr = sum((r["principal"] for r in yr_rows), _ZERO)
            int_yr = sum((r["interest"] for r in yr_rows), _ZERO)
            subv_yr = sum((r["subvention"] for r in yr_rows), _ZERO)
        else:
            opening_yr = closing_yr = pay_yr = prin_yr = int_yr = subv_yr = _ZERO

        reimb_yr = reimbursement_year1 if yr == 1 else _ZERO
        if yr == 1:
            year1_debt_service = pay_yr
            year1_subv_rebate = subv_yr

        yr_borrower_cf: Optional[Decimal] = None
        if savings is not None:
            yr_borrower_cf = _q2(
                (savings - extra_cost)
                - pay_yr
                + (subv_yr if rebate_mode else _ZERO)
                + reimb_yr
            )
            # Month-level payback simulation within this year
            for offset in range(12):
                abs_m = m_start + offset + 1
                prev_cum = sim_cum
                pay_m = schedule_months[abs_m - 1]["payment"] if abs_m <= tenure else _ZERO
                sim_cum += (monthly_savings - monthly_extra) - pay_m  # type: ignore[operator]
                if offset == 11:
                    if rebate_mode:
                        sim_cum += subv_yr
                    sim_cum += reimb_yr
                if sim_cum < _ZERO:
                    ever_negative = True
                elif ever_negative and borrower_payback_months is None:
                    delta = sim_cum - prev_cum
                    frac = (-prev_cum / delta) if delta > _ZERO else _ONE
                    frac = max(_ZERO, min(_ONE, frac))
                    borrower_payback_months = _q2(Decimal(abs_m - 1) + frac)
            cumulative_borrower = _q2(sim_cum)

        amortization_summary.append(
            {
                "year": yr,
                "opening_balance_inr": float(_q2(opening_yr)),
                "payments_inr": float(_q2(pay_yr)),
                "principal_inr": float(_q2(prin_yr)),
                "interest_inr": float(_q2(int_yr)),
                "subvention_rebate_inr": float(_q2(subv_yr)) if rebate_mode else 0.0,
                "reimbursement_inr": float(_q2(reimb_yr)),
                "closing_balance_inr": float(_q2(closing_yr)),
                "net_cash_flow_project_inr": (
                    float(net_annual_project_cf) if net_annual_project_cf is not None else None
                ),
                "net_cash_flow_borrower_inr": (
                    float(yr_borrower_cf) if yr_borrower_cf is not None else None
                ),
                "cumulative_borrower_cash_flow_inr": (
                    float(cumulative_borrower) if savings is not None else None
                ),
            }
        )

    net_annual_borrower_yr1: Optional[Decimal] = None
    net_annual_borrower_operating_yr1: Optional[Decimal] = None
    if savings is not None:
        net_annual_borrower_operating_yr1 = _q2(
            (savings - extra_cost)
            - year1_debt_service
            + (year1_subv_rebate if rebate_mode else _ZERO)
        )
        net_annual_borrower_yr1 = _q2(
            net_annual_borrower_operating_yr1 + reimbursement_year1
        )

    if savings is not None and borrower_payback_months is None:
        assumptions.append(
            f"Borrower cumulative cash flow does not break even within {horizon_years} year(s)."
        )

    if timing == "reimbursement" and reimbursement_year1 > _ZERO:
        assumptions.append(
            "Reimbursement grant/subsidy timing modeled conservatively at end of Year 1 (month 12)."
        )
    if rebate_mode:
        assumptions.append(
            "Interest subvention rebate modeled at each year-end (months 12, 24, ...)."
        )

    return {
        "capex_inr": float(_q2(capex)),
        "grant_inr": float(_q2(grant)),
        "capital_subsidy_inr": float(_q2(subsidy)),
        "total_capital_benefits_inr": float(_q2(total_capital_benefits)),
        "interest_subvention_pct": float(_q4(subvention_pct)),
        "applied_interest_subvention_pct": float(_q4(applied_subvention_pct)),
        "interest_subvention_years": subv_years,
        "upfront_fees_inr": float(_q2(fees)),
        "borrower_contribution_inr": float(_q2(equity)),
        "borrower_day0_outlay_inr": float(_q2(borrower_day0_outlay)),
        "loan_principal_inr": float(_q2(principal)),
        "annual_interest_rate_pct": float(_q4(base_rate_pct)),
        "effective_annual_interest_rate_pct": float(_q4(effective_rate_pct)),
        "contractual_loan_rate_pct": float(_q4(contractual_rate_pct)),
        "disbursement_timing": timing,
        "tenure_months": tenure,
        "lifetime_years": life_yrs,
        "emi_inr": float(emi_rounded),
        "base_emi_inr": float(_q2(base_emi_exact)),
        "effective_rate_emi_inr": float(effective_emi_display),
        "total_repaid_inr": float(_q2(total_repaid_bank)),
        "total_interest_inr": float(_q2(total_interest_bank)),
        "total_subvention_benefit_inr": float(_q2(total_subvention_benefit)),
        "net_interest_paid_inr": float(_q2(net_interest_paid)),
        "total_borrowing_cost_inr": float(_q2(total_borrowing_cost)),
        "annual_energy_savings_inr": float(_q2(savings)) if savings is not None else None,
        "annual_extra_cost_inr": float(_q2(extra_cost)),
        "net_annual_cash_flow_project_inr": (
            float(net_annual_project_cf) if net_annual_project_cf is not None else None
        ),
        "net_annual_cash_flow_borrower_year1_inr": (
            float(net_annual_borrower_yr1) if net_annual_borrower_yr1 is not None else None
        ),
        "net_annual_cash_flow_borrower_operating_year1_inr": (
            float(net_annual_borrower_operating_yr1)
            if net_annual_borrower_operating_yr1 is not None
            else None
        ),
        "project_simple_payback_months": (
            float(project_simple_payback_months)
            if project_simple_payback_months is not None
            else None
        ),
        "borrower_payback_months": (
            float(borrower_payback_months)
            if borrower_payback_months is not None
            else None
        ),
        "amortization_summary": amortization_summary,
        "base_vs_financed": {
            "base_unlevered": {
                "capex_inr": float(_q2(capex)),
                "annual_net_cash_flow_inr": (
                    float(net_annual_project_cf) if net_annual_project_cf is not None else None
                ),
                "simple_payback_months": (
                    float(project_simple_payback_months)
                    if project_simple_payback_months is not None
                    else None
                ),
            },
            "financed_levered": {
                "day0_outlay_inr": float(_q2(borrower_day0_outlay)),
                "loan_principal_inr": float(_q2(principal)),
                "emi_inr": float(emi_rounded),
                "total_borrowing_cost_inr": float(_q2(total_borrowing_cost)),
                "year1_net_cash_flow_inr": (
                    float(net_annual_borrower_yr1)
                    if net_annual_borrower_yr1 is not None
                    else None
                ),
                "payback_months": (
                    float(borrower_payback_months)
                    if borrower_payback_months is not None
                    else None
                ),
            },
        },
        "double_counting_check": {
            "passed": abs((principal + equity) - funding_target) <= _Q2,
            "rule": rule_label,
            "capex_inr": float(_q2(capex)),
            "funding_target_inr": float(_q2(funding_target)),
            "principal_plus_equity_inr": float(_q2(principal + equity)),
            "reimbursement_year1_inr": float(_q2(reimbursement_year1)),
        },
        "scheme_reference": scheme_reference,
        "disbursement_note_en": disbursement_note_en,
        "disbursement_note_hi": disbursement_note_hi,
        "unknown_inputs": unknown_inputs,
        "assumptions": assumptions,
    }
