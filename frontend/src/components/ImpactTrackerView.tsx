import React, { useEffect, useMemo, useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import {
  AlertTriangle,
  History,
  Lock,
  Plus,
  RefreshCw,
  TrendingUp,
} from 'lucide-react'
import {
  ApiError,
  addImplementationReading,
  createImplementation,
  getImplementationImpact,
  listImplementationRevisions,
  listImplementations,
  listTargets,
  updateImplementation,
} from '@/services/api'
import type {
  BuyerTarget,
  ImplementationImpactResponse,
  ImplementationItem,
  ImplementationRevision,
  ImplementationVerificationTier,
  ImplementationWorkflowStatus,
  ReportingPeriod,
  Role,
  UpgradeOption,
} from '@/types/platform'
import { useI18n } from '@/lib/i18n'
import { formatDateIN, formatINR, formatNumberIN, formatTCO2e, parseNumberIN } from '@/lib/utils'
import { PageHeader } from '@/components/ui/page-header'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Progress } from '@/components/ui/progress'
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

export interface ImpactTrackerViewProps {
  authRole?: Role | null
  activeFacilityId?: string | null
  upgradeOptions?: UpgradeOption[]
  periods?: ReportingPeriod[]
}

const WORKFLOW_STAGES: ImplementationWorkflowStatus[] = [
  'recommended',
  'shortlisted',
  'approved',
  'scheduled',
  'implemented',
  'monitoring',
  'evaluated',
  'closed',
]

const ALL_SELECTABLE_STATUSES: ImplementationWorkflowStatus[] = [
  ...WORKFLOW_STAGES,
  'paused',
  'planned',
  'in_progress',
  'completed',
]

function nullableNum(raw: string): number | null {
  if (raw.trim() === '') return null
  return parseNumberIN(raw)
}

export const ImpactTrackerView: React.FC<ImpactTrackerViewProps> = ({
  authRole,
  activeFacilityId,
  upgradeOptions = [],
  periods = [],
}) => {
  const { t, lang } = useI18n()
  const isOwner = authRole === 'owner'

  const [items, setItems] = useState<ImplementationItem[]>([])
  const [targets, setTargets] = useState<BuyerTarget[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<ApiError | Error | null>(null)
  const [reloadNonce, setReloadNonce] = useState(0)

  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [detailTab, setDetailTab] = useState<'workflow' | 'readings' | 'impact' | 'revisions'>('workflow')

  const [impact, setImpact] = useState<ImplementationImpactResponse | null>(null)
  const [impactLoading, setImpactLoading] = useState(false)
  const [impactError, setImpactError] = useState<string | null>(null)

  const [revisions, setRevisions] = useState<ImplementationRevision[]>([])
  const [revisionsLoading, setRevisionsLoading] = useState(false)

  // Create modal state
  const [createOpen, setCreateOpen] = useState(false)
  const [cTitle, setCTitle] = useState('')
  const [cOptionId, setCOptionId] = useState('')
  const [cTargetId, setCTargetId] = useState('')
  const [cOverlapGroup, setCOverlapGroup] = useState('')
  const [cPlannedCapex, setCPlannedCapex] = useState('')
  const [cPlannedOpex, setCPlannedOpex] = useState('')
  const [cExpMonthlyKwh, setCExpMonthlyKwh] = useState('')
  const [cExpAnnualSavings, setCExpAnnualSavings] = useState('')
  const [cStartDate, setCStartDate] = useState('')
  const [cInitialStatus, setCInitialStatus] = useState<ImplementationWorkflowStatus>('recommended')
  const [cTier, setCTier] = useState<ImplementationVerificationTier>('self_reported')
  const [cNotes, setCNotes] = useState('')
  const [creating, setCreating] = useState(false)

  // Workflow update state
  const [wNextStatus, setWNextStatus] = useState<string>('')
  const [wChangeReason, setWChangeReason] = useState('')
  const [wImplDate, setWImplDate] = useState('')
  const [wActualCapex, setWActualCapex] = useState('')
  const [wActualOpex, setWActualOpex] = useState('')
  const [wPlannedCapex, setWPlannedCapex] = useState('')
  const [wPlannedOpex, setWPlannedOpex] = useState('')
  const [wOverlapGroup, setWOverlapGroup] = useState('')
  const [wTier, setWTier] = useState<ImplementationVerificationTier>('self_reported')
  const [wNotes, setWNotes] = useState('')
  const [updatingWorkflow, setUpdatingWorkflow] = useState(false)
  const [workflowError, setWorkflowError] = useState<string | null>(null)

  // Reading form state
  const [rPeriodLabel, setRPeriodLabel] = useState('')
  const [rReadingDate, setRReadingDate] = useState('')
  const [rPeriodStart, setRPeriodStart] = useState('')
  const [rPeriodEnd, setRPeriodEnd] = useState('')
  const [rMeterStart, setRMeterStart] = useState('')
  const [rMeterEnd, setRMeterEnd] = useState('')
  const [rKwhSaved, setRKwhSaved] = useState('')
  const [rSavingsInr, setRSavingsInr] = useState('')
  const [rTco2eSaved, setRTco2eSaved] = useState('')
  const [rActualSpend, setRActualSpend] = useState('')
  const [rOpCost, setROpCost] = useState('')
  const [rProdQty, setRProdQty] = useState('')
  const [rProdUnit, setRProdUnit] = useState('')
  const [rTariff, setRTariff] = useState('')
  const [rFactorTag, setRFactorTag] = useState('')
  const [rOverlapGroup, setROverlapGroup] = useState('')
  const [rTier, setRTier] = useState<ImplementationVerificationTier>('self_reported')
  const [rComparable, setRComparable] = useState(true)
  const [rNotes, setRNotes] = useState('')
  const [addingReading, setAddingReading] = useState(false)

  // Load implementations + linked targets (OWNER ONLY — never fire doomed 403 for operator/buyer!)
  useEffect(() => {
    if (!isOwner) {
      setItems([])
      setTargets([])
      return
    }
    const controller = new AbortController()
    setLoading(true)
    setError(null)
    Promise.all([
      listImplementations(activeFacilityId ?? undefined, { signal: controller.signal }),
      listTargets({ facility_id: activeFacilityId ?? undefined }, { signal: controller.signal }).catch(
        () => [] as BuyerTarget[]
      ),
    ])
      .then(([implRows, targetRows]) => {
        setItems(implRows)
        setTargets(targetRows)
        setSelectedId((prev) => {
          if (prev && implRows.some((r) => r.id === prev)) return prev
          return implRows[0]?.id ?? null
        })
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setError(err instanceof Error ? err : new Error(t('errors.generic')))
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [isOwner, activeFacilityId, reloadNonce, t])

  const selected = useMemo(
    () => items.find((i) => i.id === selectedId) ?? null,
    [items, selectedId]
  )

  // Sync workflow form fields when selection changes
  useEffect(() => {
    if (!selected) return
    setWNextStatus(selected.status)
    setWChangeReason('')
    setWImplDate(selected.implemented_date ?? '')
    setWActualCapex(
      selected.actual_upfront_cost_inr !== null && selected.actual_upfront_cost_inr !== undefined
        ? String(selected.actual_upfront_cost_inr)
        : ''
    )
    setWActualOpex(
      selected.actual_annual_extra_cost_inr !== null &&
        selected.actual_annual_extra_cost_inr !== undefined
        ? String(selected.actual_annual_extra_cost_inr)
        : ''
    )
    setWPlannedCapex(
      selected.planned_upfront_cost_inr !== null && selected.planned_upfront_cost_inr !== undefined
        ? String(selected.planned_upfront_cost_inr)
        : ''
    )
    setWPlannedOpex(
      selected.planned_annual_extra_cost_inr !== null &&
        selected.planned_annual_extra_cost_inr !== undefined
        ? String(selected.planned_annual_extra_cost_inr)
        : ''
    )
    setWOverlapGroup(selected.overlap_group ?? '')
    setWTier(
      (selected.verification_tier as ImplementationVerificationTier | null) || 'self_reported'
    )
    setWNotes(selected.notes ?? '')
    setROverlapGroup(selected.overlap_group ?? '')
    setRTier(
      (selected.verification_tier as ImplementationVerificationTier | null) || 'self_reported'
    )
    setWorkflowError(null)
  }, [selected])

  // Load measured impact & revisions when viewing selected item
  useEffect(() => {
    if (!isOwner || !selectedId) {
      setImpact(null)
      setRevisions([])
      return
    }
    if (detailTab === 'impact') {
      const controller = new AbortController()
      setImpactLoading(true)
      setImpactError(null)
      getImplementationImpact(selectedId, { signal: controller.signal })
        .then((res) => setImpact(res))
        .catch((err) => {
          if (err instanceof DOMException && err.name === 'AbortError') return
          setImpactError(err instanceof Error ? err.message : t('errors.generic'))
        })
        .finally(() => {
          if (!controller.signal.aborted) setImpactLoading(false)
        })
      return () => controller.abort()
    }
    if (detailTab === 'revisions') {
      const controller = new AbortController()
      setRevisionsLoading(true)
      listImplementationRevisions(selectedId, { signal: controller.signal })
        .then((res) => setRevisions(res))
        .catch(() => {
          if (!controller.signal.aborted) setRevisions([])
        })
        .finally(() => {
          if (!controller.signal.aborted) setRevisionsLoading(false)
        })
      return () => controller.abort()
    }
  }, [isOwner, selectedId, detailTab, reloadNonce, t])

  const handleSelectCreateOption = (optId: string) => {
    if (optId === '__none__') {
      setCOptionId('')
      return
    }
    const found = upgradeOptions.find((o) => o.id === optId)
    if (!found) return
    setCOptionId(found.id)
    setCTitle((prev) => prev.trim() || found.title)
    // CRITICAL: preserve null/blank upfront cost! Never coerce unknown to '0'.
    setCPlannedCapex(
      found.upfront_cost_inr !== null && found.upfront_cost_inr !== undefined
        ? String(found.upfront_cost_inr)
        : ''
    )
    setCPlannedOpex(
      found.extra_annual_cost_inr !== null && found.extra_annual_cost_inr !== undefined
        ? String(found.extra_annual_cost_inr)
        : ''
    )
    setCExpMonthlyKwh(
      found.monthly_kwh_saved !== null && found.monthly_kwh_saved !== undefined
        ? String(found.monthly_kwh_saved)
        : ''
    )
    setCOverlapGroup(found.overlap_group ?? '')
  }

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!cTitle.trim()) return
    setCreating(true)
    try {
      const created = await createImplementation({
        facility_id: activeFacilityId ?? null,
        upgrade_option_id: cOptionId || null,
        target_id: cTargetId || null,
        title: cTitle.trim(),
        status: cInitialStatus,
        overlap_group: cOverlapGroup.trim() || null,
        start_date: cStartDate || null,
        planned_upfront_cost_inr: nullableNum(cPlannedCapex),
        planned_annual_extra_cost_inr: nullableNum(cPlannedOpex),
        expected_monthly_kwh_saved: nullableNum(cExpMonthlyKwh),
        expected_annual_savings_inr: nullableNum(cExpAnnualSavings),
        verification_tier: cTier,
        notes: cNotes.trim() || null,
      })
      toast.success(lang === 'hi' ? 'कार्यान्वयन आइटम जोड़ा गया।' : 'Implementation item created.')
      setCreateOpen(false)
      setCTitle('')
      setCOptionId('')
      setCTargetId('')
      setCOverlapGroup('')
      setCPlannedCapex('')
      setCPlannedOpex('')
      setCExpMonthlyKwh('')
      setCExpAnnualSavings('')
      setCStartDate('')
      setCNotes('')
      setSelectedId(created.id)
      setReloadNonce((n) => n + 1)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('errors.generic'))
    } finally {
      setCreating(false)
    }
  }

  const handleUpdateWorkflow = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!selected) return
    setWorkflowError(null)
    if (wNextStatus === 'paused' && wNextStatus !== selected.status && !wChangeReason.trim()) {
      setWorkflowError(t('impact.pauseReasonRequired'))
      return
    }
    setUpdatingWorkflow(true)
    try {
      const payload: Parameters<typeof updateImplementation>[1] = {
        version: selected.version,
        status: wNextStatus || selected.status,
        change_reason: wChangeReason.trim() || null,
        implemented_date: wImplDate || null,
        actual_upfront_cost_inr: nullableNum(wActualCapex),
        actual_annual_extra_cost_inr: nullableNum(wActualOpex),
        overlap_group: wOverlapGroup.trim() || null,
        verification_tier: wTier,
        notes: wNotes.trim() || null,
      }
      if (!selected.is_forecast_frozen) {
        payload.planned_upfront_cost_inr = nullableNum(wPlannedCapex)
        payload.planned_annual_extra_cost_inr = nullableNum(wPlannedOpex)
      }
      await updateImplementation(selected.id, payload)
      toast.success(
        lang === 'hi' ? 'कार्यान्वयन स्थिति अपडेट की गई।' : 'Implementation updated.'
      )
      setReloadNonce((n) => n + 1)
    } catch (err) {
      setWorkflowError(err instanceof Error ? err.message : t('errors.generic'))
    } finally {
      setUpdatingWorkflow(false)
    }
  }

  const handleAddReading = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!selected || !rPeriodLabel.trim()) return
    setAddingReading(true)
    try {
      await addImplementationReading(selected.id, {
        period_label: rPeriodLabel.trim(),
        reading_date: rReadingDate || null,
        period_start: rPeriodStart || null,
        period_end: rPeriodEnd || null,
        meter_reading_start: nullableNum(rMeterStart),
        meter_reading_end: nullableNum(rMeterEnd),
        measured_kwh_saved: nullableNum(rKwhSaved),
        measured_savings_inr: nullableNum(rSavingsInr),
        measured_tco2e_saved: nullableNum(rTco2eSaved),
        actual_spend_inr: nullableNum(rActualSpend),
        actual_operating_cost_inr: nullableNum(rOpCost),
        production_quantity: nullableNum(rProdQty),
        production_unit: rProdUnit.trim() || null,
        tariff_inr_per_kwh: nullableNum(rTariff),
        factor_version_tag: rFactorTag.trim() || null,
        overlap_group: rOverlapGroup.trim() || null,
        verification_tier: rTier,
        is_comparable: rComparable,
        notes: rNotes.trim() || null,
      })
      toast.success(lang === 'hi' ? 'मापी गई रीडिंग सहेजी गई।' : 'Follow-up reading recorded.')
      setRPeriodLabel('')
      setRReadingDate('')
      setRPeriodStart('')
      setRPeriodEnd('')
      setRMeterStart('')
      setRMeterEnd('')
      setRKwhSaved('')
      setRSavingsInr('')
      setRTco2eSaved('')
      setRActualSpend('')
      setROpCost('')
      setRProdQty('')
      setRProdUnit('')
      setRTariff('')
      setRFactorTag('')
      setRNotes('')
      setReloadNonce((n) => n + 1)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('errors.generic'))
    } finally {
      setAddingReading(false)
    }
  }

  const meterDeltaPreview = useMemo(() => {
    const start = nullableNum(rMeterStart)
    const end = nullableNum(rMeterEnd)
    if (start === null || end === null) return null
    return end - start
  }, [rMeterStart, rMeterEnd])

  if (!isOwner) {
    return (
      <div className="space-y-4">
        <PageHeader title={t('impact.title')} description={t('impact.subtitle')} />
        <ErrorState
          kind="permission"
          title={t('impact.ownerOnlyTitle')}
          message={t('impact.ownerOnlyDesc')}
        />
      </div>
    )
  }

  const impactChartData = (impact?.monthly_variance ?? []).map((row, idx) => ({
    label: row.period_label || row.reading_date || `#${idx + 1}`,
    expectedKwh: row.expected_kwh_for_period,
    measuredKwh: row.measured_kwh_saved,
  }))

  return (
    <div className="space-y-5 min-w-0">
      <PageHeader
        title={t('impact.title')}
        description={t('impact.subtitle')}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => setReloadNonce((n) => n + 1)}
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              {t('common.refresh')}
            </Button>
            <Button type="button" size="sm" onClick={() => setCreateOpen(true)}>
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              {t('impact.createButton')}
            </Button>
          </div>
        }
      />

      {loading ? (
        <Skeleton className="h-64 w-full" />
      ) : error ? (
        <ErrorState
          kind={error instanceof ApiError && error.isForbidden ? 'permission' : 'generic'}
          message={error.message}
          onRetry={() => setReloadNonce((n) => n + 1)}
        />
      ) : items.length === 0 ? (
        <EmptyState
          icon={<TrendingUp className="h-5 w-5" aria-hidden="true" />}
          title={t('impact.emptyTitle')}
          description={t('impact.emptyDesc')}
          actions={
            <Button type="button" size="sm" onClick={() => setCreateOpen(true)}>
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              {t('impact.createButton')}
            </Button>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          {/* Left: Implementation list */}
          <div className="space-y-2.5 lg:col-span-4 min-w-0">
            {items.map((item) => {
              const active = item.id === selectedId
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setSelectedId(item.id)}
                  className={`w-full rounded-xl border p-3.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${
                    active
                      ? 'border-primary bg-accent/35 shadow-sm'
                      : 'border-border bg-card hover:bg-muted/40'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-1.5">
                    <span className="font-semibold text-sm text-foreground break-words">
                      {item.title}
                    </span>
                    <StatusBadge status={item.status} />
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-1.5">
                    {item.is_legacy_status && item.workflow_stage ? (
                      <Badge variant="outline" className="text-[10px]">
                        {t('impact.legacyBadge')}: {item.status} → {item.workflow_stage}
                      </Badge>
                    ) : null}
                    {item.is_forecast_frozen ? (
                      <Badge variant="info" className="gap-1 text-[10px]">
                        <Lock className="h-2.5 w-2.5" aria-hidden="true" />
                        {t('impact.frozenBadge')}
                      </Badge>
                    ) : (
                      <Badge variant="muted" className="text-[10px]">
                        {t('impact.unfrozenBadge')}
                      </Badge>
                    )}
                    {item.overlap_group ? (
                      <Badge variant="secondary" className="text-[10px]">
                        overlap: {item.overlap_group}
                      </Badge>
                    ) : null}
                  </div>
                  <p className="mt-1.5 text-[11px] text-muted-foreground tabular-nums">
                    {item.readings.length} {lang === 'hi' ? 'रीडिंग' : 'reading(s)'} ·{' '}
                    {item.verification_tier
                      ? t(`statuses.${item.verification_tier}`, undefined, item.verification_tier.replace(/_/g, ' '))
                      : 'self-reported'}
                  </p>
                </button>
              )
            })}
          </div>

          {/* Right: Selected item detail */}
          <div className="lg:col-span-8 min-w-0">
            {selected ? (
              <Card>
                <CardHeader className="pb-2">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="space-y-1 min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <CardTitle className="text-base">{selected.title}</CardTitle>
                        <StatusBadge status={selected.status} />
                        {selected.is_forecast_frozen ? (
                          <Badge variant="info" className="gap-1">
                            <Lock className="h-3 w-3" aria-hidden="true" />
                            {t('impact.frozenBadge')}
                          </Badge>
                        ) : null}
                      </div>
                      <CardDescription>
                        {lang === 'hi' ? 'वर्कफ़्लो चरण' : 'Workflow stage'}:{' '}
                        <strong>{selected.workflow_stage || selected.status}</strong>
                        {selected.legacy_workflow_equivalents && selected.legacy_workflow_equivalents.length > 0
                          ? ` (${selected.legacy_workflow_equivalents.join(' / ')})`
                          : ''}
                      </CardDescription>
                    </div>
                  </div>
                  {/* 8-stage workflow strip */}
                  <div className="mt-2 flex flex-wrap gap-1">
                    {WORKFLOW_STAGES.map((stage) => {
                      const active = (selected.workflow_stage || selected.status) === stage
                      return (
                        <Badge
                          key={stage}
                          variant={active ? 'default' : 'outline'}
                          className="text-[10px]"
                        >
                          {t(`statuses.${stage}`, undefined, stage)}
                        </Badge>
                      )
                    })}
                    {selected.status === 'paused' ? (
                      <Badge variant="warning" className="text-[10px]">
                        {t('statuses.paused')}
                      </Badge>
                    ) : null}
                  </div>
                </CardHeader>
                <CardContent className="pt-2">
                  <Tabs
                    value={detailTab}
                    onValueChange={(v) =>
                      setDetailTab(v as 'workflow' | 'readings' | 'impact' | 'revisions')
                    }
                  >
                    <TabsList className="w-full justify-start overflow-x-auto">
                      <TabsTrigger value="workflow">{t('impact.workflowTab')}</TabsTrigger>
                      <TabsTrigger value="readings">{t('impact.readingsTab')}</TabsTrigger>
                      <TabsTrigger value="impact">{t('impact.impactTab')}</TabsTrigger>
                      <TabsTrigger value="revisions">{t('impact.revisionsTab')}</TabsTrigger>
                    </TabsList>

                    {/* Workflow & Frozen Forecast */}
                    <TabsContent value="workflow" className="mt-4 space-y-4">
                      {selected.frozen_forecast_json ? (
                        <div className="rounded-lg border border-primary/40 bg-accent/20 p-3.5 space-y-2 text-xs">
                          <div className="flex flex-wrap items-center gap-2 font-semibold text-foreground">
                            <Lock className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                            <span>{t('impact.frozenBadge')}</span>
                            <span className="text-[11px] font-normal text-muted-foreground tabular-nums">
                              {formatDateIN(selected.frozen_forecast_json.frozen_at, lang, true)} (
                              {lang === 'hi' ? 'पूर्व स्थिति' : 'from'}:{' '}
                              {selected.frozen_forecast_json.frozen_before_status})
                            </span>
                          </div>
                          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                            <div>
                              <span className="text-muted-foreground block">
                                {lang === 'hi' ? 'अनुमानित मासिक बचत' : 'Expected monthly kWh'}
                              </span>
                              <span className="font-semibold tabular-nums">
                                {formatNumberIN(selected.frozen_forecast_json.expected_monthly_kwh_saved, 1)} kWh
                              </span>
                            </div>
                            <div>
                              <span className="text-muted-foreground block">
                                {lang === 'hi' ? 'अनुमानित वार्षिक बचत' : 'Expected annual savings'}
                              </span>
                              <span className="font-semibold tabular-nums">
                                {formatINR(selected.frozen_forecast_json.expected_annual_savings_inr, 2)}
                              </span>
                            </div>
                            <div>
                              <span className="text-muted-foreground block">{t('impact.plannedCapex')}</span>
                              <span className="font-semibold tabular-nums">
                                {formatINR(selected.frozen_forecast_json.planned_upfront_cost_inr, 2)}
                              </span>
                            </div>
                            <div>
                              <span className="text-muted-foreground block">
                                {lang === 'hi' ? 'आधार टैरिफ़' : 'Baseline tariff'}
                              </span>
                              <span className="font-semibold tabular-nums">
                                {selected.frozen_forecast_json.baseline_tariff_inr_per_kwh
                                  ? `₹${selected.frozen_forecast_json.baseline_tariff_inr_per_kwh}/kWh`
                                  : '—'}
                              </span>
                            </div>
                            <div>
                              <span className="text-muted-foreground block">
                                {lang === 'hi' ? 'अनुमानित tCO₂e' : 'Projected tCO₂e/yr'}
                              </span>
                              <span className="font-semibold tabular-nums">
                                {formatTCO2e(selected.frozen_forecast_json.projected_annual_avoided_tco2e, 2)}
                              </span>
                            </div>
                            <div>
                              <span className="text-muted-foreground block">{t('impact.factorVersionTag')}</span>
                              <span className="font-mono text-[11px]">
                                {selected.frozen_forecast_json.factor_version_tag || '—'}
                              </span>
                            </div>
                          </div>
                        </div>
                      ) : null}

                      <form onSubmit={handleUpdateWorkflow} className="space-y-3 text-xs">
                        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                          <div className="space-y-1">
                            <Label htmlFor="wf-status" className="text-xs">{t('impact.transitionTo')}</Label>
                            <Select value={wNextStatus} onValueChange={setWNextStatus}>
                              <SelectTrigger id="wf-status"><SelectValue /></SelectTrigger>
                              <SelectContent>
                                {ALL_SELECTABLE_STATUSES.map((st) => (
                                  <SelectItem key={st} value={st}>
                                    {t(`statuses.${st}`, undefined, st.replace(/_/g, ' '))}
                                  </SelectItem>
                                ))}
                              </SelectContent>
                            </Select>
                          </div>
                          <div className="space-y-1">
                            <Label htmlFor="wf-impl-date" className="text-xs">{t('impact.implementedDate')}</Label>
                            <Input
                              id="wf-impl-date"
                              type="date"
                              value={wImplDate}
                              onChange={(e) => setWImplDate(e.target.value)}
                            />
                          </div>
                          <div className="space-y-1">
                            <Label htmlFor="wf-pcapex" className="text-xs">{t('impact.plannedCapex')}</Label>
                            <Input
                              id="wf-pcapex"
                              inputMode="decimal"
                              disabled={selected.is_forecast_frozen}
                              value={wPlannedCapex}
                              onChange={(e) => setWPlannedCapex(e.target.value)}
                              className="tabular-nums"
                            />
                          </div>
                          <div className="space-y-1">
                            <Label htmlFor="wf-acapex" className="text-xs">{t('impact.actualCapex')}</Label>
                            <Input
                              id="wf-acapex"
                              inputMode="decimal"
                              value={wActualCapex}
                              onChange={(e) => setWActualCapex(e.target.value)}
                              className="tabular-nums"
                            />
                          </div>
                          <div className="space-y-1">
                            <Label htmlFor="wf-popex" className="text-xs">{t('impact.plannedOpex')}</Label>
                            <Input
                              id="wf-popex"
                              inputMode="decimal"
                              disabled={selected.is_forecast_frozen}
                              value={wPlannedOpex}
                              onChange={(e) => setWPlannedOpex(e.target.value)}
                              className="tabular-nums"
                            />
                          </div>
                          <div className="space-y-1">
                            <Label htmlFor="wf-aopex" className="text-xs">{t('impact.actualOpex')}</Label>
                            <Input
                              id="wf-aopex"
                              inputMode="decimal"
                              value={wActualOpex}
                              onChange={(e) => setWActualOpex(e.target.value)}
                              className="tabular-nums"
                            />
                          </div>
                          <div className="space-y-1">
                            <Label htmlFor="wf-overlap" className="text-xs">{t('impact.overlapGroup')}</Label>
                            <Input
                              id="wf-overlap"
                              value={wOverlapGroup}
                              onChange={(e) => setWOverlapGroup(e.target.value)}
                              placeholder={t('common.optional')}
                            />
                          </div>
                          <div className="space-y-1">
                            <Label htmlFor="wf-tier" className="text-xs">{t('impact.verificationTier')}</Label>
                            <Select
                              value={wTier}
                              onValueChange={(v) => setWTier(v as ImplementationVerificationTier)}
                            >
                              <SelectTrigger id="wf-tier"><SelectValue /></SelectTrigger>
                              <SelectContent>
                                <SelectItem value="self_reported">{t('statuses.self_reported')}</SelectItem>
                                <SelectItem value="estimated">{t('statuses.estimated')}</SelectItem>
                                <SelectItem value="independently_verified">{t('statuses.independently_verified')}</SelectItem>
                              </SelectContent>
                            </Select>
                          </div>
                        </div>

                        <div className="space-y-1">
                          <Label htmlFor="wf-reason" className="text-xs">
                            {t('targets.changeReason')}{' '}
                            {wNextStatus === 'paused' ? '*' : `(${t('common.optional')})`}
                          </Label>
                          <Input
                            id="wf-reason"
                            value={wChangeReason}
                            onChange={(e) => setWChangeReason(e.target.value)}
                            placeholder={
                              wNextStatus === 'paused'
                                ? t('impact.pauseReasonRequired')
                                : t('common.optional')
                            }
                          />
                        </div>
                        <div className="space-y-1">
                          <Label htmlFor="wf-notes" className="text-xs">{t('common.notes')}</Label>
                          <Textarea
                            id="wf-notes"
                            rows={2}
                            value={wNotes}
                            onChange={(e) => setWNotes(e.target.value)}
                          />
                        </div>
                        {workflowError ? (
                          <p className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive" role="alert">
                            {workflowError}
                          </p>
                        ) : null}
                        <Button type="submit" size="sm" disabled={updatingWorkflow}>
                          {updatingWorkflow ? t('common.saving') : t('common.save')}
                        </Button>
                      </form>
                    </TabsContent>

                    {/* Readings & Evidence */}
                    <TabsContent value="readings" className="mt-4 space-y-4">
                      <form onSubmit={handleAddReading} className="rounded-lg border border-border bg-muted/20 p-3.5 space-y-3 text-xs">
                        <h4 className="font-semibold text-foreground">{t('impact.addReadingTitle')}</h4>
                        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                          <div className="space-y-1">
                            <Label htmlFor="ir-label" className="text-xs">{t('common.period')} *</Label>
                            <Input
                              id="ir-label"
                              required
                              list="impl-period-labels"
                              value={rPeriodLabel}
                              onChange={(e) => setRPeriodLabel(e.target.value)}
                              placeholder={lang === 'hi' ? 'जैसे जनवरी 2027' : 'e.g. January 2027'}
                            />
                            {periods.length > 0 ? (
                              <datalist id="impl-period-labels">
                                {periods.map((p) => (
                                  <option key={p.id} value={p.label} />
                                ))}
                              </datalist>
                            ) : null}
                          </div>
                          <div className="space-y-1">
                            <Label htmlFor="ir-date" className="text-xs">{t('impact.readingDate')}</Label>
                            <Input id="ir-date" type="date" value={rReadingDate} onChange={(e) => setRReadingDate(e.target.value)} />
                          </div>
                          <div className="space-y-1">
                            <Label htmlFor="ir-tier" className="text-xs">{t('impact.verificationTier')}</Label>
                            <Select value={rTier} onValueChange={(v) => setRTier(v as ImplementationVerificationTier)}>
                              <SelectTrigger id="ir-tier"><SelectValue /></SelectTrigger>
                              <SelectContent>
                                <SelectItem value="self_reported">{t('statuses.self_reported')}</SelectItem>
                                <SelectItem value="estimated">{t('statuses.estimated')}</SelectItem>
                                <SelectItem value="independently_verified">{t('statuses.independently_verified')}</SelectItem>
                              </SelectContent>
                            </Select>
                          </div>
                          <div className="space-y-1">
                            <Label htmlFor="ir-pstart" className="text-xs">{t('impact.periodStart')}</Label>
                            <Input id="ir-pstart" type="date" value={rPeriodStart} onChange={(e) => setRPeriodStart(e.target.value)} />
                          </div>
                          <div className="space-y-1">
                            <Label htmlFor="ir-pend" className="text-xs">{t('impact.periodEnd')}</Label>
                            <Input id="ir-pend" type="date" value={rPeriodEnd} onChange={(e) => setRPeriodEnd(e.target.value)} />
                          </div>
                          <div className="space-y-1">
                            <Label htmlFor="ir-mstart" className="text-xs">{t('impact.meterStart')}</Label>
                            <Input id="ir-mstart" inputMode="decimal" value={rMeterStart} onChange={(e) => setRMeterStart(e.target.value)} className="tabular-nums" />
                          </div>
                          <div className="space-y-1">
                            <Label htmlFor="ir-mend" className="text-xs">{t('impact.meterEnd')}</Label>
                            <Input id="ir-mend" inputMode="decimal" value={rMeterEnd} onChange={(e) => setRMeterEnd(e.target.value)} className="tabular-nums" />
                            {meterDeltaPreview !== null ? (
                              <span className="text-[10px] text-muted-foreground tabular-nums">
                                Δ = {formatNumberIN(meterDeltaPreview, 2)}
                              </span>
                            ) : null}
                          </div>
                          <div className="space-y-1">
                            <Label htmlFor="ir-kwh" className="text-xs">{t('impact.measuredKwhSaved')}</Label>
                            <Input id="ir-kwh" inputMode="decimal" value={rKwhSaved} onChange={(e) => setRKwhSaved(e.target.value)} className="tabular-nums" />
                          </div>
                          <div className="space-y-1">
                            <Label htmlFor="ir-sav" className="text-xs">{t('impact.measuredSavingsInr')}</Label>
                            <Input id="ir-sav" inputMode="decimal" value={rSavingsInr} onChange={(e) => setRSavingsInr(e.target.value)} className="tabular-nums" />
                          </div>
                          <div className="space-y-1">
                            <Label htmlFor="ir-tco2" className="text-xs">{t('impact.measuredTco2eSaved')}</Label>
                            <Input id="ir-tco2" inputMode="decimal" value={rTco2eSaved} onChange={(e) => setRTco2eSaved(e.target.value)} className="tabular-nums" />
                          </div>
                          <div className="space-y-1">
                            <Label htmlFor="ir-spend" className="text-xs">{t('impact.actualSpendInr')}</Label>
                            <Input id="ir-spend" inputMode="decimal" value={rActualSpend} onChange={(e) => setRActualSpend(e.target.value)} className="tabular-nums" />
                          </div>
                          <div className="space-y-1">
                            <Label htmlFor="ir-op" className="text-xs">{t('impact.actualOpCostInr')}</Label>
                            <Input id="ir-op" inputMode="decimal" value={rOpCost} onChange={(e) => setROpCost(e.target.value)} className="tabular-nums" />
                          </div>
                          <div className="space-y-1">
                            <Label htmlFor="ir-pqty" className="text-xs">{t('onboarding.productionQty')}</Label>
                            <Input id="ir-pqty" inputMode="decimal" value={rProdQty} onChange={(e) => setRProdQty(e.target.value)} className="tabular-nums" />
                          </div>
                          <div className="space-y-1">
                            <Label htmlFor="ir-punit" className="text-xs">{t('onboarding.productionUnit')}</Label>
                            <Input id="ir-punit" value={rProdUnit} onChange={(e) => setRProdUnit(e.target.value)} />
                          </div>
                          <div className="space-y-1">
                            <Label htmlFor="ir-tariff" className="text-xs">{t('impact.tariffAtReading')}</Label>
                            <Input id="ir-tariff" inputMode="decimal" value={rTariff} onChange={(e) => setRTariff(e.target.value)} className="tabular-nums" />
                          </div>
                          <div className="space-y-1">
                            <Label htmlFor="ir-ftag" className="text-xs">{t('impact.factorVersionTag')}</Label>
                            <Input id="ir-ftag" value={rFactorTag} onChange={(e) => setRFactorTag(e.target.value)} />
                          </div>
                          <div className="space-y-1">
                            <Label htmlFor="ir-ov" className="text-xs">{t('impact.overlapGroup')}</Label>
                            <Input id="ir-ov" value={rOverlapGroup} onChange={(e) => setROverlapGroup(e.target.value)} />
                          </div>
                        </div>
                        <label className="flex items-center gap-2 cursor-pointer">
                          <Checkbox
                            checked={rComparable}
                            onCheckedChange={(v) => setRComparable(Boolean(v))}
                          />
                          <span>{t('impact.comparableFlag')}</span>
                        </label>
                        <div className="space-y-1">
                          <Label htmlFor="ir-notes" className="text-xs">{t('common.notes')}</Label>
                          <Textarea id="ir-notes" rows={2} value={rNotes} onChange={(e) => setRNotes(e.target.value)} />
                        </div>
                        <Button type="submit" size="sm" disabled={addingReading}>
                          <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                          {addingReading ? t('common.saving') : t('common.add')}
                        </Button>
                      </form>

                      {selected.readings.length > 0 ? (
                        <div className="overflow-x-auto">
                          <Table>
                            <TableHeader>
                              <TableRow>
                                <TableHead>{t('common.period')}</TableHead>
                                <TableHead>{t('common.status')}</TableHead>
                                <TableHead className="text-right">kWh</TableHead>
                                <TableHead className="text-right">₹</TableHead>
                                <TableHead className="text-right">tCO₂e</TableHead>
                                <TableHead className="text-right">{lang === 'hi' ? 'टैरिफ़' : 'Tariff'}</TableHead>
                                <TableHead>{lang === 'hi' ? 'सत्यापन स्तर' : 'Tier'}</TableHead>
                              </TableRow>
                            </TableHeader>
                            <TableBody>
                              {selected.readings.map((rd) => (
                                <TableRow key={rd.id}>
                                  <TableCell className="whitespace-nowrap">
                                    <div className="font-medium">{rd.period_label}</div>
                                    {rd.reading_date ? (
                                      <span className="text-[10px] text-muted-foreground tabular-nums">
                                        {rd.reading_date}
                                      </span>
                                    ) : null}
                                  </TableCell>
                                  <TableCell>
                                    <StatusBadge status={rd.data_status || 'measured'} />
                                  </TableCell>
                                  <TableCell className="text-right tabular-nums">{formatNumberIN(rd.measured_kwh_saved, 1)}</TableCell>
                                  <TableCell className="text-right tabular-nums">{formatINR(rd.measured_cost_savings_inr, 2)}</TableCell>
                                  <TableCell className="text-right tabular-nums">{formatNumberIN(rd.measured_tco2e_avoided, 3)}</TableCell>
                                  <TableCell className="text-right tabular-nums">
                                    {rd.tariff_inr_per_kwh ? `₹${formatNumberIN(rd.tariff_inr_per_kwh, 2)}` : '—'}
                                  </TableCell>
                                  <TableCell className="whitespace-nowrap">
                                    {rd.verification_tier ? (
                                      <StatusBadge status={rd.verification_tier} />
                                    ) : '—'}
                                  </TableCell>
                                </TableRow>
                              ))}
                            </TableBody>
                          </Table>
                        </div>
                      ) : (
                        <p className="text-xs text-muted-foreground">
                          {lang === 'hi' ? 'अभी कोई रीडिंग दर्ज नहीं है।' : 'No follow-up readings recorded yet.'}
                        </p>
                      )}
                    </TabsContent>

                    {/* Measured Impact Analytics */}
                    <TabsContent value="impact" className="mt-4 space-y-4">
                      {impactLoading ? (
                        <Skeleton className="h-56 w-full" />
                      ) : impactError ? (
                        <ErrorState kind="generic" message={impactError} onRetry={() => setReloadNonce((n) => n + 1)} />
                      ) : !impact ? null : (
                        <>
                          <div className="flex flex-wrap items-center gap-2 text-xs">
                            <span className="font-semibold">{t('impact.dataSufficiency')}:</span>
                            <StatusBadge status={impact.data_sufficiency} />
                            {impact.data_sufficiency_reasons.map((r, i) => (
                              <Badge key={i} variant="outline" className="text-[10px]">
                                {r}
                              </Badge>
                            ))}
                          </div>

                          {/* Bilingual underperformance alerts */}
                          {impact.underperformance_alerts.length > 0 ? (
                            <div className="space-y-2">
                              <h4 className="text-xs font-semibold text-foreground">{t('impact.alerts')}</h4>
                              {impact.underperformance_alerts.map((al, idx) => (
                                <div
                                  key={`${al.code}-${idx}`}
                                  className={`flex items-start gap-2 rounded-lg border px-3 py-2 text-xs ${
                                    al.severity === 'warning' || al.severity === 'critical'
                                      ? 'border-warning/40 bg-warning-surface'
                                      : 'border-border bg-muted/30'
                                  }`}
                                >
                                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning" aria-hidden="true" />
                                  <span>{lang === 'hi' ? al.message_hi : al.message_en}</span>
                                </div>
                              ))}
                            </div>
                          ) : null}

                          {/* Forecast vs Observed KPIs */}
                          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4 text-xs">
                            <div className="rounded-lg border border-border bg-muted/30 p-3">
                              <span className="text-muted-foreground block">
                                {lang === 'hi' ? 'औसत मासिक kWh बचत' : 'Observed avg kWh/mo'}
                              </span>
                              <span className="text-base font-bold tabular-nums">
                                {formatNumberIN(impact.forecast_vs_observed.observed_monthly_kwh_saved_avg, 1)}
                              </span>
                              <span className="text-[10px] text-muted-foreground block tabular-nums">
                                {lang === 'hi' ? 'अनुमान' : 'Forecast'}:{' '}
                                {formatNumberIN(impact.forecast_vs_observed.forecast_monthly_kwh_saved, 1)}
                                {impact.forecast_vs_observed.kwh_variance_pct !== null
                                  ? ` (${impact.forecast_vs_observed.kwh_variance_pct >= 0 ? '+' : ''}${formatNumberIN(impact.forecast_vs_observed.kwh_variance_pct, 1)}%)`
                                  : ''}
                              </span>
                            </div>
                            <div className="rounded-lg border border-border bg-muted/30 p-3">
                              <span className="text-muted-foreground block">
                                {lang === 'hi' ? 'वार्षिक शुद्ध बचत' : 'Annualized net savings'}
                              </span>
                              <span className="text-base font-bold tabular-nums text-primary">
                                {formatINR(impact.forecast_vs_observed.observed_annualized_net_savings_inr, 0)}
                              </span>
                              <span className="text-[10px] text-muted-foreground block tabular-nums">
                                {lang === 'hi' ? 'अनुमान' : 'Forecast'}:{' '}
                                {formatINR(impact.forecast_vs_observed.forecast_annual_savings_inr, 0)}
                              </span>
                            </div>
                            <div className="rounded-lg border border-border bg-muted/30 p-3">
                              <span className="text-muted-foreground block">{t('impact.cumulativeRecovery')}</span>
                              <span className="text-base font-bold tabular-nums">
                                {formatINR(impact.cumulative_net_recovery_inr, 0)}
                              </span>
                              <span className="text-[10px] text-muted-foreground block tabular-nums">
                                {lang === 'hi' ? 'उत्पादन-समायोजित' : 'Prod-adj avg'}:{' '}
                                {formatNumberIN(impact.forecast_vs_observed.production_adjusted_avg_kwh_saved, 1)} kWh
                              </span>
                            </div>
                            <div className="rounded-lg border border-border bg-muted/30 p-3 space-y-1.5">
                              <span className="text-muted-foreground block">{t('impact.paybackProgress')}</span>
                              <span className="text-base font-bold tabular-nums">
                                {impact.payback_progress_pct !== null
                                  ? `${formatNumberIN(impact.payback_progress_pct, 1)}%`
                                  : '—'}
                              </span>
                              <Progress
                                value={
                                  impact.payback_progress_pct !== null
                                    ? Math.min(100, Math.max(0, impact.payback_progress_pct))
                                    : 0
                                }
                                className="h-1.5"
                              />
                            </div>
                          </div>

                          {/* Tariff-price effect vs Physical-energy savings breakdown */}
                          <div className="rounded-lg border border-border bg-background p-3.5 space-y-2 text-xs">
                            <h4 className="font-semibold text-foreground">{t('impact.tariffVsPhysical')}</h4>
                            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                              <div>
                                <span className="text-muted-foreground block">
                                  {lang === 'hi' ? 'आधार टैरिफ़' : 'Baseline tariff'}
                                </span>
                                <span className="font-semibold tabular-nums">
                                  {impact.tariff_vs_physical_separation.baseline_tariff_inr_per_kwh !== null
                                    ? `₹${formatNumberIN(impact.tariff_vs_physical_separation.baseline_tariff_inr_per_kwh, 2)}/kWh`
                                    : '—'}
                                </span>
                              </div>
                              <div>
                                <span className="text-muted-foreground block">{t('impact.physicalSavings')}</span>
                                <span className="font-semibold tabular-nums text-primary">
                                  {formatINR(impact.tariff_vs_physical_separation.physical_energy_savings_at_baseline_tariff_inr, 2)}
                                </span>
                              </div>
                              <div>
                                <span className="text-muted-foreground block">{t('impact.tariffEffect')}</span>
                                <span className="font-semibold tabular-nums">
                                  {formatINR(impact.tariff_vs_physical_separation.tariff_price_effect_inr, 2)}
                                </span>
                              </div>
                            </div>
                            <p className="text-[11px] text-muted-foreground">
                              {impact.tariff_vs_physical_separation.note}
                            </p>
                          </div>

                          {/* Overlap Group Joint Deduplication */}
                          <div className="rounded-lg border border-border bg-muted/20 p-3.5 space-y-2 text-xs">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <h4 className="font-semibold text-foreground">{t('impact.overlapSummary')}</h4>
                              <Badge variant={impact.joint_overlap_summary.has_overlaps ? 'warning' : 'success'}>
                                {impact.joint_overlap_summary.has_overlaps
                                  ? lang === 'hi'
                                    ? 'दोहरी गणना रोकी गई'
                                    : 'Deduplication active'
                                  : lang === 'hi'
                                    ? 'कोई ओवरलैप नहीं'
                                    : 'No overlap'}
                              </Badge>
                            </div>
                            <div className="flex flex-wrap gap-4 tabular-nums">
                              <span>
                                {t('impact.rawSum')}:{' '}
                                <strong>{formatNumberIN(impact.joint_overlap_summary.raw_sum_exact, 1)} kWh</strong>
                              </span>
                              <span>
                                {t('impact.jointTotal')}:{' '}
                                <strong className="text-primary">
                                  {formatNumberIN(impact.joint_overlap_summary.joint_total_exact, 1)} kWh
                                </strong>
                              </span>
                              <span>
                                {lang === 'hi' ? 'हटाई गई दोहरी राशि' : 'Removed overlap'}:{' '}
                                <strong>{formatNumberIN(impact.joint_overlap_summary.overlap_reduction_exact, 1)} kWh</strong>
                              </span>
                            </div>
                            {impact.joint_overlap_summary.has_overlaps &&
                            impact.joint_overlap_summary.items.length > 0 ? (
                              <div className="overflow-x-auto pt-1">
                                <Table>
                                  <TableHeader>
                                    <TableRow>
                                      <TableHead>{lang === 'hi' ? 'उपाय' : 'Measure'}</TableHead>
                                      <TableHead>{t('impact.overlapGroup')}</TableHead>
                                      <TableHead className="text-right">kWh</TableHead>
                                      <TableHead>{lang === 'hi' ? 'गणना स्थिति' : 'Joint total'}</TableHead>
                                    </TableRow>
                                  </TableHeader>
                                  <TableBody>
                                    {impact.joint_overlap_summary.items.map((ov) => (
                                      <TableRow key={ov.implementation_id}>
                                        <TableCell className="font-medium">{ov.title || ov.implementation_id}</TableCell>
                                        <TableCell>{ov.overlap_group || '—'}</TableCell>
                                        <TableCell className="text-right tabular-nums">
                                          {formatNumberIN(ov.metric_value_exact, 1)}
                                        </TableCell>
                                        <TableCell>
                                          <Badge variant={ov.counted_in_joint_total ? 'success' : 'warning'} className="text-[10px]">
                                            {ov.counted_in_joint_total
                                              ? lang === 'hi' ? 'गिना गया' : 'Counted once'
                                              : lang === 'hi' ? 'हटाया गया' : 'Deduplicated'}
                                          </Badge>
                                        </TableCell>
                                      </TableRow>
                                    ))}
                                  </TableBody>
                                </Table>
                              </div>
                            ) : null}
                          </div>

                          {/* Recharts Forecast vs Observed chart */}
                          {impactChartData.length > 0 ? (
                            <div className="rounded-lg border border-border p-3 space-y-2">
                              <h4 className="text-xs font-semibold text-foreground">{t('impact.forecastVsObserved')} (kWh)</h4>
                              <div className="h-60 w-full">
                                <ResponsiveContainer width="100%" height="100%">
                                  <BarChart data={impactChartData} margin={{ top: 8, right: 16, left: 6, bottom: 8 }}>
                                    <CartesianGrid stroke="hsl(var(--border))" strokeDasharray="3 3" vertical={false} />
                                    <XAxis dataKey="label" tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }} />
                                    <YAxis tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }} unit=" kWh" />
                                    <Tooltip formatter={(val: unknown, name: unknown) => [`${formatNumberIN(val as number, 1)} kWh`, String(name)]} />
                                    <Legend />
                                    <Bar dataKey="expectedKwh" name={lang === 'hi' ? 'अनुमानित kWh' : 'Expected kWh'} fill="hsl(var(--chart-2))" radius={[3, 3, 0, 0]} />
                                    <Bar dataKey="measuredKwh" name={lang === 'hi' ? 'मापे गए kWh' : 'Measured kWh'} fill="hsl(var(--chart-1))" radius={[3, 3, 0, 0]} />
                                  </BarChart>
                                </ResponsiveContainer>
                              </div>
                            </div>
                          ) : null}

                          {/* Monthly variance table */}
                          {impact.monthly_variance.length > 0 ? (
                            <div className="overflow-x-auto">
                              <Table>
                                <TableHeader>
                                  <TableRow>
                                    <TableHead>{t('common.period')}</TableHead>
                                    <TableHead className="text-right">{lang === 'hi' ? 'अनुमानित kWh' : 'Expected kWh'}</TableHead>
                                    <TableHead className="text-right">{lang === 'hi' ? 'मापे गए kWh' : 'Measured kWh'}</TableHead>
                                    <TableHead className="text-right">{lang === 'hi' ? 'अंतर %' : 'Var %'}</TableHead>
                                    <TableHead className="text-right">{t('impact.physicalSavings')}</TableHead>
                                    <TableHead className="text-right">{t('impact.tariffEffect')}</TableHead>
                                  </TableRow>
                                </TableHeader>
                                <TableBody>
                                  {impact.monthly_variance.map((row, idx) => (
                                    <TableRow key={idx}>
                                      <TableCell className="whitespace-nowrap">{row.period_label || row.reading_date || '—'}</TableCell>
                                      <TableCell className="text-right tabular-nums">{formatNumberIN(row.expected_kwh_for_period, 1)}</TableCell>
                                      <TableCell className="text-right tabular-nums">{formatNumberIN(row.measured_kwh_saved, 1)}</TableCell>
                                      <TableCell className="text-right tabular-nums">
                                        {row.kwh_variance_pct !== null ? `${formatNumberIN(row.kwh_variance_pct, 1)}%` : '—'}
                                      </TableCell>
                                      <TableCell className="text-right tabular-nums">{formatINR(row.physical_energy_savings_inr, 2)}</TableCell>
                                      <TableCell className="text-right tabular-nums">{formatINR(row.tariff_price_effect_inr, 2)}</TableCell>
                                    </TableRow>
                                  ))}
                                </TableBody>
                              </Table>
                            </div>
                          ) : null}
                        </>
                      )}
                    </TabsContent>

                    {/* Revisions */}
                    <TabsContent value="revisions" className="mt-4">
                      {revisionsLoading ? (
                        <Skeleton className="h-36 w-full" />
                      ) : revisions.length === 0 ? (
                        <p className="text-xs text-muted-foreground">
                          {lang === 'hi' ? 'कोई संशोधन इतिहास उपलब्ध नहीं है।' : 'No revisions recorded yet.'}
                        </p>
                      ) : (
                        <div className="overflow-x-auto">
                          <Table>
                            <TableHeader>
                              <TableRow>
                                <TableHead className="w-16">#</TableHead>
                                <TableHead>{t('common.status')}</TableHead>
                                <TableHead>{t('targets.changeReason')}</TableHead>
                                <TableHead>{t('common.date')}</TableHead>
                              </TableRow>
                            </TableHeader>
                            <TableBody>
                              {revisions.map((rev) => (
                                <TableRow key={rev.id}>
                                  <TableCell className="tabular-nums font-semibold">
                                    <span className="inline-flex items-center gap-1">
                                      <History className="h-3 w-3 text-muted-foreground" aria-hidden="true" />
                                      {rev.revision}
                                    </span>
                                  </TableCell>
                                  <TableCell><StatusBadge status={rev.status_at_revision} /></TableCell>
                                  <TableCell className="text-xs">{rev.change_reason || '—'}</TableCell>
                                  <TableCell className="text-xs tabular-nums whitespace-nowrap">
                                    {rev.changed_at ? formatDateIN(rev.changed_at, lang, true) : '—'}
                                  </TableCell>
                                </TableRow>
                              ))}
                            </TableBody>
                          </Table>
                        </div>
                      )}
                    </TabsContent>
                  </Tabs>
                </CardContent>
              </Card>
            ) : null}
          </div>
        </div>
      )}

      {/* Create Implementation Dialog */}
      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>{t('impact.createTitle')}</DialogTitle>
            <DialogDescription>
              {lang === 'hi'
                ? 'प्रारंभिक लागत खाली छोड़ने पर वह अज्ञात (null) रहती है — कभी ₹0 नहीं मानी जाती।'
                : 'Leave planned capex blank if unknown — never coerced to ₹0.'}
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleCreate} className="space-y-3 text-xs">
            <div className="space-y-1">
              <Label htmlFor="ic-title" className="text-xs">{lang === 'hi' ? 'शीर्षक *' : 'Title *'}</Label>
              <Input id="ic-title" required value={cTitle} onChange={(e) => setCTitle(e.target.value)} />
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <Label htmlFor="ic-opt" className="text-xs">{t('impact.linkOption')}</Label>
                <Select value={cOptionId || '__none__'} onValueChange={handleSelectCreateOption}>
                  <SelectTrigger id="ic-opt"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="__none__">{t('common.none')}</SelectItem>
                    {upgradeOptions.map((o) => (
                      <SelectItem key={o.id} value={o.id}>{o.title}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1">
                <Label htmlFor="ic-target" className="text-xs">{t('impact.linkTarget')}</Label>
                <Select value={cTargetId || '__none__'} onValueChange={(v) => setCTargetId(v === '__none__' ? '' : v)}>
                  <SelectTrigger id="ic-target"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="__none__">{t('common.none')}</SelectItem>
                    {targets.map((tg) => (
                      <SelectItem key={tg.id} value={tg.id}>{tg.title}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1">
                <Label htmlFor="ic-status" className="text-xs">{t('common.status')}</Label>
                <Select value={cInitialStatus} onValueChange={(v) => setCInitialStatus(v as ImplementationWorkflowStatus)}>
                  <SelectTrigger id="ic-status"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="recommended">{t('statuses.recommended')}</SelectItem>
                    <SelectItem value="shortlisted">{t('statuses.shortlisted')}</SelectItem>
                    <SelectItem value="approved">{t('statuses.approved')}</SelectItem>
                    <SelectItem value="scheduled">{t('statuses.scheduled')}</SelectItem>
                    <SelectItem value="planned">{lang === 'hi' ? 'योजनाबद्ध (विरासत)' : 'Planned (legacy)'}</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1">
                <Label htmlFor="ic-tier" className="text-xs">{t('impact.verificationTier')}</Label>
                <Select value={cTier} onValueChange={(v) => setCTier(v as ImplementationVerificationTier)}>
                  <SelectTrigger id="ic-tier"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="self_reported">{t('statuses.self_reported')}</SelectItem>
                    <SelectItem value="estimated">{t('statuses.estimated')}</SelectItem>
                    <SelectItem value="independently_verified">{t('statuses.independently_verified')}</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1">
                <Label htmlFor="ic-capex" className="text-xs">{t('impact.plannedCapex')}</Label>
                <Input id="ic-capex" inputMode="decimal" value={cPlannedCapex} onChange={(e) => setCPlannedCapex(e.target.value)} placeholder={t('planning.unknownCapex')} className="tabular-nums" />
              </div>
              <div className="space-y-1">
                <Label htmlFor="ic-opex" className="text-xs">{t('impact.plannedOpex')}</Label>
                <Input id="ic-opex" inputMode="decimal" value={cPlannedOpex} onChange={(e) => setCPlannedOpex(e.target.value)} placeholder={t('common.optional')} className="tabular-nums" />
              </div>
              <div className="space-y-1">
                <Label htmlFor="ic-kwh" className="text-xs">{lang === 'hi' ? 'अनुमानित मासिक kWh बचत' : 'Expected monthly kWh saved'}</Label>
                <Input id="ic-kwh" inputMode="decimal" value={cExpMonthlyKwh} onChange={(e) => setCExpMonthlyKwh(e.target.value)} className="tabular-nums" />
              </div>
              <div className="space-y-1">
                <Label htmlFor="ic-sav" className="text-xs">{lang === 'hi' ? 'अनुमानित वार्षिक बचत (₹)' : 'Expected annual savings (₹)'}</Label>
                <Input id="ic-sav" inputMode="decimal" value={cExpAnnualSavings} onChange={(e) => setCExpAnnualSavings(e.target.value)} className="tabular-nums" />
              </div>
              <div className="space-y-1">
                <Label htmlFor="ic-overlap" className="text-xs">{t('impact.overlapGroup')}</Label>
                <Input id="ic-overlap" value={cOverlapGroup} onChange={(e) => setCOverlapGroup(e.target.value)} placeholder={t('common.optional')} />
              </div>
              <div className="space-y-1">
                <Label htmlFor="ic-start" className="text-xs">{lang === 'hi' ? 'प्रारंभ तिथि' : 'Start date'}</Label>
                <Input id="ic-start" type="date" value={cStartDate} onChange={(e) => setCStartDate(e.target.value)} />
              </div>
            </div>
            <div className="space-y-1">
              <Label htmlFor="ic-notes" className="text-xs">{t('common.notes')}</Label>
              <Textarea id="ic-notes" rows={2} value={cNotes} onChange={(e) => setCNotes(e.target.value)} />
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setCreateOpen(false)}>
                {t('common.cancel')}
              </Button>
              <Button type="submit" disabled={creating}>
                {creating ? t('common.saving') : t('common.save')}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  )
}

export default ImpactTrackerView
