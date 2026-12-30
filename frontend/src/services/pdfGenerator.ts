import type { jsPDF } from 'jspdf'
import type { AuditResult, CircularIntervention } from '@/types/audit'
import type { BuyerReportPayload, LedgerCalculation } from '@/types/platform'

const DISCLAIMER_TEXT =
  'Illustrative / supplier-reported estimate; not regulatory compliance or external assurance.'
const TYPOGRAPHY_NOTE =
  'Note: Standard downloadable PDF uses Latin typography (INR / CO2e) to prevent missing glyph rendering. For Devanagari (Hindi) script, use browser Print -> Save as PDF from the report screen.'

type AutoTableFn = (doc: jsPDF, options: Record<string, unknown>) => void

async function loadPdfLibs(): Promise<{ JsPDF: typeof jsPDF; runAutoTable: AutoTableFn }> {
  const [{ jsPDF: JsPDFCtor }, autoTableModule] = await Promise.all([
    import('jspdf'),
    import('jspdf-autotable'),
  ])

  const modAny = autoTableModule as unknown as {
    default?: AutoTableFn
    autoTable?: AutoTableFn
  }

  const runAutoTable: AutoTableFn = (doc, options) => {
    if (typeof modAny.default === 'function') {
      modAny.default(doc, options)
    } else if (typeof modAny === 'function') {
      ;(modAny as unknown as AutoTableFn)(doc, options)
    } else if (typeof modAny.autoTable === 'function') {
      modAny.autoTable(doc, options)
    } else if (typeof (doc as unknown as { autoTable?: (o: Record<string, unknown>) => void }).autoTable === 'function') {
      ;(doc as unknown as { autoTable: (o: Record<string, unknown>) => void }).autoTable(options)
    } else {
      throw new Error('PDF AutoTable plugin failed to initialize.')
    }
  }

  return { JsPDF: JsPDFCtor as unknown as typeof jsPDF, runAutoTable }
}

// Helvetica built-in font cannot encode the Indian Rupee symbol (U+20B9) or subscript 2.
function formatPdfINR(val: number | null | undefined): string {
  if (val === null || val === undefined || !Number.isFinite(Number(val))) return 'N/A'
  return `INR ${new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 }).format(Number(val))}`
}

function formatPdfNumber(val: number | null | undefined, decimals = 2): string {
  if (val === null || val === undefined || !Number.isFinite(Number(val))) return 'N/A'
  return new Intl.NumberFormat('en-IN', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(Number(val))
}

function safeAscii(val: string | null | undefined, fallback = 'N/A'): string {
  if (!val) return fallback
  return val
    .replace(/₹/g, 'INR ')
    .replace(/CO₂e/g, 'CO2e')
    .replace(/tCO₂e/g, 'tCO2e')
    .replace(/[–—]/g, '-')
    .replace(/[^\x20-\x7E]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim() || fallback
}

function formatIsoDate(dateInput?: string | Date | null): string {
  const date = dateInput ? (dateInput instanceof Date ? dateInput : new Date(dateInput)) : new Date()
  if (Number.isNaN(date.getTime())) return 'N/A'
  return date.toISOString().slice(0, 10)
}

function triggerPdfBlobDownload(doc: jsPDF, fileName: string): void {
  const safeName = fileName.replace(/[^a-zA-Z0-9._-]/g, '_')
  try {
    const blob = doc.output('blob')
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
    }, 2000)
  } catch {
    doc.save(safeName)
  }
}

function addFooterToAllPages(doc: jsPDF, footerLeft: string): void {
  const pageCount = doc.getNumberOfPages()
  for (let i = 1; i <= pageCount; i += 1) {
    doc.setPage(i)
    const pageHeight = doc.internal.pageSize.getHeight()
    doc.setDrawColor(216, 216, 210)
    doc.setLineWidth(0.25)
    doc.line(14, pageHeight - 16, 196, pageHeight - 16)

    doc.setFont('helvetica', 'normal')
    doc.setFontSize(7)
    doc.setTextColor(78, 90, 96)
    doc.text(safeAscii(footerLeft), 14, pageHeight - 12)
    doc.text(`Page ${i} of ${pageCount}`, 196, pageHeight - 12, { align: 'right' })
    doc.text(safeAscii(TYPOGRAPHY_NOTE), 14, pageHeight - 8, { maxWidth: 182 })
  }
}

function getLastAutoTableY(doc: jsPDF, fallback: number): number {
  const last = (doc as unknown as { lastAutoTable?: { finalY?: number } }).lastAutoTable
  return typeof last?.finalY === 'number' ? last.finalY : fallback
}

/**
 * Generates an INTERNAL supplier working PDF (may include costs, upgrades, and full breakdown).
 * Never pass this PDF to buyers — use exportBuyerPdf for allowlisted buyer-approved summaries.
 */
export async function generateInternalPdfDoc(params: {
  facilityName: string
  reportingPeriod: string
  generatedAt?: string | Date
  referenceId?: string
  isDemo?: boolean
  calculation?: LedgerCalculation | null
  auditResult?: AuditResult | null
  recommendations?: CircularIntervention[]
}): Promise<jsPDF> {
  const { JsPDF, runAutoTable } = await loadPdfLibs()
  const doc = new JsPDF({ orientation: 'portrait', unit: 'mm', format: 'a4' })
  const generatedOn = formatIsoDate(params.generatedAt)
  const reportRef = safeAscii(
    params.referenceId || `CK-INT-${generatedOn.replace(/-/g, '')}`
  )

  doc.setFont('helvetica', 'bold')
  doc.setFontSize(20)
  doc.setTextColor(16, 42, 67)
  doc.text('CarbonKhata', 14, 19)

  doc.setFillColor(247, 247, 242)
  doc.setDrawColor(0, 95, 75)
  doc.roundedRect(62, 12.5, 42, 7.5, 1.5, 1.5, 'FD')
  doc.setFontSize(7.5)
  doc.setTextColor(0, 95, 75)
  doc.text(params.isDemo ? 'INTERNAL - SAMPLE DATA' : 'INTERNAL WORKING COPY', 65, 17.5)

  doc.setFont('helvetica', 'normal')
  doc.setFontSize(9)
  doc.setTextColor(78, 90, 96)
  doc.text('Internal Emissions Summary & Upgrade Planning Working Report', 14, 26)

  doc.setFontSize(7.5)
  doc.text(`Ref: ${reportRef}`, 196, 16, { align: 'right' })
  doc.text(`Reporting Period: ${safeAscii(params.reportingPeriod)}`, 196, 21, { align: 'right' })
  doc.text(`Generated On: ${generatedOn}`, 196, 26, { align: 'right' })

  doc.setDrawColor(0, 95, 75)
  doc.setLineWidth(0.5)
  doc.line(14, 31, 196, 31)

  // Disclaimer banner
  doc.setFillColor(250, 240, 223)
  doc.setDrawColor(159, 90, 9)
  doc.rect(14, 34, 182, 8, 'FD')
  doc.setFontSize(7.5)
  doc.setTextColor(115, 62, 4)
  doc.text(safeAscii(DISCLAIMER_TEXT), 17, 39)

  const calc = params.calculation
  const legacy = params.auditResult
  const scope1T = calc ? calc.scope1_tco2e : (legacy?.scope1_total_kg ?? 0) / 1000
  const scope2T = calc ? calc.scope2_tco2e : (legacy?.scope2_total_kg ?? 0) / 1000
  const scope3T = calc ? calc.scope3_tco2e : (legacy?.scope3_total_kg ?? 0) / 1000
  const totalT = calc ? calc.total_tco2e : (legacy?.total_emissions_co2e_tonnes ?? scope1T + scope2T + scope3T)

  runAutoTable(doc, {
    startY: 46,
    margin: { left: 14, right: 14, bottom: 22 },
    theme: 'grid',
    showHead: 'everyPage',
    rowPageBreak: 'avoid',
    styles: { fontSize: 8, cellPadding: 2.8, textColor: [17, 20, 22], lineColor: [216, 216, 210] },
    headStyles: { fillColor: [247, 247, 242], textColor: [16, 42, 67], fontStyle: 'bold' },
    head: [['Facility', 'Reporting Period', 'Generated On', 'Coverage / Type']],
    body: [[
      safeAscii(params.facilityName),
      safeAscii(params.reportingPeriod),
      generatedOn,
      calc ? (calc.is_partial ? 'Partial (unresolved items)' : 'Complete active records') : 'Process-stage estimate',
    ]],
  })

  let y = getLastAutoTableY(doc, 65) + 8
  doc.setFont('helvetica', 'bold')
  doc.setFontSize(9.5)
  doc.setTextColor(16, 42, 67)
  doc.text('1. GHG INVENTORY ESTIMATE SUMMARY', 14, y)

  const pct = (part: number) => (totalT > 0 ? `${formatPdfNumber((part / totalT) * 100, 1)}%` : 'N/A')
  runAutoTable(doc, {
    startY: y + 3,
    margin: { left: 14, right: 14, bottom: 22 },
    theme: 'grid',
    showHead: 'everyPage',
    rowPageBreak: 'avoid',
    styles: { fontSize: 8, cellPadding: 2.8, textColor: [17, 20, 22], lineColor: [216, 216, 210] },
    headStyles: { fillColor: [236, 236, 230], textColor: [16, 42, 67], fontStyle: 'bold' },
    columnStyles: { 1: { halign: 'right' }, 2: { halign: 'right' } },
    head: [['Scope Category', 'Emissions (tCO2e)', 'Share (%)']],
    body: [
      ['Scope 1: Direct fuel combustion', formatPdfNumber(scope1T, 2), pct(scope1T)],
      ['Scope 2: Purchased grid electricity', formatPdfNumber(scope2T, 2), pct(scope2T)],
      ['Scope 3: Purchased materials and waste', formatPdfNumber(scope3T, 2), pct(scope3T)],
      ['Total Active Estimate', formatPdfNumber(totalT, 2), totalT > 0 ? '100.0%' : 'N/A'],
    ],
  })

  if (calc && calc.raw_including_duplicates_tco2e > calc.total_tco2e) {
    y = getLastAutoTableY(doc, 110) + 5
    doc.setFont('helvetica', 'normal')
    doc.setFontSize(7.5)
    doc.setTextColor(78, 90, 96)
    const excluded = calc.raw_including_duplicates_tco2e - calc.total_tco2e
    doc.text(
      `Reporting correction: Excluded ${formatPdfNumber(excluded, 2)} tCO2e from repeated/duplicate records (${formatPdfNumber(calc.raw_including_duplicates_tco2e, 2)} raw -> ${formatPdfNumber(calc.total_tco2e, 2)} active unique). Not a physical reduction.`,
      14,
      y,
      { maxWidth: 182 }
    )
    y += 6
  } else {
    y = getLastAutoTableY(doc, 110)
  }

  const recs = params.recommendations || []
  if (recs.length > 0) {
    y += 8
    doc.setFont('helvetica', 'bold')
    doc.setFontSize(9.5)
    doc.setTextColor(16, 42, 67)
    doc.text('2. INTERNAL UPGRADE OPTIONS (CONFIDENTIAL - DO NOT SHARE WITH BUYERS)', 14, y)

    runAutoTable(doc, {
      startY: y + 3,
      margin: { left: 14, right: 14, bottom: 22 },
      theme: 'grid',
      showHead: 'everyPage',
      rowPageBreak: 'avoid',
      styles: { fontSize: 7.5, cellPadding: 2.5, textColor: [17, 20, 22], lineColor: [216, 216, 210] },
      headStyles: { fillColor: [236, 236, 230], textColor: [16, 42, 67], fontStyle: 'bold' },
      columnStyles: {
        2: { halign: 'right' },
        3: { halign: 'right' },
        4: { halign: 'right' },
        5: { halign: 'right' },
      },
      head: [[
        'Option',
        'Target Stage',
        'Upfront Cost',
        'Annual Net Savings',
        'Payback (mo)',
        'Avoided (tCO2e/yr)',
      ]],
      body: recs.map((r) => [
        safeAscii(r.title),
        safeAscii(r.target_stage_name),
        formatPdfINR(r.estimated_capex_inr),
        formatPdfINR(r.annual_opex_savings_inr),
        r.payback_period_months !== null ? formatPdfNumber(r.payback_period_months, 1) : 'N/A',
        formatPdfNumber(r.annual_co2_reduction_tonnes, 2),
      ]),
    })
  }

  addFooterToAllPages(doc, `CarbonKhata Internal Working Report | Ref ${reportRef} | Generated ${generatedOn}`)
  return doc
}

export interface BuyerPdfOptions {
  reportStatus?: string | null
  qrMatrix?: number[][] | boolean[][] | null
  verificationUrl?: string | null
  passportExpiresAt?: string | null
}

function drawQrMatrixOnPdf(
  doc: jsPDF,
  matrix: number[][] | boolean[][],
  x: number,
  y: number,
  sizeMm: number
): void {
  const n = matrix.length
  if (n === 0) return
  const quietModules = 4
  const totalModules = n + quietModules * 2
  const moduleMm = sizeMm / totalModules
  doc.setFillColor(255, 255, 255)
  doc.setDrawColor(210, 210, 205)
  doc.rect(x, y, sizeMm, sizeMm, 'FD')
  doc.setFillColor(17, 20, 22)
  for (let r = 0; r < n; r += 1) {
    const row = matrix[r]
    if (!Array.isArray(row)) continue
    for (let c = 0; c < row.length; c += 1) {
      if (row[c]) {
        doc.rect(
          x + (c + quietModules) * moduleMm,
          y + (r + quietModules) * moduleMm,
          moduleMm + 0.015,
          moduleMm + 0.015,
          'F'
        )
      }
    }
  }
}

/**
 * Generates a BUYER-APPROVED allowlisted PDF containing ONLY BuyerReportPayload fields.
 * Private invoices, issuer names, costs, tariffs, budgets, notes, and upgrades are strictly excluded.
 * Renders an active verification QR code ONLY when reportStatus is 'approved' or 'shared' AND qrMatrix is provided.
 */
export async function generateBuyerPdfDoc(
  payload: BuyerReportPayload,
  generatedAt?: string | Date,
  options?: BuyerPdfOptions
): Promise<jsPDF> {
  const { JsPDF, runAutoTable } = await loadPdfLibs()
  const doc = new JsPDF({ orientation: 'portrait', unit: 'mm', format: 'a4' })
  const generatedOn = formatIsoDate(generatedAt)
  const rawStatus = (options?.reportStatus || '').toLowerCase()
  const isApprovedStatus =
    rawStatus === 'approved' ||
    rawStatus === 'shared' ||
    (!rawStatus && Boolean(payload.approval_date))
  const isBlockedStatus =
    rawStatus === 'withdrawn' ||
    rawStatus === 'superseded' ||
    rawStatus === 'review_required' ||
    rawStatus === 'invalidated' ||
    rawStatus === 'draft' ||
    rawStatus === 'ready_for_approval'
  const canShowActiveQr =
    isApprovedStatus &&
    !isBlockedStatus &&
    Array.isArray(options?.qrMatrix) &&
    options.qrMatrix.length > 0
  const watermarkText =
    rawStatus === 'withdrawn'
      ? 'WITHDRAWN - DO NOT RELY'
      : rawStatus === 'superseded'
        ? 'SUPERSEDED REVISION'
        : rawStatus === 'invalidated' || rawStatus === 'review_required'
          ? 'INVALIDATED - RE-APPROVAL NEEDED'
          : 'DRAFT - NOT APPROVED'

  const reportRef = safeAscii(
    isApprovedStatus
      ? `CK-BYR-R${payload.report_revision}-${generatedOn.replace(/-/g, '')}`
      : `CK-DRF-R${payload.report_revision}-${generatedOn.replace(/-/g, '')}`
  )

  doc.setFont('helvetica', 'bold')
  doc.setFontSize(20)
  doc.setTextColor(16, 42, 67)
  doc.text('CarbonKhata', 14, 19)

  if (isApprovedStatus) {
    doc.setFillColor(230, 243, 238)
    doc.setDrawColor(0, 95, 75)
    doc.roundedRect(62, 12.5, 52, 7.5, 1.5, 1.5, 'FD')
    doc.setFontSize(7.5)
    doc.setTextColor(0, 95, 75)
    doc.text(payload.is_demo ? 'BUYER SUMMARY - SAMPLE' : 'SUPPLIER-APPROVED SUMMARY', 65, 17.5)
  } else {
    doc.setFillColor(250, 240, 223)
    doc.setDrawColor(159, 90, 9)
    doc.roundedRect(62, 12.5, 56, 7.5, 1.5, 1.5, 'FD')
    doc.setFontSize(7.5)
    doc.setTextColor(115, 62, 4)
    doc.text(
      safeAscii(payload.is_demo && rawStatus === 'draft' ? 'DRAFT SAMPLE - NOT APPROVED' : watermarkText),
      65,
      17.5
    )
  }

  doc.setFont('helvetica', 'normal')
  doc.setFontSize(9)
  doc.setTextColor(78, 90, 96)
  doc.text(
    isApprovedStatus
      ? 'Supplier-Approved Emissions Summary'
      : 'Non-approved preview (Pending Owner Approval - Do Not Distribute)',
    14,
    26
  )

  doc.setFontSize(7.5)
  doc.text(`Revision: ${payload.report_revision}`, 196, 16, { align: 'right' })
  doc.text(`Reporting Period: ${safeAscii(payload.period_label)}`, 196, 21, { align: 'right' })
  doc.text(`Generated On: ${generatedOn}`, 196, 26, { align: 'right' })

  doc.setDrawColor(0, 95, 75)
  doc.setLineWidth(0.5)
  doc.line(14, 31, 196, 31)

  doc.setFillColor(250, 240, 223)
  doc.setDrawColor(159, 90, 9)
  doc.rect(14, 34, 182, 8.5, 'FD')
  doc.setFontSize(7.5)
  doc.setTextColor(115, 62, 4)
  doc.text(safeAscii(payload.disclaimer || DISCLAIMER_TEXT), 17, 39.2, { maxWidth: 176 })

  runAutoTable(doc, {
    startY: 46,
    margin: { left: 14, right: 14, bottom: 22 },
    theme: 'grid',
    showHead: 'everyPage',
    rowPageBreak: 'avoid',
    styles: { fontSize: 8, cellPadding: 2.8, textColor: [17, 20, 22], lineColor: [216, 216, 210] },
    headStyles: { fillColor: [247, 247, 242], textColor: [16, 42, 67], fontStyle: 'bold' },
    head: [['Facility Label', 'Reporting Period', 'Coverage', 'Approval Date']],
    body: [[
      safeAscii(payload.facility_label),
      safeAscii(payload.period_label),
      safeAscii(payload.is_partial ? `${payload.coverage_status} (Partial)` : payload.coverage_status),
      safeAscii(payload.approval_date ? formatIsoDate(payload.approval_date) : 'Pending approval'),
    ]],
  })

  const y1 = getLastAutoTableY(doc, 65) + 8
  doc.setFont('helvetica', 'bold')
  doc.setFontSize(9.5)
  doc.setTextColor(16, 42, 67)
  doc.text(
    isApprovedStatus
      ? '1. APPROVED EMISSIONS SUMMARY'
      : `1. ${safeAscii(watermarkText)}`,
    14,
    y1
  )

  runAutoTable(doc, {
    startY: y1 + 3,
    margin: { left: 14, right: 14, bottom: 22 },
    theme: 'grid',
    showHead: 'everyPage',
    rowPageBreak: 'avoid',
    styles: { fontSize: 8.5, cellPadding: 3, textColor: [17, 20, 22], lineColor: [216, 216, 210] },
    headStyles: { fillColor: [236, 236, 230], textColor: [16, 42, 67], fontStyle: 'bold' },
    columnStyles: { 1: { halign: 'right' } },
    head: [['Metric', 'Value']],
    body: [
      ['Scope 1 (Direct fuel)', `${formatPdfNumber(payload.scope1_tco2e, 2)} tCO2e`],
      ['Scope 2 (Grid electricity)', `${formatPdfNumber(payload.scope2_tco2e, 2)} tCO2e`],
      ['Scope 3 (Purchased materials & waste)', `${formatPdfNumber(payload.scope3_tco2e, 2)} tCO2e`],
      ['Total Facility Estimate', `${formatPdfNumber(payload.total_tco2e, 2)} tCO2e`],
      [
        'Emission Intensity',
        payload.intensity_per_unit !== null && payload.production_unit
          ? `${formatPdfNumber(payload.intensity_per_unit, 4)} tCO2e / ${safeAscii(payload.production_unit)}`
          : 'Not reported',
      ],
      ['Excluded Duplicate / Adjusted Records', String(payload.exclusion_count)],
    ],
  })

  const y2 = getLastAutoTableY(doc, 120) + 8
  doc.setFont('helvetica', 'bold')
  doc.setFontSize(9.5)
  doc.setTextColor(16, 42, 67)
  doc.text('2. METHODOLOGY, BOUNDARY & FACTOR VERSIONS', 14, y2)

  runAutoTable(doc, {
    startY: y2 + 3,
    margin: { left: 14, right: 14, bottom: 22 },
    theme: 'grid',
    showHead: 'everyPage',
    rowPageBreak: 'avoid',
    styles: { fontSize: 8, cellPadding: 2.8, textColor: [17, 20, 22], lineColor: [216, 216, 210] },
    headStyles: { fillColor: [236, 236, 230], textColor: [16, 42, 67], fontStyle: 'bold' },
    head: [['Item', 'Detail']],
    body: [
      ['Methodology', safeAscii(payload.methodology)],
      ['Factor Versions', safeAscii((payload.factor_versions || []).join(', ') || 'None disclosed')],
      ['Inclusions Summary', safeAscii(payload.inclusions_summary)],
      ['Exclusions Summary', safeAscii(payload.exclusions_summary)],
      ['Boundary Note', safeAscii(payload.boundary_note || 'No additional boundary note.')],
    ],
  })

  // Optional Carbon Passport QR block (ONLY for approved/shared + active qrMatrix)
  const yAfterTables = getLastAutoTableY(doc, 165) + 8
  if (canShowActiveQr && options?.qrMatrix) {
    const qrY = yAfterTables > 215 ? 20 : yAfterTables
    if (yAfterTables > 215) doc.addPage()
    doc.setDrawColor(0, 95, 75)
    doc.setFillColor(247, 250, 248)
    doc.roundedRect(14, qrY, 182, 36, 2, 2, 'FD')
    drawQrMatrixOnPdf(doc, options.qrMatrix, 18, qrY + 3, 30)
    doc.setFont('helvetica', 'bold')
    doc.setFontSize(9)
    doc.setTextColor(16, 42, 67)
    doc.text('3. CARBON PASSPORT VERIFICATION (AUTHENTICATED)', 53, qrY + 9)
    doc.setFont('helvetica', 'normal')
    doc.setFontSize(7.5)
    doc.setTextColor(60, 70, 76)
    doc.text(
      safeAscii(
        'Scan or open the verification link while signed in as the supplier or an authorised buyer. Records supplier approval only; does not confer independent certification.'
      ),
      53,
      qrY + 14.5,
      { maxWidth: 138 }
    )
    if (options.verificationUrl) {
      doc.setFont('courier', 'normal')
      doc.setFontSize(6.5)
      doc.text(safeAscii(options.verificationUrl), 53, qrY + 23.5, { maxWidth: 138 })
    }
    doc.setFont('helvetica', 'normal')
    doc.setFontSize(6.8)
    doc.setTextColor(115, 62, 4)
    doc.text(
      safeAscii(
        `Access revocation blocks future retrieval and cannot erase previously downloaded files.${
          options.passportExpiresAt ? ` Expires: ${formatIsoDate(options.passportExpiresAt)}` : ''
        }`
      ),
      53,
      qrY + 30.5,
      { maxWidth: 138 }
    )
  } else if (!isApprovedStatus) {
    // Prominent diagonal watermark for non-approved / withdrawn / invalidated PDFs
    const pageCount = doc.getNumberOfPages()
    for (let i = 1; i <= pageCount; i += 1) {
      doc.setPage(i)
      doc.setFont('helvetica', 'bold')
      doc.setFontSize(34)
      doc.setTextColor(215, 195, 175)
      doc.text(safeAscii(watermarkText), 105, 155, { align: 'center', angle: 35 })
    }
  }

  addFooterToAllPages(
    doc,
    isApprovedStatus
      ? `CarbonKhata Buyer-Approved Summary | Ref ${reportRef} | Generated ${generatedOn}`
      : `CarbonKhata ${safeAscii(watermarkText)} | Ref ${reportRef} | Generated ${generatedOn}`
  )
  return doc
}

export async function exportInternalPdf(params: {
  facilityName: string
  reportingPeriod: string
  generatedAt?: string | Date
  referenceId?: string
  isDemo?: boolean
  calculation?: LedgerCalculation | null
  auditResult?: AuditResult | null
  recommendations?: CircularIntervention[]
}): Promise<void> {
  const doc = await generateInternalPdfDoc(params)
  const slug = params.facilityName.toLowerCase().replace(/[^a-z0-9]+/g, '_')
  const dateStamp = formatIsoDate(params.generatedAt)
  triggerPdfBlobDownload(doc, `carbonkhata_internal_${slug}_${dateStamp}.pdf`)
}

export async function exportBuyerPdf(
  payload: BuyerReportPayload,
  generatedAt?: string | Date,
  options?: BuyerPdfOptions
): Promise<void> {
  const doc = await generateBuyerPdfDoc(payload, generatedAt, options)
  const slug = payload.facility_label.toLowerCase().replace(/[^a-z0-9]+/g, '_')
  const dateStamp = formatIsoDate(generatedAt)
  const rawStatus = (options?.reportStatus || '').toLowerCase()
  const isApproved =
    rawStatus === 'approved' ||
    rawStatus === 'shared' ||
    (!rawStatus && Boolean(payload.approval_date))
  const prefix = isApproved ? 'carbonkhata_buyer' : 'carbonkhata_draft_buyer'
  triggerPdfBlobDownload(doc, `${prefix}_r${payload.report_revision}_${slug}_${dateStamp}.pdf`)
}

/**
 * Legacy-compatible wrappers (now lazy-loaded and free of hardcoded dates/claims).
 */
export async function generateAuditPDF(
  auditResult: AuditResult,
  recommendations: CircularIntervention[]
): Promise<jsPDF> {
  return generateInternalPdfDoc({
    facilityName: auditResult.facility_name,
    reportingPeriod: auditResult.reporting_period,
    auditResult,
    recommendations,
    isDemo: auditResult.is_illustrative,
  })
}

export async function downloadAuditPDF(
  auditResult: AuditResult,
  recommendations: CircularIntervention[]
): Promise<void> {
  await exportInternalPdf({
    facilityName: auditResult.facility_name,
    reportingPeriod: auditResult.reporting_period,
    auditResult,
    recommendations,
    isDemo: auditResult.is_illustrative,
  })
}

export async function printAuditPDF(
  auditResult: AuditResult,
  recommendations: CircularIntervention[]
): Promise<void> {
  const doc = await generateAuditPDF(auditResult, recommendations)
  const blob = doc.output('blob')
  const blobUrl = URL.createObjectURL(blob)

  const iframe = document.createElement('iframe')
  iframe.style.position = 'fixed'
  iframe.style.right = '0'
  iframe.style.bottom = '0'
  iframe.style.width = '0'
  iframe.style.height = '0'
  iframe.style.border = '0'
  iframe.src = blobUrl
  document.body.appendChild(iframe)

  iframe.onload = () => {
    try {
      iframe.contentWindow?.focus()
      iframe.contentWindow?.print()
    } catch {
      window.open(blobUrl, '_blank', 'noopener,noreferrer')
    }
    setTimeout(() => {
      try {
        document.body.removeChild(iframe)
        URL.revokeObjectURL(blobUrl)
      } catch {
        // Safe cleanup
      }
    }, 60000)
  }
}
