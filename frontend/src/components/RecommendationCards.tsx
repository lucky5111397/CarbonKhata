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
  AlertTriangle,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ClipboardList,
  Clock,
  History,
  Info,
  Lock,
  Pencil,
  Plus,
  RefreshCw,
  Send,
  ShieldCheck,
  SlidersHorizontal,
  Target,
  Trash2,
} from 'lucide-react'
import {
  ApiError,
  addImplementationReading,
  createImplementation,
  createUpgradeOption,
  deleteUpgradeOption,
  evaluateTarget,
  getOperationalChecklists,
  listImplementations,
  listTargetRevisions,
  listTargets,
  listUpgradeOptions,
  optimizeUpgrades,
  previewTargetCounter,
  submitTargetCounter,
  transitionTarget,
  updateImplementation,
  updateUpgradeOption,
} from '@/services/api'
import type { CircularIntervention } from '@/types/audit'
import type {
  BudgetOptimizationResult,
  BuyerTarget,
  BuyerTargetRevision,
  CounterProposalPreviewResponse,
  EvaluatedUpgradeOption,
  ImplementationItem,
  OperationalChecklistItem,
  OptimizationObjective,
  PlanningMode,
  Role,
  TargetEvaluationResult,
  TargetPlanSummary,
  TargetStatus,
  UpgradeOption,
} from '@/types/platform'
import { useI18n } from '@/lib/i18n'
import { formatDateIN, formatINR, formatNumberIN, formatTCO2e, parseNumberIN } from '@/lib/utils'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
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
  initialMode?: 'zero_investment' | 'fixed_budget' | 'buyer_target'
  onToggleIntervention?: (id: string) => void
  onOpenSimulator?: () => void
}

type LocalPlanningMode = 'zero_investment' | 'fixed_budget' | 'buyer_target'

function getPlanUpfront(plan: TargetPlanSummary | null | undefined): number | null {
  if (!plan) return null
  const raw = plan.total_upfront_cost_inr ?? plan.total_upfront_inr
  if (raw === null || raw === undefined || raw === '') return null
  const num = Number(raw)
  return Number.isFinite(num) ? num : null
}

function getPlanSelectedLabels(plan: TargetPlanSummary | null | undefined): string[] {
  if (!plan) return []
  if (Array.isArray(plan.selected_titles) && plan.selected_titles.length > 0) {
    return plan.selected_titles
  }
  const rawOpts = plan.selected_options
  if (Array.isArray(rawOpts)) {
    return rawOpts
      .map((o) =>
        o && typeof o === 'object'
          ? String((o as Record<string, unknown>).name ?? (o as Record<string, unknown>).id ?? '')
          : String(o)
      )
      .filter(Boolean)
  }
  return Array.isArray(plan.selected_option_ids) ? plan.selected_option_ids : []
}

function getEvalBestAchievable(ev: TargetEvaluationResult | null | undefined): number | null {
  if (!ev) return null
  const raw = ev.best_achievable_under_budget_tco2e ?? ev.achievable_reduction_tco2e
  if (raw === null || raw === undefined || raw === '') return null
  const num = Number(raw)
  return Number.isFinite(num) ? num : null
}

function getEvalNumber(val: unknown): number | null {
  if (val === null || val === undefined || val === '') return null
  const num = Number(val)
  return Number.isFinite(num) ? num : null
}

interface OptionFormState {
  title: string
  category: string
  action_type: string
  description: string
  upfront_cost_inr: string
  monthly_kwh_saved: string
  extra_annual_cost_inr: string
  lifetime_years: string
  is_zero_investment_candidate: boolean
  is_mandatory: boolean
  is_tariff_shift_only: boolean
  lead_time_days: string
  deadline_date: string
  downtime_hours: string
  payback_ceiling_months: string
  production_impact_note: string
  risks_note: string
  implementation_steps_text: string
  required_inputs_text: string
  verification_method: string
  depends_on_id: string
  mutually_exclusive_group: string
  compatibility_group: string
  overlap_group: string
  avoided_fuel_json: SavingsEntries
  avoided_material_json: SavingsEntries
  evidence_source: string
}

const EMPTY_OPTION_FORM: OptionFormState = {
  title: '',
  category: 'custom',
  action_type: 'equipment_upgrade',
  description: '',
  upfront_cost_inr: '',
  monthly_kwh_saved: '',
  extra_annual_cost_inr: '0',
  lifetime_years: '10',
  is_zero_investment_candidate: false,
  is_mandatory: false,
  is_tariff_shift_only: false,
  lead_time_days: '',
  deadline_date: '',
  downtime_hours: '',
  payback_ceiling_months: '',
  production_impact_note: '',
  risks_note: '',
  implementation_steps_text: '',
  required_inputs_text: '',
  verification_method: '',
  depends_on_id: '',
  mutually_exclusive_group: '',
  compatibility_group: '',
  overlap_group: '',
  avoided_fuel_json: null,
  avoided_material_json: null,
  evidence_source: '',
}

function linesToArray(text: string): string[] | null {
  const arr = text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
  return arr.length > 0 ? arr : null
}

function arrayOrObjToLines(val: unknown): string {
  if (!val) return ''
  if (Array.isArray(val)) return val.map((item) => String(item)).join('\n')
  return ''
}

const MISSING_FIELD_LABELS: Record<string, string> = {
  upfront_cost_inr: 'missingUpfrontCost',
  monthly_savings_series: 'missingSavingsEstimate',
  monthly_kwh_saved: 'missingSavingsEstimate',
  tariff_inr_per_kwh: 'tariffLabel',
  electricity_factor_kg_per_kwh: 'missingElectricityFactor',
  'avoided_fuel_json.annual_quantity': 'missingFuelQuantity',
  'avoided_fuel_json.unit_price_inr': 'missingFuelPrice',
  'avoided_fuel_json.factor_kg_per_unit': 'missingFuelFactor',
  'avoided_material_json.annual_quantity': 'missingMaterialQuantity',
  'avoided_material_json.unit_price_inr': 'missingMaterialPrice',
  'avoided_material_json.factor_kg_per_unit': 'missingMaterialFactor',
}

function missingFieldLabelKey(field: string): string {
  return `planning.${MISSING_FIELD_LABELS[field.split(' ')[0]] ?? 'reviewInput'}`
}

type SavingsEntry = Record<string, unknown>
type SavingsEntries = NonNullable<UpgradeOption['avoided_fuel_json']> | null

function isSavingsEntry(value: unknown): value is SavingsEntry {
  return Boolean(value && typeof value === 'object' && !Array.isArray(value))
}

function SavingsInputs({
  kind, value, onChange,
}: {
  kind: 'fuel' | 'material'
  value: SavingsEntries
  onChange: (next: SavingsEntries) => void
}) {
  const { t } = useI18n()
  const wrapped = isSavingsEntry(value) && Array.isArray(value.items) ? value : null
  const rawRows: unknown[] = Array.isArray(value) ? value : wrapped ? wrapped.items as unknown[] : value ? [value] : []
  const fields = [
    { key: kind === 'fuel' ? 'fuel_type' : 'material', label: t('planning.activityType'), numeric: false },
    { key: 'annual_quantity', fallback: 'quantity', label: t('planning.annualQuantitySaved'), numeric: true },
    { key: 'unit', label: t('common.unit'), numeric: false },
    { key: 'unit_price_inr', fallback: 'price_inr', label: t('planning.unitPrice'), numeric: true },
    { key: 'factor_kg_per_unit', fallback: 'factor_value', label: t('planning.unitEmissionFactor'), numeric: true },
    { key: 'annual_savings_inr', label: t('planning.annualSavingsOverride'), numeric: true },
  ]

  const updateRows = (rows: unknown[]) => {
    if (wrapped) onChange({ ...wrapped, items: rows })
    else if (isSavingsEntry(value) && rows.length === 1 && isSavingsEntry(rows[0])) onChange(rows[0])
    else {
      const entries = rows.filter(isSavingsEntry)
      onChange(entries.length ? entries : null)
    }
  }

  return (
    <fieldset className="space-y-2 sm:col-span-2">
      <legend className="text-xs font-medium">{t(kind === 'fuel' ? 'planning.avoidedFuel' : 'planning.avoidedMaterial')}</legend>
      <p className="text-xs text-muted-foreground">{t('planning.savingsInputHint')}</p>
      {rawRows.map((row, index) => isSavingsEntry(row) ? (
        <div key={index} className="space-y-2 rounded-md border border-border p-3">
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {fields.map(({ key, fallback, label, numeric }) => {
              const id = `opt-${kind}-${index}-${key}`
              const cell = row[key] ?? (fallback ? row[fallback] : undefined)
              return (
                <div key={key} className="space-y-1">
                  <Label htmlFor={id} className="text-xs">{label}</Label>
                  <Input
                    id={id}
                    type={numeric ? 'number' : 'text'}
                    inputMode={numeric ? 'decimal' : 'text'}
                    step={numeric ? 'any' : undefined}
                    required={key === 'annual_quantity'}
                    value={typeof cell === 'number' || typeof cell === 'string' ? cell : ''}
                    onChange={(event) => {
                      const edited = { ...row, [key]: event.target.value }
                      if (fallback) delete edited[fallback]
                      updateRows(rawRows.map((item, rowIndex) => rowIndex === index ? edited : item))
                    }}
                  />
                </div>
              )
            })}
          </div>
          <Button type="button" size="sm" variant="ghost" onClick={() => updateRows(rawRows.filter((_, rowIndex) => rowIndex !== index))}>
            {t('voice.removeRow')}
          </Button>
        </div>
      ) : null)}
      <Button type="button" size="sm" variant="outline" onClick={() => updateRows([...rawRows, {}])}>
        {t(kind === 'fuel' ? 'planning.addFuelSaving' : 'planning.addMaterialSaving')}
      </Button>
    </fieldset>
  )
}

function hasMissingFinancialInputs(ev: EvaluatedUpgradeOption): boolean {
  if (ev.option.upfront_cost_inr === null || ev.option.upfront_cost_inr === undefined || ev.option.upfront_cost_inr === '') {
    return true
  }
  return Boolean(ev.ineligible_reason_codes?.includes('missing_inputs'))
}

function formatCapexDisplay(val: number | string | null | undefined, unknownLabel: string, zeroLabel: string): string {
  if (val === null || val === undefined || val === '') return unknownLabel
  const num = Number(val)
  if (!Number.isFinite(num)) return unknownLabel
  if (num === 0) return zeroLabel
  return formatINR(num)
}

function getSolverStatusLabel(
  status: string,
  isOptimal: boolean,
  t: (key: string) => string
): string {
  const s = (status || '').toLowerCase()
  if (s === 'optimal' && isOptimal) return t('planning.solverOptimal')
  if (s === 'heuristic_fallback') return t('planning.solverHeuristic')
  if (s === 'infeasible') return t('planning.solverInfeasible')
  if (s === 'missing_data') return t('planning.solverMissingData')
  if (s === 'timed_out') return t('planning.solverTimedOut')
  return status.replace(/_/g, ' ')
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
  initialMode,
  onToggleIntervention,
  onOpenSimulator,
}) => {
  const { t, lang } = useI18n()
  const isBuyer = role === 'buyer_reviewer'
  const isOwner = role === 'owner'
  const isOperator = role === 'operator'
  const canEdit = isOwner
  const isRestrictedPlanning = isBuyer || (Boolean(role) && !isOwner)

  const [activeTab, setActiveTab] = useState<'planner' | 'tracker'>('planner')
  // Three Modes: Zero Investment, Fixed Budget & Buyer Target
  const [planningMode, setPlanningMode] = useState<LocalPlanningMode>(
    initialMode ??
      (isOperator ? 'buyer_target' : budgetInr === 0 ? 'zero_investment' : 'fixed_budget')
  )
  const [budget, setBudget] = useState<number>(budgetInr ?? (isDemo ? 100000 : 0))
  const [budgetText, setBudgetText] = useState<string>(
    budgetInr !== undefined ? String(budgetInr) : isDemo ? '100000' : '0'
  )
  const [tariffText, setTariffText] = useState<string>(
    tariffInr !== undefined ? String(tariffInr) : isDemo ? '8' : ''
  )
  // 5 Supplier Objectives ONLY (no min_investment_for_target — Phase 2 Buyer Target mode)
  const [objective, setObjective] = useState<OptimizationObjective>('shortest_payback')
  const [carbonWeight, setCarbonWeight] = useState<number>(0.5)
  const [advancedOpen, setAdvancedOpen] = useState(false)
  const [lifetimeYears, setLifetimeYears] = useState<number>(10)
  const [discountRate, setDiscountRate] = useState<number>(8)
  const [factorOverride, setFactorOverride] = useState<string>(
    electricityFactor !== undefined ? String(electricityFactor) : ''
  )
  const [baselineKwhText, setBaselineKwhText] = useState<string>(
    baselineAnnualKwh !== undefined ? String(baselineAnnualKwh) : ''
  )
  // Optional portfolio constraints
  const [maxDowntimeText, setMaxDowntimeText] = useState('')
  const [maxLeadTimeText, setMaxLeadTimeText] = useState('')
  const [maxDeadlineDate, setMaxDeadlineDate] = useState('')
  const [maxPaybackText, setMaxPaybackText] = useState('')
  const [maxProductionImpact, setMaxProductionImpact] = useState<string>('__none__')
  const [overlapMode, setOverlapMode] = useState<'disallow_multiple' | 'allow_all_unmodeled'>(
    'disallow_multiple'
  )

  const [optionList, setOptionList] = useState<{
    key: string
    options: UpgradeOption[]
    error?: Error
  } | null>(null)
  const [optResult, setOptResult] = useState<BudgetOptimizationResult | null>(null)
  const [checklists, setChecklists] = useState<OperationalChecklistItem[]>([])
  const [checklistsDisclaimer, setChecklistsDisclaimer] = useState<string>('')
  const [checklistsOpen, setChecklistsOpen] = useState(true)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<ApiError | Error | null>(null)
  const [reloadNonce, setReloadNonce] = useState(0)

  // Option CRUD Dialog
  const [optionDialogOpen, setOptionDialogOpen] = useState(false)
  const [editingOption, setEditingOption] = useState<UpgradeOption | null>(null)
  const [optionForm, setOptionForm] = useState<OptionFormState>(EMPTY_OPTION_FORM)
  const [optionFormError, setOptionFormError] = useState<string | null>(null)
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

  // Buyer Target mode state
  const [targets, setTargets] = useState<BuyerTarget[]>([])
  const [targetsLoading, setTargetsLoading] = useState(false)
  const [targetsError, setTargetsError] = useState<string | null>(null)
  const [targetsNonce, setTargetsNonce] = useState(0)
  const [selectedTargetId, setSelectedTargetId] = useState<string | null>(null)
  const [targetRevisions, setTargetRevisions] = useState<BuyerTargetRevision[]>([])
  const [targetRevsLoading, setTargetRevsLoading] = useState(false)

  // Owner-only private feasibility eval state
  const [evalBudgetText, setEvalBudgetText] = useState('')
  const [evalTariffText, setEvalTariffText] = useState('')
  const [evalFactorText, setEvalFactorText] = useState('')
  const [evalDiscountPctText, setEvalDiscountPctText] = useState('10')
  const [evalLifetimeText, setEvalLifetimeText] = useState('10')
  const [evalRefDate, setEvalRefDate] = useState('')
  const [evalResult, setEvalResult] = useState<TargetEvaluationResult | null>(null)
  const [evaluating, setEvaluating] = useState(false)
  const [evalError, setEvalError] = useState<string | null>(null)

  // Counterproposal preview & explicit approval dialog state (owner only)
  const [counterOpen, setCounterOpen] = useState(false)
  const [counterPctText, setCounterPctText] = useState('')
  const [counterDeadline, setCounterDeadline] = useState('')
  const [counterPeriodLabel, setCounterPeriodLabel] = useState('')
  const [counterMessage, setCounterMessage] = useState('')
  const [counterReEval, setCounterReEval] = useState(false)
  const [counterPrivateNote, setCounterPrivateNote] = useState('')
  const [counterReason, setCounterReason] = useState('')
  const [counterPreview, setCounterPreview] = useState<CounterProposalPreviewResponse | null>(null)
  const [counterApproved, setCounterApproved] = useState(false)
  const [counterPreviewLoading, setCounterPreviewLoading] = useState(false)
  const [counterSubmitting, setCounterSubmitting] = useState(false)
  const [counterError, setCounterError] = useState<string | null>(null)

  // Mark Achieved measured-evidence gate dialog (owner only)
  const [achievedOpen, setAchievedOpen] = useState(false)
  const [achSnapshotId, setAchSnapshotId] = useState('')
  const [achPeriodId, setAchPeriodId] = useState('')
  const [achImplIdsText, setAchImplIdsText] = useState('')
  const [achReason, setAchReason] = useState('')
  const [achPrivNote, setAchPrivNote] = useState('')
  const [achError, setAchError] = useState<string | null>(null)
  const [achSubmitting, setAchSubmitting] = useState(false)

  useEffect(() => {
    if (initialMode) {
      setPlanningMode(initialMode)
    }
  }, [initialMode])

  useEffect(() => {
    if (budgetInr !== undefined && Number.isFinite(budgetInr)) {
      setBudget(budgetInr)
      setBudgetText(String(budgetInr))
    }
  }, [budgetInr])

  useEffect(() => {
    setTariffText(tariffInr !== undefined ? String(tariffInr) : isDemo ? '8' : '')
  }, [tariffInr, isDemo])

  useEffect(() => {
    if (electricityFactor !== undefined && Number.isFinite(electricityFactor)) {
      setFactorOverride(String(electricityFactor))
    }
  }, [electricityFactor])

  const optionListKey = JSON.stringify([orgId, facilityId, reloadNonce])
  const currentOptionList = optionList?.key === optionListKey ? optionList : null
  const options = currentOptionList?.options ?? []
  const parsedTariff = parseNumberIN(tariffText)
  const tariff = parsedTariff !== null && parsedTariff > 0 ? parsedTariff : null
  // The API requires a workspace tariff for empty portfolios or electricity options.
  // This screen requests a common tariff override when evaluating options.
  const waitingForOptions = tariff === null && currentOptionList === null
  const optionListError = tariff === null ? currentOptionList?.error : undefined
  const needsTariff =
    tariff === null &&
    !waitingForOptions &&
    !optionListError &&
    (options.length === 0 ||
      options.some((option) => option.monthly_kwh_saved !== null || option.monthly_savings_json != null))

  useEffect(() => {
    if (isRestrictedPlanning || !orgId) return
    const controller = new AbortController()
    listUpgradeOptions(facilityId, { signal: controller.signal })
      .then((res) => {
        if (!controller.signal.aborted) {
          setOptionList({ key: optionListKey, options: res })
        }
      })
      .catch((err) => {
        if (!controller.signal.aborted) {
          setOptionList({
            key: optionListKey,
            options: [],
            error: err instanceof Error ? err : new Error(t('errors.network')),
          })
        }
      })
    getOperationalChecklists({ signal: controller.signal })
      .then((res) => {
        setChecklists(res.checklists || [])
        setChecklistsDisclaimer(res.disclaimer || '')
      })
      .catch(() => {
        // Fall back to checklists returned by optimize response if present
      })
    return () => controller.abort()
  }, [orgId, facilityId, isRestrictedPlanning, optionListKey, t])

  const effectiveBudget = planningMode === 'zero_investment' ? 0 : Math.max(0, budget)

  useEffect(() => {
    if (
      isRestrictedPlanning || !orgId || planningMode === 'buyer_target' ||
      waitingForOptions || optionListError || needsTariff
    ) {
      setOptResult(null)
      setError(null)
      setLoading(false)
      return
    }
    const controller = new AbortController()
    setLoading(true)
    setError(null)
    const parsedFactor = parseNumberIN(factorOverride)
    const parsedBaseline = parseNumberIN(baselineKwhText)
    const parsedDowntime = parseNumberIN(maxDowntimeText)
    const parsedLeadTime = parseNumberIN(maxLeadTimeText)
    const parsedMaxPayback = parseNumberIN(maxPaybackText)

    optimizeUpgrades(
      {
        facility_id: facilityId || null,
        period_id: periodId || null,
        planning_mode: planningMode as Extract<PlanningMode, 'zero_investment' | 'fixed_budget'>,
        budget_inr: effectiveBudget,
        tariff_inr_per_kwh: tariff,
        objective,
        carbon_weight: carbonWeight,
        lifetime_years: lifetimeYears > 0 ? lifetimeYears : 10,
        discount_rate_pct: discountRate,
        baseline_annual_kwh: parsedBaseline !== null && parsedBaseline >= 0 ? parsedBaseline : null,
        electricity_factor_kg_per_kwh:
          parsedFactor !== null && parsedFactor > 0 ? parsedFactor : null,
        max_downtime_hours: parsedDowntime !== null && parsedDowntime >= 0 ? parsedDowntime : null,
        max_lead_time_days:
          parsedLeadTime !== null && parsedLeadTime >= 0 ? Math.round(parsedLeadTime) : null,
        max_deadline_date: maxDeadlineDate || null,
        max_payback_months: parsedMaxPayback !== null && parsedMaxPayback >= 0 ? parsedMaxPayback : null,
        max_production_impact: maxProductionImpact === '__none__' ? null : maxProductionImpact,
        overlap_mode: overlapMode,
        include_checklists: true,
        language: lang,
      },
      { signal: controller.signal }
    )
      .then((res) => {
        if (controller.signal.aborted) return
        setOptResult(res)
        if (res.checklists && res.checklists.length > 0) {
          setChecklists((prev) => (prev.length === 0 ? res.checklists! : prev))
        }
      })
      .catch((err) => {
        if (controller.signal.aborted) return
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
    planningMode,
    effectiveBudget,
    tariff,
    waitingForOptions,
    optionListError,
    needsTariff,
    objective,
    carbonWeight,
    lifetimeYears,
    discountRate,
    factorOverride,
    baselineKwhText,
    maxDowntimeText,
    maxLeadTimeText,
    maxDeadlineDate,
    maxPaybackText,
    maxProductionImpact,
    overlapMode,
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

  // Load Buyer Targets for supplier roles (owner: full, operator: read-only stripped)
  useEffect(() => {
    if (isBuyer || !orgId || planningMode !== 'buyer_target') return
    const controller = new AbortController()
    setTargetsLoading(true)
    setTargetsError(null)
    listTargets({ facility_id: facilityId || undefined }, { signal: controller.signal })
      .then((rows) => {
        setTargets(rows)
        setSelectedTargetId((prev) => {
          if (prev && rows.some((r) => r.id === prev)) return prev
          return rows[0]?.id ?? null
        })
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setTargetsError(err instanceof Error ? err.message : t('errors.generic'))
      })
      .finally(() => {
        if (!controller.signal.aborted) setTargetsLoading(false)
      })
    return () => controller.abort()
  }, [isBuyer, orgId, facilityId, planningMode, targetsNonce, t])

  const selectedTarget = useMemo(
    () => targets.find((tg) => tg.id === selectedTargetId) ?? null,
    [targets, selectedTargetId]
  )

  useEffect(() => {
    if (!selectedTarget) {
      setEvalResult(null)
      setTargetRevisions([])
      return
    }
    setEvalResult(isOwner ? selectedTarget.supplier_private_plan_json ?? null : null)
    setEvalError(null)
    const controller = new AbortController()
    setTargetRevsLoading(true)
    listTargetRevisions(selectedTarget.id, { signal: controller.signal })
      .then((revs) => setTargetRevisions(revs))
      .catch(() => {
        if (!controller.signal.aborted) setTargetRevisions([])
      })
      .finally(() => {
        if (!controller.signal.aborted) setTargetRevsLoading(false)
      })
    return () => controller.abort()
  }, [selectedTarget, isOwner, targetsNonce])

  const allEvaluated = useMemo<EvaluatedUpgradeOption[]>(() => {
    if (!optResult) return []
    return [...optResult.eligible_options, ...optResult.ineligible_options]
  }, [optResult])

  // Scatter chart excludes options with unknown capex (null) or missing carbon factor (null)
  const { scatterData, omittedFromScatter } = useMemo(() => {
    const plotted: Array<{
      title: string
      upfrontCost: number
      avoidedTco2e: number
      annualSavings: number
      eligible: boolean
      selected: boolean
    }> = []
    let omitted = 0
    const selectedSet = new Set(optResult?.selected_option_ids || [])
    for (const item of allEvaluated) {
      const capexRaw = item.option.upfront_cost_inr
      const co2 = item.annual_avoided_tco2e
      if (
        capexRaw === null ||
        capexRaw === undefined ||
        capexRaw === '' ||
        co2 === null ||
        co2 === undefined ||
        !Number.isFinite(Number(capexRaw)) ||
        !Number.isFinite(co2)
      ) {
        omitted += 1
        continue
      }
      plotted.push({
        title: item.option.title,
        upfrontCost: Number(capexRaw),
        avoidedTco2e: co2,
        annualSavings: item.annual_net_savings_inr,
        eligible: item.eligible,
        selected: selectedSet.has(item.option.id),
      })
    }
    return { scatterData: plotted, omittedFromScatter: omitted }
  }, [allEvaluated, optResult?.selected_option_ids])

  const sliderMax = Math.max(500000, Math.ceil(budget / 50000) * 50000)

  const handleOpenCreateOption = () => {
    setEditingOption(null)
    setOptionForm({
      ...EMPTY_OPTION_FORM,
      is_zero_investment_candidate: planningMode === 'zero_investment',
    })
    setOptionFormError(null)
    setOptionDialogOpen(true)
  }

  const handleOpenEditOption = (opt: UpgradeOption) => {
    setEditingOption(opt)
    setOptionForm({
      title: opt.title,
      category: opt.category || 'custom',
      action_type: opt.action_type || 'equipment_upgrade',
      description: opt.description || '',
      // CRITICAL: keep null as '' (blank), explicit 0 as '0'!
      upfront_cost_inr:
        opt.upfront_cost_inr === null || opt.upfront_cost_inr === undefined
          ? ''
          : String(opt.upfront_cost_inr),
      monthly_kwh_saved:
        opt.monthly_kwh_saved === null || opt.monthly_kwh_saved === undefined
          ? ''
          : String(opt.monthly_kwh_saved),
      extra_annual_cost_inr: String(opt.extra_annual_cost_inr ?? '0'),
      lifetime_years: String(opt.lifetime_years ?? '10'),
      is_zero_investment_candidate: Boolean(opt.is_zero_investment_candidate),
      is_mandatory: Boolean(opt.is_mandatory),
      is_tariff_shift_only: Boolean(opt.is_tariff_shift_only),
      lead_time_days:
        opt.lead_time_days !== null && opt.lead_time_days !== undefined
          ? String(opt.lead_time_days)
          : '',
      deadline_date: opt.deadline_date || '',
      downtime_hours:
        opt.downtime_hours !== null && opt.downtime_hours !== undefined
          ? String(opt.downtime_hours)
          : '',
      payback_ceiling_months:
        opt.payback_ceiling_months !== null && opt.payback_ceiling_months !== undefined
          ? String(opt.payback_ceiling_months)
          : '',
      production_impact_note: opt.production_impact_note || '',
      risks_note: opt.risks_note || '',
      implementation_steps_text: arrayOrObjToLines(opt.implementation_steps_json),
      required_inputs_text: arrayOrObjToLines(opt.required_inputs_json),
      verification_method: opt.verification_method || '',
      depends_on_id: opt.depends_on_id || opt.depends_on?.[0] || '',
      mutually_exclusive_group: opt.mutually_exclusive_group || '',
      compatibility_group: opt.compatibility_group || '',
      overlap_group: opt.overlap_group || '',
      avoided_fuel_json: opt.avoided_fuel_json ?? null,
      avoided_material_json: opt.avoided_material_json ?? null,
      evidence_source: opt.evidence_source || '',
    })
    setOptionFormError(null)
    setOptionDialogOpen(true)
  }

  const handleSaveOption = async (e: React.FormEvent) => {
    e.preventDefault()
    setOptionFormError(null)
    if (!optionForm.title.trim()) {
      setOptionFormError('Title is required.')
      return
    }
    // CRITICAL: blank upfront cost -> null (unknown), explicit '0' -> 0!
    const upfront =
      optionForm.upfront_cost_inr.trim() === ''
        ? null
        : parseNumberIN(optionForm.upfront_cost_inr)
    if (upfront !== null && upfront < 0) {
      setOptionFormError('Upfront cost must be blank (unknown), 0, or positive.')
      return
    }
    const monthlyKwh =
      optionForm.monthly_kwh_saved.trim() === ''
        ? null
        : parseNumberIN(optionForm.monthly_kwh_saved)
    if (monthlyKwh !== null && monthlyKwh < 0) {
      setOptionFormError('Monthly kWh saved cannot be negative.')
      return
    }
    const extraAnnual = parseNumberIN(optionForm.extra_annual_cost_inr) ?? 0
    const life = parseNumberIN(optionForm.lifetime_years) ?? 10
    const leadDaysRaw = optionForm.lead_time_days.trim()
    const leadDays = leadDaysRaw === '' ? null : parseNumberIN(leadDaysRaw)
    const downtimeRaw = optionForm.downtime_hours.trim()
    const downtimeHours = downtimeRaw === '' ? null : parseNumberIN(downtimeRaw)
    const pbCeilRaw = optionForm.payback_ceiling_months.trim()
    const pbCeil = pbCeilRaw === '' ? null : parseNumberIN(pbCeilRaw)

    setSavingOption(true)
    try {
      const payload = {
        facility_id: facilityId || null,
        title: optionForm.title.trim(),
        category: optionForm.category || 'custom',
        action_type: optionForm.action_type || null,
        description: optionForm.description.trim() || null,
        upfront_cost_inr: upfront,
        monthly_kwh_saved: monthlyKwh,
        extra_annual_cost_inr: extraAnnual,
        lifetime_years: Math.max(1, Math.round(life)),
        is_zero_investment_candidate: optionForm.is_zero_investment_candidate,
        is_mandatory: optionForm.is_mandatory,
        is_tariff_shift_only: optionForm.is_tariff_shift_only,
        lead_time_days: leadDays !== null ? Math.max(0, Math.round(leadDays)) : null,
        deadline_date: optionForm.deadline_date || null,
        downtime_hours: downtimeHours !== null ? Math.max(0, downtimeHours) : null,
        payback_ceiling_months: pbCeil !== null ? Math.max(0, pbCeil) : null,
        production_impact_note: optionForm.production_impact_note.trim() || null,
        risks_note: optionForm.risks_note.trim() || null,
        implementation_steps_json: linesToArray(optionForm.implementation_steps_text),
        required_inputs_json: linesToArray(optionForm.required_inputs_text),
        verification_method: optionForm.verification_method.trim() || null,
        depends_on_id: optionForm.depends_on_id || null,
        depends_on: optionForm.depends_on_id ? [optionForm.depends_on_id] : [],
        mutually_exclusive_group: optionForm.mutually_exclusive_group.trim() || null,
        compatibility_group: optionForm.compatibility_group.trim() || null,
        overlap_group: optionForm.overlap_group.trim() || null,
        avoided_fuel_json: optionForm.avoided_fuel_json,
        avoided_material_json: optionForm.avoided_material_json,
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

  const handleEvaluateTarget = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!selectedTarget || !isOwner) return
    setEvalError(null)
    const parsedBudget =
      evalBudgetText.trim() === '' ? null : parseNumberIN(evalBudgetText)
    if (evalBudgetText.trim() !== '' && (parsedBudget === null || parsedBudget < 0)) {
      setEvalError(lang === 'hi' ? 'बजट खाली, 0 या धनात्मक होना चाहिए।' : 'Budget must be blank, 0, or positive.')
      return
    }
    const parsedTariff =
      evalTariffText.trim() === '' ? null : parseNumberIN(evalTariffText)
    if (evalTariffText.trim() !== '' && (parsedTariff === null || parsedTariff <= 0)) {
      setEvalError(lang === 'hi' ? 'टैरिफ़ धनात्मक होना चाहिए।' : 'Electricity tariff must be > 0.')
      return
    }
    const parsedFactor =
      evalFactorText.trim() === '' ? null : parseNumberIN(evalFactorText)
    if (evalFactorText.trim() !== '' && (parsedFactor === null || parsedFactor <= 0)) {
      setEvalError(lang === 'hi' ? 'उत्सर्जन कारक धनात्मक होना चाहिए।' : 'Electricity factor must be > 0.')
      return
    }
    const discPct = parseNumberIN(evalDiscountPctText) ?? 10
    const lifeYrs = Math.max(1, Math.round(parseNumberIN(evalLifetimeText) ?? 10))
    setEvaluating(true)
    try {
      const res = await evaluateTarget(selectedTarget.id, {
        budget_inr: parsedBudget,
        electricity_tariff_inr_per_kwh: parsedTariff,
        electricity_factor_kg_per_kwh: parsedFactor,
        discount_rate: Math.min(1, Math.max(0, discPct / 100)),
        lifetime_years: lifeYrs,
        reference_date: evalRefDate || null,
        persist_private: true,
      })
      setEvalResult(res)
      setTargetsNonce((n) => n + 1)
      toast.success(
        lang === 'hi' ? 'निजी व्यवहार्यता मूल्यांकन पूर्ण।' : 'Private feasibility evaluation saved.'
      )
    } catch (err) {
      setEvalError(err instanceof Error ? err.message : t('errors.generic'))
    } finally {
      setEvaluating(false)
    }
  }

  const handleOpenCounterDialog = () => {
    if (!selectedTarget || !isOwner) return
    const bestAltPct = getEvalNumber(
      (evalResult?.best_feasible_alternative as Record<string, unknown> | null | undefined)?.achievable_reduction_pct
    )
    setCounterPctText(bestAltPct !== null ? String(bestAltPct) : String(selectedTarget.reduction_pct))
    setCounterDeadline(selectedTarget.deadline_date ?? '')
    setCounterPeriodLabel(selectedTarget.target_period_label ?? '')
    setCounterMessage('')
    setCounterReEval(false)
    setCounterPrivateNote('')
    setCounterReason('')
    setCounterPreview(null)
    setCounterApproved(false)
    setCounterError(null)
    setCounterOpen(true)
  }

  const resetCounterPreview = () => {
    setCounterPreview(null)
    setCounterApproved(false)
    setCounterError(null)
  }

  const buildCounterBasePayload = () => ({
    proposed_reduction_pct:
      counterPctText.trim() === '' ? null : parseNumberIN(counterPctText),
    proposed_deadline_date: counterDeadline || null,
    proposed_target_period_label: counterPeriodLabel.trim() || null,
    supplier_message: counterMessage.trim() || null,
    re_evaluate: counterReEval,
    budget_inr: evalBudgetText.trim() === '' ? null : parseNumberIN(evalBudgetText),
    electricity_tariff_inr_per_kwh:
      evalTariffText.trim() === '' ? null : parseNumberIN(evalTariffText),
    electricity_factor_kg_per_kwh:
      evalFactorText.trim() === '' ? null : parseNumberIN(evalFactorText),
    reference_date: evalRefDate || null,
  })

  const handlePreviewCounter = async () => {
    if (!selectedTarget || !isOwner) return
    setCounterError(null)
    setCounterApproved(false)
    setCounterPreviewLoading(true)
    try {
      const preview = await previewTargetCounter(selectedTarget.id, buildCounterBasePayload())
      setCounterPreview(preview)
    } catch (err) {
      setCounterError(err instanceof Error ? err.message : t('errors.generic'))
    } finally {
      setCounterPreviewLoading(false)
    }
  }

  const handleSubmitCounter = async () => {
    if (!selectedTarget || !isOwner || !counterPreview || !counterApproved) return
    setCounterError(null)
    setCounterSubmitting(true)
    try {
      await submitTargetCounter(selectedTarget.id, {
        ...buildCounterBasePayload(),
        explicit_approval: true,
        supplier_private_note: counterPrivateNote.trim() || null,
        change_reason: counterReason.trim() || null,
        version: counterPreview.target_version ?? selectedTarget.version,
      })
      toast.success(
        lang === 'hi' ? 'स्वीकृत प्रति-प्रस्ताव खरीदार को भेजा गया।' : 'Approved counterproposal sent to buyer.'
      )
      setCounterOpen(false)
      setTargetsNonce((n) => n + 1)
    } catch (err) {
      setCounterError(err instanceof Error ? err.message : t('errors.generic'))
    } finally {
      setCounterSubmitting(false)
    }
  }

  const handleDirectTargetTransition = async (nextStatus: TargetStatus) => {
    if (!selectedTarget || !isOwner) return
    if (nextStatus === 'achieved') {
      setAchSnapshotId('')
      setAchPeriodId('')
      setAchImplIdsText('')
      setAchReason('')
      setAchPrivNote('')
      setAchError(null)
      setAchievedOpen(true)
      return
    }
    try {
      await transitionTarget(selectedTarget.id, {
        target_status: nextStatus,
        change_reason: `Status updated to ${nextStatus}.`,
        version: selectedTarget.version,
      })
      toast.success(
        lang === 'hi' ? `लक्ष्य स्थिति अपडेट: ${nextStatus}` : `Target transitioned to ${nextStatus}.`
      )
      setTargetsNonce((n) => n + 1)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('errors.generic'))
    }
  }

  const handleConfirmAchieved = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!selectedTarget || !isOwner) return
    setAchError(null)
    setAchSubmitting(true)
    try {
      const implIds = achImplIdsText
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean)
      await transitionTarget(selectedTarget.id, {
        target_status: 'achieved',
        evidence_snapshot_id: achSnapshotId.trim() || null,
        evidence_period_id: achPeriodId.trim() || null,
        evidence_implementation_ids: implIds.length > 0 ? implIds : null,
        change_reason: achReason.trim() || 'Verified measured achievement.',
        supplier_private_note: achPrivNote.trim() || null,
        version: selectedTarget.version,
      })
      toast.success(
        lang === 'hi' ? 'लक्ष्य को मापे गए साक्ष्य के साथ प्राप्त चिह्नित किया गया।' : 'Target marked achieved with measured evidence.'
      )
      setAchievedOpen(false)
      setTargetsNonce((n) => n + 1)
    } catch (err) {
      setAchError(err instanceof Error ? err.message : t('errors.generic'))
    } finally {
      setAchSubmitting(false)
    }
  }

  if (isBuyer) {
    return <ErrorState kind="permission" message={t('errors.forbidden')} />
  }

  const portfolio = optResult?.portfolio
  const portfolioExplanation =
    lang === 'hi'
      ? optResult?.summary_hi || portfolio?.explanation_hi || optResult?.summary_en
      : optResult?.summary_en || portfolio?.explanation_en
  const activeChecklists =
    checklists.length > 0 ? checklists : optResult?.checklists || []

  return (
    <div className="space-y-5 min-w-0">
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
              {/* Controls Card: Zero Investment, Fixed Budget & Buyer Target modes */}
              <Card>
                <CardContent className="pt-5 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div
                      className="inline-flex flex-wrap rounded-lg border border-border bg-muted p-0.5"
                      role="group"
                      aria-label="Planning mode"
                    >
                      <button
                        type="button"
                        onClick={() => setPlanningMode('zero_investment')}
                        className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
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
                        className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                          planningMode === 'fixed_budget'
                            ? 'bg-card text-foreground shadow-sm'
                            : 'text-muted-foreground hover:text-foreground'
                        }`}
                      >
                        {t('planning.modeFixedBudget')}
                      </button>
                      <button
                        type="button"
                        onClick={() => setPlanningMode('buyer_target')}
                        className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                          planningMode === 'buyer_target'
                            ? 'bg-card text-foreground shadow-sm'
                            : 'text-muted-foreground hover:text-foreground'
                        }`}
                      >
                        <Target className="h-3.5 w-3.5" aria-hidden="true" />
                        {t('targets.modeTab')}
                      </button>
                    </div>
                    <Badge variant="outline" className="text-[11px]">
                      {planningMode === 'buyer_target'
                        ? isOwner
                          ? t('targets.privateBadge')
                          : lang === 'hi'
                            ? 'केवल पढ़ने हेतु'
                            : 'Read-only view'
                        : planningMode === 'zero_investment'
                          ? t('planning.explicitZeroCapex')
                          : `${t('planning.budgetLabel')}: ${formatINR(effectiveBudget)}`}
                    </Badge>
                  </div>

                  {planningMode === 'buyer_target' ? null : isRestrictedPlanning ? (
                    <ErrorState
                      kind="permission"
                      message={
                        lang === 'hi'
                          ? 'अपग्रेड योजना, व्यावसायिक लागत और कार्यान्वयन ट्रैकिंग केवल संस्था स्वामी के लिए हैं। आप खरीदार लक्ष्य टैब देख सकते हैं।'
                          : 'Upgrade planning, commercial costs, and implementation tracking are restricted to organisation owners. Switch to Buyer Target to view non-financial summaries.'
                      }
                    />
                  ) : (
                  <>
                  <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                    {/* Budget Input + Slider */}
                    <div className="space-y-2">
                      <div className="flex items-center justify-between gap-2">
                        <Label htmlFor="planner-budget-input" className="text-xs font-semibold">
                          {t('planning.budgetLabel')}
                        </Label>
                        <span className="text-xs font-medium text-muted-foreground tabular-nums">
                          {formatINR(effectiveBudget)}
                        </span>
                      </div>
                      <Input
                        id="planner-budget-input"
                        type="number"
                        min={0}
                        step={1000}
                        disabled={planningMode === 'zero_investment'}
                        value={planningMode === 'zero_investment' ? '0' : budgetText}
                        onChange={(e) => {
                          setBudgetText(e.target.value)
                          const parsed = parseNumberIN(e.target.value)
                          if (parsed !== null && parsed >= 0) setBudget(parsed)
                        }}
                        className="tabular-nums"
                      />
                      <Slider
                        value={[Math.min(effectiveBudget, sliderMax)]}
                        min={0}
                        max={sliderMax}
                        step={5000}
                        disabled={planningMode === 'zero_investment'}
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
                        onChange={(e) => setTariffText(e.target.value)}
                        aria-describedby="planner-tariff-help"
                        className="tabular-nums"
                      />
                      <p id="planner-tariff-help" className="text-[11px] text-muted-foreground">
                        {needsTariff ? t('planning.enterTariff') : t('planning.tariffHelp')}
                      </p>
                    </div>

                    {/* 5 Supplier Objectives */}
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
                          <SelectItem value="balanced_cost_carbon">
                            {t('planning.objBalanced')}
                          </SelectItem>
                        </SelectContent>
                      </Select>
                      {objective === 'balanced_cost_carbon' ? (
                        <div className="space-y-1 pt-1">
                          <div className="flex justify-between text-[11px] tabular-nums">
                            <span>{t('planning.carbonWeightLabel')}</span>
                            <span className="font-semibold">
                              Cost {Math.round((1 - carbonWeight) * 100)}% / CO₂e{' '}
                              {Math.round(carbonWeight * 100)}%
                            </span>
                          </div>
                          <Slider
                            value={[carbonWeight]}
                            min={0}
                            max={1}
                            step={0.05}
                            aria-label={t('planning.carbonWeightLabel')}
                            onValueChange={([v]) => setCarbonWeight(v)}
                          />
                        </div>
                      ) : null}
                    </div>
                  </div>

                  {/* Expandable Assumptions & Portfolio Constraints */}
                  <Collapsible open={advancedOpen} onOpenChange={setAdvancedOpen}>
                    <CollapsibleTrigger asChild>
                      <Button type="button" variant="ghost" size="sm" className="px-2 text-xs">
                        {advancedOpen ? (
                          <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
                        ) : (
                          <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
                        )}
                        {t('planning.advancedAssumptions')} &amp; {t('planning.constraintsTitle')}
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
                            onChange={(e) =>
                              setLifetimeYears(Math.max(1, Number(e.target.value) || 10))
                            }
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
                            onChange={(e) =>
                              setDiscountRate(Math.max(0, Number(e.target.value) || 0))
                            }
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
                            step={0.001}
                            value={factorOverride}
                            onChange={(e) => setFactorOverride(e.target.value)}
                            placeholder="Optional (fuel-only works)"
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
                        <div className="space-y-1">
                          <Label htmlFor="adv-downtime" className="text-xs">
                            Max downtime (hours)
                          </Label>
                          <Input
                            id="adv-downtime"
                            type="number"
                            min={0}
                            step={0.5}
                            value={maxDowntimeText}
                            onChange={(e) => setMaxDowntimeText(e.target.value)}
                            placeholder="Optional"
                            className="tabular-nums"
                          />
                        </div>
                        <div className="space-y-1">
                          <Label htmlFor="adv-leadtime" className="text-xs">
                            Max lead time (days)
                          </Label>
                          <Input
                            id="adv-leadtime"
                            type="number"
                            min={0}
                            step={1}
                            value={maxLeadTimeText}
                            onChange={(e) => setMaxLeadTimeText(e.target.value)}
                            placeholder="Optional"
                            className="tabular-nums"
                          />
                        </div>
                        <div className="space-y-1">
                          <Label htmlFor="adv-deadline" className="text-xs">
                            Max deadline date
                          </Label>
                          <Input
                            id="adv-deadline"
                            type="date"
                            value={maxDeadlineDate}
                            onChange={(e) => setMaxDeadlineDate(e.target.value)}
                          />
                        </div>
                        <div className="space-y-1">
                          <Label htmlFor="adv-payback" className="text-xs">
                            {t('planning.paybackCeilingMonths')}
                          </Label>
                          <Input
                            id="adv-payback"
                            type="number"
                            min={0}
                            step={1}
                            value={maxPaybackText}
                            onChange={(e) => setMaxPaybackText(e.target.value)}
                            placeholder="Optional"
                            className="tabular-nums"
                          />
                        </div>
                        <div className="space-y-1">
                          <Label htmlFor="adv-impact" className="text-xs">
                            Max production impact
                          </Label>
                          <Select
                            value={maxProductionImpact}
                            onValueChange={setMaxProductionImpact}
                          >
                            <SelectTrigger id="adv-impact">
                              <SelectValue />
                            </SelectTrigger>
                            <SelectContent>
                              <SelectItem value="__none__">No limit</SelectItem>
                              <SelectItem value="none">None</SelectItem>
                              <SelectItem value="low">Low</SelectItem>
                              <SelectItem value="medium">Medium</SelectItem>
                              <SelectItem value="high">High</SelectItem>
                            </SelectContent>
                          </Select>
                        </div>
                        <div className="space-y-1">
                          <Label htmlFor="adv-overlap" className="text-xs">
                            Overlap group mode
                          </Label>
                          <Select
                            value={overlapMode}
                            onValueChange={(v) =>
                              setOverlapMode(v as 'disallow_multiple' | 'allow_all_unmodeled')
                            }
                          >
                            <SelectTrigger id="adv-overlap">
                              <SelectValue />
                            </SelectTrigger>
                            <SelectContent>
                              <SelectItem value="disallow_multiple">
                                Disallow multiple (prevent double-count)
                              </SelectItem>
                              <SelectItem value="allow_all_unmodeled">
                                Allow all unmodeled
                              </SelectItem>
                            </SelectContent>
                          </Select>
                        </div>
                      </div>
                    </CollapsibleContent>
                  </Collapsible>
                  </>
                  )}
                </CardContent>
              </Card>

              {/* BUYER TARGET MODE PANEL */}
              {planningMode === 'buyer_target' ? (
                <div className="space-y-4">
                  {!isOwner ? (
                    <div className="flex items-start gap-2 rounded-lg border border-border bg-muted/40 px-3.5 py-2.5 text-xs text-muted-foreground">
                      <Lock className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                      <span>{t('targets.operatorReadOnly')}</span>
                    </div>
                  ) : null}

                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h2 className="text-sm font-semibold text-foreground">
                      {t('targets.title')} ({targets.length})
                    </h2>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => setTargetsNonce((n) => n + 1)}
                    >
                      <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                      {t('common.refresh')}
                    </Button>
                  </div>

                  {targetsLoading ? (
                    <Skeleton className="h-44 w-full" />
                  ) : targetsError ? (
                    <ErrorState
                      kind="generic"
                      message={targetsError}
                      onRetry={() => setTargetsNonce((n) => n + 1)}
                    />
                  ) : targets.length === 0 ? (
                    <EmptyState
                      icon={<Target className="h-5 w-5" aria-hidden="true" />}
                      title={t('targets.emptyTitle')}
                      description={t('targets.emptyDesc')}
                    />
                  ) : (
                    <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
                      {/* Left: Target list */}
                      <div className="space-y-2.5 lg:col-span-4 min-w-0">
                        {targets.map((tg) => {
                          const active = tg.id === selectedTargetId
                          return (
                            <button
                              key={tg.id}
                              type="button"
                              onClick={() => setSelectedTargetId(tg.id)}
                              className={`w-full rounded-xl border p-3.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${
                                active
                                  ? 'border-primary bg-accent/35 shadow-sm'
                                  : 'border-border bg-card hover:bg-muted/40'
                              }`}
                            >
                              <div className="flex flex-wrap items-center justify-between gap-1.5">
                                <span className="font-semibold text-sm text-foreground break-words">
                                  {tg.title}
                                </span>
                                <StatusBadge status={tg.status} />
                              </div>
                              <div className="mt-1.5 space-y-0.5 text-[11px] text-muted-foreground">
                                <div>
                                  {tg.buyer_label || (lang === 'hi' ? 'खरीदार' : 'Buyer')} ·{' '}
                                  {tg.facility_name || tg.facility_id}
                                </div>
                                <div className="tabular-nums">
                                  {tg.reduction_pct}% ({tg.metric === 'intensity_kg_per_unit' ? t('targets.metricIntensity') : t('targets.metricAbsolute')}) ·{' '}
                                  {tg.target_period_label}
                                </div>
                                <div>
                                  {lang === 'hi' ? 'सं.' : 'Rev'} {tg.current_revision} ·{' '}
                                  {lang === 'hi' ? 'अंतिम तिथि' : 'Deadline'}: {tg.deadline_date || '—'}
                                </div>
                              </div>
                            </button>
                          )
                        })}
                      </div>

                      {/* Right: Selected Target Detail */}
                      <div className="space-y-4 lg:col-span-8 min-w-0">
                        {selectedTarget ? (
                          <>
                            <Card>
                              <CardHeader className="pb-2">
                                <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                                  <div className="space-y-1 min-w-0">
                                    <div className="flex flex-wrap items-center gap-2">
                                      <CardTitle className="text-base">{selectedTarget.title}</CardTitle>
                                      <StatusBadge status={selectedTarget.status} />
                                      <Badge variant="outline" className="text-[10px] tabular-nums">
                                        {lang === 'hi' ? 'सं.' : 'Rev'} {selectedTarget.current_revision}
                                      </Badge>
                                    </div>
                                    <CardDescription>
                                      {selectedTarget.buyer_label || '—'} ·{' '}
                                      {selectedTarget.facility_name || selectedTarget.facility_id}
                                    </CardDescription>
                                  </div>
                                  {isOwner ? (
                                    <div className="flex flex-wrap gap-1.5">
                                      {selectedTarget.status === 'proposed' ? (
                                        <>
                                          <Button
                                            type="button"
                                            size="sm"
                                            onClick={() => handleDirectTargetTransition('accepted')}
                                          >
                                            {t('targets.transitionAccept')}
                                          </Button>
                                          <Button
                                            type="button"
                                            size="sm"
                                            variant="outline"
                                            onClick={handleOpenCounterDialog}
                                          >
                                            <Send className="h-3.5 w-3.5" aria-hidden="true" />
                                            {t('targets.counterTitle')}
                                          </Button>
                                          <Button
                                            type="button"
                                            size="sm"
                                            variant="destructive"
                                            onClick={() => handleDirectTargetTransition('rejected')}
                                          >
                                            {t('targets.transitionReject')}
                                          </Button>
                                        </>
                                      ) : null}
                                      {selectedTarget.status === 'accepted' ? (
                                        <>
                                          <Button
                                            type="button"
                                            size="sm"
                                            variant="outline"
                                            onClick={() => handleDirectTargetTransition('in_progress')}
                                          >
                                            {t('targets.transitionInProgress')}
                                          </Button>
                                          <Button
                                            type="button"
                                            size="sm"
                                            onClick={() => handleDirectTargetTransition('achieved')}
                                          >
                                            {t('targets.transitionAchieved')}
                                          </Button>
                                        </>
                                      ) : null}
                                      {selectedTarget.status === 'in_progress' ? (
                                        <Button
                                          type="button"
                                          size="sm"
                                          onClick={() => handleDirectTargetTransition('achieved')}
                                        >
                                          {t('targets.transitionAchieved')}
                                        </Button>
                                      ) : null}
                                    </div>
                                  ) : null}
                                </div>
                              </CardHeader>
                              <CardContent className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-3">
                                <div>
                                  <span className="text-muted-foreground block">
                                    {lang === 'hi' ? 'आधार अवधि' : 'Baseline period'}
                                  </span>
                                  <span className="font-medium">
                                    {selectedTarget.baseline_period_label || selectedTarget.baseline_period_id}
                                  </span>
                                </div>
                                <div>
                                  <span className="text-muted-foreground block">{t('targets.targetPeriodLabel')}</span>
                                  <span className="font-medium">{selectedTarget.target_period_label}</span>
                                </div>
                                <div>
                                  <span className="text-muted-foreground block">{t('targets.scopes')}</span>
                                  <span className="font-medium">
                                    {selectedTarget.scopes.map((s) => `Scope ${s}`).join(', ')}
                                  </span>
                                </div>
                                <div>
                                  <span className="text-muted-foreground block">{t('targets.metric')}</span>
                                  <span className="font-medium">
                                    {selectedTarget.metric === 'intensity_kg_per_unit'
                                      ? t('targets.metricIntensity')
                                      : t('targets.metricAbsolute')}
                                  </span>
                                </div>
                                <div>
                                  <span className="text-muted-foreground block">{t('targets.reductionPct')}</span>
                                  <span className="font-semibold tabular-nums">
                                    {formatNumberIN(selectedTarget.reduction_pct, 2)}%
                                  </span>
                                </div>
                                <div>
                                  <span className="text-muted-foreground block">{t('targets.deadlineDate')}</span>
                                  <span className="font-medium tabular-nums">
                                    {selectedTarget.deadline_date || '—'}
                                  </span>
                                </div>
                                <div>
                                  <span className="text-muted-foreground block">{t('targets.measurementMethod')}</span>
                                  <span className="font-medium">
                                    {selectedTarget.measurement_method || '—'}
                                  </span>
                                </div>
                                <div>
                                  <span className="text-muted-foreground block">{t('targets.expectedOutputQty')}</span>
                                  <span className="font-medium tabular-nums">
                                    {selectedTarget.expected_output_qty !== null
                                      ? `${formatNumberIN(selectedTarget.expected_output_qty, 2)} ${selectedTarget.expected_output_unit || ''}`
                                      : '—'}
                                  </span>
                                </div>
                                <div>
                                  <span className="text-muted-foreground block">{t('targets.expiresAt')}</span>
                                  <span className="font-medium tabular-nums">
                                    {selectedTarget.expires_at
                                      ? formatDateIN(selectedTarget.expires_at, lang, true)
                                      : '—'}
                                  </span>
                                </div>
                                {selectedTarget.production_requirement_note ? (
                                  <div className="col-span-2 sm:col-span-3">
                                    <span className="text-muted-foreground block">{t('targets.productionNote')}</span>
                                    <span className="text-foreground">
                                      {selectedTarget.production_requirement_note}
                                    </span>
                                  </div>
                                ) : null}
                              </CardContent>
                            </Card>

                            {/* Shared Counterproposal Summary (visible to both owner & operator) */}
                            {selectedTarget.shared_counter_projection ? (
                              <Card className="border-info/40">
                                <CardHeader className="pb-2">
                                  <CardTitle className="text-sm">{t('targets.sharedCounterTitle')}</CardTitle>
                                </CardHeader>
                                <CardContent className="text-xs space-y-1.5">
                                  <div className="flex flex-wrap gap-3 tabular-nums">
                                    <span>
                                      {t('targets.proposedReductionPct')}:{' '}
                                      <strong>
                                        {selectedTarget.shared_counter_projection.proposed_reduction_pct ?? '—'}%
                                      </strong>
                                    </span>
                                    <span>
                                      {t('targets.proposedDeadline')}:{' '}
                                      <strong>
                                        {selectedTarget.shared_counter_projection.proposed_deadline_date || '—'}
                                      </strong>
                                    </span>
                                    <span>
                                      {t('targets.proposedPeriodLabel')}:{' '}
                                      <strong>
                                        {selectedTarget.shared_counter_projection.proposed_target_period_label || '—'}
                                      </strong>
                                    </span>
                                  </div>
                                  {selectedTarget.shared_counter_projection.supplier_message ? (
                                    <p className="text-foreground">
                                      {selectedTarget.shared_counter_projection.supplier_message}
                                    </p>
                                  ) : null}
                                </CardContent>
                              </Card>
                            ) : null}

                            {/* Owner-Only Private Feasibility Evaluation Form & 3-Plan Comparison */}
                            {isOwner ? (
                              <Card className="border-primary/35">
                                <CardHeader className="pb-2">
                                  <div className="flex flex-wrap items-center justify-between gap-2">
                                    <CardTitle className="text-base">{t('targets.evaluateTitle')}</CardTitle>
                                    <Badge variant="warning" className="gap-1">
                                      <Lock className="h-3 w-3" aria-hidden="true" />
                                      {t('targets.privateBadge')}
                                    </Badge>
                                  </div>
                                  <CardDescription>
                                    {t('targets.noPrivateFinancials')}
                                  </CardDescription>
                                </CardHeader>
                                <CardContent className="space-y-4">
                                  <form onSubmit={handleEvaluateTarget} className="space-y-3">
                                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                                      <div className="space-y-1">
                                        <Label htmlFor="te-budget" className="text-xs">{t('targets.budgetOptional')}</Label>
                                        <Input
                                          id="te-budget"
                                          inputMode="decimal"
                                          value={evalBudgetText}
                                          onChange={(e) => setEvalBudgetText(e.target.value)}
                                          placeholder={lang === 'hi' ? 'खाली = असीमित' : 'Blank = unconstrained'}
                                          className="tabular-nums"
                                        />
                                      </div>
                                      <div className="space-y-1">
                                        <Label htmlFor="te-tariff" className="text-xs">{t('targets.tariffOptional')}</Label>
                                        <Input
                                          id="te-tariff"
                                          inputMode="decimal"
                                          value={evalTariffText}
                                          onChange={(e) => setEvalTariffText(e.target.value)}
                                          placeholder={lang === 'hi' ? 'वैकल्पिक (डिफ़ॉल्ट नहीं)' : 'Optional (no default)'}
                                          className="tabular-nums"
                                        />
                                      </div>
                                      <div className="space-y-1">
                                        <Label htmlFor="te-factor" className="text-xs">{t('targets.factorOptional')}</Label>
                                        <Input
                                          id="te-factor"
                                          inputMode="decimal"
                                          value={evalFactorText}
                                          onChange={(e) => setEvalFactorText(e.target.value)}
                                          placeholder={t('common.optional')}
                                          className="tabular-nums"
                                        />
                                      </div>
                                      <div className="space-y-1">
                                        <Label htmlFor="te-disc" className="text-xs">{t('targets.discountRate')}</Label>
                                        <Input
                                          id="te-disc"
                                          inputMode="decimal"
                                          value={evalDiscountPctText}
                                          onChange={(e) => setEvalDiscountPctText(e.target.value)}
                                          className="tabular-nums"
                                        />
                                      </div>
                                      <div className="space-y-1">
                                        <Label htmlFor="te-life" className="text-xs">{t('targets.lifetimeYears')}</Label>
                                        <Input
                                          id="te-life"
                                          inputMode="numeric"
                                          value={evalLifetimeText}
                                          onChange={(e) => setEvalLifetimeText(e.target.value)}
                                          className="tabular-nums"
                                        />
                                      </div>
                                      <div className="space-y-1">
                                        <Label htmlFor="te-ref" className="text-xs">{t('financing.referenceDate')}</Label>
                                        <Input
                                          id="te-ref"
                                          type="date"
                                          value={evalRefDate}
                                          onChange={(e) => setEvalRefDate(e.target.value)}
                                        />
                                      </div>
                                    </div>
                                    {evalError ? (
                                      <p className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive" role="alert">
                                        {evalError}
                                      </p>
                                    ) : null}
                                    <Button type="submit" size="sm" disabled={evaluating}>
                                      {evaluating ? t('common.loadingSection') : t('targets.runEvaluate')}
                                    </Button>
                                  </form>

                                  {evalResult ? (
                                    <div className="space-y-4 border-t border-border pt-4 text-xs">
                                      <div className="flex flex-wrap items-center gap-2">
                                        <StatusBadge status={evalResult.feasibility_status} />
                                        <Badge variant="warning" className="text-[10px]">
                                          {t('targets.privateBadge')}
                                        </Badge>
                                        <StatusBadge status="projected" />
                                      </div>

                                      <p className="rounded-md border border-border bg-muted/30 px-3 py-2 text-foreground leading-relaxed">
                                        {lang === 'hi'
                                          ? evalResult.summary_hi || evalResult.summary_en
                                          : evalResult.summary_en}
                                      </p>

                                      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
                                        <div className="rounded-lg border border-border bg-muted/20 p-2.5">
                                          <span className="text-muted-foreground block">{t('targets.baseline')}</span>
                                          <span className="font-bold tabular-nums">{formatTCO2e(evalResult.baseline_tco2e, 2)}</span>
                                        </div>
                                        <div className="rounded-lg border border-border bg-muted/20 p-2.5">
                                          <span className="text-muted-foreground block">{t('targets.requiredReduction')}</span>
                                          <span className="font-bold tabular-nums">{formatTCO2e(evalResult.required_reduction_tco2e, 2)}</span>
                                        </div>
                                        <div className="rounded-lg border border-border bg-muted/20 p-2.5">
                                          <span className="text-muted-foreground block">{t('targets.targetLimit')}</span>
                                          <span className="font-bold tabular-nums">{formatTCO2e(evalResult.target_limit_tco2e, 2)}</span>
                                        </div>
                                        <div className="rounded-lg border border-border bg-muted/20 p-2.5">
                                          <span className="text-muted-foreground block">{t('targets.achievable')}</span>
                                          <span className="font-bold tabular-nums">{formatTCO2e(getEvalBestAchievable(evalResult), 2)}</span>
                                        </div>
                                        <div className="rounded-lg border border-warning/40 bg-warning-surface/40 p-2.5">
                                          <span className="text-muted-foreground block">{t('targets.remainingGap')}</span>
                                          <span className="font-bold tabular-nums">{formatTCO2e(evalResult.remaining_gap_tco2e, 2)}</span>
                                        </div>
                                        <div className="rounded-lg border border-border bg-muted/20 p-2.5">
                                          <span className="text-muted-foreground block">{t('targets.minInvestment')}</span>
                                          <span className="font-bold tabular-nums">{formatINR(evalResult.min_investment_inr, 2)}</span>
                                        </div>
                                        <div className="rounded-lg border border-border bg-muted/20 p-2.5">
                                          <span className="text-muted-foreground block">{t('targets.additionalFunding')}</span>
                                          <span className="font-bold tabular-nums">{formatINR(evalResult.additional_funding_needed_inr, 2)}</span>
                                        </div>
                                        <div className="rounded-lg border border-border bg-muted/20 p-2.5">
                                          <span className="text-muted-foreground block">{t('planning.annualNetSavings')}</span>
                                          <span className="font-bold tabular-nums">{formatINR(evalResult.annual_net_savings_inr, 2)}</span>
                                        </div>
                                        <div className="rounded-lg border border-border bg-muted/20 p-2.5">
                                          <span className="text-muted-foreground block">{t('planning.paybackMonths')}</span>
                                          <span className="font-bold tabular-nums">
                                            {evalResult.payback_months !== null && evalResult.payback_months !== undefined
                                              ? `${formatNumberIN(evalResult.payback_months, 1)} ${t('planning.months')}`
                                              : '—'}
                                          </span>
                                        </div>
                                        <div className="rounded-lg border border-border bg-muted/20 p-2.5">
                                          <span className="text-muted-foreground block">{t('targets.earliestCompletion')}</span>
                                          <span className="font-bold tabular-nums">{evalResult.earliest_completion_date || '—'}</span>
                                        </div>
                                        <div className="col-span-2 rounded-lg border border-border bg-muted/20 p-2.5">
                                          <span className="text-muted-foreground block">{t('targets.outputEffect')}</span>
                                          <span className="text-foreground">
                                            {evalResult.output_effect?.note || '—'}
                                            {evalResult.output_effect?.downtime_hours !== undefined &&
                                            evalResult.output_effect?.downtime_hours !== null
                                              ? ` (${evalResult.output_effect.downtime_hours} hr)`
                                              : ''}
                                          </span>
                                        </div>
                                      </div>

                                      {evalResult.binding_constraints && evalResult.binding_constraints.length > 0 ? (
                                        <div className="flex flex-wrap items-center gap-1.5">
                                          <span className="font-semibold text-foreground">{t('targets.bindingConstraints')}:</span>
                                          {evalResult.binding_constraints.map((bc) => (
                                            <Badge key={bc} variant="outline" className="text-[10px]">
                                              {bc.replace(/_/g, ' ')}
                                            </Badge>
                                          ))}
                                        </div>
                                      ) : null}

                                      {evalResult.plans_coincide ? (
                                        <div className="rounded-md border border-primary/30 bg-accent/20 px-3 py-2 text-foreground">
                                          <strong>{t('targets.plansCoincide')}</strong>{' '}
                                          {lang === 'hi'
                                            ? evalResult.plans_coincide_explanation_hi || evalResult.plans_coincide_explanation_en
                                            : evalResult.plans_coincide_explanation_en}
                                        </div>
                                      ) : null}

                                      {/* 3-Plan Comparison Table */}
                                      {evalResult.plans ? (
                                        <div className="overflow-x-auto">
                                          <Table>
                                            <TableHeader>
                                              <TableRow>
                                                <TableHead>{lang === 'hi' ? 'योजना' : 'Plan (private)'}</TableHead>
                                                <TableHead>{t('simulator.solverStatus')}</TableHead>
                                                <TableHead className="text-right">{t('planning.upfrontCost')}</TableHead>
                                                <TableHead className="text-right">{t('planning.annualNetSavings')}</TableHead>
                                                <TableHead className="text-right">{t('planning.avoidedTco2e')}</TableHead>
                                                <TableHead className="text-right">{t('planning.paybackMonths')}</TableHead>
                                                <TableHead>{lang === 'hi' ? 'चयनित विकल्प' : 'Selected'}</TableHead>
                                              </TableRow>
                                            </TableHeader>
                                            <TableBody>
                                              {(
                                                [
                                                  { key: 'min_investment_for_target', label: t('targets.planMinInv') },
                                                  { key: 'max_net_savings', label: t('targets.planMaxNet') },
                                                  { key: 'max_avoided_emissions', label: t('targets.planMaxCo2') },
                                                ] as const
                                              ).map(({ key, label }) => {
                                                const pl = evalResult.plans?.[key]
                                                if (!pl) return null
                                                return (
                                                  <TableRow key={key}>
                                                    <TableCell className="font-medium whitespace-nowrap">{label}</TableCell>
                                                    <TableCell>
                                                      <StatusBadge
                                                        status={pl.solver_status || 'unknown'}
                                                        label={getSolverStatusLabel(
                                                          pl.solver_status || '',
                                                          Boolean(pl.is_globally_optimal),
                                                          t
                                                        )}
                                                      />
                                                    </TableCell>
                                                    <TableCell className="text-right tabular-nums whitespace-nowrap">
                                                      {formatINR(getPlanUpfront(pl), 2)}
                                                    </TableCell>
                                                    <TableCell className="text-right tabular-nums whitespace-nowrap">
                                                      {formatINR(pl.total_annual_net_savings_inr, 2)}
                                                    </TableCell>
                                                    <TableCell className="text-right tabular-nums whitespace-nowrap">
                                                      {formatNumberIN(pl.total_annual_avoided_tco2e, 2)}
                                                    </TableCell>
                                                    <TableCell className="text-right tabular-nums whitespace-nowrap">
                                                      {pl.blended_payback_months !== null && pl.blended_payback_months !== undefined
                                                        ? `${formatNumberIN(pl.blended_payback_months, 1)} ${t('planning.months')}`
                                                        : '—'}
                                                    </TableCell>
                                                    <TableCell className="min-w-[160px] text-[11px] text-muted-foreground">
                                                      {getPlanSelectedLabels(pl).join(', ') || '—'}
                                                    </TableCell>
                                                  </TableRow>
                                                )
                                              })}
                                            </TableBody>
                                          </Table>
                                        </div>
                                      ) : null}

                                      {/* Best Feasible Alternative */}
                                      {evalResult.best_feasible_alternative ? (
                                        <div className="rounded-md border border-border bg-muted/20 p-3 space-y-1">
                                          <strong className="text-foreground block">
                                            {lang === 'hi' ? 'सर्वोत्तम संभव विकल्प' : 'Best feasible alternative'}
                                          </strong>
                                          <p className="text-muted-foreground tabular-nums">
                                            {t('targets.achievable')}:{' '}
                                            {formatTCO2e(getEvalNumber(evalResult.best_feasible_alternative.achievable_reduction_tco2e), 2)} ·{' '}
                                            {t('targets.remainingGap')}:{' '}
                                            {formatTCO2e(getEvalNumber(evalResult.best_feasible_alternative.remaining_gap_tco2e), 2)} ·{' '}
                                            {t('planning.upfrontCost')}:{' '}
                                            {formatINR(getEvalNumber(evalResult.best_feasible_alternative.upfront_cost_inr), 2)}
                                          </p>
                                        </div>
                                      ) : null}
                                    </div>
                                  ) : null}
                                </CardContent>
                              </Card>
                            ) : null}

                            {/* Target Revision History */}
                            <Card>
                              <CardHeader className="pb-2">
                                <CardTitle className="flex items-center gap-2 text-sm">
                                  <History className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
                                  {t('targets.revisions')}
                                </CardTitle>
                              </CardHeader>
                              <CardContent>
                                {targetRevsLoading ? (
                                  <Skeleton className="h-24 w-full" />
                                ) : targetRevisions.length === 0 ? (
                                  <p className="text-xs text-muted-foreground">
                                    {lang === 'hi' ? 'कोई संशोधन नहीं।' : 'No revisions yet.'}
                                  </p>
                                ) : (
                                  <div className="overflow-x-auto">
                                    <Table>
                                      <TableHeader>
                                        <TableRow>
                                          <TableHead>#</TableHead>
                                          <TableHead>{t('common.status')}</TableHead>
                                          <TableHead>{lang === 'hi' ? 'भूमिका' : 'Actor'}</TableHead>
                                          <TableHead>{t('targets.changeReason')}</TableHead>
                                          {isOwner ? <TableHead>{t('targets.privateNote')}</TableHead> : null}
                                          <TableHead>{t('common.date')}</TableHead>
                                        </TableRow>
                                      </TableHeader>
                                      <TableBody>
                                        {targetRevisions.map((rev) => (
                                          <TableRow key={rev.id}>
                                            <TableCell className="tabular-nums font-semibold">{rev.revision}</TableCell>
                                            <TableCell><StatusBadge status={rev.status_at_revision} /></TableCell>
                                            <TableCell className="text-xs">{rev.actor_role}</TableCell>
                                            <TableCell className="text-xs">{rev.change_reason || '—'}</TableCell>
                                            {isOwner ? (
                                              <TableCell className="text-xs text-muted-foreground">
                                                {rev.supplier_private_note || '—'}
                                              </TableCell>
                                            ) : null}
                                            <TableCell className="text-xs tabular-nums whitespace-nowrap">
                                              {rev.created_at ? formatDateIN(rev.created_at, lang, true) : '—'}
                                            </TableCell>
                                          </TableRow>
                                        ))}
                                      </TableBody>
                                    </Table>
                                  </div>
                                )}
                              </CardContent>
                            </Card>
                          </>
                        ) : null}
                      </div>
                    </div>
                  )}
                </div>
              ) : null}

              {planningMode !== 'buyer_target' && !isRestrictedPlanning && optionListError ? (
                <ErrorState
                  message={optionListError.message}
                  onRetry={() => setReloadNonce((n) => n + 1)}
                />
              ) : planningMode !== 'buyer_target' && !isRestrictedPlanning && error ? (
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
              ) : planningMode !== 'buyer_target' && !isRestrictedPlanning && (loading || waitingForOptions) ? (
                <Skeleton className="h-64 w-full" />
              ) : planningMode !== 'buyer_target' && !isRestrictedPlanning && !needsTariff && optResult ? (
                <>
                  {/* Portfolio Summary — ACTUAL Solver Status & Optimality wired from backend! */}
                  <Card className="border-primary/30">
                    <CardHeader className="pb-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <CardTitle className="text-base">
                          {optResult.solver_status === 'optimal' && optResult.is_globally_optimal
                            ? lang === 'hi'
                              ? 'इष्टतम बजट-सीमित पोर्टफोलियो (सटीक सत्यापित)'
                              : 'Optimal budget-constrained portfolio'
                            : optResult.solver_status === 'heuristic_fallback'
                              ? lang === 'hi'
                                ? 'बजट-सीमित ह्यूरिस्टिक पोर्टफोलियो (अनुमानित)'
                                : 'Budget-constrained heuristic portfolio'
                              : t('planning.portfolioSummary')}
                        </CardTitle>
                        <div className="flex flex-wrap items-center gap-1.5">
                          <StatusBadge
                            status={optResult.solver_status}
                            label={getSolverStatusLabel(
                              optResult.solver_status,
                              optResult.is_globally_optimal,
                              t
                            )}
                          />
                          <Badge
                            variant={optResult.verifier_passed ? 'success' : 'destructive'}
                            className="gap-1"
                          >
                            <ShieldCheck className="h-3 w-3" aria-hidden="true" />
                            {optResult.verifier_passed
                              ? t('planning.verifiedBadge')
                              : t('planning.verificationFailed')}
                          </Badge>
                          <Badge variant="outline" className="tabular-nums gap-1 text-[10px]">
                            <Clock className="h-3 w-3" aria-hidden="true" />
                            {t('planning.runtimeMs')}: {formatNumberIN(optResult.runtime_ms, 1)} ms
                          </Badge>
                          <Badge variant="outline" className="tabular-nums text-[10px]">
                            {t('planning.nodesExplored')}: {formatNumberIN(optResult.nodes_explored, 0)}
                          </Badge>
                        </div>
                      </div>
                      {optResult.is_globally_optimal && optResult.solver_status === 'optimal' ? (
                        <CardDescription>
                          {optResult.verifier_passed ? t('planning.checkedPlanNote') : t('planning.verificationFailed')}
                        </CardDescription>
                      ) : (
                        <p className="text-xs text-warning flex items-start gap-1.5 pt-1">
                          <AlertTriangle className="h-3.5 w-3.5 mt-0.5 shrink-0" aria-hidden="true" />
                          <span>{t(
                            optResult.solver_status === 'heuristic_fallback' ? 'disclaimers.heuristicPortfolio'
                              : optResult.solver_status === 'timed_out' ? 'planning.searchTimedOutHint'
                                : 'planning.emptyPlanHint'
                          )}</span>
                        </p>
                      )}
                    </CardHeader>
                    <CardContent className="space-y-3">
                      <div className="grid grid-cols-2 gap-3 lg:grid-cols-6">
                        <div className="rounded-lg border border-border bg-muted/30 p-3">
                          <span className="text-xs text-muted-foreground block">Selected</span>
                          <span className="text-lg font-bold tabular-nums">
                            {optResult.selected_option_ids.length}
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
                            {portfolio?.remaining_budget_inr !== null &&
                            portfolio?.remaining_budget_inr !== undefined
                              ? formatINR(portfolio.remaining_budget_inr)
                              : '—'}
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
                            {t('planning.blendedPayback')}
                          </span>
                          <span className="text-lg font-bold tabular-nums">
                            {(portfolio?.blended_payback_months ??
                              portfolio?.combined_payback_months) !== null &&
                            (portfolio?.blended_payback_months ??
                              portfolio?.combined_payback_months) !== undefined
                              ? `${formatNumberIN(
                                  portfolio?.blended_payback_months ??
                                    portfolio?.combined_payback_months,
                                  1
                                )} ${t('planning.months')}`
                              : '—'}
                          </span>
                        </div>
                        <div className="rounded-lg border border-border bg-muted/30 p-3">
                          <span className="text-xs text-muted-foreground block">
                            {t('planning.avoidedTco2e')}
                          </span>
                          <span className="text-lg font-bold tabular-nums">
                            {portfolio?.total_annual_avoided_tco2e !== null &&
                            portfolio?.total_annual_avoided_tco2e !== undefined
                              ? formatTCO2e(portfolio.total_annual_avoided_tco2e, 2)
                              : 'Pending factor'}
                          </span>
                        </div>
                      </div>

                      {portfolioExplanation ? (
                        <p className="text-sm text-foreground leading-relaxed rounded-lg border border-border bg-background p-3">
                          {portfolioExplanation}
                        </p>
                      ) : null}

                      <div className="flex flex-wrap items-start gap-x-4 gap-y-1 text-xs text-muted-foreground">
                        <span className="inline-flex items-center gap-1.5">
                          <Info className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                          Method: <strong className="text-foreground">{optResult.selection_method}</strong>
                        </span>
                        <span>
                          Grid factor:{' '}
                          <strong className="tabular-nums text-foreground">
                            {optResult.electricity_factor_kg_per_kwh !== null
                              ? `${optResult.electricity_factor_kg_per_kwh} kg CO₂e/kWh`
                              : 'Not supplied'}
                          </strong>
                        </span>
                        <span>
                          Discount: <strong className="tabular-nums text-foreground">{optResult.discount_rate_pct}%</strong>
                        </span>
                        <span>
                          Lifetime: <strong className="tabular-nums text-foreground">{optResult.lifetime_years} yr</strong>
                        </span>
                        {portfolio?.portfolio_irr_pct !== null &&
                        portfolio?.portfolio_irr_pct !== undefined ? (
                          <span>
                            Portfolio IRR:{' '}
                            <strong className="tabular-nums text-foreground">
                              {formatNumberIN(portfolio.portfolio_irr_pct, 1)}%
                            </strong>
                          </span>
                        ) : null}
                      </div>

                      {/* Chosen vs Rejected summary */}
                      {optResult.chosen_actions.length > 0 || optResult.rejected_actions.length > 0 ? (
                        <div className="grid grid-cols-1 gap-3 lg:grid-cols-2 pt-1">
                          <div className="rounded-lg border border-primary/30 bg-accent/20 p-3 space-y-1.5 text-xs">
                            <div className="font-semibold text-foreground flex items-center gap-1.5">
                              <CheckCircle2 className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                              {t('planning.chosenActions')} ({optResult.chosen_actions.length})
                            </div>
                            {optResult.chosen_actions.length === 0 ? (
                              <p className="text-muted-foreground">No actions selected.</p>
                            ) : (
                              <ul className="space-y-1">
                                {optResult.chosen_actions.map((act) => (
                                  <li key={act.option.id} className="flex items-center justify-between gap-2">
                                    <span className="font-medium text-foreground truncate">{act.option.title}</span>
                                    <span className="tabular-nums text-muted-foreground shrink-0">
                                      {formatCapexDisplay(
                                        act.option.upfront_cost_inr,
                                        t('planning.unknownCapex'),
                                        '₹0'
                                      )}{' '}
                                      · {formatINR(act.annual_net_savings_inr)}/yr
                                    </span>
                                  </li>
                                ))}
                              </ul>
                            )}
                          </div>

                          <div className="rounded-lg border border-border bg-muted/20 p-3 space-y-1.5 text-xs">
                            <div className="font-semibold text-foreground">
                              {t('planning.rejectedActions')} ({optResult.rejected_actions.length})
                            </div>
                            {optResult.rejected_actions.length === 0 ? (
                              <p className="text-muted-foreground">No excluded actions.</p>
                            ) : (
                              <ul className="space-y-1.5">
                                {optResult.rejected_actions.map((rej) => (
                                  <li key={rej.id} className="space-y-0.5">
                                    <div className="font-medium text-foreground">{rej.name}</div>
                                    <div className="text-muted-foreground">
                                      {rej.reasons.join(' ')}
                                    </div>
                                    {rej.missing_fields.length > 0 ? (
                                      <div className="flex flex-wrap gap-1 pt-0.5">
                                        <span className="text-[10px] text-warning font-semibold">
                                          {t('planning.missingFields')}:
                                        </span>
                                        {rej.missing_fields.map((mf) => (
                                          <Badge key={t(missingFieldLabelKey(mf))} variant="warning" className="text-[10px]">
                                            {t(missingFieldLabelKey(mf))}
                                          </Badge>
                                        ))}
                                      </div>
                                    ) : null}
                                  </li>
                                ))}
                              </ul>
                            )}
                          </div>
                        </div>
                      ) : null}
                    </CardContent>
                  </Card>

                  {/* Ranked Comparison Table */}
                  <Card>
                    <CardHeader className="pb-2">
                      <CardTitle className="text-base">
                        {t('planning.fallbackTable')} ({allEvaluated.length})
                      </CardTitle>
                    </CardHeader>
                    <CardContent className="pt-1">
                      {allEvaluated.length === 0 ? (
                        <EmptyState
                          title="No upgrade options configured"
                          description="Add an upgrade option (leave upfront cost blank if unknown, or enter 0 for zero-investment actions)."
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
                        <div className="overflow-x-auto">
                          <Table>
                            <TableHeader>
                              <TableRow>
                                <TableHead className="min-w-[210px]">Measure</TableHead>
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
                                const isSelected = optResult.selected_option_ids.includes(
                                  ev.option.id
                                )
                                const missingFin = hasMissingFinancialInputs(ev)
                                const missingCarbonOnly =
                                  !missingFin && ev.carbon_status === 'missing_factor'
                                const capexVal = ev.option.upfront_cost_inr
                                return (
                                  <TableRow
                                    key={ev.option.id}
                                    className={isSelected ? 'bg-accent/35' : undefined}
                                  >
                                    <TableCell className="align-top">
                                      <div className="flex flex-wrap items-center gap-1.5 font-medium text-foreground">
                                        <span>{ev.option.title}</span>
                                        {ev.option.is_demo ? <StatusBadge status="illustrative" /> : null}
                                        {ev.option.is_mandatory ? (
                                          <Badge variant="info" className="text-[10px]">
                                            Mandatory
                                          </Badge>
                                        ) : null}
                                        {ev.option.is_zero_investment_candidate ? (
                                          <Badge variant="secondary" className="text-[10px]">
                                            Zero-capex
                                          </Badge>
                                        ) : null}
                                        {ev.option.is_tariff_shift_only ? (
                                          <Badge variant="warning" className="text-[10px]">
                                            Tariff shift (0 CO₂e)
                                          </Badge>
                                        ) : null}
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
                                    <TableCell className="text-right tabular-nums align-top whitespace-nowrap">
                                      {capexVal === null || capexVal === undefined || capexVal === '' ? (
                                        <Badge variant="warning" className="text-[10px]">
                                          {t('planning.unknownCapex')}
                                        </Badge>
                                      ) : Number(capexVal) === 0 ? (
                                        <span className="text-xs font-medium text-primary">
                                          {t('planning.explicitZeroCapex')}
                                        </span>
                                      ) : (
                                        formatINR(capexVal)
                                      )}
                                    </TableCell>
                                    <TableCell className="text-right font-medium tabular-nums align-top">
                                      {missingFin ? '—' : formatINR(ev.annual_net_savings_inr)}
                                    </TableCell>
                                    <TableCell className="text-right tabular-nums align-top">
                                      {missingFin ? (
                                        '—'
                                      ) : ev.simple_payback_months !== null ? (
                                        `${formatNumberIN(ev.simple_payback_months, 1)} ${t('planning.months')}`
                                      ) : (
                                        <span className="text-xs text-muted-foreground">
                                          {ev.payback_note || 'N/A'}
                                        </span>
                                      )}
                                    </TableCell>
                                    <TableCell className="text-right tabular-nums align-top">
                                      {ev.option.is_tariff_shift_only ? (
                                        <div className="space-y-0.5">
                                          <span>0.00</span>
                                          <p className="text-[10px] text-muted-foreground">
                                            {t('planning.tariffShiftZeroCarbon')}
                                          </p>
                                        </div>
                                      ) : ev.annual_avoided_tco2e !== null &&
                                        ev.annual_avoided_tco2e !== undefined ? (
                                        formatNumberIN(ev.annual_avoided_tco2e, 2)
                                      ) : missingCarbonOnly ? (
                                        <Badge variant="warning" className="text-[10px]">
                                          {t('planning.missingCarbonFactor')}
                                        </Badge>
                                      ) : (
                                        '—'
                                      )}
                                    </TableCell>
                                    <TableCell className="hidden lg:table-cell text-right tabular-nums align-top">
                                      {!missingFin && ev.npv_inr !== null ? formatINR(ev.npv_inr) : '—'}
                                    </TableCell>
                                    <TableCell className="hidden lg:table-cell text-right tabular-nums align-top">
                                      {!missingFin &&
                                      ev.irr_pct !== null &&
                                      ev.irr_pct !== undefined &&
                                      Number.isFinite(ev.irr_pct) &&
                                      (ev.irr_status === 'ok' || ev.irr_status === 'computed') ? (
                                        `${formatNumberIN(ev.irr_pct, 1)}%`
                                      ) : missingFin ? (
                                        '—'
                                      ) : (
                                        <span className="text-xs text-muted-foreground">
                                          {ev.irr_note || ev.irr_status.replace(/_/g, ' ')}
                                        </span>
                                      )}
                                    </TableCell>
                                    <TableCell className="min-w-[160px] align-top">
                                      <StatusBadge status={ev.eligible ? 'eligible' : 'ineligible'} />
                                      {!ev.eligible ? (
                                        ev.ineligible_reasons && ev.ineligible_reasons.length > 0 ? (
                                          <ul className="mt-1 space-y-0.5 text-xs text-muted-foreground">
                                            {ev.ineligible_reasons.map((reason, rIdx) => (
                                              <li key={rIdx}>• {reason}</li>
                                            ))}
                                          </ul>
                                        ) : ev.exclusion_reason ? (
                                          <p className="mt-1 text-xs text-muted-foreground">
                                            {ev.exclusion_reason}
                                          </p>
                                        ) : null
                                      ) : null}
                                      {ev.missing_fields && ev.missing_fields.length > 0 ? (
                                        <div className="mt-1 flex flex-wrap gap-1">
                                          {ev.missing_fields.map((mf) => (
                                            <Badge key={t(missingFieldLabelKey(mf))} variant="outline" className="text-[10px]">
                                              {t(missingFieldLabelKey(mf))}
                                            </Badge>
                                          ))}
                                        </div>
                                      ) : null}
                                    </TableCell>
                                    {canEdit ? (
                                      <TableCell className="text-right align-top">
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
                        </div>
                      )}
                    </CardContent>
                  </Card>

                  {/* Cost vs Avoided Carbon Scatter Chart */}
                  {scatterData.length > 0 ? (
                    <Card>
                      <CardHeader className="pb-2">
                        <CardTitle className="text-base">{t('planning.costVsCarbonChart')}</CardTitle>
                        <CardDescription>
                          X-axis: Upfront cost (₹) · Y-axis: Annual avoided emissions (tCO₂e/yr).
                          {omittedFromScatter > 0
                            ? ` ${omittedFromScatter} option(s) with unknown cost or missing carbon factor omitted from plot.`
                            : ''}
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
                                      <p className="tabular-nums">
                                        Avoided: {formatTCO2e(d.avoidedTco2e, 2)}/yr
                                      </p>
                                      <p className="tabular-nums">
                                        Net savings: {formatINR(d.annualSavings)}/yr
                                      </p>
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

              {/* Zero-Investment Operational Checklists (9 items) */}
              {planningMode !== 'buyer_target' && !isRestrictedPlanning && activeChecklists.length > 0 ? (
                <Card>
                  <Collapsible open={checklistsOpen} onOpenChange={setChecklistsOpen}>
                    <CardHeader className="pb-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="space-y-1">
                          <CardTitle className="flex items-center gap-2 text-base">
                            <ClipboardList className="h-4 w-4 text-primary" aria-hidden="true" />
                            {t('planning.checklistsTitle')} ({activeChecklists.length})
                          </CardTitle>
                          <CardDescription>
                            {lang === 'hi'
                              ? t('planning.checklistsDisclaimer')
                              : checklistsDisclaimer || t('planning.checklistsDisclaimer')}
                          </CardDescription>
                        </div>
                        <CollapsibleTrigger asChild>
                          <Button type="button" variant="outline" size="sm">
                            {checklistsOpen ? (lang === 'hi' ? 'छुपाएँ' : 'Hide checklists') : (lang === 'hi' ? 'दिखाएँ' : 'Show checklists')}
                          </Button>
                        </CollapsibleTrigger>
                      </div>
                      <div className="mt-2 rounded-lg border border-warning/40 bg-warning-surface px-3 py-2 text-xs text-foreground">
                        {t('planning.tariffShiftZeroCarbon')}
                      </div>
                    </CardHeader>
                    <CollapsibleContent>
                      <CardContent className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3 pt-2">
                        {activeChecklists.map((chk) => {
                          const title =
                            lang === 'hi' ? chk.title_hi || chk.title_en : chk.title_en
                          const safeSteps = Array.isArray(
                            lang === 'hi' ? chk.safe_steps_hi : chk.safe_steps_en
                          )
                            ? ((lang === 'hi'
                                ? chk.safe_steps_hi
                                : chk.safe_steps_en) as string[])
                            : []
                          const risks = String(
                            (lang === 'hi' ? chk.risks_hi : chk.risks_en) ??
                              chk.risks_en ??
                              ''
                          )
                          const reqInputs = Array.isArray(chk.required_inputs)
                            ? (chk.required_inputs as string[])
                            : []
                          const isTariffShift = Boolean(chk.is_tariff_shift_only)
                          return (
                            <div
                              key={chk.id}
                              className={`rounded-lg border p-3.5 space-y-2 text-xs ${
                                isTariffShift
                                  ? 'border-warning/40 bg-warning-surface/40'
                                  : 'border-border bg-muted/20'
                              }`}
                            >
                              <div className="flex flex-wrap items-start justify-between gap-1.5">
                                <h4 className="font-semibold text-foreground leading-snug">
                                  {title}
                                </h4>
                                <div className="flex flex-wrap gap-1">
                                  {chk.difficulty ? (
                                    <Badge variant="outline" className="text-[10px]">
                                      {String(chk.difficulty)}
                                    </Badge>
                                  ) : null}
                                  {isTariffShift ? (
                                    <Badge variant="warning" className="text-[10px]">
                                      0 CO₂e
                                    </Badge>
                                  ) : null}
                                </div>
                              </div>
                              {safeSteps.length > 0 ? (
                                <ul className="list-disc pl-4 space-y-0.5 text-muted-foreground">
                                  {safeSteps.map((st, idx) => (
                                    <li key={idx}>{st}</li>
                                  ))}
                                </ul>
                              ) : null}
                              {risks ? (
                                <p className="text-[11px] text-warning leading-snug">
                                  <strong>{lang === 'hi' ? 'जोखिम:' : 'Safety/risk:'}</strong>{' '}
                                  {risks}
                                </p>
                              ) : null}
                              {reqInputs.length > 0 ? (
                                <div className="text-[11px] text-muted-foreground">
                                  <strong className="text-foreground">
                                    {t('planning.requiredInputs')}:
                                  </strong>{' '}
                                  {reqInputs.join('; ')}
                                </div>
                              ) : null}
                              <div className="text-[10px] text-muted-foreground border-t border-border pt-1.5">
                                {isTariffShift
                                  ? '0 physical carbon reduction from tariff shift alone.'
                                  : 'Savings: Not estimated without site-measured evidence.'}
                              </div>
                            </div>
                          )
                        })}
                      </CardContent>
                    </CollapsibleContent>
                  </Collapsible>
                </Card>
              ) : null}
            </>
          ) : null}

          {/* Legacy Preset Recommendations Table */}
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
                <div className="overflow-x-auto">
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
                </div>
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
            <p className="text-xs text-muted-foreground">{t('disclaimers.projectedVsMeasured')}</p>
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
          ) : isRestrictedPlanning ? (
            <ErrorState
              kind="permission"
              title={t('impact.ownerOnlyTitle')}
              message={t('impact.ownerOnlyDesc')}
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
                        <CardDescription>Start date: {item.start_date || 'Not set'}</CardDescription>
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
                          <Button size="sm" variant="outline" onClick={() => setReadingTarget(item)}>
                            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                            Log reading
                          </Button>
                        ) : null}
                      </div>
                    </div>

                    {item.readings.length > 0 ? (
                      <div className="overflow-x-auto">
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
                      </div>
                    ) : null}
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </TabsContent>
      </Tabs>

      {/* Add / Edit Upgrade Option Dialog (ALL Phase 1 fields; blank capex = null!) */}
      <Dialog open={optionDialogOpen} onOpenChange={setOptionDialogOpen}>
        <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>
              {editingOption ? t('planning.editOption') : t('planning.addOption')}
            </DialogTitle>
            <DialogDescription>
              Private upgrade assumptions stay inside your supplier workspace.{' '}
              {t('planning.unknownCapexNote')}
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleSaveOption} className="space-y-3 text-sm">
            {optionFormError ? (
              <p className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive" role="alert">
                {optionFormError}
              </p>
            ) : null}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1 sm:col-span-2">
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
                    <SelectItem value="operational">Operational / SOP</SelectItem>
                    <SelectItem value="fuel_switch">Fuel switch / thermal</SelectItem>
                    <SelectItem value="material_efficiency">Material efficiency</SelectItem>
                    <SelectItem value="custom">Custom upgrade</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1">
                <Label htmlFor="opt-action-type" className="text-xs">{t('planning.actionType')}</Label>
                <Input
                  id="opt-action-type"
                  value={optionForm.action_type}
                  onChange={(e) => setOptionForm({ ...optionForm, action_type: e.target.value })}
                  placeholder="e.g. operational, retrofit, fuel_switch"
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="opt-upfront" className="text-xs">
                  Upfront cost (₹) — {t('common.optional')}
                </Label>
                <Input
                  id="opt-upfront"
                  type="number"
                  min={0}
                  value={optionForm.upfront_cost_inr}
                  onChange={(e) =>
                    setOptionForm({ ...optionForm, upfront_cost_inr: e.target.value })
                  }
                  placeholder="Blank = unknown, 0 = zero capex"
                  className="tabular-nums"
                />
                <p className="text-[10px] text-muted-foreground">{t('planning.unknownCapexNote')}</p>
              </div>
              <div className="space-y-1">
                <Label htmlFor="opt-kwh" className="text-xs">
                  Monthly kWh saved ({t('common.optional')})
                </Label>
                <Input
                  id="opt-kwh"
                  type="number"
                  min={0}
                  value={optionForm.monthly_kwh_saved}
                  onChange={(e) =>
                    setOptionForm({ ...optionForm, monthly_kwh_saved: e.target.value })
                  }
                  placeholder="Optional for fuel/material-only"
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
                  onChange={(e) =>
                    setOptionForm({ ...optionForm, extra_annual_cost_inr: e.target.value })
                  }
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
                  onChange={(e) =>
                    setOptionForm({ ...optionForm, lifetime_years: e.target.value })
                  }
                  className="tabular-nums"
                />
              </div>
            </div>

            {/* Boolean Flags */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 pt-1">
              <label className="flex items-center gap-2 rounded-lg border border-border px-3 py-2 text-xs cursor-pointer">
                <Checkbox
                  checked={optionForm.is_zero_investment_candidate}
                  onCheckedChange={(v) =>
                    setOptionForm({ ...optionForm, is_zero_investment_candidate: Boolean(v) })
                  }
                />
                <span>{t('planning.zeroInvestmentCandidate')}</span>
              </label>
              <label className="flex items-center gap-2 rounded-lg border border-border px-3 py-2 text-xs cursor-pointer">
                <Checkbox
                  checked={optionForm.is_mandatory}
                  onCheckedChange={(v) =>
                    setOptionForm({ ...optionForm, is_mandatory: Boolean(v) })
                  }
                />
                <span>{t('planning.isMandatory')}</span>
              </label>
              <label className="flex items-center gap-2 rounded-lg border border-border px-3 py-2 text-xs cursor-pointer">
                <Checkbox
                  checked={optionForm.is_tariff_shift_only}
                  onCheckedChange={(v) =>
                    setOptionForm({ ...optionForm, is_tariff_shift_only: Boolean(v) })
                  }
                />
                <span>{t('planning.isTariffShiftOnly')}</span>
              </label>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              <div className="space-y-1">
                <Label htmlFor="opt-lead" className="text-xs">{t('planning.leadTimeDays')}</Label>
                <Input
                  id="opt-lead"
                  type="number"
                  min={0}
                  value={optionForm.lead_time_days}
                  onChange={(e) => setOptionForm({ ...optionForm, lead_time_days: e.target.value })}
                  className="tabular-nums"
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="opt-deadline" className="text-xs">{t('planning.deadlineDate')}</Label>
                <Input
                  id="opt-deadline"
                  type="date"
                  value={optionForm.deadline_date}
                  onChange={(e) => setOptionForm({ ...optionForm, deadline_date: e.target.value })}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="opt-downtime" className="text-xs">{t('planning.downtimeHours')}</Label>
                <Input
                  id="opt-downtime"
                  type="number"
                  min={0}
                  step={0.5}
                  value={optionForm.downtime_hours}
                  onChange={(e) => setOptionForm({ ...optionForm, downtime_hours: e.target.value })}
                  className="tabular-nums"
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="opt-pbceil" className="text-xs">{t('planning.paybackCeilingMonths')}</Label>
                <Input
                  id="opt-pbceil"
                  type="number"
                  min={0}
                  step={0.5}
                  value={optionForm.payback_ceiling_months}
                  onChange={(e) =>
                    setOptionForm({ ...optionForm, payback_ceiling_months: e.target.value })
                  }
                  className="tabular-nums"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              <div className="space-y-1">
                <Label htmlFor="opt-mutex" className="text-xs">{t('planning.mutuallyExclusiveGroup')}</Label>
                <Input
                  id="opt-mutex"
                  value={optionForm.mutually_exclusive_group}
                  onChange={(e) =>
                    setOptionForm({ ...optionForm, mutually_exclusive_group: e.target.value })
                  }
                  placeholder="Optional"
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="opt-compat" className="text-xs">{t('planning.compatibilityGroup')}</Label>
                <Input
                  id="opt-compat"
                  value={optionForm.compatibility_group}
                  onChange={(e) =>
                    setOptionForm({ ...optionForm, compatibility_group: e.target.value })
                  }
                  placeholder="conflict:* / requires:*"
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="opt-overlap" className="text-xs">{t('planning.overlapGroup')}</Label>
                <Input
                  id="opt-overlap"
                  value={optionForm.overlap_group}
                  onChange={(e) => setOptionForm({ ...optionForm, overlap_group: e.target.value })}
                  placeholder="Optional"
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="opt-dep" className="text-xs">{t('planning.dependsOn')}</Label>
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
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1">
                <Label htmlFor="opt-impact" className="text-xs">{t('planning.productionImpact')}</Label>
                <Input
                  id="opt-impact"
                  value={optionForm.production_impact_note}
                  onChange={(e) =>
                    setOptionForm({ ...optionForm, production_impact_note: e.target.value })
                  }
                  placeholder="e.g. none, low, weekend window"
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="opt-verify" className="text-xs">{t('planning.verificationMethod')}</Label>
                <Input
                  id="opt-verify"
                  value={optionForm.verification_method}
                  onChange={(e) =>
                    setOptionForm({ ...optionForm, verification_method: e.target.value })
                  }
                  placeholder="e.g. sub-meter comparison"
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="opt-steps" className="text-xs">
                  {t('planning.implementationSteps')} (one per line)
                </Label>
                <Textarea
                  id="opt-steps"
                  rows={2}
                  value={optionForm.implementation_steps_text}
                  onChange={(e) =>
                    setOptionForm({ ...optionForm, implementation_steps_text: e.target.value })
                  }
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="opt-inputs" className="text-xs">
                  {t('planning.requiredInputs')} (one per line)
                </Label>
                <Textarea
                  id="opt-inputs"
                  rows={2}
                  value={optionForm.required_inputs_text}
                  onChange={(e) =>
                    setOptionForm({ ...optionForm, required_inputs_text: e.target.value })
                  }
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="opt-risks" className="text-xs">{t('planning.risksNote')}</Label>
                <Textarea
                  id="opt-risks"
                  rows={2}
                  value={optionForm.risks_note}
                  onChange={(e) => setOptionForm({ ...optionForm, risks_note: e.target.value })}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="opt-desc" className="text-xs">{t('planning.description')}</Label>
                <Textarea
                  id="opt-desc"
                  rows={2}
                  value={optionForm.description}
                  onChange={(e) => setOptionForm({ ...optionForm, description: e.target.value })}
                />
              </div>
              <SavingsInputs
                kind="fuel"
                value={optionForm.avoided_fuel_json}
                onChange={(value) => setOptionForm({ ...optionForm, avoided_fuel_json: value })}
              />
              <SavingsInputs
                kind="material"
                value={optionForm.avoided_material_json}
                onChange={(value) => setOptionForm({ ...optionForm, avoided_material_json: value })}
              />
            </div>

            <div className="space-y-1">
              <Label htmlFor="opt-source" className="text-xs">{t('planning.evidenceSource')}</Label>
              <Input
                id="opt-source"
                value={optionForm.evidence_source}
                onChange={(e) => setOptionForm({ ...optionForm, evidence_source: e.target.value })}
                placeholder={t('planning.evidenceSourceHint')}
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
            <AlertDialogAction onClick={handleDeleteOption}>{t('common.delete')}</AlertDialogAction>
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
              <Select
                value={implOptionId || '__none__'}
                onValueChange={(v) => setImplOptionId(v === '__none__' ? '' : v)}
              >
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
              <Textarea
                id="impl-notes"
                rows={2}
                value={implNotes}
                onChange={(e) => setImplNotes(e.target.value)}
              />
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

      {/* Counterproposal Preview & Explicit Approval Dialog (owner only) */}
      <Dialog open={counterOpen} onOpenChange={setCounterOpen}>
        <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>{t('targets.counterTitle')}</DialogTitle>
            <DialogDescription>
              {t('targets.buyerPreviewHelp')}
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3 text-xs">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div className="space-y-1">
                <Label htmlFor="cp-pct" className="text-xs">{t('targets.proposedReductionPct')}</Label>
                <Input
                  id="cp-pct"
                  inputMode="decimal"
                  value={counterPctText}
                  onChange={(e) => {
                    setCounterPctText(e.target.value)
                    resetCounterPreview()
                  }}
                  className="tabular-nums"
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="cp-deadline" className="text-xs">{t('targets.proposedDeadline')}</Label>
                <Input
                  id="cp-deadline"
                  type="date"
                  value={counterDeadline}
                  onChange={(e) => {
                    setCounterDeadline(e.target.value)
                    resetCounterPreview()
                  }}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="cp-period" className="text-xs">{t('targets.proposedPeriodLabel')}</Label>
                <Input
                  id="cp-period"
                  value={counterPeriodLabel}
                  onChange={(e) => {
                    setCounterPeriodLabel(e.target.value)
                    resetCounterPreview()
                  }}
                />
              </div>
            </div>
            <div className="space-y-1">
              <Label htmlFor="cp-msg" className="text-xs">{t('targets.supplierMessage')}</Label>
              <Textarea
                id="cp-msg"
                rows={3}
                value={counterMessage}
                onChange={(e) => {
                  setCounterMessage(e.target.value)
                  resetCounterPreview()
                }}
              />
            </div>
            <label className="flex items-center gap-2 cursor-pointer">
              <Checkbox
                checked={counterReEval}
                onCheckedChange={(v) => {
                  setCounterReEval(Boolean(v))
                  resetCounterPreview()
                }}
              />
              <span>{t('targets.reEvaluate')}</span>
            </label>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <Label htmlFor="cp-priv" className="text-xs">{t('targets.privateNote')}</Label>
                <Input
                  id="cp-priv"
                  value={counterPrivateNote}
                  onChange={(e) => setCounterPrivateNote(e.target.value)}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="cp-reason" className="text-xs">{t('targets.changeReason')}</Label>
                <Input
                  id="cp-reason"
                  value={counterReason}
                  onChange={(e) => setCounterReason(e.target.value)}
                />
              </div>
            </div>

            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={counterPreviewLoading}
              onClick={handlePreviewCounter}
            >
              {counterPreviewLoading ? t('common.loadingSection') : t('targets.counterPreviewBtn')}
            </Button>

            {counterError ? (
              <p className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-destructive" role="alert">
                {counterError}
              </p>
            ) : null}

            {counterPreview ? (
              <div className="space-y-3 rounded-lg border border-primary/40 bg-muted/20 p-3">
                {counterPreview.warnings.length > 0 ? (
                  <div className="rounded-md border border-warning/50 bg-warning-surface p-2.5 space-y-1">
                    {counterPreview.warnings.map((w, i) => (
                      <p key={i} className="flex items-start gap-1.5 text-foreground">
                        <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning" aria-hidden="true" />
                        <span>{w}</span>
                      </p>
                    ))}
                  </div>
                ) : null}

                {counterPreview.stripped_private_fields.length > 0 ? (
                  <div className="space-y-1">
                    <span className="font-semibold text-foreground">{t('targets.strippedFields')}:</span>
                    <div className="flex flex-wrap gap-1">
                      {counterPreview.stripped_private_fields.slice(0, 16).map((f) => (
                        <Badge key={f} variant="muted" className="text-[10px] font-mono">
                          {f}
                        </Badge>
                      ))}
                      {counterPreview.stripped_private_fields.length > 16 ? (
                        <Badge variant="muted" className="text-[10px]">
                          +{counterPreview.stripped_private_fields.length - 16} more
                        </Badge>
                      ) : null}
                    </div>
                  </div>
                ) : null}

                <div className="space-y-1">
                  <span className="font-semibold text-foreground block">
                    {t('targets.buyerPreviewTitle')}
                  </span>
                  <pre className="max-h-56 overflow-auto rounded-md border border-border bg-background p-2.5 font-mono text-[11px]">
                    {JSON.stringify(counterPreview.buyer_visible_preview, null, 2)}
                  </pre>
                </div>

                <label className="flex items-start gap-2 rounded-md border border-border bg-background p-2.5 cursor-pointer">
                  <Checkbox
                    checked={counterApproved}
                    onCheckedChange={(v) => setCounterApproved(Boolean(v))}
                  />
                  <span className="leading-snug text-foreground">{t('targets.counterConsent')}</span>
                </label>
              </div>
            ) : null}
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setCounterOpen(false)}>
              {t('common.cancel')}
            </Button>
            <Button
              type="button"
              disabled={!counterPreview || !counterApproved || counterSubmitting}
              onClick={handleSubmitCounter}
            >
              <Send className="h-3.5 w-3.5" aria-hidden="true" />
              {counterSubmitting ? t('common.saving') : t('targets.counterSubmitBtn')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Mark Achieved Measured-Evidence Gate Dialog (owner only) */}
      <Dialog open={achievedOpen} onOpenChange={setAchievedOpen}>
        <DialogContent className="max-w-lg">
          <DialogHeader>
            <DialogTitle>{t('targets.transitionAchieved')}</DialogTitle>
            <DialogDescription>{t('targets.achievedGateHint')}</DialogDescription>
          </DialogHeader>
          <form onSubmit={handleConfirmAchieved} className="space-y-3 text-xs">
            <div className="space-y-1">
              <Label htmlFor="ach-snap" className="text-xs">{t('targets.evidenceSnapshotId')}</Label>
              <Input
                id="ach-snap"
                value={achSnapshotId}
                onChange={(e) => setAchSnapshotId(e.target.value)}
                placeholder={t('common.optional')}
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="ach-per" className="text-xs">{t('targets.evidencePeriodId')}</Label>
              <Input
                id="ach-per"
                value={achPeriodId}
                onChange={(e) => setAchPeriodId(e.target.value)}
                placeholder={t('common.optional')}
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="ach-impl" className="text-xs">
                {lang === 'hi' ? 'कार्यान्वयन ID (कॉमा से अलग)' : 'Implementation IDs (comma-separated)'}
              </Label>
              <Input
                id="ach-impl"
                value={achImplIdsText}
                onChange={(e) => setAchImplIdsText(e.target.value)}
                placeholder={t('common.optional')}
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="ach-reason" className="text-xs">{t('targets.changeReason')}</Label>
              <Input id="ach-reason" value={achReason} onChange={(e) => setAchReason(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label htmlFor="ach-priv" className="text-xs">{t('targets.privateNote')}</Label>
              <Input id="ach-priv" value={achPrivNote} onChange={(e) => setAchPrivNote(e.target.value)} />
            </div>
            {achError ? (
              <p className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-destructive" role="alert">
                {achError}
              </p>
            ) : null}
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setAchievedOpen(false)}>
                {t('common.cancel')}
              </Button>
              <Button type="submit" disabled={achSubmitting}>
                {achSubmitting ? t('common.saving') : t('targets.transitionAchieved')}
              </Button>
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
                <Input
                  id="rd-kwh"
                  type="number"
                  value={readingKwh}
                  onChange={(e) => setReadingKwh(e.target.value)}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="rd-cost" className="text-xs">Measured ₹ saved</Label>
                <Input
                  id="rd-cost"
                  type="number"
                  value={readingCost}
                  onChange={(e) => setReadingCost(e.target.value)}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="rd-co2" className="text-xs">Measured tCO₂e</Label>
                <Input
                  id="rd-co2"
                  type="number"
                  step="0.01"
                  value={readingCo2}
                  onChange={(e) => setReadingCo2(e.target.value)}
                />
              </div>
            </div>
            <div className="space-y-1">
              <Label htmlFor="rd-notes" className="text-xs">{t('common.notes')}</Label>
              <Textarea
                id="rd-notes"
                rows={2}
                value={readingNotes}
                onChange={(e) => setReadingNotes(e.target.value)}
              />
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
