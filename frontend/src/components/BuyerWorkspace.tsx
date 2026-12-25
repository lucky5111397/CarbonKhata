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
  MessageSquare,
  Send,
  ShieldCheck,
} from 'lucide-react'
import {
  ApiError,
  createClarification,
  fetchReportExport,
  getBuyerFeed,
  getBuyerRollup,
  listClarifications,
  postClarificationMessage,
} from '@/services/api'
import { exportBuyerPdf } from '@/services/pdfGenerator'
import type {
  BuyerReportPayload,
  BuyerRollup,
  ClarificationThread,
  Report,
  Role,
} from '@/types/platform'
import { useI18n } from '@/lib/i18n'
import { formatDateIN, formatNumberIN, formatTCO2e } from '@/lib/utils'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { StatusBadge } from '@/components/ui/status-badge'
import { EmptyState } from '@/components/ui/empty-state'
import { ErrorState } from '@/components/ui/error-state'
import { Skeleton } from '@/components/ui/skeleton'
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
  initialSection?: 'reports' | 'rollup' | 'clarifications'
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
  const [section, setSection] = useState<'reports' | 'rollup' | 'clarifications'>(initialSection)
  const [periodFilter, setPeriodFilter] = useState('')
  const [facilityFilter, setFacilityFilter] = useState('')

  const [reports, setReports] = useState<Report[]>([])
  const [rollup, setRollup] = useState<BuyerRollup | null>(null)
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

  const handleExportBuyerFile = async (report: Report, fmt: 'pdf' | 'csv' | 'json') => {
    const payload = report.buyer_payload
    if (fmt === 'pdf') {
      if (!payload) {
        toast.error('Allowlisted summary payload is unavailable.')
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
      toast.error(err instanceof Error ? err.message : 'Could not send reply.')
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
          <span className="text-muted-foreground block">Facility Label</span>
          <span className="font-semibold text-foreground">{payload.facility_label}</span>
        </div>
        <div className="rounded-lg border border-border bg-muted/40 p-3">
          <span className="text-muted-foreground block">{t('common.period')}</span>
          <span className="font-semibold text-foreground">{payload.period_label}</span>
        </div>
        <div className="rounded-lg border border-border bg-muted/40 p-3">
          <span className="text-muted-foreground block">Revision</span>
          <span className="font-semibold tabular-nums">Rev {payload.report_revision}</span>
        </div>
        <div className="rounded-lg border border-border bg-muted/40 p-3">
          <span className="text-muted-foreground block">Approval Date</span>
          <span className="font-semibold">
            {payload.approval_date ? formatDateIN(payload.approval_date, lang) : 'Pending'}
          </span>
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        <StatusBadge status={payload.is_partial ? 'partial' : 'complete'} />
        {payload.is_demo ? <StatusBadge status="illustrative" /> : null}
        <Badge variant="outline">Exclusions: {payload.exclusion_count}</Badge>
      </div>

      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Metric</TableHead>
            <TableHead className="text-right">Value</TableHead>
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
          <strong className="text-foreground">Methodology:</strong> {payload.methodology}
        </p>
        <p>
          <strong className="text-foreground">Factor Versions:</strong>{' '}
          {payload.factor_versions?.join(', ') || '—'}
        </p>
        <p>
          <strong className="text-foreground">Inclusions:</strong> {payload.inclusions_summary}
        </p>
        <p>
          <strong className="text-foreground">Exclusions:</strong> {payload.exclusions_summary}
        </p>
        {payload.boundary_note ? (
          <p>
            <strong className="text-foreground">Boundary note:</strong> {payload.boundary_note}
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
                {isOwnerPreview ? <Badge variant="info">Owner preview</Badge> : null}
              </div>
              <CardDescription>{t('buyer.subtitle')}</CardDescription>
            </div>
            <Badge variant="outline" className="tabular-nums">
              {activeReports.length} active shared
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
                placeholder="Filter by facility label"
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
        <TabsList>
          <TabsTrigger value="reports" className="gap-1.5">
            <FileText className="h-3.5 w-3.5" aria-hidden="true" />
            {t('buyer.sharedReports')}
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
              title="No consented supplier reports available"
              description="Approved reports appear here only after a supplier owner explicitly grants your account access."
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
                      <TableHead>Facility Label</TableHead>
                      <TableHead>{t('common.period')}</TableHead>
                      <TableHead>Coverage</TableHead>
                      <TableHead>Rev</TableHead>
                      <TableHead>{t('common.status')}</TableHead>
                      <TableHead className="text-right">Total (tCO₂e)</TableHead>
                      <TableHead className="hidden lg:table-cell text-right">Intensity</TableHead>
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
                                  Open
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

        <TabsContent value="rollup" className="mt-4 space-y-4">
          {loading ? (
            <Skeleton className="h-60 w-full" />
          ) : !rollup || rollup.facilities.length === 0 ? (
            <EmptyState
              icon={<Building2 className="h-5 w-5" aria-hidden="true" />}
              title={t('buyer.rollupTitle')}
              description="No approved shared facilities match the active filters."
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
                    <span className="text-xs text-muted-foreground">Approved sites included</span>
                    <p className="mt-1 text-2xl font-bold tabular-nums">{rollup.reports_included}</p>
                  </CardContent>
                </Card>
                <Card>
                  <CardContent className="pt-5">
                    <span className="text-xs text-muted-foreground">
                      Combined facility boundary (tCO₂e)
                    </span>
                    <p className="mt-1 text-2xl font-bold tabular-nums">
                      {rollup.total_tco2e !== null ? formatTCO2e(rollup.total_tco2e, 2) : 'Not summed'}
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
                  <CardTitle className="text-base">Facility comparison (tCO₂e)</CardTitle>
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
                        <TableHead>Facility Label</TableHead>
                        <TableHead>{t('common.period')}</TableHead>
                        <TableHead>Rev</TableHead>
                        <TableHead>Coverage</TableHead>
                        <TableHead className="text-right">tCO₂e</TableHead>
                        <TableHead>Boundary</TableHead>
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
              description="Clarification threads open once an approved report is shared."
            />
          ) : (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
              <Card className="lg:col-span-1">
                <CardHeader className="pb-2">
                  <CardTitle className="text-sm">Select Shared Report</CardTitle>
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
                            Subject
                          </Label>
                          <Input
                            id="clarification-subject"
                            value={newSubject}
                            onChange={(e) => setNewSubject(e.target.value)}
                            placeholder="e.g. Confirm reporting boundary for Scope 2"
                            required
                          />
                        </div>
                        <div className="space-y-1">
                          <Label htmlFor="clarification-body" className="text-xs">
                            Question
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
                    title="No clarification threads yet"
                    description="Questions and replies on boundary, methodology, and factor versions appear here."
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
                            Reply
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
                  Allowlisted buyer summary is not attached to this record.
                </p>
              )}
            </div>
          ) : null}
        </SheetContent>
      </Sheet>
    </div>
  )
}
