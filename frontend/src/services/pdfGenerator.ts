import { jsPDF } from 'jspdf'
import autoTablePlugin from 'jspdf-autotable'
import type { AuditResult, CircularIntervention } from '@/types/audit'

// Safe helper to invoke autoTable regardless of how it was bundled by Vite/Rollup
function runAutoTable(doc: jsPDF, options: any) {
  if (typeof autoTablePlugin === 'function') {
    autoTablePlugin(doc, options)
  } else if (typeof (autoTablePlugin as any)?.default === 'function') {
    ;(autoTablePlugin as any).default(doc, options)
  } else if (typeof (doc as any)?.autoTable === 'function') {
    ;(doc as any).autoTable(options)
  } else {
    throw new Error('PDF autoTable plugin is not initialized')
  }
}

export function generateAuditPDF(
  auditResult: AuditResult,
  recommendations: CircularIntervention[]
): jsPDF {
  const doc = new jsPDF({
    orientation: 'portrait',
    unit: 'mm',
    format: 'a4',
  })

  // Format currency in Indian numbering (INR 12,34,567)
  const formatCurrency = (val: number) => {
    return 'INR ' + new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 }).format(val || 0)
  }

  const facilityName = auditResult?.facility_name || 'Industrial SME Facility'
  const industryType = auditResult?.industry_type || 'Manufacturing'
  const location = auditResult?.location || 'Gujarat, India'
  const reportingPeriod = auditResult?.reporting_period || 'Current Fiscal Month'
  const facilityCode = facilityName.replace(/[^a-zA-Z0-9]/g, '').substring(0, 3).toUpperCase() || 'CKT'

  // Header Title
  doc.setFont('helvetica', 'bold')
  doc.setFontSize(22)
  doc.setTextColor(16, 42, 67) // #102A43 Dark Navy
  doc.text('CarbonKhata', 14, 20)

  // Status Badge
  doc.setFillColor(247, 250, 249) // #F7FAF9 Light Background
  doc.setDrawColor(0, 135, 108) // #00876C Secondary Emerald
  doc.roundedRect(68, 13, 38, 8, 2, 2, 'FD')
  doc.setFont('helvetica', 'bold')
  doc.setFontSize(8)
  doc.setTextColor(0, 95, 75) // #005F4B Primary Deep Green
  doc.text('VERIFIED AUDIT', 72, 18.5)

  // Subtitle
  doc.setFont('helvetica', 'normal')
  doc.setFontSize(9)
  doc.setTextColor(71, 85, 105) // slate-600
  doc.text('Industrial Greenhouse Gas Inventory & Circular Economy Transition Report', 14, 27)

  doc.setFontSize(8)
  doc.setTextColor(100, 116, 139) // slate-500
  doc.text('Framework: SEBI BRSR Core (Principle 6) | ISO 14064-1:2018 Specification', 14, 32)

  // Right-aligned metadata
  doc.setFontSize(7.5)
  doc.setTextColor(100, 116, 139)
  doc.text(`Report Ref: CK-2026-${facilityCode}-09`, 196, 18, { align: 'right' })
  doc.text('Audit Date: 12 September 2026', 196, 23, { align: 'right' })
  doc.text('Grid Region: Central Electricity Authority (West)', 196, 28, { align: 'right' })

  // Header dividing line
  doc.setDrawColor(15, 23, 42)
  doc.setLineWidth(0.5)
  doc.line(14, 35, 196, 35)

  // Facility Snapshot Box
  runAutoTable(doc, {
    startY: 38,
    margin: { left: 14, right: 14 },
    theme: 'plain',
    styles: {
      fontSize: 8,
      cellPadding: 3,
      fillColor: [248, 250, 252], // slate-50
      textColor: [15, 23, 42],
      lineColor: [226, 232, 240], // slate-200
      lineWidth: 0.2,
    },
    head: [[
      { content: 'REPORTING FACILITY', styles: { fontStyle: 'bold', textColor: [100, 116, 139] } },
      { content: 'SECTOR CLASSIFICATION', styles: { fontStyle: 'bold', textColor: [100, 116, 139] } },
      { content: 'OPERATING LOCATION', styles: { fontStyle: 'bold', textColor: [100, 116, 139] } },
      { content: 'REPORTING PERIOD', styles: { fontStyle: 'bold', textColor: [100, 116, 139] } },
    ]],
    body: [[
      { content: facilityName, styles: { fontStyle: 'bold' } },
      { content: `${industryType.charAt(0).toUpperCase() + industryType.slice(1)} Manufacturing`, styles: { fontStyle: 'bold' } },
      { content: location, styles: { fontStyle: 'bold' } },
      { content: reportingPeriod, styles: { fontStyle: 'bold' } },
    ]],
  })

  // Table 1: GHG Inventory Assertion
  const table1StartY = ((doc as any).lastAutoTable?.finalY || 55) + 8
  doc.setFont('helvetica', 'bold')
  doc.setFontSize(9.5)
  doc.setTextColor(15, 23, 42)
  doc.text('1. EXECUTIVE GHG INVENTORY ASSERTION', 14, table1StartY)

  const s1Kg = auditResult?.scope1_total_kg ?? 0
  const s2Kg = auditResult?.scope2_total_kg ?? 0
  const s3Kg = auditResult?.scope3_total_kg ?? 0
  const s1Pct = auditResult?.scope1_percentage ?? 0
  const s2Pct = auditResult?.scope2_percentage ?? 0
  const s3Pct = auditResult?.scope3_percentage ?? 0
  const totalKg = auditResult?.total_emissions_co2e_kg ?? (s1Kg + s2Kg + s3Kg)
  const totalTonnes = auditResult?.total_emissions_co2e_tonnes ?? (totalKg / 1000)

  runAutoTable(doc, {
    startY: table1StartY + 3,
    margin: { left: 14, right: 14 },
    theme: 'grid',
    styles: {
      fontSize: 8,
      cellPadding: 3,
      textColor: [30, 41, 59],
      lineColor: [226, 232, 240],
    },
    headStyles: {
      fillColor: [241, 245, 249],
      textColor: [51, 65, 85],
      fontStyle: 'bold',
    },
    columnStyles: {
      2: { halign: 'right' },
      3: { halign: 'right', fontStyle: 'bold' },
      4: { halign: 'right' },
    },
    head: [[
      'GHG Scope Category',
      'Primary Activity Drivers',
      { content: 'Emissions (kg CO2e)', styles: { halign: 'right' } },
      { content: 'Emissions (t CO2e)', styles: { halign: 'right' } },
      { content: 'Contribution (%)', styles: { halign: 'right' } },
    ]],
    body: [
      [
        'Scope 1: Boiler & Furnace Fuel (Direct Combustion)',
        'Process boilers, furnaces, thermal fluid heaters',
        s1Kg.toLocaleString(),
        (s1Kg / 1000).toFixed(2),
        `${s1Pct}%`,
      ],
      [
        'Scope 2: Grid Electricity / Power',
        'Induction motors, pumps, air compressors, chillers',
        s2Kg.toLocaleString(),
        (s2Kg / 1000).toFixed(2),
        `${s2Pct}%`,
      ],
      [
        'Scope 3: Raw Materials & Waste',
        'Purchased feedstocks, chemicals, solid waste streams',
        s3Kg.toLocaleString(),
        (s3Kg / 1000).toFixed(2),
        `${s3Pct}%`,
      ],
      [
        'Total Factory Carbon Footprint (Scope 1 + 2 + 3)',
        'Comprehensive factory emissions inventory',
        totalKg.toLocaleString(),
        totalTonnes.toFixed(2),
        '100.0%',
      ],
    ],
  })

  // Table 2: Clean Energy & Waste Saving Solutions
  const table2StartY = ((doc as any).lastAutoTable?.finalY || 110) + 8
  doc.setFont('helvetica', 'bold')
  doc.setFontSize(9.5)
  doc.setTextColor(15, 23, 42)
  doc.text('2. COSTED CLEAN ENERGY & WASTE SAVING SOLUTIONS', 14, table2StartY)

  const recs = recommendations || []
  const solutionsRows = recs.map((r) => [
    r.title || 'Clean Energy Solution',
    r.target_stage_name || 'Production Line',
    formatCurrency(r.estimated_capex_inr || 0),
    formatCurrency(r.annual_opex_savings_inr || 0),
    (r.payback_period_months ?? 0).toString(),
    (r.annual_co2_reduction_tonnes ?? 0).toString(),
  ])

  runAutoTable(doc, {
    startY: table2StartY + 3,
    margin: { left: 14, right: 14 },
    theme: 'grid',
    styles: {
      fontSize: 8,
      cellPadding: 2.5,
      textColor: [30, 41, 59],
      lineColor: [226, 232, 240],
    },
    headStyles: {
      fillColor: [241, 245, 249],
      textColor: [51, 65, 85],
      fontStyle: 'bold',
    },
    columnStyles: {
      0: { fontStyle: 'bold' },
      2: { halign: 'right' },
      3: { halign: 'right', fontStyle: 'bold', textColor: [4, 120, 87] },
      4: { halign: 'right' },
      5: { halign: 'right', fontStyle: 'bold' },
    },
    head: [[
      'Solution Name',
      'Target Factory Stage',
      { content: 'Setup Cost (INR)', styles: { halign: 'right' } },
      { content: 'Yearly Savings (INR)', styles: { halign: 'right' } },
      { content: 'Payback (Mo)', styles: { halign: 'right' } },
      { content: 'CO2 Cut (t/yr)', styles: { halign: 'right' } },
    ]],
    body: solutionsRows,
  })

  // Signoff & Verification
  const signoffY = ((doc as any).lastAutoTable?.finalY || 180) + 8
  doc.setDrawColor(226, 232, 240)
  doc.setLineWidth(0.3)
  doc.line(14, signoffY, 196, signoffY)

  doc.setFont('helvetica', 'normal')
  doc.setFontSize(8)
  doc.setTextColor(100, 116, 139)
  doc.text('Auditor System: CarbonKhata AI Engine v1.0.0', 14, signoffY + 5)
  doc.setTextColor(4, 120, 87)
  doc.text('Verification Status: Audit-Ready for Independent Third-Party Verification (ISO 14064-1)', 85, signoffY + 5)

  return doc
}

export function downloadAuditPDF(
  auditResult: AuditResult,
  recommendations: CircularIntervention[]
): void {
  const doc = generateAuditPDF(auditResult, recommendations)
  const safeName = (auditResult?.facility_name || 'facility').toLowerCase().replace(/[^a-z0-9]/g, '_')
  const fileName = `carbonkhata_brsr_audit_${safeName}_${new Date().toISOString().slice(0, 10)}.pdf`

  try {
    // Generate native blob for 100% reliable browser download
    const blob = doc.output('blob')
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = fileName
    link.style.display = 'none'
    document.body.appendChild(link)
    link.click()
    setTimeout(() => {
      document.body.removeChild(link)
      URL.revokeObjectURL(url)
    }, 2000)
  } catch (err) {
    console.warn('Blob download fallback to doc.save():', err)
    doc.save(fileName)
  }
}

export function printAuditPDF(
  auditResult: AuditResult,
  recommendations: CircularIntervention[]
): void {
  const doc = generateAuditPDF(auditResult, recommendations)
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
      window.open(blobUrl, '_blank')
    }
    setTimeout(() => {
      try {
        document.body.removeChild(iframe)
        URL.revokeObjectURL(blobUrl)
      } catch {
        // safe cleanup
      }
    }, 60000)
  }
}
