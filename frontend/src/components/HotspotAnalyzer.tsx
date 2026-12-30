import React, { useMemo, useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import {
  AlertCircle,
  ArrowUpRight,
  BarChart3,
  ExternalLink,
  Info,
  Table as TableIcon,
  TrendingUp,
} from 'lucide-react'
import type { AuditResult } from '@/types/audit'
import type { LedgerCalculation } from '@/types/platform'
import { useI18n } from '@/lib/i18n'
import { formatNumberIN, formatPercent, formatTCO2e } from '@/lib/utils'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { StatusBadge } from '@/components/ui/status-badge'
import { EmptyState } from '@/components/ui/empty-state'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'

export interface HotspotAnalyzerProps {
  auditResult?: AuditResult | null
  ledgerCalc?: LedgerCalculation | null
  onOpenSolutions?: () => void
  onDrilldown?: (recordId: string) => void
}

interface NormalizedHotspotItem {
  id: string
  name: string
  shortName: string
  category: string
  scope: 1 | 2 | 3 | null
  scope1T: number
  scope2T: number
  scope3T: number
  totalT: number
  totalKg: number
  sharePct: number
  cumulativePct: number
  isHotspot: boolean
  isLedgerRecord: boolean
  issuer?: string | null
  docNumber?: string | null
  lineNumber?: number | null
  quantity?: number | null
  unit?: string | null
  normalisedQty?: number | null
  normalisedUnit?: string | null
  factorCode?: string | null
  factorValue?: number | null
  factorUnit?: string | null
  factorVersion?: string | null
  isIllustrative?: boolean
  formula?: string | null
  status?: string | null
}

function truncateLabel(name: string, maxLen = 22): string {
  const cleaned = name.trim()
  if (cleaned.length <= maxLen) return cleaned
  return `${cleaned.slice(0, maxLen - 1)}…`
}

export const HotspotAnalyzer: React.FC<HotspotAnalyzerProps> = ({
  auditResult,
  ledgerCalc,
  onOpenSolutions,
  onDrilldown,
}) => {
  const { t } = useI18n()
  const [chartMode, setChartMode] = useState<'horizontal' | 'pareto'>('horizontal')
  const [selectedItem, setSelectedItem] = useState<NormalizedHotspotItem | null>(null)

  const items = useMemo<NormalizedHotspotItem[]>(() => {
    if (ledgerCalc && ledgerCalc.inclusions && ledgerCalc.inclusions.length > 0) {
      const sorted = [...ledgerCalc.inclusions].sort((a, b) => b.co2e_tonnes - a.co2e_tonnes)
      const total = sorted.reduce((acc, row) => acc + Math.max(0, row.co2e_tonnes), 0) || ledgerCalc.total_tco2e || 0
      let runningPct = 0
      return sorted.map((row, idx) => {
        const share = total > 0 ? (row.co2e_tonnes / total) * 100 : 0
        runningPct = Math.min(100, runningPct + share)
        const isHotspot = idx === 0 || runningPct - share < 80
        const computedFormula =
          row.formula ||
          (row.normalised_quantity !== null && row.factor_value !== null
            ? `${formatNumberIN(row.normalised_quantity, 2)} ${row.normalised_unit || ''} × ${row.factor_value} ${row.factor_unit || ''} ÷ 1,000`
            : null)
        return {
          id: row.record_id,
          name: row.activity_name,
          shortName: truncateLabel(row.activity_name),
          category: row.record_kind.replace(/_/g, ' '),
          scope: row.scope,
          scope1T: row.scope === 1 ? row.co2e_tonnes : 0,
          scope2T: row.scope === 2 ? row.co2e_tonnes : 0,
          scope3T: row.scope === 3 ? row.co2e_tonnes : 0,
          totalT: row.co2e_tonnes,
          totalKg: row.co2e_kg,
          sharePct: row.share_pct ?? Math.round(share * 10) / 10,
          cumulativePct: Math.round(runningPct * 10) / 10,
          isHotspot,
          isLedgerRecord: true,
          issuer: row.issuer,
          docNumber: row.doc_number,
          lineNumber: row.line_number,
          quantity: row.quantity,
          unit: row.unit,
          normalisedQty: row.normalised_quantity,
          normalisedUnit: row.normalised_unit,
          factorCode: row.factor_code,
          factorValue: row.factor_value,
          factorUnit: row.factor_unit,
          factorVersion: row.factor_version_tag,
          isIllustrative: row.is_illustrative,
          formula: computedFormula,
          status: row.status,
        }
      })
    }

    if (auditResult && auditResult.stage_breakdowns && auditResult.stage_breakdowns.length > 0) {
      const sorted = [...auditResult.stage_breakdowns].sort(
        (a, b) => b.total_co2e_kg - a.total_co2e_kg
      )
      let runningPct = 0
      const totalKg = sorted.reduce((acc, s) => acc + Math.max(0, s.total_co2e_kg), 0)
      return sorted.map((stage, idx) => {
        const share =
          Number.isFinite(stage.percentage_of_total) && stage.percentage_of_total > 0
            ? stage.percentage_of_total
            : totalKg > 0
              ? (stage.total_co2e_kg / totalKg) * 100
              : 0
        runningPct = Math.min(100, runningPct + share)
        const isHotspot = stage.is_pareto_hotspot || idx === 0
        return {
          id: stage.stage_id,
          name: stage.stage_name,
          shortName: truncateLabel(stage.stage_name),
          category: stage.category,
          scope: null,
          scope1T: stage.scope1_co2e_kg / 1000,
          scope2T: stage.scope2_co2e_kg / 1000,
          scope3T: stage.scope3_co2e_kg / 1000,
          totalT: stage.total_co2e_kg / 1000,
          totalKg: stage.total_co2e_kg,
          sharePct: Math.round(share * 10) / 10,
          cumulativePct: Math.round(
            (stage.cumulative_percentage > 0 ? stage.cumulative_percentage : runningPct) * 10
          ) / 10,
          isHotspot,
          isLedgerRecord: false,
          factorVersion: auditResult.factor_versions?.join(', ') || null,
          isIllustrative: auditResult.is_illustrative,
          formula: `qty × factor ÷ 1,000 = ${formatNumberIN(stage.total_co2e_kg / 1000, 2)} tCO₂e`,
          status: stage.leak_severity,
        }
      })
    }

    return []
  }, [ledgerCalc, auditResult])

  const isIllustrative = Boolean(ledgerCalc?.is_illustrative || auditResult?.is_illustrative)
  const hotspotCount = items.filter((i) => i.isHotspot).length
  const totalTonnes = items.reduce((acc, i) => acc + i.totalT, 0)
  const chartHeight = Math.max(260, items.length * 46 + 64)

  if (items.length === 0) {
    return (
      <EmptyState
        icon={<BarChart3 className="h-5 w-5" aria-hidden="true" />}
        title={t('hotspots.title')}
        description={t('overview.emptyDescription')}
      />
    )
  }

  return (
    <div className="space-y-5">
      <Card>
        <CardHeader className="pb-3">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <CardTitle className="text-lg">{t('hotspots.title')}</CardTitle>
                <Badge variant="outline" className="tabular-nums">
                  {hotspotCount} {hotspotCount === 1 ? t('hotspots.hotspotLabel') : t('hotspots.hotspotLabelPlural')}
                </Badge>
                {isIllustrative ? <StatusBadge status="illustrative" /> : null}
              </div>
              <CardDescription>{t('hotspots.subtitle')}</CardDescription>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div
                className="inline-flex rounded-lg border border-border bg-muted p-0.5"
                role="group"
                aria-label={t('hotspots.title')}
              >
                <button
                  type="button"
                  onClick={() => setChartMode('horizontal')}
                  className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                    chartMode === 'horizontal'
                      ? 'bg-card text-foreground shadow-sm'
                      : 'text-muted-foreground hover:text-foreground'
                  }`}
                >
                  <BarChart3 className="h-3.5 w-3.5" aria-hidden="true" />
                  {t('hotspots.chartView')}
                </button>
                <button
                  type="button"
                  onClick={() => setChartMode('pareto')}
                  className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                    chartMode === 'pareto'
                      ? 'bg-card text-foreground shadow-sm'
                      : 'text-muted-foreground hover:text-foreground'
                  }`}
                >
                  <TrendingUp className="h-3.5 w-3.5" aria-hidden="true" />
                  {t('hotspots.paretoCurve')}
                </button>
              </div>

              {onOpenSolutions ? (
                <Button size="sm" variant="outline" onClick={onOpenSolutions}>
                  {t('nav.upgrades')}
                  <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Button>
              ) : null}
            </div>
          </div>
        </CardHeader>

        <CardContent className="space-y-4">
          {/* Semantic Chart Legend */}
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-muted-foreground">
            <span className="inline-flex items-center gap-1.5">
              <span
                className="h-2.5 w-2.5 rounded-sm"
                style={{ backgroundColor: 'hsl(var(--chart-4))' }}
                aria-hidden="true"
              />
              {t('overview.scope1')}
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span
                className="h-2.5 w-2.5 rounded-sm"
                style={{ backgroundColor: 'hsl(var(--chart-1))' }}
                aria-hidden="true"
              />
              {t('overview.scope2')}
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span
                className="h-2.5 w-2.5 rounded-sm"
                style={{ backgroundColor: 'hsl(var(--chart-2))' }}
                aria-hidden="true"
              />
              {t('overview.scope3')}
            </span>
            {chartMode === 'pareto' ? (
              <span className="inline-flex items-center gap-1.5 font-medium text-foreground">
                <span
                  className="h-0.5 w-4 rounded-full"
                  style={{ backgroundColor: 'hsl(var(--chart-3))' }}
                  aria-hidden="true"
                />
                {t('hotspots.paretoCurve')} (%)
              </span>
            ) : null}
          </div>

          <figure
            aria-label={`${t('hotspots.title')} — ${formatTCO2e(totalTonnes, 2)}`}
            className="w-full"
          >
            <div style={{ height: chartMode === 'horizontal' ? chartHeight : 340 }} className="w-full">
              <ResponsiveContainer width="100%" height="100%">
                {chartMode === 'horizontal' ? (
                  <BarChart
                    data={items}
                    layout="vertical"
                    margin={{ top: 8, right: 24, left: 12, bottom: 8 }}
                  >
                    <CartesianGrid stroke="hsl(var(--border))" strokeDasharray="3 3" horizontal={false} />
                    <XAxis
                      type="number"
                      tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 12 }}
                      tickLine={false}
                      axisLine={{ stroke: 'hsl(var(--border))' }}
                      unit=" t"
                    />
                    <YAxis
                      type="category"
                      dataKey="shortName"
                      width={150}
                      tick={{ fill: 'hsl(var(--foreground))', fontSize: 12 }}
                      tickLine={false}
                      axisLine={false}
                    />
                    <Tooltip
                      cursor={{ fill: 'hsl(var(--muted))', opacity: 0.45 }}
                      content={({ active, payload }) => {
                        if (!active || !payload?.length) return null
                        const d = payload[0].payload as NormalizedHotspotItem
                        return (
                          <div className="rounded-lg border border-border bg-popover p-3 text-xs text-popover-foreground shadow-md space-y-1">
                            <p className="font-semibold text-foreground">{d.name}</p>
                            <p className="tabular-nums text-muted-foreground">
                              {formatTCO2e(d.totalT, 2)} ({formatPercent(d.sharePct, 1)})
                            </p>
                            <p className="text-[11px] text-muted-foreground">
                              {t('overview.drilldownHint')}
                            </p>
                          </div>
                        )
                      }}
                    />
                    <Bar
                      dataKey="scope1T"
                      stackId="em"
                      name={t('overview.scope1')}
                      fill="hsl(var(--chart-4))"
                      radius={[0, 0, 0, 0]}
                      maxBarSize={28}
                      onClick={(data) => {
                        if (data?.payload) setSelectedItem(data.payload as NormalizedHotspotItem)
                      }}
                      className="cursor-pointer"
                    />
                    <Bar
                      dataKey="scope2T"
                      stackId="em"
                      name={t('overview.scope2')}
                      fill="hsl(var(--chart-1))"
                      radius={[0, 0, 0, 0]}
                      maxBarSize={28}
                      onClick={(data) => {
                        if (data?.payload) setSelectedItem(data.payload as NormalizedHotspotItem)
                      }}
                      className="cursor-pointer"
                    />
                    <Bar
                      dataKey="scope3T"
                      stackId="em"
                      name={t('overview.scope3')}
                      fill="hsl(var(--chart-2))"
                      radius={[0, 4, 4, 0]}
                      maxBarSize={28}
                      onClick={(data) => {
                        if (data?.payload) setSelectedItem(data.payload as NormalizedHotspotItem)
                      }}
                      className="cursor-pointer"
                    />
                  </BarChart>
                ) : (
                  <ComposedChart
                    data={items}
                    margin={{ top: 12, right: 20, left: 4, bottom: 48 }}
                  >
                    <CartesianGrid stroke="hsl(var(--border))" strokeDasharray="3 3" vertical={false} />
                    <XAxis
                      dataKey="shortName"
                      tick={{ fill: 'hsl(var(--foreground))', fontSize: 11 }}
                      tickLine={false}
                      interval={0}
                      angle={-22}
                      textAnchor="end"
                      height={60}
                    />
                    <YAxis
                      yAxisId="left"
                      tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }}
                      tickLine={false}
                      axisLine={false}
                      unit=" t"
                    />
                    <YAxis
                      yAxisId="right"
                      orientation="right"
                      domain={[0, 100]}
                      tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }}
                      tickLine={false}
                      axisLine={false}
                      unit="%"
                    />
                    <Tooltip
                      content={({ active, payload }) => {
                        if (!active || !payload?.length) return null
                        const d = payload[0].payload as NormalizedHotspotItem
                        return (
                          <div className="rounded-lg border border-border bg-popover p-3 text-xs text-popover-foreground shadow-md space-y-1">
                            <p className="font-semibold text-foreground">{d.name}</p>
                            <p className="tabular-nums">
                              {formatTCO2e(d.totalT, 2)} · {formatPercent(d.sharePct, 1)}
                            </p>
                            <p className="tabular-nums text-muted-foreground">
                              {t('hotspots.paretoCurve')}: {formatPercent(d.cumulativePct, 1)}
                            </p>
                          </div>
                        )
                      }}
                    />
                    <ReferenceLine
                      yAxisId="right"
                      y={80}
                      stroke="hsl(var(--destructive))"
                      strokeDasharray="4 4"
                      label={{
                        value: '80%',
                        position: 'insideTopRight',
                        fill: 'hsl(var(--destructive))',
                        fontSize: 11,
                      }}
                    />
                    <Bar
                      yAxisId="left"
                      dataKey="scope1T"
                      stackId="em"
                      fill="hsl(var(--chart-4))"
                      maxBarSize={44}
                      onClick={(data) => {
                        if (data?.payload) setSelectedItem(data.payload as NormalizedHotspotItem)
                      }}
                      className="cursor-pointer"
                    />
                    <Bar
                      yAxisId="left"
                      dataKey="scope2T"
                      stackId="em"
                      fill="hsl(var(--chart-1))"
                      maxBarSize={44}
                      onClick={(data) => {
                        if (data?.payload) setSelectedItem(data.payload as NormalizedHotspotItem)
                      }}
                      className="cursor-pointer"
                    />
                    <Bar
                      yAxisId="left"
                      dataKey="scope3T"
                      stackId="em"
                      fill="hsl(var(--chart-2))"
                      radius={[4, 4, 0, 0]}
                      maxBarSize={44}
                      onClick={(data) => {
                        if (data?.payload) setSelectedItem(data.payload as NormalizedHotspotItem)
                      }}
                      className="cursor-pointer"
                    />
                    <Line
                      yAxisId="right"
                      type="monotone"
                      dataKey="cumulativePct"
                      stroke="hsl(var(--chart-3))"
                      strokeWidth={2}
                      dot={{ r: 3.5, fill: 'hsl(var(--chart-3))' }}
                    />
                  </ComposedChart>
                )}
              </ResponsiveContainer>
            </div>
            <figcaption className="mt-2 flex items-center gap-1.5 text-xs text-muted-foreground">
              <Info className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>{t('overview.drilldownHint')}</span>
            </figcaption>
          </figure>
        </CardContent>
      </Card>

      {/* Accessible Contribution Table (always paired with chart) */}
      <Card>
        <CardHeader className="pb-2">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <TableIcon className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
              <CardTitle className="text-base">{t('overview.rankedSources')}</CardTitle>
            </div>
            <span className="text-xs font-medium text-muted-foreground tabular-nums">
              {formatTCO2e(totalTonnes, 2)}
            </span>
          </div>
        </CardHeader>
        <CardContent className="pt-2">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>{t('ledger.activityName')}</TableHead>
                <TableHead className="hidden md:table-cell">{t('common.status')}</TableHead>
                <TableHead className="hidden lg:table-cell text-right">Scope 1</TableHead>
                <TableHead className="hidden lg:table-cell text-right">Scope 2</TableHead>
                <TableHead className="hidden lg:table-cell text-right">Scope 3</TableHead>
                <TableHead className="text-right">tCO₂e</TableHead>
                <TableHead className="text-right">Share</TableHead>
                <TableHead className="hidden sm:table-cell text-right">
                  {t('hotspots.paretoCurve')}
                </TableHead>
                <TableHead className="text-right">{t('common.actions')}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {items.map((item) => (
                <TableRow
                  key={item.id}
                  onClick={() => setSelectedItem(item)}
                  className="cursor-pointer"
                >
                  <TableCell>
                    <div className="font-medium text-foreground">{item.name}</div>
                    <div className="text-xs text-muted-foreground capitalize">
                      {item.category}
                      {item.docNumber ? ` · ${item.docNumber}` : ''}
                      {item.factorVersion ? ` · ${item.factorVersion}` : ''}
                    </div>
                  </TableCell>
                  <TableCell className="hidden md:table-cell">
                    {item.isHotspot ? (
                      <Badge variant="warning" className="gap-1">
                        <AlertCircle className="h-3 w-3" aria-hidden="true" />
                        {t('hotspots.hotspotLabel')}
                      </Badge>
                    ) : (
                      <Badge variant="muted">{t('common.normal', undefined, 'Standard')}</Badge>
                    )}
                  </TableCell>
                  <TableCell className="hidden lg:table-cell text-right tabular-nums text-muted-foreground">
                    {formatNumberIN(item.scope1T, 2)}
                  </TableCell>
                  <TableCell className="hidden lg:table-cell text-right tabular-nums text-muted-foreground">
                    {formatNumberIN(item.scope2T, 2)}
                  </TableCell>
                  <TableCell className="hidden lg:table-cell text-right tabular-nums text-muted-foreground">
                    {formatNumberIN(item.scope3T, 2)}
                  </TableCell>
                  <TableCell className="text-right font-semibold tabular-nums">
                    {formatNumberIN(item.totalT, 2)}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">
                    {formatPercent(item.sharePct, 1)}
                  </TableCell>
                  <TableCell className="hidden sm:table-cell text-right tabular-nums text-muted-foreground">
                    {formatPercent(item.cumulativePct, 1)}
                  </TableCell>
                  <TableCell className="text-right">
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={(e) => {
                        e.stopPropagation()
                        setSelectedItem(item)
                      }}
                    >
                      {t('common.viewDetails')}
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {/* Drill-down Calculation Breakdown Sheet */}
      <Sheet open={Boolean(selectedItem)} onOpenChange={(open) => !open && setSelectedItem(null)}>
        <SheetContent side="right" className="w-full sm:max-w-md overflow-y-auto">
          {selectedItem ? (
            <div className="space-y-5">
              <SheetHeader>
                <div className="flex flex-wrap items-center gap-2 mb-1">
                  <Badge variant="outline" className="capitalize">
                    {selectedItem.category}
                  </Badge>
                  {selectedItem.scope ? <Badge variant="muted">Scope {selectedItem.scope}</Badge> : null}
                  {selectedItem.isIllustrative ? <StatusBadge status="illustrative" /> : null}
                </div>
                <SheetTitle>{selectedItem.name}</SheetTitle>
                <SheetDescription>{t('hotspots.drilldownTitle')}</SheetDescription>
              </SheetHeader>

              <div className="rounded-lg border border-border bg-muted/40 p-4 space-y-1">
                <span className="text-xs font-medium text-muted-foreground uppercase tracking-wide">
                  {t('overview.totalEmissions')}
                </span>
                <p className="text-2xl font-bold tabular-nums text-foreground">
                  {formatTCO2e(selectedItem.totalT, 2)}
                </p>
                <p className="text-xs text-muted-foreground tabular-nums">
                  {formatNumberIN(selectedItem.totalKg, 2)} kg CO₂e · {formatPercent(selectedItem.sharePct, 1)}
                </p>
              </div>

              <div className="space-y-3 text-sm">
                <div className="border-b border-border pb-3">
                  <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground mb-1.5">
                    {t('ledger.formula')}
                  </h4>
                  <p className="font-mono text-xs rounded-md border border-border bg-background p-2.5 text-foreground break-words tabular-nums">
                    {selectedItem.formula || 'qty × factor ÷ 1,000'}
                  </p>
                </div>

                {(selectedItem.quantity !== undefined || selectedItem.normalisedQty !== undefined) ? (
                  <div className="grid grid-cols-2 gap-3 border-b border-border pb-3">
                    <div>
                      <span className="text-xs text-muted-foreground block">
                        {t('common.quantity')}
                      </span>
                      <span className="font-medium tabular-nums">
                        {selectedItem.quantity !== null && selectedItem.quantity !== undefined
                          ? `${formatNumberIN(selectedItem.quantity, 2)} ${selectedItem.unit || ''}`
                          : '—'}
                      </span>
                    </div>
                    <div>
                      <span className="text-xs text-muted-foreground block">Normalised</span>
                      <span className="font-medium tabular-nums">
                        {selectedItem.normalisedQty !== null && selectedItem.normalisedQty !== undefined
                          ? `${formatNumberIN(selectedItem.normalisedQty, 2)} ${selectedItem.normalisedUnit || ''}`
                          : '—'}
                      </span>
                    </div>
                  </div>
                ) : null}

                <div className="border-b border-border pb-3 space-y-1.5">
                  <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                    {t('ledger.factorVersion')}
                  </h4>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium text-foreground">
                      {selectedItem.factorVersion || t('app.notAvailable')}
                    </span>
                    {selectedItem.isIllustrative ? (
                      <Badge variant="warning">{t('statuses.illustrative')}</Badge>
                    ) : null}
                  </div>
                  {selectedItem.factorValue !== null && selectedItem.factorValue !== undefined ? (
                    <p className="text-xs text-muted-foreground tabular-nums">
                      {selectedItem.factorCode ? `${selectedItem.factorCode}: ` : ''}
                      {selectedItem.factorValue} {selectedItem.factorUnit || ''}
                    </p>
                  ) : null}
                </div>

                {selectedItem.isLedgerRecord ? (
                  <div className="border-b border-border pb-3 space-y-1 text-xs">
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground mb-1">
                      {t('common.source')}
                    </h4>
                    <p>
                      <span className="text-muted-foreground">{t('ledger.issuer')}: </span>
                      <span className="font-medium text-foreground">{selectedItem.issuer || '—'}</span>
                    </p>
                    <p>
                      <span className="text-muted-foreground">{t('ledger.docRef')}: </span>
                      <span className="font-medium tabular-nums text-foreground">
                        {selectedItem.docNumber || '—'}
                        {selectedItem.lineNumber ? ` (line ${selectedItem.lineNumber})` : ''}
                      </span>
                    </p>
                  </div>
                ) : null}

                <div className="flex flex-col gap-2 pt-1">
                  {selectedItem.isLedgerRecord && onDrilldown ? (
                    <Button
                      variant="default"
                      size="sm"
                      onClick={() => {
                        const recId = selectedItem.id
                        setSelectedItem(null)
                        onDrilldown(recId)
                      }}
                    >
                      <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                      {t('ledger.lineageTitle')}
                    </Button>
                  ) : null}
                  {onOpenSolutions ? (
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => {
                        setSelectedItem(null)
                        onOpenSolutions()
                      }}
                    >
                      {t('nav.upgrades')}
                      <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                    </Button>
                  ) : null}
                </div>
              </div>
            </div>
          ) : null}
        </SheetContent>
      </Sheet>
    </div>
  )
}
