import React, { useEffect, useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileText,
  History,
  Lock,
  Plus,
  Printer,
  Share2,
  ShieldCheck,
  Trash2,
} from 'lucide-react'
import {
  ApiError,
  createReport,
  createReportGrant,
  fetchReportExport,
  getBuyerPreview,
  getReportRevisions,
  listBuyerRelationships,
  listReportGrants,
  listReports,
  revokeReportGrant,
  transitionReport,
} from '@/services/api'
import { exportBuyerPdf, exportInternalPdf } from '@/services/pdfGenerator'
import { downloadCsvFile } from '@/services/csvParser'
import type { AuditResult, CircularIntervention } from '@/types/audit'
import type {
  AccessGrant,
  BuyerRelationship,
  BuyerReportPayload,
  LedgerCalculation,
  Report,
  ReportRevision,
  ReportStatus,
  Role,
} from '@/types/platform'
import { useI18n } from '@/lib/i18n'
import { formatDateIN, formatINR, formatNumberIN, formatTCO2e } from '@/lib/utils'
import { Card, CardContent } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { StatusBadge } from '@/components/ui/status-badge'
import { EmptyState } from '@/components/ui/empty-state'
import { ErrorState } from '@/components/ui/error-state'
import { Skeleton } from '@/components/ui/skeleton'
import { toast } from '@/components/ui/sonner'

export interface ComplianceReportProps {
  orgId?: string
  facilityId?: string
  periodId?: string
  role?: Role
  isDemo?: boolean
  isOpen?: boolean
  onClose?: () => void
  auditResult?: AuditResult | null
  ledgerCalc?: LedgerCalculation | null
  recommendations?: CircularIntervention[]
  facilityName?: string
  periodLabel?: string
  inline?: boolean
}

const LIFECYCLE_STEPS: ReportStatus[] = [
  'draft',
  'review_required',
  'ready_for_approval',
  'approved',
  'shared',
]

function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename.replace(/[^a-zA-Z0-9._-]/g, '_')
  link.style.display = 'none'
  document.body.appendChild(link)
  link.click()
  setTimeout(() => {
    document.body.removeChild(link)
    URL.revokeObjectURL(url)
  }, 1500)
}

export const ComplianceReport: React.FC<ComplianceReportProps> = ({
  orgId,
  facilityId,
  periodId,
  role,
  isDemo = false,
  isOpen = false,
  onClose,
  auditResult,
  ledgerCalc,
  recommendations = [],
  facilityName,
  periodLabel,
  inline = false,
}) => {
  const { t, lang } = useI18n()
  const isOwner = role === 'owner'
  const isBuyer = role === 'buyer_reviewer'
  const canDraft = role === 'owner' || role === 'operator'

  const [tab, setTab] = useState<'internal' | 'buyer' | 'grants' | 'revisions'>(
    isBuyer ? 'buyer' : 'internal'
  )
  const [reports, setReports] = useState<Report[]>([])
  const [selectedReportId, setSelectedReportId] = useState<string>('')
  const [buyerPreview, setBuyerPreview] = useState<BuyerReportPayload | null>(null)
  const [revisions, setRevisions] = useState<ReportRevision[]>([])
  const [grants, setGrants] = useState<AccessGrant[]>([])
  const [buyerRelationships, setBuyerRelationships] = useState<BuyerRelationship[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<ApiError | Error | null>(null)
  const [reloadNonce, setReloadNonce] = useState(0)

  // Draft dialog
  const [createOpen, setCreateOpen] = useState(false)
  const [draftTitle, setDraftTitle] = useState('')
  const [draftType, setDraftType] = useState<'buyer_report' | 'internal_report'>('buyer_report')
  const [draftBoundary, setDraftBoundary] = useState('')
  const [creating, setCreating] = useState(false)

  // Lifecycle transition confirmation
  const [pendingTransition, setPendingTransition] = useState<{
    target: ReportStatus
    label: string
    description: string
  } | null>(null)
  const [transitionReason, setTransitionReason] = useState('')

  // Grant form
  const [grantRelId, setGrantRelId] = useState('')
  const [revokeTarget, setRevokeTarget] = useState<AccessGrant | null>(null)
  const [exportingPdf, setExportingPdf] = useState(false)

  const generatedOn = new Date().toISOString()

  useEffect(() => {
    if (isBuyer) setTab('buyer')
  }, [isBuyer])

  useEffect(() => {
    if (!orgId || (!inline && !isOpen)) return
    const controller = new AbortController()
    setLoading(true)
    setError(null)
    listReports(
      { facility_id: facilityId || undefined, period_id: periodId || undefined },
      { signal: controller.signal }
    )
      .then((res) => {
        setReports(res)
        if (res.length > 0 && !res.some((r) => r.id === selectedReportId)) {
          setSelectedReportId(res[0].id)
        }
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setError(err instanceof Error ? err : new Error('Failed to load reports'))
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [orgId, facilityId, periodId, inline, isOpen, reloadNonce])

  const selectedReport = reports.find((r) => r.id === selectedReportId) ?? null

  useEffect(() => {
    if (!selectedReport || (!inline && !isOpen)) {
      setBuyerPreview(null)
      setRevisions([])
      setGrants([])
      return
    }
    const controller = new AbortController()
    if (isBuyer) {
      setBuyerPreview(selectedReport.buyer_payload ?? null)
    } else {
      getBuyerPreview(selectedReport.id, { signal: controller.signal })
        .then((p) => setBuyerPreview(p))
        .catch(() => {
          if (!controller.signal.aborted) setBuyerPreview(selectedReport.buyer_payload ?? null)
        })
    }
    getReportRevisions(selectedReport.id, { signal: controller.signal })
      .then((res) => setRevisions(res))
      .catch(() => {
        if (!controller.signal.aborted) setRevisions([])
      })
    if (isOwner) {
      listReportGrants(selectedReport.id, { signal: controller.signal })
        .then((res) => setGrants(res))
        .catch(() => {
          if (!controller.signal.aborted) setGrants([])
        })
        listBuyerRelationships({ signal: controller.signal })
        .then((res) => setBuyerRelationships(res.filter((b) => b.status === 'active' || b.status === 'approved')))
        .catch(() => {
          if (!controller.signal.aborted) setBuyerRelationships([])
        })
    }
    return () => controller.abort()
  }, [selectedReport?.id, selectedReport?.version, isBuyer, isOwner, inline, isOpen, reloadNonce])

  const handleCreateDraft = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!facilityId || !periodId || !draftTitle.trim()) {
      toast.error('Select a facility, period, and enter a report title.')
      return
    }
    setCreating(true)
    try {
      const created = await createReport({
        facility_id: facilityId,
        period_id: periodId,
        title: draftTitle.trim(),
        report_type: draftType,
        boundary_note: draftBoundary.trim() || null,
      })
      setReports((prev) => [created, ...prev])
      setSelectedReportId(created.id)
      setDraftTitle('')
      setDraftBoundary('')
      setCreateOpen(false)
      toast.success('Draft report created.')
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Failed to create report.')
    } finally {
      setCreating(false)
    }
  }

  const handleConfirmTransition = async () => {
    if (!selectedReport || !pendingTransition) return
    try {
      const updated = await transitionReport(selectedReport.id, {
        target_status: pendingTransition.target,
        reason: transitionReason.trim() || null,
        version: selectedReport.version,
      })
      setReports((prev) => prev.map((r) => (r.id === updated.id ? updated : r)))
      setPendingTransition(null)
      setTransitionReason('')
      setReloadNonce((n) => n + 1)
      toast.success(`Report status updated to ${updated.status.replace(/_/g, ' ')}.`)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Transition blocked or failed.')
    }
  }

  const handleGrant = async () => {
    if (!selectedReport || !grantRelId) return
    try {
      const created = await createReportGrant(selectedReport.id, {
        buyer_relationship_id: grantRelId,
      })
      setGrants((prev) => [created, ...prev])
      setGrantRelId('')
      toast.success('Buyer access granted for this revision.')
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Could not grant buyer access.')
    }
  }

  const handleRevoke = async () => {
    if (!selectedReport || !revokeTarget) return
    try {
      await revokeReportGrant(selectedReport.id, revokeTarget.id)
      setGrants((prev) =>
        prev.map((g) => (g.id === revokeTarget.id ? { ...g, revoked_at: new Date().toISOString() } : g))
      )
      setRevokeTarget(null)
      toast.success('Access revoked for future portal requests and downloads.')
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Failed to revoke access.')
    }
  }

  const handleExportPdf = async (kind: 'internal' | 'buyer') => {
    setExportingPdf(true)
    try {
      if (kind === 'buyer') {
        const payload = buyerPreview ?? selectedReport?.buyer_payload
        if (!payload) {
          toast.error('Buyer summary preview unavailable.')
          return
        }
        await exportBuyerPdf(payload, generatedOn)
      } else {
        await exportInternalPdf({
          facilityName: facilityName || auditResult?.facility_name || 'Facility',
          reportingPeriod: periodLabel || ledgerCalc?.period_label || auditResult?.reporting_period || 'Period',
          generatedAt: generatedOn,
          referenceId: selectedReport?.id,
          isDemo: isDemo || ledgerCalc?.is_illustrative || auditResult?.is_illustrative,
          calculation: ledgerCalc,
          auditResult,
          recommendations,
        })
      }
      toast.success('PDF generated.')
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'PDF export failed.')
    } finally {
      setExportingPdf(false)
    }
  }

  const handleExportFile = async (fmt: 'json' | 'csv') => {
    if (selectedReport) {
      try {
        const blob = await fetchReportExport(selectedReport.id, fmt)
        downloadBlob(blob, `carbonkhata_report_r${selectedReport.current_revision}_${selectedReport.id}.${fmt}`)
        return
      } catch (err) {
        toast.error(err instanceof Error ? err.message : 'Export failed.')
        return
      }
    }
    if (auditResult && !isBuyer) {
      if (fmt === 'csv') {
        downloadCsvFile(
          `carbonkhata_internal_${auditResult.facility_name.toLowerCase().replace(/\s+/g, '_')}.csv`,
          ['Scope', 'Emissions_kg_CO2e', 'Emissions_tCO2e', 'Share_Pct'],
          [
            ['Scope 1', auditResult.scope1_total_kg, auditResult.scope1_total_kg / 1000, auditResult.scope1_percentage],
            ['Scope 2', auditResult.scope2_total_kg, auditResult.scope2_total_kg / 1000, auditResult.scope2_percentage],
            ['Scope 3', auditResult.scope3_total_kg, auditResult.scope3_total_kg / 1000, auditResult.scope3_percentage],
            ['Total', auditResult.total_emissions_co2e_kg, auditResult.total_emissions_co2e_tonnes, 100],
          ]
        )
      } else {
        const payload = {
          facility_name: auditResult.facility_name,
          reporting_period: auditResult.reporting_period,
          generated_on: generatedOn,
          disclaimer: t('disclaimers.estimateOnly'),
          scope1_tco2e: auditResult.scope1_total_kg / 1000,
          scope2_tco2e: auditResult.scope2_total_kg / 1000,
          scope3_tco2e: auditResult.scope3_total_kg / 1000,
          total_tco2e: auditResult.total_emissions_co2e_tonnes,
          factor_versions: auditResult.factor_versions ?? [],
        }
        downloadBlob(
          new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' }),
          `carbonkhata_internal_${auditResult.facility_name.toLowerCase().replace(/\s+/g, '_')}.json`
        )
      }
    }
  }

  const handlePrint = () => {
    window.print()
  }

  const activePeriodLabel =
    buyerPreview?.period_label ||
    periodLabel ||
    ledgerCalc?.period_label ||
    auditResult?.reporting_period ||
    '—'

  const activeFacilityLabel =
    buyerPreview?.facility_label ||
    facilityName ||
    auditResult?.facility_name ||
    '—'

  const blockingIssues = selectedReport?.blocking_issues ?? []
  const hasBlocking = blockingIssues.length > 0 || Boolean(ledgerCalc?.is_partial && (ledgerCalc.conflict_count > 0 || ledgerCalc.missing_value_count > 0 || ledgerCalc.missing_factors.length > 0))
  const currentStepIdx = selectedReport ? LIFECYCLE_STEPS.indexOf(selectedReport.status) : -1

  const renderInternalSummary = () => {
    const s1 = ledgerCalc ? ledgerCalc.scope1_tco2e : (auditResult?.scope1_total_kg ?? 0) / 1000
    const s2 = ledgerCalc ? ledgerCalc.scope2_tco2e : (auditResult?.scope2_total_kg ?? 0) / 1000
    const s3 = ledgerCalc ? ledgerCalc.scope3_tco2e : (auditResult?.scope3_total_kg ?? 0) / 1000
    const total = ledgerCalc ? ledgerCalc.total_tco2e : auditResult?.total_emissions_co2e_tonnes ?? s1 + s2 + s3

    if (!ledgerCalc && !auditResult) {
      return (
        <EmptyState
          title="No calculation snapshot available"
          description="Add records in the ledger or calculate a preset before reviewing internal figures."
        />
      )
    }

    return (
      <div className="space-y-5">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 rounded-lg border border-border bg-muted/30 p-3.5 text-xs">
          <div>
            <span className="text-muted-foreground block">{t('common.facility')}</span>
            <span className="font-semibold text-foreground">{activeFacilityLabel}</span>
          </div>
          <div>
            <span className="text-muted-foreground block">{t('reports.reportingPeriodLabel')}</span>
            <span className="font-semibold text-foreground">{activePeriodLabel}</span>
          </div>
          <div>
            <span className="text-muted-foreground block">{t('reports.generatedOnLabel')}</span>
            <span className="font-semibold text-foreground">{formatDateIN(generatedOn, lang)}</span>
          </div>
        </div>

        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Scope Category</TableHead>
              <TableHead className="text-right">tCO₂e</TableHead>
              <TableHead className="text-right">Share</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <TableRow>
              <TableCell>{t('overview.scope1')}</TableCell>
              <TableCell className="text-right tabular-nums">{formatNumberIN(s1, 2)}</TableCell>
              <TableCell className="text-right tabular-nums">
                {total > 0 ? `${formatNumberIN((s1 / total) * 100, 1)}%` : '—'}
              </TableCell>
            </TableRow>
            <TableRow>
              <TableCell>{t('overview.scope2')}</TableCell>
              <TableCell className="text-right tabular-nums">{formatNumberIN(s2, 2)}</TableCell>
              <TableCell className="text-right tabular-nums">
                {total > 0 ? `${formatNumberIN((s2 / total) * 100, 1)}%` : '—'}
              </TableCell>
            </TableRow>
            <TableRow>
              <TableCell>{t('overview.scope3')}</TableCell>
              <TableCell className="text-right tabular-nums">{formatNumberIN(s3, 2)}</TableCell>
              <TableCell className="text-right tabular-nums">
                {total > 0 ? `${formatNumberIN((s3 / total) * 100, 1)}%` : '—'}
              </TableCell>
            </TableRow>
            <TableRow className="font-semibold">
              <TableCell>{t('overview.totalEmissions')}</TableCell>
              <TableCell className="text-right tabular-nums">{formatNumberIN(total, 2)}</TableCell>
              <TableCell className="text-right tabular-nums">{total > 0 ? '100.0%' : '—'}</TableCell>
            </TableRow>
          </TableBody>
        </Table>

        {ledgerCalc && ledgerCalc.raw_including_duplicates_tco2e > ledgerCalc.total_tco2e ? (
          <div className="rounded-lg border border-border bg-muted/40 p-3 text-xs text-muted-foreground">
            {t('overview.reportingCorrectionBody', {
              excluded: formatNumberIN(ledgerCalc.raw_including_duplicates_tco2e - ledgerCalc.total_tco2e, 2),
              raw: formatNumberIN(ledgerCalc.raw_including_duplicates_tco2e, 2),
              active: formatNumberIN(ledgerCalc.total_tco2e, 2),
            })}
          </div>
        ) : null}

        {recommendations.length > 0 ? (
          <div className="space-y-2">
            <h3 className="text-sm font-semibold text-foreground">
              Confidential Internal Upgrade Options (Never shared with buyers)
            </h3>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Measure</TableHead>
                  <TableHead className="text-right">Upfront Cost</TableHead>
                  <TableHead className="text-right">Annual Savings</TableHead>
                  <TableHead className="text-right">Avoided tCO₂e/yr</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {recommendations.map((rec) => (
                  <TableRow key={rec.id}>
                    <TableCell className="font-medium">{rec.title}</TableCell>
                    <TableCell className="text-right tabular-nums">{formatINR(rec.estimated_capex_inr)}</TableCell>
                    <TableCell className="text-right tabular-nums">{formatINR(rec.annual_opex_savings_inr)}</TableCell>
                    <TableCell className="text-right tabular-nums">{formatNumberIN(rec.annual_co2_reduction_tonnes, 2)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        ) : null}
      </div>
    )
  }

  const renderBuyerPreviewPanel = () => {
    if (!buyerPreview) {
      return (
        <EmptyState
          icon={<ShieldCheck className="h-5 w-5" aria-hidden="true" />}
          title={t('reports.buyerPreviewTitle')}
          description="Create or select a report draft to inspect the exact server-allowlisted payload visible to buyers before approval."
        />
      )
    }

    return (
      <div className="space-y-4">
        <div className="rounded-lg border border-info/40 bg-[hsl(var(--info-surface))] p-3 text-xs text-foreground space-y-1">
          <div className="font-semibold flex items-center gap-1.5">
            <ShieldCheck className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{t('reports.buyerPreviewTitle')}</span>
          </div>
          <p className="text-muted-foreground">{t('reports.buyerAllowlistNote')}</p>
        </div>

        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4 text-xs">
          <div className="rounded-lg border border-border bg-muted/30 p-3">
            <span className="text-muted-foreground block">facility_label</span>
            <span className="font-semibold text-foreground">{buyerPreview.facility_label}</span>
          </div>
          <div className="rounded-lg border border-border bg-muted/30 p-3">
            <span className="text-muted-foreground block">{t('reports.reportingPeriodLabel')}</span>
            <span className="font-semibold text-foreground">{buyerPreview.period_label}</span>
          </div>
          <div className="rounded-lg border border-border bg-muted/30 p-3">
            <span className="text-muted-foreground block">approval_date</span>
            <span className="font-semibold text-foreground">
              {buyerPreview.approval_date ? formatDateIN(buyerPreview.approval_date, lang) : 'Pending approval'}
            </span>
          </div>
          <div className="rounded-lg border border-border bg-muted/30 p-3">
            <span className="text-muted-foreground block">report_revision</span>
            <span className="font-semibold tabular-nums">Rev {buyerPreview.report_revision}</span>
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          <StatusBadge status={buyerPreview.is_partial ? 'partial' : 'complete'} />
          {buyerPreview.is_demo ? <StatusBadge status="illustrative" /> : null}
          <Badge variant="outline">exclusion_count: {buyerPreview.exclusion_count}</Badge>
        </div>

        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Allowlisted Field</TableHead>
              <TableHead className="text-right">Value</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <TableRow>
              <TableCell>scope1_tco2e</TableCell>
              <TableCell className="text-right tabular-nums">{formatTCO2e(buyerPreview.scope1_tco2e, 2)}</TableCell>
            </TableRow>
            <TableRow>
              <TableCell>scope2_tco2e</TableCell>
              <TableCell className="text-right tabular-nums">{formatTCO2e(buyerPreview.scope2_tco2e, 2)}</TableCell>
            </TableRow>
            <TableRow>
              <TableCell>scope3_tco2e</TableCell>
              <TableCell className="text-right tabular-nums">{formatTCO2e(buyerPreview.scope3_tco2e, 2)}</TableCell>
            </TableRow>
            <TableRow className="font-semibold">
              <TableCell>total_tco2e</TableCell>
              <TableCell className="text-right tabular-nums">{formatTCO2e(buyerPreview.total_tco2e, 2)}</TableCell>
            </TableRow>
            <TableRow>
              <TableCell>intensity_per_unit</TableCell>
              <TableCell className="text-right tabular-nums">
                {buyerPreview.intensity_per_unit !== null && buyerPreview.production_unit
                  ? `${formatNumberIN(buyerPreview.intensity_per_unit, 4)} tCO₂e / ${buyerPreview.production_unit}`
                  : '—'}
              </TableCell>
            </TableRow>
            <TableRow>
              <TableCell>methodology</TableCell>
              <TableCell className="text-right">{buyerPreview.methodology}</TableCell>
            </TableRow>
            <TableRow>
              <TableCell>factor_versions</TableCell>
              <TableCell className="text-right">{buyerPreview.factor_versions?.join(', ') || '—'}</TableCell>
            </TableRow>
            <TableRow>
              <TableCell>inclusions_summary</TableCell>
              <TableCell className="text-right text-xs text-muted-foreground">{buyerPreview.inclusions_summary}</TableCell>
            </TableRow>
            <TableRow>
              <TableCell>exclusions_summary</TableCell>
              <TableCell className="text-right text-xs text-muted-foreground">{buyerPreview.exclusions_summary}</TableCell>
            </TableRow>
          </TableBody>
        </Table>
      </div>
    )
  }

  const body = (
    <div className="space-y-5">
      {/* Header & Disclaimers */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between border-b border-border pb-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-bold text-foreground flex items-center gap-2">
              <FileText className="h-4 w-4 text-primary" aria-hidden="true" />
              {isBuyer ? t('reports.buyerReportTitle') : t('reports.title')}
            </h2>
            {isDemo || ledgerCalc?.is_illustrative ? <StatusBadge status="illustrative" /> : null}
          </div>
          <p className="text-xs text-muted-foreground">{t('reports.subtitle')}</p>
          <p className="text-xs text-muted-foreground">
            <strong>{t('reports.reportingPeriodLabel')}:</strong> {activePeriodLabel} ·{' '}
            <strong>{t('reports.generatedOnLabel')}:</strong> {formatDateIN(generatedOn, lang)}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 print:hidden">
          {canDraft && orgId && facilityId && periodId ? (
            <Button size="sm" onClick={() => setCreateOpen(true)}>
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              {t('reports.createDraft')}
            </Button>
          ) : null}
          <Button
            size="sm"
            variant="outline"
            disabled={exportingPdf}
            onClick={() => handleExportPdf(tab === 'buyer' || isBuyer ? 'buyer' : 'internal')}
          >
            <Download className="h-3.5 w-3.5" aria-hidden="true" />
            {tab === 'buyer' || isBuyer
              ? buyerPreview?.approval_date
                ? t('reports.exportPdf')
                : 'Export Draft PDF'
              : t('reports.exportPdf')}
          </Button>
          <Button size="sm" variant="outline" onClick={() => handleExportFile('csv')}>
            {t('reports.exportCsv')}
          </Button>
          <Button size="sm" variant="outline" onClick={() => handleExportFile('json')}>
            {t('reports.exportJson')}
          </Button>
          <Button size="sm" variant="outline" onClick={handlePrint}>
            <Printer className="h-3.5 w-3.5" aria-hidden="true" />
            {t('reports.printReport')}
          </Button>
        </div>
      </div>

      {/* Explicit non-compliance disclaimer + Devanagari PDF note */}
      <div className="rounded-lg border border-warning/40 bg-[hsl(var(--warning-surface))] p-3 text-xs text-foreground space-y-1">
        <p className="font-semibold">{t('disclaimers.estimateOnly')}</p>
        <p className="text-muted-foreground">{t('disclaimers.devanagariPdfNote')}</p>
      </div>

      {error ? (
        <ErrorState
          kind={error instanceof ApiError && error.isForbidden ? 'permission' : error instanceof ApiError && (error.isUnavailable || error.isNetwork) ? 'unavailable' : 'generic'}
          message={error.message}
          onRetry={() => setReloadNonce((n) => n + 1)}
        />
      ) : null}

      {/* Saved Reports Selector & Lifecycle Stepper */}
      {orgId ? (
        loading ? (
          <Skeleton className="h-24 w-full" />
        ) : reports.length > 0 ? (
          <Card className="print-avoid-break">
            <CardContent className="pt-4 space-y-4">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div className="flex flex-wrap items-center gap-2">
                  <Label htmlFor="report-selector" className="text-xs font-semibold">
                    Report:
                  </Label>
                  <Select value={selectedReportId} onValueChange={setSelectedReportId}>
                    <SelectTrigger id="report-selector" className="w-72">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {reports.map((r) => (
                        <SelectItem key={r.id} value={r.id}>
                          {r.title} (Rev {r.current_revision} · {r.status.replace(/_/g, ' ')})
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  {selectedReport ? <StatusBadge status={selectedReport.status} /> : null}
                </div>

                {/* Owner-only lifecycle buttons */}
                {selectedReport && !isBuyer ? (
                  <div className="flex flex-wrap items-center gap-2 print:hidden">
                    {canDraft && selectedReport.status === 'draft' ? (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() =>
                          setPendingTransition({
                            target: 'review_required',
                            label: 'Submit for review',
                            description: 'Move this draft report to Review required.',
                          })
                        }
                      >
                        Submit for review
                      </Button>
                    ) : null}
                    {canDraft && selectedReport.status === 'review_required' ? (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={hasBlocking}
                        onClick={() =>
                          setPendingTransition({
                            target: 'ready_for_approval',
                            label: 'Mark ready for approval',
                            description: 'Confirm all records, duplicates, and factors are reviewed.',
                          })
                        }
                      >
                        Mark ready
                      </Button>
                    ) : null}
                    {isOwner && selectedReport.status === 'ready_for_approval' ? (
                      <Button
                        size="sm"
                        disabled={hasBlocking}
                        onClick={() =>
                          setPendingTransition({
                            target: 'approved',
                            label: t('reports.approveButton'),
                            description:
                              'Explicit owner approval freezes an immutable revision snapshot. Sharing with buyers requires a separate action afterwards.',
                          })
                        }
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                        {t('reports.approveButton')}
                      </Button>
                    ) : null}
                    {isOwner && selectedReport.status === 'approved' ? (
                      <Button
                        size="sm"
                        onClick={() =>
                          setPendingTransition({
                            target: 'shared',
                            label: t('reports.shareButton'),
                            description:
                              'Separately enables sharing of the allowlisted buyer summary for granted buyer accounts. Private costs, invoices, and upgrades remain excluded.',
                          })
                        }
                      >
                        <Share2 className="h-3.5 w-3.5" aria-hidden="true" />
                        {t('reports.shareButton')}
                      </Button>
                    ) : null}
                    {isOwner && (selectedReport.status === 'approved' || selectedReport.status === 'shared') ? (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() =>
                          setPendingTransition({
                            target: 'withdrawn',
                            label: t('reports.withdrawButton'),
                            description: 'Withdraw this report from future buyer access.',
                          })
                        }
                      >
                        {t('reports.withdrawButton')}
                      </Button>
                    ) : null}
                    {!isOwner ? (
                      <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
                        <Lock className="h-3 w-3" aria-hidden="true" />
                        Owner approval required
                      </span>
                    ) : null}
                  </div>
                ) : null}
              </div>

              {/* Lifecycle Stepper */}
              {selectedReport ? (
                <ol className="grid grid-cols-2 sm:grid-cols-5 gap-2" aria-label="Report lifecycle">
                  {LIFECYCLE_STEPS.map((step, idx) => {
                    const reached = currentStepIdx >= idx
                    const active = selectedReport.status === step
                    return (
                      <li
                        key={step}
                        className={`rounded-lg border px-2.5 py-1.5 text-center text-xs font-medium ${
                          active
                            ? 'border-primary bg-accent text-accent-foreground'
                            : reached
                              ? 'border-primary/40 bg-muted/40 text-foreground'
                              : 'border-border bg-card text-muted-foreground'
                        }`}
                      >
                        {idx + 1}. {t(`statuses.${step}`, undefined, step.replace(/_/g, ' '))}
                      </li>
                    )
                  })}
                </ol>
              ) : null}

              {/* Blocking issues */}
              {hasBlocking ? (
                <div className="rounded-lg border border-destructive/40 bg-card p-3 text-xs text-destructive space-y-1">
                  <div className="font-semibold flex items-center gap-1.5">
                    <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    <span>{t('reports.approvalBlocked')}</span>
                  </div>
                  {blockingIssues.map((msg, i) => (
                    <p key={i} className="pl-5">• {msg}</p>
                  ))}
                </div>
              ) : null}
            </CardContent>
          </Card>
        ) : null
      ) : null}

      <Tabs value={tab} onValueChange={(v) => setTab(v as typeof tab)}>
        <TabsList className="print:hidden">
          {!isBuyer ? <TabsTrigger value="internal">{t('reports.tabInternal')}</TabsTrigger> : null}
          <TabsTrigger value="buyer">{t('reports.tabBuyer')}</TabsTrigger>
          {isOwner && selectedReport ? (
            <TabsTrigger value="grants">{t('reports.tabGrants')}</TabsTrigger>
          ) : null}
          {selectedReport ? (
            <TabsTrigger value="revisions" className="gap-1">
              <History className="h-3.5 w-3.5" aria-hidden="true" />
              {t('reports.tabRevisions')}
            </TabsTrigger>
          ) : null}
        </TabsList>

        {!isBuyer ? (
          <TabsContent value="internal" className="mt-4">
            {renderInternalSummary()}
          </TabsContent>
        ) : null}

        <TabsContent value="buyer" className="mt-4">
          {renderBuyerPreviewPanel()}
        </TabsContent>

        {isOwner && selectedReport ? (
          <TabsContent value="grants" className="mt-4 space-y-4">
            <div className="rounded-lg border border-warning/40 bg-[hsl(var(--warning-surface))] p-3 text-xs text-foreground">
              {t('disclaimers.downloadedCopies')}
            </div>

            <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
              <div className="flex-1 space-y-1">
                <Label htmlFor="grant-buyer-select" className="text-xs">
                  Active buyer relationship
                </Label>
                <Select value={grantRelId} onValueChange={setGrantRelId}>
                  <SelectTrigger id="grant-buyer-select">
                    <SelectValue placeholder="Select consented buyer" />
                  </SelectTrigger>
                  <SelectContent>
                    {buyerRelationships.map((b) => (
                      <SelectItem key={b.id} value={b.id}>
                        {b.buyer_name} {b.buyer_email ? `(${b.buyer_email})` : ''}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <Button size="sm" disabled={!grantRelId} onClick={handleGrant}>
                {t('reports.grantAccess')}
              </Button>
            </div>

            {grants.length === 0 ? (
              <EmptyState title="No buyer grants issued yet" description="Grant access only after explicitly approving and sharing the report." />
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Buyer</TableHead>
                    <TableHead>Revision</TableHead>
                    <TableHead>Granted</TableHead>
                    <TableHead>{t('common.status')}</TableHead>
                    <TableHead className="text-right">{t('common.actions')}</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {grants.map((g) => (
                    <TableRow key={g.id}>
                      <TableCell className="font-medium">{g.buyer_label || g.buyer_relationship_id || g.buyer_user_id || 'Buyer'}</TableCell>
                      <TableCell className="tabular-nums">Rev {g.report_revision}</TableCell>
                      <TableCell>{formatDateIN(g.granted_at, lang)}</TableCell>
                      <TableCell>
                        <StatusBadge status={g.revoked_at ? 'revoked' : 'active'} />
                      </TableCell>
                      <TableCell className="text-right">
                        {!g.revoked_at ? (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => setRevokeTarget(g)}
                          >
                            <Trash2 className="h-3.5 w-3.5 text-destructive" aria-hidden="true" />
                            {t('reports.revokeAccess')}
                          </Button>
                        ) : null}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </TabsContent>
        ) : null}

        {selectedReport ? (
          <TabsContent value="revisions" className="mt-4">
            {revisions.length === 0 ? (
              <EmptyState title="No immutable revisions recorded yet" description="Revisions are frozen when a report is approved or transitioned." />
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Revision</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead>Created</TableHead>
                    <TableHead>Approval Date</TableHead>
                    <TableHead>Notes</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {revisions.map((rev) => (
                    <TableRow key={rev.id}>
                      <TableCell className="font-semibold tabular-nums">Rev {rev.revision}</TableCell>
                      <TableCell><StatusBadge status={rev.status_at_snapshot} /></TableCell>
                      <TableCell>{formatDateIN(rev.created_at, lang, true)}</TableCell>
                      <TableCell>{rev.approval_date ? formatDateIN(rev.approval_date, lang) : '—'}</TableCell>
                      <TableCell className="text-xs text-muted-foreground">{rev.invalidated_reason || 'Immutable snapshot'}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </TabsContent>
        ) : null}
      </Tabs>

      {/* Create Draft Dialog */}
      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t('reports.createDraft')}</DialogTitle>
            <DialogDescription>Creates a draft tied to the selected facility and reporting period.</DialogDescription>
          </DialogHeader>
          <form onSubmit={handleCreateDraft} className="space-y-3 text-sm">
            <div className="space-y-1">
              <Label htmlFor="draft-title" className="text-xs">Title *</Label>
              <Input
                id="draft-title"
                required
                value={draftTitle}
                onChange={(e) => setDraftTitle(e.target.value)}
                placeholder="e.g. Monthly Facility Emissions Summary"
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="draft-type" className="text-xs">Report type</Label>
              <Select value={draftType} onValueChange={(v) => setDraftType(v as typeof draftType)}>
                <SelectTrigger id="draft-type">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="buyer_report">Buyer report (allowlisted summary)</SelectItem>
                  <SelectItem value="internal_report">Internal working report</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1">
              <Label htmlFor="draft-boundary" className="text-xs">Boundary note (optional)</Label>
              <Textarea
                id="draft-boundary"
                rows={2}
                value={draftBoundary}
                onChange={(e) => setDraftBoundary(e.target.value)}
                placeholder="e.g. Operational control — Plant 1 electricity, diesel, steel"
              />
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setCreateOpen(false)}>
                {t('common.cancel')}
              </Button>
              <Button type="submit" disabled={creating}>
                {creating ? t('common.saving') : t('common.create')}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Transition Confirmation AlertDialog */}
      <AlertDialog
        open={Boolean(pendingTransition)}
        onOpenChange={(o) => {
          if (!o) {
            setPendingTransition(null)
            setTransitionReason('')
          }
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{pendingTransition?.label}</AlertDialogTitle>
            <AlertDialogDescription>{pendingTransition?.description}</AlertDialogDescription>
          </AlertDialogHeader>
          <div className="space-y-1">
            <Label htmlFor="tr-reason" className="text-xs">Audit note (optional)</Label>
            <Input
              id="tr-reason"
              value={transitionReason}
              onChange={(e) => setTransitionReason(e.target.value)}
              placeholder="Brief reason recorded in audit log"
            />
          </div>
          <AlertDialogFooter>
            <AlertDialogCancel>{t('common.cancel')}</AlertDialogCancel>
            <AlertDialogAction onClick={handleConfirmTransition}>
              {t('common.confirm')}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      {/* Revoke Grant Confirmation */}
      <AlertDialog open={Boolean(revokeTarget)} onOpenChange={(o) => !o && setRevokeTarget(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{t('reports.revokeAccess')}?</AlertDialogTitle>
            <AlertDialogDescription>{t('disclaimers.downloadedCopies')}</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>{t('common.cancel')}</AlertDialogCancel>
            <AlertDialogAction onClick={handleRevoke}>
              {t('reports.revokeAccess')}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )

  if (inline) {
    return (
      <Card>
        <CardContent className="pt-6">{body}</CardContent>
      </Card>
    )
  }

  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && onClose?.()}>
      <DialogContent
        data-print-isolated="true"
        className="max-w-5xl max-h-[92vh] overflow-y-auto p-6"
      >
        {body}
      </DialogContent>
    </Dialog>
  )
}
