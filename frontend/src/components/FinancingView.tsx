import React, { useEffect, useMemo, useState } from 'react'
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import {
  AlertTriangle,
  Banknote,
  Calculator,
  CheckCircle2,
  ExternalLink,
  HelpCircle,
  Landmark,
  Save,
  Search,
  ShieldAlert,
  Trash2,
  XCircle,
} from 'lucide-react'
import {
  ApiError,
  createFinancingScenario,
  deleteFinancingScenario,
  listFinancingScenarios,
  listFinancingSchemes,
  matchFinancingSchemes,
  simulateFinancing,
} from '@/services/api'
import type {
  DisbursementTiming,
  FinancingScenario,
  FinancingScheme,
  FinancingSchemesListResponse,
  FinancingSimulateRequest,
  FinancingSimulateResponse,
  Organisation,
  Role,
  SchemeAssistanceType,
  SchemeMatchItem,
  SchemeMatchResponse,
  SchemeVerificationStatus,
  UpgradeOption,
} from '@/types/platform'
import { useI18n } from '@/lib/i18n'
import { formatDateIN, formatINR, formatNumberIN, parseNumberIN } from '@/lib/utils'
import { PageHeader } from '@/components/ui/page-header'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from '@/components/ui/collapsible'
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
import { StatusBadge } from '@/components/ui/status-badge'
import { EmptyState } from '@/components/ui/empty-state'
import { ErrorState } from '@/components/ui/error-state'
import { Skeleton } from '@/components/ui/skeleton'
import { toast } from '@/components/ui/sonner'

export interface FinancingViewProps {
  authRole?: Role | null
  activeFacilityId?: string | null
  activeOrg?: Organisation | null
  upgradeOptions?: UpgradeOption[]
}

interface SimulatorFormState {
  upgrade_option_id: string
  scheme_code: string
  capex_inr: string
  tenure_months: string
  annual_interest_rate_pct: string
  grant_inr: string
  capital_subsidy_inr: string
  interest_subvention_pct: string
  interest_subvention_years: string
  upfront_fees_inr: string
  borrower_contribution_inr: string
  loan_principal_inr: string
  annual_energy_savings_inr: string
  annual_extra_cost_inr: string
  disbursement_timing: DisbursementTiming
  lifetime_years: string
}

const DEFAULT_SIM_FORM: SimulatorFormState = {
  upgrade_option_id: '',
  scheme_code: '',
  capex_inr: '',
  tenure_months: '36',
  annual_interest_rate_pct: '0',
  grant_inr: '0',
  capital_subsidy_inr: '0',
  interest_subvention_pct: '0',
  interest_subvention_years: '',
  upfront_fees_inr: '0',
  borrower_contribution_inr: '',
  loan_principal_inr: '',
  annual_energy_savings_inr: '',
  annual_extra_cost_inr: '0',
  disbursement_timing: 'upfront',
  lifetime_years: '10',
}

function outcomeIcon(outcome: 'passed' | 'failed' | 'unknown') {
  if (outcome === 'passed') {
    return <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" aria-hidden="true" />
  }
  if (outcome === 'failed') {
    return <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-destructive" aria-hidden="true" />
  }
  return <HelpCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning" aria-hidden="true" />
}

function assistanceLabel(type: SchemeAssistanceType, lang: 'en' | 'hi'): string {
  const map: Record<SchemeAssistanceType, { en: string; hi: string }> = {
    grant: { en: 'Grant', hi: 'अनुदान' },
    capital_subsidy: { en: 'Capital subsidy', hi: 'पूंजीगत सब्सिडी' },
    interest_subvention: { en: 'Interest subvention', hi: 'ब्याज सब्सिडी' },
    concessional_debt: { en: 'Concessional debt', hi: 'रियायती ऋण' },
    audit_support: { en: 'Audit support', hi: 'ऑडिट सहायता' },
  }
  return map[type]?.[lang] ?? type.replace(/_/g, ' ')
}

function isSafeHttpUrl(url: string | null | undefined): url is string {
  if (!url) return false
  return /^https?:\/\//i.test(url.trim())
}

export const FinancingView: React.FC<FinancingViewProps> = ({
  authRole,
  activeFacilityId,
  activeOrg,
  upgradeOptions = [],
}) => {
  const { t, lang } = useI18n()
  const isBuyer = authRole === 'buyer_reviewer'
  const isOwner = authRole === 'owner'

  const [activeTab, setActiveTab] = useState<'matcher' | 'simulator' | 'scenarios'>('matcher')

  // Registry state
  const [registryData, setRegistryData] = useState<FinancingSchemesListResponse | null>(null)
  const [registryLoading, setRegistryLoading] = useState(false)
  const [registryError, setRegistryError] = useState<ApiError | Error | null>(null)
  const [searchQuery, setSearchQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState<'all' | SchemeVerificationStatus>('all')
  const [assistFilter, setAssistFilter] = useState<'all' | SchemeAssistanceType>('all')
  const [registryRefDate, setRegistryRefDate] = useState('')
  const [reloadNonce, setReloadNonce] = useState(0)

  // Matcher profile state (all optional — unknown stays null!)
  const [msmeSize, setMsmeSize] = useState<'__none__' | 'micro' | 'small' | 'medium'>('__none__')
  const [sector, setSector] = useState('')
  const [stateName, setStateName] = useState('')
  const [cluster, setCluster] = useState('')
  const [techCategory, setTechCategory] = useState('')
  const [projectCostText, setProjectCostText] = useState('')
  const [zedCertified, setZedCertified] = useState<'__none__' | 'yes' | 'no'>('__none__')
  const [existingLoan, setExistingLoan] = useState<'__none__' | 'yes' | 'no'>('__none__')
  const [matchRefDate, setMatchRefDate] = useState('')
  const [matchResult, setMatchResult] = useState<SchemeMatchResponse | null>(null)
  const [matchLoading, setMatchLoading] = useState(false)
  const [matchError, setMatchError] = useState<string | null>(null)

  // Simulator state
  const [simForm, setSimForm] = useState<SimulatorFormState>(DEFAULT_SIM_FORM)
  const [simResult, setSimResult] = useState<FinancingSimulateResponse | null>(null)
  const [simLoading, setSimLoading] = useState(false)
  const [simError, setSimError] = useState<string | null>(null)
  const [prefillWarning, setPrefillWarning] = useState<string | null>(null)
  const [lastSimPayload, setLastSimPayload] = useState<FinancingSimulateRequest | null>(null)

  // Saved scenarios state (OWNER only)
  const [scenarios, setScenarios] = useState<FinancingScenario[]>([])
  const [scenariosLoading, setScenariosLoading] = useState(false)
  const [scenariosError, setScenariosError] = useState<string | null>(null)
  const [scenarioName, setScenarioName] = useState('')
  const [savingScenario, setSavingScenario] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState<FinancingScenario | null>(null)

  // Load full offline scheme registry (OWNER / OPERATOR)
  useEffect(() => {
    if (isBuyer) return
    const controller = new AbortController()
    setRegistryLoading(true)
    setRegistryError(null)
    listFinancingSchemes(
      {
        status: statusFilter === 'all' ? undefined : statusFilter,
        assistance_type: assistFilter === 'all' ? undefined : assistFilter,
        search: searchQuery.trim() || undefined,
        reference_date: registryRefDate || undefined,
      },
      { signal: controller.signal }
    )
      .then((res) => setRegistryData(res))
      .catch((err) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setRegistryError(err instanceof Error ? err : new Error('Failed to load scheme registry'))
      })
      .finally(() => {
        if (!controller.signal.aborted) setRegistryLoading(false)
      })
    return () => controller.abort()
  }, [isBuyer, statusFilter, assistFilter, searchQuery, registryRefDate, reloadNonce])

  // Load saved scenarios (OWNER only — never fire 403 for operator/buyer)
  useEffect(() => {
    if (!isOwner) {
      setScenarios([])
      return
    }
    const controller = new AbortController()
    setScenariosLoading(true)
    setScenariosError(null)
    listFinancingScenarios(activeFacilityId ?? undefined, { signal: controller.signal })
      .then((res) => setScenarios(res))
      .catch((err) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setScenariosError(err instanceof Error ? err.message : t('errors.generic'))
      })
      .finally(() => {
        if (!controller.signal.aborted) setScenariosLoading(false)
      })
    return () => controller.abort()
  }, [isOwner, activeFacilityId, reloadNonce, t])

  const schemesByCode = useMemo(() => {
    const map = new Map<string, FinancingScheme>()
    for (const s of registryData?.schemes ?? []) {
      map.set(s.code, s)
    }
    return map
  }, [registryData])

  const displayList = useMemo(() => {
    const schemes = registryData?.schemes ?? []
    if (!matchResult) {
      return schemes.map((scheme) => ({ scheme, match: null as SchemeMatchItem | null }))
    }
    const rows: Array<{ scheme: FinancingScheme | null; match: SchemeMatchItem }> = []
    const filterTerm = searchQuery.trim().toLowerCase()
    for (const m of matchResult.matches) {
      if (statusFilter !== 'all' && m.verification_status !== statusFilter) continue
      if (assistFilter !== 'all' && !m.assistance_types.includes(assistFilter)) continue
      if (filterTerm) {
        const hay = `${m.code} ${m.name} ${m.short_name} ${m.authority} ${m.summary_en} ${m.summary_hi}`.toLowerCase()
        if (!hay.includes(filterTerm)) continue
      }
      rows.push({ scheme: schemesByCode.get(m.code) ?? null, match: m })
    }
    return rows
  }, [registryData, matchResult, schemesByCode, statusFilter, assistFilter, searchQuery])

  const handleRunMatch = async (e: React.FormEvent) => {
    e.preventDefault()
    setMatchError(null)
    const parsedCost =
      projectCostText.trim() === '' ? null : parseNumberIN(projectCostText)
    if (projectCostText.trim() !== '' && (parsedCost === null || parsedCost < 0)) {
      setMatchError(
        lang === 'hi'
          ? 'परियोजना लागत खाली, 0 या धनात्मक संख्या होनी चाहिए।'
          : 'Project cost must be blank, 0, or a positive number.'
      )
      return
    }
    setMatchLoading(true)
    try {
      const res = await matchFinancingSchemes({
        msme_size: msmeSize === '__none__' ? null : msmeSize,
        sector: sector.trim() || null,
        state: stateName.trim() || null,
        cluster: cluster.trim() || null,
        technology_category: techCategory.trim() || null,
        project_cost_inr: parsedCost,
        zed_certified: zedCertified === '__none__' ? null : zedCertified === 'yes',
        existing_loan_flag: existingLoan === '__none__' ? null : existingLoan === 'yes',
        reference_date: matchRefDate || registryRefDate || null,
      })
      setMatchResult(res)
    } catch (err) {
      setMatchError(err instanceof Error ? err.message : t('errors.generic'))
    } finally {
      setMatchLoading(false)
    }
  }

  const handlePrefillOption = (optId: string) => {
    setPrefillWarning(null)
    if (optId === '__none__') {
      setSimForm((prev) => ({ ...prev, upgrade_option_id: '' }))
      return
    }
    const found = upgradeOptions.find((o) => o.id === optId)
    if (!found) return
    const rawCapex = found.upfront_cost_inr
    const hasKnownCapex = rawCapex !== null && rawCapex !== undefined && String(rawCapex).trim() !== ''
    const extraNum = found.extra_annual_cost_inr !== null && found.extra_annual_cost_inr !== undefined
      ? String(found.extra_annual_cost_inr)
      : '0'
    if (!hasKnownCapex) {
      setPrefillWarning(
        lang === 'hi'
          ? `"${found.title}" की प्रारंभिक लागत अज्ञात (खाली) है — इसे कभी ₹0 नहीं माना जाता। कृपया मैन्युअल रूप से दर्ज करें।`
          : `"${found.title}" has an unknown (blank) upfront cost — never coerced to ₹0. Enter capex manually.`
      )
    }
    setSimForm((prev) => ({
      ...prev,
      upgrade_option_id: found.id,
      // CRITICAL: blank stays '' (never coerce unknown capex to '0'!)
      capex_inr: hasKnownCapex ? String(rawCapex) : '',
      annual_extra_cost_inr: extraNum,
      lifetime_years: found.lifetime_years ? String(found.lifetime_years) : prev.lifetime_years,
    }))
  }

  const buildSimPayload = (): { payload?: FinancingSimulateRequest; error?: string } => {
    if (simForm.capex_inr.trim() === '') {
      return {
        error:
          lang === 'hi'
            ? 'परियोजना पूंजीगत लागत (Capex) आवश्यक है — अज्ञात लागत को ₹0 नहीं माना जाता।'
            : 'Project capex (INR) is required — blank unknown cost is never coerced to ₹0.',
      }
    }
    const capex = parseNumberIN(simForm.capex_inr)
    if (capex === null || capex < 0) {
      return {
        error:
          lang === 'hi'
            ? 'पूंजीगत लागत 0 या धनात्मक संख्या होनी चाहिए।'
            : 'Project capex must be 0 or a positive number.',
      }
    }
    const tenureRaw = simForm.tenure_months.trim()
    if (!/^\d+$/.test(tenureRaw) || Number(tenureRaw) < 1) {
      return {
        error:
          lang === 'hi'
            ? 'ऋण अवधि कम से कम 1 का पूर्णांक (महीने) होनी चाहिए।'
            : 'Loan tenure must be a whole integer >= 1 month.',
      }
    }
    const tenure = Number(tenureRaw)
    const rate =
      simForm.annual_interest_rate_pct.trim() === ''
        ? 0
        : parseNumberIN(simForm.annual_interest_rate_pct)
    if (rate === null || rate < 0 || rate > 100) {
      return {
        error:
          lang === 'hi'
            ? 'वार्षिक ब्याज दर 0% से 100% के बीच होनी चाहिए (0% मान्य है)।'
            : 'Annual interest rate must be between 0% and 100% (explicit 0% allowed).',
      }
    }
    const grant = simForm.grant_inr.trim() === '' ? 0 : parseNumberIN(simForm.grant_inr)
    const subsidy =
      simForm.capital_subsidy_inr.trim() === '' ? 0 : parseNumberIN(simForm.capital_subsidy_inr)
    const subvPct =
      simForm.interest_subvention_pct.trim() === ''
        ? 0
        : parseNumberIN(simForm.interest_subvention_pct)
    const subvYears =
      simForm.interest_subvention_years.trim() === ''
        ? null
        : /^\d+$/.test(simForm.interest_subvention_years.trim())
          ? Number(simForm.interest_subvention_years.trim())
          : NaN
    const fees =
      simForm.upfront_fees_inr.trim() === '' ? 0 : parseNumberIN(simForm.upfront_fees_inr)
    const equity =
      simForm.borrower_contribution_inr.trim() === ''
        ? null
        : parseNumberIN(simForm.borrower_contribution_inr)
    const principal =
      simForm.loan_principal_inr.trim() === ''
        ? null
        : parseNumberIN(simForm.loan_principal_inr)
    const savings =
      simForm.annual_energy_savings_inr.trim() === ''
        ? null
        : parseNumberIN(simForm.annual_energy_savings_inr)
    const extraCost =
      simForm.annual_extra_cost_inr.trim() === ''
        ? 0
        : parseNumberIN(simForm.annual_extra_cost_inr)
    const lifeRaw = simForm.lifetime_years.trim()
    const lifeYears = /^\d+$/.test(lifeRaw) && Number(lifeRaw) >= 1 ? Number(lifeRaw) : NaN

    if (grant === null || grant < 0 || subsidy === null || subsidy < 0) {
      return { error: lang === 'hi' ? 'अनुदान व सब्सिडी 0 या धनात्मक होनी चाहिए।' : 'Grant and capital subsidy must be >= 0.' }
    }
    if (subvPct === null || subvPct < 0 || subvPct > 100) {
      return { error: lang === 'hi' ? 'ब्याज सब्सिडी 0–100% के बीच होनी चाहिए।' : 'Interest subvention must be 0–100%.' }
    }
    if (Number.isNaN(subvYears) || (subvYears !== null && subvYears < 1)) {
      return { error: lang === 'hi' ? 'सब्सिडी वर्ष धनात्मक पूर्णांक होना चाहिए।' : 'Subvention years must be a positive whole integer.' }
    }
    if (fees === null || fees < 0 || extraCost === null || extraCost < 0) {
      return { error: lang === 'hi' ? 'शुल्क और अतिरिक्त लागत 0 या धनात्मक होनी चाहिए।' : 'Fees and annual extra cost must be >= 0.' }
    }
    if (Number.isNaN(lifeYears)) {
      return { error: lang === 'hi' ? 'परियोजना आयु कम से कम 1 वर्ष का पूर्णांक होनी चाहिए।' : 'Project lifetime must be a whole integer >= 1 year.' }
    }
    if (simForm.borrower_contribution_inr.trim() !== '' && (equity === null || equity < 0)) {
      return { error: lang === 'hi' ? 'इक्विटी योगदान 0 या धनात्मक होना चाहिए।' : 'Borrower contribution must be >= 0.' }
    }
    if (simForm.loan_principal_inr.trim() !== '' && (principal === null || principal < 0)) {
      return { error: lang === 'hi' ? 'ऋण मूलधन 0 या धनात्मक होना चाहिए।' : 'Loan principal must be >= 0.' }
    }
    if (simForm.annual_energy_savings_inr.trim() !== '' && (savings === null || savings < 0)) {
      return { error: lang === 'hi' ? 'वार्षिक ऊर्जा बचत 0 या धनात्मक होनी चाहिए।' : 'Annual energy savings must be >= 0.' }
    }

    return {
      payload: {
        capex_inr: capex,
        tenure_months: tenure,
        annual_interest_rate_pct: rate,
        grant_inr: grant,
        capital_subsidy_inr: subsidy,
        interest_subvention_pct: subvPct,
        interest_subvention_years: subvYears,
        upfront_fees_inr: fees,
        borrower_contribution_inr: equity,
        loan_principal_inr: principal,
        annual_energy_savings_inr: savings,
        annual_extra_cost_inr: extraCost,
        disbursement_timing: simForm.disbursement_timing,
        lifetime_years: lifeYears,
        scheme_code: simForm.scheme_code || null,
      },
    }
  }

  const handleRunSimulate = async (e: React.FormEvent) => {
    e.preventDefault()
    setSimError(null)
    const { payload, error } = buildSimPayload()
    if (error || !payload) {
      setSimError(error ?? t('errors.validation'))
      return
    }
    setSimLoading(true)
    try {
      const res = await simulateFinancing(payload)
      setSimResult(res)
      setLastSimPayload(payload)
    } catch (err) {
      setSimError(err instanceof Error ? err.message : t('errors.generic'))
    } finally {
      setSimLoading(false)
    }
  }

  const handleSaveScenario = async () => {
    if (!isOwner) return
    if (!scenarioName.trim()) {
      toast.error(
        lang === 'hi' ? 'सहेजने से पहले परिदृश्य का नाम दर्ज करें।' : 'Enter a scenario name first.'
      )
      return
    }
    const built = lastSimPayload ? { payload: lastSimPayload } : buildSimPayload()
    if (built.error || !built.payload) {
      setSimError(built.error ?? t('errors.validation'))
      return
    }
    setSavingScenario(true)
    try {
      const saved = await createFinancingScenario({
        name: scenarioName.trim(),
        facility_id: activeFacilityId ?? null,
        upgrade_option_id: simForm.upgrade_option_id || null,
        scheme_code: built.payload.scheme_code ?? null,
        simulation: built.payload,
      })
      setScenarios((prev) => [saved, ...prev])
      setScenarioName('')
      toast.success(
        lang === 'hi' ? 'वित्तपोषण परिदृश्य सहेजा गया।' : 'Financing scenario saved.'
      )
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('errors.generic'))
    } finally {
      setSavingScenario(false)
    }
  }

  const handleLoadScenario = (sc: FinancingScenario) => {
    const inp = sc.inputs_json
    setSimForm({
      upgrade_option_id: sc.upgrade_option_id ?? '',
      scheme_code: sc.scheme_code ?? inp.scheme_code ?? '',
      capex_inr: inp.capex_inr !== undefined && inp.capex_inr !== null ? String(inp.capex_inr) : '',
      tenure_months: String(inp.tenure_months ?? 36),
      annual_interest_rate_pct: String(inp.annual_interest_rate_pct ?? 0),
      grant_inr: String(inp.grant_inr ?? 0),
      capital_subsidy_inr: String(inp.capital_subsidy_inr ?? 0),
      interest_subvention_pct: String(inp.interest_subvention_pct ?? 0),
      interest_subvention_years:
        inp.interest_subvention_years !== null && inp.interest_subvention_years !== undefined
          ? String(inp.interest_subvention_years)
          : '',
      upfront_fees_inr: String(inp.upfront_fees_inr ?? 0),
      borrower_contribution_inr:
        inp.borrower_contribution_inr !== null && inp.borrower_contribution_inr !== undefined
          ? String(inp.borrower_contribution_inr)
          : '',
      loan_principal_inr:
        inp.loan_principal_inr !== null && inp.loan_principal_inr !== undefined
          ? String(inp.loan_principal_inr)
          : '',
      annual_energy_savings_inr:
        inp.annual_energy_savings_inr !== null && inp.annual_energy_savings_inr !== undefined
          ? String(inp.annual_energy_savings_inr)
          : '',
      annual_extra_cost_inr: String(inp.annual_extra_cost_inr ?? 0),
      disbursement_timing: inp.disbursement_timing ?? 'upfront',
      lifetime_years: String(inp.lifetime_years ?? 10),
    })
    setSimResult(sc.result_json)
    setLastSimPayload(inp)
    setSimError(null)
    setPrefillWarning(null)
    setActiveTab('simulator')
    toast.success(lang === 'hi' ? `"${sc.name}" लोड किया गया।` : `Loaded "${sc.name}".`)
  }

  const handleDeleteScenario = async () => {
    if (!deleteTarget) return
    try {
      await deleteFinancingScenario(deleteTarget.id)
      setScenarios((prev) => prev.filter((s) => s.id !== deleteTarget.id))
      setDeleteTarget(null)
      toast.success(lang === 'hi' ? 'परिदृश्य हटाया गया।' : 'Scenario deleted.')
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('errors.generic'))
    }
  }

  const handleUseSchemeInSim = (code: string) => {
    setSimForm((prev) => ({ ...prev, scheme_code: code }))
    setActiveTab('simulator')
  }

  if (isBuyer) {
    return <ErrorState kind="permission" message={t('errors.forbidden')} />
  }

  const selectedSchemeInSim = simForm.scheme_code ? schemesByCode.get(simForm.scheme_code) : undefined
  const chartData = (simResult?.amortization_summary ?? []).map((row) => ({
    year: lang === 'hi' ? `वर्ष ${row.year}` : `Y${row.year}`,
    projectCf: row.net_cash_flow_project_inr,
    borrowerCf: row.net_cash_flow_borrower_inr,
    cumulativeBorrower: row.cumulative_borrower_cash_flow_inr,
    payments: row.payments_inr,
  }))

  return (
    <div className="space-y-5 min-w-0">
      <PageHeader
        title={t('financing.title')}
        description={t('financing.subtitle')}
        badge={
          registryData ? (
            <Badge variant="outline" className="text-[11px] tabular-nums">
              {t('financing.registryVersion', {
                version: registryData.registry_version,
                date: registryData.last_checked_date,
              })}
            </Badge>
          ) : undefined
        }
      />

      <div className="flex items-start gap-2 rounded-lg border border-warning/40 bg-warning-surface px-3.5 py-2.5 text-xs text-foreground">
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-warning" aria-hidden="true" />
        <span>
          {lang === 'hi'
            ? registryData?.disclaimer_hi || t('financing.disclaimer')
            : registryData?.disclaimer || t('financing.disclaimer')}
        </span>
      </div>

      <Tabs
        value={activeTab}
        onValueChange={(v) => setActiveTab(v as 'matcher' | 'simulator' | 'scenarios')}
      >
        <TabsList className="w-full justify-start overflow-x-auto">
          <TabsTrigger value="matcher" className="gap-1.5">
            <Landmark className="h-3.5 w-3.5" aria-hidden="true" />
            {t('financing.tabs.matcher')}
          </TabsTrigger>
          <TabsTrigger value="simulator" className="gap-1.5">
            <Calculator className="h-3.5 w-3.5" aria-hidden="true" />
            {t('financing.tabs.simulator')}
          </TabsTrigger>
          <TabsTrigger value="scenarios" className="gap-1.5">
            <Banknote className="h-3.5 w-3.5" aria-hidden="true" />
            {t('financing.tabs.scenarios')}
          </TabsTrigger>
        </TabsList>

        {/* TAB 1: Offline Scheme Registry & Deterministic Matcher */}
        <TabsContent value="matcher" className="mt-4 space-y-5">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-base">{t('financing.profileTitle')}</CardTitle>
              <CardDescription>
                {t('financing.eligibilityInputHint')}
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleRunMatch} className="space-y-4">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  <div className="space-y-1">
                    <Label htmlFor="fin-size" className="text-xs">{t('financing.msmeSize')}</Label>
                    <Select
                      value={msmeSize}
                      onValueChange={(v) =>
                        setMsmeSize(v as '__none__' | 'micro' | 'small' | 'medium')
                      }
                    >
                      <SelectTrigger id="fin-size"><SelectValue /></SelectTrigger>
                      <SelectContent>
                        <SelectItem value="__none__">{t('common.unknown')}</SelectItem>
                        <SelectItem value="micro">{lang === 'hi' ? 'सूक्ष्म (Micro)' : 'Micro'}</SelectItem>
                        <SelectItem value="small">{lang === 'hi' ? 'लघु (Small)' : 'Small'}</SelectItem>
                        <SelectItem value="medium">{lang === 'hi' ? 'मध्यम (Medium)' : 'Medium'}</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="fin-sector" className="text-xs">{t('financing.sector')}</Label>
                    <Input
                      id="fin-sector"
                      value={sector}
                      onChange={(e) => setSector(e.target.value)}
                      placeholder={activeOrg?.industry || (lang === 'hi' ? 'जैसे textiles, foundry' : 'e.g. textiles, foundry')}
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="fin-state" className="text-xs">{t('financing.state')}</Label>
                    <Input
                      id="fin-state"
                      value={stateName}
                      onChange={(e) => setStateName(e.target.value)}
                      placeholder={activeOrg?.state || (lang === 'hi' ? 'जैसे Gujarat' : 'e.g. Gujarat')}
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="fin-cluster" className="text-xs">{t('financing.cluster')}</Label>
                    <Input
                      id="fin-cluster"
                      value={cluster}
                      onChange={(e) => setCluster(e.target.value)}
                      placeholder={lang === 'hi' ? 'जैसे Panipat, Surat' : 'e.g. Panipat, Surat'}
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="fin-tech" className="text-xs">{t('financing.technologyCategory')}</Label>
                    <Input
                      id="fin-tech"
                      value={techCategory}
                      onChange={(e) => setTechCategory(e.target.value)}
                      placeholder={lang === 'hi' ? 'जैसे energy efficiency, solar' : 'e.g. energy efficiency, solar'}
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="fin-cost" className="text-xs">{t('financing.projectCostInr')}</Label>
                    <Input
                      id="fin-cost"
                      inputMode="decimal"
                      value={projectCostText}
                      onChange={(e) => setProjectCostText(e.target.value)}
                      placeholder={lang === 'hi' ? 'खाली = अज्ञात' : 'Blank = unknown'}
                      className="tabular-nums"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="fin-zed" className="text-xs">{t('financing.zedCertified')}</Label>
                    <Select
                      value={zedCertified}
                      onValueChange={(v) => setZedCertified(v as '__none__' | 'yes' | 'no')}
                    >
                      <SelectTrigger id="fin-zed"><SelectValue /></SelectTrigger>
                      <SelectContent>
                        <SelectItem value="__none__">{t('common.unknown')}</SelectItem>
                        <SelectItem value="yes">{t('common.yes')}</SelectItem>
                        <SelectItem value="no">{t('common.no')}</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="fin-loan" className="text-xs">{t('financing.existingLoan')}</Label>
                    <Select
                      value={existingLoan}
                      onValueChange={(v) => setExistingLoan(v as '__none__' | 'yes' | 'no')}
                    >
                      <SelectTrigger id="fin-loan"><SelectValue /></SelectTrigger>
                      <SelectContent>
                        <SelectItem value="__none__">{t('common.unknown')}</SelectItem>
                        <SelectItem value="yes">{t('common.yes')}</SelectItem>
                        <SelectItem value="no">{t('common.no')}</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="fin-ref-date" className="text-xs">{t('financing.referenceDate')}</Label>
                    <Input
                      id="fin-ref-date"
                      type="date"
                      value={matchRefDate}
                      onChange={(e) => setMatchRefDate(e.target.value)}
                    />
                  </div>
                </div>

                {matchError ? (
                  <p className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive" role="alert">
                    {matchError}
                  </p>
                ) : null}

                <div className="flex flex-wrap items-center gap-2">
                  <Button type="submit" size="sm" disabled={matchLoading}>
                    {matchLoading ? t('common.loadingSection') : t('financing.runMatch')}
                  </Button>
                  {matchResult ? (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => setMatchResult(null)}
                    >
                      {t('common.clear')}
                    </Button>
                  ) : null}
                  {matchResult ? (
                    <div className="flex flex-wrap items-center gap-1.5 text-xs">
                      {Object.entries(matchResult.summary_counts).map(([k, v]) =>
                        v > 0 ? (
                          <span key={k} className="inline-flex items-center gap-1">
                            <StatusBadge status={k} />
                            <span className="tabular-nums font-semibold">{v}</span>
                          </span>
                        ) : null
                      )}
                    </div>
                  ) : null}
                </div>
              </form>
            </CardContent>
          </Card>

          {/* Search & Filters */}
          <Card>
            <CardContent className="pt-4">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <div className="space-y-1">
                  <Label htmlFor="reg-search" className="text-xs">{t('common.search')}</Label>
                  <div className="relative">
                    <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />
                    <Input
                      id="reg-search"
                      className="pl-8"
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      placeholder={t('financing.searchPlaceholder')}
                    />
                  </div>
                </div>
                <div className="space-y-1">
                  <Label htmlFor="reg-status" className="text-xs">{t('financing.filterStatus')}</Label>
                  <Select
                    value={statusFilter}
                    onValueChange={(v) => setStatusFilter(v as 'all' | SchemeVerificationStatus)}
                  >
                    <SelectTrigger id="reg-status"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="all">{t('common.all')}</SelectItem>
                      <SelectItem value="verified_active">{t('statuses.verified_active')}</SelectItem>
                      <SelectItem value="verification_required">{t('statuses.verification_required')}</SelectItem>
                      <SelectItem value="expired_inactive">{t('statuses.expired_inactive')}</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-1">
                  <Label htmlFor="reg-assist" className="text-xs">{t('financing.filterAssistance')}</Label>
                  <Select
                    value={assistFilter}
                    onValueChange={(v) => setAssistFilter(v as 'all' | SchemeAssistanceType)}
                  >
                    <SelectTrigger id="reg-assist"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="all">{t('common.all')}</SelectItem>
                      <SelectItem value="grant">{assistanceLabel('grant', lang)}</SelectItem>
                      <SelectItem value="capital_subsidy">{assistanceLabel('capital_subsidy', lang)}</SelectItem>
                      <SelectItem value="interest_subvention">{assistanceLabel('interest_subvention', lang)}</SelectItem>
                      <SelectItem value="concessional_debt">{assistanceLabel('concessional_debt', lang)}</SelectItem>
                      <SelectItem value="audit_support">{assistanceLabel('audit_support', lang)}</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-1">
                  <Label htmlFor="reg-ref" className="text-xs">{t('financing.referenceDate')}</Label>
                  <Input
                    id="reg-ref"
                    type="date"
                    value={registryRefDate}
                    onChange={(e) => setRegistryRefDate(e.target.value)}
                  />
                </div>
              </div>
            </CardContent>
          </Card>

          {registryLoading ? (
            <div className="space-y-3">
              <Skeleton className="h-40 w-full" />
              <Skeleton className="h-40 w-full" />
            </div>
          ) : registryError ? (
            <ErrorState
              kind={registryError instanceof ApiError && registryError.isForbidden ? 'permission' : 'generic'}
              message={registryError.message}
              onRetry={() => setReloadNonce((n) => n + 1)}
            />
          ) : displayList.length === 0 ? (
            <EmptyState
              title={lang === 'hi' ? 'कोई मेल खाने वाली योजना नहीं मिली' : 'No matching schemes found'}
              description={
                lang === 'hi'
                  ? 'खोज शब्द या फ़िल्टर बदलकर पुनः प्रयास करें।'
                  : 'Try adjusting your search or filter selections.'
              }
            />
          ) : (
            <div className="space-y-4">
              {displayList.map(({ scheme, match }) => {
                const code = match?.code ?? scheme?.code ?? ''
                const name = match?.name ?? scheme?.name ?? ''
                const shortName = match?.short_name ?? scheme?.short_name ?? code
                const authority = match?.authority ?? scheme?.authority ?? ''
                const verStatus = match?.verification_status ?? scheme?.effective_status ?? 'verification_required'
                const assistTypes = match?.assistance_types ?? scheme?.assistance_types ?? []
                const summary =
                  lang === 'hi'
                    ? match?.summary_hi ?? scheme?.summary_hi ?? ''
                    : match?.summary_en ?? scheme?.summary_en ?? ''
                const paperwork = match?.required_paperwork ?? scheme?.required_paperwork ?? []
                const effDate = scheme?.effective_date ?? null
                const expDate = match?.expiry_date ?? scheme?.expiry_date ?? null
                const lastChecked = match?.last_checked_date ?? scheme?.last_checked_date ?? ''
                const verNotes = match?.verification_notes ?? scheme?.verification_notes ?? ''
                const sources = scheme?.sources ?? []
                const appUrl = match?.application_url ?? scheme?.application_url ?? null
                const showIndicativeRule =
                  match &&
                  match.status === 'potential_match' &&
                  match.verification_status === 'verified_active' &&
                  Boolean(match.indicative_policy_rule)

                return (
                  <Card key={code} className="min-w-0">
                    <CardHeader className="pb-2">
                      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                        <div className="space-y-1 min-w-0">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <CardTitle className="text-base">{shortName}</CardTitle>
                            {match ? <StatusBadge status={match.status} /> : null}
                            <StatusBadge status={verStatus} />
                            <Badge variant="outline" className="text-[10px]">
                              {t('financing.noConfirmedAmount')}
                            </Badge>
                          </div>
                          <p className="text-xs font-medium text-foreground">{name}</p>
                          <p className="text-xs text-muted-foreground">
                            {t('financing.authority')}: {authority}
                          </p>
                        </div>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          onClick={() => handleUseSchemeInSim(code)}
                          className="shrink-0"
                        >
                          <Calculator className="h-3.5 w-3.5" aria-hidden="true" />
                          {lang === 'hi' ? 'सिम्युलेटर में उपयोग करें' : 'Use in simulator'}
                        </Button>
                      </div>
                    </CardHeader>
                    <CardContent className="space-y-3 text-xs">
                      <p className="text-foreground leading-relaxed">{summary}</p>

                      {showIndicativeRule ? (
                        <div className="rounded-lg border border-primary/30 bg-accent/20 p-3 space-y-1">
                          <span className="font-semibold text-foreground block">
                            {t('financing.indicativeRule')}
                          </span>
                          <p className="text-muted-foreground leading-relaxed">
                            {match?.indicative_policy_rule}
                          </p>
                        </div>
                      ) : null}

                      <div className="flex flex-wrap items-center gap-1.5">
                        {assistTypes.map((at) => (
                          <Badge key={at} variant="secondary" className="text-[10px]">
                            {assistanceLabel(at, lang)}
                          </Badge>
                        ))}
                        <Badge variant="outline" className="text-[10px] tabular-nums">
                          {t('financing.validity')}: {effDate || '—'} → {expDate || (lang === 'hi' ? 'खुला/अनिर्दिष्ट' : 'Open/unspecified')}
                        </Badge>
                        <Badge variant="outline" className="text-[10px] tabular-nums">
                          {lang === 'hi' ? 'अंतिम जाँच' : 'Checked'}: {lastChecked}
                        </Badge>
                      </div>

                      {verNotes ? (
                        <div className="rounded-md border border-border bg-muted/30 px-3 py-2 text-[11px] text-muted-foreground">
                          <strong className="text-foreground">
                            {lang === 'hi' ? 'सत्यापन टिप्पणी:' : 'Verification notes:'}
                          </strong>{' '}
                          {verNotes}
                        </div>
                      ) : null}

                      {/* Traceable criteria checklist */}
                      {match ? (
                        <div className="space-y-1.5">
                          <h4 className="font-semibold text-foreground">
                            {t('financing.criteriaChecklist')}
                          </h4>
                          <ul className="space-y-1.5 rounded-lg border border-border bg-background p-3">
                            {match.criterion_results.map((cr) => (
                              <li key={cr.criterion_id} className="flex items-start gap-2">
                                {outcomeIcon(cr.outcome)}
                                <div className="min-w-0">
                                  <span className="font-medium text-foreground">
                                    {cr.field.replace(/_/g, ' ')}
                                  </span>
                                  <span className="text-muted-foreground">
                                    {' '}— {lang === 'hi' ? cr.reason_hi : cr.reason_en}
                                  </span>
                                </div>
                              </li>
                            ))}
                          </ul>
                        </div>
                      ) : scheme?.criteria && scheme.criteria.length > 0 ? (
                        <div className="space-y-1.5">
                          <h4 className="font-semibold text-foreground">
                            {t('financing.criteriaChecklist')}
                          </h4>
                          <ul className="list-disc pl-5 space-y-0.5 text-muted-foreground">
                            {scheme.criteria.map((cr) => (
                              <li key={cr.id}>
                                {lang === 'hi' ? cr.description_hi : cr.description_en}
                              </li>
                            ))}
                          </ul>
                        </div>
                      ) : null}

                      {/* Official verbatim URLs only (never fabricated) */}
                      <div className="flex flex-wrap items-center gap-2 pt-1">
                        <span className="font-semibold text-foreground">
                          {t('financing.officialSource')}:
                        </span>
                        {isSafeHttpUrl(appUrl) ? (
                          <a
                            href={appUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-1 rounded-md border border-border bg-background px-2 py-1 text-[11px] font-medium text-primary hover:underline"
                          >
                            {appUrl}
                            <ExternalLink className="h-3 w-3" aria-hidden="true" />
                          </a>
                        ) : null}
                        {sources
                          .filter((s) => isSafeHttpUrl(s.source_url) && s.source_url !== appUrl)
                          .map((s) => (
                            <a
                              key={s.source_url!}
                              href={s.source_url!}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex items-center gap-1 rounded-md border border-border bg-background px-2 py-1 text-[11px] text-primary hover:underline"
                            >
                              {s.title}
                              <ExternalLink className="h-3 w-3" aria-hidden="true" />
                            </a>
                          ))}
                      </div>

                      {paperwork.length > 0 ? (
                        <Collapsible>
                          <CollapsibleTrigger asChild>
                            <Button type="button" variant="ghost" size="sm" className="h-7 px-2 text-xs">
                              {t('financing.paperwork')} ({paperwork.length})
                            </Button>
                          </CollapsibleTrigger>
                          <CollapsibleContent>
                            <ul className="mt-1 list-disc pl-5 space-y-0.5 text-[11px] text-muted-foreground">
                              {paperwork.map((doc, idx) => (
                                <li key={idx}>{doc}</li>
                              ))}
                            </ul>
                          </CollapsibleContent>
                        </Collapsible>
                      ) : null}
                    </CardContent>
                  </Card>
                )
              })}
            </div>
          )}
        </TabsContent>

        {/* TAB 2: Exact Decimal Base vs Financed Simulator */}
        <TabsContent value="simulator" className="mt-4 space-y-5">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-base">{t('financing.simTitle')}</CardTitle>
              <CardDescription>
                {lang === 'hi'
                  ? 'सटीक दशमलव गणित: 0% ब्याज दर मान्य है। अनुदान/सब्सिडी को दोहरा नहीं गिना जाता।'
                  : 'Exact Decimal math: explicit 0% interest supported. Grants and subsidies are never double-counted.'}
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleRunSimulate} className="space-y-4">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div className="space-y-1">
                    <Label htmlFor="sim-opt-prefill" className="text-xs">
                      {t('financing.prefillOption')}
                    </Label>
                    <Select
                      value={simForm.upgrade_option_id || '__none__'}
                      onValueChange={handlePrefillOption}
                    >
                      <SelectTrigger id="sim-opt-prefill"><SelectValue /></SelectTrigger>
                      <SelectContent>
                        <SelectItem value="__none__">{t('common.none')}</SelectItem>
                        {upgradeOptions.map((opt) => (
                          <SelectItem key={opt.id} value={opt.id}>
                            {opt.title}{' '}
                            {opt.upfront_cost_inr === null || opt.upfront_cost_inr === undefined || opt.upfront_cost_inr === ''
                              ? `(${lang === 'hi' ? 'लागत अज्ञात' : 'unknown cost'})`
                              : `(${formatINR(opt.upfront_cost_inr)})`}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sim-scheme-code" className="text-xs">
                      {t('financing.schemeOptional')}
                    </Label>
                    <Select
                      value={simForm.scheme_code || '__none__'}
                      onValueChange={(v) =>
                        setSimForm((prev) => ({ ...prev, scheme_code: v === '__none__' ? '' : v }))
                      }
                    >
                      <SelectTrigger id="sim-scheme-code"><SelectValue /></SelectTrigger>
                      <SelectContent>
                        <SelectItem value="__none__">{t('common.none')}</SelectItem>
                        {(registryData?.schemes ?? []).map((sc) => (
                          <SelectItem key={sc.code} value={sc.code}>
                            {sc.short_name} ({sc.effective_status.replace(/_/g, ' ')})
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                </div>

                {prefillWarning ? (
                  <div className="flex items-start gap-2 rounded-md border border-warning/40 bg-warning-surface px-3 py-2 text-xs text-foreground">
                    <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning" aria-hidden="true" />
                    <span>{prefillWarning}</span>
                  </div>
                ) : null}

                {selectedSchemeInSim && selectedSchemeInSim.effective_status !== 'verified_active' ? (
                  <div className="flex items-start gap-2 rounded-md border border-warning/40 bg-warning-surface px-3 py-2 text-xs text-foreground">
                    <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning" aria-hidden="true" />
                    <span>
                      {selectedSchemeInSim.effective_status === 'expired_inactive'
                        ? lang === 'hi'
                          ? `${selectedSchemeInSim.short_name} समाप्त/निष्क्रिय है — इन प्रोत्साहनों को उपलब्ध न मानें।`
                          : `${selectedSchemeInSim.short_name} is expired/inactive — do not assume these incentives are available.`
                        : lang === 'hi'
                          ? `${selectedSchemeInSim.short_name} को सीधे एजेंसी से सत्यापित करना आवश्यक है।`
                          : `${selectedSchemeInSim.short_name} requires direct verification with the implementing agency.`}
                    </span>
                  </div>
                ) : null}

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  <div className="space-y-1">
                    <Label htmlFor="sim-capex" className="text-xs">{t('financing.capexInr')} *</Label>
                    <Input
                      id="sim-capex"
                      inputMode="decimal"
                      value={simForm.capex_inr}
                      onChange={(e) => setSimForm({ ...simForm, capex_inr: e.target.value })}
                      placeholder={lang === 'hi' ? 'आवश्यक (खाली = अज्ञात)' : 'Required (blank = unknown)'}
                      className="tabular-nums"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sim-tenure" className="text-xs">{t('financing.tenureMonths')} *</Label>
                    <Input
                      id="sim-tenure"
                      inputMode="numeric"
                      value={simForm.tenure_months}
                      onChange={(e) => setSimForm({ ...simForm, tenure_months: e.target.value })}
                      className="tabular-nums"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sim-rate" className="text-xs">{t('financing.annualInterestRate')}</Label>
                    <Input
                      id="sim-rate"
                      inputMode="decimal"
                      value={simForm.annual_interest_rate_pct}
                      onChange={(e) =>
                        setSimForm({ ...simForm, annual_interest_rate_pct: e.target.value })
                      }
                      className="tabular-nums"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sim-timing" className="text-xs">{t('financing.disbursementTiming')}</Label>
                    <Select
                      value={simForm.disbursement_timing}
                      onValueChange={(v) =>
                        setSimForm({ ...simForm, disbursement_timing: v as DisbursementTiming })
                      }
                    >
                      <SelectTrigger id="sim-timing"><SelectValue /></SelectTrigger>
                      <SelectContent>
                        <SelectItem value="upfront">{t('financing.timingUpfront')}</SelectItem>
                        <SelectItem value="reimbursement">{t('financing.timingReimbursement')}</SelectItem>
                        <SelectItem value="annual_subvention">{t('financing.timingAnnualSubvention')}</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sim-grant" className="text-xs">{t('financing.grantInr')}</Label>
                    <Input
                      id="sim-grant"
                      inputMode="decimal"
                      value={simForm.grant_inr}
                      onChange={(e) => setSimForm({ ...simForm, grant_inr: e.target.value })}
                      className="tabular-nums"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sim-subsidy" className="text-xs">{t('financing.capitalSubsidyInr')}</Label>
                    <Input
                      id="sim-subsidy"
                      inputMode="decimal"
                      value={simForm.capital_subsidy_inr}
                      onChange={(e) =>
                        setSimForm({ ...simForm, capital_subsidy_inr: e.target.value })
                      }
                      className="tabular-nums"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sim-subv-pct" className="text-xs">{t('financing.interestSubventionPct')}</Label>
                    <Input
                      id="sim-subv-pct"
                      inputMode="decimal"
                      value={simForm.interest_subvention_pct}
                      onChange={(e) =>
                        setSimForm({ ...simForm, interest_subvention_pct: e.target.value })
                      }
                      className="tabular-nums"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sim-subv-yrs" className="text-xs">{t('financing.interestSubventionYears')}</Label>
                    <Input
                      id="sim-subv-yrs"
                      inputMode="numeric"
                      value={simForm.interest_subvention_years}
                      onChange={(e) =>
                        setSimForm({ ...simForm, interest_subvention_years: e.target.value })
                      }
                      placeholder={t('common.optional')}
                      className="tabular-nums"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sim-fees" className="text-xs">{t('financing.upfrontFeesInr')}</Label>
                    <Input
                      id="sim-fees"
                      inputMode="decimal"
                      value={simForm.upfront_fees_inr}
                      onChange={(e) => setSimForm({ ...simForm, upfront_fees_inr: e.target.value })}
                      className="tabular-nums"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sim-equity" className="text-xs">{t('financing.borrowerContributionInr')}</Label>
                    <Input
                      id="sim-equity"
                      inputMode="decimal"
                      value={simForm.borrower_contribution_inr}
                      onChange={(e) =>
                        setSimForm({ ...simForm, borrower_contribution_inr: e.target.value })
                      }
                      placeholder={t('common.optional')}
                      className="tabular-nums"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sim-principal" className="text-xs">{t('financing.loanPrincipalInr')}</Label>
                    <Input
                      id="sim-principal"
                      inputMode="decimal"
                      value={simForm.loan_principal_inr}
                      onChange={(e) =>
                        setSimForm({ ...simForm, loan_principal_inr: e.target.value })
                      }
                      placeholder={t('common.optional')}
                      className="tabular-nums"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sim-savings" className="text-xs">{t('financing.annualEnergySavingsInr')}</Label>
                    <Input
                      id="sim-savings"
                      inputMode="decimal"
                      value={simForm.annual_energy_savings_inr}
                      onChange={(e) =>
                        setSimForm({ ...simForm, annual_energy_savings_inr: e.target.value })
                      }
                      placeholder={t('common.optional')}
                      className="tabular-nums"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sim-extra" className="text-xs">{t('financing.annualExtraCostInr')}</Label>
                    <Input
                      id="sim-extra"
                      inputMode="decimal"
                      value={simForm.annual_extra_cost_inr}
                      onChange={(e) =>
                        setSimForm({ ...simForm, annual_extra_cost_inr: e.target.value })
                      }
                      className="tabular-nums"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="sim-lifetime" className="text-xs">{t('financing.lifetimeYears')}</Label>
                    <Input
                      id="sim-lifetime"
                      inputMode="numeric"
                      value={simForm.lifetime_years}
                      onChange={(e) => setSimForm({ ...simForm, lifetime_years: e.target.value })}
                      className="tabular-nums"
                    />
                  </div>
                </div>

                {simError ? (
                  <p className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive" role="alert">
                    {simError}
                  </p>
                ) : null}

                <div className="flex flex-wrap items-center gap-2">
                  <Button type="submit" disabled={simLoading}>
                    {simLoading ? t('common.loadingSection') : t('financing.runSimulate')}
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => {
                      setSimForm(DEFAULT_SIM_FORM)
                      setSimResult(null)
                      setLastSimPayload(null)
                      setSimError(null)
                      setPrefillWarning(null)
                    }}
                  >
                    {t('common.reset')}
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>

          {simResult ? (
            <div className="space-y-4">
              {/* Save Scenario bar (Owner only) */}
              {isOwner ? (
                <Card>
                  <CardContent className="pt-4">
                    <div className="flex flex-col gap-2 sm:flex-row">
                      <Input
                        value={scenarioName}
                        onChange={(e) => setScenarioName(e.target.value)}
                        placeholder={t('financing.scenarioName')}
                      />
                      <Button
                        type="button"
                        size="sm"
                        disabled={savingScenario || !scenarioName.trim()}
                        onClick={handleSaveScenario}
                        className="shrink-0"
                      >
                        <Save className="h-3.5 w-3.5" aria-hidden="true" />
                        {t('financing.saveScenario')}
                      </Button>
                    </div>
                  </CardContent>
                </Card>
              ) : null}

              {/* Base vs Financed side-by-side */}
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                <Card>
                  <CardHeader className="pb-2">
                    <div className="flex items-center justify-between gap-2">
                      <CardTitle className="text-base">{t('financing.baseUnlevered')}</CardTitle>
                      <Badge variant="outline">{lang === 'hi' ? 'परियोजना स्तर' : 'Project level'}</Badge>
                    </div>
                  </CardHeader>
                  <CardContent className="grid grid-cols-2 gap-3 text-xs">
                    <div className="rounded-lg border border-border bg-muted/30 p-3">
                      <span className="text-muted-foreground block">{t('financing.capexInr')}</span>
                      <span className="text-lg font-bold tabular-nums">
                        {formatINR(simResult.base_vs_financed.base_unlevered.capex_inr, 2)}
                      </span>
                    </div>
                    <div className="rounded-lg border border-border bg-muted/30 p-3">
                      <span className="text-muted-foreground block">{t('financing.projectNetCf')}</span>
                      <span className="text-lg font-bold tabular-nums">
                        {formatINR(simResult.net_annual_cash_flow_project_inr, 2)}
                      </span>
                    </div>
                    <div className="rounded-lg border border-border bg-muted/30 p-3 col-span-2">
                      <span className="text-muted-foreground block">{t('financing.projectPayback')}</span>
                      <span className="text-lg font-bold tabular-nums">
                        {simResult.project_simple_payback_months !== null
                          ? `${formatNumberIN(simResult.project_simple_payback_months, 1)} ${t('planning.months')}`
                          : '—'}
                      </span>
                    </div>
                  </CardContent>
                </Card>

                <Card className="border-primary/35">
                  <CardHeader className="pb-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <CardTitle className="text-base">{t('financing.financedLevered')}</CardTitle>
                      <Badge variant="info">{lang === 'hi' ? 'उधारकर्ता स्तर' : 'Borrower level'}</Badge>
                    </div>
                  </CardHeader>
                  <CardContent className="grid grid-cols-2 gap-3 text-xs">
                    <div className="rounded-lg border border-border bg-muted/30 p-3">
                      <span className="text-muted-foreground block">{t('financing.emi')}</span>
                      <span className="text-lg font-bold tabular-nums text-primary">
                        {formatINR(simResult.emi_inr, 2)}
                      </span>
                    </div>
                    <div className="rounded-lg border border-border bg-muted/30 p-3">
                      <span className="text-muted-foreground block">{t('financing.loanPrincipalInr')}</span>
                      <span className="text-lg font-bold tabular-nums">
                        {formatINR(simResult.loan_principal_inr, 2)}
                      </span>
                    </div>
                    <div className="rounded-lg border border-border bg-muted/30 p-3">
                      <span className="text-muted-foreground block">{t('financing.totalRepaid')}</span>
                      <span className="text-base font-bold tabular-nums">
                        {formatINR(simResult.total_repaid_inr, 2)}
                      </span>
                    </div>
                    <div className="rounded-lg border border-border bg-muted/30 p-3">
                      <span className="text-muted-foreground block">{t('financing.totalInterest')}</span>
                      <span className="text-base font-bold tabular-nums">
                        {formatINR(simResult.total_interest_inr, 2)}
                      </span>
                    </div>
                    <div className="rounded-lg border border-border bg-muted/30 p-3">
                      <span className="text-muted-foreground block">{t('financing.borrowingCost')}</span>
                      <span className="text-base font-bold tabular-nums">
                        {formatINR(simResult.total_borrowing_cost_inr, 2)}
                      </span>
                    </div>
                    <div className="rounded-lg border border-border bg-muted/30 p-3">
                      <span className="text-muted-foreground block">{t('financing.borrowerYear1Cf')}</span>
                      <span className="text-base font-bold tabular-nums">
                        {formatINR(simResult.net_annual_cash_flow_borrower_year1_inr, 2)}
                      </span>
                    </div>
                    <div className="rounded-lg border border-border bg-muted/30 p-3">
                      <span className="text-muted-foreground block">{t('financing.borrowerPayback')}</span>
                      <span className="text-base font-bold tabular-nums">
                        {simResult.borrower_payback_months !== null
                          ? `${formatNumberIN(simResult.borrower_payback_months, 1)} ${t('planning.months')}`
                          : '—'}
                      </span>
                    </div>
                    <div className="rounded-lg border border-border bg-muted/30 p-3">
                      <span className="text-muted-foreground block">
                        {lang === 'hi' ? 'प्रभावी वार्षिक दर' : 'Effective annual rate'}
                      </span>
                      <span className="text-base font-bold tabular-nums">
                        {formatNumberIN(simResult.effective_annual_interest_rate_pct, 2)}%
                      </span>
                    </div>
                  </CardContent>
                </Card>
              </div>

              {/* Disbursement & double-counting verification */}
              <Card>
                <CardContent className="pt-4 space-y-2 text-xs">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant={simResult.double_counting_check.passed ? 'success' : 'destructive'}>
                      {simResult.double_counting_check.passed
                        ? lang === 'hi'
                          ? 'दोहरी गणना जाँच पास'
                          : 'No double-counting verified'
                        : lang === 'hi'
                          ? 'दोहरी गणना चेतावनी'
                          : 'Double-counting warning'}
                    </Badge>
                    <Badge variant="outline">
                      {lang === 'hi' ? 'वितरण नियम' : 'Timing'}: {simResult.disbursement_timing}
                    </Badge>
                    <span className="text-muted-foreground tabular-nums">
                      {lang === 'hi' ? 'इक्विटी + ऋण' : 'Equity + Loan'}:{' '}
                      {formatINR(simResult.double_counting_check.principal_plus_equity_inr, 2)}
                    </span>
                  </div>
                  <p className="text-foreground leading-relaxed">
                    {lang === 'hi' ? simResult.disbursement_note_hi : simResult.disbursement_note_en}
                  </p>
                  {simResult.unknown_inputs.length > 0 ? (
                    <div className="rounded-md border border-warning/40 bg-warning-surface px-3 py-2">
                      <strong>{t('financing.unknownInputs')}:</strong>{' '}
                      {simResult.unknown_inputs.join(', ')}
                    </div>
                  ) : null}
                  {simResult.assumptions.length > 0 ? (
                    <div className="space-y-1">
                      <strong className="text-foreground">{t('financing.assumptions')}:</strong>
                      <ul className="list-disc pl-5 space-y-0.5 text-muted-foreground">
                        {simResult.assumptions.map((a, idx) => (
                          <li key={idx}>{a}</li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                </CardContent>
              </Card>

              {/* Cash-flow chart */}
              {chartData.length > 0 ? (
                <Card>
                  <CardHeader className="pb-2">
                    <CardTitle className="text-base">{t('financing.amortizationTitle')}</CardTitle>
                    <CardDescription>
                      {lang === 'hi'
                        ? 'सभी मान भारतीय रुपये (₹) में।'
                        : 'All values in Indian Rupees (₹). Project vs borrower cash flows shown separately.'}
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <div className="h-72 w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <ComposedChart data={chartData} margin={{ top: 10, right: 16, left: 10, bottom: 10 }}>
                          <CartesianGrid stroke="hsl(var(--border))" strokeDasharray="3 3" />
                          <XAxis dataKey="year" tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }} />
                          <YAxis
                            tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }}
                            tickFormatter={(v) => `₹${formatNumberIN(Number(v), 0)}`}
                          />
                          <Tooltip
                            formatter={(val: unknown, name: unknown) => [
                              formatINR(val as number | null, 0),
                              String(name),
                            ]}
                          />
                          <Legend />
                          <Bar
                            dataKey="payments"
                            name={lang === 'hi' ? 'वार्षिक ऋण भुगतान' : 'Annual debt payment'}
                            fill="hsl(var(--chart-4))"
                            radius={[3, 3, 0, 0]}
                          />
                          {simResult.annual_energy_savings_inr !== null ? (
                            <>
                              <Bar
                                dataKey="projectCf"
                                name={t('financing.projectNetCf')}
                                fill="hsl(var(--chart-2))"
                                radius={[3, 3, 0, 0]}
                              />
                              <Bar
                                dataKey="borrowerCf"
                                name={lang === 'hi' ? 'उधारकर्ता शुद्ध नकद प्रवाह' : 'Borrower net cash flow'}
                                fill="hsl(var(--chart-1))"
                                radius={[3, 3, 0, 0]}
                              />
                              <Line
                                type="monotone"
                                dataKey="cumulativeBorrower"
                                name={lang === 'hi' ? 'संचयी उधारकर्ता नकद प्रवाह' : 'Cumulative borrower CF'}
                                stroke="hsl(var(--chart-3))"
                                strokeWidth={2}
                                dot={false}
                              />
                            </>
                          ) : null}
                        </ComposedChart>
                      </ResponsiveContainer>
                    </div>
                  </CardContent>
                </Card>
              ) : null}

              {/* Amortization table */}
              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="text-base">{t('financing.amortizationTitle')}</CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="overflow-x-auto">
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>{lang === 'hi' ? 'वर्ष' : 'Year'}</TableHead>
                          <TableHead className="text-right">{lang === 'hi' ? 'प्रारंभिक शेष' : 'Opening'}</TableHead>
                          <TableHead className="text-right">{lang === 'hi' ? 'भुगतान' : 'Payments'}</TableHead>
                          <TableHead className="text-right">{lang === 'hi' ? 'मूलधन' : 'Principal'}</TableHead>
                          <TableHead className="text-right">{lang === 'hi' ? 'ब्याज' : 'Interest'}</TableHead>
                          <TableHead className="text-right">{lang === 'hi' ? 'सब्सिडी/प्रतिपूर्ति' : 'Rebate / Reimb.'}</TableHead>
                          <TableHead className="text-right">{lang === 'hi' ? 'अंतिम शेष' : 'Closing'}</TableHead>
                          <TableHead className="text-right">{lang === 'hi' ? 'परियोजना CF' : 'Project CF'}</TableHead>
                          <TableHead className="text-right">{lang === 'hi' ? 'उधारकर्ता CF' : 'Borrower CF'}</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {simResult.amortization_summary.map((row) => (
                          <TableRow key={row.year}>
                            <TableCell className="tabular-nums font-medium">{row.year}</TableCell>
                            <TableCell className="text-right tabular-nums whitespace-nowrap">{formatINR(row.opening_balance_inr, 2)}</TableCell>
                            <TableCell className="text-right tabular-nums whitespace-nowrap">{formatINR(row.payments_inr, 2)}</TableCell>
                            <TableCell className="text-right tabular-nums whitespace-nowrap">{formatINR(row.principal_inr, 2)}</TableCell>
                            <TableCell className="text-right tabular-nums whitespace-nowrap">{formatINR(row.interest_inr, 2)}</TableCell>
                            <TableCell className="text-right tabular-nums whitespace-nowrap">
                              {formatINR(row.subvention_rebate_inr + row.reimbursement_inr, 2)}
                            </TableCell>
                            <TableCell className="text-right tabular-nums whitespace-nowrap">{formatINR(row.closing_balance_inr, 2)}</TableCell>
                            <TableCell className="text-right tabular-nums whitespace-nowrap">
                              {row.net_cash_flow_project_inr !== null ? formatINR(row.net_cash_flow_project_inr, 2) : '—'}
                            </TableCell>
                            <TableCell className="text-right tabular-nums whitespace-nowrap">
                              {row.net_cash_flow_borrower_inr !== null ? formatINR(row.net_cash_flow_borrower_inr, 2) : '—'}
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </div>
                </CardContent>
              </Card>
            </div>
          ) : null}
        </TabsContent>

        {/* TAB 3: Saved Scenarios (OWNER only) */}
        <TabsContent value="scenarios" className="mt-4 space-y-4">
          {!isOwner ? (
            <ErrorState kind="permission" message={t('financing.ownerOnlyScenarios')} />
          ) : scenariosLoading ? (
            <Skeleton className="h-44 w-full" />
          ) : scenariosError ? (
            <ErrorState
              kind="generic"
              message={scenariosError}
              onRetry={() => setReloadNonce((n) => n + 1)}
            />
          ) : scenarios.length === 0 ? (
            <EmptyState
              title={t('financing.noScenarios')}
              description={
                lang === 'hi'
                  ? 'लोन व सब्सिडी सिम्युलेटर टैब से कोई सिमुलेशन चलाकर उसे यहाँ सहेजें।'
                  : 'Run a simulation in the Loan & Subsidy Simulator tab and save it here for comparison.'
              }
            />
          ) : (
            <Card>
              <CardContent className="pt-4">
                <div className="overflow-x-auto">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>{t('financing.scenarioName')}</TableHead>
                        <TableHead>{lang === 'hi' ? 'योजना' : 'Scheme'}</TableHead>
                        <TableHead className="text-right">{t('financing.capexInr')}</TableHead>
                        <TableHead className="text-right">{t('financing.tenureMonths')}</TableHead>
                        <TableHead className="text-right">{t('financing.emi')}</TableHead>
                        <TableHead className="text-right">{t('financing.borrowingCost')}</TableHead>
                        <TableHead className="text-right">{t('common.actions')}</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {scenarios.map((sc) => (
                        <TableRow key={sc.id}>
                          <TableCell className="font-medium whitespace-nowrap">
                            <div>{sc.name}</div>
                            {sc.created_at ? (
                              <span className="text-[10px] text-muted-foreground tabular-nums">
                                {formatDateIN(sc.created_at, lang)}
                              </span>
                            ) : null}
                          </TableCell>
                          <TableCell className="whitespace-nowrap">
                            {sc.scheme_code ? (
                              <Badge variant="outline" className="text-[10px]">
                                {sc.scheme_code}
                              </Badge>
                            ) : '—'}
                          </TableCell>
                          <TableCell className="text-right tabular-nums whitespace-nowrap">
                            {formatINR(sc.result_json.capex_inr, 2)}
                          </TableCell>
                          <TableCell className="text-right tabular-nums">
                            {sc.result_json.tenure_months}
                          </TableCell>
                          <TableCell className="text-right tabular-nums whitespace-nowrap">
                            {formatINR(sc.result_json.emi_inr, 2)}
                          </TableCell>
                          <TableCell className="text-right tabular-nums whitespace-nowrap">
                            {formatINR(sc.result_json.total_borrowing_cost_inr, 2)}
                          </TableCell>
                          <TableCell className="text-right whitespace-nowrap">
                            <div className="inline-flex items-center gap-1">
                              <Button
                                type="button"
                                size="sm"
                                variant="outline"
                                onClick={() => handleLoadScenario(sc)}
                              >
                                {t('financing.loadScenario')}
                              </Button>
                              <Button
                                type="button"
                                size="icon"
                                variant="ghost"
                                aria-label={t('financing.deleteScenario')}
                                onClick={() => setDeleteTarget(sc)}
                              >
                                <Trash2 className="h-3.5 w-3.5 text-destructive" aria-hidden="true" />
                              </Button>
                            </div>
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              </CardContent>
            </Card>
          )}
        </TabsContent>
      </Tabs>

      <AlertDialog open={Boolean(deleteTarget)} onOpenChange={(o) => !o && setDeleteTarget(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              {lang === 'hi' ? 'सहेजा गया वित्तपोषण परिदृश्य हटाएँ?' : 'Delete financing scenario?'}
            </AlertDialogTitle>
            <AlertDialogDescription>
              {lang === 'hi'
                ? `"${deleteTarget?.name}" को स्थायी रूप से हटाएँ?`
                : `Permanently delete "${deleteTarget?.name}"?`}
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

export default FinancingView
