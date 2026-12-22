import type { AuditInput, ProcessStage, MaterialInput, WasteOutput, AuditResult } from '../types/audit';

export function parseAuditCSV(csvText: string, facilityName = 'Uploaded Facility', industryType = 'general'): AuditInput {
  const lines = csvText.trim().split(/\r?\n/).filter(line => line.trim().length > 0);
  if (lines.length < 2) {
    throw new Error('CSV must contain at least a header row and one data row.');
  }

  const stages: ProcessStage[] = [];

  for (let i = 1; i < lines.length; i++) {
    const cols = lines[i].split(',').map(c => c.trim());
    if (cols.length < 5) continue;

    const id = cols[0] || `stg-row-${i}`;
    const name = cols[1] || `Process Stage ${i}`;
    const category = (cols[2] || 'thermal').toLowerCase();
    const fuelType = (cols[3] || 'none').toLowerCase();
    const fuelAmount = parseFloat(cols[4]) || 0;
    const fuelUnit = cols[5] || 'kg';
    const electricityKwh = parseFloat(cols[6]) || 0;

    // Raw Materials parsing: "cotton:22000;dye:650"
    const rawMaterials: MaterialInput[] = [];
    if (cols[7]) {
      const matParts = cols[7].split(';');
      for (const p of matParts) {
        const [mName, mAmount] = p.split(':');
        if (mName && mAmount) {
          rawMaterials.push({
            name: mName.trim(),
            amount_kg: parseFloat(mAmount) || 0,
            cost_per_kg_inr: 0,
          });
        }
      }
    }

    // Waste Streams parsing: "Flue Gas:3200;Ash:1200"
    const wasteStreams: WasteOutput[] = [];
    if (cols[8]) {
      const wasteParts = cols[8].split(';');
      for (const p of wasteParts) {
        const [wName, wAmount] = p.split(':');
        if (wName && wAmount) {
          wasteStreams.push({
            name: wName.trim(),
            amount_kg: parseFloat(wAmount) || 0,
            waste_type: 'general',
            treatment_method: 'discharged',
          });
        }
      }
    }

    const outputKg = parseFloat(cols[9]) || 10000;

    stages.push({
      id,
      name,
      category,
      fuel_type: fuelType,
      fuel_consumption_amount: fuelAmount,
      fuel_unit: fuelUnit,
      electricity_kwh: electricityKwh,
      raw_materials: rawMaterials,
      waste_streams: wasteStreams,
      operating_hours_per_month: 400,
      monthly_production_output_kg: outputKg,
    });
  }

  return {
    facility_name: facilityName,
    industry_type: industryType,
    location: 'Gujarat Industrial Belt, India',
    reporting_period: 'Current Operational Audit',
    grid_region: 'INDIA_WEST',
    stages,
  };
}

export function exportAuditCSV(auditResult: AuditResult): void {
  const headers = ['Stage_ID', 'Stage_Name', 'Category', 'Scope1_kg', 'Scope2_kg', 'Scope3_kg', 'Total_kg', 'Total_Tonnes', 'Percentage_Share', 'Is_Pareto_Hotspot', 'Leak_Diagnostic'];
  const rows = auditResult.stage_breakdowns.map(s => [
    s.stage_id,
    `"${s.stage_name}"`,
    s.category,
    s.scope1_co2e_kg,
    s.scope2_co2e_kg,
    s.scope3_co2e_kg,
    s.total_co2e_kg,
    (s.total_co2e_kg / 1000).toFixed(2),
    `${s.percentage_of_total}%`,
    s.is_pareto_hotspot ? 'YES' : 'NO',
    `"${s.leak_point_type}"`,
  ]);

  const csvContent = [headers.join(','), ...rows.map(r => r.join(','))].join('\n');
  const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.setAttribute('href', url);
  link.setAttribute('download', `carbonkhata_brsr_inventory_${auditResult.facility_name.replace(/\s+/g, '_').toLowerCase()}.csv`);
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
}

export function exportOperationalCSV(auditInput: AuditInput): void {
  const headers = [
    'Stage_ID',
    'Stage_Name',
    'Category',
    'Fuel_Type',
    'Fuel_Amount',
    'Fuel_Unit',
    'Electricity_kWh',
    'Raw_Materials',
    'Waste_Streams',
    'Monthly_Output_kg',
  ];

  const rows = auditInput.stages.map((s) => {
    const rawMats = s.raw_materials.map((m) => `${m.name}:${m.amount_kg}`).join(';');
    const waste = s.waste_streams.map((w) => `${w.name}:${w.amount_kg}`).join(';');
    return [
      s.id,
      `"${s.name}"`,
      s.category,
      s.fuel_type || 'none',
      s.fuel_consumption_amount,
      s.fuel_unit || 'kg',
      s.electricity_kwh,
      `"${rawMats}"`,
      `"${waste}"`,
      s.monthly_production_output_kg,
    ];
  });

  const csvContent = [headers.join(','), ...rows.map((r) => r.join(','))].join('\n');
  const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.setAttribute('href', url);
  link.setAttribute(
    'download',
    `carbonkhata_operational_${auditInput.facility_name.replace(/\s+/g, '_').toLowerCase()}.csv`
  );
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
}
