"""Electricity tariff component breakdown and billing calculations.

Fixes BUG-05 by keeping energy charges, fixed/demand charges, fuel surcharge,
and electricity duty/taxes separate, computing BOTH energy-only rate/kWh and
all-in effective rate/kWh with explicit explanation and zero-kWh guards.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Optional

from ..models.schemas import TariffSchedule
from .emission_engine import round_decimal, to_decimal

_ZERO = Decimal("0")
_HUNDRED = Decimal("100")
_GUJARAT_DUTY_RATE = Decimal("0.15")

# Documented reference schedules (illustrative reference rates — verify against actual utility bill)
GERC_TARIFFS: Dict[str, Dict[str, Any]] = {
    "HTP-I": {
        "regulatory_body": "GERC (Gujarat Electricity Regulatory Commission)",
        "category": "HTP-I (High Tension Industrial Continuous - 11kV/66kV)",
        "base_energy_rate_inr_per_kwh": 5.10,
        "fsa_rate_inr_per_kwh": 2.85,
        "demand_charge_inr_per_kva_month": 200.0,
        "effective_rate_inr_per_kwh": 8.42,
        "green_tariff_concession_inr": 0.50,
        "solar_net_metering_settlement_inr_per_kwh": 2.25,
        "notes": [
            "Reference benchmark only; always enter actual bill line items to compute exact plant tariff.",
            "Energy-only rate (Rs 5.10/kWh) excludes fuel surcharge (FSA Rs 2.85/kWh), fixed demand charges, and 15% state electricity duty.",
            "Note: Rs 5.10 + Rs 2.85 = Rs 7.95/kWh before demand charges and 15% duty (which bring variable charges alone to ~Rs 9.14/kWh); legacy benchmark 8.42 is retained only as a documented pre-duty reference.",
        ],
    },
    "LTMD": {
        "regulatory_body": "GERC (Gujarat Electricity Regulatory Commission)",
        "category": "LTMD (Low Tension Maximum Demand Industrial - 415V)",
        "base_energy_rate_inr_per_kwh": 4.85,
        "fsa_rate_inr_per_kwh": 2.85,
        "demand_charge_inr_per_kva_month": 150.0,
        "effective_rate_inr_per_kwh": 8.15,
        "green_tariff_concession_inr": 0.40,
        "solar_net_metering_settlement_inr_per_kwh": 2.25,
        "notes": [
            "Reference benchmark only; enter actual bill components for exact energy vs all-in effective rates.",
            "Energy-only rate (Rs 4.85/kWh) excludes FSA (Rs 2.85/kWh), fixed demand charges, and electricity duty.",
        ],
    },
}


def get_tariff_schedule(category: str = "HTP-I") -> TariffSchedule:
    data = GERC_TARIFFS.get((category or "HTP-I").upper(), GERC_TARIFFS["HTP-I"])
    return TariffSchedule(**data)


def decompose_electricity_bill(
    consumption_kwh: Any,
    *,
    energy_charge_inr: Any = None,
    fixed_demand_charge_inr: Any = None,
    fuel_surcharge_inr: Any = None,
    duty_tax_inr: Any = None,
    other_charges_inr: Any = None,
    rebates_inr: Any = None,
    total_bill_inr: Any = None,
) -> Dict[str, Any]:
    """Separates bill components and calculates both energy-only and all-in effective rates.

    Never forces hardcoded rates such as 12.81 or 8.42. Guards division by zero
    when ``consumption_kwh`` is 0 or ``None``.
    """
    kwh = to_decimal(consumption_kwh)
    energy_ch = to_decimal(energy_charge_inr)
    fixed_ch = to_decimal(fixed_demand_charge_inr)
    fsa_ch = to_decimal(fuel_surcharge_inr)
    duty_ch = to_decimal(duty_tax_inr)
    other_ch = to_decimal(other_charges_inr)
    rebates = to_decimal(rebates_inr)
    total_bill = to_decimal(total_bill_inr)

    warnings: List[str] = []
    components_present = [c for c in (energy_ch, fixed_ch, fsa_ch, duty_ch, other_ch, rebates) if c is not None]
    computed_total: Optional[Decimal] = None
    if components_present:
        computed_total = (
            (energy_ch or _ZERO)
            + (fixed_ch or _ZERO)
            + (fsa_ch or _ZERO)
            + (duty_ch or _ZERO)
            + (other_ch or _ZERO)
            - (rebates or _ZERO)
        )
    if total_bill is None:
        total_bill = computed_total
    elif computed_total is not None and abs(total_bill - computed_total) > Decimal("1"):
        warnings.append(
            f"Stated total bill (INR {round_decimal(total_bill, 2)}) differs from sum of "
            f"entered components (INR {round_decimal(computed_total, 2)}) by "
            f"INR {round_decimal(total_bill - computed_total, 2)}."
        )

    energy_rate: Optional[Decimal] = None
    variable_rate: Optional[Decimal] = None
    all_in_rate: Optional[Decimal] = None
    diff_inr: Optional[Decimal] = None
    diff_per_kwh: Optional[Decimal] = None
    fixed_tax_share_pct: Optional[Decimal] = None

    if kwh is None or kwh <= _ZERO:
        warnings.append("Cannot compute per-kWh rates when consumption_kwh is zero or missing.")
    else:
        if energy_ch is not None:
            energy_rate = energy_ch / kwh
        if energy_ch is not None or fsa_ch is not None:
            variable_rate = ((energy_ch or _ZERO) + (fsa_ch or _ZERO)) / kwh
        if total_bill is not None:
            all_in_rate = total_bill / kwh
        if total_bill is not None and energy_ch is not None:
            diff_inr = total_bill - energy_ch
            diff_per_kwh = diff_inr / kwh
        if total_bill is not None and total_bill > _ZERO:
            non_energy = (fixed_ch or _ZERO) + (duty_ch or _ZERO) + (other_ch or _ZERO)
            fixed_tax_share_pct = (non_energy / total_bill) * _HUNDRED

    explanation_parts: List[str] = []
    if energy_rate is not None and all_in_rate is not None:
        explanation_parts.append(
            f"Energy-only rate is INR {round_decimal(energy_rate, 2)}/kWh "
            f"while all-in effective rate is INR {round_decimal(all_in_rate, 2)}/kWh."
        )
        if diff_per_kwh is not None:
            explanation_parts.append(
                f"Difference of INR {round_decimal(diff_per_kwh, 2)}/kWh "
                f"(INR {round_decimal(diff_inr or _ZERO, 2)} total) reflects non-energy items "
                f"(fixed/demand charges, fuel surcharge/FSA, electricity duty/taxes, other charges/rebates)."
            )
    elif all_in_rate is not None:
        explanation_parts.append(
            f"All-in effective rate is INR {round_decimal(all_in_rate, 2)}/kWh "
            f"(total bill divided by kWh). Enter energy charge separately to split energy-only vs fixed/tax rates."
        )
    elif energy_rate is not None:
        explanation_parts.append(
            f"Energy-only rate is INR {round_decimal(energy_rate, 2)}/kWh; total bill is missing so all-in effective rate cannot be computed."
        )
    else:
        explanation_parts.append("Insufficient bill data to compute electricity rates.")

    return {
        "consumption_kwh": float(round_decimal(kwh, 2)) if kwh is not None else None,
        "energy_charge_inr": float(round_decimal(energy_ch, 2)) if energy_ch is not None else None,
        "fixed_demand_charge_inr": float(round_decimal(fixed_ch, 2)) if fixed_ch is not None else None,
        "fuel_surcharge_inr": float(round_decimal(fsa_ch, 2)) if fsa_ch is not None else None,
        "duty_tax_inr": float(round_decimal(duty_ch, 2)) if duty_ch is not None else None,
        "other_charges_inr": float(round_decimal(other_ch, 2)) if other_ch is not None else None,
        "rebates_inr": float(round_decimal(rebates, 2)) if rebates is not None else None,
        "total_bill_inr": float(round_decimal(total_bill, 2)) if total_bill is not None else None,
        "energy_rate_per_kwh": float(round_decimal(energy_rate, 4)) if energy_rate is not None else None,
        "variable_rate_per_kwh": float(round_decimal(variable_rate, 4)) if variable_rate is not None else None,
        "all_in_effective_rate_per_kwh": float(round_decimal(all_in_rate, 4)) if all_in_rate is not None else None,
        "component_difference_inr": float(round_decimal(diff_inr, 2)) if diff_inr is not None else None,
        "component_difference_per_kwh": float(round_decimal(diff_per_kwh, 4)) if diff_per_kwh is not None else None,
        "non_energy_share_pct": float(round_decimal(fixed_tax_share_pct, 1)) if fixed_tax_share_pct is not None else None,
        "explanation": " ".join(explanation_parts),
        "warnings": warnings,
    }


def calculate_monthly_electricity_bill(
    consumption_kwh: float,
    demand_kva: float = 0.0,
    category: str = "HTP-I",
) -> Dict[str, Any]:
    """Calculates a reference monthly electricity bill using Decimal component math."""
    schedule = get_tariff_schedule(category)
    kwh = to_decimal(consumption_kwh) or _ZERO
    kva = to_decimal(demand_kva) or _ZERO
    base_rate = to_decimal(schedule.base_energy_rate_inr_per_kwh) or _ZERO
    fsa_rate = to_decimal(schedule.fsa_rate_inr_per_kwh) or _ZERO
    demand_rate = to_decimal(schedule.demand_charge_inr_per_kva_month) or _ZERO

    energy_charge = kwh * base_rate
    fsa_charge = kwh * fsa_rate
    demand_charge = kva * demand_rate
    subtotal = energy_charge + fsa_charge + demand_charge
    duty = subtotal * _GUJARAT_DUTY_RATE
    total = subtotal + duty

    breakdown = decompose_electricity_bill(
        kwh,
        energy_charge_inr=energy_charge,
        fuel_surcharge_inr=fsa_charge,
        fixed_demand_charge_inr=demand_charge,
        duty_tax_inr=duty,
        total_bill_inr=total,
    )
    # Preserve legacy keys alongside BUG-05 explicit component keys
    return {
        "energy_charge_inr": float(round_decimal(energy_charge, 2)),
        "fixed_demand_charge_inr": float(round_decimal(demand_charge, 2)),
        "fuel_surcharge_inr": float(round_decimal(fsa_charge, 2)),
        "duty_tax_inr": float(round_decimal(duty, 2)),
        "base_charge_inr": float(round_decimal(energy_charge, 2)),
        "fsa_charge_inr": float(round_decimal(fsa_charge, 2)),
        "demand_charge_inr": float(round_decimal(demand_charge, 2)),
        "electricity_duty_inr": float(round_decimal(duty, 2)),
        "total_bill_inr": float(round_decimal(total, 2)),
        "energy_rate_per_kwh": breakdown["energy_rate_per_kwh"],
        "all_in_effective_rate_per_kwh": breakdown["all_in_effective_rate_per_kwh"],
        "effective_rate_per_kwh": breakdown["all_in_effective_rate_per_kwh"],
        "explanation": breakdown["explanation"],
        "warnings": breakdown["warnings"],
    }


def compute_bill_savings_inr(
    kwh_saved: float,
    category: str = "HTP-I",
    tariff_rate_inr_per_kwh: Optional[Any] = None,
) -> float:
    """Computes saved bill amount using explicit tariff rate or documented schedule rate."""
    saved = to_decimal(kwh_saved) or _ZERO
    if tariff_rate_inr_per_kwh is not None:
        rate = to_decimal(tariff_rate_inr_per_kwh) or _ZERO
    else:
        schedule = get_tariff_schedule(category)
        rate = (
            (to_decimal(schedule.base_energy_rate_inr_per_kwh) or _ZERO)
            + (to_decimal(schedule.fsa_rate_inr_per_kwh) or _ZERO)
        )
    return float(round_decimal(saved * rate, 2))
