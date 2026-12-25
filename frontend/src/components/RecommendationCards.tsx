import React, { useEffect, useMemo, useState } from 'react'
import {
  CartesianGrid,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from 'recharts'
import {
  Check,
  ChevronDown,
  ChevronUp,
  Info,
  Pencil,
  Plus,
  SlidersHorizontal,
  Trash2,
} from 'lucide-react'
import {
  ApiError,
  addImplementationReading,
  createImplementation,
  createUpgradeOption,
  deleteUpgradeOption,
  listImplementations,
  listUpgradeOptions,
  optimizeUpgrades,
  updateImplementation,
  updateUpgradeOption,
} from '@/services/api'
import type { CircularIntervention } from '@/types/audit'
import type {
  BudgetOptimizationResult,
  EvaluatedUpgradeOption,
  ImplementationItem,
  OptimizationObjective,
  Role,
  UpgradeOption,
} from '@/types/platform'
import { useI18n } from '@/lib/i18n'
import { formatINR, formatNumberIN, formatTCO2e, parseNumberIN } from '@/lib/utils'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { Slider } from '@/components/ui/slider'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from '@/components/ui/collapsible'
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

export interface RecommendationCardsProps {
  orgId?: string
  facilityId?: string
  periodId?: string
  role?: Role
  isDemo?: boolean
  tariffInr?: number
  budgetInr?: number
  electricityFactor?: number
  baselineAnnualKwh?: number
  recommendations?: CircularIntervention[]
  activeInterventionIds?: string[]
  onToggleIntervention?: (id: string) => void
  onOpenSimulator?: () => void
}

interface OptionFormState {
  title: string
  category: string
  description: string
  upfront_cost_inr: string
  monthly_kwh_saved: string
  extra_annual_cost_inr: string
  lifetime_years: string
  depends_on_id: string
  mutually_exclusive_group: string
  overlap_group: string
  evidence_source: string
}

const EMPTY_OPTION_FORM: OptionFormState = {
  title: '',
  category: 'custom',
  description: '',
  upfront_cost_inr: '',
  monthly_kwh_saved: '',
  extra_annual_cost_inr: '0',
  lifetime_years: '10',
  depends_on_id: '',
  mutually_exclusive_group: '',
  overlap_group: '',
  evidence_source: '',
}

export const RecommendationCards: React.FC<RecommendationCardsProps> = ({
  orgId,
  facilityId,
  periodId,
  role,
  isDemo = false,
  tariffInr,
  budgetInr,
  electricityFactor,
  baselineAnnualKwh,
  recommendations = [],
  activeInterventionIds = [],
  onToggleIntervention,
  onOpenSimulator,
}) => {
  const { t, lang } = useI18n()
  const isBuyer = role === 'buyer_reviewer'
  const isOwner = role === 'owner'
  const canEdit = isOwner
  const isRestrictedPlanning = isBuyer || (Boolean(role) && !isOwner)

  const [activeTab, setActiveTab] = useState<'planner' | 'tracker'>('planner')
  const [budget, setBudget] = useState<number>(budgetInr ?? (isDemo ? 100000 : 0))
  const [budgetText, setBudgetText] = useState<string>(
    budgetInr !== undefined ? String(budgetInr) : isDemo ? '100000' : '0'
  )
  const [tariff, setTariff] = useState<number>(tariffInr ?? (isDemo ? 8 : 0))
  const [tariffText, setTariffText] = useState<string>(
    tariffInr !== undefined ? String(tariffInr) : isDemo ? '8' : ''
  )
  const [objective, setObjective] = useState<OptimizationObjective>('shortest_payback')
  const [advancedOpen, setAdvancedOpen] = useState(false)
  const [lifetimeYears, setLifetimeYears] = useState<number>(10)
  const [discountRate, setDiscountRate] = useState<number>(8)
  const [factorOverride, setFactorOverride] = useState<string>(
    electricityFactor !== undefined ? String(electricityFactor) : ''
  )
  const [baselineKwhText, setBaselineKwhText] = useState<string>(
    baselineAnnualKwh !== undefined ? String(baselineAnnualKwh) : ''
  )

  const [options, setOptions] = useState<UpgradeOption[]>([])
  const [optResult, setOptResult] = useState<BudgetOptimizationResult | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<ApiError | Error | null>(null)
  const [reloadNonce, setReloadNonce] = useState(0)

  // Option CRUD Dialog
  const [optionDialogOpen, setOptionDialogOpen] = useState(false)
  const [editingOption, setEditingOption] = useState<UpgradeOption | null>(null)
  const [optionForm, setOptionForm] = useState<OptionFormState>(EMPTY_OPTION_FORM)
  const [deleteTarget, setDeleteTarget] = useState<UpgradeOption | null>(null)
  const [savingOption, setSavingOption] = useState(false)

  // Implementation Tracker state
  const [implementations, setImplementations] = useState<ImplementationItem[]>([])
  const [trackerLoading, setTrackerLoading] = useState(false)
  const [implDialogOpen, setImplDialogOpen] = useState(false)
  const [implTitle, setImplTitle] = useState('')
  const [implOptionId, setImplOptionId] = useState<string>('')
  const [implStartDate, setImplStartDate] = useState('')
  const [implProjSavings, setImplProjSavings] = useState('')
  const [implProjAvoided, setImplProjAvoided] = useState('')
  const [implNotes, setImplNotes] = useState('')
  const [readingTarget, setReadingTarget] = useState<ImplementationItem | null>(null)
  const [readingPeriod, setReadingPeriod] = useState('')
  const [readingKwh, setReadingKwh] = useState('')
  const [readingCost, setReadingCost] = useState('')
  const [readingCo2, setReadingCo2] = useState('')
  const [readingNotes, setReadingNotes] = useState('')

  useEffect(() => {
    if (budgetInr !== undefined && Number.isFinite(budgetInr)) {
      setBudget(budgetInr)
      setBudgetText(String(budgetInr))
    }
  }, [budgetInr])

  useEffect(() => {
    if (tariffInr !== undefined && Number.isFinite(tariffInr)) {
      setTariff(tariffInr)
      setTariffText(String(tariffInr))
    }
  }, [tariffInr])

  useEffect(() => {
    if (isRestrictedPlanning || !orgId) return
    const controller = new AbortController()
    listUpgradeOptions(facilityId, { signal: controller.signal })
      .then((res) => setOptions(res))
      .catch(() => {
        // Error surfaced in optimize call below
      })
    return () => controller.abort()
  }, [orgId, facilityId, isRestrictedPlanning, reloadNonce])

  useEffect(() => {
    if (isRestrictedPlanning || !orgId || !(tariff > 0)) {
      setOptResult(null)
      setLoading(false)
      return
    }
    const controller = new AbortController()
    setLoading(true)
    setError(null)
    const parsedFactor = parseNumberIN(factorOverride)
    const parsedBaseline = parseNumberIN(baselineKwhText)

    optimizeUpgrades(
      {
        facility_id: facilityId || null,
        period_id: periodId || null,
        budget_inr: Math.max(0, budget),
        tariff_inr_per_kwh: Math.max(0, tariff),
        objective,
        lifetime_years: lifetimeYears > 0 ? lifetimeYears : 10,
        discount_rate_pct: discountRate,
        baseline_annual_kwh: parsedBaseline !== null && parsedBaseline > 0 ? parsedBaseline : null,
        electricity_factor_kg_per_kwh:
          parsedFactor !== null && parsedFactor > 0 ? parsedFactor : null,
        language: lang,
      },
      { signal: controller.signal }
    )
      .then((res) => setOptResult(res))
      .catch((err) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setError(err instanceof Error ? err : new Error('Failed to evaluate upgrades'))
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [
    orgId,
    facilityId,
    periodId,
    budget,
    tariff,
    objective,
    lifetimeYears,
    discountRate,
    factorOverride,
    baselineKwhText,
    lang,
    isRestrictedPlanning,
    reloadNonce,
  ])

  useEffect(() => {
    if (isRestrictedPlanning || !orgId || activeTab !== 'tracker') return
    const controller = new AbortController()
    setTrackerLoading(true)
    listImplementations(facilityId, { signal: controller.signal })
      .then((res) => setImplementations(res))
      .catch(() => {
        if (!controller.signal.aborted) setImplementations([])
      })
      .finally(() => {
        if (!controller.signal.aborted) setTrackerLoading(false)
      })
    return () => controller.abort()
  }, [orgId, facilityId, activeTab, isRestrictedPlanning, reloadNonce])

  const allEvaluated = useMemo<EvaluatedUpgradeOption[]>(() => {
    if (!optResult) return []
    return [...optResult.eligible_options, ...optResult.ineligible_options]
  }, [optResult])

  const scatterData = useMemo(
    () =>
      allEvaluated.map((item) => ({
        title: item.option.title,
        upfrontCost: Number(item.option.upfront_cost_inr) || 0,
        avoidedTco2e: item.annual_avoided_tco2e,
        annualSavings: item.annual_net_savings_inr,
        eligible: item.eligible,
      })),
    [allEvaluated]
  )

  const sliderMax = Math.max(500000, Math.ceil(budget / 50000) * 50000)

  const handleOpenCreateOption = () => {
    setEditingOption(null)
    setOptionForm(EMPTY_OPTION_FORM)
    setOptionDialogOpen(true)
  }

  const handleOpenEditOption = (opt: UpgradeOption) => {
    setEditingOption(opt)
    setOptionForm({
      title: opt.title,
      category: opt.category || 'custom',
      description: opt.description || '',
      upfront_cost_inr: String(opt.upfront_cost_inr ?? ''),
      monthly_kwh_saved: String(opt.monthly_kwh_saved ?? ''),
      extra_annual_cost_inr: String(opt.extra_annual_cost_inr ?? '0'),
      lifetime_years: String(opt.lifetime_years ?? '10'),
      depends_on_id: opt.depends_on_id || '',
      mutually_exclusive_group: opt.mutually_exclusive_group || '',
      overlap_group: opt.overlap_group || '',
      evidence_source: opt.evidence_source || '',
    })
    setOptionDialogOpen(true)
  }

  const handleSaveOption = async (e: React.FormEvent) => {
    e.preventDefault()
    const upfront = parseNumberIN(optionForm.upfront_cost_inr)
    const monthlyKwh = parseNumberIN(optionForm.monthly_kwh_saved)
    const extraAnnual = parseNumberIN(optionForm.extra_annual_cost_inr) ?? 0
    const life = parseNumberIN(optionForm.lifetime_years) ?? 10
    if (!optionForm.title.trim() || upfront === null || upfront < 0 || monthlyKwh === null || monthlyKwh < 0) {
      toast.error('Title, upfront cost, and monthly kWh saved are required.')
      return
    }
    setSavingOption(true)
    try {
      const payload = {
        facility_id: facilityId || null,
        title: optionForm.title.trim(),
        category: optionForm.category || 'custom',
        description: optionForm.description.trim() || null,
        upfront_cost_inr: upfront,
        monthly_kwh_saved: monthlyKwh,
        extra_annual_cost_inr: extraAnnual,
        lifetime_years: Math.max(1, Math.round(life)),
        depends_on_id: optionForm.depends_on_id || null,
        mutually_exclusive_group: optionForm.mutually_exclusive_group.trim() || null,
        overlap_group: optionForm.overlap_group.trim() || null,
        evidence_source: optionForm.evidence_source.trim() || null,
      }
      if (editingOption) {
        await updateUpgradeOption(editingOption.id, {
          ...payload,
          version: editingOption.version ?? 1,
        })
        toast.success('Upgrade option updated.')
      } else {
        await createUpgradeOption(payload)
        toast.success('Upgrade option added.')
      }
      setOptionDialogOpen(false)
      setReloadNonce((n) => n + 1)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Failed to save upgrade option.')
    } finally {
      setSavingOption(false)
    }
  }

  const handleDeleteOption = async () => {
    if (!deleteTarget) return
    try {
      await deleteUpgradeOption(deleteTarget.id)
      toast.success('Upgrade option deleted.')
      setDeleteTarget(null)
      setReloadNonce((n) => n + 1)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Failed to delete upgrade option.')
    }
  }

  const handleCreateImplementation = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!implTitle.trim()) return
    try {
      await createImplementation({
        facility_id: facilityId || null,
        upgrade_option_id: implOptionId || null,
        title: implTitle.trim(),
        status: 'planned',
        start_date: implStartDate || null,
        projected_annual_savings_inr: parseNumberIN(implProjSavings),
        projected_annual_avoided_tco2e: parseNumberIN(implProjAvoided),
        notes: implNotes.trim() || null,
      })
      toast.success('Implementation item added.')
      setImplDialogOpen(false)
      setImplTitle('')
      setImplOptionId('')
      setImplStartDate('')
      setImplProjSavings('')
      setImplProjAvoided('')
      setImplNotes('')
      setReloadNonce((n) => n + 1)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Could not add implementation item.')
    }
  }

  const handleStatusChange = async (item: ImplementationItem, status: string) => {
    try {
      await updateImplementation(item.id, { status, version: item.version })
      setReloadNonce((n) => n + 1)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Status update failed.')
    }
  }

  const handleAddReading = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!readingTarget || !readingPeriod.trim()) return
    try {
      await addImplementationReading(readingTarget.id, {
        period_label: readingPeriod.trim(),
        measured_kwh_saved: parseNumberIN(readingKwh),
        measured_cost_savings_inr: parseNumberIN(readingCost),
        measured_tco2e_avoided: parseNumberIN(readingCo2),
        notes: readingNotes.trim() || null,
      })
      toast.success('Measured follow-up reading recorded.')
      setReadingTarget(null)
      setReadingPeriod('')
      setReadingKwh('')
      setReadingCost('')
      setReadingCo2('')
      setReadingNotes('')
      setReloadNonce((n) => n + 1)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Could not record reading.')
    }
  }

  if (isBuyer) {
    return <ErrorState kind="permission" message={t('errors.forbidden')} />
  }

  if (isRestrictedPlanning && orgId) {
    return (
      <ErrorState
        kind="permission"
        message="Upgrade planning, commercial costs, and implementation tracking are restricted to organisation owners."
      />
    )
  }

  const portfolio = optResult?.portfolio
  const portfolioExplanation =
    lang === 'hi'
      ? portfolio?.explanation_hi || portfolio?.explanation_en
      : portfolio?.explanation_en

  return (
    <div className="space-y-5">
      <Card>
        <CardHeader className="pb-3">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <CardTitle className="text-lg">{t('planning.title')}</CardTitle>
                {optResult?.is_demo || isDemo ? <StatusBadge status="illustrative" /> : null}
              </div>
              <CardDescription>{t('planning.subtitle')}</CardDescription>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {canEdit && orgId ? (
                <Button size="sm" onClick={handleOpenCreateOption}>
                  <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                  {t('planning.addOption')}
                </Button>
              ) : null}
              {onOpenSimulator ? (
                <Button size="sm" variant="outline" onClick={onOpenSimulator}>
                  <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
                  {t('nav.simulator')}
                </Button>
              ) : null}
            </div>
          </div>
        </CardHeader>
      </Card>

      <Tabs value={activeTab} onValueChange={(v) => setActiveTab(v as 'planner' | 'tracker')}>
        <TabsList>
          <TabsTrigger value="planner">{t('planning.tabPlanner')}</TabsTrigger>
          <TabsTrigger value="tracker">{t('planning.tabTracker')}</TabsTrigger>
        </TabsList>

        <TabsContent value="planner" className="mt-4 space-y-5">
          {orgId ? (
            <>
              {/* Controls Card: Slider + Precise Keyboard Inputs */}
              <Card>
                <CardContent className="pt-5 space-y-4">
                  <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                    {/* Budget Slider + Numeric */}
                    <div className="space-y-2">
                      <div className="flex items-center justify-between gap-2">
                        <Label htmlFor="planner-budget-input" className="text-xs font-semibold">
                          {t('planning.budgetLabel')}
                        </Label>
                        <span className="text-xs font-medium text-muted-foreground tabular-nums">
                          {formatINR(budget)}
                        </span>
                      </div>
                      <Input
                        id="planner-budget-input"
                        type="number"
                        min={0}
                        step={1000}
                        value={budgetText}
                        onChange={(e) => {
                          setBudgetText(e.target.value)
                          const parsed = parseNumberIN(e.target.value)
                          if (parsed !== null && parsed >= 0) setBudget(parsed)
                        }}
                        className="tabular-nums"
                      />
                      <Slider
                        value={[Math.min(budget, sliderMax)]}
                        min={0}
                        max={sliderMax}
                        step={5000}
                        aria-label={t('planning.budgetLabel')}
                        onValueChange={([val]) => {
                          setBudget(val)
                          setBudgetText(String(val))
                        }}
                      />
                    </div>

                    {/* Tariff Input */}
                    <div className="space-y-2">
                      <Label htmlFor="planner-tariff-input" className="text-xs font-semibold">
                        {t('planning.tariffLabel')}
                      </Label>
                      <Input
                        id="planner-tariff-input"
                        type="number"
                        min={0}
                        step={0.1}
                        value={tariffText}
                        onChange={(e) => {
                          setTariffText(e.target.value)
                          const parsed = parseNumberIN(e.target.value)
                          if (parsed !== null && parsed >= 0) setTariff(parsed)
                        }}
                        className="tabular-nums"
                      />
                      <p className="text-[11px] text-muted-foreground">
                        Used to convert monthly kWh saved into ₹/yr gross bill savings.
                      </p>
                    </div>

                    {/* Objective Selector */}
                    <div className="space-y-2">
                      <Label htmlFor="planner-objective" className="text-xs font-semibold">
                        {t('planning.objectiveLabel')}
                      </Label>
                      <Select
                        value={objective}
                        onValueChange={(v) => setObjective(v as OptimizationObjective)}
                      >
                        <SelectTrigger id="planner-objective">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="shortest_payback">
                            {t('planning.objShortestPayback')}
                          </SelectItem>
                          <SelectItem value="max_net_savings">
                            {t('planning.objMaxSavings')}
                          </SelectItem>
                          <SelectItem value="max_avoided_emissions">
                            {t('planning.objMaxEmissions')}
                          </SelectItem>
                          <SelectItem value="max_npv">
                            {t('planning.objMaxNpv')}
                          </SelectItem>
                        </SelectContent>
                      </Select>
                    </div>
                  </div>

                  {/* Expandable Advanced Assumptions */}
                  <Collapsible open={advancedOpen} onOpenChange={setAdvancedOpen}>
                    <CollapsibleTrigger asChild>
                      <Button type="button" variant="ghost" size="sm" className="px-2 text-xs">
                        {advancedOpen ? (
                          <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
                        ) : (
                          <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
                        )}
                        {t('planning.advancedAssumptions')}
                      </Button>
                    </CollapsibleTrigger>
                    <CollapsibleContent className="pt-3">
                      <div className="grid grid-cols-1 gap-3 rounded-lg border border-border bg-muted/30 p-3.5 sm:grid-cols-2 lg:grid-cols-4">
                        <div className="space-y-1">
                          <Label htmlFor="adv-lifetime" className="text-xs">
                            {t('planning.lifetimeYears')}
                          </Label>
                          <Input
                            id="adv-lifetime"
                            type="number"
                            min={1}
                            max={40}
                            value={lifetimeYears}
                            onChange={(e) => setLifetimeYears(Math.max(1, Number(e.target.value) || 10))}
                            className="tabular-nums"
                          />
                        </div>
                        <div className="space-y-1">
                          <Label htmlFor="adv-discount" className="text-xs">
                            {t('planning.discountRate')}
                          </Label>
                          <Input
                            id="adv-discount"
                            type="number"
                            min={0}
                            max={40}
                            step={0.5}
                            value={discountRate}
                            onChange={(e) => setDiscountRate(Math.max(0, Number(e.target.value) || 0))}
                            className="tabular-nums"
                          />
                        </div>
                        <div className="space-y-1">
                          <Label htmlFor="adv-factor" className="text-xs">
                            Grid factor (kg CO₂e/kWh)
                          </Label>
                          <Input
                            id="adv-factor"
                            type="number"
                            min={0}
                            step={0.01}
                            value={factorOverride}
                            onChange={(e) => setFactorOverride(e.target.value)}
                            placeholder="From registry"
                            className="tabular-nums"
                          />
                        </div>
                        <div className="space-y-1">
                          <Label htmlFor="adv-baseline-kwh" className="text-xs">
                            Baseline annual kWh cap
                          </Label>
                          <Input
                            id="adv-baseline-kwh"
                            type="number"
                            min={0}
                            value={baselineKwhText}
                            onChange={(e) => setBaselineKwhText(e.target.value)}
                            placeholder="Optional cap"
                            className="tabular-nums"
                          />
                        </div>
                      </div>
                    </CollapsibleContent>
                  </Collapsible>
                </CardContent>
              </Card>

              {error ? (
                <ErrorState
                  kind={
                    error instanceof ApiError && error.isForbidden
                      ? 'permission'
                      : error instanceof ApiError && (error.isUnavailable || error.isNetwork)
                        ? 'unavailable'
                        : 'generic'
                  }
                  message={error.message}
                  onRetry={() => setReloadNonce((n) => n + 1)}
                />
              ) : loading ? (
                <Skeleton className="h-64 w-full" />
              ) : optResult ? (
                <>
                  {/* Portfolio Summary (explicitly labeled Heuristic!) */}
                  <Card className="border-primary/30">
                    <CardHeader className="pb-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <CardTitle className="text-base">{t('planning.portfolioSummary')}</CardTitle>
                        <Badge variant="info">Heuristic — NOT globally optimal</Badge>
                      </div>
                      <CardDescription>{t('disclaimers.heuristicPortfolio')}</CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-3">
                      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
                        <div className="rounded-lg border border-border bg-muted/30 p-3">
                          <span className="text-xs text-muted-foreground block">Selected</span>
                          <span className="text-lg font-bold tabular-nums">
                            {portfolio?.selected_titles.length ?? 0}
                          </span>
                        </div>
                        <div className="rounded-lg border border-border bg-muted/30 p-3">
                          <span className="text-xs text-muted-foreground block">
                            {t('planning.upfrontCost')}
                          </span>
                          <span className="text-lg font-bold tabular-nums">
                            {formatINR(portfolio?.total_upfront_inr ?? 0)}
                          </span>
                        </div>
                        <div className="rounded-lg border border-border bg-muted/30 p-3">
                          <span className="text-xs text-muted-foreground block">Remaining budget</span>
                          <span className="text-lg font-bold tabular-nums">
                            {formatINR(portfolio?.remaining_budget_inr ?? budget)}
                          </span>
                        </div>
                        <div className="rounded-lg border border-border bg-muted/30 p-3">
                          <span className="text-xs text-muted-foreground block">
                            {t('planning.annualNetSavings')}
                          </span>
                          <span className="text-lg font-bold tabular-nums text-primary">
                            {formatINR(portfolio?.total_annual_net_savings_inr ?? 0)}
                          </span>
                        </div>
                        <div className="rounded-lg border border-border bg-muted/30 p-3">
                          <span className="text-xs text-muted-foreground block">
                            {t('planning.avoidedTco2e')}
                          </span>
                          <span className="text-lg font-bold tabular-nums">
                            {formatTCO2e(portfolio?.total_annual_avoided_tco2e ?? 0, 2)}
                          </span>
                        </div>
                      </div>

                      {portfolioExplanation ? (
                        <p className="text-sm text-foreground leading-relaxed rounded-lg border border-border bg-background p-3">
                          {portfolioExplanation}
                        </p>
                      ) : null}

                      <div className="flex items-start gap-1.5 text-xs text-muted-foreground">
                        <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                        <span>
                          Electricity factor used:{' '}
                          <strong className="tabular-nums text-foreground">
                            {optResult.electricity_factor_kg_per_kwh} kg CO₂e/kWh
                          </strong>{' '}
                          · Discount rate: <strong className="tabular-nums text-foreground">{optResult.discount_rate_pct}%</strong> · Lifetime:{' '}
                          <strong className="tabular-nums text-foreground">{optResult.lifetime_years} yr</strong>
                          {optResult.is_demo ? ` · ${t('disclaimers.demoFactors')}` : ''}
                        </span>
                      </div>
                    </CardContent>
                  </Card>

                  {/* Ranked Comparison Table */}
                  <Card>
                    <CardHeader className="pb-2">
                      <CardTitle className="text-base">
                        Ranked Upgrade Comparison ({allEvaluated.length})
                      </CardTitle>
                    </CardHeader>
                    <CardContent className="pt-1">
                      {allEvaluated.length === 0 ? (
                        <EmptyState
                          title="No upgrade options configured"
                          description="Add a custom upgrade option to evaluate payback, NPV, IRR, and budget fit."
                          actions={
                            canEdit ? (
                              <Button size="sm" onClick={handleOpenCreateOption}>
                                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                                {t('planning.addOption')}
                              </Button>
                            ) : undefined
                          }
                        />
                      ) : (
                        <Table>
                          <TableHeader>
                            <TableRow>
                              <TableHead>Measure</TableHead>
                              <TableHead className="text-right">{t('planning.upfrontCost')}</TableHead>
                              <TableHead className="text-right">{t('planning.annualNetSavings')}</TableHead>
                              <TableHead className="text-right">{t('planning.paybackMonths')}</TableHead>
                              <TableHead className="text-right">{t('planning.avoidedTco2e')}</TableHead>
                              <TableHead className="hidden lg:table-cell text-right">
                                {t('planning.npv')}
                              </TableHead>
                              <TableHead className="hidden lg:table-cell text-right">
                                {t('planning.irr')}
                              </TableHead>
                              <TableHead>{t('planning.eligibility')}</TableHead>
                              {canEdit ? (
                                <TableHead className="text-right">{t('common.actions')}</TableHead>
                              ) : null}
                            </TableRow>
                          </TableHeader>
                          <TableBody>
                            {allEvaluated.map((ev) => {
                              const explanation =
                                lang === 'hi'
                                  ? ev.explanation_hi || ev.explanation_en
                                  : ev.explanation_en
                              const isSelected = portfolio?.selected_option_ids.includes(
                                ev.option.id
                              )
                              return (
                                <TableRow
                                  key={ev.option.id}
                                  className={isSelected ? 'bg-accent/35' : undefined}
                                >
                                  <TableCell className="min-w-[210px]">
                                    <div className="flex flex-wrap items-center gap-1.5 font-medium text-foreground">
                                      <span>{ev.option.title}</span>
                                      {ev.option.is_demo ? <StatusBadge status="illustrative" /> : null}
                                      {isSelected ? (
                                        <Badge variant="success" className="gap-1">
                                          <Check className="h-3 w-3" aria-hidden="true" />
                                          Selected
                                        </Badge>
                                      ) : null}
                                    </div>
                                    {explanation ? (
                                      <p className="mt-1 text-xs text-muted-foreground leading-snug">
                                        {explanation}
                                      </p>
                                    ) : null}
                                    {ev.option.evidence_source ? (
                                      <p className="mt-0.5 text-[11px] text-muted-foreground">
                                        Source: {ev.option.evidence_source}
                                      </p>
                                    ) : null}
                                  </TableCell>
                                  <TableCell className="text-right tabular-nums">
                                    {formatINR(ev.option.upfront_cost_inr)}
                                  </TableCell>
                                  <TableCell className="text-right font-medium tabular-nums">
                                    {formatINR(ev.annual_net_savings_inr)}
                                  </TableCell>
                                  <TableCell className="text-right tabular-nums">
                                    {ev.simple_payback_months !== null ? (
                                      `${formatNumberIN(ev.simple_payback_months, 1)} ${t('planning.months')}`
                                    ) : (
                                      <span className="text-xs text-muted-foreground">
                                        {ev.payback_note || 'N/A'}
                                      </span>
                                    )}
                                  </TableCell>
                                  <TableCell className="text-right tabular-nums">
                                    {formatNumberIN(ev.annual_avoided_tco2e, 2)}
                                  </TableCell>
                                  <TableCell className="hidden lg:table-cell text-right tabular-nums">
                                    {ev.npv_inr !== null ? formatINR(ev.npv_inr) : '—'}
                                  </TableCell>
                                  <TableCell className="hidden lg:table-cell text-right tabular-nums">
                                    {ev.irr_status === 'computed' && ev.irr_pct !== null ? (
                                      `${formatNumberIN(ev.irr_pct, 1)}%`
                                    ) : (
                                      <span className="text-xs text-muted-foreground">
                                        {ev.irr_note || ev.irr_status}
                                      </span>
                                    )}
                                  </TableCell>
                                  <TableCell className="min-w-[160px]">
                                    <StatusBadge status={ev.eligible ? 'eligible' : 'ineligible'} />
                                    {!ev.eligible && ev.exclusion_reason ? (
                                      <p className="mt-1 text-xs text-muted-foreground">
                                        {ev.exclusion_reason}
                                      </p>
                                    ) : null}
                                  </TableCell>
                                  {canEdit ? (
                                    <TableCell className="text-right">
                                      <div className="inline-flex items-center gap-1">
                                        <Button
                                          size="icon"
                                          variant="ghost"
                                          aria-label={t('planning.editOption')}
                                          onClick={() => handleOpenEditOption(ev.option)}
                                        >
                                          <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                                        </Button>
                                        {isOwner && !ev.option.is_demo ? (
                                          <Button
                                            size="icon"
                                            variant="ghost"
                                            aria-label={t('planning.deleteOption')}
                                            onClick={() => setDeleteTarget(ev.option)}
                                          >
                                            <Trash2 className="h-3.5 w-3.5 text-destructive" aria-hidden="true" />
                                          </Button>
                                        ) : null}
                                      </div>
                                    </TableCell>
                                  ) : null}
                                </TableRow>
                              )
                            })}
                          </TableBody>
                        </Table>
                      )}
                    </CardContent>
                  </Card>

                  {/* Cost vs Carbon Reduction Scatter Chart (supplier-only) */}
                  {scatterData.length > 0 ? (
                    <Card>
                      <CardHeader className="pb-2">
                        <CardTitle className="text-base">
                          Upfront Cost vs Avoided Emissions (supplier-only)
                        </CardTitle>
                        <CardDescription>
                          Compares upfront investment (₹) on X-axis against annual avoided emissions (tCO₂e/yr) on Y-axis. Paired with the ranked table above.
                        </CardDescription>
                      </CardHeader>
                      <CardContent>
                        <div className="h-72 w-full">
                          <ResponsiveContainer width="100%" height="100%">
                            <ScatterChart margin={{ top: 12, right: 20, bottom: 20, left: 10 }}>
                              <CartesianGrid stroke="hsl(var(--border))" strokeDasharray="3 3" />
                              <XAxis
                                type="number"
                                dataKey="upfrontCost"
                                name={t('planning.upfrontCost')}
                                tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }}
                                tickFormatter={(v) => `₹${formatNumberIN(Number(v), 0)}`}
                              />
                              <YAxis
                                type="number"
                                dataKey="avoidedTco2e"
                                name={t('planning.avoidedTco2e')}
                                tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }}
                                unit=" t"
                              />
                              <ZAxis type="number" dataKey="annualSavings" range={[70, 260]} />
                              <Tooltip
                                cursor={{ strokeDasharray: '3 3' }}
                                content={({ active, payload }) => {
                                  if (!active || !payload?.length) return null
                                  const d = payload[0].payload as (typeof scatterData)[number]
                                  return (
                                    <div className="rounded-lg border border-border bg-popover p-3 text-xs shadow-md space-y-1">
                                      <p className="font-semibold text-foreground">{d.title}</p>
                                      <p className="tabular-nums">Cost: {formatINR(d.upfrontCost)}</p>
                                      <p className="tabular-nums">Avoided: {formatTCO2e(d.avoidedTco2e, 2)}/yr</p>
                                      <p className="tabular-nums">Net savings: {formatINR(d.annualSavings)}/yr</p>
                                    </div>
                                  )
                                }}
                              />
                              <Scatter
                                name="Eligible"
                                data={scatterData.filter((d) => d.eligible)}
                                fill="hsl(var(--chart-1))"
                              />
                              <Scatter
                                name="Excluded"
                                data={scatterData.filter((d) => !d.eligible)}
                                fill="hsl(var(--chart-5))"
                              />
                            </ScatterChart>
                          </ResponsiveContainer>
                        </div>
                      </CardContent>
                    </Card>
                  ) : null}
                </>
              ) : null}
            </>
          ) : null}

          {/* Legacy Preset Recommendations Table (when viewing standalone Gujarat presets) */}
          {recommendations.length > 0 ? (
            <Card>
              <CardHeader className="pb-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <CardTitle className="text-base">Process-Stage Upgrade Options</CardTitle>
                  <Badge variant="outline" className="tabular-nums">
                    {recommendations.length} options
                  </Badge>
                </div>
                <CardDescription>
                  Estimated from the active Gujarat sector preset or stage editor. Not regulatory compliance or guaranteed quotes.
                </CardDescription>
              </CardHeader>
              <CardContent className="pt-1">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Measure</TableHead>
                      <TableHead className="text-right">{t('planning.upfrontCost')}</TableHead>
                      <TableHead className="text-right">{t('planning.annualNetSavings')}</TableHead>
                      <TableHead className="text-right">{t('planning.paybackMonths')}</TableHead>
                      <TableHead className="text-right">{t('planning.avoidedTco2e')}</TableHead>
                      {onToggleIntervention ? (
                        <TableHead className="text-right">Simulator</TableHead>
                      ) : null}
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {recommendations.map((rec) => {
                      const active = activeInterventionIds.includes(rec.id)
                      return (
                        <TableRow key={rec.id}>
                          <TableCell className="min-w-[220px]">
                            <div className="font-medium text-foreground">{rec.title}</div>
                            <div className="text-xs text-muted-foreground">
                              {rec.target_stage_name} · {rec.description}
                            </div>
                          </TableCell>
                          <TableCell className="text-right tabular-nums">
                            {formatINR(rec.estimated_capex_inr)}
                          </TableCell>
                          <TableCell className="text-right tabular-nums">
                            {formatINR(rec.annual_opex_savings_inr)}
                          </TableCell>
                          <TableCell className="text-right tabular-nums">
                            {rec.payback_period_months !== null
                              ? `${formatNumberIN(rec.payback_period_months, 1)} ${t('planning.months')}`
                              : '—'}
                          </TableCell>
                          <TableCell className="text-right tabular-nums">
                            {formatNumberIN(rec.annual_co2_reduction_tonnes, 2)}
                          </TableCell>
                          {onToggleIntervention ? (
                            <TableCell className="text-right">
                              <Button
                                size="sm"
                                variant={active ? 'default' : 'outline'}
                                onClick={() => onToggleIntervention(rec.id)}
                              >
                                {active ? (
                                  <>
                                    <Check className="h-3.5 w-3.5" aria-hidden="true" />
                                    In plan
                                  </>
                                ) : (
                                  <>
                                    <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                                    Add
                                  </>
                                )}
                              </Button>
                            </TableCell>
                          ) : null}
                        </TableRow>
                      )
                    })}
                  </TableBody>
                </Table>
              </CardContent>
            </Card>
          ) : !orgId ? (
            <EmptyState
              title="No upgrade options loaded"
              description="Open the sample workspace, add records, or load a sector preset to evaluate upgrade options."
            />
          ) : null}
        </TabsContent>

        {/* Implementation Tracker Tab */}
        <TabsContent value="tracker" className="mt-4 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-xs text-muted-foreground">
              {t('disclaimers.projectedVsMeasured')}
            </p>
            {canEdit && orgId ? (
              <Button size="sm" onClick={() => setImplDialogOpen(true)}>
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                Track implementation
              </Button>
            ) : null}
          </div>

          {!orgId ? (
            <EmptyState
              title={t('planning.tabTracker')}
              description="Sign in to an organisation workspace to track implementation status and measured follow-up readings."
            />
          ) : trackerLoading ? (
            <Skeleton className="h-48 w-full" />
          ) : implementations.length === 0 ? (
            <EmptyState
              title="No tracked implementations yet"
              description="Add a planned upgrade to log start date, status, and actual follow-up readings against projections."
            />
          ) : (
            <div className="space-y-4">
              {implementations.map((item) => (
                <Card key={item.id}>
                  <CardHeader className="pb-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <CardTitle className="text-base">{item.title}</CardTitle>
                        <CardDescription>
                          Start date: {item.start_date || 'Not set'}
                        </CardDescription>
                      </div>
                      <div className="flex items-center gap-2">
                        <StatusBadge status={item.status} />
                        {canEdit ? (
                          <Select
                            value={item.status}
                            onValueChange={(val) => handleStatusChange(item, val)}
                          >
                            <SelectTrigger className="h-8 w-36 text-xs">
                              <SelectValue />
                            </SelectTrigger>
                            <SelectContent>
                              <SelectItem value="planned">Planned</SelectItem>
                              <SelectItem value="in_progress">In progress</SelectItem>
                              <SelectItem value="completed">Completed</SelectItem>
                              <SelectItem value="paused">Paused</SelectItem>
                              <SelectItem value="cancelled">Cancelled</SelectItem>
                            </SelectContent>
                          </Select>
                        ) : null}
                      </div>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 text-xs">
                      <div className="rounded-lg border border-border bg-muted/30 p-3">
                        <div className="flex items-center justify-between mb-1">
                          <span className="text-muted-foreground font-medium">Projected / yr</span>
                          <StatusBadge status="projected" />
                        </div>
                        <p className="font-semibold tabular-nums">
                          {formatINR(item.projected_annual_savings_inr)} ·{' '}
                          {formatTCO2e(item.projected_annual_avoided_tco2e, 2)}
                        </p>
                      </div>
                      <div className="flex items-center justify-between rounded-lg border border-border bg-background p-3">
                        <div>
                          <span className="text-muted-foreground font-medium block">
                            Follow-up readings
                          </span>
                          <span className="font-semibold tabular-nums">
                            {item.readings.length} measured entries
                          </span>
                        </div>
                        {canEdit ? (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => setReadingTarget(item)}
                          >
                            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                            Log reading
                          </Button>
                        ) : null}
                      </div>
                    </div>

                    {item.readings.length > 0 ? (
                      <Table>
                        <TableHeader>
                          <TableRow>
                            <TableHead>{t('common.period')}</TableHead>
                            <TableHead>Type</TableHead>
                            <TableHead className="text-right">kWh saved</TableHead>
                            <TableHead className="text-right">Cost savings</TableHead>
                            <TableHead className="text-right">Avoided tCO₂e</TableHead>
                          </TableRow>
                        </TableHeader>
                        <TableBody>
                          {item.readings.map((rd) => (
                            <TableRow key={rd.id}>
                              <TableCell>{rd.period_label}</TableCell>
                              <TableCell>
                                <StatusBadge status="measured" />
                              </TableCell>
                              <TableCell className="text-right tabular-nums">
                                {formatNumberIN(rd.measured_kwh_saved, 0)}
                              </TableCell>
                              <TableCell className="text-right tabular-nums">
                                {formatINR(rd.measured_cost_savings_inr)}
                              </TableCell>
                              <TableCell className="text-right tabular-nums">
                                {formatNumberIN(rd.measured_tco2e_avoided, 2)}
                              </TableCell>
                            </TableRow>
                          ))}
                        </TableBody>
                      </Table>
                    ) : null}
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </TabsContent>
      </Tabs>

      {/* Add / Edit Upgrade Option Dialog */}
      <Dialog open={optionDialogOpen} onOpenChange={setOptionDialogOpen}>
        <DialogContent className="max-w-xl">
          <DialogHeader>
            <DialogTitle>
              {editingOption ? t('planning.editOption') : t('planning.addOption')}
            </DialogTitle>
            <DialogDescription>
              Private upgrade assumptions stay inside your supplier workspace and are never shared with buyers.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleSaveOption} className="space-y-3 text-sm">
            <div className="space-y-1">
              <Label htmlFor="opt-title" className="text-xs">Title *</Label>
              <Input
                id="opt-title"
                required
                value={optionForm.title}
                onChange={(e) => setOptionForm({ ...optionForm, title: e.target.value })}
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="opt-cat" className="text-xs">Category</Label>
              <Select
                value={optionForm.category}
                onValueChange={(v) => setOptionForm({ ...optionForm, category: v })}
              >
                <SelectTrigger id="opt-cat">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="motor_controls">Motor controls</SelectItem>
                  <SelectItem value="led_retrofit">LED retrofit</SelectItem>
                  <SelectItem value="compressor_upgrade">Compressor upgrade</SelectItem>
                  <SelectItem value="custom">Custom upgrade</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1">
                <Label htmlFor="opt-upfront" className="text-xs">Upfront cost (₹) *</Label>
                <Input
                  id="opt-upfront"
                  type="number"
                  min={0}
                  required
                  value={optionForm.upfront_cost_inr}
                  onChange={(e) => setOptionForm({ ...optionForm, upfront_cost_inr: e.target.value })}
                  className="tabular-nums"
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="opt-kwh" className="text-xs">Monthly kWh saved *</Label>
                <Input
                  id="opt-kwh"
                  type="number"
                  min={0}
                  required
                  value={optionForm.monthly_kwh_saved}
                  onChange={(e) => setOptionForm({ ...optionForm, monthly_kwh_saved: e.target.value })}
                  className="tabular-nums"
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="opt-extra" className="text-xs">{t('planning.extraAnnualCost')}</Label>
                <Input
                  id="opt-extra"
                  type="number"
                  min={0}
                  value={optionForm.extra_annual_cost_inr}
                  onChange={(e) => setOptionForm({ ...optionForm, extra_annual_cost_inr: e.target.value })}
                  className="tabular-nums"
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="opt-life" className="text-xs">{t('planning.lifetimeYears')}</Label>
                <Input
                  id="opt-life"
                  type="number"
                  min={1}
                  max={40}
                  value={optionForm.lifetime_years}
                  onChange={(e) => setOptionForm({ ...optionForm, lifetime_years: e.target.value })}
                  className="tabular-nums"
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="opt-mutex" className="text-xs">Mutually exclusive group</Label>
                <Input
                  id="opt-mutex"
                  value={optionForm.mutually_exclusive_group}
                  onChange={(e) => setOptionForm({ ...optionForm, mutually_exclusive_group: e.target.value })}
                  placeholder="Optional"
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="opt-overlap" className="text-xs">Overlap group</Label>
                <Input
                  id="opt-overlap"
                  value={optionForm.overlap_group}
                  onChange={(e) => setOptionForm({ ...optionForm, overlap_group: e.target.value })}
                  placeholder="Optional"
                />
              </div>
            </div>
            <div className="space-y-1">
              <Label htmlFor="opt-dep" className="text-xs">Depends on option</Label>
              <Select
                value={optionForm.depends_on_id || '__none__'}
                onValueChange={(v) =>
                  setOptionForm({ ...optionForm, depends_on_id: v === '__none__' ? '' : v })
                }
              >
                <SelectTrigger id="opt-dep">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="__none__">None</SelectItem>
                  {options
                    .filter((o) => o.id !== editingOption?.id)
                    .map((o) => (
                      <SelectItem key={o.id} value={o.id}>
                        {o.title}
                      </SelectItem>
                    ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1">
              <Label htmlFor="opt-source" className="text-xs">Evidence source</Label>
              <Input
                id="opt-source"
                value={optionForm.evidence_source}
                onChange={(e) => setOptionForm({ ...optionForm, evidence_source: e.target.value })}
                placeholder="Vendor quote ref or engineering note"
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="opt-desc" className="text-xs">Description</Label>
              <Textarea
                id="opt-desc"
                rows={2}
                value={optionForm.description}
                onChange={(e) => setOptionForm({ ...optionForm, description: e.target.value })}
              />
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setOptionDialogOpen(false)}>
                {t('common.cancel')}
              </Button>
              <Button type="submit" disabled={savingOption}>
                {savingOption ? t('common.saving') : t('common.save')}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Delete Upgrade Option Confirmation */}
      <AlertDialog open={Boolean(deleteTarget)} onOpenChange={(o) => !o && setDeleteTarget(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{t('planning.deleteOption')}?</AlertDialogTitle>
            <AlertDialogDescription>
              Remove "{deleteTarget?.title}" from this workspace?
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>{t('common.cancel')}</AlertDialogCancel>
            <AlertDialogAction onClick={handleDeleteOption}>
              {t('common.delete')}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      {/* Create Implementation Dialog */}
      <Dialog open={implDialogOpen} onOpenChange={setImplDialogOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Track Implementation</DialogTitle>
            <DialogDescription>
              Record projected annual values now and log measured readings later.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleCreateImplementation} className="space-y-3 text-sm">
            <div className="space-y-1">
              <Label htmlFor="impl-title" className="text-xs">Title *</Label>
              <Input
                id="impl-title"
                required
                value={implTitle}
                onChange={(e) => setImplTitle(e.target.value)}
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="impl-opt" className="text-xs">Link upgrade option</Label>
              <Select value={implOptionId || '__none__'} onValueChange={(v) => setImplOptionId(v === '__none__' ? '' : v)}>
                <SelectTrigger id="impl-opt">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="__none__">None</SelectItem>
                  {options.map((o) => (
                    <SelectItem key={o.id} value={o.id}>
                      {o.title}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1">
                <Label htmlFor="impl-date" className="text-xs">Start date</Label>
                <Input
                  id="impl-date"
                  type="date"
                  value={implStartDate}
                  onChange={(e) => setImplStartDate(e.target.value)}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="impl-savings" className="text-xs">Projected savings (₹/yr)</Label>
                <Input
                  id="impl-savings"
                  type="number"
                  value={implProjSavings}
                  onChange={(e) => setImplProjSavings(e.target.value)}
                />
              </div>
            </div>
            <div className="space-y-1">
              <Label htmlFor="impl-co2" className="text-xs">Projected avoided (tCO₂e/yr)</Label>
              <Input
                id="impl-co2"
                type="number"
                step="0.01"
                value={implProjAvoided}
                onChange={(e) => setImplProjAvoided(e.target.value)}
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="impl-notes" className="text-xs">{t('common.notes')}</Label>
              <Textarea id="impl-notes" rows={2} value={implNotes} onChange={(e) => setImplNotes(e.target.value)} />
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setImplDialogOpen(false)}>
                {t('common.cancel')}
              </Button>
              <Button type="submit">{t('common.save')}</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Log Measured Reading Dialog */}
      <Dialog open={Boolean(readingTarget)} onOpenChange={(o) => !o && setReadingTarget(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Log Measured Follow-Up Reading</DialogTitle>
            <DialogDescription>
              {readingTarget?.title} — actual measured values are stored separately from projections.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleAddReading} className="space-y-3 text-sm">
            <div className="space-y-1">
              <Label htmlFor="rd-period" className="text-xs">Period label *</Label>
              <Input
                id="rd-period"
                required
                placeholder="e.g. January 2027"
                value={readingPeriod}
                onChange={(e) => setReadingPeriod(e.target.value)}
              />
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div className="space-y-1">
                <Label htmlFor="rd-kwh" className="text-xs">Measured kWh saved</Label>
                <Input id="rd-kwh" type="number" value={readingKwh} onChange={(e) => setReadingKwh(e.target.value)} />
              </div>
              <div className="space-y-1">
                <Label htmlFor="rd-cost" className="text-xs">Measured ₹ saved</Label>
                <Input id="rd-cost" type="number" value={readingCost} onChange={(e) => setReadingCost(e.target.value)} />
              </div>
              <div className="space-y-1">
                <Label htmlFor="rd-co2" className="text-xs">Measured tCO₂e</Label>
                <Input id="rd-co2" type="number" step="0.01" value={readingCo2} onChange={(e) => setReadingCo2(e.target.value)} />
              </div>
            </div>
            <div className="space-y-1">
              <Label htmlFor="rd-notes" className="text-xs">{t('common.notes')}</Label>
              <Textarea id="rd-notes" rows={2} value={readingNotes} onChange={(e) => setReadingNotes(e.target.value)} />
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setReadingTarget(null)}>
                {t('common.cancel')}
              </Button>
              <Button type="submit">{t('common.save')}</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  )
}
