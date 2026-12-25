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
import { Check, RotateCcw, Save, Sliders, Trash2 } from 'lucide-react'
import {
  ApiError,
  createScenario,
  deleteScenario,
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
  auditInput?: AuditInput | null
  auditResult?: AuditResult | null
  recommendations?: CircularIntervention[]
  activeInterventionIds?: string[]
  onToggleIntervention?: (id: string) => void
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
  auditInput,
  auditResult,
  recommendations = [],
  activeInterventionIds = [],
  onToggleIntervention,
}) => {
  const { t, lang } = useI18n()
  const isBuyer = role === 'buyer_reviewer'
  const isOwner = role === 'owner'
  const canEdit = isOwner
  const isRestrictedPlanning = isBuyer || (Boolean(role) && !isOwner)

  // Planning sensitivity (backend /api/planning/optimize)
  const [budget, setBudget] = useState<number>(budgetInr ?? (isDemo ? 100000 : 0))
  const [tariff, setTariff] = useState<number>(tariffInr ?? (isDemo ? 8 : 0))
  const [objective, setObjective] = useState<OptimizationObjective>('shortest_payback')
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
  const [deleteTarget, setDeleteTarget] = useState<SavedScenario | null>(null)
  const [compareIds, setCompareIds] = useState<string[]>([])
  const [reloadNonce, setReloadNonce] = useState(0)

  useEffect(() => {
    if (budgetInr !== undefined) setBudget(budgetInr)
  }, [budgetInr])

  useEffect(() => {
    if (tariffInr !== undefined) setTariff(tariffInr)
  }, [tariffInr])

  useEffect(() => {
    if (isRestrictedPlanning || !orgId || !(tariff > 0)) {
      setOptResult(null)
      setOptLoading(false)
      return
    }
    const controller = new AbortController()
    setOptLoading(true)
    setOptError(null)
    optimizeUpgrades(
      {
        facility_id: facilityId || null,
        period_id: periodId || null,
        budget_inr: Math.max(0, budget),
        tariff_inr_per_kwh: Math.max(0, tariff),
        objective,
        baseline_annual_kwh: baselineAnnualKwh ?? null,
        electricity_factor_kg_per_kwh: electricityFactor ?? null,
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
  }, [orgId, facilityId, periodId, budget, tariff, objective, baselineAnnualKwh, electricityFactor, lang, isRestrictedPlanning, reloadNonce])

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
  }, [auditInput, activeInterventionIds, solarOffsetPct, scrapBlendPct, thermalTuningPct, electricityFactor, isBuyer, reloadNonce])

  useEffect(() => {
    if (isRestrictedPlanning || !orgId || !(tariff > 0)) {
      setOptResult(null)
      setOptLoading(false)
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
      toast.error('Enter a scenario name before saving.')
      return
    }
    setSavingScenario(true)
    try {
      const created = await createScenario({
        facility_id: facilityId || null,
        name: scenarioName.trim(),
        parameters_json: {
          budget_inr: budget,
          tariff_inr_per_kwh: tariff,
          objective,
          solar_offset_pct: solarOffsetPct,
          scrap_blend_pct: scrapBlendPct,
          thermal_tuning_pct: thermalTuningPct,
          active_intervention_ids: activeInterventionIds,
        },
        results_json: {
          is_projected: true,
          portfolio_upfront_inr: optResult?.portfolio.total_upfront_inr ?? simResult?.total_capex_inr ?? null,
          portfolio_annual_savings_inr:
            optResult?.portfolio.total_annual_net_savings_inr ?? simResult?.total_annual_savings_inr ?? null,
          portfolio_avoided_tco2e:
            optResult?.portfolio.total_annual_avoided_tco2e ?? simResult?.total_co2_saved_tonnes ?? null,
          simulated_co2e_tonnes: simResult?.simulated_co2e_tonnes ?? null,
          baseline_co2e_tonnes: simResult?.baseline_co2e_tonnes ?? auditResult?.total_emissions_co2e_tonnes ?? null,
        },
      })
      setSavedScenarios((prev) => [created, ...prev])
      setScenarioName('')
      toast.success('Scenario saved as projected.')
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Could not save scenario.')
    } finally {
      setSavingScenario(false)
    }
  }

  const handleLoadScenario = (sc: SavedScenario) => {
    const p = sc.parameters_json || {}
    if (typeof p.budget_inr === 'number') setBudget(p.budget_inr)
    if (typeof p.tariff_inr_per_kwh === 'number') setTariff(p.tariff_inr_per_kwh)
    if (typeof p.objective === 'string') setObjective(p.objective as OptimizationObjective)
    if (typeof p.solar_offset_pct === 'number') setSolarOffsetPct(p.solar_offset_pct)
    if (typeof p.scrap_blend_pct === 'number') setScrapBlendPct(p.scrap_blend_pct)
    if (typeof p.thermal_tuning_pct === 'number') setThermalTuningPct(p.thermal_tuning_pct)
    toast.success(`Loaded "${sc.name}".`)
  }

  const handleDeleteScenario = async () => {
    if (!deleteTarget) return
    try {
      await deleteScenario(deleteTarget.id)
      setSavedScenarios((prev) => prev.filter((s) => s.id !== deleteTarget.id))
      setCompareIds((prev) => prev.filter((id) => id !== deleteTarget.id))
      setDeleteTarget(null)
      toast.success('Scenario deleted.')
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Failed to delete scenario.')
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

  const baselineMonthlyT = simResult?.baseline_co2e_tonnes ?? auditResult?.total_emissions_co2e_tonnes ?? null
  const proposedMonthlyT = simResult?.simulated_co2e_tonnes ?? null
  const chartData =
    baselineMonthlyT !== null && proposedMonthlyT !== null
      ? [
          { label: t('simulator.baseline'), tco2e: baselineMonthlyT },
          { label: t('simulator.proposed'), tco2e: proposedMonthlyT },
        ]
      : []

  const comparedScenarios = savedScenarios.filter((s) => compareIds.includes(s.id))
  const sliderMax = Math.max(500000, Math.ceil(budget / 50000) * 50000)

  return (
    <div className="space-y-5">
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
              }}
            >
              <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
              {t('common.reset')}
            </Button>
          </div>
        </CardHeader>
      </Card>

      {/* Budget & Tariff Sensitivity Controls */}
      {orgId && !isRestrictedPlanning ? (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-base">Budget & Tariff Sensitivity</CardTitle>
            <CardDescription>{t('disclaimers.projectedVsMeasured')}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
              <div className="space-y-2">
                <div className="flex justify-between text-xs">
                  <Label htmlFor="sim-budget">{t('planning.budgetLabel')}</Label>
                  <span className="tabular-nums font-semibold">{formatINR(budget)}</span>
                </div>
                <Input
                  id="sim-budget"
                  type="number"
                  min={0}
                  step={1000}
                  value={budget}
                  onChange={(e) => setBudget(Math.max(0, parseNumberIN(e.target.value) ?? 0))}
                  className="tabular-nums"
                />
                <Slider
                  value={[Math.min(budget, sliderMax)]}
                  min={0}
                  max={sliderMax}
                  step={5000}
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
                  className="tabular-nums"
                />
                <Slider
                  value={[Math.min(20, Math.max(0, tariff))]}
                  min={0}
                  max={20}
                  step={0.25}
                  onValueChange={([v]) => setTariff(v)}
                />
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
                  </SelectContent>
                </Select>
              </div>
            </div>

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
              <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                <div className="rounded-lg border border-border bg-muted/30 p-3">
                  <span className="text-xs text-muted-foreground block">Recommended (heuristic)</span>
                  <span className="text-sm font-semibold text-foreground">
                    {optResult.portfolio.selected_titles.join(', ') || 'None eligible within budget'}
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
                  <span className="text-xs text-muted-foreground block">{t('planning.avoidedTco2e')}</span>
                  <span className="text-lg font-bold tabular-nums">
                    {formatTCO2e(optResult.portfolio.total_annual_avoided_tco2e, 2)}
                  </span>
                </div>
              </div>
            ) : null}
          </CardContent>
        </Card>
      ) : null}

      {/* Process-Stage What-If Sliders (when preset/stage audit active) */}
      {auditInput ? (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-base">Process-Stage Adjustments</CardTitle>
              <CardDescription>
                Evaluated server-side via /api/simulate/scenario (no client-side mismatch math).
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
                  <span className="text-xs font-semibold text-muted-foreground">Stage Upgrades</span>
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
                  kind={simError instanceof ApiError && (simError.isUnavailable || simError.isNetwork) ? 'unavailable' : 'generic'}
                  message={simError.message}
                  onRetry={() => setReloadNonce((n) => n + 1)}
                />
              ) : simLoading ? (
                <Skeleton className="h-56 w-full" />
              ) : simResult ? (
                <>
                  <div className="grid grid-cols-2 gap-3 text-xs">
                    <div className="rounded-lg border border-border bg-muted/30 p-3">
                      <span className="text-muted-foreground block">Reduction</span>
                      <span className="text-xl font-bold tabular-nums text-primary">
                        -{formatNumberIN(simResult.reduction_percentage, 1)}%
                      </span>
                    </div>
                    <div className="rounded-lg border border-border bg-muted/30 p-3">
                      <span className="text-muted-foreground block">Blended payback</span>
                      <span className="text-xl font-bold tabular-nums">
                        {simResult.overall_payback_months !== null
                          ? `${formatNumberIN(simResult.overall_payback_months, 1)} mo`
                          : '—'}
                      </span>
                    </div>
                    <div className="rounded-lg border border-border bg-muted/30 p-3">
                      <span className="text-muted-foreground block">Upfront cost</span>
                      <span className="text-base font-bold tabular-nums">
                        {formatINR(simResult.total_capex_inr)}
                      </span>
                    </div>
                    <div className="rounded-lg border border-border bg-muted/30 p-3">
                      <span className="text-muted-foreground block">Annual savings</span>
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
                      Electricity factor used: {simResult.electricity_factor_used} kg CO₂e/kWh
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
              Save named parameter sets to compare projected scenarios side-by-side.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {canEdit ? (
              <div className="flex flex-col gap-2 sm:flex-row">
                <Input
                  value={scenarioName}
                  onChange={(e) => setScenarioName(e.target.value)}
                  placeholder="Scenario name (e.g. Tariff ₹9.50 stress test)"
                />
                <Button
                  size="sm"
                  disabled={savingScenario || !scenarioName.trim()}
                  onClick={handleSaveScenario}
                  className="shrink-0"
                >
                  <Save className="h-3.5 w-3.5" aria-hidden="true" />
                  {t('simulator.saveScenario')}
                </Button>
              </div>
            ) : null}

            {savedScenarios.length > 0 ? (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Compare</TableHead>
                    <TableHead>Name</TableHead>
                    <TableHead>Type</TableHead>
                    <TableHead className="text-right">Budget</TableHead>
                    <TableHead className="text-right">Tariff</TableHead>
                    <TableHead className="text-right">Avoided tCO₂e/yr</TableHead>
                    <TableHead className="text-right">{t('common.actions')}</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {savedScenarios.map((sc) => {
                    const p = sc.parameters_json || {}
                    const r = sc.results_json || {}
                    const checked = compareIds.includes(sc.id)
                    return (
                      <TableRow key={sc.id}>
                        <TableCell>
                          <Button
                            size="sm"
                            variant={checked ? 'default' : 'outline'}
                            onClick={() => toggleCompare(sc.id)}
                          >
                            {checked ? 'Selected' : 'Compare'}
                          </Button>
                        </TableCell>
                        <TableCell className="font-medium">{sc.name}</TableCell>
                        <TableCell><StatusBadge status="projected" /></TableCell>
                        <TableCell className="text-right tabular-nums">
                          {formatINR(p.budget_inr as number | undefined)}
                        </TableCell>
                        <TableCell className="text-right tabular-nums">
                          {typeof p.tariff_inr_per_kwh === 'number'
                            ? `₹${formatNumberIN(p.tariff_inr_per_kwh, 2)}`
                            : '—'}
                        </TableCell>
                        <TableCell className="text-right tabular-nums">
                          {formatNumberIN(r.portfolio_avoided_tco2e as number | undefined, 2)}
                        </TableCell>
                        <TableCell className="text-right">
                          <div className="inline-flex gap-1">
                            <Button size="sm" variant="ghost" onClick={() => handleLoadScenario(sc)}>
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
            ) : (
              <p className="text-xs text-muted-foreground">No saved scenarios yet.</p>
            )}

            {comparedScenarios.length >= 2 ? (
              <div className="rounded-lg border border-border bg-muted/20 p-3 space-y-2">
                <div className="flex items-center gap-2 text-xs font-semibold text-foreground">
                  <Badge variant="info">{t('simulator.compareScenarios')}</Badge>
                  <span className="text-muted-foreground">All values projected</span>
                </div>
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Metric</TableHead>
                      {comparedScenarios.map((sc) => (
                        <TableHead key={sc.id} className="text-right">{sc.name}</TableHead>
                      ))}
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    <TableRow>
                      <TableCell>Upfront cost</TableCell>
                      {comparedScenarios.map((sc) => (
                        <TableCell key={sc.id} className="text-right tabular-nums">
                          {formatINR(sc.results_json?.portfolio_upfront_inr as number | undefined)}
                        </TableCell>
                      ))}
                    </TableRow>
                    <TableRow>
                      <TableCell>Annual net savings</TableCell>
                      {comparedScenarios.map((sc) => (
                        <TableCell key={sc.id} className="text-right tabular-nums">
                          {formatINR(sc.results_json?.portfolio_annual_savings_inr as number | undefined)}
                        </TableCell>
                      ))}
                    </TableRow>
                    <TableRow>
                      <TableCell>Avoided tCO₂e/yr</TableCell>
                      {comparedScenarios.map((sc) => (
                        <TableCell key={sc.id} className="text-right tabular-nums">
                          {formatNumberIN(sc.results_json?.portfolio_avoided_tco2e as number | undefined, 2)}
                        </TableCell>
                      ))}
                    </TableRow>
                  </TableBody>
                </Table>
              </div>
            ) : null}
          </CardContent>
        </Card>
      ) : null}

      <AlertDialog open={Boolean(deleteTarget)} onOpenChange={(o) => !o && setDeleteTarget(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete saved scenario?</AlertDialogTitle>
            <AlertDialogDescription>
              Delete "{deleteTarget?.name}" permanently?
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
