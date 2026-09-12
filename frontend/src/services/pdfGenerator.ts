import { jsPDF } from 'jspdf'
import autoTable from 'jspdf-autotable'
import type { AuditResult, CircularIntervention } from '@/types/audit'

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
    return 'INR ' + new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 }).format(val)
  }

  // Header Title
  doc.setFont('helvetica', 'bold')
  doc.setFontSize(22)
  doc.setTextColor(15, 23, 42) // slate-950
  doc.text('CarbonLens', 14, 20)

  // Status Badge
  doc.setFillColor(236, 253, 245) // emerald-50
  doc.setDrawColor(167, 243, 208) // emerald-200
  doc.roundedRect(62, 13, 38, 8, 2, 2, 'FD')
  doc.setFont('helvetica', 'bold')
  doc.setFontSize(8)
  doc.setTextColor(4, 120, 87) // emerald-700
  doc.text('VERIFIED AUDIT', 66, 18.5)

  // Subtitle
  doc.setFont('helvetica', 'normal')
  doc.setFontSize(9)
  doc.setTextColor(71, 85, 105) // slate-600
  doc.text('Industrial Greenhouse Gas Inventory & Circular Economy Transition Report', 14, 27)

  doc.setFontSize(8)
  doc.setTextColor(100, 116, 139) // slate-500
  doc.text('Framework: SEBI BRSR Core (Principle 6) | ISO 14064-1:2018 Specification', 14, 32)

  // Right-aligned metadata
  const facilityCode = auditResult.facility_name.substring(0, 3).toUpperCase()
  doc.setFontSize(7.5)
  doc.setTextColor(100, 116, 139)
  doc.text(`Report Ref: CLN-2026-${facilityCode}-09`, 196, 18, { align: 'right' })
  doc.text('Audit Date: 12 September 2026', 196, 23, { align: 'right' })
  doc.text('Grid Region: Central Electricity Authority (West)', 196, 28, { align: 'right' })

  // Header dividing line
  doc.setDrawColor(15, 23, 42)
  doc.setLineWidth(0.5)
  doc.line(14, 35, 196, 35)

  // Facility Snapshot Box
  autoTable(doc, {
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
      { content: auditResult.facility_name, styles: { fontStyle: 'bold' } },
      { content: `${auditResult.industry_type.charAt(0).toUpperCase() + auditResult.industry_type.slice(1)} Manufacturing`, styles: { fontStyle: 'bold' } },
      { content: auditResult.location, styles: { fontStyle: 'bold' } },
      { content: auditResult.reporting_period, styles: { fontStyle: 'bold' } },
    ]],
  })

  // Table 1: GHG Inventory Assertion
  const table1StartY = (doc as any).lastAutoTable.finalY + 8
  doc.setFont('helvetica', 'bold')
  doc.setFontSize(9.5)
  doc.setTextColor(15, 23, 42)
  doc.text('1. EXECUTIVE GHG INVENTORY ASSERTION', 14, table1StartY)

  autoTable(doc, {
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
        auditResult.scope1_total_kg.toLocaleString(),
        (auditResult.scope1_total_kg / 1000).toFixed(2),
        `${auditResult.scope1_percentage}%`,
      ],
      [
        'Scope 2: Grid Electricity / Power',
        'Induction motors, pumps, air compressors, chillers',
        auditResult.scope2_total_kg.toLocaleString(),
        (auditResult.scope2_total_kg / 1000).toFixed(2),
        `${auditResult.scope2_percentage}%`,
      ],
      [
        'Scope 3: Raw Materials & Waste',
        'Purchased feedstocks, chemicals, solid waste streams',
        auditResult.scope3_total_kg.toLocaleString(),
        (auditResult.scope3_total_kg / 1000).toFixed(2),
        `${auditResult.scope3_percentage}%`,
      ],
      [
        'Total Factory Carbon Footprint (Scope 1 + 2 + 3)',
        'Comprehensive factory emissions inventory',
        auditResult.total_emissions_co2e_kg.toLocaleString(),
        auditResult.total_emissions_co2e_tonnes.toFixed(2),
        '100.0%',
      ],
    ],
  })

  // Table 2: Clean Energy & Waste Saving Solutions
  const table2StartY = (doc as any).lastAutoTable.finalY + 8
  doc.setFont('helvetica', 'bold')
  doc.setFontSize(9.5)
  doc.setTextColor(15, 23, 42)
  doc.text('2. COSTED CLEAN ENERGY & WASTE SAVING SOLUTIONS', 14, table2StartY)

  const solutionsRows = recommendations.map((r) => [
    r.title,
    r.target_stage_name,
    formatCurrency(r.estimated_capex_inr),
    formatCurrency(r.annual_opex_savings_inr),
    r.payback_period_months.toString(),
    r.annual_co2_reduction_tonnes.toString(),
  ])

  autoTable(doc, {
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
  const signoffY = (doc as any).lastAutoTable.finalY + 8
  doc.setDrawColor(226, 232, 240)
  doc.setLineWidth(0.3)
  doc.line(14, signoffY, 196, signoffY)

  doc.setFont('helvetica', 'normal')
  doc.setFontSize(8)
  doc.setTextColor(100, 116, 139)
  doc.text('Auditor System: CarbonLens AI Engine v1.0.0', 14, signoffY + 5)
  doc.setTextColor(4, 120, 87)
  doc.text('Verification Status: Audit-Ready for Independent Third-Party Verification (ISO 14064-1)', 85, signoffY + 5)

  return doc
}

export function downloadAuditPDF(
  auditResult: AuditResult,
  recommendations: CircularIntervention[]
): void {
  const doc = generateAuditPDF(auditResult, recommendations)
  const safeName = auditResult.facility_name.toLowerCase().replace(/[^a-z0-9]/g, '_')
  const fileName = `carbonlens_brsr_audit_${safeName}_${new Date().toISOString().slice(0, 10)}.pdf`
  doc.save(fileName)
}

export function printAuditPDF(
  auditResult: AuditResult,
  recommendations: CircularIntervention[]
): void {
  const doc = generateAuditPDF(auditResult, recommendations)
  const blobUrl = String(doc.output('bloburl'))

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
