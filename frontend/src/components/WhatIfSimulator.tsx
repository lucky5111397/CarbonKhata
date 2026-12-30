import React, { useEffect, useState } from 'react'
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
  Check,
  ChevronDown,
  ChevronUp,
  Clock,
  RotateCcw,
  Save,
  ShieldCheck,
  Sliders,
  Trash2,
} from 'lucide-react'
import {
  ApiError,
  createScenario,
  deleteScenario,
  getScenario,
  listScenarios,
  optimizeUpgrades,
  simulateScenario,
} from '@/services/api'
import type {
  AuditInput,
  AuditResult,
  CircularIntervention,
  SimulationResult,
} from '@/types/audit'
import type {
  BudgetOptimizationResult,
  OptimizationObjective,
  PlanningMode,
  Role,
  SavedScenario,
} from '@/types/platform'
import { useI18n } from '@/lib/i18n'
import { formatINR, formatNumberIN, formatTCO2e, parseNumberIN } from '@/lib/utils'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Slider } from '@/components/ui/slider'
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from '@/components/ui/collapsible'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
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
import { ErrorState } from '@/components/ui/error-state'
import { Skeleton } from '@/components/ui/skeleton'
import { toast } from '@/components/ui/sonner'

export interface WhatIfSimulatorProps {
  orgId?: string
  facilityId?: string
  periodId?: string
  role?: Role
  isDemo?: boolean
  tariffInr?: number
  budgetInr?: number
  electricityFactor?: number
  baselineAnnualKwh?: number
  baselineSnapshotId?: string | null
  evidenceVersions?: string[] | Record<string, unknown> | null
  auditInput?: AuditInput | null
  auditResult?: AuditResult | null
  recommendations?: CircularIntervention[]
  activeInterventionIds?: string[]
  onToggleIntervention?: (id: string) => void
  onSetActiveInterventions?: (ids: string[]) => void
}

type SupplierPlanningMode = Extract<PlanningMode, 'zero_investment' | 'fixed_budget'>

interface RestoredScenarioBanner {
  name: string
  solver_status: string | null
  is_globally_optimal: boolean | null
  baseline_snapshot_id: string | null
  evidence_versions: Record<string, unknown> | string[] | null
  constraints: Record<string, unknown> | null
  selected_option_ids: string[]
}

function getSolverStatusLabel(
  status: string | null | undefined,
  isOptimal: boolean | null | undefined,
  t: (key: string) => string
): string {
  const s = (status || '').toLowerCase()
  if (s === 'optimal' && isOptimal) return t('planning.solverOptimal')
  if (s === 'heuristic_fallback') return t('planning.solverHeuristic')
  if (s === 'infeasible') return t('planning.solverInfeasible')
  if (s === 'missing_data') return t('planning.solverMissingData')
  if (s === 'timed_out') return t('planning.solverTimedOut')
  return s ? s.replace(/_/g, ' ') : '—'
}

export const WhatIfSimulator: React.FC<WhatIfSimulatorProps> = ({
  orgId,
  facilityId,
  periodId,
  role,
  isDemo = false,
  tariffInr,
  budgetInr,
  electricityFactor,
  baselineAnnualKwh,
  baselineSnapshotId,
  evidenceVersions,
  auditInput,
  auditResult,
  recommendations = [],
  activeInterventionIds = [],
  onToggleIntervention,
  onSetActiveInterventions,
}) => {
  const { t, lang } = useI18n()
  const isBuyer = role === 'buyer_reviewer'
  const isOwner = role === 'owner'
  const canEdit = isOwner
  const isRestrictedPlanning = isBuyer || (Boolean(role) && !isOwner)

  // Planning sensitivity (backend /api/planning/optimize)
  const [planningMode, setPlanningMode] = useState<SupplierPlanningMode>(
    budgetInr === 0 ? 'zero_investment' : 'fixed_budget'
  )
  const [budget, setBudget] = useState<number>(budgetInr ?? (isDemo ? 100000 : 0))
  const [tariff, setTariff] = useState<number>(tariffInr ?? (isDemo ? 8 : 0))
  const [objective, setObjective] = useState<OptimizationObjective>('shortest_payback')
  const [carbonWeight, setCarbonWeight] = useState<number>(0.5)
  const [lifetimeYears, setLifetimeYears] = useState<number>(10)
  const [discountRatePct, setDiscountRatePct] = useState<number>(10)
  const [constraintsOpen, setConstraintsOpen] = useState(false)
  const [maxDowntimeHours, setMaxDowntimeHours] = useState('')
  const [maxLeadTimeDays, setMaxLeadTimeDays] = useState('')
  const [maxDeadlineDate, setMaxDeadlineDate] = useState('')
  const [maxPaybackMonths, setMaxPaybackMonths] = useState('')
  const [maxProductionImpact, setMaxProductionImpact] = useState<string>('__none__')
  const [overlapMode, setOverlapMode] = useState<'disallow_multiple' | 'allow_all_unmodeled'>(
    'disallow_multiple'
  )

  const [optResult, setOptResult] = useState<BudgetOptimizationResult | null>(null)
  const [optError, setOptError] = useState<ApiError | Error | null>(null)
  const [optLoading, setOptLoading] = useState(false)

  // Stage preset sliders (backend /api/simulate/scenario)
  const [solarOffsetPct, setSolarOffsetPct] = useState<number>(0)
  const [scrapBlendPct, setScrapBlendPct] = useState<number>(0)
  const [thermalTuningPct, setThermalTuningPct] = useState<number>(0)
  const [simResult, setSimResult] = useState<SimulationResult | null>(null)
  const [simError, setSimError] = useState<ApiError | Error | null>(null)
  const [simLoading, setSimLoading] = useState(false)

  // Saved Scenarios CRUD
  const [savedScenarios, setSavedScenarios] = useState<SavedScenario[]>([])
  const [scenarioName, setScenarioName] = useState('')
  const [savingScenario, setSavingScenario] = useState(false)
  const [loadingScenarioId, setLoadingScenarioId] = useState<string | null>(null)
  const [restoredMeta, setRestoredMeta] = useState<RestoredScenarioBanner | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<SavedScenario | null>(null)
  const [compareIds, setCompareIds] = useState<string[]>([])
  const [reloadNonce, setReloadNonce] = useState(0)

  useEffect(() => {
    if (budgetInr !== undefined) setBudget(budgetInr)
  }, [budgetInr])

  useEffect(() => {
    setTariff(tariffInr ?? (isDemo ? 8 : 0))
  }, [tariffInr, isDemo])

  const effectiveBudget = planningMode === 'zero_investment' ? 0 : Math.max(0, budget)

  useEffect(() => {
    if (isRestrictedPlanning || !orgId || !(tariff > 0)) {
      setOptResult(null)
      setOptError(null)
      setOptLoading(false)
      return
    }
    const controller = new AbortController()
    setOptLoading(true)
    setOptError(null)
    const parsedDt = parseNumberIN(maxDowntimeHours)
    const parsedLt = parseNumberIN(maxLeadTimeDays)
    const parsedPb = parseNumberIN(maxPaybackMonths)

    optimizeUpgrades(
      {
        facility_id: facilityId || null,
        period_id: periodId || null,
        planning_mode: planningMode,
        budget_inr: effectiveBudget,
        tariff_inr_per_kwh: Math.max(0, tariff),
        objective,
        carbon_weight: carbonWeight,
        lifetime_years: lifetimeYears > 0 ? lifetimeYears : 10,
        discount_rate_pct: discountRatePct,
        baseline_annual_kwh: baselineAnnualKwh ?? null,
        electricity_factor_kg_per_kwh: electricityFactor ?? null,
        max_downtime_hours: parsedDt !== null && parsedDt >= 0 ? parsedDt : null,
        max_lead_time_days: parsedLt !== null && parsedLt >= 0 ? Math.round(parsedLt) : null,
        max_deadline_date: maxDeadlineDate || null,
        max_payback_months: parsedPb !== null && parsedPb >= 0 ? parsedPb : null,
        max_production_impact: maxProductionImpact === '__none__' ? null : maxProductionImpact,
        overlap_mode: overlapMode,
        language: lang,
      },
      { signal: controller.signal }
    )
      .then((res) => setOptResult(res))
      .catch((err) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setOptError(err instanceof Error ? err : new Error('Optimization failed'))
      })
      .finally(() => {
        if (!controller.signal.aborted) setOptLoading(false)
      })
    return () => controller.abort()
  }, [
    orgId,
    facilityId,
    periodId,
    planningMode,
    effectiveBudget,
    tariff,
    objective,
    carbonWeight,
    lifetimeYears,
    discountRatePct,
    baselineAnnualKwh,
    electricityFactor,
    maxDowntimeHours,
    maxLeadTimeDays,
    maxDeadlineDate,
    maxPaybackMonths,
    maxProductionImpact,
    overlapMode,
    lang,
    isRestrictedPlanning,
    reloadNonce,
  ])

  useEffect(() => {
    if (isBuyer || !auditInput) {
      setSimResult(null)
      return
    }
    const controller = new AbortController()
    setSimLoading(true)
    setSimError(null)
    simulateScenario(
      {
        audit_input: auditInput,
        active_intervention_ids: activeInterventionIds,
        solar_offset_pct: solarOffsetPct,
        scrap_blend_pct: scrapBlendPct,
        thermal_tuning_pct: thermalTuningPct,
        grid_region: auditInput.grid_region,
        electricity_factor_kg_per_kwh: electricityFactor ?? null,
      },
      { signal: controller.signal }
    )
      .then((res) => setSimResult(res))
      .catch((err) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setSimError(err instanceof Error ? err : new Error('Simulation failed'))
      })
      .finally(() => {
        if (!controller.signal.aborted) setSimLoading(false)
      })
    return () => controller.abort()
  }, [
    auditInput,
    activeInterventionIds,
    solarOffsetPct,
    scrapBlendPct,
    thermalTuningPct,
    electricityFactor,
    isBuyer,
    reloadNonce,
  ])

  useEffect(() => {
    if (isRestrictedPlanning || !orgId) {
      return
    }
    const controller = new AbortController()
    listScenarios(facilityId, { signal: controller.signal })
      .then((res) => setSavedScenarios(res))
      .catch(() => {
        if (!controller.signal.aborted) setSavedScenarios([])
      })
    return () => controller.abort()
  }, [orgId, facilityId, isRestrictedPlanning, reloadNonce])

  const handleSaveScenario = async () => {
    if (!orgId || !scenarioName.trim()) {
      toast.error(
        lang === 'hi'
          ? 'सहेजने से पहले परिदृश्य का नाम दर्ज करें।'
          : 'Enter a scenario name before saving.'
      )
      return
    }
    if (!(tariff > 0)) {
      toast.error(
        lang === 'hi'
          ? 'सहेजने से पहले धनात्मक बिजली टैरिफ़ (₹/kWh) दर्ज करें।'
          : 'Enter a positive electricity tariff (₹/kWh) before saving.'
      )
      return
    }
    const parsedDt = parseNumberIN(maxDowntimeHours)
    const parsedLt = parseNumberIN(maxLeadTimeDays)
    const parsedPb = parseNumberIN(maxPaybackMonths)
    const constraintsObj: Record<string, unknown> = {
      max_downtime_hours: parsedDt !== null && parsedDt >= 0 ? parsedDt : null,
      max_lead_time_days: parsedLt !== null && parsedLt >= 0 ? Math.round(parsedLt) : null,
      max_deadline_date: maxDeadlineDate || null,
      max_payback_months: parsedPb !== null && parsedPb >= 0 ? parsedPb : null,
      max_production_impact: maxProductionImpact === '__none__' ? null : maxProductionImpact,
      overlap_mode: overlapMode,
    }
    const evVersionsPayload =
      evidenceVersions ??
      (electricityFactor !== undefined
        ? { electricity_factor_kg_per_kwh: electricityFactor }
        : null)

    setSavingScenario(true)
    try {
      const created = await createScenario({
        facility_id: facilityId || null,
        period_id: periodId || null,
        name: scenarioName.trim(),
        target_tco2e_reduction: null,
        baseline_snapshot_id: baselineSnapshotId ?? null,
        solver_status: optResult?.solver_status ?? null,
        is_globally_optimal: optResult ? optResult.is_globally_optimal : null,
        constraints_json: constraintsObj,
        evidence_versions_json: evVersionsPayload,
        selected_option_ids: optResult?.selected_option_ids ?? [],
        parameters_json: {
          planning_mode: planningMode,
          budget_inr: effectiveBudget,
          tariff_inr_per_kwh: tariff,
          objective,
          carbon_weight: carbonWeight,
          lifetime_years: lifetimeYears,
          discount_rate_pct: discountRatePct,
          electricity_factor_kg_per_kwh: electricityFactor ?? null,
          baseline_annual_kwh: baselineAnnualKwh ?? null,
          solar_offset_pct: solarOffsetPct,
          scrap_blend_pct: scrapBlendPct,
          thermal_tuning_pct: thermalTuningPct,
          active_intervention_ids: activeInterventionIds,
          selected_option_ids: optResult?.selected_option_ids ?? [],
          constraints: constraintsObj,
        },
        results_json: {
          is_projected: true,
          solver_status: optResult?.solver_status ?? null,
          is_globally_optimal: optResult?.is_globally_optimal ?? null,
          verifier_passed: optResult?.verifier_passed ?? null,
          runtime_ms: optResult?.runtime_ms ?? null,
          nodes_explored: optResult?.nodes_explored ?? null,
          selected_titles: optResult?.portfolio.selected_titles ?? [],
          portfolio_upfront_inr:
            optResult?.portfolio.total_upfront_inr ?? simResult?.total_capex_inr ?? null,
          portfolio_annual_savings_inr:
            optResult?.portfolio.total_annual_net_savings_inr ??
            simResult?.total_annual_savings_inr ??
            null,
          portfolio_avoided_tco2e:
            optResult?.portfolio.total_annual_avoided_tco2e ??
            simResult?.total_co2_saved_tonnes ??
            null,
          blended_payback_months:
            optResult?.portfolio.blended_payback_months ??
            optResult?.portfolio.combined_payback_months ??
            null,
          simulated_co2e_tonnes: simResult?.simulated_co2e_tonnes ?? null,
          baseline_co2e_tonnes:
            simResult?.baseline_co2e_tonnes ?? auditResult?.total_emissions_co2e_tonnes ?? null,
        },
      })
      setSavedScenarios((prev) => [created, ...prev])
      setScenarioName('')
      toast.success(
        lang === 'hi'
          ? 'पूरा परिदृश्य अनुमानित (projected) के रूप में सहेजा गया।'
          : 'Complete scenario saved as projected.'
      )
    } catch (err) {
      toast.error(
        err instanceof Error
          ? err.message
          : lang === 'hi'
            ? 'परिदृश्य सहेजा नहीं जा सका।'
            : 'Could not save scenario.'
      )
    } finally {
      setSavingScenario(false)
    }
  }

  const handleLoadScenario = async (rowScenario: SavedScenario) => {
    setLoadingScenarioId(rowScenario.id)
    let sc = rowScenario
    try {
      sc = await getScenario(rowScenario.id)
    } catch {
      // Fall back to list item snapshot if single fetch fails
    } finally {
      setLoadingScenarioId(null)
    }

    const p = sc.parameters_json || {}
    const c = (sc.constraints_json ||
      (p.constraints && typeof p.constraints === 'object' ? p.constraints : {}) ||
      {}) as Record<string, unknown>

    const modeRaw = String(sc.planning_mode ?? p.planning_mode ?? '')
    const restoredBudget =
      typeof p.budget_inr === 'number'
        ? p.budget_inr
        : typeof sc.budget_inr === 'number'
          ? sc.budget_inr
          : 0
    if (modeRaw === 'zero_investment') {
      setPlanningMode('zero_investment')
      setBudget(0)
    } else {
      setPlanningMode('fixed_budget')
      setBudget(Math.max(0, restoredBudget))
    }

    const restoredTariff =
      typeof p.tariff_inr_per_kwh === 'number'
        ? p.tariff_inr_per_kwh
        : typeof sc.tariff_inr_per_kwh === 'number'
          ? sc.tariff_inr_per_kwh
          : null
    if (restoredTariff !== null && restoredTariff > 0) setTariff(restoredTariff)

    const objRaw = String(sc.objective ?? p.objective ?? '')
    if (
      objRaw === 'shortest_payback' ||
      objRaw === 'max_net_savings' ||
      objRaw === 'max_avoided_emissions' ||
      objRaw === 'max_npv' ||
      objRaw === 'balanced_cost_carbon'
    ) {
      setObjective(objRaw as OptimizationObjective)
    }
    if (typeof p.carbon_weight === 'number' && p.carbon_weight >= 0 && p.carbon_weight <= 1) {
      setCarbonWeight(p.carbon_weight)
    }
    if (typeof p.lifetime_years === 'number' && p.lifetime_years > 0) {
      setLifetimeYears(p.lifetime_years)
    }
    if (typeof p.discount_rate_pct === 'number' && p.discount_rate_pct >= 0) {
      setDiscountRatePct(p.discount_rate_pct)
    }

    // Restore constraint limits
    setMaxDowntimeHours(
      c.max_downtime_hours !== null && c.max_downtime_hours !== undefined
        ? String(c.max_downtime_hours)
        : ''
    )
    setMaxLeadTimeDays(
      c.max_lead_time_days !== null && c.max_lead_time_days !== undefined
        ? String(c.max_lead_time_days)
        : ''
    )
    setMaxDeadlineDate(typeof c.max_deadline_date === 'string' ? c.max_deadline_date : '')
    setMaxPaybackMonths(
      c.max_payback_months !== null && c.max_payback_months !== undefined
        ? String(c.max_payback_months)
        : ''
    )
    setMaxProductionImpact(
      typeof c.max_production_impact === 'string' && c.max_production_impact
        ? c.max_production_impact
        : '__none__'
    )
    if (c.overlap_mode === 'allow_all_unmodeled' || c.overlap_mode === 'disallow_multiple') {
      setOverlapMode(c.overlap_mode)
    }

    if (typeof p.solar_offset_pct === 'number') setSolarOffsetPct(p.solar_offset_pct)
    if (typeof p.scrap_blend_pct === 'number') setScrapBlendPct(p.scrap_blend_pct)
    if (typeof p.thermal_tuning_pct === 'number') setThermalTuningPct(p.thermal_tuning_pct)
    if (Array.isArray(p.active_intervention_ids) && onSetActiveInterventions) {
      onSetActiveInterventions(p.active_intervention_ids.map((item) => String(item)))
    }

    setRestoredMeta({
      name: sc.name,
      solver_status: sc.solver_status ?? (typeof sc.results_json?.solver_status === 'string' ? sc.results_json.solver_status : null),
      is_globally_optimal:
        sc.is_globally_optimal !== undefined && sc.is_globally_optimal !== null
          ? sc.is_globally_optimal
          : typeof sc.results_json?.is_globally_optimal === 'boolean'
            ? sc.results_json.is_globally_optimal
            : null,
      baseline_snapshot_id: sc.baseline_snapshot_id ?? null,
      evidence_versions: sc.evidence_versions_json ?? null,
      constraints: Object.keys(c).length > 0 ? c : null,
      selected_option_ids: Array.isArray(sc.selected_option_ids) ? sc.selected_option_ids : [],
    })
    toast.success(lang === 'hi' ? `"${sc.name}" लोड किया गया।` : `Loaded "${sc.name}".`)
  }

  const handleDeleteScenario = async () => {
    if (!deleteTarget) return
    try {
      await deleteScenario(deleteTarget.id)
      setSavedScenarios((prev) => prev.filter((s) => s.id !== deleteTarget.id))
      setCompareIds((prev) => prev.filter((id) => id !== deleteTarget.id))
      if (restoredMeta?.name === deleteTarget.name) setRestoredMeta(null)
      setDeleteTarget(null)
      toast.success(lang === 'hi' ? 'परिदृश्य हटाया गया।' : 'Scenario deleted.')
    } catch (err) {
      toast.error(
        err instanceof Error
          ? err.message
          : lang === 'hi'
            ? 'परिदृश्य हटाया नहीं जा सका।'
            : 'Failed to delete scenario.'
      )
    }
  }

  const toggleCompare = (id: string) => {
    setCompareIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id].slice(-4)
    )
  }

  if (isBuyer) {
    return <ErrorState kind="permission" message={t('errors.forbidden')} />
  }

  const baselineMonthlyT =
    simResult?.baseline_co2e_tonnes ?? auditResult?.total_emissions_co2e_tonnes ?? null
  const proposedMonthlyT = simResult?.simulated_co2e_tonnes ?? null
  const chartData =
    baselineMonthlyT !== null && proposedMonthlyT !== null
      ? [
          { label: t('simulator.baseline'), tco2e: baselineMonthlyT },
          { label: t('simulator.proposed'), tco2e: proposedMonthlyT },
        ]
      : []

  const comparedScenarios = savedScenarios.filter((s) => compareIds.includes(s.id))
  const sliderMax = Math.max(500000, Math.ceil(effectiveBudget / 50000) * 50000)

  return (
    <div className="space-y-5 min-w-0">
      <Card>
        <CardHeader className="pb-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <CardTitle className="flex items-center gap-2 text-lg">
                  <Sliders className="h-4 w-4 text-primary" aria-hidden="true" />
                  {t('simulator.title')}
                </CardTitle>
                <StatusBadge status="projected" />
                {isDemo || optResult?.is_demo ? <StatusBadge status="illustrative" /> : null}
              </div>
              <CardDescription>{t('simulator.subtitle')}</CardDescription>
            </div>
            <Button
              size="sm"
              variant="outline"
              onClick={() => {
                setSolarOffsetPct(0)
                setScrapBlendPct(0)
                setThermalTuningPct(0)
                setMaxDowntimeHours('')
                setMaxLeadTimeDays('')
                setMaxDeadlineDate('')
                setMaxPaybackMonths('')
                setMaxProductionImpact('__none__')
                setOverlapMode('disallow_multiple')
                setRestoredMeta(null)
              }}
            >
              <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
              {t('common.reset')}
            </Button>
          </div>
        </CardHeader>
      </Card>

      {/* Restored Scenario Metadata Banner */}
      {restoredMeta ? (
        <Card className="border-primary/40 bg-accent/20">
          <CardContent className="p-4 space-y-2 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-semibold text-foreground">{restoredMeta.name}</span>
                {restoredMeta.solver_status ? (
                  <StatusBadge
                    status={restoredMeta.solver_status}
                    label={getSolverStatusLabel(
                      restoredMeta.solver_status,
                      restoredMeta.is_globally_optimal,
                      t
                    )}
                  />
                ) : null}
                {restoredMeta.is_globally_optimal === true ? (
                  <Badge variant="success">{t('planning.solverOptimal')}</Badge>
                ) : restoredMeta.is_globally_optimal === false ? (
                  <Badge variant="warning">
                    {lang === 'hi' ? 'गैर-इष्टतम / फ़ॉलबैक' : 'Non-optimal / fallback'}
                  </Badge>
                ) : null}
              </div>
              <Button size="sm" variant="ghost" onClick={() => setRestoredMeta(null)}>
                {t('common.close')}
              </Button>
            </div>
            <p className="text-muted-foreground">{t('simulator.restoreNotice')}</p>
            <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-muted-foreground">
              <span>
                {t('simulator.baselineSnapshot')}:{' '}
                <strong className="font-mono text-foreground">
                  {restoredMeta.baseline_snapshot_id || '—'}
                </strong>
              </span>
              <span>
                {lang === 'hi' ? 'चयनित विकल्प' : 'Selected options'}:{' '}
                <strong className="tabular-nums text-foreground">
                  {restoredMeta.selected_option_ids.length}
                </strong>
              </span>
              {restoredMeta.evidence_versions ? (
                <span>
                  {t('simulator.evidenceVersions')}:{' '}
                  <strong className="font-mono text-foreground">
                    {Array.isArray(restoredMeta.evidence_versions)
                      ? restoredMeta.evidence_versions.join(', ') || '—'
                      : JSON.stringify(restoredMeta.evidence_versions)}
                  </strong>
                </span>
              ) : null}
            </div>
          </CardContent>
        </Card>
      ) : null}

      {/* Budget, Mode & Tariff Sensitivity Controls */}
      {orgId && !isRestrictedPlanning ? (
        <Card>
          <CardHeader className="pb-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle className="text-base">
                  {lang === 'hi'
                    ? 'बजट और टैरिफ़ संवेदनशीलता'
                    : 'Budget & Tariff Sensitivity'}
                </CardTitle>
                <CardDescription>{t('disclaimers.projectedVsMeasured')}</CardDescription>
              </div>
              <div
                className="inline-flex rounded-lg border border-border bg-muted p-0.5"
                role="group"
                aria-label={t('simulator.planningMode')}
              >
                <button
                  type="button"
                  onClick={() => setPlanningMode('zero_investment')}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                    planningMode === 'zero_investment'
                      ? 'bg-card text-foreground shadow-sm'
                      : 'text-muted-foreground hover:text-foreground'
                  }`}
                >
                  {t('planning.modeZeroInvestment')}
                </button>
                <button
                  type="button"
                  onClick={() => setPlanningMode('fixed_budget')}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                    planningMode === 'fixed_budget'
                      ? 'bg-card text-foreground shadow-sm'
                      : 'text-muted-foreground hover:text-foreground'
                  }`}
                >
                  {t('planning.modeFixedBudget')}
                </button>
              </div>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
              <div className="space-y-2">
                <div className="flex justify-between text-xs">
                  <Label htmlFor="sim-budget">{t('planning.budgetLabel')}</Label>
                  <span className="tabular-nums font-semibold">{formatINR(effectiveBudget)}</span>
                </div>
                <Input
                  id="sim-budget"
                  type="number"
                  min={0}
                  step={1000}
                  disabled={planningMode === 'zero_investment'}
                  value={effectiveBudget}
                  onChange={(e) => setBudget(Math.max(0, parseNumberIN(e.target.value) ?? 0))}
                  className="tabular-nums"
                />
                <Slider
                  value={[Math.min(effectiveBudget, sliderMax)]}
                  min={0}
                  max={sliderMax}
                  step={5000}
                  disabled={planningMode === 'zero_investment'}
                  onValueChange={([v]) => setBudget(v)}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="sim-tariff" className="text-xs">
                  {t('planning.tariffLabel')}
                </Label>
                <Input
                  id="sim-tariff"
                  type="number"
                  min={0}
                  step={0.1}
                  value={tariff}
                  onChange={(e) => setTariff(Math.max(0, parseNumberIN(e.target.value) ?? 0))}
                  aria-describedby={tariff > 0 ? undefined : 'sim-tariff-help'}
                  className="tabular-nums"
                />
                <Slider
                  value={[Math.min(20, Math.max(0, tariff))]}
                  min={0}
                  max={20}
                  step={0.25}
                  aria-label={t('planning.tariffLabel')}
                  onValueChange={([v]) => setTariff(v)}
                />
                {tariff <= 0 ? (
                  <p id="sim-tariff-help" className="text-[11px] text-muted-foreground">
                    {t('planning.enterTariff')}
                  </p>
                ) : null}
              </div>
              <div className="space-y-2">
                <Label htmlFor="sim-obj" className="text-xs">{t('planning.objectiveLabel')}</Label>
                <Select value={objective} onValueChange={(v) => setObjective(v as OptimizationObjective)}>
                  <SelectTrigger id="sim-obj">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="shortest_payback">{t('planning.objShortestPayback')}</SelectItem>
                    <SelectItem value="max_net_savings">{t('planning.objMaxSavings')}</SelectItem>
                    <SelectItem value="max_avoided_emissions">{t('planning.objMaxEmissions')}</SelectItem>
                    <SelectItem value="max_npv">{t('planning.objMaxNpv')}</SelectItem>
                    <SelectItem value="balanced_cost_carbon">{t('planning.objBalanced')}</SelectItem>
                  </SelectContent>
                </Select>
                {objective === 'balanced_cost_carbon' ? (
                  <div className="space-y-1 pt-1">
                    <div className="flex justify-between text-[11px] tabular-nums">
                      <span>{t('simulator.carbonWeight')}</span>
                      <span className="font-semibold">{Math.round(carbonWeight * 100)}%</span>
                    </div>
                    <Slider
                      value={[carbonWeight]}
                      min={0}
                      max={1}
                      step={0.05}
                      onValueChange={([v]) => setCarbonWeight(v)}
                    />
                  </div>
                ) : null}
              </div>
            </div>

            <Collapsible open={constraintsOpen} onOpenChange={setConstraintsOpen}>
              <CollapsibleTrigger asChild>
                <Button type="button" variant="ghost" size="sm" className="px-2 text-xs">
                  {constraintsOpen ? (
                    <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
                  ) : (
                    <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  {t('planning.lifetimeYears')}, {t('planning.discountRate')} &amp; {t('simulator.constraintsSaved')}
                </Button>
              </CollapsibleTrigger>
              <CollapsibleContent className="pt-2">
                <div className="grid grid-cols-1 gap-3 rounded-lg border border-border bg-muted/30 p-3.5 sm:grid-cols-2 lg:grid-cols-4">
                  <div className="space-y-1">
                    <Label htmlFor="sim-life" className="text-xs">{t('planning.lifetimeYears')}</Label>
                    <Input
                      id="sim-life"
                      type="number"
                      min={1}
                      max={40}
                      value={lifetimeYears}
                      onChange={(e) => setLifetimeYears(Math.max(1, Number(e.target.value) || 10))}
                      className="tabular-nums"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sim-disc" className="text-xs">{t('planning.discountRate')}</Label>
                    <Input
                      id="sim-disc"
                      type="number"
                      min={0}
                      max={40}
                      step={0.5}
                      value={discountRatePct}
                      onChange={(e) => setDiscountRatePct(Math.max(0, Number(e.target.value) || 0))}
                      className="tabular-nums"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sim-dt" className="text-xs">
                      {lang === 'hi' ? 'अधिकतम डाउनटाइम (घंटे)' : 'Max downtime (hr)'}
                    </Label>
                    <Input
                      id="sim-dt"
                      type="number"
                      min={0}
                      value={maxDowntimeHours}
                      onChange={(e) => setMaxDowntimeHours(e.target.value)}
                      className="tabular-nums"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sim-lt" className="text-xs">
                      {lang === 'hi' ? 'अधिकतम लीड टाइम (दिन)' : 'Max lead time (days)'}
                    </Label>
                    <Input
                      id="sim-lt"
                      type="number"
                      min={0}
                      value={maxLeadTimeDays}
                      onChange={(e) => setMaxLeadTimeDays(e.target.value)}
                      className="tabular-nums"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sim-dl" className="text-xs">
                      {lang === 'hi' ? 'अधिकतम समयसीमा तिथि' : 'Max deadline date'}
                    </Label>
                    <Input
                      id="sim-dl"
                      type="date"
                      value={maxDeadlineDate}
                      onChange={(e) => setMaxDeadlineDate(e.target.value)}
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sim-pb" className="text-xs">{t('planning.paybackCeilingMonths')}</Label>
                    <Input
                      id="sim-pb"
                      type="number"
                      min={0}
                      value={maxPaybackMonths}
                      onChange={(e) => setMaxPaybackMonths(e.target.value)}
                      className="tabular-nums"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sim-imp" className="text-xs">
                      {lang === 'hi' ? 'अधिकतम उत्पादन प्रभाव' : 'Max production impact'}
                    </Label>
                    <Select value={maxProductionImpact} onValueChange={setMaxProductionImpact}>
                      <SelectTrigger id="sim-imp"><SelectValue /></SelectTrigger>
                      <SelectContent>
                        <SelectItem value="__none__">
                          {lang === 'hi' ? 'कोई सीमा नहीं' : 'No limit'}
                        </SelectItem>
                        <SelectItem value="none">{t('common.none')}</SelectItem>
                        <SelectItem value="low">{lang === 'hi' ? 'कम' : 'Low'}</SelectItem>
                        <SelectItem value="medium">{lang === 'hi' ? 'मध्यम' : 'Medium'}</SelectItem>
                        <SelectItem value="high">{lang === 'hi' ? 'उच्च' : 'High'}</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sim-ov" className="text-xs">
                      {lang === 'hi' ? 'ओवरलैप मोड' : 'Overlap mode'}
                    </Label>
                    <Select
                      value={overlapMode}
                      onValueChange={(v) => setOverlapMode(v as 'disallow_multiple' | 'allow_all_unmodeled')}
                    >
                      <SelectTrigger id="sim-ov"><SelectValue /></SelectTrigger>
                      <SelectContent>
                        <SelectItem value="disallow_multiple">
                          {lang === 'hi' ? 'एकाधिक पर रोक' : 'Disallow multiple'}
                        </SelectItem>
                        <SelectItem value="allow_all_unmodeled">
                          {lang === 'hi' ? 'सभी अमॉडलित की अनुमति' : 'Allow all unmodeled'}
                        </SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                </div>
              </CollapsibleContent>
            </Collapsible>

            {optError ? (
              <ErrorState
                kind={
                  optError instanceof ApiError && optError.isForbidden
                    ? 'permission'
                    : optError instanceof ApiError && (optError.isUnavailable || optError.isNetwork)
                      ? 'unavailable'
                      : 'generic'
                }
                message={optError.message}
                onRetry={() => setReloadNonce((n) => n + 1)}
              />
            ) : optLoading ? (
              <Skeleton className="h-24 w-full" />
            ) : optResult ? (
              <div className="space-y-3">
                <div className="flex flex-wrap items-center gap-1.5 text-xs">
                  <StatusBadge
                    status={optResult.solver_status}
                    label={getSolverStatusLabel(
                      optResult.solver_status,
                      optResult.is_globally_optimal,
                      t
                    )}
                  />
                  <Badge variant={optResult.verifier_passed ? 'success' : 'destructive'} className="gap-1">
                    <ShieldCheck className="h-3 w-3" aria-hidden="true" />
                    {optResult.verifier_passed
                      ? t('planning.verifiedBadge')
                      : t('planning.verificationFailed')}
                  </Badge>
                  <Badge variant="outline" className="tabular-nums gap-1 text-[10px]">
                    <Clock className="h-3 w-3" aria-hidden="true" />
                    {formatNumberIN(optResult.runtime_ms, 1)} ms
                  </Badge>
                  <Badge variant="outline" className="tabular-nums text-[10px]">
                    {optResult.nodes_explored} {lang === 'hi' ? 'खोज चरण' : 'nodes'}
                  </Badge>
                </div>

                <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
                  <div className="rounded-lg border border-border bg-muted/30 p-3">
                    <span className="text-xs text-muted-foreground block">
                      {lang === 'hi' ? 'चयनित पोर्टफोलियो' : 'Selected portfolio'}
                    </span>
                    <span className="text-sm font-semibold text-foreground break-words">
                      {optResult.portfolio.selected_titles.join(', ') ||
                        (lang === 'hi'
                          ? 'शर्तों के भीतर कोई योग्य विकल्प नहीं'
                          : 'None eligible within constraints')}
                    </span>
                  </div>
                  <div className="rounded-lg border border-border bg-muted/30 p-3">
                    <span className="text-xs text-muted-foreground block">{t('planning.upfrontCost')}</span>
                    <span className="text-lg font-bold tabular-nums">
                      {formatINR(optResult.portfolio.total_upfront_inr)}
                    </span>
                  </div>
                  <div className="rounded-lg border border-border bg-muted/30 p-3">
                    <span className="text-xs text-muted-foreground block">{t('planning.annualNetSavings')}</span>
                    <span className="text-lg font-bold tabular-nums text-primary">
                      {formatINR(optResult.portfolio.total_annual_net_savings_inr)}
                    </span>
                  </div>
                  <div className="rounded-lg border border-border bg-muted/30 p-3">
                    <span className="text-xs text-muted-foreground block">{t('planning.blendedPayback')}</span>
                    <span className="text-lg font-bold tabular-nums">
                      {(optResult.portfolio.blended_payback_months ??
                        optResult.portfolio.combined_payback_months) !== null &&
                      (optResult.portfolio.blended_payback_months ??
                        optResult.portfolio.combined_payback_months) !== undefined
                        ? `${formatNumberIN(
                            optResult.portfolio.blended_payback_months ??
                              optResult.portfolio.combined_payback_months,
                            1
                          )} ${t('planning.months')}`
                        : '—'}
                    </span>
                  </div>
                  <div className="rounded-lg border border-border bg-muted/30 p-3">
                    <span className="text-xs text-muted-foreground block">{t('planning.avoidedTco2e')}</span>
                    <span className="text-lg font-bold tabular-nums">
                      {optResult.portfolio.total_annual_avoided_tco2e !== null &&
                      optResult.portfolio.total_annual_avoided_tco2e !== undefined
                        ? formatTCO2e(optResult.portfolio.total_annual_avoided_tco2e, 2)
                        : lang === 'hi'
                          ? 'कारक लंबित'
                          : 'Pending factor'}
                    </span>
                  </div>
                </div>
                {optResult.ineligible_options.length > 0 ? (
                  <div className="rounded-lg border border-border bg-muted/20 p-3 text-xs space-y-1">
                    <span className="font-semibold text-foreground block">
                      {lang === 'hi' ? 'बहिष्कृत विकल्प' : 'Excluded options'} (
                      {optResult.ineligible_options.length})
                    </span>
                    <ul className="space-y-0.5 text-muted-foreground">
                      {optResult.ineligible_options.map((item) => (
                        <li key={item.option.id}>
                          <strong className="text-foreground">{item.option.title}:</strong>{' '}
                          {item.ineligible_reasons && item.ineligible_reasons.length > 0
                            ? item.ineligible_reasons.join('; ')
                            : item.exclusion_reason || t('planning.ineligible')}
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}
              </div>
            ) : null}
          </CardContent>
        </Card>
      ) : null}

      {/* Process-Stage What-If Sliders */}
      {auditInput ? (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-base">
                {lang === 'hi' ? 'प्रक्रिया-चरण समायोजन' : 'Process-Stage Adjustments'}
              </CardTitle>
              <CardDescription>
                {t('simulator.stageCalculationNote')}
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-5">
              <div className="space-y-2">
                <div className="flex justify-between text-xs">
                  <span>{t('simulator.solarOffset')}</span>
                  <span className="font-semibold tabular-nums">{solarOffsetPct}%</span>
                </div>
                <Slider value={[solarOffsetPct]} max={100} step={5} onValueChange={([v]) => setSolarOffsetPct(v)} />
              </div>
              <div className="space-y-2">
                <div className="flex justify-between text-xs">
                  <span>{t('simulator.scrapBlend')}</span>
                  <span className="font-semibold tabular-nums">{scrapBlendPct}%</span>
                </div>
                <Slider value={[scrapBlendPct]} max={50} step={5} onValueChange={([v]) => setScrapBlendPct(v)} />
              </div>
              <div className="space-y-2">
                <div className="flex justify-between text-xs">
                  <span>{t('simulator.thermalTuning')}</span>
                  <span className="font-semibold tabular-nums">{thermalTuningPct}%</span>
                </div>
                <Slider value={[thermalTuningPct]} max={30} step={5} onValueChange={([v]) => setThermalTuningPct(v)} />
              </div>

              {recommendations.length > 0 && onToggleIntervention ? (
                <div className="space-y-2 border-t border-border pt-3">
                  <span className="text-xs font-semibold text-muted-foreground">
                    {lang === 'hi' ? 'चरण अपग्रेड' : 'Stage Upgrades'}
                  </span>
                  {recommendations.map((rec) => {
                    const active = activeInterventionIds.includes(rec.id)
                    return (
                      <button
                        key={rec.id}
                        type="button"
                        onClick={() => onToggleIntervention(rec.id)}
                        className={`w-full flex items-center justify-between gap-2 rounded-lg border px-3 py-2 text-left text-xs transition-colors ${
                          active ? 'border-primary bg-accent/40' : 'border-border bg-card hover:bg-muted/40'
                        }`}
                      >
                        <span className="flex items-center gap-2 font-medium truncate">
                          {active ? <Check className="h-3.5 w-3.5 text-primary shrink-0" /> : null}
                          <span className="truncate">{rec.title}</span>
                        </span>
                        <span className="tabular-nums text-muted-foreground shrink-0">
                          {formatINR(rec.annual_opex_savings_inr)}/yr
                        </span>
                      </button>
                    )
                  })}
                </div>
              ) : null}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <div className="flex items-center justify-between gap-2">
                <CardTitle className="text-base">
                  {t('simulator.baseline')} vs {t('simulator.proposed')}
                </CardTitle>
                <StatusBadge status="projected" />
              </div>
            </CardHeader>
            <CardContent className="space-y-4">
              {simError ? (
                <ErrorState
                  kind={
                    simError instanceof ApiError && (simError.isUnavailable || simError.isNetwork)
                      ? 'unavailable'
                      : 'generic'
                  }
                  message={simError.message}
                  onRetry={() => setReloadNonce((n) => n + 1)}
                />
              ) : simLoading ? (
                <Skeleton className="h-56 w-full" />
              ) : simResult ? (
                <>
                  <div className="grid grid-cols-2 gap-3 text-xs">
                    <div className="rounded-lg border border-border bg-muted/30 p-3">
                      <span className="text-muted-foreground block">
                        {lang === 'hi' ? 'कटौती' : 'Reduction'}
                      </span>
                      <span className="text-xl font-bold tabular-nums text-primary">
                        -{formatNumberIN(simResult.reduction_percentage, 1)}%
                      </span>
                    </div>
                    <div className="rounded-lg border border-border bg-muted/30 p-3">
                      <span className="text-muted-foreground block">
                        {t('planning.blendedPayback')}
                      </span>
                      <span className="text-xl font-bold tabular-nums">
                        {simResult.overall_payback_months !== null
                          ? `${formatNumberIN(simResult.overall_payback_months, 1)} ${t('planning.months')}`
                          : '—'}
                      </span>
                    </div>
                    <div className="rounded-lg border border-border bg-muted/30 p-3">
                      <span className="text-muted-foreground block">
                        {t('planning.upfrontCost')}
                      </span>
                      <span className="text-base font-bold tabular-nums">
                        {formatINR(simResult.total_capex_inr)}
                      </span>
                    </div>
                    <div className="rounded-lg border border-border bg-muted/30 p-3">
                      <span className="text-muted-foreground block">
                        {t('planning.annualNetSavings')}
                      </span>
                      <span className="text-base font-bold tabular-nums">
                        {formatINR(simResult.total_annual_savings_inr)}
                      </span>
                    </div>
                  </div>
                  {chartData.length > 0 ? (
                    <div className="h-44 w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={chartData} margin={{ top: 8, right: 16, left: 4, bottom: 8 }}>
                          <CartesianGrid stroke="hsl(var(--border))" strokeDasharray="3 3" vertical={false} />
                          <XAxis dataKey="label" tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }} />
                          <YAxis tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }} unit=" t" />
                          <Tooltip formatter={(val: unknown) => [formatTCO2e(Number(val), 2), 'tCO₂e/mo']} />
                          <Bar dataKey="tco2e" fill="hsl(var(--chart-1))" radius={[4, 4, 0, 0]} maxBarSize={56} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  ) : null}
                  {simResult.electricity_factor_used ? (
                    <p className="text-xs text-muted-foreground tabular-nums">
                      {lang === 'hi'
                        ? 'प्रयुक्त बिजली कारक'
                        : 'Electricity factor used'}
                      : {simResult.electricity_factor_used} kg CO₂e/kWh
                    </p>
                  ) : null}
                </>
              ) : null}
            </CardContent>
          </Card>
        </div>
      ) : null}

      {/* Named Saved Scenarios CRUD */}
      {orgId && !isRestrictedPlanning ? (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-base">{t('simulator.savedScenarios')}</CardTitle>
            <CardDescription>
              {lang === 'hi'
                ? 'पुनर्स्थापना या साथ-साथ तुलना के लिए पूर्ण पैरामीटर, शर्तें, सॉल्वर स्थिति और साक्ष्य मेटाडेटा सहेजें।'
                : 'Save complete parameter sets, constraints, solver status, and evidence metadata to restore or compare side-by-side.'}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {canEdit ? (
              <div className="flex flex-col gap-2 sm:flex-row">
                <Input
                  value={scenarioName}
                  onChange={(e) => setScenarioName(e.target.value)}
                  placeholder={
                    lang === 'hi'
                      ? 'परिदृश्य नाम (जैसे शून्य-निवेश जाँच या ₹9.50 टैरिफ़)'
                      : 'Scenario name (e.g. Zero-capex check or ₹9.50 stress test)'
                  }
                />
                <Button
                  size="sm"
                  disabled={savingScenario || !scenarioName.trim() || !(tariff > 0)}
                  onClick={handleSaveScenario}
                  className="shrink-0"
                >
                  <Save className="h-3.5 w-3.5" aria-hidden="true" />
                  {t('simulator.saveScenario')}
                </Button>
              </div>
            ) : null}

            {savedScenarios.length > 0 ? (
              <div className="overflow-x-auto">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>{lang === 'hi' ? 'तुलना' : 'Compare'}</TableHead>
                      <TableHead>{lang === 'hi' ? 'नाम' : 'Name'}</TableHead>
                      <TableHead>{t('simulator.solverStatus')}</TableHead>
                      <TableHead className="text-right">{lang === 'hi' ? 'बजट' : 'Budget'}</TableHead>
                      <TableHead className="text-right">{lang === 'hi' ? 'टैरिफ़' : 'Tariff'}</TableHead>
                      <TableHead className="text-right">{t('planning.avoidedTco2e')}</TableHead>
                      <TableHead className="text-right">{t('common.actions')}</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {savedScenarios.map((sc) => {
                      const p = sc.parameters_json || {}
                      const r = sc.results_json || {}
                      const checked = compareIds.includes(sc.id)
                      const statusVal =
                        sc.solver_status ??
                        (typeof r.solver_status === 'string' ? r.solver_status : null)
                      const optVal =
                        sc.is_globally_optimal !== undefined && sc.is_globally_optimal !== null
                          ? sc.is_globally_optimal
                          : typeof r.is_globally_optimal === 'boolean'
                            ? r.is_globally_optimal
                            : null
                      const budgetVal =
                        typeof p.budget_inr === 'number'
                          ? p.budget_inr
                          : typeof sc.budget_inr === 'number'
                            ? sc.budget_inr
                            : undefined
                      const tariffVal =
                        typeof p.tariff_inr_per_kwh === 'number'
                          ? p.tariff_inr_per_kwh
                          : typeof sc.tariff_inr_per_kwh === 'number'
                            ? sc.tariff_inr_per_kwh
                            : undefined
                      return (
                        <TableRow key={sc.id}>
                          <TableCell>
                            <Button
                              size="sm"
                              variant={checked ? 'default' : 'outline'}
                              onClick={() => toggleCompare(sc.id)}
                            >
                              {checked
                                ? lang === 'hi'
                                  ? 'चयनित'
                                  : 'Selected'
                                : lang === 'hi'
                                  ? 'तुलना'
                                  : 'Compare'}
                            </Button>
                          </TableCell>
                          <TableCell className="font-medium whitespace-nowrap">
                            <div>{sc.name}</div>
                            {sc.planning_mode || p.planning_mode ? (
                              <span className="text-[10px] text-muted-foreground">
                                {String(sc.planning_mode || p.planning_mode).replace(/_/g, ' ')}
                              </span>
                            ) : null}
                          </TableCell>
                          <TableCell>
                            {statusVal ? (
                              <StatusBadge
                                status={statusVal}
                                label={getSolverStatusLabel(statusVal, optVal, t)}
                              />
                            ) : (
                              <StatusBadge status="projected" />
                            )}
                          </TableCell>
                          <TableCell className="text-right tabular-nums whitespace-nowrap">
                            {formatINR(budgetVal)}
                          </TableCell>
                          <TableCell className="text-right tabular-nums whitespace-nowrap">
                            {typeof tariffVal === 'number'
                              ? `₹${formatNumberIN(tariffVal, 2)}`
                              : '—'}
                          </TableCell>
                          <TableCell className="text-right tabular-nums">
                            {formatNumberIN(r.portfolio_avoided_tco2e as number | undefined, 2)}
                          </TableCell>
                          <TableCell className="text-right whitespace-nowrap">
                            <div className="inline-flex gap-1">
                              <Button
                                size="sm"
                                variant="ghost"
                                disabled={loadingScenarioId === sc.id}
                                onClick={() => handleLoadScenario(sc)}
                              >
                                {t('simulator.loadScenario')}
                              </Button>
                              {canEdit ? (
                                <Button
                                  size="icon"
                                  variant="ghost"
                                  aria-label={t('common.delete')}
                                  onClick={() => setDeleteTarget(sc)}
                                >
                                  <Trash2 className="h-3.5 w-3.5 text-destructive" aria-hidden="true" />
                                </Button>
                              ) : null}
                            </div>
                          </TableCell>
                        </TableRow>
                      )
                    })}
                  </TableBody>
                </Table>
              </div>
            ) : (
              <p className="text-xs text-muted-foreground">
                {lang === 'hi' ? 'अभी कोई सहेजा गया परिदृश्य नहीं है।' : 'No saved scenarios yet.'}
              </p>
            )}

            {comparedScenarios.length >= 2 ? (
              <div className="rounded-lg border border-border bg-muted/20 p-3 space-y-2">
                <div className="flex flex-wrap items-center gap-2 text-xs font-semibold text-foreground">
                  <Badge variant="info">{t('simulator.compareScenarios')}</Badge>
                  <span className="text-muted-foreground">
                    {lang === 'hi' ? 'सभी मान अनुमानित हैं' : 'All values projected'}
                  </span>
                </div>
                <div className="overflow-x-auto">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>{lang === 'hi' ? 'मीट्रिक' : 'Metric'}</TableHead>
                        {comparedScenarios.map((sc) => (
                          <TableHead key={sc.id} className="text-right">{sc.name}</TableHead>
                        ))}
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      <TableRow>
                        <TableCell>{t('simulator.solverStatus')}</TableCell>
                        {comparedScenarios.map((sc) => {
                          const sVal =
                            sc.solver_status ??
                            (typeof sc.results_json?.solver_status === 'string'
                              ? sc.results_json.solver_status
                              : null)
                          return (
                            <TableCell key={sc.id} className="text-right">
                              {sVal ? (
                                <StatusBadge
                                  status={sVal}
                                  label={getSolverStatusLabel(sVal, sc.is_globally_optimal, t)}
                                />
                              ) : (
                                '—'
                              )}
                            </TableCell>
                          )
                        })}
                      </TableRow>
                      <TableRow>
                        <TableCell>{t('planning.upfrontCost')}</TableCell>
                        {comparedScenarios.map((sc) => (
                          <TableCell key={sc.id} className="text-right tabular-nums">
                            {formatINR(sc.results_json?.portfolio_upfront_inr as number | undefined)}
                          </TableCell>
                        ))}
                      </TableRow>
                      <TableRow>
                        <TableCell>{t('planning.annualNetSavings')}</TableCell>
                        {comparedScenarios.map((sc) => (
                          <TableCell key={sc.id} className="text-right tabular-nums">
                            {formatINR(sc.results_json?.portfolio_annual_savings_inr as number | undefined)}
                          </TableCell>
                        ))}
                      </TableRow>
                      <TableRow>
                        <TableCell>{t('planning.avoidedTco2e')}</TableCell>
                        {comparedScenarios.map((sc) => (
                          <TableCell key={sc.id} className="text-right tabular-nums">
                            {formatNumberIN(sc.results_json?.portfolio_avoided_tco2e as number | undefined, 2)}
                          </TableCell>
                        ))}
                      </TableRow>
                    </TableBody>
                  </Table>
                </div>
              </div>
            ) : null}
          </CardContent>
        </Card>
      ) : null}

      <AlertDialog open={Boolean(deleteTarget)} onOpenChange={(o) => !o && setDeleteTarget(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              {lang === 'hi' ? 'सहेजा गया परिदृश्य हटाएँ?' : 'Delete saved scenario?'}
            </AlertDialogTitle>
            <AlertDialogDescription>
              {lang === 'hi'
                ? `"${deleteTarget?.name}" को स्थायी रूप से हटाएँ?`
                : `Delete "${deleteTarget?.name}" permanently?`}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>{t('common.cancel')}</AlertDialogCancel>
            <AlertDialogAction onClick={handleDeleteScenario}>{t('common.delete')}</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}
