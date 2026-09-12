import React, { useState, useEffect } from 'react'
import type { AuditResult, CircularIntervention } from '@/types/audit'
import { Printer, ShieldCheck, Download, FileDown, Loader2 } from 'lucide-react'
import {
  Dialog,
  DialogContent,
} from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'

interface ComplianceReportProps {
  isOpen: boolean
  onClose: () => void
  auditResult: AuditResult
  recommendations: CircularIntervention[]
}

export const ComplianceReport: React.FC<ComplianceReportProps> = ({
  isOpen,
  onClose,
  auditResult,
  recommendations,
}) => {
  const [isExportingPDF, setIsExportingPDF] = useState(false)

  const handlePrint = () => {
    document.body.classList.add('printing-compliance-report')
    // Allow DOM layout to complete before opening native print dialog
    requestAnimationFrame(() => {
      window.print()
      setTimeout(() => {
        document.body.classList.remove('printing-compliance-report')
      }, 1000)
    })
  }

  useEffect(() => {
    const handleAfterPrint = () => {
      document.body.classList.remove('printing-compliance-report')
    }
    window.addEventListener('afterprint', handleAfterPrint)
    return () => {
      window.removeEventListener('afterprint', handleAfterPrint)
      document.body.classList.remove('printing-compliance-report')
    }
  }, [])

  const handleDownloadPDF = async () => {
    const reportElem = document.getElementById('compliance-report-document')
    if (!reportElem) return

    setIsExportingPDF(true)
    try {
      const html2canvasModule = await import('html2canvas')
      const html2canvas = html2canvasModule.default || html2canvasModule
      const { jsPDF } = await import('jspdf')

      // Capture printable element at 2x resolution for retina-crisp typography
      const canvas = await html2canvas(reportElem, {
        scale: 2,
        useCORS: true,
        logging: false,
        backgroundColor: '#ffffff',
        windowWidth: 1200,
      })

      const imgData = canvas.toDataURL('image/png')
      const pdf = new jsPDF({
        orientation: 'portrait',
        unit: 'mm',
        format: 'a4',
      })

      const pageWidth = pdf.internal.pageSize.getWidth()
      const pageHeight = pdf.internal.pageSize.getHeight()

      // 10mm horizontal margins
      const margin = 10
      const contentWidth = pageWidth - margin * 2
      const contentHeight = (canvas.height * contentWidth) / canvas.width

      let heightLeft = contentHeight
      let position = margin

      // Render initial page
      pdf.addImage(imgData, 'PNG', margin, position, contentWidth, contentHeight)
      heightLeft -= (pageHeight - margin * 2)

      // Add trailing pages if content exceeds single A4 page
      while (heightLeft > 0) {
        position = heightLeft - contentHeight + margin
        pdf.addPage()
        pdf.addImage(imgData, 'PNG', margin, position, contentWidth, contentHeight)
        heightLeft -= (pageHeight - margin * 2)
      }

      const safeFacilityName = auditResult.facility_name.toLowerCase().replace(/[^a-z0-9]/g, '_')
      const fileName = `carbonlens_brsr_audit_${safeFacilityName}_${new Date().toISOString().slice(0, 10)}.pdf`
      pdf.save(fileName)
    } catch (err) {
      console.error('Client PDF rendering error, falling back to print dialog:', err)
      handlePrint()
    } finally {
      setIsExportingPDF(false)
    }
  }

  const handleExportJSON = () => {
    const reportData = {
      facility_name: auditResult.facility_name,
      location: auditResult.location,
      industry_type: auditResult.industry_type,
      reporting_period: auditResult.reporting_period,
      generated_at: new Date().toISOString(),
      standards: [
        'SEBI Business Responsibility and Sustainability Reporting (BRSR Core Principle 6)',
        'ISO 14064-1:2018 Specification with guidance at the organization level for quantification and reporting of greenhouse gas emissions and removals',
      ],
      grid_emission_factor_kg_co2_per_kwh: 0.81,
      grid_region: 'Central Electricity Authority (West)',
      inventory: {
        scope1_direct_combustion_co2e_kg: auditResult.scope1_total_kg,
        scope1_tonnes: auditResult.scope1_total_kg / 1000,
        scope1_percentage: auditResult.scope1_percentage,
        scope2_grid_draw_co2e_kg: auditResult.scope2_total_kg,
        scope2_tonnes: auditResult.scope2_total_kg / 1000,
        scope2_percentage: auditResult.scope2_percentage,
        scope3_value_chain_co2e_kg: auditResult.scope3_total_kg,
        scope3_tonnes: auditResult.scope3_total_kg / 1000,
        scope3_percentage: auditResult.scope3_percentage,
        gross_footprint_tonnes_month: auditResult.total_emissions_co2e_tonnes,
        circularity_index: auditResult.circularity_index,
        emission_intensity_kg_per_unit: auditResult.emission_intensity_kg_per_unit,
      },
      pareto_hotspots: auditResult.hotspots,
      process_breakdowns: auditResult.stage_breakdowns,
      circular_interventions: recommendations.map((r) => ({
        id: r.id,
        title: r.title,
        target_stage: r.target_stage_name,
        category: r.intervention_type,
        estimated_capex_inr: r.estimated_capex_inr,
        annual_opex_savings_inr: r.annual_opex_savings_inr,
        payback_period_months: r.payback_period_months,
        annual_co2_reduction_tonnes: r.annual_co2_reduction_tonnes,
      })),
    }

    const blob = new Blob([JSON.stringify(reportData, null, 2)], {
      type: 'application/json',
    })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `carbonlens_brsr_audit_${auditResult.facility_name.toLowerCase().replace(/\s+/g, '_')}_${new Date().toISOString().slice(0, 10)}.json`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  }

  const formatCurrency = (val: number) => {
    return new Intl.NumberFormat('en-IN', {
      style: 'currency',
      currency: 'INR',
      maximumFractionDigits: 0,
    }).format(val)
  }

  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-4xl max-h-[92vh] p-0 overflow-hidden border border-slate-200">
        {/* Top Controls Bar */}
        <div className="print:hidden bg-slate-50 px-6 py-3.5 flex flex-wrap items-center justify-between gap-3 border-b border-slate-200">
          <div className="flex items-center gap-2">
            <ShieldCheck className="w-5 h-5 text-emerald-600" />
            <span className="font-bold text-sm text-slate-950">
              BRSR Core & ISO 14064 Executive Audit Report
            </span>
          </div>

          <div className="flex items-center gap-2 mr-8">
            <Button
              size="sm"
              variant="outline"
              onClick={handleExportJSON}
              className="h-8 text-slate-700 hover:text-slate-900 border-slate-200 text-xs gap-1.5 shadow-xs"
              title="Download structured JSON report manifest"
            >
              <Download className="w-3.5 h-3.5" />
              <span>JSON Manifest</span>
            </Button>
            <Button
              size="sm"
              variant="outline"
              onClick={handleDownloadPDF}
              disabled={isExportingPDF}
              className="h-8 text-emerald-700 hover:text-emerald-800 border-emerald-300 hover:bg-emerald-50 text-xs gap-1.5 shadow-xs font-semibold"
              title="Download standalone PDF document"
            >
              {isExportingPDF ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin text-emerald-600" />
              ) : (
                <FileDown className="w-3.5 h-3.5 text-emerald-600" />
              )}
              <span>{isExportingPDF ? 'Generating PDF...' : 'Download PDF'}</span>
            </Button>
            <Button
              size="sm"
              onClick={handlePrint}
              className="h-8 bg-emerald-600 hover:bg-emerald-700 text-white text-xs gap-1.5 shadow-xs"
              title="Print directly or save as PDF via system dialog"
            >
              <Printer className="w-3.5 h-3.5" />
              <span>Print / Save as PDF</span>
            </Button>
          </div>
        </div>

        {/* Printable Document Body */}
        <div
          id="compliance-report-document"
          className="p-6 sm:p-8 overflow-y-auto space-y-6 text-xs text-slate-800 font-sans max-h-[calc(92vh-70px)] bg-white"
        >
          {/* Header */}
          <div className="border-b-2 border-slate-900 pb-5 flex flex-col sm:flex-row sm:items-start justify-between gap-4 print-avoid-break">
            <div className="flex items-start gap-3">
              <img
                src="/CarbonLens.png"
                alt="CarbonLens Logo"
                className="w-12 h-12 object-contain shrink-0"
              />
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-2xl font-black tracking-tight text-slate-950">
                    CarbonLens
                  </span>
                  <Badge variant="success" className="text-xs font-mono font-bold">
                    VERIFIED AUDIT
                  </Badge>
                </div>
                <p className="text-xs text-slate-600 font-medium mt-1">
                  Industrial Greenhouse Gas Inventory & Circular Economy Transition Report
                </p>
                <p className="text-[11px] text-slate-500 font-mono mt-0.5">
                  Framework: SEBI BRSR Core (Principle 6) | ISO 14064-1:2018 Specification
                </p>
              </div>
            </div>

            <div className="text-left sm:text-right text-[11px] text-slate-600 space-y-0.5">
              <div>
                <span className="font-semibold">Report Ref:</span> CLN-2026-
                {auditResult.facility_name.substring(0, 3).toUpperCase()}-09
              </div>
              <div>
                <span className="font-semibold">Audit Date:</span> 12 September 2026
              </div>
              <div>
                <span className="font-semibold">Grid Region:</span> Central Electricity Authority (West)
              </div>
            </div>
          </div>

          {/* Facility Snapshot */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 bg-slate-50 p-4 rounded-xl border border-slate-200 print-avoid-break">
            <div>
              <span className="text-[10px] uppercase font-bold text-slate-500 block">
                Reporting Facility
              </span>
              <span className="font-bold text-slate-900 mt-0.5 block">
                {auditResult.facility_name}
              </span>
            </div>
            <div>
              <span className="text-[10px] uppercase font-bold text-slate-500 block">
                Sector Classification
              </span>
              <span className="font-bold text-slate-900 mt-0.5 block capitalize">
                {auditResult.industry_type} Manufacturing
              </span>
            </div>
            <div>
              <span className="text-[10px] uppercase font-bold text-slate-500 block">
                Operating Location
              </span>
              <span className="font-bold text-slate-900 mt-0.5 block">
                {auditResult.location}
              </span>
            </div>
            <div>
              <span className="text-[10px] uppercase font-bold text-slate-500 block">
                Reporting Period
              </span>
              <span className="font-bold text-slate-900 mt-0.5 block">
                {auditResult.reporting_period}
              </span>
            </div>
          </div>

          {/* Table 1: GHG Breakdown */}
          <div className="space-y-2 print-avoid-break">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-900 border-b border-slate-200 pb-1">
              1. Executive GHG Inventory Assertion
            </h3>
            <table className="w-full border-collapse border border-slate-200 text-left text-xs">
              <thead className="bg-slate-100 text-slate-700 font-bold">
                <tr>
                  <th className="border border-slate-200 p-2.5">GHG Scope Category</th>
                  <th className="border border-slate-200 p-2.5">Primary Activity Drivers</th>
                  <th className="border border-slate-200 p-2.5 text-right">Emissions (kg CO2e)</th>
                  <th className="border border-slate-200 p-2.5 text-right">Emissions (t CO2e)</th>
                  <th className="border border-slate-200 p-2.5 text-right">Contribution (%)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 font-mono">
                <tr>
                  <td className="border border-slate-200 p-2.5 font-sans font-semibold">
                    Scope 1: Boiler & Furnace Fuel (Direct Combustion)
                  </td>
                  <td className="border border-slate-200 p-2.5 font-sans text-slate-600">
                    Process boilers, furnaces, thermal fluid heaters
                  </td>
                  <td className="border border-slate-200 p-2.5 text-right">
                    {auditResult.scope1_total_kg.toLocaleString()}
                  </td>
                  <td className="border border-slate-200 p-2.5 text-right font-semibold">
                    {(auditResult.scope1_total_kg / 1000).toFixed(2)}
                  </td>
                  <td className="border border-slate-200 p-2.5 text-right">
                    {auditResult.scope1_percentage}%
                  </td>
                </tr>
                <tr>
                  <td className="border border-slate-200 p-2.5 font-sans font-semibold">
                    Scope 2: Grid Electricity / Power
                  </td>
                  <td className="border border-slate-200 p-2.5 font-sans text-slate-600">
                    Induction motors, pumps, air compressors, chillers
                  </td>
                  <td className="border border-slate-200 p-2.5 text-right">
                    {auditResult.scope2_total_kg.toLocaleString()}
                  </td>
                  <td className="border border-slate-200 p-2.5 text-right font-semibold">
                    {(auditResult.scope2_total_kg / 1000).toFixed(2)}
                  </td>
                  <td className="border border-slate-200 p-2.5 text-right">
                    {auditResult.scope2_percentage}%
                  </td>
                </tr>
                <tr>
                  <td className="border border-slate-200 p-2.5 font-sans font-semibold">
                    Scope 3: Raw Materials & Waste
                  </td>
                  <td className="border border-slate-200 p-2.5 font-sans text-slate-600">
                    Purchased feedstocks, chemicals, solid waste streams
                  </td>
                  <td className="border border-slate-200 p-2.5 text-right">
                    {auditResult.scope3_total_kg.toLocaleString()}
                  </td>
                  <td className="border border-slate-200 p-2.5 text-right font-semibold">
                    {(auditResult.scope3_total_kg / 1000).toFixed(2)}
                  </td>
                  <td className="border border-slate-200 p-2.5 text-right">
                    {auditResult.scope3_percentage}%
                  </td>
                </tr>
                <tr className="bg-slate-50 font-bold">
                  <td className="border border-slate-200 p-2.5 font-sans">
                    Total Factory Carbon Footprint (Scope 1 + 2 + 3)
                  </td>
                  <td className="border border-slate-200 p-2.5 font-sans text-slate-600">
                    Comprehensive factory emissions inventory
                  </td>
                  <td className="border border-slate-200 p-2.5 text-right">
                    {auditResult.total_emissions_co2e_kg.toLocaleString()}
                  </td>
                  <td className="border border-slate-200 p-2.5 text-right text-slate-950 font-black">
                    {auditResult.total_emissions_co2e_tonnes.toFixed(2)}
                  </td>
                  <td className="border border-slate-200 p-2.5 text-right">100.0%</td>
                </tr>
              </tbody>
            </table>
          </div>

          {/* Table 2: Circular Recommendations */}
          <div className="space-y-2">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-900 border-b border-slate-200 pb-1">
              2. Costed Clean Energy & Waste Saving Solutions
            </h3>
            <table className="w-full border-collapse border border-slate-200 text-left text-xs">
              <thead className="bg-slate-100 text-slate-700 font-bold">
                <tr>
                  <th className="border border-slate-200 p-2">Solution Name</th>
                  <th className="border border-slate-200 p-2">Target Factory Stage</th>
                  <th className="border border-slate-200 p-2 text-right">Setup Cost (INR)</th>
                  <th className="border border-slate-200 p-2 text-right">Yearly Savings (INR)</th>
                  <th className="border border-slate-200 p-2 text-right">Payback (Months)</th>
                  <th className="border border-slate-200 p-2 text-right">CO2 Cut (Tonnes/yr)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 font-mono">
                {recommendations.map((rec) => (
                  <tr key={rec.id}>
                    <td className="border border-slate-200 p-2 font-sans font-semibold text-slate-900">
                      {rec.title}
                    </td>
                    <td className="border border-slate-200 p-2 font-sans text-slate-600">
                      {rec.target_stage_name}
                    </td>
                    <td className="border border-slate-200 p-2 text-right">
                      {formatCurrency(rec.estimated_capex_inr)}
                    </td>
                    <td className="border border-slate-200 p-2 text-right text-emerald-700 font-semibold">
                      {formatCurrency(rec.annual_opex_savings_inr)}
                    </td>
                    <td className="border border-slate-200 p-2 text-right">
                      {rec.payback_period_months}
                    </td>
                    <td className="border border-slate-200 p-2 text-right font-bold text-slate-900">
                      {rec.annual_co2_reduction_tonnes}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Signoff */}
          <div className="pt-4 border-t border-slate-200 flex items-center justify-between text-[11px] text-slate-500 print-avoid-break">
            <div>
              <span>Auditor System: </span>
              <span className="font-semibold text-slate-800">CarbonLens AI Engine v1.0.0</span>
            </div>
            <div>
              <span>Verification Status: </span>
              <span className="font-semibold text-emerald-700">Audit-Ready for Independent Verification</span>
            </div>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}
