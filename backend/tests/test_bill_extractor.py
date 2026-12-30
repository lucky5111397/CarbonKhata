import pytest
from app.services.bill_extractor import parse_utility_document
from app.services.tariff_service import get_tariff_schedule, calculate_monthly_electricity_bill, compute_bill_savings_inr

SAMPLE_DGVCL_BILL_TEXT = """
DAKSHIN GUJARAT VIJ COMPANY LIMITED (DGVCL)
SURAT INDUSTRIAL CIRCLE - GIDC PANDESARA DIVISION
HIGH TENSION (HT) INDUSTRIAL POWER SUPPLY BILL

Consumer Name: SURAT TEXWEAVE DYEING MILL PVT LTD
Consumer No: HT-29481/09-08
Tariff Category: HTP-I (Continuous Process Industry)
Billing Month: August 2026
Contract Demand: 500 kVA
Actual Maximum Demand: 440 kVA
Active Energy Consumption (kWh): 27,600
Average Power Factor: 0.98

CHARGES BREAKDOWN:
1. Energy Charges (27,600 kWh @ Rs 5.10): Rs. 140,760.00
2. Fuel Surcharge Adjustment (FSA @ Rs 2.85): Rs. 78,660.00
3. Demand Charges (440 kVA @ Rs 200.00): Rs. 88,000.00
4. Electricity Duty (15% on Energy + FSA + Demand): Rs. 46,113.00
Total Current Bill Amount: Rs. 353,533.00
Payment Due Date: 22-08-2026
"""

SAMPLE_COAL_CHALLAN_TEXT = """
GUJARAT INDUSTRIAL COAL SUPPLY LOGISTICS
HAZIRA PORT BULK IMPORT TERMINAL, SURAT
DELIVERY CHALLAN & TAX INVOICE

Consignee: Surat Texweave Dyeing Mill Pvt Ltd
Location: Pandesara GIDC, Surat, Gujarat
Challan No: GICSL-2026-AUG-881
Date: 04-08-2026
Commodity: Steam Coal (Indonesian / South African Blend)
Gross Calorific Value: 5,500 kcal/kg
Gross Weight: 32,500 kg
Tare Weight: 14,000 kg
Net Weight: 18,500 kg
Rate per Metric Tonne: Rs. 9,200.00
Total Fuel Value: Rs. 170,200.00
"""

def test_dgvcl_bill_parsing():
    content = SAMPLE_DGVCL_BILL_TEXT.encode("utf-8")
    result = parse_utility_document(content, "dgvcl_bill_aug2026.txt")
    
    assert result.document_type in ["electricity_bill", "combined"]
    assert "DGVCL" in result.issuer
    assert "surat texweave" in result.consumer_name.lower()
    assert result.active_energy_kwh == 27600.0
    assert result.maximum_demand_kva == 440.0
    assert result.power_factor == 0.98
    assert result.effective_rate_per_kwh > 8.0
    # Honest extractor contract: never fabricate stage splits or synthetic confidence scores.
    assert result.suggested_stages == []
    assert result.confidence_score is None


def test_coal_challan_parsing():
    content = SAMPLE_COAL_CHALLAN_TEXT.encode("utf-8")
    result = parse_utility_document(content, "coal_challan_aug2026.txt")

    assert result.fuel_type == "coal"
    assert result.fuel_amount == 18500.0
    assert result.fuel_unit == "kg"
    assert result.suggested_stages == []
    assert result.confidence_score is None


def test_tariff_calculations():
    schedule = get_tariff_schedule("HTP-I")
    assert schedule.base_energy_rate_inr_per_kwh == 5.10
    assert schedule.fsa_rate_inr_per_kwh == 2.85
    assert schedule.effective_rate_inr_per_kwh == 8.42

    bill = calculate_monthly_electricity_bill(27600.0, 440.0, "HTP-I")
    assert bill["base_charge_inr"] == 27600.0 * 5.10
    assert bill["fsa_charge_inr"] == 27600.0 * 2.85
    assert bill["demand_charge_inr"] == 440.0 * 200.0
    assert bill["total_bill_inr"] > 350000.0

    # Default savings use variable energy + FSA rate (5.10 + 2.85 = 7.95 INR/kWh).
    savings = compute_bill_savings_inr(10000.0, "HTP-I")
    assert savings == 79500.0
    # Explicit tariff rate override is respected directly.
    assert compute_bill_savings_inr(10000.0, "HTP-I", tariff_rate_inr_per_kwh=8.42) == 84200.0
