from typing import Dict, Any
from ..models.schemas import TariffSchedule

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
            "Applicable to DGVCL, Torrent Power, PGVCL, UGVCL, and MGVCL industrial high-tension consumers.",
            "Effective rate includes base energy charges (Rs 5.10/kWh), fuel surcharge adjustment (FSA Rs 2.85/kWh), and 15% state electricity duty.",
            "BEE Star rated or high power factor (>0.95) plants receive a 0.5% incentive rebate on energy charges."
        ]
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
            "Applicable to small manufacturing workshops and light MSME fabrication units below 100 kVA connected load.",
            "Includes base rate (Rs 4.85/kWh) and fuel surcharge adjustment (Rs 2.85/kWh)."
        ]
    }
}

def get_tariff_schedule(category: str = "HTP-I") -> TariffSchedule:
    data = GERC_TARIFFS.get(category.upper(), GERC_TARIFFS["HTP-I"])
    return TariffSchedule(**data)

def calculate_monthly_electricity_bill(
    consumption_kwh: float,
    demand_kva: float = 0.0,
    category: str = "HTP-I"
) -> Dict[str, float]:
    schedule = get_tariff_schedule(category)
    base_charge = consumption_kwh * schedule.base_energy_rate_inr_per_kwh
    fsa_charge = consumption_kwh * schedule.fsa_rate_inr_per_kwh
    demand_charge = demand_kva * schedule.demand_charge_inr_per_kva_month
    subtotal = base_charge + fsa_charge + demand_charge
    duty = subtotal * 0.15  # 15% Gujarat Electricity Duty
    total = subtotal + duty
    effective_rate = (total / consumption_kwh) if consumption_kwh > 0 else schedule.effective_rate_inr_per_kwh

    return {
        "base_charge_inr": round(base_charge, 2),
        "fsa_charge_inr": round(fsa_charge, 2),
        "demand_charge_inr": round(demand_charge, 2),
        "electricity_duty_inr": round(duty, 2),
        "total_bill_inr": round(total, 2),
        "effective_rate_per_kwh": round(effective_rate, 2),
    }

def compute_bill_savings_inr(kwh_saved: float, category: str = "HTP-I") -> float:
    schedule = get_tariff_schedule(category)
    return round(kwh_saved * schedule.effective_rate_inr_per_kwh, 2)
