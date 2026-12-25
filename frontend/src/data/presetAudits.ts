import type { AuditInput } from '../types/audit';

export interface PresetMetadata {
  key: string;
  label: string;
  labelHi: string;
  sector: string;
  presetGroup: 'gujarat_sector_preset';
  isIllustrative: true;
  note: string;
}

/**
 * Illustrative Gujarat industrial sector presets preserved for Quick Setup & Presets.
 * Kept strictly separate from the isolated Kanpur Metal Works Demo v1 workspace.
 */
export const PRESET_METADATA: Record<string, PresetMetadata> = {
  textile: {
    key: 'textile',
    label: 'Illustrative Textile Mill',
    labelHi: 'उदाहरणात्मक टेक्सटाइल मिल',
    sector: 'textile',
    presetGroup: 'gujarat_sector_preset',
    isIllustrative: true,
    note: 'Illustrative sector template for process-stage estimation only.',
  },
  foundry: {
    key: 'foundry',
    label: 'Illustrative Casting Foundry',
    labelHi: 'उदाहरणात्मक कास्टिंग फाउंड्री',
    sector: 'foundry',
    presetGroup: 'gujarat_sector_preset',
    isIllustrative: true,
    note: 'Illustrative sector template for process-stage estimation only.',
  },
  chemical: {
    key: 'chemical',
    label: 'Illustrative Chemical Plant',
    labelHi: 'उदाहरणात्मक केमिकल प्लांट',
    sector: 'chemical',
    presetGroup: 'gujarat_sector_preset',
    isIllustrative: true,
    note: 'Illustrative sector template for process-stage estimation only.',
  },
  food_processing: {
    key: 'food_processing',
    label: 'Illustrative Dairy & Food Unit',
    labelHi: 'उदाहरणात्मक डेयरी एवं खाद्य इकाई',
    sector: 'food_processing',
    presetGroup: 'gujarat_sector_preset',
    isIllustrative: true,
    note: 'Illustrative sector template for process-stage estimation only.',
  },
};

export const PRESET_AUDITS: Record<string, AuditInput> = {
  textile: {
    facility_name: 'Illustrative Textile Dyeing Mill',
    industry_type: 'textile',
    location: 'Pandesara Industrial Estate, Gujarat, India',
    reporting_period: 'Illustrative Monthly Period',
    grid_region: 'INDIA_WEST',
    stages: [
      {
        id: 'stg-tex-01',
        name: 'Boiler Steam Generation',
        category: 'thermal',
        fuel_type: 'coal',
        fuel_consumption_amount: 16000,
        fuel_unit: 'kg',
        electricity_kwh: 3000,
        raw_materials: [
          { name: 'treated_water', amount_kg: 40000, cost_per_kg_inr: 0.08 },
        ],
        waste_streams: [
          { name: 'Flue Gas Stack Loss', amount_kg: 2800, waste_type: 'thermal_loss', treatment_method: 'vented' },
          { name: 'Boiler Ash', amount_kg: 1000, waste_type: 'solid_ash', treatment_method: 'landfill' },
        ],
        operating_hours_per_month: 600,
        monthly_production_output_kg: 25000,
      },
      {
        id: 'stg-tex-02',
        name: 'High-Temperature Jet Dyeing Bath',
        category: 'chemical',
        fuel_type: 'none',
        fuel_consumption_amount: 0,
        fuel_unit: 'kg',
        electricity_kwh: 11000,
        raw_materials: [
          { name: 'raw_cotton', amount_kg: 20000, cost_per_kg_inr: 180 },
          { name: 'reactive_dye', amount_kg: 600, cost_per_kg_inr: 520 },
          { name: 'caustic_soda', amount_kg: 1100, cost_per_kg_inr: 42 },
        ],
        waste_streams: [
          { name: 'Spent Dye Effluent', amount_kg: 25000, waste_type: 'chemical_effluent', treatment_method: 'discharged' },
        ],
        operating_hours_per_month: 520,
        monthly_production_output_kg: 20000,
      },
      {
        id: 'stg-tex-03',
        name: 'Stenter Finishing & Curing',
        category: 'thermal',
        fuel_type: 'natural_gas',
        fuel_consumption_amount: 2200,
        fuel_unit: 'm3',
        electricity_kwh: 5500,
        raw_materials: [
          { name: 'general', amount_kg: 150, cost_per_kg_inr: 120 },
        ],
        waste_streams: [
          { name: 'Hot Exhaust Air', amount_kg: 750, waste_type: 'thermal_loss', treatment_method: 'vented' },
        ],
        operating_hours_per_month: 480,
        monthly_production_output_kg: 19500,
      },
      {
        id: 'stg-tex-04',
        name: 'Effluent Treatment Plant (ETP)',
        category: 'chemical',
        fuel_type: 'none',
        fuel_consumption_amount: 0,
        fuel_unit: 'kg',
        electricity_kwh: 6800,
        raw_materials: [],
        waste_streams: [
          { name: 'Hazardous ETP Sludge', amount_kg: 3000, waste_type: 'toxic_sludge', treatment_method: 'landfill' },
        ],
        operating_hours_per_month: 720,
        monthly_production_output_kg: 19000,
      },
    ],
  },
  foundry: {
    facility_name: 'Illustrative Precision Casting Works',
    industry_type: 'foundry',
    location: 'Aji Industrial Area, Rajkot, Gujarat, India',
    reporting_period: 'Illustrative Monthly Period',
    grid_region: 'INDIA_WEST',
    stages: [
      {
        id: 'stg-fnd-01',
        name: 'Induction Melting Furnace',
        category: 'electrical',
        fuel_type: 'none',
        fuel_consumption_amount: 0,
        fuel_unit: 'kg',
        electricity_kwh: 38500,
        raw_materials: [
          { name: 'pig_iron', amount_kg: 28000, cost_per_kg_inr: 48 },
          { name: 'virgin_steel', amount_kg: 12000, cost_per_kg_inr: 62 },
        ],
        waste_streams: [
          { name: 'Furnace Slag & Dross', amount_kg: 4200, waste_type: 'mineral_slag', treatment_method: 'landfill' },
        ],
        operating_hours_per_month: 450,
        monthly_production_output_kg: 35000,
      },
      {
        id: 'stg-fnd-02',
        name: 'Sand Core Molding & Pouring',
        category: 'mechanical',
        fuel_type: 'diesel',
        fuel_consumption_amount: 600,
        fuel_unit: 'liters',
        electricity_kwh: 4200,
        raw_materials: [
          { name: 'general', amount_kg: 15000, cost_per_kg_inr: 8 },
        ],
        waste_streams: [
          { name: 'Spent Resin Sand', amount_kg: 3800, waste_type: 'solid_sand', treatment_method: 'landfill' },
        ],
        operating_hours_per_month: 400,
        monthly_production_output_kg: 34000,
      },
      {
        id: 'stg-fnd-03',
        name: 'Shot Blasting & Fettling',
        category: 'mechanical',
        fuel_type: 'none',
        fuel_consumption_amount: 0,
        fuel_unit: 'kg',
        electricity_kwh: 6800,
        raw_materials: [],
        waste_streams: [
          { name: 'Metal Swarf & Burrs', amount_kg: 1400, waste_type: 'metal_scrap', treatment_method: 'recycled_offsite' },
        ],
        operating_hours_per_month: 380,
        monthly_production_output_kg: 32500,
      },
    ],
  },
  chemical: {
    facility_name: 'Illustrative Pharma Intermediates Unit',
    industry_type: 'chemical',
    location: 'GIDC Ankleshwar, Gujarat, India',
    reporting_period: 'Illustrative Monthly Period',
    grid_region: 'INDIA_WEST',
    stages: [
      {
        id: 'stg-chm-01',
        name: 'Glass-Lined Reaction Synthesis',
        category: 'chemical',
        fuel_type: 'none',
        fuel_consumption_amount: 0,
        fuel_unit: 'kg',
        electricity_kwh: 14500,
        raw_materials: [
          { name: 'organic_solvents', amount_kg: 8500, cost_per_kg_inr: 140 },
          { name: 'caustic_soda', amount_kg: 3200, cost_per_kg_inr: 44 },
        ],
        waste_streams: [
          { name: 'Volatile Solvent Vapors', amount_kg: 1200, waste_type: 'solvent_vapor', treatment_method: 'vented' },
        ],
        operating_hours_per_month: 500,
        monthly_production_output_kg: 15000,
      },
      {
        id: 'stg-chm-02',
        name: 'Thermic Fluid Boiler Heating',
        category: 'thermal',
        fuel_type: 'furnace_oil',
        fuel_consumption_amount: 8200,
        fuel_unit: 'liters',
        electricity_kwh: 2800,
        raw_materials: [],
        waste_streams: [
          { name: 'High Temperature Flue Exhaust', amount_kg: 1800, waste_type: 'thermal_loss', treatment_method: 'vented' },
        ],
        operating_hours_per_month: 520,
        monthly_production_output_kg: 14500,
      },
      {
        id: 'stg-chm-03',
        name: 'Rotary Vacuum Filtration & Drying',
        category: 'mechanical',
        fuel_type: 'none',
        fuel_consumption_amount: 0,
        fuel_unit: 'kg',
        electricity_kwh: 8900,
        raw_materials: [],
        waste_streams: [
          { name: 'Contaminated Aqueous Mother Liquor', amount_kg: 6500, waste_type: 'toxic_effluent', treatment_method: 'incinerated' },
        ],
        operating_hours_per_month: 480,
        monthly_production_output_kg: 14000,
      },
    ],
  },
  food_processing: {
    facility_name: 'Illustrative Dairy & Nutrition Unit',
    industry_type: 'food_processing',
    location: 'Anand Agri Hub, Gujarat, India',
    reporting_period: 'Illustrative Monthly Period',
    grid_region: 'INDIA_WEST',
    stages: [
      {
        id: 'stg-fod-01',
        name: 'Chilling & Ammonia Refrigeration',
        category: 'electrical',
        fuel_type: 'none',
        fuel_consumption_amount: 0,
        fuel_unit: 'kg',
        electricity_kwh: 26000,
        raw_materials: [
          { name: 'milk_raw', amount_kg: 60000, cost_per_kg_inr: 38 },
        ],
        waste_streams: [],
        operating_hours_per_month: 720,
        monthly_production_output_kg: 55000,
      },
      {
        id: 'stg-fod-02',
        name: 'Spray Drying & Milk Powder Tower',
        category: 'thermal',
        fuel_type: 'natural_gas',
        fuel_consumption_amount: 7800,
        fuel_unit: 'm3',
        electricity_kwh: 11500,
        raw_materials: [],
        waste_streams: [
          { name: 'Warm Exhaust Air Loss', amount_kg: 2200, waste_type: 'thermal_loss', treatment_method: 'vented' },
        ],
        operating_hours_per_month: 580,
        monthly_production_output_kg: 18000,
      },
      {
        id: 'stg-fod-03',
        name: 'Clean-In-Place (CIP) Sanitation & Effluent',
        category: 'chemical',
        fuel_type: 'diesel',
        fuel_consumption_amount: 950,
        fuel_unit: 'liters',
        electricity_kwh: 4100,
        raw_materials: [
          { name: 'caustic_soda', amount_kg: 800, cost_per_kg_inr: 42 },
        ],
        waste_streams: [
          { name: 'High-BOD Organic Dairy Washwater', amount_kg: 35000, waste_type: 'organic_effluent', treatment_method: 'discharged' },
        ],
        operating_hours_per_month: 450,
        monthly_production_output_kg: 18000,
      },
    ],
  },
};
