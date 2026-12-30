"""Versioned emission factor registry.

Separates illustrative ``Demo v1`` factors from reference preset factors.
Never invents official emission factors or source URLs (``source_url`` stays
``None`` unless verified against a primary publication).
"""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
from urllib.parse import urlparse

DEMO_V1_VERSION = "Demo v1"
REFERENCE_PRESET_VERSION = "Reference Preset v1"

ALLOWED_SCOPES = frozenset({1, 2, 3})
ALLOWED_VERIFICATION_STATES = frozenset(
    {
        "verified_primary",
        "reference_unverified",
        "illustrative",
        "supplier_epd",
        "org_custom",
        "unverified",
    }
)
ALLOWED_REVIEW_STATUSES = frozenset(
    {
        "draft",
        "pending_review",
        "approved",
        "rejected",
        "deprecated",
        "reference_unverified",
        "illustrative_demo",
    }
)
ALLOWED_REVIEW_TRANSITIONS: Dict[str, frozenset[str]] = {
    "draft": frozenset({"pending_review", "approved", "rejected", "deprecated"}),
    "pending_review": frozenset({"approved", "rejected", "draft"}),
    "approved": frozenset({"deprecated"}),
    "rejected": frozenset({"draft", "pending_review"}),
    "deprecated": frozenset(),
    "reference_unverified": frozenset({"pending_review", "approved", "deprecated"}),
    "illustrative_demo": frozenset({"deprecated"}),
}

# Isolated legacy placeholder strictly for explicit "general" preset material rows.
# Never used as a silent fallback in resolve_factor() or calculate_ledger_emissions().
LEGACY_GENERAL_MATERIAL_VALUE = Decimal("1.50")


class MissingFactorError(KeyError):
    """Raised when no valid emission factor matches an activity and unit."""

    def __init__(
        self,
        activity: str,
        unit: Optional[str] = None,
        geography: Optional[str] = None,
        version_tag: Optional[str] = None,
        reason: str = "No matching emission factor found in registry.",
    ) -> None:
        self.activity = activity
        self.unit = unit
        self.geography = geography
        self.version_tag = version_tag
        self.reason = reason
        super().__init__(
            f"Missing factor for activity={activity!r}, unit={unit!r}, "
            f"geography={geography!r}, version_tag={version_tag!r}: {reason}"
        )

    def to_descriptor(self) -> Dict[str, Any]:
        return {
            "activity": self.activity,
            "unit": self.unit,
            "geography": self.geography,
            "version_tag": self.version_tag,
            "reason": self.reason,
        }


def normalize_activity_key(name: str) -> str:
    """Normalizes free-form activity/material labels for deterministic lookup."""
    text = (name or "").strip().lower()
    text = re.sub(r"[^a-z0-9]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text


def _canonical_unit_label(unit: str) -> str:
    raw = (unit or "").strip().lower()
    mapping = {
        "kwh": "kwh",
        "kw_h": "kwh",
        "kilowatt_hour": "kwh",
        "kilowatt_hours": "kwh",
        "unit": "kwh",
        "units": "kwh",
        "l": "l",
        "lt": "l",
        "ltr": "l",
        "ltrs": "l",
        "litre": "l",
        "litres": "l",
        "liter": "l",
        "liters": "l",
        "kg": "kg",
        "kgs": "kg",
        "kilogram": "kg",
        "kilograms": "kg",
        "m3": "m3",
        "cbm": "m3",
        "cum": "m3",
        "scm": "m3",
        "nm3": "m3",
        "cubic_meter": "m3",
        "cubic_metre": "m3",
    }
    return mapping.get(raw, raw)


def _parse_iso_date(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    text = str(value).strip()
    if not text:
        return None
    return date.fromisoformat(text)


def _is_safe_http_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


@dataclass(frozen=True)
class FactorEntry:
    code: str
    activity: str
    scope: int
    category: str
    geography: str
    unit: str
    year: int
    value: Decimal
    ghg_basis: str
    publication: str
    source_citation: str
    source_url: Optional[str]
    effective_from: Optional[str]
    effective_to: Optional[str]
    version_tag: str
    is_illustrative: bool
    review_status: str
    aliases: Tuple[str, ...] = ()
    notes: str = ""
    authority: str = ""
    page_or_table: Optional[str] = None
    original_unit: Optional[str] = None
    conversion_factor: Optional[Decimal] = None
    conversion_note: Optional[str] = None
    methodology: Optional[str] = None
    verification_state: str = "unverified"
    biogenic_co2_memo_per_unit: Optional[Decimal] = None
    applicability_status: str = "unspecified"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "code": self.code,
            "activity": self.activity,
            "scope": self.scope,
            "category": self.category,
            "geography": self.geography,
            "unit": self.unit,
            "year": self.year,
            "value": str(self.value),
            "value_float": float(self.value),
            "ghg_basis": self.ghg_basis,
            "publication": self.publication,
            "authority": self.authority or self.publication,
            "source_citation": self.source_citation,
            "source_url": self.source_url,
            "page_or_table": self.page_or_table,
            "effective_from": self.effective_from,
            "effective_to": self.effective_to,
            "version_tag": self.version_tag,
            "original_unit": self.original_unit or self.unit,
            "conversion_factor": float(self.conversion_factor) if self.conversion_factor is not None else None,
            "conversion_note": self.conversion_note,
            "methodology": self.methodology,
            "verification_state": self.verification_state,
            "applicability_status": self.applicability_status,
            "biogenic_co2_memo_per_unit": (
                float(self.biogenic_co2_memo_per_unit)
                if self.biogenic_co2_memo_per_unit is not None
                else None
            ),
            "is_illustrative": self.is_illustrative,
            "review_status": self.review_status,
            "aliases": list(self.aliases),
            "notes": self.notes,
        }


# ---------------------------------------------------------------------------
# Demo v1 Factors (STRICTLY illustrative for isolated Kanpur Metal Works demo)
# ---------------------------------------------------------------------------
DEMO_V1_FACTORS: Tuple[FactorEntry, ...] = (
    FactorEntry(
        code="demo_v1_electricity",
        activity="electricity",
        scope=2,
        category="electricity",
        geography="DEMO_IN",
        unit="kWh",
        year=2026,
        value=Decimal("0.70"),
        ghg_basis="kg CO2e / kWh",
        publication="CarbonKhata Demo v1 (Illustrative)",
        source_citation="Illustrative sample factor for Kanpur Metal Works demo workspace only; not an official grid factor.",
        source_url=None,
        effective_from="2026-01-01",
        effective_to=None,
        version_tag=DEMO_V1_VERSION,
        is_illustrative=True,
        review_status="illustrative_demo",
        aliases=("electricity", "grid_electricity", "purchased_electricity", "power"),
        notes="Demo sandbox only. Do not use for real supplier disclosures.",
        authority="CarbonKhata (Demo Sandbox)",
        original_unit="kWh",
        conversion_factor=Decimal("1"),
        methodology="Illustrative sample factor for demo sandbox only",
        verification_state="illustrative",
        applicability_status="demo_sandbox_only",
    ),
    FactorEntry(
        code="demo_v1_diesel",
        activity="diesel",
        scope=1,
        category="fuel",
        geography="DEMO_IN",
        unit="L",
        year=2026,
        value=Decimal("2.60"),
        ghg_basis="kg CO2e / L",
        publication="CarbonKhata Demo v1 (Illustrative)",
        source_citation="Illustrative sample factor for Kanpur Metal Works demo workspace only; not an official fuel factor.",
        source_url=None,
        effective_from="2026-01-01",
        effective_to=None,
        version_tag=DEMO_V1_VERSION,
        is_illustrative=True,
        review_status="illustrative_demo",
        aliases=("diesel", "on_site_diesel", "hsd", "fuel_diesel"),
        notes="Demo sandbox only. Do not use for real supplier disclosures.",
        authority="CarbonKhata (Demo Sandbox)",
        original_unit="L",
        conversion_factor=Decimal("1"),
        methodology="Illustrative sample factor for demo sandbox only",
        verification_state="illustrative",
        applicability_status="demo_sandbox_only",
    ),
    FactorEntry(
        code="demo_v1_purchased_steel",
        activity="purchased_steel",
        scope=3,
        category="material",
        geography="DEMO_IN",
        unit="kg",
        year=2026,
        value=Decimal("1.80"),
        ghg_basis="kg CO2e / kg",
        publication="CarbonKhata Demo v1 (Illustrative)",
        source_citation="Illustrative sample factor for Kanpur Metal Works demo workspace only; not an official steel factor.",
        source_url=None,
        effective_from="2026-01-01",
        effective_to=None,
        version_tag=DEMO_V1_VERSION,
        is_illustrative=True,
        review_status="illustrative_demo",
        aliases=("purchased_steel", "steel", "steel_bar", "mild_steel"),
        notes="Demo sandbox only. Do not use for real supplier disclosures.",
        authority="CarbonKhata (Demo Sandbox)",
        original_unit="kg",
        conversion_factor=Decimal("1"),
        methodology="Illustrative sample factor for demo sandbox only",
        verification_state="illustrative",
        applicability_status="demo_sandbox_only",
    ),
)

# ---------------------------------------------------------------------------
# Reference Preset Factors (separated from Demo v1; primary URLs absent -> None)
# ---------------------------------------------------------------------------
REFERENCE_PRESET_FACTORS: Tuple[FactorEntry, ...] = (
    # Scope 1 — Fuels
    FactorEntry(
        code="ref_fuel_coal",
        activity="coal",
        scope=1,
        category="fuel",
        geography="INDIA",
        unit="kg",
        year=2026,
        value=Decimal("2.42"),
        ghg_basis="kg CO2e / kg",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset value carried from upstream emission_engine.py; verify against primary publication before formal disclosure.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("coal", "steam_coal", "thermal_coal", "bituminous_coal"),
        notes="No primary source URL bundled; replace via authorised factor import for external reporting.",
    ),
    FactorEntry(
        code="ref_fuel_natural_gas",
        activity="natural_gas",
        scope=1,
        category="fuel",
        geography="INDIA",
        unit="m3",
        year=2026,
        value=Decimal("2.05"),
        ghg_basis="kg CO2e / m3",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset value carried from upstream emission_engine.py; verify against primary publication.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("natural_gas", "png", "piped_natural_gas", "cng"),
        notes=(
            "CALC-06 resolved: upstream documentation figure 2.75 kg CO2/kg is the "
            "stoichiometric MASS-based factor for pure methane (CH4, 75% C * 44/12), "
            "whereas upstream code 2.05 kg CO2e/m3 is volumetric (matching UK DESNZ 2025 "
            "2.06672 kg CO2e/m3 closely). Verify against supplier bill/NCV before formal disclosure."
        ),
        authority="Upstream CarbonKhata Preset (Legacy)",
        original_unit="m3",
        conversion_factor=Decimal("1"),
        methodology="Legacy preset; verify against primary source",
        verification_state="reference_unverified",
        applicability_status="legacy_preset_unverified",
    ),
    FactorEntry(
        code="ref_fuel_diesel",
        activity="diesel",
        scope=1,
        category="fuel",
        geography="INDIA",
        unit="L",
        year=2026,
        value=Decimal("2.68"),
        ghg_basis="kg CO2e / L",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset value carried from upstream emission_engine.py; verify against primary publication.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("diesel", "hsd", "high_speed_diesel", "on_site_diesel"),
        notes="No primary source URL bundled.",
    ),
    FactorEntry(
        code="ref_fuel_furnace_oil",
        activity="furnace_oil",
        scope=1,
        category="fuel",
        geography="INDIA",
        unit="L",
        year=2026,
        value=Decimal("3.18"),
        ghg_basis="kg CO2e / L",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset value carried from upstream emission_engine.py; verify against primary publication.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("furnace_oil", "fo", "heavy_fuel_oil", "industrial_furnace_oil"),
        notes="No primary source URL bundled.",
    ),
    FactorEntry(
        code="ref_fuel_lpg",
        activity="lpg",
        scope=1,
        category="fuel",
        geography="INDIA",
        unit="kg",
        year=2026,
        value=Decimal("2.98"),
        ghg_basis="kg CO2e / kg",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset value carried from upstream emission_engine.py; verify against primary publication.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("lpg", "commercial_lpg", "liquefied_petroleum_gas"),
        notes="No primary source URL bundled.",
    ),
    FactorEntry(
        code="ref_fuel_biomass",
        activity="biomass",
        scope=1,
        category="fuel",
        geography="INDIA",
        unit="kg",
        year=2026,
        value=Decimal("0.08"),
        ghg_basis="kg CO2e / kg",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset value carried from upstream emission_engine.py; verify against primary publication.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("biomass", "biomass_briquettes", "biomass_pellets", "agricultural_biomass"),
        notes=(
            "CALC-06 resolved: upstream doc 0.05 kg CO2e/kg aligns with DESNZ 2025 wood pellets "
            "Scope 1 CH4+N2O (0.05519 kg CO2e/kg), whereas preset retains 0.08 until verified "
            "for local biomass fuel. Per GHG Protocol & IPCC 2006/2019 Refinement, Scope 1 "
            "includes CH4+N2O only; biogenic CO2 (e.g. 1.67718 kg CO2/kg for wood pellets) "
            "must be reported separately outside Scope 1 as a memo item."
        ),
        authority="Upstream CarbonKhata Preset (Legacy)",
        original_unit="kg",
        conversion_factor=Decimal("1"),
        methodology="Legacy preset; CH4+N2O Scope 1 vs separate biogenic CO2 memo",
        verification_state="reference_unverified",
        applicability_status="legacy_preset_unverified",
    ),
    FactorEntry(
        code="ref_fuel_none",
        activity="none",
        scope=1,
        category="fuel",
        geography="GLOBAL",
        unit="kg",
        year=2026,
        value=Decimal("0.0"),
        ghg_basis="kg CO2e / kg",
        publication="Internal Structural Placeholder",
        source_citation="Zero-emission placeholder for process stages with no fuel combustion.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=False,
        review_status="approved",
        aliases=("none", "no_fuel"),
        notes="Only applies when fuel type is explicitly 'none'.",
        authority="CarbonKhata Internal Schema",
        original_unit="kg",
        conversion_factor=Decimal("1"),
        methodology="Structural zero for no-fuel process stages",
        verification_state="org_custom",
        applicability_status="structural_zero",
    ),
    # Scope 2 — Grid regions
    FactorEntry(
        code="ref_grid_india_west",
        activity="INDIA_WEST",
        scope=2,
        category="grid",
        geography="INDIA_WEST",
        unit="kWh",
        year=2026,
        value=Decimal("0.81"),
        ghg_basis="kg CO2e / kWh",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset regional factor carried from upstream emission_engine.py; verify against latest official grid baseline.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("india_west", "west", "gujarat", "maharashtra", "madhya_pradesh", "goa"),
        notes="No primary source URL bundled.",
    ),
    FactorEntry(
        code="ref_grid_india_north",
        activity="INDIA_NORTH",
        scope=2,
        category="grid",
        geography="INDIA_NORTH",
        unit="kWh",
        year=2026,
        value=Decimal("0.84"),
        ghg_basis="kg CO2e / kWh",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset regional factor carried from upstream emission_engine.py; verify against latest official grid baseline.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("india_north", "north", "uttar_pradesh", "delhi", "punjab", "haryana", "rajasthan"),
        notes="No primary source URL bundled.",
    ),
    FactorEntry(
        code="ref_grid_india_south",
        activity="INDIA_SOUTH",
        scope=2,
        category="grid",
        geography="INDIA_SOUTH",
        unit="kWh",
        year=2026,
        value=Decimal("0.72"),
        ghg_basis="kg CO2e / kWh",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset regional factor carried from upstream emission_engine.py; verify against latest official grid baseline.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("india_south", "south", "tamil_nadu", "karnataka", "telangana", "kerala", "andhra_pradesh"),
        notes="No primary source URL bundled.",
    ),
    FactorEntry(
        code="ref_grid_india_east",
        activity="INDIA_EAST",
        scope=2,
        category="grid",
        geography="INDIA_EAST",
        unit="kWh",
        year=2026,
        value=Decimal("0.95"),
        ghg_basis="kg CO2e / kWh",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset regional factor carried from upstream emission_engine.py; verify against latest official grid baseline.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("india_east", "east", "west_bengal", "odisha", "bihar", "jharkhand"),
        notes="No primary source URL bundled.",
    ),
    FactorEntry(
        code="ref_grid_global_default",
        activity="GLOBAL_DEFAULT",
        scope=2,
        category="grid",
        geography="GLOBAL",
        unit="kWh",
        year=2026,
        value=Decimal("0.48"),
        ghg_basis="kg CO2e / kWh",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset global fallback reference from upstream emission_engine.py; verify against primary source.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("global_default", "global"),
        notes="No primary source URL bundled.",
    ),
    # Scope 3 — Materials (NOTE: recycled_* / scrap_* deliberately ordered before virgin/generic!)
    FactorEntry(
        code="ref_mat_recycled_polyester",
        activity="recycled_polyester",
        scope=3,
        category="material",
        geography="GLOBAL",
        unit="kg",
        year=2026,
        value=Decimal("1.40"),
        ghg_basis="kg CO2e / kg",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset material factor carried from upstream emission_engine.py.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("recycled_polyester", "rpet", "recycled_pet", "recycled_poly"),
        notes="Must match before virgin/generic polyester.",
    ),
    FactorEntry(
        code="ref_mat_virgin_polyester",
        activity="virgin_polyester",
        scope=3,
        category="material",
        geography="GLOBAL",
        unit="kg",
        year=2026,
        value=Decimal("4.30"),
        ghg_basis="kg CO2e / kg",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset material factor carried from upstream emission_engine.py.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("virgin_polyester", "polyester"),
        notes="Checked after recycled_polyester.",
    ),
    FactorEntry(
        code="ref_mat_raw_cotton",
        activity="raw_cotton",
        scope=3,
        category="material",
        geography="GLOBAL",
        unit="kg",
        year=2026,
        value=Decimal("1.85"),
        ghg_basis="kg CO2e / kg",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset material factor carried from upstream emission_engine.py.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("raw_cotton", "cotton"),
        notes="No primary source URL bundled.",
    ),
    FactorEntry(
        code="ref_mat_caustic_soda",
        activity="caustic_soda",
        scope=3,
        category="material",
        geography="GLOBAL",
        unit="kg",
        year=2026,
        value=Decimal("1.25"),
        ghg_basis="kg CO2e / kg",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset material factor carried from upstream emission_engine.py.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("caustic_soda", "sodium_hydroxide", "naoh"),
        notes="No primary source URL bundled.",
    ),
    FactorEntry(
        code="ref_mat_reactive_dye",
        activity="reactive_dye",
        scope=3,
        category="material",
        geography="GLOBAL",
        unit="kg",
        year=2026,
        value=Decimal("5.90"),
        ghg_basis="kg CO2e / kg",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset material factor carried from upstream emission_engine.py.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("reactive_dye", "reactive_dyes", "textile_dye"),
        notes="No primary source URL bundled.",
    ),
    FactorEntry(
        code="ref_mat_scrap_steel",
        activity="scrap_steel",
        scope=3,
        category="material",
        geography="GLOBAL",
        unit="kg",
        year=2026,
        value=Decimal("0.52"),
        ghg_basis="kg CO2e / kg",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset material factor carried from upstream emission_engine.py.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("scrap_steel", "steel_scrap", "recycled_steel"),
        notes="Must match before virgin steel.",
    ),
    FactorEntry(
        code="ref_mat_virgin_steel",
        activity="virgin_steel",
        scope=3,
        category="material",
        geography="GLOBAL",
        unit="kg",
        year=2026,
        value=Decimal("2.15"),
        ghg_basis="kg CO2e / kg",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset material factor carried from upstream emission_engine.py.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("virgin_steel", "primary_steel"),
        notes="No primary source URL bundled.",
    ),
    FactorEntry(
        code="ref_mat_recycled_aluminium",
        activity="recycled_aluminium",
        scope=3,
        category="material",
        geography="GLOBAL",
        unit="kg",
        year=2026,
        value=Decimal("0.85"),
        ghg_basis="kg CO2e / kg",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset material factor carried from upstream emission_engine.py.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("recycled_aluminium", "recycled_aluminum", "scrap_aluminium", "scrap_aluminum"),
        notes="Must match before virgin aluminium.",
    ),
    FactorEntry(
        code="ref_mat_virgin_aluminium",
        activity="virgin_aluminium",
        scope=3,
        category="material",
        geography="GLOBAL",
        unit="kg",
        year=2026,
        value=Decimal("11.80"),
        ghg_basis="kg CO2e / kg",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset material factor carried from upstream emission_engine.py.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("virgin_aluminium", "virgin_aluminum"),
        notes="No primary source URL bundled.",
    ),
    FactorEntry(
        code="ref_mat_organic_solvents",
        activity="organic_solvents",
        scope=3,
        category="material",
        geography="GLOBAL",
        unit="kg",
        year=2026,
        value=Decimal("3.40"),
        ghg_basis="kg CO2e / kg",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset material factor carried from upstream emission_engine.py.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("organic_solvents", "solvents", "industrial_solvents"),
        notes="No primary source URL bundled.",
    ),
    FactorEntry(
        code="ref_mat_process_water",
        activity="process_water",
        scope=3,
        category="water",
        geography="GLOBAL",
        unit="kg",
        year=2026,
        value=Decimal("0.0003"),
        ghg_basis="kg CO2e / kg",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset water factor carried from upstream emission_engine.py.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=(
            "process_water",
            "softened_water",
            "boiler_softened_feedwater",
            "treated_water",
            "feedwater",
            "soft_water",
            "water",
        ),
        notes="Fixes CALC-04: prevents water inputs from falling back to general 1.50 factor.",
    ),
    FactorEntry(
        code="ref_mat_pig_iron",
        activity="pig_iron",
        scope=3,
        category="material",
        geography="GLOBAL",
        unit="kg",
        year=2026,
        value=Decimal("1.95"),
        ghg_basis="kg CO2e / kg",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset material factor carried from upstream emission_engine.py.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("pig_iron",),
        notes="No primary source URL bundled.",
    ),
    FactorEntry(
        code="ref_mat_milk_raw",
        activity="milk_raw",
        scope=3,
        category="material",
        geography="GLOBAL",
        unit="kg",
        year=2026,
        value=Decimal("1.10"),
        ghg_basis="kg CO2e / kg",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset material factor carried from upstream emission_engine.py.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("milk_raw", "raw_milk"),
        notes="No primary source URL bundled.",
    ),
    FactorEntry(
        code="ref_mat_packaging_cardboard",
        activity="packaging_cardboard",
        scope=3,
        category="material",
        geography="GLOBAL",
        unit="kg",
        year=2026,
        value=Decimal("0.80"),
        ghg_basis="kg CO2e / kg",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset material factor carried from upstream emission_engine.py.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("packaging_cardboard", "corrugated_cartons", "cardboard_packaging"),
        notes="No primary source URL bundled.",
    ),
    # Scope 3 — Waste treatments
    FactorEntry(
        code="ref_waste_discharged",
        activity="discharged",
        scope=3,
        category="waste",
        geography="GLOBAL",
        unit="kg",
        year=2026,
        value=Decimal("0.45"),
        ghg_basis="kg CO2e / kg",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset waste factor carried from upstream emission_engine.py.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("discharged", "discharge", "effluent_discharged"),
        notes="No primary source URL bundled.",
    ),
    FactorEntry(
        code="ref_waste_landfill",
        activity="landfill",
        scope=3,
        category="waste",
        geography="GLOBAL",
        unit="kg",
        year=2026,
        value=Decimal("1.15"),
        ghg_basis="kg CO2e / kg",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset waste factor carried from upstream emission_engine.py.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("landfill", "landfilled", "solid_landfill"),
        notes="No primary source URL bundled.",
    ),
    FactorEntry(
        code="ref_waste_recycled_offsite",
        activity="recycled_offsite",
        scope=3,
        category="waste",
        geography="GLOBAL",
        unit="kg",
        year=2026,
        value=Decimal("0.09"),
        ghg_basis="kg CO2e / kg",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset waste factor carried from upstream emission_engine.py.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("recycled_offsite", "recycled", "recycling", "reused", "recovered", "offsite_recycling"),
        notes="Fixes CALC-05: ensures 'recycled' resolves to recycled_offsite (0.09).",
    ),
    FactorEntry(
        code="ref_waste_incinerated",
        activity="incinerated",
        scope=3,
        category="waste",
        geography="GLOBAL",
        unit="kg",
        year=2026,
        value=Decimal("1.85"),
        ghg_basis="kg CO2e / kg",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset waste factor carried from upstream emission_engine.py.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("incinerated", "incineration"),
        notes="No primary source URL bundled.",
    ),
    FactorEntry(
        code="ref_waste_vented",
        activity="vented",
        scope=3,
        category="waste",
        geography="GLOBAL",
        unit="kg",
        year=2026,
        value=Decimal("0.95"),
        ghg_basis="kg CO2e / kg",
        publication="Upstream CarbonKhata Preset Reference (Unverified)",
        source_citation="Bundled preset waste factor carried from upstream emission_engine.py.",
        source_url=None,
        effective_from=None,
        effective_to=None,
        version_tag=REFERENCE_PRESET_VERSION,
        is_illustrative=True,
        review_status="reference_unverified",
        aliases=("vented", "flared", "stack_vented"),
        notes="No primary source URL bundled.",
    ),
)

# Normalize remaining legacy preset entries so every preset carries explicit
# unverified provenance metadata without altering numeric values or ref_fuel_none.
REFERENCE_PRESET_FACTORS = tuple(
    replace(
        entry,
        authority=entry.authority or "Upstream CarbonKhata Preset (Legacy)",
        original_unit=entry.original_unit or entry.unit,
        conversion_factor=entry.conversion_factor if entry.conversion_factor is not None else Decimal("1"),
        methodology=entry.methodology or "Legacy preset; verify against primary source before disclosure",
        verification_state="reference_unverified" if entry.verification_state == "unverified" else entry.verification_state,
        applicability_status=(
            "legacy_preset_unverified" if entry.applicability_status == "unspecified" else entry.applicability_status
        ),
    )
    for entry in REFERENCE_PRESET_FACTORS
)

# ---------------------------------------------------------------------------
# Verified Published Official Reference Factors (optional, adoptable only)
# NEVER auto-injected into org calculations; owners must explicitly adopt/approve.
# Only verbatim URLs returned from official primary sources are populated.
# ---------------------------------------------------------------------------
CEA_BASELINE_URL = "https://cea.nic.in/cdm-co2-baseline-database"
DESNZ_2025_URL = "https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2025"
STEEL_GOV_IN_URL = "https://steel.gov.in"

VERIFIED_PUBLISHED_REFERENCE_FACTORS: Tuple[FactorEntry, ...] = (
    FactorEntry(
        code="cea_v22_india_grid_wa",
        activity="electricity",
        scope=2,
        category="grid",
        geography="INDIA",
        unit="kWh",
        year=2026,
        value=Decimal("0.675"),
        ghg_basis="CO2-only (kg CO2 / kWh, incl. RES)",
        publication="CEA CO2 Baseline Database for the Indian Power Sector v22.0",
        source_citation=(
            "Central Electricity Authority (India), Ministry of Power, v22.0 (Aug 2026, FY2025-26), "
            "all-India weighted average grid emission factor including RES (0.675 tCO2/MWh)."
        ),
        source_url=CEA_BASELINE_URL,
        effective_from="2025-04-01",
        effective_to="2026-03-31",
        version_tag="CEA v22.0 (FY25-26)",
        is_illustrative=False,
        review_status="reference_unverified",
        aliases=("india_national_grid", "grid_electricity", "cea_wa_v22"),
        notes=(
            "Single synchronized national grid (no West/North/South/East split). "
            "CO2-only (excludes CH4/N2O). Standard metric for Scope 2 location-based corporate inventories. "
            "Adopt into org registry and approve before calculation use."
        ),
        authority="Central Electricity Authority (CEA), Ministry of Power, Government of India",
        page_or_table=None,
        original_unit="tCO2/MWh",
        conversion_factor=Decimal("1"),
        conversion_note="1 tCO2/MWh = 1,000 kg CO2 / 1,000 kWh = 1 kg CO2/kWh (exact factor 1).",
        methodology="UNFCCC/CDM Tool to Calculate the Emission Factor for an Electricity System (weighted average incl. RES)",
        verification_state="verified_primary",
        applicability_status="india_primary_national",
    ),
    FactorEntry(
        code="cea_v22_india_grid_cm",
        activity="electricity_combined_margin",
        scope=2,
        category="grid",
        geography="INDIA",
        unit="kWh",
        year=2026,
        value=Decimal("0.705"),
        ghg_basis="CO2-only (kg CO2 / kWh, incl. RES)",
        publication="CEA CO2 Baseline Database for the Indian Power Sector v22.0",
        source_citation=(
            "Central Electricity Authority (India), v22.0 (Aug 2026, FY2025-26), "
            "50:50 combined margin (OM 0.963 tCO2/MWh, BM 0.446 tCO2/MWh)."
        ),
        source_url=CEA_BASELINE_URL,
        effective_from="2025-04-01",
        effective_to="2026-03-31",
        version_tag="CEA v22.0 (FY25-26)",
        is_illustrative=False,
        review_status="reference_unverified",
        aliases=("cea_cm_v22", "combined_margin"),
        notes=(
            "Combined margin is for project/avoided-emissions baselines (e.g. CDM/RE displacement), "
            "NOT standard corporate Scope 2 inventory totals (use weighted average cea_v22_india_grid_wa). "
            "CO2-only (excludes CH4/N2O)."
        ),
        authority="Central Electricity Authority (CEA), Ministry of Power, Government of India",
        page_or_table=None,
        original_unit="tCO2/MWh",
        conversion_factor=Decimal("1"),
        conversion_note="1 tCO2/MWh = 1 kg CO2/kWh (exact).",
        methodology="UNFCCC/CDM Combined Margin (50:50 OM/BM)",
        verification_state="verified_primary",
        applicability_status="india_primary_project_baseline",
    ),
    FactorEntry(
        code="cea_v21_india_grid_wa",
        activity="electricity",
        scope=2,
        category="grid",
        geography="INDIA",
        unit="kWh",
        year=2025,
        value=Decimal("0.710"),
        ghg_basis="CO2-only (kg CO2 / kWh, incl. RES)",
        publication="CEA CO2 Baseline Database for the Indian Power Sector v21.0",
        source_citation=(
            "Central Electricity Authority (India), v21.0 (Nov 2025, FY2024-25), "
            "all-India weighted average grid emission factor (0.710 tCO2/MWh; "
            "OM 0.961, BM 0.512, CM 0.736 tCO2/MWh)."
        ),
        source_url=CEA_BASELINE_URL,
        effective_from="2024-04-01",
        effective_to="2025-03-31",
        version_tag="CEA v21.0 (FY24-25)",
        is_illustrative=False,
        review_status="reference_unverified",
        aliases=("cea_wa_v21",),
        notes="Single synchronized national grid. CO2-only (excludes CH4/N2O). Adopt and approve explicitly before use.",
        authority="Central Electricity Authority (CEA), Ministry of Power, Government of India",
        page_or_table=None,
        original_unit="tCO2/MWh",
        conversion_factor=Decimal("1"),
        conversion_note="1 tCO2/MWh = 1 kg CO2/kWh (exact).",
        methodology="UNFCCC/CDM weighted average incl. RES",
        verification_state="verified_primary",
        applicability_status="india_primary_national",
    ),
    FactorEntry(
        code="cea_v20_india_grid_wa",
        activity="electricity",
        scope=2,
        category="grid",
        geography="INDIA",
        unit="kWh",
        year=2024,
        value=Decimal("0.727"),
        ghg_basis="CO2-only (kg CO2 / kWh, incl. RES)",
        publication="CEA CO2 Baseline Database for the Indian Power Sector v20.0",
        source_citation=(
            "Central Electricity Authority (India), v20.0 (Dec 2024, FY2023-24). "
            "Note: secondary sources cite both 0.727 and 0.716 tCO2/MWh depending on "
            "RES/captive inclusion parameters; verify exact row in CEA v20.0 Excel before formal disclosure."
        ),
        source_url=CEA_BASELINE_URL,
        effective_from="2023-04-01",
        effective_to="2024-03-31",
        version_tag="CEA v20.0 (FY23-24)",
        is_illustrative=False,
        review_status="reference_unverified",
        aliases=("cea_wa_v20",),
        notes="CO2-only (excludes CH4/N2O). Secondary-source caveat (0.727 vs 0.716 tCO2/MWh) — verify CEA v20.0 workbook directly.",
        authority="Central Electricity Authority (CEA), Ministry of Power, Government of India",
        page_or_table=None,
        original_unit="tCO2/MWh",
        conversion_factor=Decimal("1"),
        conversion_note="1 tCO2/MWh = 1 kg CO2/kWh (exact).",
        methodology="UNFCCC/CDM weighted average (confirm RES/captive sheet before final report)",
        verification_state="reference_unverified",
        applicability_status="india_primary_national",
    ),
    FactorEntry(
        code="desnz_2025_diesel_l",
        activity="diesel",
        scope=1,
        category="fuel",
        geography="UK (proxy)",
        unit="L",
        year=2025,
        value=Decimal("2.66155"),
        ghg_basis="CO2e (kg CO2e / L; CO2+CH4+N2O)",
        publication="UK DESNZ GHG Conversion Factors 2025",
        source_citation="UK Department for Energy Security and Net Zero (2025), Fuels — Diesel (100% mineral diesel), per litre.",
        source_url=DESNZ_2025_URL,
        effective_from="2025-01-01",
        effective_to="2025-12-31",
        version_tag="DESNZ 2025",
        is_illustrative=False,
        review_status="reference_unverified",
        aliases=("diesel_mineral_uk",),
        notes="Foreign UK proxy; Indian diesel density/biodiesel blend may differ. Verify applicability before owner approval.",
        authority="UK Department for Energy Security and Net Zero (DESNZ)",
        page_or_table="Fuels — Liquid fuels (Diesel, 100% mineral diesel)",
        original_unit="L",
        conversion_factor=Decimal("1"),
        conversion_note="Direct published per-litre factor.",
        methodology="DESNZ 2025 direct combustion Scope 1 (CO2+CH4+N2O)",
        verification_state="verified_primary",
        applicability_status="foreign_proxy_uk",
    ),
    FactorEntry(
        code="desnz_2025_diesel_kg",
        activity="diesel",
        scope=1,
        category="fuel",
        geography="UK (proxy)",
        unit="kg",
        year=2025,
        value=Decimal("3.203911"),
        ghg_basis="CO2e (kg CO2e / kg; CO2+CH4+N2O)",
        publication="UK DESNZ GHG Conversion Factors 2025",
        source_citation="UK DESNZ (2025), Fuels — Diesel (100% mineral diesel), 3,203.91143 kg CO2e/tonne.",
        source_url=DESNZ_2025_URL,
        effective_from="2025-01-01",
        effective_to="2025-12-31",
        version_tag="DESNZ 2025",
        is_illustrative=False,
        review_status="reference_unverified",
        aliases=(),
        notes="Foreign UK proxy; adopt and approve explicitly for org use.",
        authority="UK Department for Energy Security and Net Zero (DESNZ)",
        page_or_table="Fuels — Liquid fuels (Diesel, 100% mineral diesel)",
        original_unit="tonne",
        conversion_factor=Decimal("0.001"),
        conversion_note="3,203.91143 kg CO2e/tonne * 0.001 t/kg = 3.203911 kg CO2e/kg (6 dp).",
        methodology="DESNZ 2025 direct combustion Scope 1 (CO2+CH4+N2O)",
        verification_state="verified_primary",
        applicability_status="foreign_proxy_uk",
    ),
    FactorEntry(
        code="desnz_2025_petrol_l",
        activity="petrol",
        scope=1,
        category="fuel",
        geography="UK (proxy)",
        unit="L",
        year=2025,
        value=Decimal("2.33984"),
        ghg_basis="CO2e (kg CO2e / L; CO2+CH4+N2O)",
        publication="UK DESNZ GHG Conversion Factors 2025",
        source_citation=(
            "UK DESNZ (2025), Fuels — Petrol (100% mineral petrol), 2.33984 kg CO2e/litre. "
            "(Note: UK average biofuel blend petrol is 2.06916 kg CO2e/litre with biogenic CO2 outside scopes.)"
        ),
        source_url=DESNZ_2025_URL,
        effective_from="2025-01-01",
        effective_to="2025-12-31",
        version_tag="DESNZ 2025",
        is_illustrative=False,
        review_status="reference_unverified",
        aliases=("gasoline", "motor_spirit", "petrol_mineral_uk"),
        notes=(
            "Foreign UK proxy for 100% mineral petrol. India motor spirit commonly contains "
            "ethanol blends (E10/E20); adjust fossil vs biogenic split using supplier spec before formal disclosure."
        ),
        authority="UK Department for Energy Security and Net Zero (DESNZ)",
        page_or_table="Fuels — Liquid fuels (Petrol, 100% mineral petrol)",
        original_unit="L",
        conversion_factor=Decimal("1"),
        conversion_note="Direct published per-litre factor.",
        methodology="DESNZ 2025 direct combustion Scope 1 (CO2+CH4+N2O)",
        verification_state="verified_primary",
        applicability_status="foreign_proxy_uk",
    ),
    FactorEntry(
        code="desnz_2025_petrol_kg",
        activity="petrol",
        scope=1,
        category="fuel",
        geography="UK (proxy)",
        unit="kg",
        year=2025,
        value=Decimal("3.15408"),
        ghg_basis="CO2e (kg CO2e / kg; CO2+CH4+N2O)",
        publication="UK DESNZ GHG Conversion Factors 2025",
        source_citation="UK DESNZ (2025), Fuels — Petrol (100% mineral petrol), 3,154.08 kg CO2e/tonne.",
        source_url=DESNZ_2025_URL,
        effective_from="2025-01-01",
        effective_to="2025-12-31",
        version_tag="DESNZ 2025",
        is_illustrative=False,
        review_status="reference_unverified",
        aliases=("gasoline", "motor_spirit"),
        notes="Foreign UK proxy for 100% mineral petrol. Verify India ethanol blend share before owner approval.",
        authority="UK Department for Energy Security and Net Zero (DESNZ)",
        page_or_table="Fuels — Liquid fuels (Petrol, 100% mineral petrol)",
        original_unit="tonne",
        conversion_factor=Decimal("0.001"),
        conversion_note="3,154.08 kg CO2e/tonne * 0.001 t/kg = 3.15408 kg CO2e/kg.",
        methodology="DESNZ 2025 direct combustion Scope 1 (CO2+CH4+N2O)",
        verification_state="verified_primary",
        applicability_status="foreign_proxy_uk",
    ),
    FactorEntry(
        code="desnz_2025_natural_gas_m3",
        activity="natural_gas",
        scope=1,
        category="fuel",
        geography="UK (proxy)",
        unit="m3",
        year=2025,
        value=Decimal("2.06672"),
        ghg_basis="CO2e (kg CO2e / m3; CO2+CH4+N2O)",
        publication="UK DESNZ GHG Conversion Factors 2025",
        source_citation=(
            "UK DESNZ (2025), Fuels — Natural gas (volumetric), 2.06672 kg CO2e/m3 "
            "(CO2: 2.06270, CH4: 0.00307, N2O: 0.00095 kg CO2e/m3). "
            "Supersedes earlier 2.01574 kg CO2e/m3 from DEFRA/BEIS 2022."
        ),
        source_url=DESNZ_2025_URL,
        effective_from="2025-01-01",
        effective_to="2025-12-31",
        version_tag="DESNZ 2025",
        is_illustrative=False,
        review_status="reference_unverified",
        aliases=("png", "piped_natural_gas"),
        notes=(
            "Foreign UK mains gas proxy (note slight biogas blend & calorific value difference vs India PNG). "
            "CALC-06 resolved: 2.05 preset aligns with volumetric m3 (~2.06672), whereas legacy doc 2.75 kg CO2/kg "
            "is stoichiometric mass-based pure CH4 (75% C * 44/12). Prefer supplier GCV/NCV kWh basis where billed."
        ),
        authority="UK Department for Energy Security and Net Zero (DESNZ)",
        page_or_table="Fuels — Gaseous fuels (Natural gas)",
        original_unit="m3",
        conversion_factor=Decimal("1"),
        conversion_note="Direct published per cubic metre factor (DESNZ 2025; corrected from DEFRA/BEIS 2022 value 2.01574).",
        methodology="DESNZ 2025 direct combustion Scope 1 (CO2+CH4+N2O)",
        verification_state="verified_primary",
        applicability_status="foreign_proxy_uk",
    ),
    FactorEntry(
        code="desnz_2025_coal_industrial_kg",
        activity="coal",
        scope=1,
        category="fuel",
        geography="UK (proxy)",
        unit="kg",
        year=2025,
        value=Decimal("2.39529"),
        ghg_basis="CO2e (kg CO2e / kg; CO2+CH4+N2O)",
        publication="UK DESNZ GHG Conversion Factors 2025",
        source_citation=(
            "UK DESNZ (2025), Fuels — Coal (industrial), 2,395.28994 kg CO2e/tonne "
            "(CO2: 2,370.72000, CH4: 7.63840, N2O: 16.93154 kg CO2e/tonne)."
        ),
        source_url=DESNZ_2025_URL,
        effective_from="2025-01-01",
        effective_to="2025-12-31",
        version_tag="DESNZ 2025",
        is_illustrative=False,
        review_status="reference_unverified",
        aliases=("coal_industrial_uk",),
        notes=(
            "Foreign UK industrial coal proxy. Indian high-ash thermal coal (30-45% ash) has lower NCV "
            "(~17.09 TJ/kt / 19.6 GJ/t default non-coking; CEA GCV basis 90.6 kg CO2/GJ, oxidation factor 0.98 "
            "per NATCOM/CEA User Guide). Supplier lab GCV/NCV test strongly recommended."
        ),
        authority="UK Department for Energy Security and Net Zero (DESNZ)",
        page_or_table="Fuels — Solid fuels (Coal, industrial)",
        original_unit="tonne",
        conversion_factor=Decimal("0.001"),
        conversion_note="2,395.28994 kg CO2e/tonne * 0.001 t/kg = 2.39529 kg CO2e/kg (5 dp).",
        methodology="DESNZ 2025 direct combustion Scope 1 (CO2+CH4+N2O)",
        verification_state="verified_primary",
        applicability_status="foreign_proxy_uk",
    ),
    FactorEntry(
        code="desnz_2025_lpg_kg",
        activity="lpg",
        scope=1,
        category="fuel",
        geography="UK (proxy)",
        unit="kg",
        year=2025,
        value=Decimal("2.93936"),
        ghg_basis="CO2e (kg CO2e / kg; CO2+CH4+N2O)",
        publication="UK DESNZ GHG Conversion Factors 2025",
        source_citation=(
            "UK DESNZ (2025), Fuels — LPG, 2,939.36 kg CO2e/tonne "
            "(CO2-only component is 2,935.18 kg CO2/tonne; corrected from CO2-only figure)."
        ),
        source_url=DESNZ_2025_URL,
        effective_from="2025-01-01",
        effective_to="2025-12-31",
        version_tag="DESNZ 2025",
        is_illustrative=False,
        review_status="reference_unverified",
        aliases=("commercial_lpg",),
        notes="Foreign UK proxy; propane/butane mix in Indian LPG may differ slightly. Adopt and approve explicitly.",
        authority="UK Department for Energy Security and Net Zero (DESNZ)",
        page_or_table="Fuels — Gaseous fuels (LPG)",
        original_unit="tonne",
        conversion_factor=Decimal("0.001"),
        conversion_note="2,939.36 kg CO2e/tonne * 0.001 t/kg = 2.93936 kg CO2e/kg (CO2-only was 2.93518).",
        methodology="DESNZ 2025 direct combustion Scope 1 (CO2+CH4+N2O)",
        verification_state="verified_primary",
        applicability_status="foreign_proxy_uk",
    ),
    FactorEntry(
        code="desnz_2025_lpg_l",
        activity="lpg",
        scope=1,
        category="fuel",
        geography="UK (proxy)",
        unit="L",
        year=2025,
        value=Decimal("1.55713"),
        ghg_basis="CO2e (kg CO2e / L; CO2+CH4+N2O)",
        publication="UK DESNZ GHG Conversion Factors 2025",
        source_citation="UK DESNZ (2025), Fuels — LPG, 1.55713 kg CO2e/litre.",
        source_url=DESNZ_2025_URL,
        effective_from="2025-01-01",
        effective_to="2025-12-31",
        version_tag="DESNZ 2025",
        is_illustrative=False,
        review_status="reference_unverified",
        aliases=(),
        notes="Foreign UK proxy; adopt and approve explicitly for org use.",
        authority="UK Department for Energy Security and Net Zero (DESNZ)",
        page_or_table="Fuels — Gaseous fuels (LPG)",
        original_unit="L",
        conversion_factor=Decimal("1"),
        conversion_note="Direct published per-litre factor.",
        methodology="DESNZ 2025 direct combustion Scope 1 (CO2+CH4+N2O)",
        verification_state="verified_primary",
        applicability_status="foreign_proxy_uk",
    ),
    FactorEntry(
        code="desnz_2025_fuel_oil_l",
        activity="furnace_oil",
        scope=1,
        category="fuel",
        geography="UK (proxy)",
        unit="L",
        year=2025,
        value=Decimal("3.17492"),
        ghg_basis="CO2e (kg CO2e / L; CO2+CH4+N2O)",
        publication="UK DESNZ GHG Conversion Factors 2025",
        source_citation="UK DESNZ (2025), Fuels — Fuel oil, 3.17492 kg CO2e/litre.",
        source_url=DESNZ_2025_URL,
        effective_from="2025-01-01",
        effective_to="2025-12-31",
        version_tag="DESNZ 2025",
        is_illustrative=False,
        review_status="reference_unverified",
        aliases=("heavy_fuel_oil", "fuel_oil"),
        notes="Foreign UK proxy; adopt and approve explicitly for org use.",
        authority="UK Department for Energy Security and Net Zero (DESNZ)",
        page_or_table="Fuels — Liquid fuels (Fuel oil)",
        original_unit="L",
        conversion_factor=Decimal("1"),
        conversion_note="Direct published per-litre factor.",
        methodology="DESNZ 2025 direct combustion Scope 1 (CO2+CH4+N2O)",
        verification_state="verified_primary",
        applicability_status="foreign_proxy_uk",
    ),
    FactorEntry(
        code="desnz_2025_fuel_oil_kg",
        activity="furnace_oil",
        scope=1,
        category="fuel",
        geography="UK (proxy)",
        unit="kg",
        year=2025,
        value=Decimal("3.22889"),
        ghg_basis="CO2e (kg CO2e / kg; CO2+CH4+N2O)",
        publication="UK DESNZ GHG Conversion Factors 2025",
        source_citation="UK DESNZ (2025), Fuels — Fuel oil, 3,228.89019 kg CO2e/tonne.",
        source_url=DESNZ_2025_URL,
        effective_from="2025-01-01",
        effective_to="2025-12-31",
        version_tag="DESNZ 2025",
        is_illustrative=False,
        review_status="reference_unverified",
        aliases=("heavy_fuel_oil", "fuel_oil"),
        notes="Foreign UK proxy; adopt and approve explicitly for org use.",
        authority="UK Department for Energy Security and Net Zero (DESNZ)",
        page_or_table="Fuels — Liquid fuels (Fuel oil)",
        original_unit="tonne",
        conversion_factor=Decimal("0.001"),
        conversion_note="3,228.89019 kg CO2e/tonne * 0.001 t/kg = 3.22889 kg CO2e/kg (5 dp).",
        methodology="DESNZ 2025 direct combustion Scope 1 (CO2+CH4+N2O)",
        verification_state="verified_primary",
        applicability_status="foreign_proxy_uk",
    ),
    FactorEntry(
        code="desnz_2025_wood_pellets_kg",
        activity="biomass",
        scope=1,
        category="fuel",
        geography="UK (proxy)",
        unit="kg",
        year=2025,
        value=Decimal("0.05519"),
        ghg_basis="CO2e (Scope 1 CH4+N2O only; biogenic CO2 memo 1.67718 kg CO2 / kg)",
        publication="UK DESNZ GHG Conversion Factors 2025",
        source_citation=(
            "UK DESNZ (2025), Bioenergy — Wood pellets Scope 1 CH4+N2O (55.19389 kg CO2e/tonne = 0.05519 kg CO2e/kg). "
            "Report biogenic CO2 (1,677.18 kg CO2/tonne = 1.67718 kg CO2/kg) separately under Outside of Scopes."
        ),
        source_url=DESNZ_2025_URL,
        effective_from="2025-01-01",
        effective_to="2025-12-31",
        version_tag="DESNZ 2025",
        is_illustrative=False,
        review_status="reference_unverified",
        aliases=("wood_pellets",),
        notes=(
            "CALC-06 resolved: Scope 1 counts CH4+N2O only (~0.05519 kg CO2e/kg, aligning with legacy doc ~0.05 "
            "vs unverified preset 0.08). Biogenic CO2 (1.67718 kg CO2/kg) MUST be reported separately outside Scope 1 "
            "as a memo item per GHG Protocol Corporate Standard & IPCC 2006/2019 Refinement. Upstream WTT Scope 3 "
            "(~177 kg CO2e/t) is separate."
        ),
        authority="UK Department for Energy Security and Net Zero (DESNZ)",
        page_or_table="Bioenergy / Outside of scopes (Wood pellets)",
        original_unit="tonne",
        conversion_factor=Decimal("0.001"),
        conversion_note="55.19389 kg CO2e/tonne * 0.001 = 0.05519 kg CO2e/kg; biogenic memo 1,677.18 * 0.001 = 1.67718 kg CO2/kg.",
        methodology="GHG Protocol / IPCC 2006 & 2019 Refinement biogenic split (CH4+N2O in Scope 1; CO2 memo)",
        verification_state="verified_primary",
        biogenic_co2_memo_per_unit=Decimal("1.67718"),
        applicability_status="foreign_proxy_uk",
    ),
    # Scope 3 — Water supply & wastewater treatment (UK proxies)
    FactorEntry(
        code="desnz_2025_water_supply_m3",
        activity="process_water",
        scope=3,
        category="water",
        geography="UK (proxy)",
        unit="m3",
        year=2025,
        value=Decimal("0.19130"),
        ghg_basis="CO2e (kg CO2e / m3)",
        publication="UK DESNZ GHG Conversion Factors 2025",
        source_citation="UK DESNZ (2025), Water supply (0.19130 kg CO2e/m3; Scope 3 Cat 1).",
        source_url=DESNZ_2025_URL,
        effective_from="2025-01-01",
        effective_to="2025-12-31",
        version_tag="DESNZ 2025",
        is_illustrative=False,
        review_status="reference_unverified",
        aliases=("water_supply",),
        notes="Exact published m3 factor (preferred over kg rounding). UK mains supply proxy; Indian municipal/borewell pumping differs.",
        authority="UK Department for Energy Security and Net Zero (DESNZ)",
        page_or_table="Water supply",
        original_unit="m3",
        conversion_factor=Decimal("1"),
        conversion_note="Direct published per m3 factor.",
        methodology="DESNZ 2025 Scope 3 Cat 1 mains water supply",
        verification_state="verified_primary",
        applicability_status="foreign_proxy_uk",
    ),
    FactorEntry(
        code="desnz_2025_water_supply_kg",
        activity="process_water",
        scope=3,
        category="water",
        geography="UK (proxy)",
        unit="kg",
        year=2025,
        value=Decimal("0.0001913"),
        ghg_basis="CO2e (kg CO2e / kg; 0.19130 kg CO2e / m3)",
        publication="UK DESNZ GHG Conversion Factors 2025",
        source_citation="UK DESNZ (2025), Water supply (0.19130 kg CO2e/m3 converted at 1 m3 = 1,000 kg water).",
        source_url=DESNZ_2025_URL,
        effective_from="2025-01-01",
        effective_to="2025-12-31",
        version_tag="DESNZ 2025",
        is_illustrative=False,
        review_status="reference_unverified",
        aliases=("water_supply",),
        notes="UK supply proxy; note Numeric(18,6) DB storage rounds 0.0001913 to 0.000191 (prefer desnz_2025_water_supply_m3).",
        authority="UK Department for Energy Security and Net Zero (DESNZ)",
        page_or_table="Water supply",
        original_unit="m3",
        conversion_factor=Decimal("0.001"),
        conversion_note="0.19130 kg CO2e/m3 * 0.001 m3/kg (water density 1,000 kg/m3).",
        methodology="DESNZ 2025 Scope 3 Cat 1 mains water supply",
        verification_state="verified_primary",
        applicability_status="foreign_proxy_uk",
    ),
    FactorEntry(
        code="desnz_2025_wastewater_treatment_m3",
        activity="discharged",
        scope=3,
        category="waste",
        geography="UK (proxy)",
        unit="m3",
        year=2025,
        value=Decimal("0.17088"),
        ghg_basis="CO2e (kg CO2e / m3)",
        publication="UK DESNZ GHG Conversion Factors 2025",
        source_citation="UK DESNZ (2025), Water treatment (0.17088 kg CO2e/m3; Scope 3 Cat 5 mains wastewater return).",
        source_url=DESNZ_2025_URL,
        effective_from="2025-01-01",
        effective_to="2025-12-31",
        version_tag="DESNZ 2025",
        is_illustrative=False,
        review_status="reference_unverified",
        aliases=("wastewater_treatment", "effluent_discharged"),
        notes=(
            "UK mains municipal sewage treatment proxy ONLY — NOT valid for high-COD untreated "
            "industrial effluent (anaerobic CH4 emissions can be orders of magnitude higher; compare legacy preset 0.45 kg CO2e/kg)."
        ),
        authority="UK Department for Energy Security and Net Zero (DESNZ)",
        page_or_table="Water treatment",
        original_unit="m3",
        conversion_factor=Decimal("1"),
        conversion_note="Direct published per m3 factor.",
        methodology="DESNZ 2025 Scope 3 Cat 5 mains water treatment",
        verification_state="verified_primary",
        applicability_status="foreign_proxy_uk",
    ),
    # Scope 3 — Steel global route benchmarks (worldsteel 2025 data; supplier EPD preferred)
    FactorEntry(
        code="worldsteel_2025_bf_bof_co2e",
        activity="virgin_steel",
        scope=3,
        category="material",
        geography="GLOBAL (benchmark)",
        unit="kg",
        year=2025,
        value=Decimal("2.65"),
        ghg_basis="CO2e (kg CO2e / kg crude steel; CO2-only: 2.38)",
        publication="worldsteel Sustainability Indicators (2025 data)",
        source_citation="World Steel Association (worldsteel), Sustainability Indicators 2025: BF-BOF route 2.65 tCO2e/t expanded GHG (2.38 tCO2/t CO2-only; 2024 restated 2.60 tCO2e/t).",
        source_url=None,
        effective_from="2025-01-01",
        effective_to="2025-12-31",
        version_tag="worldsteel 2025",
        is_illustrative=False,
        review_status="reference_unverified",
        aliases=("steel_bf_bof", "primary_steel_bf_bof"),
        notes="Global crude steel route benchmark — supplier EPD / India Green Steel Taxonomy (<2.2 tCO2e/tfs) preferred. No deep URL verified verbatim in search.",
        authority="World Steel Association (worldsteel)",
        page_or_table=None,
        original_unit="tCO2e/t",
        conversion_factor=Decimal("1"),
        conversion_note="1 tCO2e/t = 1 kg CO2e/kg (exact).",
        methodology="worldsteel expanded GHG intensity (Scopes 1, 2 & upstream raw materials)",
        verification_state="reference_unverified",
        applicability_status="global_benchmark_epd_preferred",
    ),
    FactorEntry(
        code="worldsteel_2025_scrap_eaf_co2e",
        activity="scrap_steel",
        scope=3,
        category="material",
        geography="GLOBAL (benchmark)",
        unit="kg",
        year=2025,
        value=Decimal("0.76"),
        ghg_basis="CO2e (kg CO2e / kg crude steel; CO2-only: 0.73)",
        publication="worldsteel Sustainability Indicators (2025 data)",
        source_citation="World Steel Association (worldsteel), Sustainability Indicators 2025: Scrap-EAF route 0.76 tCO2e/t expanded GHG (0.73 tCO2/t CO2-only).",
        source_url=None,
        effective_from="2025-01-01",
        effective_to="2025-12-31",
        version_tag="worldsteel 2025",
        is_illustrative=False,
        review_status="reference_unverified",
        aliases=("steel_eaf", "scrap_eaf_steel"),
        notes="Global crude steel Scrap-EAF benchmark — grid carbon intensity strongly affects Indian EAF steel; supplier EPD preferred.",
        authority="World Steel Association (worldsteel)",
        page_or_table=None,
        original_unit="tCO2e/t",
        conversion_factor=Decimal("1"),
        conversion_note="1 tCO2e/t = 1 kg CO2e/kg (exact).",
        methodology="worldsteel expanded GHG intensity",
        verification_state="reference_unverified",
        applicability_status="global_benchmark_epd_preferred",
    ),
    FactorEntry(
        code="worldsteel_2025_dri_eaf_co2e",
        activity="dri_eaf_steel",
        scope=3,
        category="material",
        geography="GLOBAL (benchmark)",
        unit="kg",
        year=2025,
        value=Decimal("1.67"),
        ghg_basis="CO2e (kg CO2e / kg crude steel; CO2-only: 1.47)",
        publication="worldsteel Sustainability Indicators (2025 data)",
        source_citation="World Steel Association (worldsteel), Sustainability Indicators 2025: DRI-EAF route 1.67 tCO2e/t expanded GHG (1.47 tCO2/t CO2-only).",
        source_url=None,
        effective_from="2025-01-01",
        effective_to="2025-12-31",
        version_tag="worldsteel 2025",
        is_illustrative=False,
        review_status="reference_unverified",
        aliases=("steel_dri_eaf",),
        notes="Global DRI-EAF benchmark — coal-based Indian DRI can exceed gas-based DRI significantly; supplier EPD required for formal disclosure.",
        authority="World Steel Association (worldsteel)",
        page_or_table=None,
        original_unit="tCO2e/t",
        conversion_factor=Decimal("1"),
        conversion_note="1 tCO2e/t = 1 kg CO2e/kg (exact).",
        methodology="worldsteel expanded GHG intensity",
        verification_state="reference_unverified",
        applicability_status="global_benchmark_epd_preferred",
    ),
    FactorEntry(
        code="worldsteel_2025_global_avg_co2e",
        activity="purchased_steel",
        scope=3,
        category="material",
        geography="GLOBAL (benchmark)",
        unit="kg",
        year=2025,
        value=Decimal("2.17"),
        ghg_basis="CO2e (kg CO2e / kg crude steel; CO2-only: 1.95)",
        publication="worldsteel Sustainability Indicators (2025 data)",
        source_citation="World Steel Association (worldsteel), Sustainability Indicators 2025: global average 2.17 tCO2e/t expanded GHG (1.95 tCO2/t CO2-only).",
        source_url=None,
        effective_from="2025-01-01",
        effective_to="2025-12-31",
        version_tag="worldsteel 2025",
        is_illustrative=False,
        review_status="reference_unverified",
        aliases=("steel_global_average",),
        notes="Global average across routes; confirm actual BF-BOF / EAF / DRI route or supplier EPD before approval.",
        authority="World Steel Association (worldsteel)",
        page_or_table=None,
        original_unit="tCO2e/t",
        conversion_factor=Decimal("1"),
        conversion_note="1 tCO2e/t = 1 kg CO2e/kg (exact).",
        methodology="worldsteel expanded GHG intensity",
        verification_state="reference_unverified",
        applicability_status="global_benchmark_epd_preferred",
    ),
    # Scope 3 — Waste disposal proxies (DESNZ 2025)
    FactorEntry(
        code="desnz_2025_waste_ci_landfill_kg",
        activity="landfill",
        scope=3,
        category="waste",
        geography="UK (proxy)",
        unit="kg",
        year=2025,
        value=Decimal("0.520533"),
        ghg_basis="CO2e (kg CO2e / kg)",
        publication="UK DESNZ GHG Conversion Factors 2025",
        source_citation="UK DESNZ (2025), Waste disposal — Commercial and industrial waste, Landfill (520.5327 kg CO2e/tonne).",
        source_url=DESNZ_2025_URL,
        effective_from="2025-01-01",
        effective_to="2025-12-31",
        version_tag="DESNZ 2025",
        is_illustrative=False,
        review_status="reference_unverified",
        aliases=("ci_waste_landfill",),
        notes="Foreign UK proxy for mixed C&I waste; varies dramatically by waste stream (paper/organic >1.16 kg/kg vs scrap metal ~0.009 kg/kg) and Indian landfill CH4 capture rates.",
        authority="UK Department for Energy Security and Net Zero (DESNZ)",
        page_or_table="Waste disposal — Commercial and industrial waste (Landfill)",
        original_unit="tonne",
        conversion_factor=Decimal("0.001"),
        conversion_note="520.5327 kg CO2e/tonne * 0.001 t/kg = 0.520533 kg CO2e/kg (6 dp).",
        methodology="DESNZ 2025 Scope 3 Cat 5 waste disposal",
        verification_state="verified_primary",
        applicability_status="foreign_proxy_uk",
    ),
    FactorEntry(
        code="desnz_2025_waste_ci_incineration_er_kg",
        activity="incinerated",
        scope=3,
        category="waste",
        geography="UK (proxy)",
        unit="kg",
        year=2025,
        value=Decimal("0.004686"),
        ghg_basis="CO2e (kg CO2e / kg; net w/ energy recovery)",
        publication="UK DESNZ GHG Conversion Factors 2025",
        source_citation="UK DESNZ (2025), Waste disposal — Commercial and industrial waste, Incineration with energy recovery (4.68568 kg CO2e/tonne; renamed from Combustion in 2025).",
        source_url=DESNZ_2025_URL,
        effective_from="2025-01-01",
        effective_to="2025-12-31",
        version_tag="DESNZ 2025",
        is_illustrative=False,
        review_status="reference_unverified",
        aliases=("incineration_with_energy_recovery",),
        notes=(
            "CRITICAL BOUNDARY WARNING: DESNZ 2025 covers incineration WITH energy recovery / UK grid credit context only. "
            "Direct unrecovered combustion/open burning is much higher (e.g. US EPA MSW combusted ~902 kg CO2/short ton mixed; legacy preset 1.85 kg CO2e/kg unverified)."
        ),
        authority="UK Department for Energy Security and Net Zero (DESNZ)",
        page_or_table="Waste disposal — Incineration with energy recovery",
        original_unit="tonne",
        conversion_factor=Decimal("0.001"),
        conversion_note="4.68568 kg CO2e/tonne * 0.001 t/kg = 0.004686 kg CO2e/kg (6 dp).",
        methodology="DESNZ 2025 Scope 3 Cat 5 net end-of-life (with energy recovery)",
        verification_state="verified_primary",
        applicability_status="foreign_proxy_uk",
    ),
    FactorEntry(
        code="desnz_2025_waste_recycling_closed_loop_kg",
        activity="recycled_offsite",
        scope=3,
        category="waste",
        geography="UK (proxy)",
        unit="kg",
        year=2025,
        value=Decimal("0.00465"),
        ghg_basis="CO2e (kg CO2e / kg; transport + MRF sorting overhead only)",
        publication="UK DESNZ GHG Conversion Factors 2025",
        source_citation="UK DESNZ (2025), Waste disposal — Closed-loop/open-loop recycling routing overhead (~4.65 kg CO2e/tonne; MRF sorting updated from 3.44 to 1.64 kg/tonne in 2025).",
        source_url=DESNZ_2025_URL,
        effective_from="2025-01-01",
        effective_to="2025-12-31",
        version_tag="DESNZ 2025",
        is_illustrative=False,
        review_status="reference_unverified",
        aliases=("recycled_transport_sorting",),
        notes=(
            "Transport + sorting overhead ONLY (excludes avoided virgin production credits per GHG Protocol). "
            "Legacy preset 0.09 kg CO2e/kg is ~19x higher; verify specific waste material row & Indian haul distance before approval."
        ),
        authority="UK Department for Energy Security and Net Zero (DESNZ)",
        page_or_table="Waste disposal — Closed-loop / Open-loop",
        original_unit="tonne",
        conversion_factor=Decimal("0.001"),
        conversion_note="4.65 kg CO2e/tonne * 0.001 t/kg = 0.00465 kg CO2e/kg.",
        methodology="DESNZ 2025 Scope 3 Cat 5 cut-off recycling transport & sorting",
        verification_state="verified_primary",
        applicability_status="foreign_proxy_uk",
    ),
)

# ---------------------------------------------------------------------------
# Audit Guidance Catalog (range-only, supplier EPD required, CALC-06,
# thresholds, and items needing primary verification — NO fabricated values!)
# ---------------------------------------------------------------------------
FACTOR_AUDIT_GUIDANCE: Tuple[Dict[str, Any], ...] = (
    {
        "topic": "india_green_steel_taxonomy",
        "category": "material",
        "status": "threshold_benchmark_not_factor",
        "authority": "Ministry of Steel, Government of India (Dec 2024)",
        "source_url": STEEL_GOV_IN_URL,
        "summary": (
            "Threshold/rating taxonomy (NOT a single emission factor): <2.2 tCO2e/tfs qualifies as Green Steel; "
            "5-star <=1.6, 4-star >1.6-2.0, 3-star >2.0-2.2 tCO2e/tfs (Scope 1+2+limited Scope 3; nodal agency NISST). "
            "Use supplier-certified plant intensity or worldsteel route benchmark."
        ),
    },
    {
        "topic": "cea_national_vs_legacy_regional_grids",
        "category": "grid",
        "status": "verified_caveat",
        "authority": "Central Electricity Authority (CEA), India",
        "source_url": CEA_BASELINE_URL,
        "summary": (
            "India operates a single synchronized national grid in CEA v20-v22 (v22.0: 0.675, v21.0: 0.710, v20.0: 0.727/0.716 caveat tCO2/MWh; CO2-only). "
            "Legacy regional presets (INDIA_WEST 0.81, INDIA_NORTH 0.84, INDIA_SOUTH 0.72, INDIA_EAST 0.95) are unverified presets."
        ),
    },
    {
        "topic": "calc_06_natural_gas_2_05_vs_2_75",
        "category": "fuel",
        "status": "resolved",
        "authority": "UK DESNZ 2025 / stoichiometry",
        "source_url": DESNZ_2025_URL,
        "summary": (
            "2.75 kg CO2/kg is the stoichiometric MASS-based factor for pure methane (CH4, 75% C * 44/12). "
            "2.05 kg CO2e/m3 aligns closely with volumetric UK DESNZ 2025 natural gas (2.06672 kg CO2e/m3; supersedes DEFRA/BEIS 2022 2.01574)."
        ),
    },
    {
        "topic": "calc_06_biomass_0_08_vs_0_05",
        "category": "fuel",
        "status": "resolved",
        "authority": "GHG Protocol / IPCC 2006 & 2019 Refinement / UK DESNZ 2025",
        "source_url": DESNZ_2025_URL,
        "summary": (
            "Scope 1 biomass combustion includes CH4+N2O ONLY (DESNZ 2025 wood pellets: 0.05519 kg CO2e/kg, aligning with doc ~0.05 vs preset 0.08). "
            "Direct biogenic CO2 (1.67718 kg CO2/kg for wood pellets) MUST be reported separately as a memo item outside Scope 1."
        ),
    },
    {
        "topic": "indian_coal_ncv_caveat",
        "category": "fuel",
        "status": "supplier_test_recommended",
        "authority": "CEA User Guide / India NATCOM / GHG Platform India",
        "source_url": CEA_BASELINE_URL,
        "summary": (
            "Indian high-ash domestic thermal coal (30-45% ash) varies widely in calorific value "
            "(CEA GCV basis 90.6 kg CO2/GJ, oxidation factor 0.98; non-coking NCV default ~17.09 TJ/kt / 19.6 GJ/t). "
            "Prefer supplier lab GCV/NCV test over UK industrial coal proxy (2.39529 kg CO2e/kg)."
        ),
    },
    {
        "topic": "aluminium_primary_and_recycled",
        "category": "material",
        "status": "RANGE_ONLY / supplier_epd_required",
        "authority": "International Aluminium Institute (IAI)",
        "source_url": None,
        "range_kg_co2e_per_kg": "14.4 - 14.8 (primary global avg cradle-to-gate; recycled ~90-95% lower)",
        "summary": "Electrolysis (~11.2-12.8 kg CO2e/kg) depends heavily on smelter electricity mix. Supplier EPD required.",
    },
    {
        "topic": "packaging_cardboard",
        "category": "material",
        "status": "RANGE_ONLY / supplier_epd_required",
        "authority": "UK DESNZ 2025 Material use (Paper and board)",
        "source_url": DESNZ_2025_URL,
        "range_kg_co2e_per_kg": "1.05 - 1.07 (closed-loop recycled) to 1.15 - 1.20+ (virgin)",
        "summary": "Exact spreadsheet row not verified verbatim in search; confirm recycled vs virgin fiber grade or use supplier EPD.",
    },
    {
        "topic": "raw_cotton",
        "category": "material",
        "status": "RANGE_ONLY / supplier_epd_required",
        "authority": "LCA / textile industry literature",
        "source_url": None,
        "range_kg_co2e_per_kg": "1.5 - 7.0 (1.8-3.5 field-to-gin; higher incl. spinning/dyeing)",
        "summary": "Varies widely by irrigation, fertilizer, yield, and spinning/dyeing boundary. No single universal factor.",
    },
    {
        "topic": "polyester_virgin_and_recycled",
        "category": "material",
        "status": "RANGE_ONLY / supplier_epd_required",
        "authority": "LCA / chemical industry literature",
        "source_url": None,
        "range_kg_co2e_per_kg": "3.5 - 7.0 (virgin) / 1.5 - 3.0 (rPET recycled)",
        "summary": "No single universal factor; obtain supplier EPD specifying virgin vs rPET feedstock and processing boundary.",
    },
    {
        "topic": "raw_milk",
        "category": "material",
        "status": "RANGE_ONLY / supplier_epd_required",
        "authority": "Dairy LCA literature (farm-gate)",
        "source_url": None,
        "range_kg_co2e_per_kg": "0.9 - 2.5",
        "summary": "Driven by enteric methane, feed mix, and yield per animal. No single universal factor.",
    },
    {
        "topic": "cement",
        "category": "material",
        "status": "RANGE_ONLY / supplier_epd_required",
        "authority": "Cement LCA / EPD literature",
        "source_url": None,
        "range_kg_co2e_per_kg": "0.80 - 0.93 (CEM I) / 0.45 - 0.65 (blended CEM II-IV)",
        "summary": "Depends strongly on clinker-to-cement ratio (fly ash / slag substitution). Supplier EPD required.",
    },
    {
        "topic": "pig_iron",
        "category": "material",
        "status": "RANGE_ONLY / supplier_epd_required",
        "authority": "worldsteel / industry LCA literature",
        "source_url": None,
        "range_kg_co2e_per_kg": "1.4 - 2.2 (BF-BOF typically 1.6-2.1)",
        "summary": "Route and coke/DRI feedstock dependent. Supplier EPD required.",
    },
    {
        "topic": "caustic_soda_reactive_dye_organic_solvents",
        "category": "material",
        "status": "needs_verification",
        "authority": None,
        "source_url": None,
        "summary": "Primary authoritative published source could not be verified verbatim via web search. Supplier SDS/EPD required.",
    },
    {
        "topic": "waste_vented",
        "category": "waste",
        "status": "needs_verification",
        "authority": None,
        "source_url": None,
        "summary": "No single universal venting factor exists — emissions depend entirely on gas species (e.g. CO2 vs CH4 vs VOC/solvent) and GWP basis.",
    },
    {
        "topic": "waste_discharged_high_cod_effluent",
        "category": "waste",
        "status": "needs_verification",
        "authority": "UK DESNZ 2025 (mains return only)",
        "source_url": DESNZ_2025_URL,
        "summary": (
            "DESNZ 2025 water treatment (0.17088 kg CO2e/m3) covers UK mains sewage return ONLY. "
            "Industrial ETP / untreated high-COD effluent generates anaerobic CH4 requiring IPCC wastewater methodology."
        ),
    },
)


def get_factor_audit_guidance() -> List[Dict[str, Any]]:
    return [dict(item) for item in FACTOR_AUDIT_GUIDANCE]


def get_verified_published_reference_factors() -> List[FactorEntry]:
    return list(VERIFIED_PUBLISHED_REFERENCE_FACTORS)


def get_demo_v1_factors() -> List[FactorEntry]:
    return list(DEMO_V1_FACTORS)


def get_reference_preset_factors() -> List[FactorEntry]:
    return list(REFERENCE_PRESET_FACTORS)


def list_factors(
    *,
    version_tag: Optional[str] = None,
    scope: Optional[int] = None,
    category: Optional[str] = None,
    geography: Optional[str] = None,
    include_illustrative: bool = True,
    include_demo: bool = False,
    review_status: Optional[str] = None,
    custom_factors: Optional[Sequence[FactorEntry]] = None,
) -> List[FactorEntry]:
    pool: List[FactorEntry] = []
    if include_demo:
        pool.extend(DEMO_V1_FACTORS)
    pool.extend(REFERENCE_PRESET_FACTORS)
    if custom_factors:
        pool.extend(custom_factors)

    results: List[FactorEntry] = []
    for entry in pool:
        if version_tag and entry.version_tag != version_tag:
            continue
        if scope is not None and entry.scope != scope:
            continue
        if category and entry.category.lower() != category.lower():
            continue
        if geography and entry.geography.upper() != geography.upper():
            continue
        if not include_illustrative and entry.is_illustrative:
            continue
        if review_status and entry.review_status.lower() != review_status.lower():
            continue
        results.append(entry)
    return results


def _is_effective(entry: FactorEntry, effective_date: Optional[date]) -> bool:
    if effective_date is None:
        return True
    start = _parse_iso_date(entry.effective_from)
    end = _parse_iso_date(entry.effective_to)
    if start is not None and effective_date < start:
        return False
    if end is not None and effective_date > end:
        return False
    return True


def _factor_from_obj(item: Any) -> FactorEntry:
    if isinstance(item, FactorEntry):
        return item
    if isinstance(item, dict):
        return FactorEntry(
            code=str(item["code"]),
            activity=str(item["activity"]),
            scope=int(item["scope"]),
            category=str(item.get("category", "material")),
            geography=str(item.get("geography", "GLOBAL")),
            unit=str(item["unit"]),
            year=int(item.get("year", 2026)),
            value=Decimal(str(item["value"])),
            ghg_basis=str(item.get("ghg_basis", f"kg CO2e / {item['unit']}")),
            publication=str(item.get("publication", "Custom Import")),
            source_citation=str(item.get("source_citation", "")),
            source_url=item.get("source_url") or None,
            effective_from=item.get("effective_from") or None,
            effective_to=item.get("effective_to") or None,
            version_tag=str(item.get("version_tag", "custom")),
            is_illustrative=bool(item.get("is_illustrative", False)),
            review_status=str(item.get("review_status", "draft")),
            aliases=tuple(item.get("aliases") or ()),
            notes=str(item.get("notes", "")),
            authority=str(item.get("authority", "")),
            page_or_table=item.get("page_or_table") or None,
            original_unit=item.get("original_unit") or None,
            conversion_factor=(
                Decimal(str(item["conversion_factor"]))
                if item.get("conversion_factor") is not None
                else None
            ),
            conversion_note=item.get("conversion_note") or None,
            methodology=item.get("methodology") or None,
            verification_state=str(item.get("verification_state") or "unverified"),
            biogenic_co2_memo_per_unit=(
                Decimal(str(item["biogenic_co2_memo_per_unit"]))
                if item.get("biogenic_co2_memo_per_unit") is not None
                else None
            ),
            applicability_status=str(item.get("applicability_status") or "unspecified"),
        )
    # ORM / generic object support
    raw_aliases = getattr(item, "aliases", None) or ()
    conv_raw = getattr(item, "conversion_factor", None)
    bio_raw = getattr(item, "biogenic_co2_memo_per_unit", None)
    return FactorEntry(
        code=str(getattr(item, "code")),
        activity=str(getattr(item, "activity")),
        scope=int(getattr(item, "scope")),
        category=str(getattr(item, "category", "material")),
        geography=str(getattr(item, "geography", "GLOBAL")),
        unit=str(getattr(item, "unit")),
        year=int(getattr(item, "year", 2026)),
        value=Decimal(str(getattr(item, "value"))),
        ghg_basis=str(getattr(item, "ghg_basis", f"kg CO2e / {getattr(item, 'unit')}")),
        publication=str(getattr(item, "publication", "Custom Factor")),
        source_citation=str(getattr(item, "source_citation", "")),
        source_url=getattr(item, "source_url", None) or None,
        effective_from=str(getattr(item, "effective_from")) if getattr(item, "effective_from", None) else None,
        effective_to=str(getattr(item, "effective_to")) if getattr(item, "effective_to", None) else None,
        version_tag=str(getattr(item, "version_tag", "custom")),
        is_illustrative=bool(getattr(item, "is_illustrative", False)),
        review_status=str(getattr(item, "review_status", "approved")),
        aliases=tuple(raw_aliases),
        notes=str(getattr(item, "notes", "")),
        authority=str(getattr(item, "authority", "") or getattr(item, "publication", "")),
        page_or_table=getattr(item, "page_or_table", None) or None,
        original_unit=getattr(item, "original_unit", None) or None,
        conversion_factor=Decimal(str(conv_raw)) if conv_raw is not None else None,
        conversion_note=getattr(item, "conversion_note", None) or None,
        methodology=getattr(item, "methodology", None) or None,
        verification_state=str(getattr(item, "verification_state", None) or "unverified"),
        biogenic_co2_memo_per_unit=Decimal(str(bio_raw)) if bio_raw is not None else None,
        applicability_status=str(getattr(item, "applicability_status", None) or "unspecified"),
    )


def resolve_factor(
    activity: str,
    *,
    unit: Optional[str] = None,
    scope: Optional[int] = None,
    category: Optional[str] = None,
    geography: Optional[str] = None,
    version_tag: Optional[str] = None,
    factors: Optional[Sequence[Any]] = None,
    effective_date: Optional[date | str] = None,
    allow_substring: bool = True,
    raise_on_missing: bool = True,
) -> Optional[FactorEntry]:
    """Resolves a versioned factor strictly.

    Never silently falls back to ``general: 1.50`` or zero. Raises
    :class:`MissingFactorError` when no compatible factor matches (unless
    ``raise_on_missing=False``).
    """
    norm_query = normalize_activity_key(activity)
    if not norm_query:
        if raise_on_missing:
            raise MissingFactorError(activity, unit=unit, geography=geography, version_tag=version_tag, reason="Blank activity name.")
        return None

    parsed_date = (
        date.fromisoformat(effective_date)
        if isinstance(effective_date, str) and effective_date.strip()
        else (effective_date if isinstance(effective_date, date) else None)
    )

    if factors is not None:
        pool = [_factor_from_obj(f) for f in factors]
    elif version_tag == DEMO_V1_VERSION:
        pool = list(DEMO_V1_FACTORS)
    else:
        pool = list(REFERENCE_PRESET_FACTORS)

    candidates: List[FactorEntry] = []
    for entry in pool:
        if entry.review_status in ("rejected", "deprecated", "retired"):
            continue
        if version_tag and entry.version_tag != version_tag:
            continue
        if scope is not None and entry.scope != scope:
            continue
        if category and entry.category.lower() != category.lower():
            # Allow "water" category when querying "material"
            if not (category.lower() == "material" and entry.category.lower() == "water"):
                continue
        if not _is_effective(entry, parsed_date):
            continue
        candidates.append(entry)

    # Geography preference: exact match first, then INDIA / GLOBAL fallback within matching entries
    geo_upper = geography.upper() if geography else None

    def _status_rank(entry: FactorEntry) -> int:
        # Approved factors MUST always outrank demo/reference/pending/draft factors!
        rs = (entry.review_status or "").lower()
        if rs == "approved":
            return 0
        if rs == "illustrative_demo":
            return 1
        if rs == "reference_unverified":
            return 2
        if rs == "pending_review":
            return 3
        return 4

    def _geo_rank(entry: FactorEntry) -> int:
        if not geo_upper:
            return 0
        eg = entry.geography.upper()
        if eg == geo_upper:
            return 0
        if geo_upper.startswith("INDIA") and eg == "INDIA":
            return 1
        if eg == "GLOBAL":
            return 2
        return 3

    def _matches_exact(entry: FactorEntry) -> bool:
        keys = {normalize_activity_key(entry.code), normalize_activity_key(entry.activity)}
        keys.update(normalize_activity_key(a) for a in entry.aliases)
        return norm_query in keys

    exact_matches = [e for e in candidates if _matches_exact(e)]
    matched_entry: Optional[FactorEntry] = None

    if exact_matches:
        exact_matches.sort(key=lambda e: (_status_rank(e), _geo_rank(e), -e.year))
        matched_entry = exact_matches[0]
    elif allow_substring:
        # Approved status outranks draft/reference; longest matching key wins within same status rank.
        sub_matches: List[Tuple[int, int, int, int, FactorEntry]] = []
        for entry in candidates:
            keys = [normalize_activity_key(entry.activity)] + [
                normalize_activity_key(a) for a in entry.aliases
            ]
            best_len = 0
            for k in keys:
                if k and len(k) >= 3 and k in norm_query:
                    if len(k) > best_len:
                        best_len = len(k)
            if best_len > 0:
                sub_matches.append((_status_rank(entry), -best_len, _geo_rank(entry), -entry.year, entry))
        if sub_matches:
            sub_matches.sort(key=lambda t: (t[0], t[1], t[2], t[3]))
            matched_entry = sub_matches[0][4]

    if matched_entry is None:
        if raise_on_missing:
            raise MissingFactorError(
                activity,
                unit=unit,
                geography=geography,
                version_tag=version_tag,
                reason="No matching emission factor found for activity.",
            )
        return None

    if unit is not None and str(unit).strip():
        req_unit = _canonical_unit_label(unit)
        fac_unit = _canonical_unit_label(matched_entry.unit)
        if req_unit != fac_unit:
            reason = (
                f"Unit mismatch for factor {matched_entry.code!r}: "
                f"activity unit is {unit!r} (normalized {req_unit!r}), "
                f"factor expects {matched_entry.unit!r} (normalized {fac_unit!r})."
            )
            if raise_on_missing:
                raise MissingFactorError(
                    activity,
                    unit=unit,
                    geography=geography,
                    version_tag=version_tag,
                    reason=reason,
                )
            return None

    return matched_entry


def snapshot_factor_ref(factor: FactorEntry) -> Dict[str, Any]:
    """Captures an immutable factor snapshot reference stored with calculations."""
    return {
        "code": factor.code,
        "activity": factor.activity,
        "scope": factor.scope,
        "category": factor.category,
        "geography": factor.geography,
        "unit": factor.unit,
        "year": factor.year,
        "value": str(factor.value),
        "ghg_basis": factor.ghg_basis,
        "publication": factor.publication,
        "authority": factor.authority or factor.publication,
        "source_citation": factor.source_citation,
        "source_url": factor.source_url,
        "page_or_table": factor.page_or_table,
        "effective_from": factor.effective_from,
        "effective_to": factor.effective_to,
        "version_tag": factor.version_tag,
        "original_unit": factor.original_unit or factor.unit,
        "conversion_factor": str(factor.conversion_factor) if factor.conversion_factor is not None else None,
        "conversion_note": factor.conversion_note,
        "methodology": factor.methodology,
        "verification_state": factor.verification_state,
        "biogenic_co2_memo_per_unit": (
            str(factor.biogenic_co2_memo_per_unit)
            if factor.biogenic_co2_memo_per_unit is not None
            else None
        ),
        "is_illustrative": factor.is_illustrative,
        "review_status": factor.review_status,
    }


def validate_factor_payload(
    raw: Dict[str, Any],
    *,
    default_version_tag: str = "custom-import",
) -> Tuple[Optional[FactorEntry], List[str]]:
    """Validates an imported factor record without inventing missing values or URLs."""
    errors: List[str] = []

    code = str(raw.get("code") or "").strip()
    activity = str(raw.get("activity") or "").strip()
    if not activity:
        errors.append("Missing required field: activity.")
    if not code:
        code = f"custom_{normalize_activity_key(activity)}" if activity else ""
    if not code:
        errors.append("Missing required field: code.")

    try:
        scope = int(raw.get("scope"))  # type: ignore[arg-type]
        if scope not in ALLOWED_SCOPES:
            errors.append(f"Invalid scope {scope!r}; must be 1, 2, or 3.")
    except (TypeError, ValueError):
        scope = 0
        errors.append("Invalid or missing scope; must be 1, 2, or 3.")

    category = str(raw.get("category") or "material").strip().lower()
    geography = str(raw.get("geography") or "").strip()
    if not geography:
        errors.append("Missing required field: geography.")

    unit_raw_str = str(raw.get("unit") or "").strip()
    unit = unit_raw_str
    if not unit_raw_str:
        errors.append("Missing required field: unit.")
    else:
        from .emission_engine import UnitConversionError, normalize_to_base_unit

        # Accept ratio notation like "kg CO2e/kWh", "kg CO2e / L", "kgCO2e/kg", "kg CO2/m3"
        # and normalize strictly to the bare activity unit without altering the numeric value.
        if "/" in unit_raw_str:
            parts = unit_raw_str.split("/", 1)
            num_norm = re.sub(r"\s+", "", parts[0]).lower().replace("₂", "2")
            denom = parts[1].strip()
            if num_norm not in ("kgco2e", "kgco2"):
                errors.append(
                    f"Unsupported factor unit numerator in {unit_raw_str!r}; "
                    "factor values must be expressed per kg CO2e (e.g. 'kWh', 'L', 'kg', 'm3', or 'kg CO2e/kWh')."
                )
            elif not denom:
                errors.append(f"Missing denominator activity unit in {unit_raw_str!r}.")
            else:
                try:
                    normalize_to_base_unit(Decimal("1"), denom)
                    unit = denom
                except UnitConversionError as exc:
                    errors.append(f"Unsupported denominator activity unit {denom!r} in {unit_raw_str!r}: {exc.reason}")
        else:
            try:
                normalize_to_base_unit(Decimal("1"), unit_raw_str)
            except UnitConversionError as exc:
                errors.append(f"Unsupported or incompatible factor unit {unit_raw_str!r}: {exc.reason}")

    try:
        year = int(raw.get("year"))  # type: ignore[arg-type]
        if year < 1990 or year > 2100:
            errors.append(f"Year {year} out of supported range (1990-2100).")
    except (TypeError, ValueError):
        year = 0
        errors.append("Invalid or missing year.")

    raw_value = raw.get("value")
    value: Optional[Decimal] = None
    if raw_value is None or str(raw_value).strip() == "":
        errors.append("Missing required field: value.")
    elif isinstance(raw_value, bool):
        errors.append("Factor value cannot be boolean.")
    else:
        try:
            candidate = Decimal(str(raw_value).strip())
            if not candidate.is_finite():
                errors.append("Factor value must be finite.")
            elif candidate < Decimal("0"):
                errors.append("Factor value cannot be negative.")
            else:
                value = candidate
        except InvalidOperation:
            errors.append(f"Invalid numeric factor value: {raw_value!r}.")

    source_url_raw = raw.get("source_url")
    source_url: Optional[str] = None
    if source_url_raw is not None and str(source_url_raw).strip() != "":
        candidate_url = str(source_url_raw).strip()
        if not _is_safe_http_url(candidate_url):
            errors.append(f"Invalid source_url {candidate_url!r}; must start with http:// or https://.")
        else:
            source_url = candidate_url

    eff_from_raw = str(raw.get("effective_from") or "").strip() or None
    eff_to_raw = str(raw.get("effective_to") or "").strip() or None
    eff_from_date: Optional[date] = None
    eff_to_date: Optional[date] = None
    if eff_from_raw:
        try:
            eff_from_date = date.fromisoformat(eff_from_raw)
        except ValueError:
            errors.append(f"Invalid effective_from date {eff_from_raw!r}; expected YYYY-MM-DD.")
    if eff_to_raw:
        try:
            eff_to_date = date.fromisoformat(eff_to_raw)
        except ValueError:
            errors.append(f"Invalid effective_to date {eff_to_raw!r}; expected YYYY-MM-DD.")
    if eff_from_date and eff_to_date and eff_from_date > eff_to_date:
        errors.append("effective_from must be on or before effective_to.")

    review_status = str(raw.get("review_status") or "pending_review").strip().lower()
    if review_status not in ALLOWED_REVIEW_STATUSES:
        errors.append(f"Invalid review_status {review_status!r}.")

    version_tag = str(raw.get("version_tag") or default_version_tag).strip() or default_version_tag
    publication = str(raw.get("publication") or "").strip()
    source_citation = str(raw.get("source_citation") or "").strip()

    aliases_raw = raw.get("aliases")
    aliases: Tuple[str, ...] = ()
    if isinstance(aliases_raw, str) and aliases_raw.strip():
        aliases = tuple(a.strip() for a in aliases_raw.split("|") if a.strip())
    elif isinstance(aliases_raw, (list, tuple)):
        aliases = tuple(str(a).strip() for a in aliases_raw if str(a).strip())

    is_illustrative_raw = raw.get("is_illustrative", False)
    if isinstance(is_illustrative_raw, str):
        is_illustrative = is_illustrative_raw.strip().lower() in ("true", "1", "yes")
    else:
        is_illustrative = bool(is_illustrative_raw)

    verification_state_raw = raw.get("verification_state")
    verification_state = (
        str(verification_state_raw).strip().lower()
        if verification_state_raw is not None and str(verification_state_raw).strip() != ""
        else ("illustrative" if is_illustrative else "org_custom")
    )
    if verification_state not in ALLOWED_VERIFICATION_STATES:
        errors.append(
            f"Invalid verification_state {verification_state!r}; expected one of {sorted(ALLOWED_VERIFICATION_STATES)}."
        )

    conversion_factor: Optional[Decimal] = None
    conv_raw = raw.get("conversion_factor")
    if conv_raw is not None and str(conv_raw).strip() != "":
        if isinstance(conv_raw, bool):
            errors.append("conversion_factor cannot be boolean.")
        else:
            try:
                conv_dec = Decimal(str(conv_raw).strip())
                if not conv_dec.is_finite() or conv_dec <= Decimal("0"):
                    errors.append("conversion_factor must be a finite positive number.")
                else:
                    conversion_factor = conv_dec
            except InvalidOperation:
                errors.append(f"Invalid numeric conversion_factor: {conv_raw!r}.")

    biogenic_memo: Optional[Decimal] = None
    bio_raw = raw.get("biogenic_co2_memo_per_unit")
    if bio_raw is not None and str(bio_raw).strip() != "":
        if isinstance(bio_raw, bool):
            errors.append("biogenic_co2_memo_per_unit cannot be boolean.")
        else:
            try:
                bio_dec = Decimal(str(bio_raw).strip())
                if not bio_dec.is_finite() or bio_dec < Decimal("0"):
                    errors.append("biogenic_co2_memo_per_unit must be a finite non-negative number.")
                else:
                    biogenic_memo = bio_dec
            except InvalidOperation:
                errors.append(f"Invalid numeric biogenic_co2_memo_per_unit: {bio_raw!r}.")

    if errors or value is None:
        return None, errors

    entry = FactorEntry(
        code=code,
        activity=activity,
        scope=scope,
        category=category,
        geography=geography,
        unit=unit,
        year=year,
        value=value,
        ghg_basis=str(raw.get("ghg_basis") or f"kg CO2e / {unit}").strip(),
        publication=publication or "Authorised Custom Import",
        source_citation=source_citation,
        source_url=source_url,
        effective_from=eff_from_raw,
        effective_to=eff_to_raw,
        version_tag=version_tag,
        is_illustrative=is_illustrative,
        review_status=review_status,
        aliases=aliases,
        notes=str(raw.get("notes") or "").strip(),
        authority=str(raw.get("authority") or publication or "Authorised Custom Import").strip(),
        page_or_table=str(raw.get("page_or_table") or "").strip() or None,
        original_unit=str(raw.get("original_unit") or unit_raw_str or unit).strip() or None,
        conversion_factor=conversion_factor,
        conversion_note=str(raw.get("conversion_note") or "").strip() or None,
        methodology=str(raw.get("methodology") or "").strip() or None,
        verification_state=verification_state,
        biogenic_co2_memo_per_unit=biogenic_memo,
        applicability_status=str(raw.get("applicability_status") or "org_custom").strip(),
    )
    return entry, []


def parse_factor_csv(
    csv_text: str,
    *,
    default_version_tag: str = "custom-import",
) -> Dict[str, Any]:
    """Parses RFC-4180 CSV factor imports with row-level validation."""
    cleaned = csv_text.lstrip("\ufeff")
    if not cleaned.strip():
        return {"valid": [], "errors": [{"row": 0, "messages": ["CSV content is empty."]}]}

    reader = csv.DictReader(io.StringIO(cleaned))
    if not reader.fieldnames:
        return {"valid": [], "errors": [{"row": 0, "messages": ["CSV header row is missing."]}]}

    valid: List[FactorEntry] = []
    errors: List[Dict[str, Any]] = []
    seen_codes: set[Tuple[str, str]] = set()

    for idx, row in enumerate(reader, start=2):
        if not any(v and str(v).strip() for v in row.values()):
            continue
        norm_row = {str(k).strip().lower(): v for k, v in row.items() if k is not None}
        entry, row_errors = validate_factor_payload(norm_row, default_version_tag=default_version_tag)
        if entry is not None:
            key = (entry.code, entry.version_tag)
            if key in seen_codes:
                errors.append(
                    {
                        "row": idx,
                        "messages": [f"Duplicate factor code/version in import: {entry.code} ({entry.version_tag})."],
                    }
                )
                continue
            seen_codes.add(key)
            valid.append(entry)
        else:
            errors.append({"row": idx, "messages": row_errors})

    return {"valid": valid, "errors": errors}


def parse_factor_json(
    json_text: str,
    *,
    default_version_tag: str = "custom-import",
) -> Dict[str, Any]:
    """Parses JSON array (or {'factors': [...]}) factor imports with validation."""
    try:
        parsed = json.loads(json_text.lstrip("\ufeff"))
    except json.JSONDecodeError as exc:
        return {"valid": [], "errors": [{"row": 0, "messages": [f"The import format could not be read: {exc.msg}."]}]}

    if isinstance(parsed, dict) and isinstance(parsed.get("factors"), list):
        items = parsed["factors"]
    elif isinstance(parsed, list):
        items = parsed
    else:
        return {
            "valid": [],
            "errors": [{"row": 0, "messages": ["Provide a list of emission factors using the example format."]}],
        }

    valid: List[FactorEntry] = []
    errors: List[Dict[str, Any]] = []
    seen_codes: set[Tuple[str, str]] = set()

    for idx, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            errors.append({"row": idx, "messages": ["Enter each emission factor as one entry using the example format."]})
            continue
        entry, row_errors = validate_factor_payload(item, default_version_tag=default_version_tag)
        if entry is not None:
            key = (entry.code, entry.version_tag)
            if key in seen_codes:
                errors.append(
                    {
                        "row": idx,
                        "messages": [f"Duplicate factor code/version in import: {entry.code} ({entry.version_tag})."],
                    }
                )
                continue
            seen_codes.add(key)
            valid.append(entry)
        else:
            errors.append({"row": idx, "messages": row_errors})

    return {"valid": valid, "errors": errors}


def review_factor_entry(
    factor: FactorEntry,
    new_status: str,
    *,
    reviewer_note: str = "",
) -> FactorEntry:
    """Transitions a factor's review status without altering its versioned numeric value."""
    target = (new_status or "").strip().lower()
    if target not in ALLOWED_REVIEW_STATUSES:
        raise ValueError(f"Unsupported review status: {new_status!r}.")
    allowed = ALLOWED_REVIEW_TRANSITIONS.get(factor.review_status, frozenset())
    if target not in allowed:
        raise ValueError(
            f"Cannot transition factor {factor.code!r} ({factor.version_tag}) "
            f"from {factor.review_status!r} to {target!r}."
        )
    merged_note = factor.notes
    if reviewer_note.strip():
        merged_note = (f"{merged_note} | Review: {reviewer_note.strip()}").strip(" |")
    return replace(factor, review_status=target, notes=merged_note)


def export_factors_dict(factors: Iterable[FactorEntry]) -> List[Dict[str, Any]]:
    return [f.to_dict() for f in factors]
