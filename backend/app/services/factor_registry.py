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
            "source_citation": self.source_citation,
            "source_url": self.source_url,
            "effective_from": self.effective_from,
            "effective_to": self.effective_to,
            "version_tag": self.version_tag,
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
            "CALC-06 discrepancy caveat: upstream documentation cites 2.75 kg CO2e/m3 "
            "while upstream code uses 2.05 kg CO2e/m3. Kept at 2.05 until verified "
            "against a primary publication; review before formal disclosure."
        ),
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
            "CALC-06 discrepancy caveat: upstream documentation cites 0.05 kg CO2e/kg "
            "while upstream code uses 0.08 kg CO2e/kg. Kept at 0.08 until verified "
            "against a primary publication (note biogenic CO2 reporting boundary)."
        ),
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
        )
    # ORM / generic object support
    raw_aliases = getattr(item, "aliases", None) or ()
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
        if entry.review_status in ("rejected", "deprecated"):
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
        exact_matches.sort(key=lambda e: (_geo_rank(e), -e.year))
        matched_entry = exact_matches[0]
    elif allow_substring:
        # Longest matching key wins so e.g. recycled_polyester beats polyester,
        # softened_water beats water, scrap_steel beats steel.
        sub_matches: List[Tuple[int, int, int, FactorEntry]] = []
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
                sub_matches.append((-best_len, _geo_rank(entry), -entry.year, entry))
        if sub_matches:
            sub_matches.sort(key=lambda t: (t[0], t[1], t[2]))
            matched_entry = sub_matches[0][3]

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
        "source_citation": factor.source_citation,
        "source_url": factor.source_url,
        "effective_from": factor.effective_from,
        "effective_to": factor.effective_to,
        "version_tag": factor.version_tag,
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

    unit = str(raw.get("unit") or "").strip()
    if not unit:
        errors.append("Missing required field: unit.")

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
        return {"valid": [], "errors": [{"row": 0, "messages": [f"Invalid JSON: {exc.msg}."]}]}

    if isinstance(parsed, dict) and isinstance(parsed.get("factors"), list):
        items = parsed["factors"]
    elif isinstance(parsed, list):
        items = parsed
    else:
        return {
            "valid": [],
            "errors": [{"row": 0, "messages": ["Expected a JSON array or an object with a 'factors' list."]}],
        }

    valid: List[FactorEntry] = []
    errors: List[Dict[str, Any]] = []
    seen_codes: set[Tuple[str, str]] = set()

    for idx, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            errors.append({"row": idx, "messages": ["Each factor entry must be a JSON object."]})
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
