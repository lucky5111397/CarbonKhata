import type {
  AuditInput,
  AuditResult,
  MaterialInput,
  ProcessStage,
  WasteOutput,
} from '@/types/audit'
import type { RecordKind } from '@/types/platform'
import { parseNumberIN, sanitizeCsvCell } from '@/lib/utils'

export interface CsvValidationError {
  row: number
  column: string
  message: string
}

export interface ParsedProcessStageCsv {
  auditInput: AuditInput
  errors: CsvValidationError[]
  warnings: string[]
  rowCount: number
}

export interface LedgerCsvRow {
  row_number: number
  record_kind: RecordKind
  activity_name: string
  fuel_or_material_type?: string
  issuer?: string
  document_type?: string
  doc_number?: string
  line_number?: number
  issue_date?: string
  period?: string
  quantity: number | null
  unit: string
  amount_inr: number | null
  fuel_type?: string
  waste_type?: string
  treatment_method?: string
  notes?: string
}

export interface ParsedLedgerCsv {
  rows: LedgerCsvRow[]
  errors: CsvValidationError[]
  warnings: string[]
  headers: string[]
}

/**
 * Full RFC-4180 CSV tokenizer handling UTF-8 BOM, CRLF/LF, quoted commas,
 * escaped double quotes (""), and multiline quoted cells.
 */
export function parseRFC4180Rows(rawInput: string): string[][] {
  const input = rawInput.replace(/^\uFEFF/, '')
  const rows: string[][] = []
  let currentRow: string[] = []
  let field = ''
  let inQuotes = false

  for (let i = 0; i < input.length; i += 1) {
    const ch = input[i]
    if (inQuotes) {
      if (ch === '"') {
        if (input[i + 1] === '"') {
          field += '"'
          i += 1
        } else {
          inQuotes = false
        }
      } else {
        field += ch
      }
    } else if (ch === '"') {
      inQuotes = true
    } else if (ch === ',') {
      currentRow.push(field)
      field = ''
    } else if (ch === '\r') {
      if (input[i + 1] === '\n') i += 1
      currentRow.push(field)
      field = ''
      if (currentRow.some((cell) => cell.trim() !== '')) {
        rows.push(currentRow)
      }
      currentRow = []
    } else if (ch === '\n') {
      currentRow.push(field)
      field = ''
      if (currentRow.some((cell) => cell.trim() !== '')) {
        rows.push(currentRow)
      }
      currentRow = []
    } else {
      field += ch
    }
  }

  if (inQuotes) {
    throw new Error('Malformed CSV: unclosed double-quoted field detected.')
  }

  if (field !== '' || currentRow.length > 0) {
    currentRow.push(field)
    if (currentRow.some((cell) => cell.trim() !== '')) {
      rows.push(currentRow)
    }
  }

  return rows
}

function parseMaterialList(raw: string, rowNum: number, errors: CsvValidationError[]): MaterialInput[] {
  if (!raw.trim()) return []
  const items: MaterialInput[] = []
  for (const part of raw.split(';')) {
    const trimmed = part.trim()
    if (!trimmed) continue
    const [mName, mAmountRaw, mCostRaw] = trimmed.split(':')
    const name = (mName || '').trim()
    const amount = parseNumberIN(mAmountRaw)
    if (!name || amount === null) {
      errors.push({
        row: rowNum,
        column: 'Raw_Materials',
        message: `Invalid material entry "${trimmed}". Expected "name:amount_kg".`,
      })
      continue
    }
    if (amount < 0) {
      errors.push({
        row: rowNum,
        column: 'Raw_Materials',
        message: `Negative quantity is not allowed for material "${name}".`,
      })
      continue
    }
    items.push({
      name,
      amount_kg: amount,
      cost_per_kg_inr: parseNumberIN(mCostRaw) ?? 0,
    })
  }
  return items
}

function parseWasteList(raw: string, rowNum: number, errors: CsvValidationError[]): WasteOutput[] {
  if (!raw.trim()) return []
  const items: WasteOutput[] = []
  for (const part of raw.split(';')) {
    const trimmed = part.trim()
    if (!trimmed) continue
    // Supports "Name:amount", "Name:amount:treatment_method", or "Name:amount:waste_type:treatment_method"
    const segments = trimmed.split(':')
    const name = (segments[0] || '').trim()
    const amount = parseNumberIN(segments[1])
    if (!name || amount === null) {
      errors.push({
        row: rowNum,
        column: 'Waste_Streams',
        message: `Invalid waste entry "${trimmed}". Expected "name:amount_kg[:waste_type][:treatment_method]".`,
      })
      continue
    }
    if (amount < 0) {
      errors.push({
        row: rowNum,
        column: 'Waste_Streams',
        message: `Negative quantity is not allowed for waste "${name}".`,
      })
      continue
    }
    let wasteType = 'general'
    let treatmentMethod = 'unspecified'
    if (segments.length === 3) {
      treatmentMethod = segments[2].trim() || 'unspecified'
    } else if (segments.length >= 4) {
      wasteType = segments[2].trim() || 'general'
      treatmentMethod = segments[3].trim() || 'unspecified'
    }
    items.push({
      name,
      amount_kg: amount,
      waste_type: wasteType,
      treatment_method: treatmentMethod,
    })
  }
  return items
}

export function getProcessStageCsvTemplate(): string {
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
    'Operating_Hours',
  ]
  const sample = [
    'stg-01',
    'Boiler & Steam Utility',
    'thermal',
    'diesel',
    '500',
    'L',
    '2400',
    'softened_water:10000',
    'Boiler Ash:120:solid_ash:landfill;Metal Swarf:80:metal_scrap:recycled_offsite',
    '10000',
    '480',
  ]
  return `${headers.map(sanitizeCsvCell).join(',')}\n${sample.map(sanitizeCsvCell).join(',')}\n`
}

export function getLedgerCsvTemplate(): string {
  const headers = [
    'record_kind',
    'activity_name',
    'fuel_or_material_type',
    'issuer',
    'document_type',
    'document_number',
    'line_number',
    'issue_date',
    'period',
    'quantity',
    'unit',
    'amount_inr',
    'treatment_method',
    'notes',
  ]
  return `${headers.map(sanitizeCsvCell).join(',')}\n`
}

export function parseProcessStageCSVWithValidation(
  csvText: string,
  facilityName = 'Uploaded Facility',
  industryType = 'general',
  location = 'India',
  reportingPeriod = 'Current Period',
  gridRegion = 'INDIA_WEST'
): ParsedProcessStageCsv {
  const rows = parseRFC4180Rows(csvText)
  if (rows.length < 2) {
    throw new Error('CSV must contain a header row and at least one data row.')
  }

  const errors: CsvValidationError[] = []
  const warnings: string[] = []
  const stages: ProcessStage[] = []

  const headerMap = new Map<string, number>()
  rows[0].forEach((h, idx) => headerMap.set(h.trim().toLowerCase(), idx))

  const getCol = (row: string[], names: string[], fallbackIdx: number): string => {
    for (const name of names) {
      const idx = headerMap.get(name.toLowerCase())
      if (idx !== undefined && idx < row.length) return row[idx].trim()
    }
    return fallbackIdx < row.length ? row[fallbackIdx].trim() : ''
  }

  for (let i = 1; i < rows.length; i += 1) {
    const row = rows[i]
    const rowNum = i + 1
    if (row.length < 5) {
      errors.push({
        row: rowNum,
        column: 'row',
        message: 'Row has fewer than 5 required columns.',
      })
      continue
    }

    const id = getCol(row, ['stage_id', 'id'], 0) || `stg-row-${i}`
    const name = getCol(row, ['stage_name', 'name'], 1)
    if (!name) {
      errors.push({ row: rowNum, column: 'Stage_Name', message: 'Stage name is required.' })
      continue
    }

    const category = (getCol(row, ['category'], 2) || 'thermal').toLowerCase()
    const fuelType = (getCol(row, ['fuel_type'], 3) || 'none').toLowerCase()

    const fuelAmountRaw = getCol(row, ['fuel_amount', 'fuel_consumption_amount'], 4)
    const fuelAmount = parseNumberIN(fuelAmountRaw)
    if (fuelAmountRaw !== '' && fuelAmount === null) {
      errors.push({ row: rowNum, column: 'Fuel_Amount', message: `Invalid number "${fuelAmountRaw}".` })
    }
    if (fuelAmount !== null && fuelAmount < 0) {
      errors.push({ row: rowNum, column: 'Fuel_Amount', message: 'Fuel consumption cannot be negative.' })
    }

    const fuelUnit = getCol(row, ['fuel_unit'], 5) || 'kg'

    const elecRaw = getCol(row, ['electricity_kwh', 'electricity'], 6)
    const elecKwh = parseNumberIN(elecRaw)
    if (elecRaw !== '' && elecKwh === null) {
      errors.push({ row: rowNum, column: 'Electricity_kWh', message: `Invalid number "${elecRaw}".` })
    }
    if (elecKwh !== null && elecKwh < 0) {
      errors.push({ row: rowNum, column: 'Electricity_kWh', message: 'Electricity kWh cannot be negative.' })
    }

    const rawMaterials = parseMaterialList(getCol(row, ['raw_materials'], 7), rowNum, errors)
    const wasteStreams = parseWasteList(getCol(row, ['waste_streams'], 8), rowNum, errors)

    const outputRaw = getCol(row, ['monthly_output_kg', 'monthly_production_output_kg'], 9)
    const outputKg = parseNumberIN(outputRaw)
    if (outputRaw !== '' && outputKg === null) {
      errors.push({ row: rowNum, column: 'Monthly_Output_kg', message: `Invalid number "${outputRaw}".` })
    }
    if (outputKg !== null && outputKg < 0) {
      errors.push({ row: rowNum, column: 'Monthly_Output_kg', message: 'Production output cannot be negative.' })
    }

    const hoursRaw = getCol(row, ['operating_hours', 'operating_hours_per_month'], 10)
    const hours = parseNumberIN(hoursRaw)
    if (hours !== null && hours < 0) {
      errors.push({ row: rowNum, column: 'Operating_Hours', message: 'Operating hours cannot be negative.' })
    }

    if (fuelAmount === null && elecKwh === null) {
      warnings.push(`Row ${rowNum} (${name}): both fuel and electricity values are blank.`)
    }

    stages.push({
      id,
      name,
      category,
      fuel_type: fuelType,
      fuel_consumption_amount: Math.max(0, fuelAmount ?? 0),
      fuel_unit: fuelUnit,
      electricity_kwh: Math.max(0, elecKwh ?? 0),
      raw_materials: rawMaterials,
      waste_streams: wasteStreams,
      operating_hours_per_month: Math.max(0, hours ?? 400),
      monthly_production_output_kg: Math.max(0, outputKg ?? 0),
    })
  }

  return {
    auditInput: {
      facility_name: facilityName,
      industry_type: industryType,
      location,
      reporting_period: reportingPeriod,
      grid_region: gridRegion,
      stages,
    },
    errors,
    warnings,
    rowCount: rows.length - 1,
  }
}

/**
 * Backward-compatible stage CSV parser throwing on critical validation errors.
 */
export function parseAuditCSV(
  csvText: string,
  facilityName = 'Uploaded Facility',
  industryType = 'general'
): AuditInput {
  const result = parseProcessStageCSVWithValidation(csvText, facilityName, industryType)
  if (result.auditInput.stages.length === 0 && result.errors.length > 0) {
    throw new Error(result.errors.map((e) => `Row ${e.row} (${e.column}): ${e.message}`).join('; '))
  }
  return result.auditInput
}

const VALID_RECORD_KINDS = new Set<RecordKind>([
  'electricity',
  'fuel_purchase',
  'fuel_consumption',
  'material_purchase',
  'process_stage',
  'waste',
])

export function parseLedgerCSV(csvText: string): ParsedLedgerCsv {
  const rows = parseRFC4180Rows(csvText)
  if (rows.length < 2) {
    throw new Error('CSV must contain a header row and at least one activity row.')
  }

  const headers = rows[0].map((h) => h.trim())
  const headerMap = new Map<string, number>()
  headers.forEach((h, idx) => headerMap.set(h.toLowerCase(), idx))

  const getCol = (row: string[], names: string[], fallbackIdx: number): string => {
    for (const name of names) {
      const idx = headerMap.get(name.toLowerCase())
      if (idx !== undefined && idx < row.length) return row[idx].trim()
    }
    return fallbackIdx < row.length ? row[fallbackIdx].trim() : ''
  }

  const parsedRows: LedgerCsvRow[] = []
  const errors: CsvValidationError[] = []
  const warnings: string[] = []

  for (let i = 1; i < rows.length; i += 1) {
    const row = rows[i]
    const rowNum = i + 1
    const rawKind = getCol(row, ['record_kind', 'kind', 'type'], 0).toLowerCase() as RecordKind
    if (!VALID_RECORD_KINDS.has(rawKind)) {
      errors.push({
        row: rowNum,
        column: 'Record_Kind',
        message: `Unsupported record kind "${rawKind}". Allowed: ${Array.from(VALID_RECORD_KINDS).join(', ')}.`,
      })
      continue
    }

    const activityName = getCol(row, ['activity_name', 'activity_type', 'activity', 'item', 'description'], 1)
    if (!activityName) {
      errors.push({ row: rowNum, column: 'Activity_Name', message: 'Activity name is required.' })
      continue
    }

    const qtyRaw = getCol(row, ['quantity', 'qty'], 9)
    const qty = parseNumberIN(qtyRaw)
    if (qtyRaw !== '' && qty === null) {
      errors.push({ row: rowNum, column: 'Quantity', message: `Invalid number "${qtyRaw}".` })
      continue
    }
    if (qty !== null && qty < 0) {
      errors.push({
        row: rowNum,
        column: 'Quantity',
        message: 'Negative quantities are rejected in standard ledger CSV. Use credit notes in Tally import if applicable.',
      })
      continue
    }

    const amountRaw = getCol(row, ['amount_inr', 'amount', 'cost_inr'], 11)
    const amount = parseNumberIN(amountRaw)
    if (amountRaw !== '' && amount === null) {
      errors.push({ row: rowNum, column: 'Amount_INR', message: `Invalid amount "${amountRaw}".` })
    }

    const unit = getCol(row, ['unit', 'original_unit', 'uom'], 10)
    if (qty !== null && !unit) {
      warnings.push(`Row ${rowNum} (${activityName}): quantity provided without unit.`)
    }
    if (qty === null && amount !== null) {
      warnings.push(
        `Row ${rowNum} (${activityName}): INR amount alone cannot establish emissions; physical quantity required.`
      )
    }

    const lineRaw = getCol(row, ['line_number', 'line'], 6)
    const lineNum = lineRaw ? parseNumberIN(lineRaw) : null
    const fuelOrMaterial = getCol(row, ['fuel_or_material_type', 'fuel_type', 'material', 'waste_type'], 2) || undefined

    parsedRows.push({
      row_number: rowNum,
      record_kind: rawKind,
      activity_name: activityName,
      fuel_or_material_type: fuelOrMaterial,
      issuer: getCol(row, ['issuer', 'supplier', 'vendor'], 3) || undefined,
      document_type: getCol(row, ['document_type', 'doc_type'], 4) || undefined,
      doc_number: getCol(row, ['document_number', 'doc_number', 'invoice_number', 'reference'], 5) || undefined,
      line_number: lineNum !== null ? Math.trunc(lineNum) : undefined,
      issue_date: getCol(row, ['issue_date', 'activity_date', 'date'], 7) || undefined,
      period: getCol(row, ['period', 'reporting_period', 'billing_period'], 8) || undefined,
      quantity: qty,
      unit,
      amount_inr: amount,
      fuel_type: getCol(row, ['fuel_type'], -1) || fuelOrMaterial,
      waste_type: getCol(row, ['waste_type'], -1) || undefined,
      treatment_method: getCol(row, ['treatment_method'], -1) || undefined,
      notes: getCol(row, ['notes'], 12) || undefined,
    })
  }

  return { rows: parsedRows, errors, warnings, headers }
}

export function downloadCsvText(filename: string, csvContent: string): void {
  const safeName = filename.replace(/[^a-zA-Z0-9._-]/g, '_')
  const content = csvContent.startsWith('\uFEFF') ? csvContent : `\uFEFF${csvContent}`
  const blob = new Blob([content], { type: 'text/csv;charset=utf-8;' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = safeName
  link.style.display = 'none'
  document.body.appendChild(link)
  link.click()
  setTimeout(() => {
    document.body.removeChild(link)
    URL.revokeObjectURL(url)
  }, 1000)
}

export function downloadCsvFile(filename: string, headers: string[], rows: unknown[][]): void {
  const content = [
    headers.map(sanitizeCsvCell).join(','),
    ...rows.map((r) => r.map(sanitizeCsvCell).join(',')),
  ].join('\n')
  downloadCsvText(filename, content)
}

export function exportAuditCSV(auditResult: AuditResult): void {
  const headers = [
    'Stage_ID',
    'Stage_Name',
    'Category',
    'Scope1_kg',
    'Scope2_kg',
    'Scope3_kg',
    'Total_kg',
    'Total_Tonnes',
    'Percentage_Share',
    'Is_Pareto_Hotspot',
    'Leak_Diagnostic',
  ]
  const rows = auditResult.stage_breakdowns.map((s) => [
    s.stage_id,
    s.stage_name,
    s.category,
    s.scope1_co2e_kg,
    s.scope2_co2e_kg,
    s.scope3_co2e_kg,
    s.total_co2e_kg,
    (s.total_co2e_kg / 1000).toFixed(2),
    `${s.percentage_of_total}%`,
    s.is_pareto_hotspot ? 'YES' : 'NO',
    s.leak_point_type,
  ])

  const safeFacility = auditResult.facility_name.replace(/\s+/g, '_').toLowerCase()
  downloadCsvFile(`carbonkhata_inventory_${safeFacility}.csv`, headers, rows)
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
    'Operating_Hours',
  ]

  const rows = auditInput.stages.map((s) => {
    const rawMats = s.raw_materials
      .map((m) => `${m.name}:${m.amount_kg}`)
      .join(';')
    const waste = s.waste_streams
      .map((w) => `${w.name}:${w.amount_kg}:${w.waste_type || 'general'}:${w.treatment_method || 'unspecified'}`)
      .join(';')
    return [
      s.id,
      s.name,
      s.category,
      s.fuel_type || 'none',
      s.fuel_consumption_amount,
      s.fuel_unit || 'kg',
      s.electricity_kwh,
      rawMats,
      waste,
      s.monthly_production_output_kg,
      s.operating_hours_per_month,
    ]
  })

  const safeFacility = auditInput.facility_name.replace(/\s+/g, '_').toLowerCase()
  downloadCsvFile(`carbonkhata_process_stages_${safeFacility}.csv`, headers, rows)
}
