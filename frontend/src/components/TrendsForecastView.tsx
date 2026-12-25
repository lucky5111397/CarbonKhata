import React, { useEffect, useMemo, useState } from 'react'
import {
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  Bar,
  BarChart,
} from 'recharts'
import { AlertTriangle, Calendar, Info, LineChart as LineChartIcon } from 'lucide-react'
import { ApiError, getForecasts } from '@/services/api'
import type { ForecastResult, MonthlyTrendPoint, Role } from '@/types/platform'
import { useI18n } from '@/lib/i18n'
import { formatNumberIN, formatTCO2e } from '@/lib/utils'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { EmptyState } from '@/components/ui/empty-state'
import { ErrorState } from '@/components/ui/error-state'
import { Skeleton } from '@/components/ui/skeleton'
import { StatusBadge } from '@/components/ui/status-badge'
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
}

interface CombinedSeriesRow {
  period_label: string
  month_key: string
  measuredValue: number | null
  projectedValue: number | null
  total_tco2e: number
  scope1_tco2e: number
  scope2_tco2e: number
  scope3_tco2e: number
  intensity_per_unit: number | null
  production_unit: string | null
  is_partial: boolean
  is_projected: boolean
}

export const TrendsForecastView: React.FC<TrendsForecastViewProps> = ({
  orgId,
  facilityId,
  role,
}) => {
  const { t } = useI18n()
  const [horizon, setHorizon] = useState<3 | 6 | 12>(6)
  const [metricMode, setMetricMode] = useState<'absolute' | 'intensity'>('absolute')
  const [data, setData] = useState<ForecastResult | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<ApiError | Error | null>(null)
  const [reloadNonce, setReloadNonce] = useState(0)

  const isBuyer = role === 'buyer_reviewer'

  useEffect(() => {
    if (isBuyer || !orgId || !facilityId) {
      setData(null)
      setError(null)
      setLoading(false)
      return
    }
    const controller = new AbortController()
    setLoading(true)
    setError(null)
    getForecasts({ facility_id: facilityId, horizon_months: horizon }, { signal: controller.signal })
      .then((res) => {
        setData(res)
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

  const hasValidIntensity = useMemo(() => {
    if (!data) return false
    return data.history.some(
      (pt) => pt.intensity_per_unit !== null && pt.intensity_per_unit !== undefined
    )
  }, [data])

  const effectiveMetric = metricMode === 'intensity' && hasValidIntensity ? 'intensity' : 'absolute'

  const series = useMemo<CombinedSeriesRow[]>(() => {
    if (!data) return []
    const toRow = (pt: MonthlyTrendPoint): CombinedSeriesRow => {
      const value =
        effectiveMetric === 'intensity'
          ? pt.intensity_per_unit ?? null
          : pt.total_tco2e
      return {
        period_label: pt.period_label,
        month_key: pt.month_key,
        measuredValue: pt.is_projected ? null : value,
        projectedValue: pt.is_projected ? value : null,
        total_tco2e: pt.total_tco2e,
        scope1_tco2e: pt.scope1_tco2e,
        scope2_tco2e: pt.scope2_tco2e,
        scope3_tco2e: pt.scope3_tco2e,
        intensity_per_unit: pt.intensity_per_unit ?? null,
        production_unit: pt.production_unit ?? null,
        is_partial: pt.is_partial,
        is_projected: pt.is_projected,
      }
    }

    const histRows = data.history.map(toRow)
    const projRows = data.forecast.map(toRow)

    // Bridge last measured point into projectedValue so dashed line connects smoothly without altering table rows.
    if (histRows.length > 0 && projRows.length > 0) {
      const lastHist = histRows[histRows.length - 1]
      lastHist.projectedValue = lastHist.measuredValue
    }

    return [...histRows, ...projRows]
  }, [data, effectiveMetric])

  const unitLabel =
    effectiveMetric === 'intensity'
      ? `tCO₂e / ${data?.history.find((h) => h.production_unit)?.production_unit || 'unit'}`
      : 'tCO₂e'

  if (isBuyer) {
    return <ErrorState kind="permission" message={t('errors.forbidden')} />
  }

  if (!orgId || !facilityId) {
    return (
      <EmptyState
        icon={<LineChartIcon className="h-5 w-5" aria-hidden="true" />}
        title={t('trends.title')}
        description="Select a facility to view monthly emission trends, change decomposition, and baseline projections."
      />
    )
  }

  if (loading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-72 w-full" />
        <Skeleton className="h-44 w-full" />
      </div>
    )
  }

  if (error) {
    const apiErr = error instanceof ApiError ? error : null
    return (
      <ErrorState
        kind={apiErr?.isForbidden ? 'permission' : apiErr?.isUnavailable || apiErr?.isNetwork ? 'unavailable' : 'generic'}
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

  const decomp = data.decomposition
  const decompRows = decomp
    ? [
        { name: decomp.from_period, value: decomp.previous_tco2e, fill: 'hsl(var(--chart-5))' },
        {
          name: t('trends.consumptionEffect'),
          value: decomp.consumption_change_tco2e,
          fill: 'hsl(var(--chart-2))',
        },
        {
          name: t('trends.factorEffect'),
          value: decomp.factor_update_tco2e,
          fill: 'hsl(var(--chart-4))',
        },
        { name: decomp.to_period, value: decomp.current_tco2e, fill: 'hsl(var(--chart-1))' },
      ]
    : []

  return (
    <div className="space-y-5">
      <Card>
        <CardHeader className="pb-3">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <CardTitle className="text-lg">{t('trends.title')}</CardTitle>
                <Badge variant="outline" className="tabular-nums">
                  {data.history_months_count} months
                </Badge>
                {data.has_seasonality ? (
                  <Badge variant="info">Seasonality flagged</Badge>
                ) : null}
              </div>
              <CardDescription>{t('trends.subtitle')}</CardDescription>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {/* Metric Toggle */}
              <div className="inline-flex rounded-lg border border-border bg-muted p-0.5">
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
                  title={!hasValidIntensity ? 'No production quantities recorded yet' : undefined}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors disabled:opacity-45 disabled:cursor-not-allowed ${
                    effectiveMetric === 'intensity'
                      ? 'bg-card text-foreground shadow-sm'
                      : 'text-muted-foreground hover:text-foreground'
                  }`}
                >
                  {t('trends.intensityView')}
                </button>
              </div>

              {/* Horizon Selector */}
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
          {/* Missing Months Flag */}
          {data.missing_months.length > 0 ? (
            <div className="flex items-start gap-2 rounded-lg border border-warning/40 bg-[hsl(var(--warning-surface))] px-3 py-2 text-xs text-foreground">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning" aria-hidden="true" />
              <div>
                <span className="font-semibold">{t('trends.missingMonths')}: </span>
                <span className="tabular-nums">{data.missing_months.join(', ')}</span>
              </div>
            </div>
          ) : null}

          {/* Insufficient History State */}
          {!data.has_sufficient_history ? (
            <div className="rounded-xl border border-dashed border-border bg-muted/30 p-5 flex items-start gap-3">
              <Calendar className="h-5 w-5 text-muted-foreground mt-0.5 shrink-0" aria-hidden="true" />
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
                  {t('trends.measuredSeries')}
                </span>
                {data.forecast.length > 0 ? (
                  <span className="inline-flex items-center gap-1.5">
                    <span
                      className="h-0 w-5 border-t-2 border-dashed"
                      style={{ borderColor: 'hsl(var(--chart-2))' }}
                      aria-hidden="true"
                    />
                    {t('trends.projectedSeries')}
                  </span>
                ) : null}
                {data.method ? (
                  <span className="text-[11px]">Method: {data.method}</span>
                ) : null}
              </div>

              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={series} margin={{ top: 10, right: 20, left: 6, bottom: 20 }}>
                    <CartesianGrid stroke="hsl(var(--border))" strokeDasharray="3 3" vertical={false} />
                    <XAxis
                      dataKey="period_label"
                      tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }}
                      tickLine={false}
                    />
                    <YAxis
                      tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }}
                      tickLine={false}
                      axisLine={false}
                      width={52}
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
                              {val !== null ? `${formatNumberIN(val, effectiveMetric === 'intensity' ? 4 : 2)} ${unitLabel}` : '—'}
                            </p>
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
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
              <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
                <Info className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>{t('disclaimers.projectedVsMeasured')}</span>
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

      {/* Change Decomposition Panel */}
      {decomp ? (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-base">{t('trends.decompositionTitle')}</CardTitle>
            <CardDescription>
              {decomp.from_period} → {decomp.to_period} (exact consumption vs factor update bridge)
            </CardDescription>
          </CardHeader>
          <CardContent className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={decompRows} margin={{ top: 8, right: 16, left: 4, bottom: 20 }}>
                  <CartesianGrid stroke="hsl(var(--border))" strokeDasharray="3 3" vertical={false} />
                  <XAxis
                    dataKey="name"
                    tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }}
                    tickLine={false}
                  />
                  <YAxis
                    tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }}
                    tickLine={false}
                    axisLine={false}
                  />
                  <Tooltip
                    formatter={(value: unknown) => [formatTCO2e(Number(value), 2), 'tCO₂e']}
                  />
                  <Bar dataKey="value" radius={[4, 4, 0, 0]} maxBarSize={48} fill="hsl(var(--chart-1))" />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div className="space-y-2.5 text-sm">
              <div className="flex items-center justify-between border-b border-border pb-2">
                <span className="text-muted-foreground">{decomp.from_period}</span>
                <span className="font-medium tabular-nums">{formatTCO2e(decomp.previous_tco2e, 2)}</span>
              </div>
              <div className="flex items-center justify-between border-b border-border pb-2">
                <span className="text-muted-foreground">{t('trends.consumptionEffect')}</span>
                <span className="font-medium tabular-nums">
                  {decomp.consumption_change_tco2e >= 0 ? '+' : ''}
                  {formatTCO2e(decomp.consumption_change_tco2e, 2)}
                </span>
              </div>
              <div className="flex items-center justify-between border-b border-border pb-2">
                <span className="text-muted-foreground">{t('trends.factorEffect')}</span>
                <span className="font-medium tabular-nums">
                  {decomp.factor_update_tco2e >= 0 ? '+' : ''}
                  {formatTCO2e(decomp.factor_update_tco2e, 2)}
                </span>
              </div>
              <div className="flex items-center justify-between pt-1 font-semibold">
                <span>{decomp.to_period}</span>
                <span className="tabular-nums">{formatTCO2e(decomp.current_tco2e, 2)}</span>
              </div>
              {decomp.notes ? (
                <p className="text-xs text-muted-foreground leading-relaxed pt-1">{decomp.notes}</p>
              ) : null}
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
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t('common.period')}</TableHead>
                  <TableHead>Series</TableHead>
                  <TableHead className="hidden md:table-cell text-right">Scope 1</TableHead>
                  <TableHead className="hidden md:table-cell text-right">Scope 2</TableHead>
                  <TableHead className="hidden md:table-cell text-right">Scope 3</TableHead>
                  <TableHead className="text-right">Total (tCO₂e)</TableHead>
                  <TableHead className="text-right">{t('overview.intensity')}</TableHead>
                  <TableHead>{t('common.status')}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {series.map((row) => (
                  <TableRow key={`${row.month_key}-${row.is_projected ? 'proj' : 'meas'}`}>
                    <TableCell className="font-medium">{row.period_label}</TableCell>
                    <TableCell>
                      <StatusBadge status={row.is_projected ? 'projected' : 'measured'} />
                    </TableCell>
                    <TableCell className="hidden md:table-cell text-right tabular-nums text-muted-foreground">
                      {row.is_projected ? '—' : formatNumberIN(row.scope1_tco2e, 2)}
                    </TableCell>
                    <TableCell className="hidden md:table-cell text-right tabular-nums text-muted-foreground">
                      {row.is_projected ? '—' : formatNumberIN(row.scope2_tco2e, 2)}
                    </TableCell>
                    <TableCell className="hidden md:table-cell text-right tabular-nums text-muted-foreground">
                      {row.is_projected ? '—' : formatNumberIN(row.scope3_tco2e, 2)}
                    </TableCell>
                    <TableCell className="text-right font-semibold tabular-nums">
                      {formatNumberIN(row.total_tco2e, 2)}
                    </TableCell>
                    <TableCell className="text-right tabular-nums">
                      {row.intensity_per_unit !== null && row.production_unit
                        ? `${formatNumberIN(row.intensity_per_unit, 4)} / ${row.production_unit}`
                        : '—'}
                    </TableCell>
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
          </CardContent>
        </Card>
      ) : null}
    </div>
  )
}
