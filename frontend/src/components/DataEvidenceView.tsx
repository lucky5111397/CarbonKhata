import React, { useCallback, useEffect, useMemo, useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  ExternalLink,
  FileSearch,
  FileText,
  History,
  Info,
  RefreshCw,
  Settings2,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react'
import {
  ApiError,
  getEvidenceAlerts,
  getEvidenceDrilldown,
  getEvidenceSummary,
  reviewEvidenceAlert,
  updateEvidenceExpectations,
} from '@/services/api'
import type {
  AnomalyReviewStatus,
  CoverageMetric,
  EvidenceAlert,
  EvidenceDrilldownResponse,
  EvidenceSummary,
  Facility,
  ReportingPeriod,
  Role,
} from '@/types/platform'
import { useI18n } from '@/lib/i18n'
import { formatDateIN, formatNumberIN } from '@/lib/utils'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Progress } from '@/components/ui/progress'
import { Textarea } from '@/components/ui/textarea'
import { StatusBadge } from '@/components/ui/status-badge'
import { EmptyState } from '@/components/ui/empty-state'
import { ErrorState } from '@/components/ui/error-state'
import { Skeleton } from '@/components/ui/skeleton'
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
import { toast } from '@/components/ui/sonner'

export interface DataEvidenceViewProps {
  facility: Facility | null
  period: ReportingPeriod | null
  role?: Role | null
  onNavigateToRecord?: (recordId: string, route?: 'ledger' | 'documents') => void
  onRefreshContext?: () => void | Promise<void>
}

const EXPECTED_CATEGORY_OPTIONS: Array<{ key: string; labelEn: string; labelHi: string }> = [
  { key: 'electricity', labelEn: 'Electricity bills', labelHi: 'बिजली बिल' },
  { key: 'fuel_consumption', labelEn: 'Fuel consumption', labelHi: 'ईंधन खपत' },
  { key: 'fuel_purchase', labelEn: 'Fuel purchase', labelHi: 'ईंधन खरीद' },
  { key: 'material_purchase', labelEn: 'Material purchases', labelHi: 'सामग्री खरीद' },
  { key: 'process_stage', labelEn: 'Process stage entries', labelHi: 'प्रक्रिया चरण प्रविष्टियाँ' },
  { key: 'waste', labelEn: 'Waste records', labelHi: 'अपशिष्ट रिकॉर्ड' },
]

const SOURCE_TYPES = [
  'document_extraction',
  'csv_ledger',
  'csv_stage',
  'tally_xml',
  'tally_csv',
  'manual',
  'voice_local',
]

const ESTIMATION_STATUSES = ['measured', 'supplier_reported', 'estimated', 'unknown']
const REVIEW_STATUSES = ['approved', 'needs_review', 'draft', 'conflict', 'excluded']
const DUPLICATE_STATUSES = ['unique', 'exact_duplicate', 'conflict', 'near_duplicate', 'excluded']

const COMPONENT_LABELS: Record<string, { en: string; hi: string }> = {
  period_expected_completeness: {
    en: 'Expected period completeness',
    hi: 'अपेक्षित अवधि पूर्णता',
  },
  document_backed_evidence: {
    en: 'Document-backed evidence',
    hi: 'दस्तावेज़-समर्थित साक्ष्य',
  },
  record_completeness: {
    en: 'Record completeness',
    hi: 'रिकॉर्ड पूर्णता',
  },
  approved_factor_coverage: {
    en: 'Approved non-illustrative factors',
    hi: 'स्वीकृत गैर-उदाहरणार्थ कारक',
  },
  conflict_duplicate_cleanliness: {
    en: 'Conflict & duplicate cleanliness',
    hi: 'विवाद एवं डुप्लिकेट स्वच्छता',
  },
}

const COVERAGE_TO_DRILLDOWN_METRIC: Record<string, string> = {
  known_emissions_coverage: 'known_emissions_coverage',
  document_backed_coverage: 'document_backed_coverage',
  manual_coverage: 'manual_coverage',
  estimated_coverage: 'estimated_coverage',
  record_completeness: 'record_completeness',
  approved_factor_coverage: 'approved_factor_coverage',
}

function formatRatioPct(metric?: CoverageMetric | null): string {
  if (!metric || metric.pct === null || metric.pct === undefined) return '—'
  return `${formatNumberIN(metric.pct, 1)}%`
}

function formatSourceLabel(key: string, lang: 'en' | 'hi'): string {
  const map: Record<string, { en: string; hi: string }> = {
    document_extraction: { en: 'Document extraction', hi: 'दस्तावेज़ निष्कर्षण' },
    csv_ledger: { en: 'CSV ledger', hi: 'CSV लेज़र' },
    csv_stage: { en: 'CSV process stage', hi: 'CSV प्रक्रिया चरण' },
    tally_xml: { en: 'Tally XML', hi: 'टैली XML' },
    tally_csv: { en: 'Tally CSV', hi: 'टैली CSV' },
    manual: { en: 'Manual entry', hi: 'मैनुअल प्रविष्टि' },
    voice_local: { en: 'Voice (local parser)', hi: 'वॉइस (स्थानीय पार्सर)' },
  }
  return map[key]?.[lang] ?? key.replace(/_/g, ' ')
}

function formatMissingCategory(
  item: Record<string, unknown> | string,
  lang: 'en' | 'hi'
): { category: string; required: string; actual: string; deficit: string } {
  if (typeof item === 'string') {
    return { category: item.replace(/_/g, ' '), required: '—', actual: '—', deficit: '—' }
  }
  const cat = String(item.category ?? '—')
  const matched = EXPECTED_CATEGORY_OPTIONS.find((c) => c.key === cat)
  const label =
    cat === 'supporting_documents'
      ? lang === 'hi'
        ? 'सहायक दस्तावेज़'
        : 'Supporting documents'
      : matched
        ? lang === 'hi'
          ? matched.labelHi
          : matched.labelEn
        : cat.replace(/_/g, ' ')
  const required = item.required_min_records ?? item.required_min_docs
  const actual = item.actual_active_records ?? item.actual_linked_docs
  const deficit = item.deficit
  return {
    category: label,
    required: required !== undefined && required !== null ? String(required) : '—',
    actual: actual !== undefined && actual !== null ? String(actual) : '—',
    deficit: deficit !== undefined && deficit !== null ? String(deficit) : '—',
  }
}

export const DataEvidenceView: React.FC<DataEvidenceViewProps> = ({
  facility,
  period,
  role,
  onNavigateToRecord,
  onRefreshContext,
}) => {
  const { t, lang } = useI18n()
  const isBuyer = role === 'buyer_reviewer'
  const isOwner = role === 'owner'

  const [summary, setSummary] = useState<EvidenceSummary | null>(null)
  const [alertsData, setAlertsData] = useState<{
    alerts: EvidenceAlert[]
    counts_by_severity: Record<string, number>
    counts_by_status: Record<string, number>
    disclaimer: string
  } | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<ApiError | Error | null>(null)
  const [reloadNonce, setReloadNonce] = useState(0)
  const [includeResolvedAlerts, setIncludeResolvedAlerts] = useState(false)

  // Expectations editor state (owner only)
  const [expOpen, setExpOpen] = useState(false)
  const [expTargetScope, setExpTargetScope] = useState<'period' | 'facility'>(
    period ? 'period' : 'facility'
  )
  const [expCategories, setExpCategories] = useState<string[]>([])
  const [expMinDocs, setExpMinDocs] = useState<string>('')
  const [expSaving, setExpSaving] = useState(false)

  // Drilldown dialog state
  const [drillOpen, setDrillOpen] = useState(false)
  const [drillTitle, setDrillTitle] = useState('')
  const [drillLoading, setDrillLoading] = useState(false)
  const [drillError, setDrillError] = useState<string | null>(null)
  const [drillData, setDrillData] = useState<EvidenceDrilldownResponse | null>(null)

  // Alert review dialog state
  const [reviewTarget, setReviewTarget] = useState<EvidenceAlert | null>(null)
  const [reviewStatus, setReviewStatus] = useState<AnomalyReviewStatus>('acknowledged')
  const [reviewReason, setReviewReason] = useState('')
  const [reviewValidationError, setReviewValidationError] = useState<string | null>(null)
  const [reviewSaving, setReviewSaving] = useState(false)

  const facilityId = facility?.id ?? ''
  const periodId = period?.id ?? undefined

  useEffect(() => {
    if (isBuyer || !facilityId) {
      setSummary(null)
      setAlertsData(null)
      setError(null)
      setLoading(false)
      return
    }
    const controller = new AbortController()
    setLoading(true)
    setError(null)
    Promise.all([
      getEvidenceSummary({ facility_id: facilityId, period_id: periodId }, { signal: controller.signal }),
      getEvidenceAlerts(
        {
          facility_id: facilityId,
          period_id: periodId,
          include_resolved: includeResolvedAlerts,
        },
        { signal: controller.signal }
      ),
    ])
      .then(([sumRes, alertRes]) => {
        setSummary(sumRes)
        setAlertsData({
          alerts: alertRes.alerts,
          counts_by_severity: alertRes.counts_by_severity,
          counts_by_status: alertRes.counts_by_status,
          disclaimer: alertRes.disclaimer,
        })
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setError(err instanceof Error ? err : new Error('Failed to load evidence review data'))
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [facilityId, periodId, includeResolvedAlerts, isBuyer, reloadNonce])

  const openDrilldown = useCallback(
    async (opts: { title: string; metric?: string; recordId?: string }) => {
      if (!facilityId) return
      setDrillTitle(opts.title)
      setDrillOpen(true)
      setDrillLoading(true)
      setDrillError(null)
      setDrillData(null)
      try {
        const res = await getEvidenceDrilldown({
          facility_id: facilityId,
          period_id: periodId,
          metric: opts.metric ?? null,
          record_id: opts.recordId ?? null,
          include_excluded: true,
        })
        setDrillData(res)
      } catch (err) {
        setDrillError(err instanceof Error ? err.message : t('errors.generic'))
      } finally {
        setDrillLoading(false)
      }
    },
    [facilityId, periodId, t]
  )

  const handleOpenExpectationsEditor = () => {
    const cfg = summary?.expected_evidence
    const existingCats = Array.isArray(cfg?.categories) ? cfg.categories.map(String) : []
    setExpCategories(existingCats)
    setExpMinDocs(cfg?.min_docs !== null && cfg?.min_docs !== undefined ? String(cfg.min_docs) : '')
    setExpTargetScope(period ? 'period' : 'facility')
    setExpOpen(true)
  }

  const toggleExpectedCategory = (catKey: string) => {
    setExpCategories((prev) =>
      prev.includes(catKey) ? prev.filter((k) => k !== catKey) : [...prev, catKey]
    )
  }

  const handleSaveExpectations = async (clear = false) => {
    if (!facilityId) return
    const targetPeriodId = expTargetScope === 'period' && period ? period.id : null
    const expectedVersion =
      targetPeriodId && period ? period.version : facility ? facility.version : null
    let minDocsNum: number | null = null
    if (!clear && expMinDocs.trim() !== '') {
      const parsed = Number(expMinDocs)
      if (!Number.isInteger(parsed) || parsed < 0) {
        toast.error(
          lang === 'hi'
            ? 'न्यूनतम दस्तावेज़ संख्या 0 या धनात्मक पूर्णांक होनी चाहिए।'
            : 'Minimum documents must be a non-negative whole number.'
        )
        return
      }
      minDocsNum = parsed
    }

    setExpSaving(true)
    try {
      await updateEvidenceExpectations({
        facility_id: facilityId,
        period_id: targetPeriodId,
        expected_evidence: clear
          ? null
          : {
              categories: expCategories,
              ...(minDocsNum !== null ? { min_docs: minDocsNum } : {}),
            },
        expected_version: expectedVersion,
      })
      toast.success(
        clear
          ? lang === 'hi'
            ? 'अपेक्षित साक्ष्य विन्यास साफ़ किया गया।'
            : 'Expected evidence configuration cleared.'
          : lang === 'hi'
            ? 'अपेक्षित साक्ष्य विन्यास सहेजा गया।'
            : 'Expected evidence configuration saved.'
      )
      setExpOpen(false)
      setReloadNonce((n) => n + 1)
      if (onRefreshContext) await onRefreshContext()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('errors.generic'))
    } finally {
      setExpSaving(false)
    }
  }

  const handleOpenReviewDialog = (alert: EvidenceAlert) => {
    setReviewTarget(alert)
    const curr = String(alert.review_status || 'open') as AnomalyReviewStatus
    setReviewStatus(curr === 'open' ? 'acknowledged' : curr)
    setReviewReason(alert.reason || '')
    setReviewValidationError(null)
  }

  const handleSubmitAlertReview = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!reviewTarget || !facilityId) return
    const trimmed = reviewReason.trim()
    if ((reviewStatus === 'resolved' || reviewStatus === 'dismissed') && !trimmed) {
      setReviewValidationError(t('evidence.reasonRequired'))
      return
    }
    setReviewValidationError(null)
    setReviewSaving(true)
    try {
      await reviewEvidenceAlert(reviewTarget.alert_key, {
        facility_id: facilityId,
        period_id: reviewTarget.period_id ?? periodId ?? null,
        status: reviewStatus,
        reason: trimmed || null,
      })
      toast.success(
        lang === 'hi' ? 'समीक्षा निर्णय दर्ज किया गया।' : 'Alert review decision recorded.'
      )
      setReviewTarget(null)
      setReloadNonce((n) => n + 1)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('errors.generic'))
    } finally {
      setReviewSaving(false)
    }
  }

  const drilldownKeys = useMemo(() => new Set(Object.keys(summary?.drilldown_ids || {})), [summary])

  const resolveMetricKey = useCallback(
    (coverageKey: string): string | null => {
      const preferred = COVERAGE_TO_DRILLDOWN_METRIC[coverageKey]
      if (preferred && drilldownKeys.has(preferred)) return preferred
      if (drilldownKeys.has(coverageKey)) return coverageKey
      return null
    },
    [drilldownKeys]
  )

  if (isBuyer) {
    return <ErrorState kind="permission" message={t('errors.forbidden')} />
  }

  if (!facility) {
    return (
      <EmptyState
        icon={<ClipboardCheck className="h-5 w-5" aria-hidden="true" />}
        title={t('evidence.title')}
        description={
          lang === 'hi'
            ? 'साक्ष्य कवरेज, डेटा गुणवत्ता और विसंगति संकेतों की समीक्षा के लिए एक संयंत्र चुनें।'
            : 'Select a facility to review evidence coverage, self-assessment checks, and anomaly prompts.'
        }
      />
    )
  }

  if (loading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-52 w-full" />
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Skeleton className="h-28 w-full" />
          <Skeleton className="h-28 w-full" />
          <Skeleton className="h-28 w-full" />
          <Skeleton className="h-28 w-full" />
        </div>
        <Skeleton className="h-64 w-full" />
      </div>
    )
  }

  if (error) {
    const apiErr = error instanceof ApiError ? error : null
    return (
      <ErrorState
        kind={
          apiErr?.isForbidden
            ? 'permission'
            : apiErr?.isUnavailable || apiErr?.isNetwork
              ? 'unavailable'
              : 'generic'
        }
        message={error.message}
        onRetry={() => setReloadNonce((n) => n + 1)}
      />
    )
  }

  if (!summary) {
    return (
      <EmptyState
        icon={<ClipboardCheck className="h-5 w-5" aria-hidden="true" />}
        title={t('evidence.title')}
        description={t('common.noData')}
      />
    )
  }

  const sa = summary.self_assessment
  const isInsufficient = sa.status === 'insufficient_information' || sa.score === null
  const counts = summary.counts || {}
  const coverage = summary.coverage
  const breakdowns = summary.breakdowns
  const freshness = summary.freshness
  const alerts = alertsData?.alerts ?? []

  const coverageCards: Array<{
    key: keyof EvidenceSummary['coverage']
    title: string
    highlight?: boolean
    subtext?: string
  }> = [
    {
      key: 'known_emissions_coverage',
      title: t('evidence.knownEmissionsCoverage'),
      highlight: true,
      subtext: t('evidence.knownEmissionsSeparateNote'),
    },
    {
      key: 'period_expected_completeness',
      title: t('evidence.periodExpectedCompleteness'),
      subtext: summary.expected_inventory_configured
        ? undefined
        : lang === 'hi'
          ? 'अपेक्षित साक्ष्य अभी सेट नहीं हैं'
          : 'Expected evidence not configured yet',
    },
    {
      key: 'document_backed_coverage',
      title: t('evidence.documentBackedCoverage'),
    },
    {
      key: 'manual_coverage',
      title: t('evidence.manualCoverage'),
      subtext:
        lang === 'hi'
          ? `मैन्युअल: ${coverage.manual_coverage?.manual_only_count ?? 0} · वॉइस: ${coverage.manual_coverage?.voice_local_count ?? 0}`
          : `Manual: ${coverage.manual_coverage?.manual_only_count ?? 0} · Voice: ${coverage.manual_coverage?.voice_local_count ?? 0}`,
    },
    {
      key: 'estimated_coverage',
      title: t('evidence.estimatedCoverage'),
    },
    {
      key: 'record_completeness',
      title: t('evidence.recordCompleteness'),
    },
    {
      key: 'approved_factor_coverage',
      title: t('evidence.approvedFactorCoverage'),
      subtext:
        lang === 'hi'
          ? `${counts.verified_primary_factor_count ?? 0} प्राथमिक · ${counts.supplier_epd_factor_count ?? 0} EPD · ${counts.org_custom_factor_count ?? 0} कस्टम · ${counts.unverified_factor_count ?? 0} असत्यापित · ${counts.illustrative_factor_count ?? 0} उदाहरणात्मक`
          : `${counts.verified_primary_factor_count ?? 0} primary · ${counts.supplier_epd_factor_count ?? 0} EPD · ${counts.org_custom_factor_count ?? 0} custom · ${counts.unverified_factor_count ?? 0} unverified · ${counts.illustrative_factor_count ?? 0} illustrative`,
    },
  ]

  return (
    <div className="space-y-5 min-w-0">
      {/* Header Card */}
      <Card>
        <CardHeader className="pb-3">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div className="space-y-1 min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <CardTitle className="flex items-center gap-2 text-lg">
                  <ClipboardCheck className="h-5 w-5 text-primary shrink-0" aria-hidden="true" />
                  <span>{t('evidence.title')}</span>
                </CardTitle>
                <Badge variant="outline">{facility.name}</Badge>
                {period ? <Badge variant="secondary">{period.label}</Badge> : null}
                {summary.is_demo_sandbox ? <StatusBadge status="illustrative" /> : null}
              </div>
              <CardDescription>{t('evidence.subtitle')}</CardDescription>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {isOwner ? (
                <Button size="sm" variant="outline" onClick={handleOpenExpectationsEditor}>
                  <Settings2 className="h-3.5 w-3.5" aria-hidden="true" />
                  {t('evidence.configureExpectedTitle')}
                </Button>
              ) : null}
              <Button
                size="sm"
                variant="outline"
                onClick={() => setReloadNonce((n) => n + 1)}
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                {t('common.refresh')}
              </Button>
            </div>
          </div>
        </CardHeader>
        <CardContent className="pt-0">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-lg border border-border bg-muted/30 p-3">
              <span className="text-[11px] text-muted-foreground block">
                {lang === 'hi' ? 'सक्रिय रिकॉर्ड' : 'Active records'}
              </span>
              <span className="text-lg font-bold tabular-nums">
                {formatNumberIN(counts.active_records ?? 0, 0)}
              </span>
              <span className="text-[11px] text-muted-foreground block">
                {counts.excluded_records ?? 0} {lang === 'hi' ? 'बाहर किए गए' : 'excluded'}
              </span>
            </div>
            <button
              type="button"
              onClick={() =>
                drilldownKeys.has('open_conflicts')
                  ? openDrilldown({
                      title: t('evidence.openConflictsLabel'),
                      metric: 'open_conflicts',
                    })
                  : undefined
              }
              disabled={!drilldownKeys.has('open_conflicts')}
              className="rounded-lg border border-border bg-muted/30 p-3 text-left transition-colors hover:bg-muted/60 disabled:cursor-default disabled:hover:bg-muted/30"
            >
              <span className="text-[11px] text-muted-foreground block">
                {t('evidence.openConflictsLabel')}
              </span>
              <span
                className={`text-lg font-bold tabular-nums ${
                  summary.open_conflicts > 0 ? 'text-destructive' : ''
                }`}
              >
                {formatNumberIN(summary.open_conflicts, 0)}
              </span>
            </button>
            <button
              type="button"
              onClick={() =>
                drilldownKeys.has('missing_quantity')
                  ? openDrilldown({
                      title: t('evidence.pendingQtyLabel'),
                      metric: 'missing_quantity',
                    })
                  : undefined
              }
              disabled={!drilldownKeys.has('missing_quantity')}
              className="rounded-lg border border-border bg-muted/30 p-3 text-left transition-colors hover:bg-muted/60 disabled:cursor-default disabled:hover:bg-muted/30"
            >
              <span className="text-[11px] text-muted-foreground block">
                {t('evidence.pendingQtyLabel')}
              </span>
              <span
                className={`text-lg font-bold tabular-nums ${
                  summary.pending_physical_quantity > 0 ? 'text-warning' : ''
                }`}
              >
                {formatNumberIN(summary.pending_physical_quantity, 0)}
              </span>
            </button>
            <div className="rounded-lg border border-border bg-muted/30 p-3">
              <span className="text-[11px] text-muted-foreground block">
                {t('evidence.latestRecord')}
              </span>
              <span className="text-sm font-semibold tabular-nums block truncate">
                {freshness.latest_record_date
                  ? formatDateIN(freshness.latest_record_date, lang)
                  : '—'}
              </span>
              {freshness.days_since_latest_record !== null &&
              freshness.days_since_latest_record !== undefined ? (
                <span className="text-[11px] text-muted-foreground tabular-nums">
                  {freshness.days_since_latest_record} {t('evidence.daysAgo')}
                </span>
              ) : null}
            </div>
          </div>
        </CardContent>
      </Card>

      {/* 0–100 Self-Assessment Indicator Card */}
      <Card>
        <CardHeader className="pb-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <CardTitle className="text-base">{t('evidence.selfAssessmentTitle')}</CardTitle>
            <StatusBadge status={sa.status} />
          </div>
          <div className="mt-2 flex items-start gap-2 rounded-lg border border-warning/40 bg-warning-surface px-3 py-2 text-xs text-foreground">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-warning" aria-hidden="true" />
            <span>
              {lang === 'hi'
                ? t('evidence.selfAssessmentDisclaimer')
                : sa.disclaimer || t('evidence.selfAssessmentDisclaimer')}
            </span>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          {isInsufficient ? (
            <div className="rounded-xl border border-dashed border-border bg-muted/30 p-4 space-y-3">
              <div className="flex items-start gap-2.5">
                <Info className="mt-0.5 h-4 w-4 text-muted-foreground shrink-0" aria-hidden="true" />
                <div className="space-y-1">
                  <p className="text-sm font-semibold text-foreground">
                    {t('evidence.insufficientTitle')}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    {t('evidence.insufficientHint')}
                  </p>
                  {sa.insufficient_reasons.length > 0 ? (
                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {sa.insufficient_reasons.map((r) => (
                        <Badge key={r} variant="outline" className="text-[11px]">
                          {r.replace(/_/g, ' ')}
                        </Badge>
                      ))}
                    </div>
                  ) : null}
                </div>
              </div>
            </div>
          ) : (
            <div className="space-y-4">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
                <div className="space-y-1">
                  <div className="flex items-baseline gap-1.5">
                    <span className="text-4xl font-bold tabular-nums text-foreground">
                      {formatNumberIN(sa.score, 1)}
                    </span>
                    <span className="text-sm text-muted-foreground tabular-nums">
                      / {sa.scale_max}
                    </span>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    {lang === 'hi'
                      ? 'लापता अपेक्षित रिकॉर्ड की गणना से स्कोर कभी कृत्रिम रूप से नहीं बढ़ता।'
                      : 'Missing expected record slots are included in denominators so omitted records never inflate the indicator.'}
                  </p>
                </div>
                <div className="w-full sm:w-64">
                  <Progress value={Math.min(100, Math.max(0, sa.score ?? 0))} />
                </div>
              </div>

              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                {Object.entries(sa.components).map(([compKey, comp]) => {
                  const pct =
                    comp.weight > 0 && comp.score !== null ? (comp.score / comp.weight) * 100 : 0
                  const label = COMPONENT_LABELS[compKey]?.[lang] ?? compKey.replace(/_/g, ' ')
                  return (
                    <div
                      key={compKey}
                      className="rounded-lg border border-border bg-muted/20 p-3 space-y-2"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                        <span className="font-semibold text-foreground">{label}</span>
                        <span className="tabular-nums font-medium">
                          {comp.score !== null ? formatNumberIN(comp.score, 1) : '—'} /{' '}
                          {comp.weight}
                        </span>
                      </div>
                      <Progress value={Math.min(100, Math.max(0, pct))} className="h-2" />
                      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted-foreground">
                        <span className="tabular-nums">
                          {comp.numerator !== null && comp.denominator !== null
                            ? `${comp.numerator} / ${comp.denominator}`
                            : '—'}
                          {comp.missing_record_slots_penalty
                            ? lang === 'hi'
                              ? ` (${comp.missing_record_slots_penalty} अनुपलब्ध स्लॉट)`
                              : ` (${comp.missing_record_slots_penalty} missing slot${
                                  comp.missing_record_slots_penalty === 1 ? '' : 's'
                                })`
                            : ''}
                        </span>
                        <span className="font-mono text-[10px] break-all">{comp.formula}</span>
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>
          )}

          {/* Actionable next_inputs checklist */}
          {summary.next_inputs.length > 0 ? (
            <div className="rounded-lg border border-border bg-background p-3 space-y-2">
              <h3 className="text-xs font-semibold text-foreground uppercase tracking-wide">
                {t('evidence.nextInputsTitle')} ({summary.next_inputs.length})
              </h3>
              <ul className="space-y-1.5 text-xs">
                {summary.next_inputs.map((item) => (
                  <li key={item.code} className="flex items-start gap-2 text-foreground">
                    <CheckCircle2
                      className="mt-0.5 h-3.5 w-3.5 shrink-0 text-muted-foreground"
                      aria-hidden="true"
                    />
                    <span>{lang === 'hi' ? item.action_hi || item.action_en : item.action_en}</span>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </CardContent>
      </Card>

      {/* Expected Evidence Summary (owner editable via modal, operator read-only) */}
      <Card>
        <CardHeader className="pb-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="text-base">{t('evidence.configureExpectedTitle')}</CardTitle>
              <CardDescription>{t('evidence.configureExpectedDesc')}</CardDescription>
            </div>
            {isOwner ? (
              <Button size="sm" variant="outline" onClick={handleOpenExpectationsEditor}>
                <Settings2 className="h-3.5 w-3.5" aria-hidden="true" />
                {t('common.edit')}
              </Button>
            ) : (
              <Badge variant="muted">{t('evidence.expectedReadOnly')}</Badge>
            )}
          </div>
        </CardHeader>
        <CardContent className="text-xs space-y-2">
          {summary.expected_inventory_configured ? (
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="info">
                {lang === 'hi' ? 'स्रोत' : 'Source'}:{' '}
                {summary.expected_evidence_source ||
                  (lang === 'hi' ? 'कॉन्फ़िगर किया गया' : 'configured')}
              </Badge>
              {(summary.expected_evidence.categories || []).map((cat) => {
                const matched = EXPECTED_CATEGORY_OPTIONS.find((c) => c.key === cat)
                return (
                  <Badge key={cat} variant="secondary">
                    {matched ? (lang === 'hi' ? matched.labelHi : matched.labelEn) : cat}
                  </Badge>
                )
              })}
              {summary.expected_evidence.min_docs !== null &&
              summary.expected_evidence.min_docs !== undefined ? (
                <Badge variant="outline" className="tabular-nums">
                  {t('evidence.minDocuments')}: {summary.expected_evidence.min_docs}
                </Badge>
              ) : null}
            </div>
          ) : (
            <p className="text-muted-foreground">
              {lang === 'hi'
                ? 'इस अवधि या संयंत्र के लिए अपेक्षित साक्ष्य श्रेणियाँ अभी निर्धारित नहीं की गई हैं। कार्बनखाता कभी डिफ़ॉल्ट अनुमानित सूची नहीं बनाता।'
                : 'No expected evidence inventory is configured yet for this period or facility. CarbonKhata never invents default expectations.'}
            </p>
          )}
        </CardContent>
      </Card>

      {/* Separate Coverage Cards (known-emissions coverage explicitly distinct from period completeness!) */}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-foreground">
            {t('evidence.coverageSectionTitle')}
          </h2>
          <span className="text-xs text-muted-foreground">
            {lang === 'hi'
              ? 'विवरण देखने के लिए किसी भी कवरेज कार्ड पर क्लिक करें।'
              : 'Click any supported card to open record-level drilldown.'}
          </span>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {coverageCards.map(({ key, title, highlight, subtext }) => {
            const metric = coverage[key]
            const drillKey = resolveMetricKey(String(key))
            const isClickable = Boolean(drillKey)
            return (
              <Card
                key={String(key)}
                className={`${highlight ? 'border-primary/40' : ''} ${
                  isClickable ? 'transition-colors hover:border-primary/60' : ''
                }`}
              >
                <CardContent className="p-4 h-full">
                  <button
                    type="button"
                    disabled={!isClickable}
                    onClick={() =>
                      drillKey ? openDrilldown({ title, metric: drillKey }) : undefined
                    }
                    className="w-full h-full flex flex-col justify-between text-left gap-2 disabled:cursor-default focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-sm"
                  >
                    <div className="space-y-1">
                      <div className="flex items-start justify-between gap-2">
                        <span className="text-xs font-semibold text-foreground leading-snug">
                          {title}
                        </span>
                        {isClickable ? (
                          <FileSearch
                            className="h-3.5 w-3.5 shrink-0 text-muted-foreground"
                            aria-hidden="true"
                          />
                        ) : null}
                      </div>
                      {metric?.is_separate_from_period_completeness ? (
                        <Badge variant="info" className="text-[10px]">
                          {lang === 'hi' ? 'अवधि पूर्णता से अलग' : 'Separate from period completeness'}
                        </Badge>
                      ) : null}
                    </div>

                    <div className="space-y-1">
                      <div className="flex items-baseline justify-between gap-2">
                        <span className="text-2xl font-bold tabular-nums text-foreground">
                          {formatRatioPct(metric)}
                        </span>
                        <span className="text-xs tabular-nums text-muted-foreground">
                          {metric?.numerator ?? '—'} / {metric?.denominator ?? '—'}
                        </span>
                      </div>
                      <Progress
                        value={
                          metric?.pct !== null && metric?.pct !== undefined
                            ? Math.min(100, Math.max(0, metric.pct))
                            : 0
                        }
                        className="h-1.5"
                      />
                      {subtext ? (
                        <p className="text-[11px] text-muted-foreground leading-snug pt-0.5">
                          {subtext}
                        </p>
                      ) : null}
                    </div>
                  </button>
                </CardContent>
              </Card>
            )
          })}
        </div>
      </div>

      {/* Breakdowns: Source Type, Estimation, Review, Duplicate */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">{t('evidence.sourceBreakdownTitle')}</CardTitle>
          </CardHeader>
          <CardContent className="space-y-1.5 text-xs">
            {SOURCE_TYPES.map((st) => {
              const activeVal = breakdowns.source_type_active[st] ?? 0
              const allVal = breakdowns.source_type_all[st] ?? 0
              return (
                <div key={st} className="flex items-center justify-between gap-2">
                  <span className="text-muted-foreground truncate">{formatSourceLabel(st, lang)}</span>
                  <span className="tabular-nums font-medium shrink-0">
                    {activeVal}
                    {allVal !== activeVal ? (
                      <span className="text-muted-foreground"> / {allVal}</span>
                    ) : null}
                  </span>
                </div>
              )
            })}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">{t('evidence.estimationBreakdownTitle')}</CardTitle>
          </CardHeader>
          <CardContent className="space-y-1.5 text-xs">
            {ESTIMATION_STATUSES.map((es) => {
              const activeVal = breakdowns.estimation_status_active[es] ?? 0
              const allVal = breakdowns.estimation_status_all[es] ?? 0
              return (
                <div key={es} className="flex items-center justify-between gap-2">
                  <StatusBadge status={es} />
                  <span className="tabular-nums font-medium">
                    {activeVal}
                    {allVal !== activeVal ? (
                      <span className="text-muted-foreground"> / {allVal}</span>
                    ) : null}
                  </span>
                </div>
              )
            })}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">{t('evidence.reviewBreakdownTitle')}</CardTitle>
          </CardHeader>
          <CardContent className="space-y-1.5 text-xs">
            {REVIEW_STATUSES.map((rs) => (
              <div key={rs} className="flex items-center justify-between gap-2">
                <StatusBadge status={rs} />
                <span className="tabular-nums font-medium">
                  {breakdowns.review_status[rs] ?? 0}
                </span>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">{t('evidence.duplicateBreakdownTitle')}</CardTitle>
          </CardHeader>
          <CardContent className="space-y-1.5 text-xs">
            {DUPLICATE_STATUSES.map((ds) => (
              <div key={ds} className="flex items-center justify-between gap-2">
                <StatusBadge status={ds} />
                <span className="tabular-nums font-medium">
                  {breakdowns.duplicate_status[ds] ?? 0}
                </span>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>

      {/* Freshness & Missing Expected Records */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center gap-2 text-sm">
              <Clock className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
              {t('evidence.freshnessTitle')}
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-2.5 text-xs">
            <div className="flex items-center justify-between gap-2 border-b border-border pb-2">
              <span className="text-muted-foreground">{t('evidence.latestRecord')}</span>
              <span className="font-medium tabular-nums">
                {freshness.latest_record_date
                  ? formatDateIN(freshness.latest_record_date, lang)
                  : '—'}
                {freshness.days_since_latest_record !== null
                  ? ` (${freshness.days_since_latest_record} ${t('evidence.daysAgo')})`
                  : ''}
              </span>
            </div>
            <div className="flex items-center justify-between gap-2 border-b border-border pb-2">
              <span className="text-muted-foreground">{t('evidence.latestSnapshot')}</span>
              <span className="font-medium tabular-nums">
                {freshness.latest_snapshot_at
                  ? formatDateIN(freshness.latest_snapshot_at, lang, true)
                  : '—'}
              </span>
            </div>
            <div className="flex items-center justify-between gap-2">
              <span className="text-muted-foreground">
                {lang === 'hi' ? 'जुड़े दस्तावेज़' : 'Unique linked documents'}
              </span>
              <span className="font-medium tabular-nums">
                {counts.unique_linked_documents ?? 0}
              </span>
            </div>
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">{t('evidence.missingExpectedTitle')}</CardTitle>
          </CardHeader>
          <CardContent>
            {breakdowns.missing_expected_records.length === 0 ? (
              <p className="text-xs text-muted-foreground">
                {summary.expected_inventory_configured
                  ? lang === 'hi'
                    ? 'सभी अपेक्षित श्रेणियाँ और दस्तावेज़ आवश्यकताएँ पूरी हैं।'
                    : 'All configured expected categories and document minimums are met.'
                  : lang === 'hi'
                    ? 'अपेक्षित साक्ष्य श्रेणियाँ कॉन्फ़िगर नहीं हैं।'
                    : 'Expected evidence inventory has not been configured yet.'}
              </p>
            ) : (
              <div className="overflow-x-auto">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>{lang === 'hi' ? 'श्रेणी' : 'Category'}</TableHead>
                      <TableHead className="text-right">
                        {lang === 'hi' ? 'आवश्यक न्यूनतम' : 'Required min'}
                      </TableHead>
                      <TableHead className="text-right">
                        {lang === 'hi' ? 'वास्तविक' : 'Actual'}
                      </TableHead>
                      <TableHead className="text-right">
                        {lang === 'hi' ? 'कमी' : 'Deficit'}
                      </TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {breakdowns.missing_expected_records.map((item, idx) => {
                      const row = formatMissingCategory(item, lang)
                      return (
                        <TableRow key={`${row.category}-${idx}`}>
                          <TableCell className="font-medium">{row.category}</TableCell>
                          <TableCell className="text-right tabular-nums">{row.required}</TableCell>
                          <TableCell className="text-right tabular-nums">{row.actual}</TableCell>
                          <TableCell className="text-right tabular-nums font-semibold text-warning">
                            {row.deficit}
                          </TableCell>
                        </TableRow>
                      )
                    })}
                  </TableBody>
                </Table>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Anomaly Review Table */}
      <Card>
        <CardHeader className="pb-3">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <CardTitle className="flex items-center gap-2 text-base">
                  <AlertTriangle className="h-4 w-4 text-warning" aria-hidden="true" />
                  {t('evidence.alertsTitle')}
                </CardTitle>
                <Badge variant="outline" className="tabular-nums">
                  {alerts.length}
                </Badge>
                {(alertsData?.counts_by_severity?.critical ?? 0) > 0 ? (
                  <Badge variant="destructive" className="tabular-nums">
                    {alertsData?.counts_by_severity.critical} {t('statuses.critical')}
                  </Badge>
                ) : null}
                {(alertsData?.counts_by_severity?.warning ?? 0) > 0 ? (
                  <Badge variant="warning" className="tabular-nums">
                    {alertsData?.counts_by_severity.warning} {t('statuses.warning')}
                  </Badge>
                ) : null}
              </div>
              <CardDescription>
                {lang === 'hi'
                  ? t('evidence.alertsDisclaimer')
                  : alertsData?.disclaimer || t('evidence.alertsDisclaimer')}
              </CardDescription>
            </div>
            <div
              className="inline-flex rounded-lg border border-border bg-muted p-0.5 self-start"
              role="group"
              aria-label={t('common.filter')}
            >
              <button
                type="button"
                onClick={() => setIncludeResolvedAlerts(false)}
                className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                  !includeResolvedAlerts
                    ? 'bg-card text-foreground shadow-sm'
                    : 'text-muted-foreground hover:text-foreground'
                }`}
              >
                {t('evidence.filterOpenOnly')}
              </button>
              <button
                type="button"
                onClick={() => setIncludeResolvedAlerts(true)}
                className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                  includeResolvedAlerts
                    ? 'bg-card text-foreground shadow-sm'
                    : 'text-muted-foreground hover:text-foreground'
                }`}
              >
                {t('evidence.filterAllAlerts')}
              </button>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          {alerts.length === 0 ? (
            <div className="rounded-lg border border-dashed border-border p-5 text-center text-xs text-muted-foreground">
              {includeResolvedAlerts
                ? lang === 'hi'
                  ? 'इस अवधि के लिए कोई विसंगति संकेत नहीं मिला।'
                  : 'No anomaly prompts detected for this scope.'
                : lang === 'hi'
                  ? 'कोई खुला या स्वीकृत विसंगति संकेत नहीं है।'
                  : 'No open or acknowledged anomaly prompts for this scope.'}
            </div>
          ) : (
            <div className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>{lang === 'hi' ? 'गंभीरता' : 'Severity'}</TableHead>
                    <TableHead className="min-w-[240px]">
                      {lang === 'hi' ? 'संकेत और विवरण' : 'Prompt & Explanation'}
                    </TableHead>
                    <TableHead className="min-w-[150px]">
                      {t('evidence.observedLabel')} / {t('evidence.expectedLabel')}
                    </TableHead>
                    <TableHead className="min-w-[180px]">
                      {t('evidence.methodLabel')}
                    </TableHead>
                    <TableHead>{t('common.status')}</TableHead>
                    <TableHead className="text-right">{t('common.actions')}</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {alerts.map((alert) => {
                    const title = lang === 'hi' ? alert.title_hi || alert.title_en : alert.title_en
                    const explanation =
                      lang === 'hi'
                        ? alert.explanation_hi || alert.explanation_en
                        : alert.explanation_en
                    const caveat =
                      lang === 'hi'
                        ? alert.seasonal_caveat_hi || alert.seasonal_caveat_en
                        : alert.seasonal_caveat_en
                    return (
                      <TableRow key={alert.alert_key}>
                        <TableCell>
                          <StatusBadge status={alert.severity} />
                        </TableCell>
                        <TableCell className="align-top space-y-1">
                          <p className="font-medium text-foreground text-xs">{title}</p>
                          <p className="text-xs text-muted-foreground leading-relaxed">
                            {explanation}
                          </p>
                          {caveat ? (
                            <p className="text-[11px] text-warning leading-snug">
                              {t('evidence.seasonalCaveat')}: {caveat}
                            </p>
                          ) : null}
                          {alert.reason ? (
                            <p className="text-[11px] text-foreground/80 border-l-2 border-primary/40 pl-2">
                              {t('evidence.reasonLabel')}: {alert.reason}
                            </p>
                          ) : null}
                        </TableCell>
                        <TableCell className="align-top text-xs space-y-1 tabular-nums">
                          <div>
                            <span className="text-muted-foreground">{t('evidence.observedLabel')}: </span>
                            <span className="font-medium">{alert.observed_value ?? '—'}</span>
                          </div>
                          <div>
                            <span className="text-muted-foreground">{t('evidence.expectedLabel')}: </span>
                            <span>{alert.expected_value ?? '—'}</span>
                          </div>
                        </TableCell>
                        <TableCell className="align-top text-[11px] text-muted-foreground space-y-0.5">
                          <div className="font-mono text-foreground">{alert.method}</div>
                          <div className="tabular-nums">
                            {t('evidence.historyCountLabel')}: {alert.history_count}
                          </div>
                          {alert.threshold ? (
                            <div>
                              {t('evidence.thresholdLabel')}: {alert.threshold}
                            </div>
                          ) : null}
                        </TableCell>
                        <TableCell className="align-top">
                          <StatusBadge status={alert.review_status} />
                        </TableCell>
                        <TableCell className="align-top text-right">
                          <div className="inline-flex flex-col sm:flex-row gap-1 justify-end">
                            {alert.evidence_ids.length > 0 ? (
                              <Button
                                size="sm"
                                variant="ghost"
                                onClick={() =>
                                  openDrilldown({
                                    title,
                                    recordId: alert.evidence_ids[0],
                                  })
                                }
                              >
                                <FileSearch className="h-3.5 w-3.5" aria-hidden="true" />
                                {lang === 'hi' ? 'साक्ष्य' : 'Evidence'}
                              </Button>
                            ) : null}
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => handleOpenReviewDialog(alert)}
                            >
                              {t('evidence.reviewAlert')}
                            </Button>
                          </div>
                        </TableCell>
                      </TableRow>
                    )
                  })}
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Owner Expectations Dialog */}
      <Dialog open={expOpen} onOpenChange={setExpOpen}>
        <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>{t('evidence.configureExpectedTitle')}</DialogTitle>
            <DialogDescription>{t('evidence.configureExpectedDesc')}</DialogDescription>
          </DialogHeader>
          <div className="space-y-4 text-sm">
            {period ? (
              <div className="space-y-1">
                <Label htmlFor="exp-scope" className="text-xs">
                  {lang === 'hi' ? 'लागू करने का दायरा' : 'Apply to'}
                </Label>
                <Select
                  value={expTargetScope}
                  onValueChange={(v) => setExpTargetScope(v as 'period' | 'facility')}
                >
                  <SelectTrigger id="exp-scope">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="period">
                      {period.label} ({t('common.period')})
                    </SelectItem>
                    <SelectItem value="facility">
                      {facility.name} ({lang === 'hi' ? 'संयंत्र डिफ़ॉल्ट' : 'facility default'})
                    </SelectItem>
                  </SelectContent>
                </Select>
              </div>
            ) : null}

            <div className="space-y-2">
              <Label className="text-xs font-semibold">{t('evidence.expectedCategories')}</Label>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {EXPECTED_CATEGORY_OPTIONS.map((cat) => {
                  const checked = expCategories.includes(cat.key)
                  return (
                    <label
                      key={cat.key}
                      className="flex items-center gap-2 rounded-lg border border-border px-3 py-2 text-xs cursor-pointer hover:bg-muted/40"
                    >
                      <Checkbox
                        checked={checked}
                        onCheckedChange={() => toggleExpectedCategory(cat.key)}
                      />
                      <span>{lang === 'hi' ? cat.labelHi : cat.labelEn}</span>
                    </label>
                  )
                })}
              </div>
            </div>

            <div className="space-y-1">
              <Label htmlFor="exp-min-docs" className="text-xs">
                {t('evidence.minDocuments')} ({t('common.optional')})
              </Label>
              <Input
                id="exp-min-docs"
                type="number"
                min={0}
                step={1}
                value={expMinDocs}
                onChange={(e) => setExpMinDocs(e.target.value)}
                placeholder={lang === 'hi' ? 'जैसे 2' : 'e.g. 2'}
                className="tabular-nums"
              />
            </div>
          </div>
          <DialogFooter className="gap-2 sm:justify-between">
            <Button
              type="button"
              variant="ghost"
              disabled={expSaving}
              onClick={() => handleSaveExpectations(true)}
            >
              {t('common.clear')}
            </Button>
            <div className="flex gap-2">
              <Button type="button" variant="outline" onClick={() => setExpOpen(false)}>
                {t('common.cancel')}
              </Button>
              <Button
                type="button"
                disabled={expSaving}
                onClick={() => handleSaveExpectations(false)}
              >
                {expSaving ? t('common.saving') : t('evidence.saveExpectations')}
              </Button>
            </div>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Alert Review Dialog */}
      <Dialog open={Boolean(reviewTarget)} onOpenChange={(o) => !o && setReviewTarget(null)}>
        <DialogContent className="max-w-lg">
          <DialogHeader>
            <DialogTitle>{t('evidence.reviewAlert')}</DialogTitle>
            <DialogDescription>
              {reviewTarget
                ? lang === 'hi'
                  ? reviewTarget.title_hi || reviewTarget.title_en
                  : reviewTarget.title_en
                : ''}
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleSubmitAlertReview} className="space-y-4 text-sm">
            <div className="space-y-1">
              <Label htmlFor="alert-review-status" className="text-xs">
                {t('common.status')}
              </Label>
              <Select
                value={reviewStatus}
                onValueChange={(v) => {
                  setReviewStatus(v as AnomalyReviewStatus)
                  setReviewValidationError(null)
                }}
              >
                <SelectTrigger id="alert-review-status">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="open">{t('statuses.open')}</SelectItem>
                  <SelectItem value="acknowledged">{t('evidence.acknowledge')}</SelectItem>
                  <SelectItem value="resolved">{t('evidence.resolve')}</SelectItem>
                  <SelectItem value="dismissed">{t('evidence.dismiss')}</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1">
              <Label htmlFor="alert-review-reason" className="text-xs">
                {t('evidence.reasonLabel')}{' '}
                {reviewStatus === 'resolved' || reviewStatus === 'dismissed' ? '*' : `(${t('common.optional')})`}
              </Label>
              <Textarea
                id="alert-review-reason"
                rows={3}
                value={reviewReason}
                onChange={(e) => {
                  setReviewReason(e.target.value)
                  if (reviewValidationError) setReviewValidationError(null)
                }}
                placeholder={
                  lang === 'hi'
                    ? 'ऑडिट ट्रेल के लिए कारण दर्ज करें…'
                    : 'Enter an audited reason explaining this review decision…'
                }
              />
              {reviewValidationError ? (
                <p className="text-xs text-destructive" role="alert">
                  {reviewValidationError}
                </p>
              ) : null}
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setReviewTarget(null)}>
                {t('common.cancel')}
              </Button>
              <Button type="submit" disabled={reviewSaving}>
                {reviewSaving ? t('common.saving') : t('common.save')}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Evidence Drilldown Dialog */}
      <Dialog open={drillOpen} onOpenChange={setDrillOpen}>
        <DialogContent className="max-w-3xl max-h-[88vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <FileSearch className="h-4 w-4 text-primary" aria-hidden="true" />
              <span>{t('evidence.drilldownTitle')}</span>
            </DialogTitle>
            <DialogDescription>{drillTitle}</DialogDescription>
          </DialogHeader>

          {drillLoading ? (
            <div className="space-y-3 py-4">
              <Skeleton className="h-24 w-full" />
              <Skeleton className="h-24 w-full" />
            </div>
          ) : drillError ? (
            <ErrorState kind="generic" message={drillError} />
          ) : !drillData || drillData.items.length === 0 ? (
            <p className="py-6 text-center text-xs text-muted-foreground">
              {t('evidence.drilldownEmpty')}
            </p>
          ) : (
            <div className="space-y-4">
              {drillData.items.map((item) => {
                const factorObj = item.calculation?.factor ?? null
                return (
                  <Card key={item.record_id}>
                    <CardHeader className="pb-2">
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="space-y-1">
                          <CardTitle className="text-sm">{item.activity_name}</CardTitle>
                          <div className="flex flex-wrap items-center gap-1.5">
                            <Badge variant="outline" className="text-[10px]">
                              {item.record_kind.replace(/_/g, ' ')}
                            </Badge>
                            <Badge variant="secondary" className="text-[10px]">
                              {formatSourceLabel(item.source_type, lang)}
                            </Badge>
                            <StatusBadge status={item.estimation_status} />
                            <StatusBadge status={item.review_status} />
                            <StatusBadge status={item.duplicate_status} />
                          </div>
                        </div>
                        {onNavigateToRecord ? (
                          <div className="flex flex-wrap gap-1">
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => {
                                setDrillOpen(false)
                                onNavigateToRecord(item.record_id, 'ledger')
                              }}
                            >
                              <ExternalLink className="h-3 w-3" aria-hidden="true" />
                              {t('evidence.openInLedger')}
                            </Button>
                            {item.document_id ? (
                              <Button
                                size="sm"
                                variant="ghost"
                                onClick={() => {
                                  setDrillOpen(false)
                                  onNavigateToRecord(item.document_id!, 'documents')
                                }}
                              >
                                <FileText className="h-3 w-3" aria-hidden="true" />
                                {t('evidence.openInDocuments')}
                              </Button>
                            ) : null}
                          </div>
                        ) : null}
                      </div>
                    </CardHeader>
                    <CardContent className="space-y-3 text-xs">
                      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 rounded-lg border border-border bg-muted/20 p-3">
                        <div>
                          <span className="text-muted-foreground block">
                            {lang === 'hi' ? 'मूल मात्रा' : 'Original quantity'}
                          </span>
                          <span className="font-medium tabular-nums">
                            {item.original_quantity ?? '—'} {item.original_unit ?? ''}
                          </span>
                        </div>
                        <div>
                          <span className="text-muted-foreground block">
                            {lang === 'hi' ? 'मानकीकृत मात्रा' : 'Normalised quantity'}
                          </span>
                          <span className="font-medium tabular-nums">
                            {item.normalised_quantity ?? '—'} {item.normalised_unit ?? ''}
                          </span>
                        </div>
                        {item.unit_conversion_note ? (
                          <div className="sm:col-span-2 text-[11px] text-muted-foreground">
                            {lang === 'hi' ? 'रूपांतरण टिप्पणी' : 'Conversion note'}:{' '}
                            {item.unit_conversion_note}
                          </div>
                        ) : null}
                        <div>
                          <span className="text-muted-foreground block">
                            {lang === 'hi' ? 'दस्तावेज़' : 'Document'}
                          </span>
                          <span className="font-medium break-all">
                            {item.document_filename || item.document_number || item.internal_ref || '—'}
                          </span>
                          {item.document_storage_status ? (
                            <span className="text-[11px] text-muted-foreground ml-1">
                              ({item.document_storage_status})
                            </span>
                          ) : null}
                        </div>
                        <div>
                          <span className="text-muted-foreground block">
                            {lang === 'hi' ? 'जारीकर्ता / प्रविष्टि विधि' : 'Issuer / entry method'}
                          </span>
                          <span className="font-medium">
                            {item.issuer || '—'} · {item.entry_method || '—'}
                          </span>
                        </div>
                      </div>

                      {item.source_excerpt ? (
                        <div className="rounded-lg border border-border bg-background p-2.5 text-[11px] text-muted-foreground">
                          <span className="font-semibold text-foreground">
                            {lang === 'hi' ? 'स्रोत अंश' : 'Source excerpt'}
                            {item.source_page
                              ? ` (${lang === 'hi' ? 'पृ.' : 'p.'} ${item.source_page})`
                              : ''}
                            :{' '}
                          </span>
                          {item.source_excerpt}
                        </div>
                      ) : null}

                      {/* Formula & Factor Provenance */}
                      {item.calculation ? (
                        <div className="rounded-lg border border-border bg-muted/20 p-3 space-y-2">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-semibold text-foreground flex items-center gap-1.5">
                              <ShieldCheck className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                              {t('evidence.factorProvenance')}
                            </span>
                            {item.calculation.emissions_tco2e !== null &&
                            item.calculation.emissions_tco2e !== undefined ? (
                              <span className="font-bold tabular-nums">
                                {formatNumberIN(item.calculation.emissions_tco2e, 4)} tCO₂e
                              </span>
                            ) : null}
                          </div>
                          {item.calculation.formula ? (
                            <p className="font-mono text-[11px] text-foreground break-all">
                              {item.calculation.formula}
                            </p>
                          ) : null}
                          {factorObj ? (
                            <div className="flex flex-wrap items-center gap-2 text-[11px]">
                              <Badge variant="outline" className="font-mono">
                                {String(factorObj.code ?? '—')} ({String(factorObj.version_tag ?? '—')})
                              </Badge>
                              {factorObj.value !== undefined && factorObj.value !== null ? (
                                <span className="tabular-nums">
                                  {String(factorObj.value)} {String(factorObj.unit ?? '')}
                                </span>
                              ) : null}
                              {factorObj.verification_state ? (
                                <StatusBadge status={String(factorObj.verification_state)} />
                              ) : null}
                              {factorObj.is_illustrative ? (
                                <StatusBadge status="illustrative" />
                              ) : null}
                              {factorObj.page_or_table ? (
                                <span className="text-muted-foreground">
                                  {lang === 'hi' ? 'संदर्भ' : 'Ref'}: {String(factorObj.page_or_table)}
                                </span>
                              ) : null}
                            </div>
                          ) : null}
                        </div>
                      ) : null}

                      {/* Approval & Revision History */}
                      <div className="space-y-1.5">
                        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted-foreground">
                          <span className="font-semibold text-foreground flex items-center gap-1.5">
                            <History className="h-3.5 w-3.5" aria-hidden="true" />
                            {t('evidence.revisionHistory')} ({lang === 'hi' ? 'सं.' : 'rev'} {item.revision})
                          </span>
                          {item.approval?.approved_at ? (
                            <span>
                              {t('statuses.approved')}: {formatDateIN(item.approval.approved_at, lang, true)}
                            </span>
                          ) : null}
                        </div>
                        {item.revision_history.length > 0 ? (
                          <ul className="space-y-1 rounded-lg border border-border bg-background p-2.5">
                            {item.revision_history.map((rev) => (
                              <li
                                key={rev.id}
                                className="flex flex-wrap items-center justify-between gap-2 text-[11px]"
                              >
                                <span>
                                  <strong className="tabular-nums">
                                    {lang === 'hi' ? 'सं.' : 'Rev'} {rev.revision}
                                  </strong>:{' '}
                                  {rev.change_reason || (lang === 'hi' ? 'अपडेट किया गया' : 'Updated')}
                                </span>
                                <span className="text-muted-foreground tabular-nums">
                                  {rev.changed_at ? formatDateIN(rev.changed_at, lang, true) : '—'}
                                </span>
                              </li>
                            ))}
                          </ul>
                        ) : (
                          <p className="text-[11px] text-muted-foreground">
                            {lang === 'hi' ? 'कोई संशोधन इतिहास नहीं।' : 'No revisions recorded yet.'}
                          </p>
                        )}
                      </div>
                    </CardContent>
                  </Card>
                )
              })}
            </div>
          )}

          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setDrillOpen(false)}>
              {t('common.close')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
