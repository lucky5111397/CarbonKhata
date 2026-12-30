import React, { useEffect, useMemo, useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import {
  AlertTriangle,
  ArrowRight,
  Calendar,
  CheckCircle2,
  GitCompare,
  Info,
  LineChart as LineChartIcon,
  Lock,
} from 'lucide-react'
import { ApiError, comparePeriods, getForecasts, listPeriods } from '@/services/api'
import type {
  ForecastResult,
  MonthlyTrendPoint,
  PeriodComparisonResult,
  ReportingPeriod,
  Role,
} from '@/types/platform'
import { useI18n } from '@/lib/i18n'
import { formatNumberIN, formatTCO2e } from '@/lib/utils'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import { EmptyState } from '@/components/ui/empty-state'
import { ErrorState } from '@/components/ui/error-state'
import { Skeleton } from '@/components/ui/skeleton'
import { StatusBadge } from '@/components/ui/status-badge'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'

export interface TrendsForecastViewProps {
  orgId?: string
  facilityId?: string
  role?: Role
  periods?: ReportingPeriod[]
  activePeriodId?: string | null
}

type TrendMetricMode = 'absolute' | 'intensity' | 'revenue_intensity' | 'electricity_intensity'

interface CombinedSeriesRow {
  period_id: string | null
  period_label: string
  month_key: string
  measuredValue: number | null
  projectedValue: number | null
  total_tco2e: number
  scope1_tco2e: number
  scope2_tco2e: number
  scope3_tco2e: number
  intensity_kg_per_unit: number | null
  intensity_tco2e_per_unit: number | null
  production_unit: string | null
  production_unit_mismatch: boolean
  revenue_intensity_kg_per_lakh: number | null
  electricity_kwh: number | null
  electricity_per_unit_kwh: number | null
  is_partial: boolean
  is_projected: boolean
}

function signedFormat(val: number | null | undefined, decimals = 2, suffix = ''): string {
  if (val === null || val === undefined || !Number.isFinite(val)) return '—'
  const sign = val > 0 ? '+' : ''
  return `${sign}${formatNumberIN(val, decimals)}${suffix}`
}

export const TrendsForecastView: React.FC<TrendsForecastViewProps> = ({
  orgId,
  facilityId,
  role,
  periods: periodsProp,
  activePeriodId,
}) => {
  const { t, lang } = useI18n()
  const [horizon, setHorizon] = useState<3 | 6 | 12>(6)
  const [metricMode, setMetricMode] = useState<TrendMetricMode>('absolute')
  const [data, setData] = useState<ForecastResult | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<ApiError | Error | null>(null)
  const [reloadNonce, setReloadNonce] = useState(0)

  // Period list + two-period comparison state
  const [fetchedPeriods, setFetchedPeriods] = useState<ReportingPeriod[]>([])
  const [baselinePeriodId, setBaselinePeriodId] = useState<string>('')
  const [currentPeriodId, setCurrentPeriodId] = useState<string>('')
  const [comparison, setComparison] = useState<PeriodComparisonResult | null>(null)
  const [compareLoading, setCompareLoading] = useState(false)
  const [compareError, setCompareError] = useState<string | null>(null)

  const isBuyer = role === 'buyer_reviewer'
  const availablePeriods = useMemo(
    () => (periodsProp && periodsProp.length > 0 ? periodsProp : fetchedPeriods),
    [periodsProp, fetchedPeriods]
  )

  useEffect(() => {
    if (isBuyer || !orgId || !facilityId) {
      setData(null)
      setError(null)
      setLoading(false)
      setComparison(null)
      setCompareError(null)
      return
    }
    const controller = new AbortController()
    setLoading(true)
    setError(null)
    getForecasts({ facility_id: facilityId, horizon_months: horizon }, { signal: controller.signal })
      .then((res) => {
        setData(res)
        if (res.period_comparison) {
          setComparison((prev) => prev ?? res.period_comparison ?? null)
        }
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setError(err instanceof Error ? err : new Error('Failed to load forecasts'))
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [orgId, facilityId, horizon, isBuyer, reloadNonce])

  // Fetch facility periods when not supplied by App.tsx
  useEffect(() => {
    if (isBuyer || !orgId || !facilityId || (periodsProp && periodsProp.length > 0)) {
      return
    }
    const controller = new AbortController()
    listPeriods(facilityId, { signal: controller.signal })
      .then((res) => setFetchedPeriods(res))
      .catch(() => {
        if (!controller.signal.aborted) setFetchedPeriods([])
      })
    return () => controller.abort()
  }, [orgId, facilityId, isBuyer, periodsProp])

  // Reset period comparison when switching facility
  useEffect(() => {
    setBaselinePeriodId('')
    setCurrentPeriodId('')
    setComparison(null)
    setCompareError(null)
  }, [facilityId])

  // Seed default baseline/current selectors when periods become available
  useEffect(() => {
    if (availablePeriods.length === 0) return
    const sorted = [...availablePeriods].sort((a, b) => a.start_date.localeCompare(b.start_date))
    setCurrentPeriodId((prev) => {
      if (prev && sorted.some((p) => p.id === prev)) return prev
      if (activePeriodId && sorted.some((p) => p.id === activePeriodId)) return activePeriodId
      return sorted[sorted.length - 1]?.id ?? ''
    })
    setBaselinePeriodId((prev) => {
      if (prev && sorted.some((p) => p.id === prev)) return prev
      if (sorted.length >= 2) return sorted[sorted.length - 2].id
      return sorted[0]?.id ?? ''
    })
  }, [availablePeriods, activePeriodId])

  const handleRunComparison = async () => {
    if (!baselinePeriodId || !currentPeriodId || !facilityId) return
    setCompareLoading(true)
    setCompareError(null)
    try {
      const res = await comparePeriods(facilityId, baselinePeriodId, currentPeriodId)
      setComparison(res)
    } catch (err) {
      setCompareError(err instanceof Error ? err.message : t('errors.generic'))
      setComparison(null)
    } finally {
      setCompareLoading(false)
    }
  }

  const productionUnitsInHistory = useMemo(() => {
    if (!data) return []
    const set = new Set<string>()
    for (const pt of data.history) {
      if (pt.production_unit) set.add(pt.production_unit)
      for (const u of pt.production_units_present || []) {
        if (u) set.add(u)
      }
    }
    return Array.from(set)
  }, [data])

  const hasUnitMismatch =
    productionUnitsInHistory.length > 1 ||
    Boolean(data?.history.some((pt) => pt.production_unit_mismatch))

  const hasValidIntensity = useMemo(() => {
    if (!data || hasUnitMismatch) return false
    return data.history.some(
      (pt) =>
        (pt.intensity_kg_per_unit !== null && pt.intensity_kg_per_unit !== undefined) ||
        (pt.intensity_per_unit !== null && pt.intensity_per_unit !== undefined)
    )
  }, [data, hasUnitMismatch])

  const hasRevenueIntensity = useMemo(() => {
    if (!data) return false
    return data.history.some(
      (pt) => pt.revenue_intensity_kg_per_lakh !== null && pt.revenue_intensity_kg_per_lakh !== undefined
    )
  }, [data])

  const hasElectricityIntensity = useMemo(() => {
    if (!data || hasUnitMismatch) return false
    return data.history.some(
      (pt) => pt.electricity_per_unit_kwh !== null && pt.electricity_per_unit_kwh !== undefined
    )
  }, [data, hasUnitMismatch])

  const effectiveMetric: TrendMetricMode = useMemo(() => {
    if (metricMode === 'intensity' && hasValidIntensity) return 'intensity'
    if (metricMode === 'revenue_intensity' && hasRevenueIntensity) return 'revenue_intensity'
    if (metricMode === 'electricity_intensity' && hasElectricityIntensity)
      return 'electricity_intensity'
    return 'absolute'
  }, [metricMode, hasValidIntensity, hasRevenueIntensity, hasElectricityIntensity])

  const series = useMemo<CombinedSeriesRow[]>(() => {
    if (!data) return []
    const toRow = (pt: MonthlyTrendPoint): CombinedSeriesRow => {
      const kgPerUnit =
        pt.intensity_kg_per_unit !== null && pt.intensity_kg_per_unit !== undefined
          ? pt.intensity_kg_per_unit
          : pt.intensity_per_unit !== null && pt.intensity_per_unit !== undefined
            ? pt.intensity_per_unit * 1000
            : null
      const tPerUnit = pt.intensity_tco2e_per_unit ?? pt.intensity_per_unit ?? null
      const value =
        effectiveMetric === 'intensity'
          ? kgPerUnit
          : effectiveMetric === 'revenue_intensity'
            ? pt.revenue_intensity_kg_per_lakh ?? null
            : effectiveMetric === 'electricity_intensity'
              ? pt.electricity_per_unit_kwh ?? null
              : pt.total_tco2e
      return {
        period_id: pt.period_id ?? null,
        period_label: pt.period_label,
        month_key: pt.month_key,
        measuredValue: pt.is_projected ? null : value,
        projectedValue: pt.is_projected ? value : null,
        total_tco2e: pt.total_tco2e,
        scope1_tco2e: pt.scope1_tco2e,
        scope2_tco2e: pt.scope2_tco2e,
        scope3_tco2e: pt.scope3_tco2e,
        intensity_kg_per_unit: kgPerUnit,
        intensity_tco2e_per_unit: tPerUnit,
        production_unit: pt.production_unit ?? null,
        production_unit_mismatch: Boolean(pt.production_unit_mismatch),
        revenue_intensity_kg_per_lakh: pt.revenue_intensity_kg_per_lakh ?? null,
        electricity_kwh: pt.electricity_kwh ?? null,
        electricity_per_unit_kwh: pt.electricity_per_unit_kwh ?? null,
        is_partial: pt.is_partial,
        is_projected: pt.is_projected,
      }
    }

    const histRows = data.history.map(toRow)
    const projRows = effectiveMetric === 'absolute' ? data.forecast.map(toRow) : []

    if (histRows.length > 0 && projRows.length > 0) {
      const lastHist = histRows[histRows.length - 1]
      lastHist.projectedValue = lastHist.measuredValue
    }

    return [...histRows, ...projRows]
  }, [data, effectiveMetric])

  // Separate per-(fuel_type, unit) rows across history — NEVER mix incompatible fuels/units!
  const fuelHistoryRows = useMemo(() => {
    if (!data) return []
    const rows: Array<{
      period_label: string
      month_key: string
      fuel_type: string
      unit: string
      quantity: number
      per_output_unit: number | null
      output_unit: string | null
    }> = []
    for (const pt of data.history) {
      for (const ft of pt.fuel_totals || []) {
        const qty = Number(ft.quantity)
        if (!Number.isFinite(qty)) continue
        const perUnit =
          pt.production_quantity && pt.production_quantity > 0 && pt.production_unit
            ? qty / pt.production_quantity
            : null
        rows.push({
          period_label: pt.period_label,
          month_key: pt.month_key,
          fuel_type: String(ft.fuel_type || 'fuel'),
          unit: String(ft.unit || ''),
          quantity: qty,
          per_output_unit: perUnit,
          output_unit: pt.production_unit ?? null,
        })
      }
    }
    return rows
  }, [data])

  const unitLabel = useMemo(() => {
    const outUnit = productionUnitsInHistory[0] || 'unit'
    if (effectiveMetric === 'intensity') return `kg CO₂e / ${outUnit}`
    if (effectiveMetric === 'revenue_intensity') return 'kg CO₂e / ₹1 lakh'
    if (effectiveMetric === 'electricity_intensity') return `kWh / ${outUnit}`
    return 'tCO₂e'
  }, [effectiveMetric, productionUnitsInHistory])

  if (isBuyer) {
    return <ErrorState kind="permission" message={t('errors.forbidden')} />
  }

  if (!orgId || !facilityId) {
    return (
      <EmptyState
        icon={<LineChartIcon className="h-5 w-5" aria-hidden="true" />}
        title={t('trends.title')}
        description={
          lang === 'hi'
            ? 'मासिक उत्सर्जन रुझान, दक्षता तुलना और पूर्वानुमान देखने के लिए एक संयंत्र चुनें।'
            : 'Select a facility to view monthly emission trends, efficiency comparisons, and baseline projections.'
        }
      />
    )
  }

  if (loading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-72 w-full" />
        <Skeleton className="h-56 w-full" />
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

  if (!data) {
    return (
      <EmptyState
        icon={<LineChartIcon className="h-5 w-5" aria-hidden="true" />}
        title={t('trends.title')}
        description={t('common.noData')}
      />
    )
  }

  const cmp = comparison
  const cmpDecompRows = cmp
    ? [
        {
          name: t('trends.productionEffect'),
          value: cmp.decomposition.production_effect_t ?? 0,
          fill: 'hsl(var(--chart-2))',
        },
        {
          name: t('trends.efficiencyEffect'),
          value: cmp.decomposition.efficiency_effect_t ?? 0,
          fill: 'hsl(var(--chart-1))',
        },
        {
          name: t('trends.factorEffect'),
          value: cmp.decomposition.factor_effect_t ?? 0,
          fill: 'hsl(var(--chart-4))',
        },
        {
          name: t('trends.residualEffect'),
          value: cmp.decomposition.unexplained_residual_t ?? 0,
          fill: 'hsl(var(--chart-5))',
        },
        {
          name: t('trends.absChange'),
          value: cmp.decomposition.total_change_t,
          fill: 'hsl(var(--chart-3))',
        },
      ]
    : []

  const bridgeSum = cmp
    ? (cmp.decomposition.production_effect_t ?? 0) +
      (cmp.decomposition.efficiency_effect_t ?? 0) +
      (cmp.decomposition.factor_effect_t ?? 0) +
      (cmp.decomposition.unexplained_residual_t ?? 0)
    : 0

  const cmpWarnings = cmp ? (lang === 'hi' ? cmp.warnings_hi : cmp.warnings_en) : []
  const cmpSummary = cmp ? (lang === 'hi' ? cmp.summary_hi : cmp.summary_en) : null
  const cmpUncertainty = cmp
    ? lang === 'hi'
      ? cmp.uncertainty_note_hi
      : cmp.uncertainty_note_en
    : null
  const decompNote = cmp
    ? lang === 'hi'
      ? cmp.decomposition.note_hi || cmp.decomposition.note_en
      : cmp.decomposition.note_en
    : null

  return (
    <div className="space-y-5 min-w-0">
      {/* Main Monthly Trend & Forecast Card */}
      <Card>
        <CardHeader className="pb-3">
          <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <CardTitle className="text-lg">{t('trends.title')}</CardTitle>
                <Badge variant="outline" className="tabular-nums">
                  {data.history_months_count}{' '}
                  {data.history_months_count === 1 ? 'month' : 'months'}
                </Badge>
                {data.has_seasonality ? <Badge variant="info">Seasonality modeled</Badge> : null}
                {effectiveMetric === 'revenue_intensity' ? (
                  <Badge variant="warning" className="gap-1">
                    <Lock className="h-3 w-3" aria-hidden="true" />
                    {t('trends.revenuePrivateBadge')}
                  </Badge>
                ) : null}
              </div>
              <CardDescription>{t('trends.subtitle')}</CardDescription>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div
                className="inline-flex flex-wrap rounded-lg border border-border bg-muted p-0.5 gap-0.5"
                role="group"
                aria-label="Metric toggle"
              >
                <button
                  type="button"
                  onClick={() => setMetricMode('absolute')}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                    effectiveMetric === 'absolute'
                      ? 'bg-card text-foreground shadow-sm'
                      : 'text-muted-foreground hover:text-foreground'
                  }`}
                >
                  {t('trends.absoluteView')}
                </button>
                <button
                  type="button"
                  disabled={!hasValidIntensity}
                  onClick={() => setMetricMode('intensity')}
                  title={
                    hasUnitMismatch
                      ? 'Incompatible production units across periods'
                      : !hasValidIntensity
                        ? 'No production quantities recorded yet'
                        : undefined
                  }
                  className="rounded-md px-2.5 py-1 text-xs font-medium transition-colors disabled:opacity-45 disabled:cursor-not-allowed data-[active=true]:bg-card data-[active=true]:text-foreground data-[active=true]:shadow-sm text-muted-foreground hover:text-foreground"
                  data-active={effectiveMetric === 'intensity'}
                >
                  {t('trends.intensityView')}
                </button>
                <button
                  type="button"
                  disabled={!hasRevenueIntensity}
                  onClick={() => setMetricMode('revenue_intensity')}
                  title={
                    !hasRevenueIntensity
                      ? 'Record period revenue (supplier-only) to enable revenue intensity'
                      : t('trends.revenuePrivateBadge')
                  }
                  className="rounded-md px-2.5 py-1 text-xs font-medium transition-colors disabled:opacity-45 disabled:cursor-not-allowed data-[active=true]:bg-card data-[active=true]:text-foreground data-[active=true]:shadow-sm text-muted-foreground hover:text-foreground"
                  data-active={effectiveMetric === 'revenue_intensity'}
                >
                  {t('trends.revenueIntensityView')}
                </button>
                <button
                  type="button"
                  disabled={!hasElectricityIntensity}
                  onClick={() => setMetricMode('electricity_intensity')}
                  title={
                    !hasElectricityIntensity
                      ? 'Requires electricity kWh and compatible production unit'
                      : undefined
                  }
                  className="rounded-md px-2.5 py-1 text-xs font-medium transition-colors disabled:opacity-45 disabled:cursor-not-allowed data-[active=true]:bg-card data-[active=true]:text-foreground data-[active=true]:shadow-sm text-muted-foreground hover:text-foreground"
                  data-active={effectiveMetric === 'electricity_intensity'}
                >
                  {t('trends.electricityIntensityView')}
                </button>
              </div>

              <div
                className="inline-flex rounded-lg border border-border bg-muted p-0.5"
                role="group"
                aria-label={t('trends.horizonLabel')}
              >
                {([3, 6, 12] as const).map((h) => (
                  <button
                    key={h}
                    type="button"
                    onClick={() => setHorizon(h)}
                    className={`rounded-md px-2.5 py-1 text-xs font-medium tabular-nums transition-colors ${
                      horizon === h
                        ? 'bg-card text-foreground shadow-sm'
                        : 'text-muted-foreground hover:text-foreground'
                    }`}
                  >
                    {h}m
                  </button>
                ))}
              </div>
            </div>
          </div>
        </CardHeader>

        <CardContent className="space-y-4">
          {hasUnitMismatch ? (
            <div className="flex items-start gap-2 rounded-lg border border-warning/40 bg-warning-surface px-3 py-2 text-xs text-foreground">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning" aria-hidden="true" />
              <span>
                {lang === 'hi'
                  ? `अनेक असंगत उत्पादन इकाइयाँ मिलीं (${productionUnitsInHistory.join(', ')})। अलग-अलग इकाइयों में तीव्रता की तुलना बंद है।`
                  : `Multiple incompatible production units detected (${productionUnitsInHistory.join(', ')}). Per-unit intensity toggles are disabled to avoid mixing units.`}
              </span>
            </div>
          ) : null}

          {data.missing_months.length > 0 ? (
            <div className="flex items-start gap-2 rounded-lg border border-warning/40 bg-warning-surface px-3 py-2 text-xs text-foreground">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning" aria-hidden="true" />
              <div>
                <span className="font-semibold">{t('trends.missingMonths')}: </span>
                <span className="tabular-nums">{data.missing_months.join(', ')}</span>
              </div>
            </div>
          ) : null}

          {!data.has_sufficient_history ? (
            <div className="rounded-xl border border-dashed border-border bg-muted/30 p-5 flex items-start gap-3">
              <Calendar
                className="h-5 w-5 text-muted-foreground mt-0.5 shrink-0"
                aria-hidden="true"
              />
              <div className="space-y-1">
                <h3 className="text-sm font-semibold text-foreground">
                  {t('trends.insufficientHistory')}
                </h3>
                <p className="text-xs text-muted-foreground leading-relaxed">
                  {data.message || t('trends.insufficientHistoryBody')}
                </p>
              </div>
            </div>
          ) : null}

          {series.length > 0 ? (
            <>
              <div className="flex flex-wrap items-center gap-4 text-xs text-muted-foreground">
                <span className="inline-flex items-center gap-1.5">
                  <span
                    className="h-2.5 w-2.5 rounded-sm"
                    style={{ backgroundColor: 'hsl(var(--chart-1))' }}
                    aria-hidden="true"
                  />
                  {t('trends.measuredSeries')} ({unitLabel})
                </span>
                {effectiveMetric === 'absolute' && data.forecast.length > 0 ? (
                  <span className="inline-flex items-center gap-1.5">
                    <span
                      className="h-0 w-5 border-t-2 border-dashed"
                      style={{ borderColor: 'hsl(var(--chart-2))' }}
                      aria-hidden="true"
                    />
                    {t('trends.projectedSeries')}
                  </span>
                ) : null}
                {data.method ? <span className="text-[11px]">Method: {data.method}</span> : null}
              </div>

              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart
                    data={series}
                    margin={{ top: 10, right: 20, left: 6, bottom: 20 }}
                  >
                    <CartesianGrid
                      stroke="hsl(var(--border))"
                      strokeDasharray="3 3"
                      vertical={false}
                    />
                    <XAxis
                      dataKey="period_label"
                      tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }}
                      tickLine={false}
                    />
                    <YAxis
                      tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }}
                      tickLine={false}
                      axisLine={false}
                      width={56}
                    />
                    <Tooltip
                      content={({ active, payload }) => {
                        if (!active || !payload?.length) return null
                        const row = payload[0].payload as CombinedSeriesRow
                        const val = row.is_projected ? row.projectedValue : row.measuredValue
                        return (
                          <div className="rounded-lg border border-border bg-popover p-3 text-xs shadow-md space-y-1">
                            <div className="flex items-center gap-2">
                              <span className="font-semibold">{row.period_label}</span>
                              <StatusBadge status={row.is_projected ? 'projected' : 'measured'} />
                            </div>
                            <p className="tabular-nums font-medium">
                              {val !== null
                                ? `${formatNumberIN(val, effectiveMetric === 'absolute' ? 2 : 3)} ${unitLabel}`
                                : '—'}
                            </p>
                            {effectiveMetric === 'intensity' &&
                            row.intensity_tco2e_per_unit !== null &&
                            row.production_unit ? (
                              <p className="text-[11px] text-muted-foreground tabular-nums">
                                {formatNumberIN(row.intensity_tco2e_per_unit, 4)} tCO₂e /{' '}
                                {row.production_unit}
                              </p>
                            ) : null}
                            {!row.is_projected && row.is_partial ? (
                              <p className="text-warning">{t('statuses.partial')}</p>
                            ) : null}
                          </div>
                        )
                      }}
                    />
                    <Bar
                      dataKey="measuredValue"
                      name={t('trends.measuredSeries')}
                      fill="hsl(var(--chart-1))"
                      radius={[4, 4, 0, 0]}
                      maxBarSize={38}
                    />
                    {effectiveMetric === 'absolute' ? (
                      <Line
                        type="monotone"
                        dataKey="projectedValue"
                        name={t('trends.projectedSeries')}
                        stroke="hsl(var(--chart-2))"
                        strokeWidth={2}
                        strokeDasharray="6 4"
                        dot={{ r: 3.5, fill: 'hsl(var(--chart-2))' }}
                        connectNulls={false}
                      />
                    ) : null}
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
              <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
                <Info className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>
                  {effectiveMetric === 'revenue_intensity'
                    ? lang === 'hi'
                      ? 'निजी आपूर्तिकर्ता-केवल मीट्रिक: राजस्व तीव्रता बिक्री मूल्य और महंगाई से प्रभावित होती है; इसे अकेले भौतिक दक्षता न मानें।'
                      : 'Private supplier-only metric: revenue intensity reflects price/mix changes and inflation — do not treat it alone as physical efficiency.'
                    : t('disclaimers.projectedVsMeasured')}
                </span>
              </p>
            </>
          ) : (
            <EmptyState
              icon={<LineChartIcon className="h-5 w-5" aria-hidden="true" />}
              title={t('trends.insufficientHistory')}
              description={t('trends.insufficientHistoryBody')}
            />
          )}
        </CardContent>
      </Card>

      {/* Two-Period Efficiency Comparison Panel */}
      <Card>
        <CardHeader className="pb-3">
          <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <CardTitle className="flex items-center gap-2 text-base">
                  <GitCompare className="h-4 w-4 text-primary" aria-hidden="true" />
                  {t('trends.compareTitle')}
                </CardTitle>
                {cmp ? (
                  <Badge variant={cmp.is_comparable ? 'success' : 'warning'}>
                    {cmp.is_comparable
                      ? t('trends.comparableBadge')
                      : t('trends.notComparableBadge')}
                  </Badge>
                ) : null}
              </div>
              <CardDescription>
                {lang === 'hi'
                  ? 'कुल उत्सर्जन बदलाव को उत्पादन मात्रा, परिचालन दक्षता और उत्सर्जन कारक अपडेट से अलग करें।'
                  : 'Separate absolute emissions change into production volume, operational efficiency, and emission factor updates.'}
              </CardDescription>
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          {availablePeriods.length >= 1 ? (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 items-end">
              <div className="space-y-1">
                <Label htmlFor="cmp-baseline" className="text-xs font-semibold">
                  {t('trends.baselinePeriod')}
                </Label>
                <Select value={baselinePeriodId} onValueChange={setBaselinePeriodId}>
                  <SelectTrigger id="cmp-baseline">
                    <SelectValue placeholder={t('trends.baselinePeriod')} />
                  </SelectTrigger>
                  <SelectContent>
                    {availablePeriods.map((p) => (
                      <SelectItem key={p.id} value={p.id}>
                        {p.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1">
                <Label htmlFor="cmp-current" className="text-xs font-semibold">
                  {t('trends.currentPeriod')}
                </Label>
                <Select value={currentPeriodId} onValueChange={setCurrentPeriodId}>
                  <SelectTrigger id="cmp-current">
                    <SelectValue placeholder={t('trends.currentPeriod')} />
                  </SelectTrigger>
                  <SelectContent>
                    {availablePeriods.map((p) => (
                      <SelectItem key={p.id} value={p.id}>
                        {p.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <Button
                type="button"
                disabled={compareLoading || !baselinePeriodId || !currentPeriodId}
                onClick={handleRunComparison}
              >
                <GitCompare className="h-3.5 w-3.5" aria-hidden="true" />
                {compareLoading ? t('app.loading') : t('trends.runComparison')}
              </Button>
            </div>
          ) : (
            <p className="text-xs text-muted-foreground">
              {lang === 'hi'
                ? 'तुलना के लिए कम से कम दो गणना स्नैपशॉट वाली रिपोर्टिंग अवधियाँ चाहिए।'
                : 'Add at least two reporting periods with calculation snapshots to compare efficiency.'}
            </p>
          )}

          {compareError ? <ErrorState kind="generic" message={compareError} /> : null}

          {cmp ? (
            <div className="space-y-4">
              {/* Insight / Warning Banners */}
              {cmp.flags.falling_total_worsening_efficiency ? (
                <div
                  role="alert"
                  className="flex items-start gap-2.5 rounded-lg border border-warning/50 bg-warning-surface p-3 text-xs text-foreground"
                >
                  <AlertTriangle
                    className="mt-0.5 h-4 w-4 shrink-0 text-warning"
                    aria-hidden="true"
                  />
                  <div className="space-y-0.5">
                    <p className="font-semibold">{t('trends.fallingTotalWarning')}</p>
                    <p className="text-muted-foreground">{cmpSummary}</p>
                  </div>
                </div>
              ) : null}

              {cmp.flags.rising_production_improving_intensity ? (
                <div
                  role="status"
                  className="flex items-start gap-2.5 rounded-lg border border-primary/40 bg-accent/40 p-3 text-xs text-foreground"
                >
                  <CheckCircle2
                    className="mt-0.5 h-4 w-4 shrink-0 text-primary"
                    aria-hidden="true"
                  />
                  <div className="space-y-0.5">
                    <p className="font-semibold">{t('trends.risingProdGoodBanner')}</p>
                    <p className="text-muted-foreground">{cmpSummary}</p>
                  </div>
                </div>
              ) : null}

              {!cmp.flags.falling_total_worsening_efficiency &&
              !cmp.flags.rising_production_improving_intensity &&
              cmpSummary ? (
                <p className="rounded-lg border border-border bg-muted/20 p-3 text-xs leading-relaxed">
                  {cmpSummary}
                </p>
              ) : null}

              {/* Exact AT#2 Comparison Cards */}
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
                <div className="rounded-lg border border-border bg-muted/30 p-3 space-y-1">
                  <span className="text-[11px] text-muted-foreground block">
                    {t('trends.absChange')}
                  </span>
                  <span className="text-lg font-bold tabular-nums block">
                    {signedFormat(cmp.abs_change_t, 2, ' t')}
                  </span>
                  <span className="text-xs tabular-nums text-muted-foreground block">
                    {signedFormat(cmp.abs_change_pct, 2, '%')}
                  </span>
                </div>

                <div className="rounded-lg border border-border bg-muted/30 p-3 space-y-1">
                  <span className="text-[11px] text-muted-foreground block">
                    {t('trends.outputChange')}
                  </span>
                  <span className="text-lg font-bold tabular-nums block">
                    {signedFormat(cmp.output_change_pct, 2, '%')}
                  </span>
                  <span className="text-[11px] tabular-nums text-muted-foreground block">
                    {formatNumberIN(cmp.production_and_intensity.baseline_qty, 0)} →{' '}
                    {formatNumberIN(cmp.production_and_intensity.current_qty, 0)}{' '}
                    {cmp.production_unit || ''}
                  </span>
                </div>

                <div className="rounded-lg border border-border bg-muted/30 p-3 space-y-1">
                  <span className="text-[11px] text-muted-foreground block">
                    {t('trends.intensityShift')}
                  </span>
                  <span className="text-sm font-bold tabular-nums flex flex-wrap items-center gap-1">
                    {formatNumberIN(cmp.baseline_intensity_kg, 3)}
                    <ArrowRight className="h-3 w-3 shrink-0" aria-hidden="true" />
                    {formatNumberIN(cmp.current_intensity_kg, 3)}
                  </span>
                  <span className="text-[11px] tabular-nums text-muted-foreground block">
                    kg CO₂e/{cmp.production_unit || 'unit'} ({signedFormat(cmp.intensity_change_pct, 2, '%')})
                  </span>
                </div>

                <div className="rounded-lg border border-border bg-muted/30 p-3 space-y-1">
                  <span className="text-[11px] text-muted-foreground block">
                    {t('trends.expectedEmissions')}
                  </span>
                  <span className="text-lg font-bold tabular-nums block">
                    {cmp.expected_emissions_t !== null
                      ? formatTCO2e(cmp.expected_emissions_t, 2)
                      : '—'}
                  </span>
                  <span className="text-[11px] text-muted-foreground block">
                    {cmp.baseline_period} intensity × {cmp.current_period} output
                  </span>
                </div>

                <div
                  className={`rounded-lg border p-3 space-y-1 ${
                    cmp.adjusted_saving_t !== null && cmp.adjusted_saving_t < 0
                      ? 'border-destructive/40 bg-destructive/5'
                      : 'border-primary/30 bg-accent/25'
                  }`}
                >
                  <span className="text-[11px] text-muted-foreground block">
                    {t('trends.adjustedSaving')}
                  </span>
                  <span
                    className={`text-lg font-bold tabular-nums block ${
                      cmp.adjusted_saving_t !== null && cmp.adjusted_saving_t < 0
                        ? 'text-destructive'
                        : 'text-primary'
                    }`}
                  >
                    {cmp.adjusted_saving_t !== null
                      ? signedFormat(cmp.adjusted_saving_t, 2, ' tCO₂e')
                      : '—'}
                  </span>
                  {cmp.adjusted_saving_t !== null && cmp.adjusted_saving_t < 0 ? (
                    <Badge variant="destructive" className="text-[10px]">
                      {t('trends.deteriorationLabel')}
                    </Badge>
                  ) : null}
                </div>
              </div>

              {/* Comparability Checks & Warnings */}
              {cmp.comparability_checks.length > 0 || cmpWarnings.length > 0 ? (
                <div className="rounded-lg border border-border bg-background p-3 space-y-2">
                  <h3 className="text-xs font-semibold text-foreground">
                    {t('trends.comparabilityTitle')}
                  </h3>
                  <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
                    {cmp.comparability_checks.map((chk, idx) => (
                      <div
                        key={`${chk.check}-${idx}`}
                        className="flex items-start gap-2 text-xs rounded-md border border-border bg-muted/20 p-2"
                      >
                        <StatusBadge
                          status={
                            chk.status === 'ok'
                              ? 'complete'
                              : chk.status === 'mismatch'
                                ? 'conflict'
                                : chk.status
                          }
                          label={chk.status}
                        />
                        <span className="text-foreground leading-snug">
                          {lang === 'hi' ? chk.message_hi || chk.message_en : chk.message_en}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              ) : null}

              {/* Signed Decomposition Bridge (Visual + Accessible Table) */}
              <div className="rounded-lg border border-border bg-muted/15 p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-semibold text-foreground">
                      {t('trends.decompositionTitle')} ({cmp.baseline_period} → {cmp.current_period})
                    </h3>
                    {decompNote ? (
                      <p className="text-xs text-muted-foreground mt-0.5">{decompNote}</p>
                    ) : null}
                  </div>
                  <Badge variant={cmp.decomposition.bridge_reconciles ? 'success' : 'warning'}>
                    {cmp.decomposition.bridge_reconciles ? 'Reconciled' : 'Check residual'}
                  </Badge>
                </div>

                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <div className="h-56 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart
                        data={cmpDecompRows}
                        margin={{ top: 10, right: 16, left: 4, bottom: 24 }}
                      >
                        <CartesianGrid
                          stroke="hsl(var(--border))"
                          strokeDasharray="3 3"
                          vertical={false}
                        />
                        <XAxis
                          dataKey="name"
                          tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 10 }}
                          tickLine={false}
                          interval={0}
                          angle={-12}
                          textAnchor="end"
                        />
                        <YAxis
                          tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }}
                          tickLine={false}
                          axisLine={false}
                        />
                        <ReferenceLine y={0} stroke="hsl(var(--border))" />
                        <Tooltip
                          formatter={(val: unknown) => [signedFormat(Number(val), 4, ' tCO₂e'), 'Effect']}
                        />
                        <Bar dataKey="value" radius={[4, 4, 0, 0]} maxBarSize={42}>
                          {cmpDecompRows.map((entry, idx) => (
                            <Cell key={`cell-${idx}`} fill={entry.fill} />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>

                  <div className="overflow-x-auto">
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>{lang === 'hi' ? 'घटक' : 'Bridge Component'}</TableHead>
                          <TableHead className="text-right">tCO₂e</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        <TableRow>
                          <TableCell>{t('trends.productionEffect')}</TableCell>
                          <TableCell className="text-right tabular-nums">
                            {signedFormat(cmp.decomposition.production_effect_t, 4)}
                          </TableCell>
                        </TableRow>
                        <TableRow>
                          <TableCell>{t('trends.efficiencyEffect')}</TableCell>
                          <TableCell className="text-right tabular-nums">
                            {signedFormat(cmp.decomposition.efficiency_effect_t, 4)}
                          </TableCell>
                        </TableRow>
                        <TableRow>
                          <TableCell>{t('trends.factorEffect')}</TableCell>
                          <TableCell className="text-right tabular-nums">
                            {signedFormat(cmp.decomposition.factor_effect_t, 4)}
                          </TableCell>
                        </TableRow>
                        <TableRow>
                          <TableCell>{t('trends.residualEffect')}</TableCell>
                          <TableCell className="text-right tabular-nums">
                            {signedFormat(cmp.decomposition.unexplained_residual_t, 4)}
                          </TableCell>
                        </TableRow>
                        <TableRow className="font-semibold bg-muted/40">
                          <TableCell>Sum (= {t('trends.absChange')})</TableCell>
                          <TableCell className="text-right tabular-nums">
                            {signedFormat(bridgeSum, 4)} (vs {signedFormat(cmp.decomposition.total_change_t, 4)})
                          </TableCell>
                        </TableRow>
                      </TableBody>
                    </Table>
                  </div>
                </div>
              </div>

              {/* Electricity, Fuel (per type/unit), and Private Revenue Comparison */}
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                {cmp.electricity_intensity ? (
                  <Card>
                    <CardHeader className="pb-2">
                      <CardTitle className="text-sm">
                        {t('trends.electricityIntensityView')}
                      </CardTitle>
                    </CardHeader>
                    <CardContent className="text-xs space-y-1.5 tabular-nums">
                      <div className="flex justify-between">
                        <span className="text-muted-foreground">kWh</span>
                        <span>
                          {formatNumberIN(cmp.electricity_intensity.baseline_kwh, 0)} →{' '}
                          {formatNumberIN(cmp.electricity_intensity.current_kwh, 0)} (
                          {signedFormat(cmp.electricity_intensity.change_pct, 1, '%')})
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-muted-foreground">
                          kWh / {cmp.electricity_intensity.output_unit || 'unit'}
                        </span>
                        <span>
                          {formatNumberIN(cmp.electricity_intensity.baseline_kwh_per_unit, 3)} →{' '}
                          {formatNumberIN(cmp.electricity_intensity.current_kwh_per_unit, 3)} (
                          {signedFormat(cmp.electricity_intensity.intensity_change_pct, 1, '%')})
                        </span>
                      </div>
                    </CardContent>
                  </Card>
                ) : null}

                {cmp.revenue_intensity ? (
                  <Card className="border-warning/40">
                    <CardHeader className="pb-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <CardTitle className="text-sm">
                          {t('trends.revenueIntensityView')}
                        </CardTitle>
                        <Badge variant="warning" className="gap-1 text-[10px]">
                          <Lock className="h-3 w-3" aria-hidden="true" />
                          {t('trends.revenuePrivateBadge')}
                        </Badge>
                      </div>
                    </CardHeader>
                    <CardContent className="text-xs space-y-1.5 tabular-nums">
                      <div className="flex justify-between">
                        <span className="text-muted-foreground">{cmp.revenue_intensity.basis}</span>
                        <span>
                          {formatNumberIN(cmp.revenue_intensity.baseline_intensity_kg_per_lakh, 2)}{' '}
                          →{' '}
                          {formatNumberIN(cmp.revenue_intensity.current_intensity_kg_per_lakh, 2)}{' '}
                          ({signedFormat(cmp.revenue_intensity.intensity_change_pct, 1, '%')})
                        </span>
                      </div>
                      <p className="text-[11px] text-muted-foreground">
                        {lang === 'hi'
                          ? cmp.revenue_intensity.caveat_hi
                          : cmp.revenue_intensity.caveat_en}
                      </p>
                    </CardContent>
                  </Card>
                ) : null}
              </div>

              {cmp.fuel_intensities.length > 0 ? (
                <div className="space-y-2">
                  <h3 className="text-xs font-semibold text-foreground">
                    {t('trends.fuelIntensitiesTitle')}
                  </h3>
                  <div className="overflow-x-auto">
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>{lang === 'hi' ? 'ईंधन प्रकार' : 'Fuel type'}</TableHead>
                          <TableHead>{t('common.unit')}</TableHead>
                          <TableHead className="text-right">{cmp.baseline_period}</TableHead>
                          <TableHead className="text-right">{cmp.current_period}</TableHead>
                          <TableHead className="text-right">
                            {lang === 'hi' ? 'बदलाव %' : 'Change %'}
                          </TableHead>
                          <TableHead className="text-right">
                            {lang === 'hi' ? 'प्रति इकाई' : 'Per output unit'}
                          </TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {cmp.fuel_intensities.map((fi) => (
                          <TableRow key={`${fi.fuel_type}-${fi.unit}`}>
                            <TableCell className="font-medium">{fi.fuel_type}</TableCell>
                            <TableCell>{fi.unit}</TableCell>
                            <TableCell className="text-right tabular-nums">
                              {formatNumberIN(fi.baseline_qty, 2)}
                            </TableCell>
                            <TableCell className="text-right tabular-nums">
                              {formatNumberIN(fi.current_qty, 2)}
                            </TableCell>
                            <TableCell className="text-right tabular-nums">
                              {signedFormat(fi.change_pct, 1, '%')}
                            </TableCell>
                            <TableCell className="text-right tabular-nums">
                              {fi.baseline_per_output_unit !== null ||
                              fi.current_per_output_unit !== null
                                ? `${formatNumberIN(fi.baseline_per_output_unit, 4)} → ${formatNumberIN(fi.current_per_output_unit, 4)}`
                                : '—'}
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </div>
                </div>
              ) : null}

              {cmpUncertainty ? (
                <div className="flex items-start gap-2 rounded-lg border border-border bg-muted/20 p-3 text-xs text-muted-foreground">
                  <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <div>
                    <span className="font-semibold text-foreground">
                      {t('trends.uncertaintyNote')}:{' '}
                    </span>
                    <span>{cmpUncertainty}</span>
                  </div>
                </div>
              ) : null}
            </div>
          ) : null}
        </CardContent>
      </Card>

      {/* Separate Per-Fuel / Unit History Table */}
      {fuelHistoryRows.length > 0 ? (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-base">{t('trends.fuelIntensitiesTitle')}</CardTitle>
            <CardDescription>
              {lang === 'hi'
                ? 'प्रत्येक ईंधन प्रकार और उसकी मूल इकाई अलग-अलग दिखाई जाती है — अलग इकाइयाँ कभी जोड़ी नहीं जातीं।'
                : 'Each fuel type and unit is listed separately — incompatible fuels or units are never summed together.'}
            </CardDescription>
          </CardHeader>
          <CardContent className="pt-1">
            <div className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>{t('common.period')}</TableHead>
                    <TableHead>{lang === 'hi' ? 'ईंधन प्रकार' : 'Fuel type'}</TableHead>
                    <TableHead>{t('common.unit')}</TableHead>
                    <TableHead className="text-right">{t('common.quantity')}</TableHead>
                    <TableHead className="text-right">
                      {lang === 'hi' ? 'प्रति उत्पादन इकाई' : 'Per output unit'}
                    </TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {fuelHistoryRows.map((row, idx) => (
                    <TableRow key={`${row.month_key}-${row.fuel_type}-${row.unit}-${idx}`}>
                      <TableCell className="font-medium">{row.period_label}</TableCell>
                      <TableCell>{row.fuel_type}</TableCell>
                      <TableCell>{row.unit}</TableCell>
                      <TableCell className="text-right tabular-nums">
                        {formatNumberIN(row.quantity, 2)}
                      </TableCell>
                      <TableCell className="text-right tabular-nums">
                        {row.per_output_unit !== null && row.output_unit
                          ? `${formatNumberIN(row.per_output_unit, 4)} ${row.unit}/${row.output_unit}`
                          : '—'}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {/* Accessible Monthly Series Table */}
      {series.length > 0 ? (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-base">Monthly Series Data ({unitLabel})</CardTitle>
          </CardHeader>
          <CardContent className="pt-1">
            <div className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>{t('common.period')}</TableHead>
                    <TableHead>Series</TableHead>
                    <TableHead className="text-right">Total (tCO₂e)</TableHead>
                    <TableHead className="text-right">kg CO₂e / unit</TableHead>
                    <TableHead className="text-right">tCO₂e / unit</TableHead>
                    <TableHead className="text-right">kWh / unit</TableHead>
                    {hasRevenueIntensity ? (
                      <TableHead className="text-right">kg CO₂e / ₹1L (private)</TableHead>
                    ) : null}
                    <TableHead>{t('common.status')}</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {series.map((row) => (
                    <TableRow key={`${row.month_key}-${row.is_projected ? 'proj' : 'meas'}`}>
                      <TableCell className="font-medium whitespace-nowrap">
                        {row.period_label}
                      </TableCell>
                      <TableCell>
                        <StatusBadge status={row.is_projected ? 'projected' : 'measured'} />
                      </TableCell>
                      <TableCell className="text-right font-semibold tabular-nums">
                        {formatNumberIN(row.total_tco2e, 2)}
                      </TableCell>
                      <TableCell className="text-right tabular-nums">
                        {row.intensity_kg_per_unit !== null &&
                        row.production_unit &&
                        !row.production_unit_mismatch
                          ? `${formatNumberIN(row.intensity_kg_per_unit, 3)} / ${row.production_unit}`
                          : '—'}
                      </TableCell>
                      <TableCell className="text-right tabular-nums">
                        {row.intensity_tco2e_per_unit !== null &&
                        row.production_unit &&
                        !row.production_unit_mismatch
                          ? `${formatNumberIN(row.intensity_tco2e_per_unit, 4)} / ${row.production_unit}`
                          : '—'}
                      </TableCell>
                      <TableCell className="text-right tabular-nums">
                        {row.electricity_per_unit_kwh !== null &&
                        row.production_unit &&
                        !row.production_unit_mismatch
                          ? `${formatNumberIN(row.electricity_per_unit_kwh, 3)}`
                          : '—'}
                      </TableCell>
                      {hasRevenueIntensity ? (
                        <TableCell className="text-right tabular-nums">
                          {row.revenue_intensity_kg_per_lakh !== null
                            ? formatNumberIN(row.revenue_intensity_kg_per_lakh, 2)
                            : '—'}
                        </TableCell>
                      ) : null}
                      <TableCell>
                        {row.is_projected ? (
                          <Badge variant="muted">{t('statuses.projected')}</Badge>
                        ) : row.is_partial ? (
                          <StatusBadge status="partial" />
                        ) : (
                          <StatusBadge status="complete" />
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </CardContent>
        </Card>
      ) : null}
    </div>
  )
}
