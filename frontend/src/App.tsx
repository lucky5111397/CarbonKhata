import { Suspense, lazy, useState, useEffect, useCallback, useRef } from 'react'
import { Plus, RotateCcw, Loader2, ShieldAlert } from 'lucide-react'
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
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from '@/components/ui/breadcrumb'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { ErrorState } from '@/components/ui/error-state'
import { toast } from '@/components/ui/sonner'
import { useI18n } from '@/lib/i18n'
import {
  ApiError,
  calculateAudit,
  calculateLedger,
  enterDemoWorkspace,
  generateRecommendations,
  getMe,
  listPeriods,
  listUpgradeOptions,
  logout,
  optimizeUpgrades,
  resetDemoWorkspace,
  switchContext,
} from '@/services/api'
import { PRESET_AUDITS } from '@/data/presetAudits'
import { AuthScreen } from '@/components/AuthScreen'
import { DesktopSidebar, Navbar } from '@/components/Navbar'
import { BottomNav, type AppRoute } from '@/components/BottomNav'
import { PWAInstallPrompt } from '@/components/PWAInstallPrompt'
import { OverviewView } from '@/components/OverviewView'
import { RecordsLedger } from '@/components/RecordsLedger'
import { DocumentReview } from '@/components/DocumentReview'
import { TallyImportView } from '@/components/TallyImportView'
import { OnboardingWizard } from '@/components/OnboardingWizard'
import { WorkspaceSettings } from '@/components/WorkspaceSettings'
import type {
  AuthContext,
  BudgetOptimizationResult,
  LedgerCalculation,
  ReportingPeriod,
  UpgradeOption,
} from '@/types/platform'
import type { AuditInput, AuditResult, CircularIntervention } from '@/types/audit'

// Lazy-load heavy chart, planning, reporting, buyer, wizard, and assistant views
const HotspotAnalyzer = lazy(() =>
  import('@/components/HotspotAnalyzer').then((m) => ({ default: m.HotspotAnalyzer }))
)
const SankeyFlow = lazy(() =>
  import('@/components/SankeyFlow').then((m) => ({ default: m.SankeyFlow }))
)
const RecommendationCards = lazy(() =>
  import('@/components/RecommendationCards').then((m) => ({ default: m.RecommendationCards }))
)
const WhatIfSimulator = lazy(() =>
  import('@/components/WhatIfSimulator').then((m) => ({ default: m.WhatIfSimulator }))
)
const DataEvidenceView = lazy(() =>
  import('@/components/DataEvidenceView').then((m) => ({ default: m.DataEvidenceView }))
)
const TrendsForecastView = lazy(() =>
  import('@/components/TrendsForecastView').then((m) => ({ default: m.TrendsForecastView }))
)
const ComplianceReport = lazy(() =>
  import('@/components/ComplianceReport').then((m) => ({ default: m.ComplianceReport }))
)
const BuyerWorkspace = lazy(() =>
  import('@/components/BuyerWorkspace').then((m) => ({ default: m.BuyerWorkspace }))
)
const AuditWizard = lazy(() =>
  import('@/components/AuditWizard').then((m) => ({ default: m.AuditWizard }))
)
const ChatAssistant = lazy(() =>
  import('@/components/ChatAssistant').then((m) => ({ default: m.ChatAssistant }))
)
const FinancingView = lazy(() =>
  import('@/components/FinancingView').then((m) => ({ default: m.FinancingView }))
)
const ImpactTrackerView = lazy(() =>
  import('@/components/ImpactTrackerView').then((m) => ({ default: m.ImpactTrackerView }))
)
const PassportVerifyView = lazy(() =>
  import('@/components/PassportVerifyView').then((m) => ({ default: m.PassportVerifyView }))
)

const ALL_ROUTES: AppRoute[] = [
  'overview',
  'ledger',
  'documents',
  'evidence',
  'tally',
  'hotspots',
  'flow',
  'trends',
  'upgrades',
  'simulator',
  'financing',
  'impact',
  'reports',
  'onboarding',
  'settings',
  'buyer_reports',
  'buyer_targets',
  'buyer_rollup',
  'buyer_clarifications',
]

const BUYER_ROUTES = new Set<AppRoute>([
  'buyer_reports',
  'buyer_targets',
  'buyer_rollup',
  'buyer_clarifications',
  'reports',
])

function readPassportRefFromHash(): string | null {
  if (typeof window === 'undefined') return null
  const raw = window.location.hash.replace(/^#\/?/, '').trim()
  if (raw.startsWith('passport/')) {
    const code = raw.slice('passport/'.length)
    try {
      return decodeURIComponent(code).trim() || null
    } catch {
      return code || null
    }
  }
  return null
}

function readRouteFromHash(): AppRoute {
  if (typeof window === 'undefined') return 'overview'
  const cleaned = window.location.hash.replace(/^#\/?/, '').trim() as AppRoute
  return ALL_ROUTES.includes(cleaned) ? cleaned : 'overview'
}

function getRouteLabelKey(route: AppRoute): string {
  switch (route) {
    case 'overview':
      return 'nav.overview'
    case 'ledger':
      return 'nav.ledger'
    case 'documents':
      return 'nav.documents'
    case 'evidence':
      return 'nav.evidence'
    case 'tally':
      return 'nav.tally'
    case 'hotspots':
      return 'nav.hotspots'
    case 'flow':
      return 'nav.flow'
    case 'trends':
      return 'nav.trends'
    case 'upgrades':
      return 'nav.upgrades'
    case 'simulator':
      return 'nav.simulator'
    case 'financing':
      return 'nav.financing'
    case 'impact':
      return 'nav.impact'
    case 'reports':
      return 'nav.reports'
    case 'onboarding':
      return 'nav.onboarding'
    case 'settings':
      return 'nav.settings'
    case 'buyer_reports':
      return 'nav.buyerReports'
    case 'buyer_targets':
      return 'nav.buyerTargets'
    case 'buyer_rollup':
      return 'nav.buyerRollup'
    case 'buyer_clarifications':
      return 'nav.buyerClarifications'
    default:
      return 'nav.overview'
  }
}

function getRouteGroupKey(route: AppRoute): string | null {
  switch (route) {
    case 'ledger':
    case 'documents':
    case 'evidence':
    case 'tally':
      return 'nav.groups.records'
    case 'hotspots':
    case 'flow':
    case 'trends':
      return 'nav.groups.emissions'
    case 'upgrades':
    case 'simulator':
      return 'nav.groups.planning'
    case 'financing':
      return 'nav.groups.financing'
    case 'impact':
      return 'nav.groups.impact'
    case 'reports':
      return 'nav.groups.reporting'
    case 'onboarding':
    case 'settings':
      return 'nav.groups.workspace'
    case 'buyer_reports':
    case 'buyer_targets':
    case 'buyer_rollup':
    case 'buyer_clarifications':
      return 'nav.groups.buyer'
    default:
      return null
  }
}

function readInviteTokenFromSearch(): string | null {
  if (typeof window === 'undefined') return null
  try {
    const token = new URLSearchParams(window.location.search).get('invite')
    return token && token.trim() ? token.trim() : null
  } catch {
    return null
  }
}

function clearInviteTokenFromUrl(): void {
  if (typeof window === 'undefined') return
  try {
    const url = new URL(window.location.href)
    if (url.searchParams.has('invite')) {
      url.searchParams.delete('invite')
      const next = `${url.pathname}${url.search}${url.hash}`
      window.history.replaceState({}, '', next)
    }
  } catch {
    // Ignore history API issues
  }
}

function computeAnnualizedElectricity(
  calc: LedgerCalculation | null,
  period: ReportingPeriod | null,
  isDemo: boolean
): { annualKwh: number | undefined; factor: number | undefined } {
  if (!calc) return { annualKwh: undefined, factor: isDemo ? 0.7 : undefined }
  const elecLines = calc.inclusions.filter((i) => i.record_kind === 'electricity')
  if (elecLines.length === 0) {
    return { annualKwh: undefined, factor: isDemo ? 0.7 : undefined }
  }
  let totalKwh = 0
  let hasAnyKwh = false
  let factor: number | undefined = undefined
  for (const line of elecLines) {
    const rawQty = line.normalised_quantity ?? line.quantity
    const rawUnit = (line.normalised_unit ?? line.unit ?? '').trim().toLowerCase()
    if (rawQty !== null && rawQty !== undefined && Number.isFinite(rawQty)) {
      let kwh = rawQty
      if (rawUnit === 'mwh') kwh = rawQty * 1000
      else if (rawUnit === 'wh') kwh = rawQty / 1000
      totalKwh += kwh
      hasAnyKwh = true
    }
    if (factor === undefined && line.factor_value !== null && line.factor_value !== undefined) {
      factor = line.factor_value
    }
  }
  if (!hasAnyKwh) {
    return { annualKwh: undefined, factor: factor ?? (isDemo ? 0.7 : undefined) }
  }
  let annualKwh = totalKwh * 12
  if (period?.start_date && period?.end_date) {
    const start = new Date(`${period.start_date}T00:00:00Z`)
    const end = new Date(`${period.end_date}T00:00:00Z`)
    if (!Number.isNaN(start.getTime()) && !Number.isNaN(end.getTime())) {
      const days = Math.floor((end.getTime() - start.getTime()) / 86400000) + 1
      const lastDayOfStartMonth = new Date(
        Date.UTC(start.getUTCFullYear(), start.getUTCMonth() + 1, 0)
      ).getUTCDate()
      const isFullCalendarMonth =
        start.getUTCFullYear() === end.getUTCFullYear() &&
        start.getUTCMonth() === end.getUTCMonth() &&
        start.getUTCDate() === 1 &&
        end.getUTCDate() === lastDayOfStartMonth
      if (isFullCalendarMonth) {
        annualKwh = totalKwh * 12
      } else if (days > 0) {
        annualKwh = (totalKwh * 365) / days
      }
    }
  }
  return { annualKwh, factor: factor ?? (isDemo ? 0.7 : undefined) }
}

function ViewSkeleton() {
  return (
    <div className="space-y-4" aria-busy="true">
      <Skeleton className="h-12 w-72" />
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Skeleton className="h-32 w-full" />
        <Skeleton className="h-32 w-full" />
        <Skeleton className="h-32 w-full" />
      </div>
      <Skeleton className="h-64 w-full" />
    </div>
  )
}

export function App() {
  const { t, lang, setLang } = useI18n()

  const [auth, setAuth] = useState<AuthContext | null>(null)
  const [authLoading, setAuthLoading] = useState(true)
  const [authBootError, setAuthBootError] = useState<string | null>(null)
  const [pendingInviteToken, setPendingInviteToken] = useState<string | null>(() =>
    readInviteTokenFromSearch()
  )
  const [passportRef, setPassportRef] = useState<string | null>(() => readPassportRefFromHash())
  const [selectedBuyerReportId, setSelectedBuyerReportId] = useState<string | null>(null)
  const [upgradeOptions, setUpgradeOptions] = useState<UpgradeOption[]>([])

  const [route, setRouteState] = useState<AppRoute>(() => readRouteFromHash())
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const [assistantOpen, setAssistantOpen] = useState(false)
  const [wizardOpen, setWizardOpen] = useState(false)
  const [resetDemoOpen, setResetDemoOpen] = useState(false)
  const [resettingDemo, setResettingDemo] = useState(false)

  // Workspace context data
  const [periods, setPeriods] = useState<ReportingPeriod[]>([])
  const [activePeriodId, setActivePeriodId] = useState<string | null>(null)
  const [ledgerCalc, setLedgerCalc] = useState<LedgerCalculation | null>(null)
  const [optimization, setOptimization] = useState<BudgetOptimizationResult | null>(null)
  const [overviewLoading, setOverviewLoading] = useState(false)
  const [overviewError, setOverviewError] = useState<string | null>(null)
  const [dataVersion, setDataVersion] = useState(0)

  // Legacy preset / Quick Setup state (in-memory only — loaded ONLY when user picks a preset or saves in AuditWizard)
  const [auditInput, setAuditInput] = useState<AuditInput | null>(null)
  const [auditResult, setAuditResult] = useState<AuditResult | null>(null)
  const [legacyRecs, setLegacyRecs] = useState<CircularIntervention[]>([])
  const [activeInterventionIds, setActiveInterventionIds] = useState<string[]>([])
  const [usingLegacyPreset, setUsingLegacyPreset] = useState(false)

  const overviewAbortRef = useRef<AbortController | null>(null)
  const initialSessionLoadedRef = useRef(false)

  const navigate = useCallback((next: AppRoute) => {
    setPassportRef(null)
    setRouteState(next)
    if (typeof window !== 'undefined' && window.location.hash !== `#/${next}`) {
      window.location.hash = `/${next}`
    }
    window.scrollTo({ top: 0, behavior: 'auto' })
  }, [])

  // Sync browser back/forward buttons via hashchange (including #/passport/:ref)
  useEffect(() => {
    const onHashChange = () => {
      const ref = readPassportRefFromHash()
      setPassportRef(ref)
      if (!ref) {
        setRouteState(readRouteFromHash())
      }
    }
    window.addEventListener('hashchange', onHashChange)
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [])

  // Enforce RBAC route isolation whenever role changes (do NOT hijack #/passport/:ref!)
  useEffect(() => {
    if (!auth || passportRef) return
    if (auth.role === 'buyer_reviewer' && !BUYER_ROUTES.has(route)) {
      navigate('buyer_reports')
    } else if (
      auth.role !== 'buyer_reviewer' &&
      (route === 'buyer_reports' ||
        route === 'buyer_targets' ||
        route === 'buyer_rollup' ||
        route === 'buyer_clarifications')
    ) {
      navigate('overview')
    }
  }, [auth, route, passportRef, navigate])

  // Load owner upgrade options when visiting Financing or Impact Tracking views
  useEffect(() => {
    if (
      !auth ||
      auth.role !== 'owner' ||
      !auth.active_org ||
      (route !== 'financing' && route !== 'impact')
    ) {
      return
    }
    const controller = new AbortController()
    listUpgradeOptions(auth.active_facility?.id, { signal: controller.signal })
      .then((res) => {
        if (!controller.signal.aborted) setUpgradeOptions(res)
      })
      .catch(() => {
        if (!controller.signal.aborted) setUpgradeOptions([])
      })
    return () => controller.abort()
  }, [auth?.active_org?.id, auth?.active_facility?.id, auth?.role, route, dataVersion])

  const loadSession = useCallback(async () => {
    setAuthLoading(true)
    setAuthBootError(null)
    try {
      const me = await getMe()
      setAuth(me)
      if (me.user.preferred_language && me.user.preferred_language !== lang) {
        setLang(me.user.preferred_language)
      }
    } catch (err) {
      if (err instanceof ApiError && err.isUnauthorized) {
        setAuth(null)
      } else {
        setAuth(null)
        setAuthBootError(err instanceof ApiError ? err.message : t('errors.network'))
      }
    } finally {
      setAuthLoading(false)
    }
  }, [])

  useEffect(() => {
    if (initialSessionLoadedRef.current) return
    initialSessionLoadedRef.current = true
    loadSession()
  }, [loadSession])

  const refreshPeriods = useCallback(async (facilityId?: string | null) => {
    if (!facilityId) {
      setPeriods([])
      setActivePeriodId(null)
      return
    }
    try {
      const list = await listPeriods(facilityId)
      setPeriods(list)
      setActivePeriodId((prev) =>
        prev && list.some((p) => p.id === prev) ? prev : list[0]?.id ?? null
      )
    } catch {
      setPeriods([])
      setActivePeriodId(null)
    }
  }, [])

  useEffect(() => {
    if (!auth || auth.role === 'buyer_reviewer') {
      setPeriods([])
      setActivePeriodId(null)
      return
    }
    refreshPeriods(auth.active_facility?.id)
  }, [auth?.active_org?.id, auth?.active_facility?.id, auth?.role, refreshPeriods])

  // Load authoritative backend ledger calculation & upgrade optimization
  const loadOverviewData = useCallback(async () => {
    if (!auth || auth.role === 'buyer_reviewer' || !auth.active_org || !auth.active_facility) {
      setLedgerCalc(null)
      setOptimization(null)
      return
    }
    if (!activePeriodId) {
      setLedgerCalc(null)
      setOptimization(null)
      setOverviewError(null)
      return
    }

    overviewAbortRef.current?.abort()
    const controller = new AbortController()
    overviewAbortRef.current = controller
    setOverviewLoading(true)
    setOverviewError(null)

    try {
      const calc = await calculateLedger(
        {
          facility_id: auth.active_facility.id,
          period_id: activePeriodId,
        },
        { signal: controller.signal }
      )
      setLedgerCalc(calc)

      const budgetRaw = auth.active_org.available_budget_inr
      const tariffRaw = auth.active_org.electricity_tariff_inr
      const budget = budgetRaw !== null && budgetRaw !== undefined ? Number(budgetRaw) : null
      const tariff = tariffRaw !== null && tariffRaw !== undefined ? Number(tariffRaw) : null

      if (budget !== null && Number.isFinite(budget) && tariff !== null && Number.isFinite(tariff) && tariff > 0) {
        const periodForCalc = periods.find((p) => p.id === activePeriodId) ?? null
        const { annualKwh, factor: elecFactor } = computeAnnualizedElectricity(
          calc,
          periodForCalc,
          Boolean(auth.active_org.is_demo_sandbox)
        )
        if (elecFactor !== undefined && elecFactor > 0) {
          try {
            const opt = await optimizeUpgrades(
              {
                facility_id: auth.active_facility.id,
                period_id: activePeriodId,
                budget_inr: budget,
                tariff_inr_per_kwh: tariff,
                objective: 'shortest_payback',
                baseline_annual_kwh: annualKwh ?? null,
                electricity_factor_kg_per_kwh: elecFactor,
                language: lang,
              },
              { signal: controller.signal }
            )
            setOptimization(opt)
          } catch {
            setOptimization(null)
          }
        } else {
          setOptimization(null)
        }
      } else {
        setOptimization(null)
      }
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') return
      setLedgerCalc(null)
      setOverviewError(err instanceof ApiError ? err.message : t('errors.network'))
    } finally {
      if (!controller.signal.aborted) {
        setOverviewLoading(false)
      }
    }
  }, [auth, activePeriodId, periods, lang, t])

  useEffect(() => {
    loadOverviewData()
    return () => overviewAbortRef.current?.abort()
  }, [loadOverviewData, dataVersion])

  // Load legacy preset calculation ONLY when user invokes AuditWizard/presets
  const runLegacyAudit = useCallback(async (input: AuditInput) => {
    try {
      const [res, recs] = await Promise.all([
        calculateAudit(input),
        generateRecommendations(input),
      ])
      setAuditResult(res)
      setLegacyRecs(recs)
      setActiveInterventionIds(recs.length > 0 ? [recs[0].id] : [])
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : t('errors.network'))
    }
  }, [t])

  const handleAuthenticated = (ctx: AuthContext, opts?: { inviteConsumed?: boolean }) => {
    setAuth(ctx)
    setAuthBootError(null)
    if (opts?.inviteConsumed) {
      setPendingInviteToken(null)
      clearInviteTokenFromUrl()
    }
    if (ctx.user.preferred_language) setLang(ctx.user.preferred_language)
    // Preserve #/passport/:ref deep link through login/signup!
    const preservedRef = passportRef ?? readPassportRefFromHash()
    if (preservedRef) {
      setPassportRef(preservedRef)
      return
    }
    if (ctx.role === 'buyer_reviewer') {
      navigate('buyer_reports')
    } else if (!ctx.active_org?.onboarding_completed && !ctx.active_org?.is_demo_sandbox) {
      navigate('onboarding')
    } else {
      navigate('overview')
    }
  }

  const handleSwitchOrg = async (orgId: string) => {
    try {
      overviewAbortRef.current?.abort()
      const next = await switchContext({ org_id: orgId })
      setLedgerCalc(null)
      setOptimization(null)
      setOverviewError(null)
      setPeriods([])
      setActivePeriodId(null)
      setSelectedBuyerReportId(null)
      setAuditInput(null)
      setAuditResult(null)
      setLegacyRecs([])
      setActiveInterventionIds([])
      setUsingLegacyPreset(false)
      setUpgradeOptions([])
      setAuth(next)
      setDataVersion((v) => v + 1)
      if (next.role === 'buyer_reviewer') navigate('buyer_reports')
      else navigate('overview')
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : t('errors.network'))
    }
  }

  const handleSwitchFacility = async (facilityId: string) => {
    if (!auth?.active_org) return
    try {
      overviewAbortRef.current?.abort()
      const next = await switchContext({ org_id: auth.active_org.id, facility_id: facilityId })
      setLedgerCalc(null)
      setOptimization(null)
      setOverviewError(null)
      setPeriods([])
      setActivePeriodId(null)
      setUpgradeOptions([])
      setAuth(next)
      setDataVersion((v) => v + 1)
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : t('errors.network'))
    }
  }

  const handleSignOut = async () => {
    setAuthLoading(true)
    try {
      await logout()
    } catch {
      // Clear UI session state regardless of network failure
    } finally {
      setAuth(null)
      setLedgerCalc(null)
      setOptimization(null)
      setPeriods([])
      setActivePeriodId(null)
      setAuditResult(null)
      setLegacyRecs([])
      setUsingLegacyPreset(false)
      setUpgradeOptions([])
      setPassportRef(null)
      window.location.hash = ''
      setAuthLoading(false)
    }
  }

  const handleResetDemo = async () => {
    setResettingDemo(true)
    try {
      await resetDemoWorkspace()
      setResetDemoOpen(false)
      await loadSession()
      setDataVersion((v) => v + 1)
      toast.success(
        lang === 'hi'
          ? 'कानपुर मेटल वर्क्स नमूना कार्यस्थल रीसेट किया गया।'
          : 'Sample workspace reset to November 2026 baseline.'
      )
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : t('errors.network'))
    } finally {
      setResettingDemo(false)
    }
  }

  const handleEnterDemoFromInside = async () => {
    try {
      const ctx = await enterDemoWorkspace()
      setAuth(ctx)
      setDataVersion((v) => v + 1)
      navigate('overview')
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : t('errors.network'))
    }
  }

  const handleRefreshContext = async () => {
    try {
      const me = await getMe()
      setAuth(me)
      await refreshPeriods(me.active_facility?.id)
      setDataVersion((v) => v + 1)
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : t('errors.network'))
    }
  }

  const handleToggleIntervention = (id: string) => {
    setActiveInterventionIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    )
  }

  if (authLoading) {
    return (
      <div className="min-h-screen bg-background text-foreground flex items-center justify-center gap-2.5 text-sm text-muted-foreground">
        <Loader2 className="h-5 w-5 animate-spin text-primary" aria-hidden="true" />
        <span>{t('app.loading')}</span>
      </div>
    )
  }

  if (!auth) {
    return (
      <AuthScreen
        onAuthenticated={handleAuthenticated}
        initialInviteToken={pendingInviteToken}
        backendError={authBootError}
      />
    )
  }

  const activeOrg = auth.active_org
  const activeFacility = auth.active_facility
  const activePeriod = periods.find((p) => p.id === activePeriodId) ?? null
  const isDemo = Boolean(activeOrg?.is_demo_sandbox)
  const isBuyer = auth.role === 'buyer_reviewer'
  const routeGroupKey = getRouteGroupKey(route)

  const { annualKwh: baselineAnnualKwh, factor: elecFactor } = computeAnnualizedElectricity(
    ledgerCalc,
    activePeriod,
    isDemo
  )
  const orgTariff =
    activeOrg?.electricity_tariff_inr !== null && activeOrg?.electricity_tariff_inr !== undefined
      ? Number(activeOrg.electricity_tariff_inr)
      : undefined
  const orgBudget =
    activeOrg?.available_budget_inr !== null && activeOrg?.available_budget_inr !== undefined
      ? Number(activeOrg.available_budget_inr)
      : undefined

  const contextualPrimaryAction = isBuyer
    ? null
    : route === 'overview'
      ? {
          label: t('ledger.addRecord'),
          onClick: () => navigate('ledger'),
          icon: <Plus className="h-3.5 w-3.5" aria-hidden="true" />,
        }
      : null

  return (
    <div className="min-h-screen bg-background text-foreground flex">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-primary focus:px-3 focus:py-2 focus:text-xs focus:font-medium focus:text-primary-foreground"
      >
        {t('app.skipToContent')}
      </a>

      <DesktopSidebar
        activeRoute={route}
        onSelectRoute={navigate}
        collapsed={sidebarCollapsed}
        onToggleCollapsed={() => setSidebarCollapsed((c) => !c)}
        role={auth.role}
        orgName={activeOrg?.name}
        onOpenWizard={!isBuyer ? () => setWizardOpen(true) : undefined}
      />

      <BottomNav
        open={mobileMenuOpen}
        onOpenChange={setMobileMenuOpen}
        activeRoute={route}
        onSelectRoute={navigate}
        role={auth.role}
        orgName={activeOrg?.name}
        facilityName={activeFacility?.name}
        onOpenWizard={!isBuyer ? () => setWizardOpen(true) : undefined}
      />

      <div className="flex-1 flex flex-col min-w-0">
        <Navbar
          auth={auth}
          periods={periods}
          activePeriodId={activePeriodId}
          onSwitchOrg={handleSwitchOrg}
          onSwitchFacility={handleSwitchFacility}
          onSwitchPeriod={(pid) => {
            setActivePeriodId(pid)
            setDataVersion((v) => v + 1)
          }}
          onOpenMobileMenu={() => setMobileMenuOpen(true)}
          onOpenAssistant={() => setAssistantOpen(true)}
          onSignOut={handleSignOut}
          primaryAction={contextualPrimaryAction}
        />

        {/* Sample Workspace Banner (ONLY shown when activeOrg.is_demo_sandbox === true) */}
        {isDemo && !isBuyer ? (
          <div
            role="status"
            className="border-b border-warning/35 bg-warning-surface px-4 sm:px-6 py-2.5 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs print:hidden"
          >
            <div className="flex items-start sm:items-center gap-2 text-foreground">
              <ShieldAlert className="h-4 w-4 text-warning shrink-0 mt-0.5 sm:mt-0" aria-hidden="true" />
              <span>{t('demoBanner.message')}</span>
            </div>
            {auth.role === 'owner' ? (
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="h-7 text-xs shrink-0 self-start sm:self-auto"
                onClick={() => setResetDemoOpen(true)}
              >
                <RotateCcw className="h-3 w-3" aria-hidden="true" />
                {t('demoBanner.reset')}
              </Button>
            ) : null}
          </div>
        ) : null}

        <main
          id="main-content"
          className="flex-1 w-full max-w-[1440px] mx-auto px-4 sm:px-6 lg:px-8 py-5 sm:py-6 space-y-5"
        >
          {/* Breadcrumbs */}
          <Breadcrumb className="print:hidden">
            <BreadcrumbList>
              <BreadcrumbItem>
                <BreadcrumbLink
                  href={`#/${isBuyer ? 'buyer_reports' : 'overview'}`}
                  onClick={(e) => {
                    e.preventDefault()
                    navigate(isBuyer ? 'buyer_reports' : 'overview')
                  }}
                >
                  {activeOrg?.name || t('app.name')}
                </BreadcrumbLink>
              </BreadcrumbItem>
              {!passportRef && routeGroupKey && route !== 'overview' ? (
                <>
                  <BreadcrumbSeparator />
                  <BreadcrumbItem>
                    <span>{t(routeGroupKey)}</span>
                  </BreadcrumbItem>
                </>
              ) : null}
              <BreadcrumbSeparator />
              <BreadcrumbItem>
                <BreadcrumbPage>
                  {passportRef ? t('passport.verifyTitle') : t(getRouteLabelKey(route))}
                </BreadcrumbPage>
              </BreadcrumbItem>
            </BreadcrumbList>
          </Breadcrumb>

          <PWAInstallPrompt />

          {passportRef ? (
            <Suspense fallback={<ViewSkeleton />}>
              <PassportVerifyView
                key={`${auth.user.id}:${auth.role}:${activeOrg?.id ?? 'org'}:${activeFacility?.id ?? 'fac'}:${passportRef}`}
                referenceCode={passportRef}
                onBack={() => navigate(isBuyer ? 'buyer_reports' : 'overview')}
              />
            </Suspense>
          ) : null}

          {!passportRef && route === 'overview' && !isBuyer ? (
            <OverviewView
              org={activeOrg}
              role={auth.role}
              facility={activeFacility}
              period={activePeriod}
              isDemo={isDemo}
              ledgerCalc={ledgerCalc}
              optimization={optimization}
              legacyAuditResult={usingLegacyPreset ? auditResult : null}
              loading={overviewLoading}
              error={overviewError}
              onRetry={() => setDataVersion((v) => v + 1)}
              onNavigate={(target) => navigate(target)}
              onEnterDemo={handleEnterDemoFromInside}
            />
          ) : null}

          {!passportRef && route === 'ledger' && !isBuyer && activeOrg ? (
            <RecordsLedger
              key={`${activeOrg.id}:${activeFacility?.id ?? 'fac'}`}
              orgId={activeOrg.id}
              facility={activeFacility}
              period={activePeriod}
              role={auth.role ?? undefined}
              isDemo={isDemo}
              onDataChanged={() => setDataVersion((v) => v + 1)}
              onNavigate={(r) => navigate(r)}
            />
          ) : null}

          {!passportRef && route === 'documents' && !isBuyer ? (
            <DocumentReview
              key={`${activeOrg?.id ?? 'org'}:${activeFacility?.id ?? 'fac'}`}
              facility={activeFacility}
              period={activePeriod}
              onConfirmedToLedger={() => setDataVersion((v) => v + 1)}
            />
          ) : null}

          {!passportRef && route === 'tally' && !isBuyer ? (
            <TallyImportView
              key={`${activeOrg?.id ?? 'org'}:${activeFacility?.id ?? 'fac'}`}
              facility={activeFacility}
              period={activePeriod}
              onImported={() => {
                setDataVersion((v) => v + 1)
                navigate('ledger')
              }}
            />
          ) : null}

          {!passportRef && route === 'onboarding' && !isBuyer && activeOrg ? (
            <OnboardingWizard
              key={activeOrg.id}
              org={activeOrg}
              facilities={auth.facilities}
              periods={periods}
              role={auth.role}
              onUpdated={handleRefreshContext}
              onComplete={() => navigate('overview')}
            />
          ) : null}

          {!passportRef && route === 'settings' && !isBuyer && activeOrg ? (
            <WorkspaceSettings
              key={activeOrg.id}
              org={activeOrg}
              facilities={auth.facilities}
              periods={periods}
              role={auth.role}
              onRefreshContext={handleRefreshContext}
            />
          ) : null}

          <Suspense fallback={<ViewSkeleton />}>
            {!passportRef && route === 'hotspots' && !isBuyer ? (
              <HotspotAnalyzer
                ledgerCalc={ledgerCalc}
                auditResult={usingLegacyPreset ? auditResult : null}
                onOpenSolutions={() => navigate('upgrades')}
              />
            ) : null}

            {!passportRef && route === 'flow' && !isBuyer ? (
              <SankeyFlow
                ledgerCalc={ledgerCalc}
                auditResult={usingLegacyPreset ? auditResult : null}
                auditInput={usingLegacyPreset ? auditInput : null}
                onOpenSolutions={() => navigate('upgrades')}
              />
            ) : null}

            {!passportRef && route === 'evidence' && !isBuyer ? (
              <DataEvidenceView
                key={`${activeOrg?.id ?? 'org'}:${activeFacility?.id ?? 'fac'}:${activePeriod?.id ?? 'per'}`}
                facility={activeFacility}
                period={activePeriod}
                role={auth.role ?? undefined}
                onNavigateToRecord={(_recordId, targetRoute) =>
                  navigate(targetRoute === 'documents' ? 'documents' : 'ledger')
                }
                onRefreshContext={handleRefreshContext}
              />
            ) : null}

            {!passportRef && route === 'trends' && !isBuyer ? (
              <TrendsForecastView
                key={`${activeOrg?.id ?? 'org'}:${activeFacility?.id ?? 'fac'}`}
                orgId={activeOrg?.id}
                facilityId={activeFacility?.id}
                periods={periods}
                activePeriodId={activePeriodId}
                role={auth.role ?? undefined}
              />
            ) : null}

            {!passportRef && route === 'upgrades' && !isBuyer ? (
              <RecommendationCards
                key={`${activeOrg?.id ?? 'org'}:${activeFacility?.id ?? 'fac'}`}
                orgId={activeOrg?.id}
                facilityId={activeFacility?.id}
                periodId={activePeriod?.id}
                role={auth.role ?? undefined}
                isDemo={isDemo}
                tariffInr={orgTariff}
                budgetInr={orgBudget}
                electricityFactor={elecFactor}
                baselineAnnualKwh={baselineAnnualKwh}
                recommendations={usingLegacyPreset ? legacyRecs : undefined}
                activeInterventionIds={activeInterventionIds}
                onToggleIntervention={handleToggleIntervention}
                onOpenSimulator={() => navigate('simulator')}
              />
            ) : null}

            {!passportRef && route === 'simulator' && !isBuyer ? (
              <WhatIfSimulator
                key={`${activeOrg?.id ?? 'org'}:${activeFacility?.id ?? 'fac'}`}
                orgId={activeOrg?.id}
                facilityId={activeFacility?.id}
                periodId={activePeriod?.id}
                role={auth.role ?? undefined}
                isDemo={isDemo}
                tariffInr={orgTariff}
                budgetInr={orgBudget}
                electricityFactor={elecFactor}
                baselineAnnualKwh={baselineAnnualKwh}
                auditInput={usingLegacyPreset ? auditInput : null}
                auditResult={usingLegacyPreset ? auditResult : null}
                recommendations={legacyRecs}
                activeInterventionIds={activeInterventionIds}
                onToggleIntervention={handleToggleIntervention}
                onSetActiveInterventions={setActiveInterventionIds}
              />
            ) : null}

            {!passportRef && route === 'financing' && !isBuyer ? (
              <FinancingView
                key={`${activeOrg?.id ?? 'org'}:${activeFacility?.id ?? 'fac'}`}
                authRole={auth.role}
                activeFacilityId={activeFacility?.id ?? null}
                activeOrg={activeOrg}
                upgradeOptions={upgradeOptions}
              />
            ) : null}

            {!passportRef && route === 'impact' && !isBuyer ? (
              <ImpactTrackerView
                key={`${activeOrg?.id ?? 'org'}:${activeFacility?.id ?? 'fac'}`}
                authRole={auth.role}
                activeFacilityId={activeFacility?.id ?? null}
                upgradeOptions={upgradeOptions}
                periods={periods}
              />
            ) : null}

            {!passportRef && route === 'reports' ? (
              <ComplianceReport
                key={`${activeOrg?.id ?? 'org'}:${activeFacility?.id ?? 'fac'}:${activePeriod?.id ?? 'per'}`}
                orgId={activeOrg?.id}
                facilityId={activeFacility?.id}
                periodId={activePeriod?.id}
                role={auth.role ?? undefined}
                isDemo={isDemo}
                inline
                initialReportId={selectedBuyerReportId}
                ledgerCalc={ledgerCalc}
                facilityName={activeFacility?.name}
                periodLabel={activePeriod?.label}
                auditResult={usingLegacyPreset ? auditResult : null}
                recommendations={legacyRecs}
              />
            ) : null}

            {!passportRef &&
            (route === 'buyer_reports' ||
              route === 'buyer_targets' ||
              route === 'buyer_rollup' ||
              route === 'buyer_clarifications') &&
            isBuyer ? (
              <BuyerWorkspace
                initialSection={
                  route === 'buyer_targets'
                    ? 'targets'
                    : route === 'buyer_rollup'
                      ? 'rollup'
                      : route === 'buyer_clarifications'
                        ? 'clarifications'
                        : 'reports'
                }
                role={auth.role ?? undefined}
                onOpenReport={(reportId) => {
                  setSelectedBuyerReportId(reportId)
                  navigate('reports')
                }}
              />
            ) : null}
          </Suspense>

          {!activeOrg && !isBuyer ? (
            <ErrorState
              kind="unavailable"
              title={t('errors.generic')}
              message={t('app.offlineNote')}
              onRetry={loadSession}
            />
          ) : null}
        </main>

        <footer className="border-t border-border bg-card px-4 sm:px-6 py-3 text-center text-xs text-muted-foreground print:hidden">
          {t('app.name')} · {t('app.tagline')} · {t('disclaimers.estimateOnly')}
        </footer>
      </div>

      {/* Preserved Quick Setup / Presets / Stage Editor Modal */}
      {!isBuyer ? (
        <Suspense fallback={null}>
          <AuditWizard
            isOpen={wizardOpen}
            onClose={() => setWizardOpen(false)}
            auditInput={auditInput ?? PRESET_AUDITS.textile}
            orgId={activeOrg?.id}
            facilityId={activeFacility?.id}
            periodId={activePeriod?.id}
            isDemo={isDemo}
            onSaveAudit={(updated) => {
              setAuditInput(updated)
              setUsingLegacyPreset(true)
              runLegacyAudit(updated)
              navigate('overview')
            }}
            onSelectPreset={(key) => {
              if (PRESET_AUDITS[key]) {
                setAuditInput(PRESET_AUDITS[key])
                setUsingLegacyPreset(true)
                runLegacyAudit(PRESET_AUDITS[key])
                navigate('overview')
              }
            }}
            onSavedLedger={() => setDataVersion((v) => v + 1)}
          />
        </Suspense>
      ) : null}

      {/* Role-scoped Assistant Sheet */}
      <Suspense fallback={null}>
        <ChatAssistant
          open={assistantOpen}
          onOpenChange={setAssistantOpen}
          role={auth.role ?? undefined}
          orgId={activeOrg?.id}
          facilityId={activeFacility?.id}
          periodId={activePeriod?.id}
          auditInput={usingLegacyPreset ? auditInput : null}
          auditResult={usingLegacyPreset ? auditResult : null}
          recommendations={legacyRecs}
          activeInterventionIds={activeInterventionIds}
          onSelectTab={(target) => {
            if (ALL_ROUTES.includes(target as AppRoute)) {
              navigate(target as AppRoute)
            }
          }}
          onOpenReport={() => navigate('reports')}
          onToggleIntervention={handleToggleIntervention}
        />
      </Suspense>

      {/* Explicit Reset Demo AlertDialog */}
      <AlertDialog open={resetDemoOpen} onOpenChange={setResetDemoOpen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{t('demoBanner.resetTitle')}</AlertDialogTitle>
            <AlertDialogDescription>{t('demoBanner.resetDescription')}</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={resettingDemo}>{t('common.cancel')}</AlertDialogCancel>
            <AlertDialogAction onClick={handleResetDemo} disabled={resettingDemo}>
              {resettingDemo ? (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              ) : null}
              {t('demoBanner.resetConfirm')}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}

export default App
