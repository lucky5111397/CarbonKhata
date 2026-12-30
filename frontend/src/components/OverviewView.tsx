import React, { useState, useEffect, useRef } from 'react'
import {
  AlertCircle,
  ArrowUpRight,
  BookOpen,
  CheckCircle2,
  Circle,
  FileSpreadsheet,
  FileUp,
  Loader2,
  Plus,
} from 'lucide-react'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { StatusBadge } from '@/components/ui/status-badge'
import { PageHeader } from '@/components/ui/page-header'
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
import { MetricCards } from '@/components/MetricCards'
import { getEvidenceSummary, getRecordDrilldown, listTargets, ApiError } from '@/services/api'
import { formatDateIN, formatINR, formatNumberIN, formatPercent, formatTCO2e } from '@/lib/utils'
import { useI18n } from '@/lib/i18n'
import type {
  BudgetOptimizationResult,
  BuyerTarget,
  EvidenceSummary,
  Facility,
  LedgerCalculation,
  Organisation,
  RecordLineage,
  ReportingPeriod,
  Role,
} from '@/types/platform'
import type { AuditResult } from '@/types/audit'

export type OverviewNavTarget =
  | 'ledger'
  | 'documents'
  | 'evidence'
  | 'tally'
  | 'upgrades'
  | 'hotspots'
  | 'reports'
  | 'onboarding'
  | 'settings'
  | 'financing'
  | 'impact'

export interface OverviewViewProps {
  org?: Organisation | null
  role?: Role | null
  facility: Facility | null
  period: ReportingPeriod | null
  isDemo: boolean
  ledgerCalc: LedgerCalculation | null
  optimization: BudgetOptimizationResult | null
  legacyAuditResult?: AuditResult | null
  loading: boolean
  error: string | null
  onRetry: () => void
  onNavigate: (route: OverviewNavTarget) => void
  onEnterDemo?: () => void
}

export const OverviewView: React.FC<OverviewViewProps> = ({
  org,
  role,
  facility,
  period,
  isDemo,
  ledgerCalc,
  optimization,
  legacyAuditResult,
  loading,
  error,
  onRetry,
  onNavigate,
  onEnterDemo,
}) => {
  const { t, lang } = useI18n()

  const [drilldownOpen, setDrilldownOpen] = useState(false)
  const [drilldownLoading, setDrilldownLoading] = useState(false)
  const [drilldownError, setDrilldownError] = useState<string | null>(null)
  const [lineage, setLineage] = useState<RecordLineage | null>(null)
  const [evidenceSummary, setEvidenceSummary] = useState<EvidenceSummary | null>(null)
  const [targets, setTargets] = useState<BuyerTarget[]>([])
  const abortRef = useRef<AbortController | null>(null)

  useEffect(() => {
    return () => abortRef.current?.abort()
  }, [])

  // Fetch real evidence summary & buyer targets for Overview KPIs and onboarding checklist
  useEffect(() => {
    if (!facility?.id || role === 'buyer_reviewer') {
      setEvidenceSummary(null)
      setTargets([])
      return
    }
    const controller = new AbortController()
    getEvidenceSummary(
      { facility_id: facility.id, period_id: period?.id ?? null },
      { signal: controller.signal }
    )
      .then((res) => {
        if (!controller.signal.aborted) setEvidenceSummary(res)
      })
      .catch(() => {
        if (!controller.signal.aborted) setEvidenceSummary(null)
      })
    listTargets({ facility_id: facility.id }, { signal: controller.signal })
      .then((res) => {
        if (!controller.signal.aborted) setTargets(res)
      })
      .catch(() => {
        if (!controller.signal.aborted) setTargets([])
      })
    return () => controller.abort()
  }, [facility?.id, period?.id, role, ledgerCalc?.snapshot_id])

  const openDrilldown = async (recordId: string) => {
    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller
    setDrilldownOpen(true)
    setDrilldownLoading(true)
    setDrilldownError(null)
    setLineage(null)
    try {
      const data = await getRecordDrilldown(recordId, { signal: controller.signal })
      setLineage(data)
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') return
      setDrilldownError(err instanceof ApiError ? err.message : t('errors.network'))
    } finally {
      if (!controller.signal.aborted) {
        setDrilldownLoading(false)
      }
    }
  }

  // Derive duplicate exclusion delta dynamically (never hardcoded!).
  const dupDelta =
    ledgerCalc && ledgerCalc.raw_including_duplicates_tco2e > ledgerCalc.total_tco2e
      ? ledgerCalc.raw_including_duplicates_tco2e - ledgerCalc.total_tco2e
      : 0

  const topAction = optimization?.recommended_single ?? optimization?.eligible_options?.[0] ?? null

  const rankedSources = ledgerCalc
    ? [...ledgerCalc.inclusions].sort((a, b) => b.co2e_tonnes - a.co2e_tonnes)
    : []

  const hasAnyRecords =
    Boolean(ledgerCalc && (ledgerCalc.active_record_count > 0 || ledgerCalc.excluded_record_count > 0)) ||
    Boolean(legacyAuditResult && legacyAuditResult.stage_breakdowns.length > 0)

  // Real-state guided onboarding checklist (zero fabricated progress!)
  const hasElectricity = Boolean(
    ledgerCalc?.inclusions.some((i) => i.record_kind === 'electricity')
  )
  const hasFuelOrMaterial = Boolean(
    ledgerCalc?.inclusions.some(
      (i) =>
        i.record_kind === 'fuel_purchase' ||
        i.record_kind === 'fuel_consumption' ||
        i.record_kind === 'material_purchase'
    )
  )
  const hasProduction = Boolean(
    period?.production_quantity !== null &&
      period?.production_quantity !== undefined &&
      Number(period.production_quantity) > 0
  )
  const hasApprovedEvidence = Boolean(
    ledgerCalc &&
      ledgerCalc.active_record_count > 0 &&
      ledgerCalc.conflict_count === 0 &&
      ledgerCalc.missing_value_count === 0
  )
  const hasPlanOrBudget = Boolean(
    (org?.available_budget_inr !== null &&
      org?.available_budget_inr !== undefined &&
      Number(org.available_budget_inr) >= 0) ||
      (optimization?.eligible_options && optimization.eligible_options.length > 0)
  )
  const checklistItems: Array<{
    id: string
    label: string
    done: boolean
    route: OverviewNavTarget
  }> = [
    {
      id: 'profile',
      label: t('checklist.profile'),
      done: Boolean(org?.name?.trim() && org?.industry?.trim()),
      route: 'onboarding',
    },
    {
      id: 'facility',
      label: t('checklist.facility'),
      done: Boolean(facility?.id),
      route: 'settings',
    },
    {
      id: 'period',
      label: t('checklist.period'),
      done: Boolean(period?.id),
      route: 'settings',
    },
    {
      id: 'electricity',
      label: t('checklist.electricity'),
      done: hasElectricity,
      route: 'documents',
    },
    {
      id: 'fuel_material',
      label: t('checklist.fuelOrMaterial'),
      done: hasFuelOrMaterial,
      route: 'ledger',
    },
    {
      id: 'production',
      label: t('checklist.production'),
      done: hasProduction,
      route: 'settings',
    },
    {
      id: 'evidence',
      label: t('checklist.evidenceApproved'),
      done: hasApprovedEvidence,
      route: 'evidence',
    },
    {
      id: 'plan',
      label: t('checklist.plan'),
      done: hasPlanOrBudget,
      route: 'upgrades',
    },
  ]
  const checklistDoneCount = checklistItems.filter((c) => c.done).length
  const nextChecklistItem = checklistItems.find((c) => !c.done) ?? null
  const showChecklist = role === 'owner' && checklistDoneCount < checklistItems.length

  const opportunitiesCount = optimization?.eligible_options?.length ?? null
  const zeroCapexCount = optimization
    ? optimization.eligible_options.filter((o) => {
        const c = o.option.upfront_cost_inr
        return c !== null && c !== undefined && c !== '' && Number(c) === 0
      }).length
    : null
  const activeTargets = targets.filter(
    (tg) =>
      tg.status === 'proposed' ||
      tg.status === 'accepted' ||
      tg.status === 'counter_proposed' ||
      tg.status === 'in_progress'
  )
  const achievedTargetsCount = targets.filter((tg) => tg.status === 'achieved').length
  const qualityScore = evidenceSummary?.self_assessment?.score ?? null
  const qualityStatus = evidenceSummary?.self_assessment?.status ?? null
  const missingInputsCount =
    (evidenceSummary?.next_inputs?.length ?? 0) +
    (ledgerCalc?.missing_factors?.length ?? 0) +
    (ledgerCalc?.missing_value_count ?? 0)

  const headerBadge = (
    <div className="flex flex-wrap items-center gap-1.5">
      {isDemo ? <StatusBadge status="illustrative" label="Demo v1" /> : null}
      {ledgerCalc?.is_partial ? <StatusBadge status="partial" /> : null}
      {ledgerCalc && !ledgerCalc.is_partial && ledgerCalc.active_record_count > 0 ? (
        <StatusBadge status="complete" />
      ) : null}
    </div>
  )

  return (
    <div className="space-y-6">
      <PageHeader
        title={facility ? `${facility.name}` : t('overview.title')}
        description={
          period
            ? `${period.label}${facility?.state ? ` · ${facility.state}` : ''} · ${t('overview.subtitle')}`
            : t('overview.subtitle')
        }
        badge={headerBadge}
        actions={
          <>
            <Button variant="outline" size="sm" onClick={() => onNavigate('documents')}>
              <FileUp className="h-3.5 w-3.5" aria-hidden="true" />
              {t('overview.ctaUpload')}
            </Button>
            <Button size="sm" onClick={() => onNavigate('ledger')}>
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              {t('ledger.addRecord')}
            </Button>
          </>
        }
      />

      {error ? (
        <ErrorState
          kind="unavailable"
          title={t('app.offlineNote')}
          message={error}
          onRetry={onRetry}
        />
      ) : null}

      {showChecklist ? (
        <Card>
          <CardHeader className="pb-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div>
              <CardTitle className="text-sm font-semibold">{t('checklist.title')}</CardTitle>
              <CardDescription className="text-xs">{t('checklist.subtitle')}</CardDescription>
            </div>
            <span className="text-xs font-medium text-muted-foreground tabular-nums shrink-0">
              {t('checklist.progress', {
                done: checklistDoneCount,
                total: checklistItems.length,
              })}
            </span>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2">
              {checklistItems.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onNavigate(item.route)}
                  className="flex items-center gap-2 rounded-md border border-border bg-muted/25 px-2.5 py-2 text-left text-xs transition-colors hover:bg-muted/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  {item.done ? (
                    <CheckCircle2 className="h-3.5 w-3.5 text-primary shrink-0" aria-hidden="true" />
                  ) : (
                    <Circle className="h-3.5 w-3.5 text-muted-foreground shrink-0" aria-hidden="true" />
                  )}
                  <span
                    className={
                      item.done ? 'text-muted-foreground line-through truncate' : 'text-foreground truncate'
                    }
                  >
                    {item.label}
                  </span>
                </button>
              ))}
            </div>
            {nextChecklistItem ? (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-primary/25 bg-accent/35 px-3 py-2 text-xs">
                <span className="text-foreground">
                  <strong>{t('checklist.nextActionTitle')}:</strong> {nextChecklistItem.label}
                </span>
                <Button size="sm" variant="outline" className="h-7 text-xs" onClick={() => onNavigate(nextChecklistItem.route)}>
                  {nextChecklistItem.label}
                  <ArrowUpRight className="h-3 w-3" aria-hidden="true" />
                </Button>
              </div>
            ) : null}
          </CardContent>
        </Card>
      ) : null}

      {loading ? (
        <div className="space-y-4" aria-busy="true" aria-label={t('app.loading')}>
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
            <Skeleton className="h-32 w-full" />
            <Skeleton className="h-32 w-full" />
            <Skeleton className="h-32 w-full" />
            <Skeleton className="h-32 w-full" />
          </div>
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <Skeleton className="h-64 w-full lg:col-span-2" />
            <Skeleton className="h-64 w-full" />
          </div>
        </div>
      ) : !error && !hasAnyRecords ? (
        <EmptyState
          icon={<BookOpen className="h-5 w-5" aria-hidden="true" />}
          title={t('overview.emptyTitle')}
          description={t('overview.emptyDescription')}
          actions={
            <>
              <Button size="sm" onClick={() => onNavigate('documents')}>
                <FileUp className="h-3.5 w-3.5" aria-hidden="true" />
                {t('overview.ctaUpload')}
              </Button>
              <Button variant="outline" size="sm" onClick={() => onNavigate('tally')}>
                <FileSpreadsheet className="h-3.5 w-3.5" aria-hidden="true" />
                {t('overview.ctaImportCsv')}
              </Button>
              <Button variant="outline" size="sm" onClick={() => onNavigate('ledger')}>
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                {t('overview.ctaManual')}
              </Button>
              {onEnterDemo && !isDemo ? (
                <Button variant="secondary" size="sm" onClick={onEnterDemo}>
                  {t('overview.ctaSample')}
                </Button>
              ) : null}
            </>
          }
        />
      ) : !error ? (
        <>
          <MetricCards
            ledgerCalc={ledgerCalc}
            auditResult={legacyAuditResult}
            facilityName={facility?.name}
            periodLabel={period?.label}
            topAction={topAction}
            onOpenLedger={() => onNavigate('ledger')}
            onOpenUpgrades={() => onNavigate('upgrades')}
          />

          {/* Compact Phase 2 Signal Strip (exact backend values only, zero fabricated numbers) */}
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
            <Card className="p-3.5">
              <div className="text-[11px] text-muted-foreground">{t('checklist.intensityKg')}</div>
              <div className="mt-1 text-lg font-semibold tabular-nums text-foreground">
                {ledgerCalc?.intensity_kg_per_unit !== null &&
                ledgerCalc?.intensity_kg_per_unit !== undefined &&
                ledgerCalc?.production_unit
                  ? `${formatNumberIN(ledgerCalc.intensity_kg_per_unit, 2)} kg/${ledgerCalc.production_unit}`
                  : '—'}
              </div>
            </Card>
            <button
              type="button"
              onClick={() => onNavigate('upgrades')}
              className="text-left rounded-lg border border-border bg-card p-3.5 hover:bg-muted/40 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <div className="text-[11px] text-muted-foreground">{t('checklist.opportunitiesCount')}</div>
              <div className="mt-1 text-lg font-semibold tabular-nums text-foreground">
                {opportunitiesCount !== null ? opportunitiesCount : '—'}
              </div>
            </button>
            <button
              type="button"
              onClick={() => onNavigate('upgrades')}
              className="text-left rounded-lg border border-border bg-card p-3.5 hover:bg-muted/40 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <div className="text-[11px] text-muted-foreground">{t('checklist.zeroCapexCount')}</div>
              <div className="mt-1 text-lg font-semibold tabular-nums text-foreground">
                {zeroCapexCount !== null ? zeroCapexCount : '—'}
              </div>
            </button>
            <button
              type="button"
              onClick={() => onNavigate('upgrades')}
              className="text-left rounded-lg border border-border bg-card p-3.5 hover:bg-muted/40 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <div className="text-[11px] text-muted-foreground">{t('checklist.activeTargetsCount')}</div>
              <div className="mt-1 text-lg font-semibold tabular-nums text-foreground">
                {activeTargets.length > 0 || achievedTargetsCount > 0
                  ? `${activeTargets.length} / ${achievedTargetsCount} ${t('statuses.achieved').toLowerCase()}`
                  : '0'}
              </div>
            </button>
            <button
              type="button"
              onClick={() => onNavigate('evidence')}
              className="col-span-2 lg:col-span-1 text-left rounded-lg border border-border bg-card p-3.5 hover:bg-muted/40 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <div className="text-[11px] text-muted-foreground">{t('checklist.qualityScore')}</div>
              <div className="mt-1 text-sm font-semibold tabular-nums text-foreground">
                {qualityScore !== null
                  ? `${formatNumberIN(qualityScore, 0)} / 100`
                  : t('checklist.insufficientData')}
              </div>
              {qualityStatus && qualityScore !== null ? (
                <div className="text-[11px] text-muted-foreground">
                  {t(`statuses.${qualityStatus}`, undefined, qualityStatus)}
                </div>
              ) : missingInputsCount > 0 ? (
                <div className="text-[11px] text-warning tabular-nums">
                  {missingInputsCount} {t('checklist.missingInputs').toLowerCase()}
                </div>
              ) : null}
            </button>
          </div>

          {/* Explicit reporting correction notice when duplicates were excluded */}
          {ledgerCalc && dupDelta > 0.0001 ? (
            <div
              role="status"
              className="flex items-start gap-3 rounded-lg border border-warning/35 bg-warning-surface px-4 py-3 text-sm"
            >
              <AlertCircle className="h-4 w-4 text-warning shrink-0 mt-0.5" aria-hidden="true" />
              <div className="space-y-0.5">
                <p className="font-semibold text-foreground">
                  {t('overview.reportingCorrectionTitle')}
                </p>
                <p className="text-xs text-muted-foreground leading-relaxed tabular-nums">
                  {t('overview.reportingCorrectionBody', {
                    excluded: formatNumberIN(dupDelta, 2),
                    raw: formatNumberIN(ledgerCalc.raw_including_duplicates_tco2e, 2),
                    active: formatNumberIN(ledgerCalc.total_tco2e, 2),
                  })}
                </p>
              </div>
            </div>
          ) : null}

          {/* Missing factors or conflicts summary */}
          {ledgerCalc &&
          (ledgerCalc.conflict_count > 0 ||
            ledgerCalc.missing_value_count > 0 ||
            ledgerCalc.missing_factors.length > 0) ? (
            <div
              role="alert"
              className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-lg border border-destructive/30 bg-destructive/10 px-4 py-3"
            >
              <div className="flex items-start gap-2.5 text-sm">
                <AlertCircle className="h-4 w-4 text-destructive shrink-0 mt-0.5" aria-hidden="true" />
                <div className="space-y-0.5">
                  <p className="font-medium text-foreground">
                    {t('reports.approvalBlocked')}
                  </p>
                  <p className="text-xs text-muted-foreground tabular-nums">
                    {lang === 'hi'
                      ? `${ledgerCalc.conflict_count} विवाद · ${ledgerCalc.missing_value_count} रिक्त मान · ${ledgerCalc.missing_factors.length} लापता गुणक`
                      : `${ledgerCalc.conflict_count} conflicts · ${ledgerCalc.missing_value_count} blank required readings · ${ledgerCalc.missing_factors.length} missing factors`}
                  </p>
                </div>
              </div>
              <Button variant="outline" size="sm" onClick={() => onNavigate('ledger')}>
                {t('nav.ledger')}
              </Button>
            </div>
          ) : null}

          {/* Main grid: Ranked Sources (bar + table) & Primary Recommendation */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <Card className="lg:col-span-2">
              <CardHeader className="pb-3 flex flex-row items-start justify-between gap-2">
                <div>
                  <CardTitle className="text-base">{t('overview.rankedSources')}</CardTitle>
                  <CardDescription className="text-xs">
                    {t('overview.drilldownHint')}
                  </CardDescription>
                </div>
                <Button variant="ghost" size="sm" onClick={() => onNavigate('hotspots')}>
                  <span>{t('nav.hotspots')}</span>
                  <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Button>
              </CardHeader>
              <CardContent className="space-y-4">
                {rankedSources.length > 0 ? (
                  <>
                    {/* Compact inline proportional bar list */}
                    <div className="space-y-2.5">
                      {rankedSources.slice(0, 5).map((src) => {
                        const scopeColor =
                          src.scope === 1
                            ? 'hsl(var(--chart-2))'
                            : src.scope === 2
                              ? 'hsl(var(--chart-1))'
                              : 'hsl(var(--chart-3))'
                        return (
                          <button
                            key={src.record_id}
                            type="button"
                            onClick={() => openDrilldown(src.record_id)}
                            className="w-full text-left space-y-1 rounded-md px-1 py-1 hover:bg-muted/60 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                          >
                            <div className="flex items-center justify-between gap-3 text-xs">
                              <span className="font-medium text-foreground truncate">
                                {src.activity_name}
                                {src.doc_number ? (
                                  <span className="text-muted-foreground font-normal">
                                    {' '}
                                    · {src.doc_number}
                                  </span>
                                ) : null}
                              </span>
                              <span className="tabular-nums font-medium text-foreground shrink-0">
                                {formatTCO2e(src.co2e_tonnes, 2)} ({formatPercent(src.share_pct, 1)})
                              </span>
                            </div>
                            <div className="h-2 w-full rounded-full bg-muted overflow-hidden">
                              <div
                                className="h-full rounded-full"
                                style={{
                                  width: `${Math.max(2, Math.min(100, src.share_pct))}%`,
                                  backgroundColor: scopeColor,
                                }}
                              />
                            </div>
                          </button>
                        )
                      })}
                    </div>

                    {/* Accessible detail table */}
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>{t('ledger.activityName')}</TableHead>
                          <TableHead>{lang === 'hi' ? 'स्कोप' : 'Scope'}</TableHead>
                          <TableHead className="text-right">{t('common.quantity')}</TableHead>
                          <TableHead>{t('ledger.factorVersion')}</TableHead>
                          <TableHead className="text-right">tCO₂e</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {rankedSources.map((src) => (
                          <TableRow
                            key={src.record_id}
                            className="cursor-pointer"
                            onClick={() => openDrilldown(src.record_id)}
                            tabIndex={0}
                            onKeyDown={(e) => {
                              if (e.key === 'Enter' || e.key === ' ') {
                                e.preventDefault()
                                openDrilldown(src.record_id)
                              }
                            }}
                          >
                            <TableCell className="font-medium">
                              <div>{src.activity_name}</div>
                              {src.doc_number ? (
                                <div className="text-xs text-muted-foreground">
                                  {src.issuer ? `${src.issuer} · ` : ''}
                                  {src.doc_number}
                                  {src.line_number ? ` #${src.line_number}` : ''}
                                </div>
                              ) : null}
                            </TableCell>
                            <TableCell className="tabular-nums text-xs">S{src.scope}</TableCell>
                            <TableCell className="text-right tabular-nums whitespace-nowrap">
                              {formatNumberIN(src.normalised_quantity ?? src.quantity, 2)}{' '}
                              <span className="text-muted-foreground text-xs">
                                {src.normalised_unit ?? src.unit ?? ''}
                              </span>
                            </TableCell>
                            <TableCell className="text-xs">
                              <span>{src.factor_version_tag || '—'}</span>
                              {src.is_illustrative ? (
                                <span className="ml-1.5 inline-block">
                                  <StatusBadge status="illustrative" />
                                </span>
                              ) : null}
                            </TableCell>
                            <TableCell className="text-right font-semibold tabular-nums whitespace-nowrap">
                              {formatNumberIN(src.co2e_tonnes, 2)}
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </>
                ) : legacyAuditResult ? (
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>{t('ledger.activityName')}</TableHead>
                        <TableHead className="text-right">tCO₂e</TableHead>
                        <TableHead className="text-right">%</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {legacyAuditResult.stage_breakdowns.map((b) => (
                        <TableRow key={b.stage_id}>
                          <TableCell className="font-medium">{b.stage_name}</TableCell>
                          <TableCell className="text-right tabular-nums">
                            {formatNumberIN(b.total_co2e_kg / 1000, 2)}
                          </TableCell>
                          <TableCell className="text-right tabular-nums">
                            {formatPercent(b.percentage_of_total, 1)}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                ) : (
                  <p className="text-sm text-muted-foreground">{t('common.noData')}</p>
                )}
              </CardContent>
            </Card>

            {/* Primary Recommendation Card */}
            <Card className="flex flex-col">
              <CardHeader className="pb-3">
                <CardTitle className="text-base">{t('overview.primaryRecommendation')}</CardTitle>
                <CardDescription className="text-xs">
                  {optimization
                    ? `${t('planning.budgetLabel')}: ${formatINR(optimization.budget_inr)}`
                    : t('planning.subtitle')}
                </CardDescription>
              </CardHeader>
              <CardContent className="flex-1 flex flex-col justify-between gap-4">
                {topAction ? (
                  <div className="space-y-4">
                    <div className="space-y-1.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-sm font-semibold text-foreground">
                          {topAction.option.title}
                        </h3>
                        {topAction.option.is_demo ? (
                          <StatusBadge status="illustrative" />
                        ) : null}
                      </div>
                      <p className="text-xs text-muted-foreground leading-relaxed">
                        {lang === 'hi'
                          ? topAction.explanation_hi ||
                            t('planning.explanationTemplate', {
                              title: topAction.option.title,
                              upfront: formatINR(topAction.option.upfront_cost_inr),
                              savings: formatINR(topAction.annual_net_savings_inr),
                              payback:
                                topAction.simple_payback_months !== null
                                  ? formatNumberIN(topAction.simple_payback_months, 1)
                                  : '—',
                              avoided: formatNumberIN(topAction.annual_avoided_tco2e, 2),
                              reason: '',
                            })
                          : topAction.explanation_en ||
                            t('planning.explanationTemplate', {
                              title: topAction.option.title,
                              upfront: formatINR(topAction.option.upfront_cost_inr),
                              savings: formatINR(topAction.annual_net_savings_inr),
                              payback:
                                topAction.simple_payback_months !== null
                                  ? formatNumberIN(topAction.simple_payback_months, 1)
                                  : '—',
                              avoided: formatNumberIN(topAction.annual_avoided_tco2e, 2),
                              reason: '',
                            })}
                      </p>
                    </div>

                    <dl className="grid grid-cols-2 gap-3 rounded-lg border border-border bg-muted/40 p-3 text-xs tabular-nums">
                      <div>
                        <dt className="text-muted-foreground">{t('planning.upfrontCost')}</dt>
                        <dd className="mt-0.5 font-semibold text-foreground">
                          {formatINR(topAction.option.upfront_cost_inr)}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-muted-foreground">{t('planning.annualNetSavings')}</dt>
                        <dd className="mt-0.5 font-semibold text-foreground">
                          {formatINR(topAction.annual_net_savings_inr)}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-muted-foreground">{t('planning.paybackMonths')}</dt>
                        <dd className="mt-0.5 font-semibold text-foreground">
                          {topAction.simple_payback_months !== null
                            ? `${formatNumberIN(topAction.simple_payback_months, 1)} ${t('planning.months')}`
                            : '—'}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-muted-foreground">{t('planning.avoidedTco2e')}</dt>
                        <dd className="mt-0.5 font-semibold text-foreground">
                          {formatTCO2e(topAction.annual_avoided_tco2e, 2)}
                        </dd>
                      </div>
                    </dl>
                  </div>
                ) : (
                  <div className="space-y-2 text-xs text-muted-foreground">
                    <p>{t('overview.noAffordableOption')}</p>
                    {optimization?.ineligible_options?.length ? (
                      <ul className="list-disc pl-4 space-y-1">
                        {optimization.ineligible_options.slice(0, 3).map((item) => (
                          <li key={item.option.id}>
                            <span className="font-medium text-foreground">{item.option.title}:</span>{' '}
                            {item.exclusion_reason}
                          </li>
                        ))}
                      </ul>
                    ) : null}
                  </div>
                )}

                <div className="space-y-2 pt-2 border-t border-border">
                  <Button
                    variant="outline"
                    size="sm"
                    className="w-full justify-between"
                    onClick={() => onNavigate('upgrades')}
                  >
                    <span>{t('nav.upgrades')}</span>
                    <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    className="w-full justify-between text-xs"
                    onClick={() => onNavigate('reports')}
                  >
                    <span>{t('nav.reports')}</span>
                    <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </Button>
                </div>
              </CardContent>
            </Card>
          </div>

          <p className="text-xs text-muted-foreground leading-relaxed">
            {t('disclaimers.estimateOnly')}
            {ledgerCalc?.is_illustrative || isDemo ? ` ${t('disclaimers.demoFactors')}` : ''}
          </p>
        </>
      ) : null}

      {/* Drill-down lineage Sheet */}
      <Sheet open={drilldownOpen} onOpenChange={setDrilldownOpen}>
        <SheetContent side="right" className="sm:max-w-lg">
          <SheetHeader>
            <SheetTitle>{t('ledger.lineageTitle')}</SheetTitle>
            <SheetDescription>
              {lineage?.record.activity_name || t('overview.drilldownHint')}
            </SheetDescription>
          </SheetHeader>

          {drilldownLoading ? (
            <div className="py-10 flex items-center justify-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              {t('common.loadingSection')}
            </div>
          ) : drilldownError ? (
            <ErrorState message={drilldownError} />
          ) : lineage ? (
            <div className="space-y-5 text-sm">
              <div className="rounded-lg border border-border bg-muted/40 p-3.5 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-foreground">
                    {lineage.record.activity_name}
                  </span>
                  <div className="flex items-center gap-1.5">
                    <StatusBadge status={lineage.record.review_status} />
                    <StatusBadge status={lineage.record.duplicate_status} />
                  </div>
                </div>
                <dl className="grid grid-cols-2 gap-2 text-xs tabular-nums">
                  <div>
                    <dt className="text-muted-foreground">{t('ledger.issuer')}</dt>
                    <dd className="font-medium text-foreground">{lineage.record.issuer || '—'}</dd>
                  </div>
                  <div>
                    <dt className="text-muted-foreground">{t('ledger.docRef')}</dt>
                    <dd className="font-medium text-foreground">
                      {lineage.record.doc_number || '—'}
                      {lineage.record.line_number ? ` #${lineage.record.line_number}` : ''}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-muted-foreground">{t('common.quantity')}</dt>
                    <dd className="font-medium text-foreground">
                      {lineage.conversion?.original_quantity ?? lineage.record.quantity ?? '—'}{' '}
                      {lineage.conversion?.original_unit ?? lineage.record.unit ?? ''}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-muted-foreground">
                      {lang === 'hi' ? 'मानकीकृत मात्रा' : 'Normalised'}
                    </dt>
                    <dd className="font-medium text-foreground">
                      {lineage.conversion?.normalised_quantity ?? '—'}{' '}
                      {lineage.conversion?.normalised_unit ?? ''}
                    </dd>
                  </div>
                </dl>
              </div>

              <div className="space-y-2">
                <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                  {t('ledger.formula')}
                </h4>
                <div className="rounded-lg border border-border bg-card p-3 space-y-1.5">
                  <p className="font-mono text-xs text-foreground break-words">
                    {lineage.formula || t('app.notCalculated')}
                  </p>
                  <p className="text-sm font-semibold text-foreground tabular-nums">
                    {formatTCO2e(lineage.co2e_tonnes, 4)}
                  </p>
                  {lineage.factor ? (
                    <div className="pt-1 text-xs text-muted-foreground space-y-0.5">
                      <div className="flex items-center gap-1.5">
                        <span>
                          {t('ledger.factorVersion')}: {lineage.factor.version_tag}
                        </span>
                        {lineage.factor.is_illustrative ? (
                          <StatusBadge status="illustrative" />
                        ) : null}
                      </div>
                      {lineage.factor.source_citation ? (
                        <p>{lineage.factor.source_citation}</p>
                      ) : null}
                    </div>
                  ) : null}
                </div>
              </div>

              {lineage.document || lineage.record.source_excerpt ? (
                <div className="space-y-2">
                  <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                    {t('common.source')}
                  </h4>
                  <div className="rounded-lg border border-border bg-card p-3 space-y-1.5 text-xs">
                    {lineage.document ? (
                      <p className="font-medium text-foreground">
                        {lineage.document.filename}
                        {lineage.document.source_page
                          ? ` · p.${lineage.document.source_page}`
                          : ''}
                      </p>
                    ) : null}
                    {lineage.document?.source_excerpt || lineage.record.source_excerpt ? (
                      <blockquote className="border-l-2 border-border pl-2.5 text-muted-foreground italic">
                        {lineage.document?.source_excerpt || lineage.record.source_excerpt}
                      </blockquote>
                    ) : null}
                  </div>
                </div>
              ) : null}

              {lineage.revisions.length > 0 ? (
                <div className="space-y-2">
                  <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                    {t('ledger.revisionHistory')}
                  </h4>
                  <ul className="space-y-2 text-xs">
                    {lineage.revisions.map((rev) => (
                      <li key={rev.id} className="rounded-md border border-border p-2.5 space-y-0.5">
                        <div className="flex items-center justify-between text-muted-foreground">
                          <span className="font-medium text-foreground">
                            Rev {rev.revision_number}
                          </span>
                          <span>{formatDateIN(rev.created_at, lang, true)}</span>
                        </div>
                        {rev.change_reason ? <p>{rev.change_reason}</p> : null}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>
          ) : null}
        </SheetContent>
      </Sheet>
    </div>
  )
}
