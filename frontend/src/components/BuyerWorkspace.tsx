import React, { useEffect, useMemo, useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import {
  AlertTriangle,
  Building2,
  Download,
  FileText,
  History,
  MessageSquare,
  Plus,
  Send,
  ShieldCheck,
  Target,
} from 'lucide-react'
import {
  ApiError,
  createClarification,
  createTarget,
  fetchReportExport,
  getBuyerFeed,
  getBuyerRollup,
  listClarifications,
  listLinkedSuppliers,
  listTargetRevisions,
  listTargets,
  postClarificationMessage,
  transitionTarget,
  type LinkedSupplierOption,
} from '@/services/api'
import { exportBuyerPdf } from '@/services/pdfGenerator'
import type {
  BuyerReportPayload,
  BuyerRollup,
  BuyerTarget,
  BuyerTargetRevision,
  ClarificationThread,
  Report,
  Role,
  TargetMetric,
  TargetStatus,
} from '@/types/platform'
import { useI18n } from '@/lib/i18n'
import { formatDateIN, formatNumberIN, formatTCO2e } from '@/lib/utils'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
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
import { StatusBadge } from '@/components/ui/status-badge'
import { EmptyState } from '@/components/ui/empty-state'
import { ErrorState } from '@/components/ui/error-state'
import { Skeleton } from '@/components/ui/skeleton'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import { toast } from '@/components/ui/sonner'

export interface BuyerWorkspaceProps {
  initialSection?: 'reports' | 'targets' | 'rollup' | 'clarifications'
  role?: Role
  isOwnerPreview?: boolean
  onOpenReport?: (reportId: string) => void
}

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

export const BuyerWorkspace: React.FC<BuyerWorkspaceProps> = ({
  initialSection = 'reports',
  role,
  isOwnerPreview = false,
  onOpenReport,
}) => {
  const { t, lang } = useI18n()
  const [section, setSection] = useState<'reports' | 'targets' | 'rollup' | 'clarifications'>(initialSection)
  const [periodFilter, setPeriodFilter] = useState('')
  const [facilityFilter, setFacilityFilter] = useState('')

  const [reports, setReports] = useState<Report[]>([])
  const [rollup, setRollup] = useState<BuyerRollup | null>(null)
  const [targets, setTargets] = useState<BuyerTarget[]>([])
  const [linkedSuppliers, setLinkedSuppliers] = useState<LinkedSupplierOption[]>([])
  const [targetsLoading, setTargetsLoading] = useState(false)
  const [createTargetOpen, setCreateTargetOpen] = useState(false)
  const [targetRevsOpen, setTargetRevsOpen] = useState<BuyerTarget | null>(null)
  const [targetRevs, setTargetRevs] = useState<BuyerTargetRevision[]>([])
  const [targetSubmitting, setTargetSubmitting] = useState(false)
  const [newTarget, setNewTarget] = useState<{
    supplier_org_id: string
    buyer_relationship_id: string
    facility_id: string
    baseline_period_id: string
    title: string
    target_period_label: string
    target_start_date: string
    target_end_date: string
    scopes: Array<'1' | '2' | '3'>
    metric: TargetMetric
    reduction_pct: string
    deadline_date: string
    measurement_method: string
    production_requirement_note: string
    expected_output_qty: string
    expected_output_unit: string
    expires_at: string
    initial_status: 'draft' | 'proposed'
  }>({
    supplier_org_id: '',
    buyer_relationship_id: '',
    facility_id: '',
    baseline_period_id: '',
    title: '',
    target_period_label: '',
    target_start_date: '',
    target_end_date: '',
    scopes: ['1', '2'],
    metric: 'absolute_tco2e',
    reduction_pct: '',
    deadline_date: '',
    measurement_method: '',
    production_requirement_note: '',
    expected_output_qty: '',
    expected_output_unit: '',
    expires_at: '',
    initial_status: 'proposed',
  })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<ApiError | Error | null>(null)
  const [reloadNonce, setReloadNonce] = useState(0)

  const [selectedReport, setSelectedReport] = useState<Report | null>(null)
  const [threadReportId, setThreadReportId] = useState<string>('')
  const [threads, setThreads] = useState<ClarificationThread[]>([])
  const [threadsLoading, setThreadsLoading] = useState(false)
  const [newSubject, setNewSubject] = useState('')
  const [newBody, setNewBody] = useState('')
  const [replyDrafts, setReplyDrafts] = useState<Record<string, string>>({})
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    setSection(initialSection)
  }, [initialSection])

  useEffect(() => {
    const controller = new AbortController()
    setLoading(true)
    setError(null)
    Promise.all([
      getBuyerFeed(
        {
          period_label: periodFilter.trim() || undefined,
          facility_label: facilityFilter.trim() || undefined,
        },
        { signal: controller.signal }
      ),
      getBuyerRollup(
        { period_label: periodFilter.trim() || undefined },
        { signal: controller.signal }
      ),
    ])
      .then(([feedRes, rollupRes]) => {
        setReports(feedRes)
        setRollup(rollupRes)
        if (!threadReportId && feedRes.length > 0) {
          setThreadReportId(feedRes[0].id)
        }
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setError(err instanceof Error ? err : new Error('Failed to load shared buyer reports'))
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [periodFilter, facilityFilter, reloadNonce])

  useEffect(() => {
    if (!threadReportId) {
      setThreads([])
      return
    }
    const controller = new AbortController()
    setThreadsLoading(true)
    listClarifications(threadReportId, { signal: controller.signal })
      .then((res) => setThreads(res))
      .catch(() => {
        if (!controller.signal.aborted) setThreads([])
      })
      .finally(() => {
        if (!controller.signal.aborted) setThreadsLoading(false)
      })
    return () => controller.abort()
  }, [threadReportId, reloadNonce])

  const activeReports = useMemo(
    () => reports.filter((r) => r.status !== 'superseded' && r.status !== 'withdrawn'),
    [reports]
  )

  useEffect(() => {
    const controller = new AbortController()
    setTargetsLoading(true)
    listTargets(undefined, { signal: controller.signal })
      .then((res) => {
        if (!controller.signal.aborted) setTargets(res)
      })
      .catch(() => {
        if (!controller.signal.aborted) setTargets([])
      })
      .finally(() => {
        if (!controller.signal.aborted) setTargetsLoading(false)
      })
    listLinkedSuppliers({ signal: controller.signal })
      .then((res) => {
        if (!controller.signal.aborted) setLinkedSuppliers(res)
      })
      .catch(() => {
        if (!controller.signal.aborted) setLinkedSuppliers([])
      })
    return () => controller.abort()
  }, [reloadNonce])

  const selectedLinkedSupplier = useMemo(
    () =>
      linkedSuppliers.find(
        (s) => s.buyer_relationship_id === newTarget.buyer_relationship_id
      ) || null,
    [linkedSuppliers, newTarget.buyer_relationship_id]
  )
  const selectedLinkedFacility = useMemo(
    () =>
      selectedLinkedSupplier?.facilities.find((f) => f.id === newTarget.facility_id) ||
      null,
    [selectedLinkedSupplier, newTarget.facility_id]
  )

  const handleCreateTarget = async (e: React.FormEvent) => {
    e.preventDefault()
    const pct = Number(newTarget.reduction_pct)
    if (!Number.isFinite(pct) || pct <= 0 || pct > 100 || newTarget.scopes.length === 0) {
      toast.error(t('errors.validation'))
      return
    }
    setTargetSubmitting(true)
    try {
      const created = await createTarget({
        supplier_org_id: newTarget.supplier_org_id.trim(),
        buyer_relationship_id: newTarget.buyer_relationship_id.trim(),
        facility_id: newTarget.facility_id.trim(),
        baseline_period_id: newTarget.baseline_period_id.trim(),
        title: newTarget.title.trim(),
        target_period_label: newTarget.target_period_label.trim(),
        target_start_date: newTarget.target_start_date || null,
        target_end_date: newTarget.target_end_date || null,
        scopes: newTarget.scopes,
        metric: newTarget.metric,
        reduction_pct: pct,
        deadline_date: newTarget.deadline_date || null,
        measurement_method: newTarget.measurement_method.trim() || null,
        production_requirement_note: newTarget.production_requirement_note.trim() || null,
        expected_output_qty: newTarget.expected_output_qty ? Number(newTarget.expected_output_qty) : null,
        expected_output_unit: newTarget.expected_output_unit.trim() || null,
        expires_at: newTarget.expires_at ? new Date(newTarget.expires_at).toISOString() : null,
        initial_status: newTarget.initial_status,
      })
      setTargets((prev) => [created, ...prev])
      setCreateTargetOpen(false)
      toast.success(t('targets.createButton'))
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('errors.generic'))
    } finally {
      setTargetSubmitting(false)
    }
  }

  const handleTargetTransition = async (target: BuyerTarget, nextStatus: TargetStatus) => {
    setTargetSubmitting(true)
    try {
      const updated = await transitionTarget(target.id, {
        target_status: nextStatus,
        version: target.version,
      })
      setTargets((prev) => prev.map((tRow) => (tRow.id === updated.id ? updated : tRow)))
      toast.success(t(`statuses.${updated.status}`, undefined, updated.status))
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('errors.generic'))
    } finally {
      setTargetSubmitting(false)
    }
  }

  const openTargetRevisions = async (target: BuyerTarget) => {
    setTargetRevsOpen(target)
    setTargetRevs([])
    try {
      const revs = await listTargetRevisions(target.id)
      setTargetRevs(revs)
    } catch {
      setTargetRevs([])
    }
  }

  const handleExportBuyerFile = async (report: Report, fmt: 'pdf' | 'csv' | 'json') => {
    const payload = report.buyer_payload
    if (fmt === 'pdf') {
      if (!payload) {
        toast.error(t('buyer.summaryUnavailable'))
        return
      }
      try {
        await exportBuyerPdf(payload)
        toast.success('Buyer summary PDF downloaded.')
      } catch (err) {
        toast.error(err instanceof Error ? err.message : 'PDF export failed.')
      }
      return
    }
    try {
      const blob = await fetchReportExport(report.id, fmt)
      downloadBlob(blob, `carbonkhata_buyer_r${report.current_revision}_${report.id}.${fmt}`)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Export failed.')
    }
  }

  const handleCreateThread = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!threadReportId || !newSubject.trim() || !newBody.trim()) return
    setSubmitting(true)
    try {
      const created = await createClarification(threadReportId, {
        subject: newSubject.trim(),
        body: newBody.trim(),
      })
      setThreads((prev) => [created, ...prev])
      setNewSubject('')
      setNewBody('')
      toast.success('Clarification question posted.')
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Could not post question.')
    } finally {
      setSubmitting(false)
    }
  }

  const handleReply = async (threadId: string) => {
    const body = (replyDrafts[threadId] || '').trim()
    if (!body) return
    setSubmitting(true)
    try {
      const msg = await postClarificationMessage(threadId, { body })
      setThreads((prev) =>
        prev.map((th) =>
          th.id === threadId ? { ...th, messages: [...th.messages, msg] } : th
        )
      )
      setReplyDrafts((prev) => ({ ...prev, [threadId]: '' }))
      toast.success('Reply sent.')
    } catch (err) {
      toast.error(err instanceof Error ? err.message : lang === 'hi' ? 'उत्तर नहीं भेजा जा सका।' : 'Could not send reply.')
    } finally {
      setSubmitting(false)
    }
  }

  const renderAllowlistedDetail = (payload: BuyerReportPayload) => (
    <div className="space-y-4 text-sm">
      <div className="rounded-lg border border-warning/40 bg-[hsl(var(--warning-surface))] p-3 text-xs text-foreground">
        {payload.disclaimer || t('disclaimers.estimateOnly')}
      </div>

      <div className="grid grid-cols-2 gap-3 text-xs">
        <div className="rounded-lg border border-border bg-muted/40 p-3">
          <span className="text-muted-foreground block">{t('common.facility')}</span>
          <span className="font-semibold text-foreground">{payload.facility_label}</span>
        </div>
        <div className="rounded-lg border border-border bg-muted/40 p-3">
          <span className="text-muted-foreground block">{t('common.period')}</span>
          <span className="font-semibold text-foreground">{payload.period_label}</span>
        </div>
        <div className="rounded-lg border border-border bg-muted/40 p-3">
          <span className="text-muted-foreground block">{t('reports.revisionLabel')}</span>
          <span className="font-semibold tabular-nums">Rev {payload.report_revision}</span>
        </div>
        <div className="rounded-lg border border-border bg-muted/40 p-3">
          <span className="text-muted-foreground block">{t('reports.approvalDateLabel')}</span>
          <span className="font-semibold">
            {payload.approval_date ? formatDateIN(payload.approval_date, lang) : lang === 'hi' ? 'लंबित' : 'Pending'}
          </span>
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        <StatusBadge status={payload.is_partial ? 'partial' : 'complete'} />
        {payload.is_demo ? <StatusBadge status="illustrative" /> : null}
        <Badge variant="outline">{t('reports.exclusionsCountLabel')}: {payload.exclusion_count}</Badge>
      </div>

      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>{lang === 'hi' ? 'मेट्रिक' : 'Metric'}</TableHead>
            <TableHead className="text-right">{t('common.value')}</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableRow>
            <TableCell>{t('overview.scope1')}</TableCell>
            <TableCell className="text-right tabular-nums">{formatTCO2e(payload.scope1_tco2e, 2)}</TableCell>
          </TableRow>
          <TableRow>
            <TableCell>{t('overview.scope2')}</TableCell>
            <TableCell className="text-right tabular-nums">{formatTCO2e(payload.scope2_tco2e, 2)}</TableCell>
          </TableRow>
          <TableRow>
            <TableCell>{t('overview.scope3')}</TableCell>
            <TableCell className="text-right tabular-nums">{formatTCO2e(payload.scope3_tco2e, 2)}</TableCell>
          </TableRow>
          <TableRow className="font-semibold">
            <TableCell>{t('overview.totalEmissions')}</TableCell>
            <TableCell className="text-right tabular-nums">{formatTCO2e(payload.total_tco2e, 2)}</TableCell>
          </TableRow>
          <TableRow>
            <TableCell>{t('overview.intensity')}</TableCell>
            <TableCell className="text-right tabular-nums">
              {payload.intensity_per_unit !== null && payload.production_unit
                ? `${formatNumberIN(payload.intensity_per_unit, 4)} tCO₂e / ${payload.production_unit}`
                : '—'}
            </TableCell>
          </TableRow>
        </TableBody>
      </Table>

      <div className="space-y-2 text-xs text-muted-foreground border-t border-border pt-3">
        <p>
          <strong className="text-foreground">{t('reports.methodologyLabel')}:</strong> {payload.methodology}
        </p>
        <p>
          <strong className="text-foreground">{t('ledger.factorVersion')}:</strong>{' '}
          {payload.factor_versions?.join(', ') || '—'}
        </p>
        <p>
          <strong className="text-foreground">{t('reports.inclusionsSummaryLabel')}:</strong>{' '}
          {typeof payload.inclusions_summary === 'object' && payload.inclusions_summary !== null
            ? JSON.stringify(payload.inclusions_summary)
            : String(payload.inclusions_summary ?? '—')}
        </p>
        <p>
          <strong className="text-foreground">{t('reports.exclusionsSummaryLabel')}:</strong>{' '}
          {typeof payload.exclusions_summary === 'object' && payload.exclusions_summary !== null
            ? JSON.stringify(payload.exclusions_summary)
            : String(payload.exclusions_summary ?? '—')}
        </p>
        {payload.boundary_note ? (
          <p>
            <strong className="text-foreground">{lang === 'hi' ? 'सीमा टिप्पणी:' : 'Boundary note:'}</strong> {payload.boundary_note}
          </p>
        ) : null}
      </div>
    </div>
  )

  return (
    <div className="space-y-5">
      <Card>
        <CardHeader className="pb-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <CardTitle className="flex items-center gap-2 text-lg">
                  <ShieldCheck className="h-4 w-4 text-primary" aria-hidden="true" />
                  {t('buyer.title')}
                </CardTitle>
                {isOwnerPreview ? <Badge variant="info">{lang === 'hi' ? 'स्वामी पूर्वावलोकन' : 'Owner preview'}</Badge> : null}
              </div>
              <CardDescription>{t('buyer.subtitle')}</CardDescription>
            </div>
            <Badge variant="outline" className="tabular-nums">
              {activeReports.length} {lang === 'hi' ? 'सक्रिय साझा रिपोर्ट' : 'active shared reports'}
            </Badge>
          </div>
        </CardHeader>
        <CardContent className="pt-0">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 max-w-xl">
            <div className="space-y-1">
              <Label htmlFor="buyer-period-filter" className="text-xs">
                {t('common.period')}
              </Label>
              <Input
                id="buyer-period-filter"
                value={periodFilter}
                onChange={(e) => setPeriodFilter(e.target.value)}
                placeholder="e.g. November 2026"
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="buyer-facility-filter" className="text-xs">
                {t('common.facility')}
              </Label>
              <Input
                id="buyer-facility-filter"
                value={facilityFilter}
                onChange={(e) => setFacilityFilter(e.target.value)}
                placeholder={lang === 'hi' ? 'इकाई नाम से छाँटें' : 'Filter by facility label'}
              />
            </div>
          </div>
        </CardContent>
      </Card>

      {error ? (
        <ErrorState
          kind={error instanceof ApiError && error.isForbidden ? 'permission' : error instanceof ApiError && (error.isUnavailable || error.isNetwork) ? 'unavailable' : 'generic'}
          message={error.message}
          onRetry={() => setReloadNonce((n) => n + 1)}
        />
      ) : null}

      <Tabs value={section} onValueChange={(v) => setSection(v as typeof section)}>
        <TabsList className="flex-wrap h-auto">
          <TabsTrigger value="reports" className="gap-1.5">
            <FileText className="h-3.5 w-3.5" aria-hidden="true" />
            {t('buyer.sharedReports')}
          </TabsTrigger>
          <TabsTrigger value="targets" className="gap-1.5">
            <Target className="h-3.5 w-3.5" aria-hidden="true" />
            {t('targets.title')}
          </TabsTrigger>
          <TabsTrigger value="rollup" className="gap-1.5">
            <Building2 className="h-3.5 w-3.5" aria-hidden="true" />
            {t('buyer.rollupTitle')}
          </TabsTrigger>
          <TabsTrigger value="clarifications" className="gap-1.5">
            <MessageSquare className="h-3.5 w-3.5" aria-hidden="true" />
            {t('buyer.clarificationsTitle')}
          </TabsTrigger>
        </TabsList>

        <TabsContent value="reports" className="mt-4">
          {loading ? (
            <Skeleton className="h-60 w-full" />
          ) : reports.length === 0 ? (
            <EmptyState
              icon={<FileText className="h-5 w-5" aria-hidden="true" />}
              title={lang === 'hi' ? 'कोई सहमत आपूर्तिकर्ता रिपोर्ट उपलब्ध नहीं' : 'No consented supplier reports available'}
              description={lang === 'hi' ? 'मंज़ूर रिपोर्ट केवल तभी दिखती हैं जब आपूर्तिकर्ता स्वामी स्पष्ट रूप से आपके खाते को पहुँच देता है।' : 'Approved reports appear here only after a supplier owner explicitly grants your account access.'}
            />
          ) : (
            <Card>
              <CardContent className="pt-5">
                <p className="mb-3 text-xs text-muted-foreground">
                  {t('buyer.rollupWarning')}
                </p>
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>{t('common.facility')}</TableHead>
                      <TableHead>{t('common.period')}</TableHead>
                      <TableHead>{lang === 'hi' ? 'कवरेज' : 'Coverage'}</TableHead>
                      <TableHead>{lang === 'hi' ? 'संशोधन' : 'Rev'}</TableHead>
                      <TableHead>{t('common.status')}</TableHead>
                      <TableHead className="text-right">{lang === 'hi' ? 'कुल (tCO₂e)' : 'Total (tCO₂e)'}</TableHead>
                      <TableHead className="hidden lg:table-cell text-right">{t('overview.intensity')}</TableHead>
                      <TableHead className="text-right">{t('common.actions')}</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {reports.map((report) => {
                      const p = report.buyer_payload
                      return (
                        <TableRow key={report.id}>
                          <TableCell>
                            <div className="font-medium text-foreground">
                              {p?.facility_label || report.title}
                            </div>
                            {p?.is_demo ? <StatusBadge status="illustrative" className="mt-1" /> : null}
                          </TableCell>
                          <TableCell>{p?.period_label || '—'}</TableCell>
                          <TableCell>
                            {p ? (
                              <StatusBadge status={p.is_partial ? 'partial' : 'complete'} />
                            ) : (
                              '—'
                            )}
                          </TableCell>
                          <TableCell className="tabular-nums">
                            R{p?.report_revision ?? report.current_revision}
                          </TableCell>
                          <TableCell>
                            <StatusBadge status={report.status} />
                          </TableCell>
                          <TableCell className="text-right font-semibold tabular-nums">
                            {p ? formatNumberIN(p.total_tco2e, 2) : '—'}
                          </TableCell>
                          <TableCell className="hidden lg:table-cell text-right tabular-nums text-muted-foreground">
                            {p && p.intensity_per_unit !== null && p.production_unit
                              ? `${formatNumberIN(p.intensity_per_unit, 4)} / ${p.production_unit}`
                              : '—'}
                          </TableCell>
                          <TableCell className="text-right">
                            <div className="inline-flex items-center gap-1">
                              <Button
                                size="sm"
                                variant="outline"
                                onClick={() => setSelectedReport(report)}
                              >
                                {t('common.viewDetails')}
                              </Button>
                              {onOpenReport ? (
                                <Button
                                  size="sm"
                                  variant="ghost"
                                  onClick={() => onOpenReport(report.id)}
                                >
                                  {lang === 'hi' ? 'खोलें' : 'Open'}
                                </Button>
                              ) : null}
                            </div>
                          </TableCell>
                        </TableRow>
                      )
                    })}
                  </TableBody>
                </Table>
              </CardContent>
            </Card>
          )}
        </TabsContent>

        <TabsContent value="targets" className="mt-4 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 rounded-lg border border-border bg-muted/30 p-3 text-xs">
            <span className="text-muted-foreground">{t('targets.noPrivateFinancials')}</span>
            {role === 'buyer_reviewer' ? (
              <Button size="sm" onClick={() => setCreateTargetOpen(true)}>
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                {t('targets.createButton')}
              </Button>
            ) : null}
          </div>

          {targetsLoading ? (
            <Skeleton className="h-48 w-full" />
          ) : targets.length === 0 ? (
            <EmptyState
              icon={<Target className="h-5 w-5" aria-hidden="true" />}
              title={t('targets.emptyTitle')}
              description={t('targets.buyerIdHint')}
            />
          ) : (
            <div className="space-y-3">
              {targets.map((tg) => {
                const cp = tg.shared_counter_projection
                return (
                  <Card key={tg.id}>
                    <CardHeader className="pb-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="space-y-0.5 min-w-0">
                          <CardTitle className="text-sm font-semibold">{tg.title}</CardTitle>
                          <CardDescription className="text-xs">
                            {tg.supplier_org_name || tg.supplier_org_id} · {tg.facility_name || tg.facility_id} · {tg.target_period_label}
                          </CardDescription>
                        </div>
                        <div className="flex flex-wrap items-center gap-1.5">
                          <StatusBadge status={tg.status} />
                          <Badge variant="outline" className="tabular-nums">Rev {tg.current_revision}</Badge>
                        </div>
                      </div>
                    </CardHeader>
                    <CardContent className="space-y-3 text-xs">
                      <dl className="grid grid-cols-2 sm:grid-cols-4 gap-3 rounded-md border border-border bg-muted/25 p-3">
                        <div>
                          <dt className="text-muted-foreground">{t('targets.reductionPct')}</dt>
                          <dd className="font-semibold tabular-nums text-foreground">{tg.reduction_pct}%</dd>
                        </div>
                        <div>
                          <dt className="text-muted-foreground">{t('targets.metric')}</dt>
                          <dd className="font-medium text-foreground">
                            {tg.metric === 'intensity_kg_per_unit'
                              ? t('targets.metricIntensity')
                              : t('targets.metricAbsolute')}
                          </dd>
                        </div>
                        <div>
                          <dt className="text-muted-foreground">{t('targets.scopes')}</dt>
                          <dd className="font-medium text-foreground">
                            {tg.scopes.map((s) => `S${s}`).join(', ')}
                          </dd>
                        </div>
                        <div>
                          <dt className="text-muted-foreground">{t('targets.deadlineDate')}</dt>
                          <dd className="font-medium text-foreground">
                            {tg.deadline_date ? formatDateIN(tg.deadline_date, lang) : '—'}
                          </dd>
                        </div>
                      </dl>

                      {cp ? (
                        <div className="rounded-lg border border-primary/30 bg-accent/25 p-3 space-y-2">
                          <div className="font-semibold text-foreground">
                            {t('targets.sharedCounterTitle')}
                          </div>
                          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 tabular-nums">
                            {cp.proposed_reduction_pct !== undefined && cp.proposed_reduction_pct !== null ? (
                              <div>
                                <span className="text-muted-foreground block">{t('targets.proposedReductionPct')}</span>
                                <span className="font-semibold text-foreground">{cp.proposed_reduction_pct}%</span>
                              </div>
                            ) : null}
                            {cp.proposed_deadline_date ? (
                              <div>
                                <span className="text-muted-foreground block">{t('targets.proposedDeadline')}</span>
                                <span className="font-semibold text-foreground">{formatDateIN(cp.proposed_deadline_date, lang)}</span>
                              </div>
                            ) : null}
                            {cp.remaining_gap_tco2e !== undefined && cp.remaining_gap_tco2e !== null ? (
                              <div>
                                <span className="text-muted-foreground block">{t('targets.remainingGap')}</span>
                                <span className="font-semibold text-foreground">{formatTCO2e(cp.remaining_gap_tco2e, 2)}</span>
                              </div>
                            ) : null}
                            {cp.earliest_completion_date ? (
                              <div>
                                <span className="text-muted-foreground block">{t('targets.earliestCompletion')}</span>
                                <span className="font-semibold text-foreground">{formatDateIN(cp.earliest_completion_date, lang)}</span>
                              </div>
                            ) : null}
                          </div>
                          {cp.supplier_message ? (
                            <p className="text-foreground border-l-2 border-primary/40 pl-2 italic">
                              {cp.supplier_message}
                            </p>
                          ) : null}
                          <p className="text-[11px] text-muted-foreground">
                            {lang === 'hi' ? cp.caveat_hi || cp.caveat_en : cp.caveat_en}
                          </p>
                        </div>
                      ) : null}

                      <div className="flex flex-wrap items-center gap-2">
                        {role === 'buyer_reviewer' && tg.status === 'draft' ? (
                          <Button
                            size="sm"
                            disabled={targetSubmitting}
                            onClick={() => handleTargetTransition(tg, 'proposed')}
                          >
                            {t('targets.transitionPropose')}
                          </Button>
                        ) : null}
                        {role === 'buyer_reviewer' && tg.status === 'counter_proposed' ? (
                          <>
                            <Button
                              size="sm"
                              disabled={targetSubmitting}
                              onClick={() => handleTargetTransition(tg, 'accepted')}
                            >
                              {t('targets.transitionAccept')}
                            </Button>
                            <Button
                              size="sm"
                              variant="outline"
                              disabled={targetSubmitting}
                              onClick={() => handleTargetTransition(tg, 'rejected')}
                            >
                              {t('targets.transitionReject')}
                            </Button>
                          </>
                        ) : null}
                        {role === 'buyer_reviewer' &&
                        (tg.status === 'draft' ||
                          tg.status === 'proposed' ||
                          tg.status === 'counter_proposed') ? (
                          <Button
                            size="sm"
                            variant="ghost"
                            disabled={targetSubmitting}
                            onClick={() => handleTargetTransition(tg, 'withdrawn')}
                          >
                            {t('targets.transitionWithdraw')}
                          </Button>
                        ) : null}
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => openTargetRevisions(tg)}
                        >
                          <History className="h-3.5 w-3.5" aria-hidden="true" />
                          {t('targets.revisions')}
                        </Button>
                      </div>
                    </CardContent>
                  </Card>
                )
              })}
            </div>
          )}
        </TabsContent>

        <TabsContent value="rollup" className="mt-4 space-y-4">
          {loading ? (
            <Skeleton className="h-60 w-full" />
          ) : !rollup || rollup.facilities.length === 0 ? (
            <EmptyState
              icon={<Building2 className="h-5 w-5" aria-hidden="true" />}
              title={t('buyer.rollupTitle')}
              description={lang === 'hi' ? 'कोई मंज़ूर साझा इकाई सक्रिय फ़िल्टर से मेल नहीं खाती।' : 'No approved shared facilities match the active filters.'}
            />
          ) : (
            <>
              <div className="rounded-lg border border-warning/40 bg-[hsl(var(--warning-surface))] p-3.5 text-xs text-foreground flex items-start gap-2">
                <AlertTriangle className="h-4 w-4 shrink-0 text-warning mt-0.5" aria-hidden="true" />
                <span>{rollup.disclaimer || t('buyer.rollupWarning')}</span>
              </div>

              {rollup.unit_warning ? (
                <div className="rounded-lg border border-destructive/40 bg-card p-3 text-xs text-destructive">
                  {rollup.unit_warning}
                </div>
              ) : null}

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <Card>
                  <CardContent className="pt-5">
                    <span className="text-xs text-muted-foreground">{lang === 'hi' ? 'शामिल मंज़ूर स्थल' : 'Approved sites included'}</span>
                    <p className="mt-1 text-2xl font-bold tabular-nums">{rollup.reports_included}</p>
                  </CardContent>
                </Card>
                <Card>
                  <CardContent className="pt-5">
                    <span className="text-xs text-muted-foreground">
                      {lang === 'hi' ? 'संयुक्त इकाई सीमा (tCO₂e)' : 'Combined facility boundary (tCO₂e)'}
                    </span>
                    <p className="mt-1 text-2xl font-bold tabular-nums">
                      {rollup.total_tco2e !== null ? formatTCO2e(rollup.total_tco2e, 2) : lang === 'hi' ? 'नहीं जोड़ा गया' : 'Not summed'}
                    </p>
                  </CardContent>
                </Card>
                <Card>
                  <CardContent className="pt-5">
                    <span className="text-xs text-muted-foreground">{t('buyer.missingSites')}</span>
                    <p className="mt-1 text-2xl font-bold tabular-nums">{rollup.missing_sites.length}</p>
                  </CardContent>
                </Card>
              </div>

              {rollup.missing_sites.length > 0 || rollup.overlapping_boundaries.length > 0 ? (
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  {rollup.missing_sites.length > 0 ? (
                    <Card>
                      <CardHeader className="pb-2">
                        <CardTitle className="text-sm">{t('buyer.missingSites')}</CardTitle>
                      </CardHeader>
                      <CardContent className="text-xs text-muted-foreground space-y-1">
                        {rollup.missing_sites.map((site) => (
                          <div key={site}>• {site}</div>
                        ))}
                      </CardContent>
                    </Card>
                  ) : null}
                  {rollup.overlapping_boundaries.length > 0 ? (
                    <Card>
                      <CardHeader className="pb-2">
                        <CardTitle className="text-sm">{t('buyer.overlappingBoundaries')}</CardTitle>
                      </CardHeader>
                      <CardContent className="text-xs text-muted-foreground space-y-1">
                        {rollup.overlapping_boundaries.map((b) => (
                          <div key={b}>• {b}</div>
                        ))}
                      </CardContent>
                    </Card>
                  ) : null}
                </div>
              ) : null}

              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="text-base">{lang === 'hi' ? 'इकाई तुलना (tCO₂e)' : 'Facility comparison (tCO₂e)'}</CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="h-60 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart
                        data={rollup.facilities}
                        margin={{ top: 8, right: 16, left: 4, bottom: 20 }}
                      >
                        <CartesianGrid stroke="hsl(var(--border))" strokeDasharray="3 3" vertical={false} />
                        <XAxis
                          dataKey="facility_label"
                          tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }}
                          tickLine={false}
                        />
                        <YAxis
                          tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }}
                          tickLine={false}
                          axisLine={false}
                        />
                        <Tooltip formatter={(val: unknown) => [formatTCO2e(Number(val), 2), 'tCO₂e']} />
                        <Bar dataKey="total_tco2e" fill="hsl(var(--chart-1))" radius={[4, 4, 0, 0]} maxBarSize={44} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>

                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>{t('common.facility')}</TableHead>
                        <TableHead>{t('common.period')}</TableHead>
                        <TableHead>{lang === 'hi' ? 'संशोधन' : 'Rev'}</TableHead>
                        <TableHead>{lang === 'hi' ? 'कवरेज' : 'Coverage'}</TableHead>
                        <TableHead className="text-right">tCO₂e</TableHead>
                        <TableHead>{lang === 'hi' ? 'सीमा' : 'Boundary'}</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {rollup.facilities.map((f, idx) => (
                        <TableRow key={`${f.facility_label}-${f.period_label}-${idx}`}>
                          <TableCell className="font-medium">
                            {f.facility_label}
                            {f.is_demo ? <StatusBadge status="illustrative" className="ml-2" /> : null}
                          </TableCell>
                          <TableCell>{f.period_label}</TableCell>
                          <TableCell className="tabular-nums">R{f.report_revision}</TableCell>
                          <TableCell>
                            <StatusBadge status={f.is_partial ? 'partial' : 'complete'} />
                          </TableCell>
                          <TableCell className="text-right font-semibold tabular-nums">
                            {formatNumberIN(f.total_tco2e, 2)}
                          </TableCell>
                          <TableCell className="text-xs text-muted-foreground">
                            {f.boundary_note || '—'}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </CardContent>
              </Card>
            </>
          )}
        </TabsContent>

        <TabsContent value="clarifications" className="mt-4 space-y-4">
          {reports.length === 0 ? (
            <EmptyState
              icon={<MessageSquare className="h-5 w-5" aria-hidden="true" />}
              title={t('buyer.clarificationsTitle')}
              description={lang === 'hi' ? 'मंज़ूर रिपोर्ट साझा होते ही स्पष्टीकरण संवाद खुलते हैं।' : 'Clarification threads open once an approved report is shared.'}
            />
          ) : (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
              <Card className="lg:col-span-1">
                <CardHeader className="pb-2">
                  <CardTitle className="text-sm">{lang === 'hi' ? 'साझा रिपोर्ट चुनें' : 'Select shared report'}</CardTitle>
                </CardHeader>
                <CardContent className="space-y-2">
                  {reports.map((r) => (
                    <button
                      key={r.id}
                      type="button"
                      onClick={() => setThreadReportId(r.id)}
                      className={`w-full rounded-lg border p-3 text-left text-xs transition-colors ${
                        threadReportId === r.id
                          ? 'border-primary bg-accent/40'
                          : 'border-border bg-card hover:bg-muted/40'
                      }`}
                    >
                      <div className="font-semibold text-foreground">
                        {r.buyer_payload?.facility_label || r.title}
                      </div>
                      <div className="mt-0.5 text-muted-foreground">
                        {r.buyer_payload?.period_label || '—'} · R{r.buyer_payload?.report_revision ?? r.current_revision}
                      </div>
                    </button>
                  ))}
                </CardContent>
              </Card>

              <div className="lg:col-span-2 space-y-4">
                {(role === 'buyer_reviewer' || !isOwnerPreview) && threadReportId ? (
                  <Card>
                    <CardHeader className="pb-2">
                      <CardTitle className="text-sm">{t('buyer.askQuestion')}</CardTitle>
                    </CardHeader>
                    <CardContent>
                      <form onSubmit={handleCreateThread} className="space-y-3">
                        <div className="space-y-1">
                          <Label htmlFor="clarification-subject" className="text-xs">
                            {lang === 'hi' ? 'विषय' : 'Subject'}
                          </Label>
                          <Input
                            id="clarification-subject"
                            value={newSubject}
                            onChange={(e) => setNewSubject(e.target.value)}
                            placeholder={lang === 'hi' ? 'उदा. स्कोप 2 के लिए रिपोर्टिंग सीमा की पुष्टि करें' : 'e.g. Confirm reporting boundary for Scope 2'}
                            required
                          />
                        </div>
                        <div className="space-y-1">
                          <Label htmlFor="clarification-body" className="text-xs">
                            {lang === 'hi' ? 'प्रश्न' : 'Question'}
                          </Label>
                          <Textarea
                            id="clarification-body"
                            value={newBody}
                            onChange={(e) => setNewBody(e.target.value)}
                            placeholder={t('buyer.replyPlaceholder')}
                            rows={3}
                            required
                          />
                        </div>
                        <Button type="submit" size="sm" disabled={submitting || !newSubject.trim() || !newBody.trim()}>
                          <Send className="h-3.5 w-3.5" aria-hidden="true" />
                          {t('buyer.askQuestion')}
                        </Button>
                      </form>
                    </CardContent>
                  </Card>
                ) : null}

                {threadsLoading ? (
                  <Skeleton className="h-40 w-full" />
                ) : threads.length === 0 ? (
                  <EmptyState
                    icon={<MessageSquare className="h-5 w-5" aria-hidden="true" />}
                    title={lang === 'hi' ? 'अभी कोई स्पष्टीकरण संवाद नहीं' : 'No clarification threads yet'}
                    description={lang === 'hi' ? 'सीमा, विधि और गुणक संस्करणों पर प्रश्न और उत्तर यहाँ दिखते हैं।' : 'Questions and replies on boundary, methodology, and factor versions appear here.'}
                  />
                ) : (
                  threads.map((th) => (
                    <Card key={th.id}>
                      <CardHeader className="pb-2">
                        <div className="flex items-center justify-between gap-2">
                          <CardTitle className="text-sm">{th.subject}</CardTitle>
                          <StatusBadge status={th.status} />
                        </div>
                      </CardHeader>
                      <CardContent className="space-y-3">
                        <div className="space-y-2">
                          {th.messages.map((m) => (
                            <div
                              key={m.id}
                              className="rounded-lg border border-border bg-muted/30 p-3 text-xs space-y-1"
                            >
                              <div className="flex items-center justify-between gap-2 text-muted-foreground">
                                <span className="font-semibold text-foreground">
                                  {m.sender_name || m.sender_role}
                                </span>
                                <span>{formatDateIN(m.created_at, lang, true)}</span>
                              </div>
                              <p className="text-foreground whitespace-pre-wrap">{m.body}</p>
                            </div>
                          ))}
                        </div>
                        <div className="flex items-center gap-2 pt-1">
                          <Input
                            value={replyDrafts[th.id] || ''}
                            onChange={(e) =>
                              setReplyDrafts((prev) => ({ ...prev, [th.id]: e.target.value }))
                            }
                            placeholder={t('buyer.replyPlaceholder')}
                          />
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={submitting || !(replyDrafts[th.id] || '').trim()}
                            onClick={() => handleReply(th.id)}
                          >
                            <Send className="h-3.5 w-3.5" aria-hidden="true" />
                            {lang === 'hi' ? 'उत्तर दें' : 'Reply'}
                          </Button>
                        </div>
                      </CardContent>
                    </Card>
                  ))
                )}
              </div>
            </div>
          )}
        </TabsContent>
      </Tabs>

      {/* Create Buyer Target Dialog */}
      <Dialog open={createTargetOpen} onOpenChange={setCreateTargetOpen}>
        <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>{t('targets.createTitle')}</DialogTitle>
            <DialogDescription>{t('targets.buyerIdHint')}</DialogDescription>
          </DialogHeader>
          <form onSubmit={handleCreateTarget} className="space-y-3 text-xs">
            {linkedSuppliers.length > 0 ? (
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 rounded-lg border border-border bg-muted/30 p-3">
                <div className="space-y-1">
                  <Label htmlFor="bt-pick-supplier" className="text-xs">{lang === 'hi' ? 'आपूर्तिकर्ता' : 'Supplier'}</Label>
                  <Select
                    value={newTarget.buyer_relationship_id}
                    onValueChange={(relId) => {
                      const sup = linkedSuppliers.find((s) => s.buyer_relationship_id === relId)
                      const fac = sup?.facilities[0]
                      const per = fac?.periods[0]
                      setNewTarget((p) => ({
                        ...p,
                        buyer_relationship_id: relId,
                        supplier_org_id: sup?.supplier_org_id || '',
                        facility_id: fac?.id || '',
                        baseline_period_id: per?.id || '',
                      }))
                    }}
                  >
                    <SelectTrigger id="bt-pick-supplier"><SelectValue placeholder={lang === 'hi' ? 'आपूर्तिकर्ता चुनें' : 'Select supplier'} /></SelectTrigger>
                    <SelectContent>
                      {linkedSuppliers.map((sup) => (
                        <SelectItem key={sup.buyer_relationship_id} value={sup.buyer_relationship_id}>
                          {sup.supplier_org_name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-1">
                  <Label htmlFor="bt-pick-facility" className="text-xs">{t('common.facility')}</Label>
                  <Select
                    value={newTarget.facility_id}
                    disabled={!selectedLinkedSupplier}
                    onValueChange={(facId) => {
                      const fac = selectedLinkedSupplier?.facilities.find((f) => f.id === facId)
                      setNewTarget((p) => ({
                        ...p,
                        facility_id: facId,
                        baseline_period_id: fac?.periods[0]?.id || '',
                      }))
                    }}
                  >
                    <SelectTrigger id="bt-pick-facility"><SelectValue placeholder="Select facility" /></SelectTrigger>
                    <SelectContent>
                      {(selectedLinkedSupplier?.facilities || []).map((fac) => (
                        <SelectItem key={fac.id} value={fac.id}>{fac.name}</SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-1">
                  <Label htmlFor="bt-pick-period" className="text-xs">{t('common.period')}</Label>
                  <Select
                    value={newTarget.baseline_period_id}
                    disabled={!selectedLinkedFacility}
                    onValueChange={(perId) => setNewTarget((p) => ({ ...p, baseline_period_id: perId }))}
                  >
                    <SelectTrigger id="bt-pick-period"><SelectValue placeholder="Select baseline" /></SelectTrigger>
                    <SelectContent>
                      {(selectedLinkedFacility?.periods || []).map((per) => (
                        <SelectItem key={per.id} value={per.id}>{per.label}</SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
              </div>
            ) : null}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1">
                <Label htmlFor="bt-sup-org" className="text-xs">{t('targets.supplierOrgId')} *</Label>
                <Input
                  id="bt-sup-org"
                  required
                  value={newTarget.supplier_org_id}
                  onChange={(e) => setNewTarget((p) => ({ ...p, supplier_org_id: e.target.value }))}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="bt-rel-id" className="text-xs">{t('targets.buyerRelId')} *</Label>
                <Input
                  id="bt-rel-id"
                  required
                  value={newTarget.buyer_relationship_id}
                  onChange={(e) => setNewTarget((p) => ({ ...p, buyer_relationship_id: e.target.value }))}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="bt-fac-id" className="text-xs">{t('targets.facilityId')} *</Label>
                <Input
                  id="bt-fac-id"
                  required
                  value={newTarget.facility_id}
                  onChange={(e) => setNewTarget((p) => ({ ...p, facility_id: e.target.value }))}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="bt-base-per" className="text-xs">{t('targets.baselinePeriodId')} *</Label>
                <Input
                  id="bt-base-per"
                  required
                  value={newTarget.baseline_period_id}
                  onChange={(e) => setNewTarget((p) => ({ ...p, baseline_period_id: e.target.value }))}
                />
              </div>
              <div className="space-y-1 sm:col-span-2">
                <Label htmlFor="bt-title" className="text-xs">{t('targets.targetTitle')} *</Label>
                <Input
                  id="bt-title"
                  required
                  value={newTarget.title}
                  onChange={(e) => setNewTarget((p) => ({ ...p, title: e.target.value }))}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="bt-period-lbl" className="text-xs">{t('targets.targetPeriodLabel')} *</Label>
                <Input
                  id="bt-period-lbl"
                  required
                  value={newTarget.target_period_label}
                  onChange={(e) => setNewTarget((p) => ({ ...p, target_period_label: e.target.value }))}
                  placeholder="FY 2026-27"
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="bt-metric" className="text-xs">{t('targets.metric')}</Label>
                <Select
                  value={newTarget.metric}
                  onValueChange={(v) => setNewTarget((p) => ({ ...p, metric: v as TargetMetric }))}
                >
                  <SelectTrigger id="bt-metric"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="absolute_tco2e">{t('targets.metricAbsolute')}</SelectItem>
                    <SelectItem value="intensity_kg_per_unit">{t('targets.metricIntensity')}</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1">
                <Label htmlFor="bt-pct" className="text-xs">{t('targets.reductionPct')} *</Label>
                <Input
                  id="bt-pct"
                  type="number"
                  min={0.01}
                  max={100}
                  step="any"
                  required
                  value={newTarget.reduction_pct}
                  onChange={(e) => setNewTarget((p) => ({ ...p, reduction_pct: e.target.value }))}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="bt-deadline" className="text-xs">{t('targets.deadlineDate')}</Label>
                <Input
                  id="bt-deadline"
                  type="date"
                  value={newTarget.deadline_date}
                  onChange={(e) => setNewTarget((p) => ({ ...p, deadline_date: e.target.value }))}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="bt-out-qty" className="text-xs">{t('targets.expectedOutputQty')}</Label>
                <Input
                  id="bt-out-qty"
                  type="number"
                  min={0.0001}
                  step="any"
                  value={newTarget.expected_output_qty}
                  onChange={(e) => setNewTarget((p) => ({ ...p, expected_output_qty: e.target.value }))}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="bt-out-unit" className="text-xs">{t('targets.expectedOutputUnit')}</Label>
                <Input
                  id="bt-out-unit"
                  value={newTarget.expected_output_unit}
                  onChange={(e) => setNewTarget((p) => ({ ...p, expected_output_unit: e.target.value }))}
                  placeholder="tonnes"
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="bt-expires" className="text-xs">{t('targets.expiresAt')}</Label>
                <Input
                  id="bt-expires"
                  type="datetime-local"
                  value={newTarget.expires_at}
                  onChange={(e) => setNewTarget((p) => ({ ...p, expires_at: e.target.value }))}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="bt-status" className="text-xs">{t('targets.initialStatus')}</Label>
                <Select
                  value={newTarget.initial_status}
                  onValueChange={(v) => setNewTarget((p) => ({ ...p, initial_status: v as 'draft' | 'proposed' }))}
                >
                  <SelectTrigger id="bt-status"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="proposed">{t('statuses.proposed')}</SelectItem>
                    <SelectItem value="draft">{t('statuses.draft')}</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>
            <div className="space-y-1">
              <Label className="text-xs">{t('targets.scopes')} *</Label>
              <div className="flex flex-wrap gap-3">
                {(['1', '2', '3'] as const).map((sc) => (
                  <label key={sc} className="flex items-center gap-1.5 cursor-pointer">
                    <Checkbox
                      checked={newTarget.scopes.includes(sc)}
                      onCheckedChange={(checked) =>
                        setNewTarget((p) => ({
                          ...p,
                          scopes:
                            checked === true
                              ? Array.from(new Set([...p.scopes, sc]))
                              : p.scopes.filter((item) => item !== sc),
                        }))
                      }
                    />
                    <span>Scope {sc}</span>
                  </label>
                ))}
              </div>
            </div>
            <div className="space-y-1">
              <Label htmlFor="bt-method" className="text-xs">{t('targets.measurementMethod')}</Label>
              <Input
                id="bt-method"
                value={newTarget.measurement_method}
                onChange={(e) => setNewTarget((p) => ({ ...p, measurement_method: e.target.value }))}
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="bt-prod-note" className="text-xs">{t('targets.productionNote')}</Label>
              <Textarea
                id="bt-prod-note"
                rows={2}
                value={newTarget.production_requirement_note}
                onChange={(e) => setNewTarget((p) => ({ ...p, production_requirement_note: e.target.value }))}
              />
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setCreateTargetOpen(false)}>
                {t('common.cancel')}
              </Button>
              <Button type="submit" disabled={targetSubmitting}>
                {targetSubmitting ? t('common.saving') : t('targets.createButton')}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Target Revisions Sheet */}
      <Sheet open={Boolean(targetRevsOpen)} onOpenChange={(o) => !o && setTargetRevsOpen(null)}>
        <SheetContent side="right" className="w-full sm:max-w-lg overflow-y-auto">
          <SheetHeader>
            <SheetTitle>{targetRevsOpen?.title || t('targets.revisions')}</SheetTitle>
            <SheetDescription>{t('targets.revisions')}</SheetDescription>
          </SheetHeader>
          <div className="mt-4 space-y-2.5 text-xs">
            {targetRevs.length === 0 ? (
              <p className="text-muted-foreground">{t('common.noData')}</p>
            ) : (
              targetRevs.map((rv) => (
                <div key={rv.id} className="rounded-lg border border-border bg-muted/25 p-3 space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold tabular-nums">Rev {rv.revision}</span>
                    <StatusBadge status={rv.status_at_revision} />
                  </div>
                  <div className="text-muted-foreground">
                    {rv.actor_role} · {rv.created_at ? formatDateIN(rv.created_at, lang, true) : '—'}
                  </div>
                  {rv.change_reason ? <p className="text-foreground">{rv.change_reason}</p> : null}
                </div>
              ))
            )}
          </div>
        </SheetContent>
      </Sheet>

      {/* Allowlisted Report Detail Sheet */}
      <Sheet open={Boolean(selectedReport)} onOpenChange={(open) => !open && setSelectedReport(null)}>
        <SheetContent side="right" className="w-full sm:max-w-lg overflow-y-auto">
          {selectedReport ? (
            <div className="space-y-5">
              <SheetHeader>
                <SheetTitle>
                  {selectedReport.buyer_payload?.facility_label || selectedReport.title}
                </SheetTitle>
                <SheetDescription>{t('reports.buyerReportTitle')}</SheetDescription>
              </SheetHeader>

              {selectedReport.buyer_payload ? (
                <>
                  {renderAllowlistedDetail(selectedReport.buyer_payload)}
                  <div className="flex flex-wrap gap-2 pt-2 border-t border-border">
                    <Button
                      size="sm"
                      onClick={() => handleExportBuyerFile(selectedReport, 'pdf')}
                    >
                      <Download className="h-3.5 w-3.5" aria-hidden="true" />
                      {t('reports.exportPdf')}
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => handleExportBuyerFile(selectedReport, 'csv')}
                    >
                      {t('reports.exportCsv')}
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => handleExportBuyerFile(selectedReport, 'json')}
                    >
                      {t('reports.exportJson')}
                    </Button>
                  </div>
                </>
              ) : (
                <p className="text-sm text-muted-foreground">
                  {t('buyer.summaryUnavailable')}
                </p>
              )}
            </div>
          ) : null}
        </SheetContent>
      </Sheet>
    </div>
  )
}
