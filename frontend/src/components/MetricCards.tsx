import React from 'react'
import type { AuditResult } from '@/types/audit'
import type { EvaluatedUpgradeOption, LedgerCalculation } from '@/types/platform'
import { Card, CardContent } from '@/components/ui/card'
import { StatusBadge } from '@/components/ui/status-badge'
import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  Flame,
  Info,
  Scale,
  Zap,
} from 'lucide-react'
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from '@/components/ui/tooltip'
import { Button } from '@/components/ui/button'
import { formatINR, formatNumberIN, formatPercent, formatTCO2e } from '@/lib/utils'
import { useI18n } from '@/lib/i18n'

export interface MetricCardsProps {
  ledgerCalc?: LedgerCalculation | null
  auditResult?: AuditResult | null
  facilityName?: string
  periodLabel?: string
  reviewIssuesCount?: number
  topAction?: EvaluatedUpgradeOption | null
  onOpenLedger?: () => void
  onOpenUpgrades?: () => void
}

export const MetricCards: React.FC<MetricCardsProps> = ({
  ledgerCalc,
  auditResult,
  facilityName,
  periodLabel,
  reviewIssuesCount,
  topAction,
  onOpenLedger,
  onOpenUpgrades,
}) => {
  const { t, lang } = useI18n()

  // Derive strictly from backend ledger calculation or legacy auditResult (zero hardcoded fallbacks).
  const isLedger = Boolean(ledgerCalc)
  const totalTco2e = ledgerCalc
    ? ledgerCalc.total_tco2e
    : auditResult
      ? auditResult.total_emissions_co2e_tonnes
      : null

  const scope1T = ledgerCalc
    ? ledgerCalc.scope1_tco2e
    : auditResult
      ? auditResult.scope1_total_kg / 1000
      : 0

  const scope2T = ledgerCalc
    ? ledgerCalc.scope2_tco2e
    : auditResult
      ? auditResult.scope2_total_kg / 1000
      : 0

  const scope3T = ledgerCalc
    ? ledgerCalc.scope3_tco2e
    : auditResult
      ? auditResult.scope3_total_kg / 1000
      : 0

  const sumScopes = scope1T + scope2T + scope3T
  const s1Pct = sumScopes > 0 ? (scope1T / sumScopes) * 100 : 0
  const s2Pct = sumScopes > 0 ? (scope2T / sumScopes) * 100 : 0
  const s3Pct = sumScopes > 0 ? (scope3T / sumScopes) * 100 : 0

  const derivedIssuesCount =
    reviewIssuesCount !== undefined
      ? reviewIssuesCount
      : ledgerCalc
        ? (ledgerCalc.conflict_count || 0) +
          (ledgerCalc.missing_value_count || 0) +
          (ledgerCalc.missing_factors?.length || 0) +
          (ledgerCalc.unresolved?.length || 0)
        : 0

  const activeCount = ledgerCalc?.active_record_count ?? auditResult?.stage_breakdowns?.length ?? 0
  const excludedCount = ledgerCalc?.excluded_record_count ?? 0

  // Use authoritative backend kg CO₂e / unit precision (never multiply rounded 4dp tCO₂e * 1000).
  const intensityVal = ledgerCalc
    ? ledgerCalc.intensity_kg_per_unit !== null && ledgerCalc.intensity_kg_per_unit !== undefined
      ? ledgerCalc.intensity_kg_per_unit
      : ledgerCalc.intensity_kg_per_unit_exact !== null && ledgerCalc.intensity_kg_per_unit_exact !== undefined
        ? Number(ledgerCalc.intensity_kg_per_unit_exact)
        : null
    : auditResult
      ? auditResult.emission_intensity_kg_per_unit
      : null

  const intensityExactTooltip = ledgerCalc?.intensity_kg_per_unit_exact
    ? `${ledgerCalc.intensity_kg_per_unit_exact} kg CO₂e / ${ledgerCalc.production_unit || 'unit'}`
    : undefined

  const intensityUnit = ledgerCalc
    ? ledgerCalc.production_unit
      ? `kg CO₂e / ${ledgerCalc.production_unit}`
      : null
    : auditResult
      ? 'kg CO₂e / kg'
      : null

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {/* KPI 1: Total Estimate */}
        <Card>
          <CardContent className="p-5 flex flex-col justify-between h-full space-y-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-medium text-muted-foreground">
                {t('overview.totalEmissions')}
              </span>
              <div className="flex items-center gap-1.5">
                {ledgerCalc?.is_partial ? <StatusBadge status="partial" /> : null}
                <Tooltip>
                  <TooltipTrigger asChild>
                    <button
                      type="button"
                      className="text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-sm"
                      aria-label={t('overview.totalEmissions')}
                    >
                      <Info className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                  </TooltipTrigger>
                  <TooltipContent>
                    {facilityName || periodLabel
                      ? `${facilityName ?? ''} ${periodLabel ? `· ${periodLabel}` : ''}`.trim()
                      : t('overview.subtitle')}
                  </TooltipContent>
                </Tooltip>
              </div>
            </div>

            <div>
              <div className="flex items-baseline gap-1.5">
                <span className="text-2xl sm:text-3xl font-semibold tracking-tight text-foreground tabular-nums">
                  {totalTco2e !== null ? formatNumberIN(totalTco2e, 2) : '—'}
                </span>
                <span className="text-xs font-medium text-muted-foreground">tCO₂e</span>
              </div>

              {/* Scope split bar using semantic chart tokens */}
              <div className="mt-3 space-y-1.5">
                <div className="flex h-2 w-full overflow-hidden rounded-full bg-muted">
                  <div
                    style={{ width: `${s1Pct}%`, backgroundColor: 'hsl(var(--chart-2))' }}
                    title={`${t('overview.scope1')}: ${formatTCO2e(scope1T, 2)}`}
                  />
                  <div
                    style={{ width: `${s2Pct}%`, backgroundColor: 'hsl(var(--chart-1))' }}
                    title={`${t('overview.scope2')}: ${formatTCO2e(scope2T, 2)}`}
                  />
                  <div
                    style={{ width: `${s3Pct}%`, backgroundColor: 'hsl(var(--chart-3))' }}
                    title={`${t('overview.scope3')}: ${formatTCO2e(scope3T, 2)}`}
                  />
                </div>
                <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-0.5 text-[11px] text-muted-foreground tabular-nums">
                  <span>S1 {formatPercent(s1Pct, 0)}</span>
                  <span>S2 {formatPercent(s2Pct, 0)}</span>
                  <span>S3 {formatPercent(s3Pct, 0)}</span>
                </div>
              </div>
            </div>
          </CardContent>
        </Card>

        {/* KPI 2: Scope 1/2/3 breakdown */}
        <Card>
          <CardContent className="p-5 flex flex-col justify-between h-full space-y-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-medium text-muted-foreground">
                {lang === 'hi' ? 'स्कोप विभाजन (tCO₂e)' : 'Scope split (tCO₂e)'}
              </span>
              <div className="flex items-center gap-1 text-muted-foreground">
                <Flame className="h-3.5 w-3.5" aria-hidden="true" />
                <Zap className="h-3.5 w-3.5" aria-hidden="true" />
              </div>
            </div>

            <dl className="space-y-2 text-sm tabular-nums">
              <div className="flex items-center justify-between">
                <dt className="flex items-center gap-2 text-xs text-muted-foreground">
                  <span
                    className="h-2 w-2 rounded-full shrink-0"
                    style={{ backgroundColor: 'hsl(var(--chart-2))' }}
                  />
                  {lang === 'hi' ? 'स्कोप 1 (ईंधन)' : 'Scope 1 (Fuel)'}
                </dt>
                <dd className="font-medium text-foreground">{formatNumberIN(scope1T, 2)}</dd>
              </div>
              <div className="flex items-center justify-between">
                <dt className="flex items-center gap-2 text-xs text-muted-foreground">
                  <span
                    className="h-2 w-2 rounded-full shrink-0"
                    style={{ backgroundColor: 'hsl(var(--chart-1))' }}
                  />
                  {lang === 'hi' ? 'स्कोप 2 (बिजली)' : 'Scope 2 (Power)'}
                </dt>
                <dd className="font-medium text-foreground">{formatNumberIN(scope2T, 2)}</dd>
              </div>
              <div className="flex items-center justify-between">
                <dt className="flex items-center gap-2 text-xs text-muted-foreground">
                  <span
                    className="h-2 w-2 rounded-full shrink-0"
                    style={{ backgroundColor: 'hsl(var(--chart-3))' }}
                  />
                  {lang === 'hi' ? 'स्कोप 3 (सामग्री/अपशिष्ट)' : 'Scope 3 (Materials)'}
                </dt>
                <dd className="font-medium text-foreground">{formatNumberIN(scope3T, 2)}</dd>
              </div>
            </dl>

            <div className="flex items-center justify-between text-[11px] text-muted-foreground pt-1 border-t border-border">
              <span>{t('overview.intensity')}</span>
              <span
                className="tabular-nums font-medium text-foreground"
                title={intensityExactTooltip}
              >
                {intensityVal !== null && Number.isFinite(intensityVal) && intensityUnit
                  ? `${formatNumberIN(intensityVal, 3)} ${intensityUnit}`
                  : '—'}
              </span>
            </div>
          </CardContent>
        </Card>

        {/* KPI 3: Review Issues & Coverage */}
        <Card>
          <CardContent className="p-5 flex flex-col justify-between h-full space-y-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-medium text-muted-foreground">
                {t('overview.reviewIssues')}
              </span>
              {derivedIssuesCount > 0 ? (
                <AlertTriangle className="h-4 w-4 text-warning" aria-hidden="true" />
              ) : (
                <CheckCircle2 className="h-4 w-4 text-success" aria-hidden="true" />
              )}
            </div>

            <div>
              <div className="flex items-baseline gap-2">
                <span className="text-2xl sm:text-3xl font-semibold tracking-tight text-foreground tabular-nums">
                  {formatNumberIN(derivedIssuesCount, 0)}
                </span>
                <StatusBadge
                  status={
                    derivedIssuesCount > 0
                      ? 'needs_review'
                      : isLedger && !ledgerCalc?.is_partial
                        ? 'complete'
                        : 'pending'
                  }
                />
              </div>
              <p className="mt-2 text-xs text-muted-foreground tabular-nums">
                {lang === 'hi'
                  ? `${formatNumberIN(activeCount)} सक्रिय रिकॉर्ड · ${formatNumberIN(excludedCount)} बहिष्कृत`
                  : `${formatNumberIN(activeCount)} active unique · ${formatNumberIN(excludedCount)} excluded`}
              </p>
            </div>

            {onOpenLedger ? (
              <Button
                variant="ghost"
                size="sm"
                className="justify-between px-0 h-7 text-xs text-primary hover:bg-transparent hover:underline"
                onClick={onOpenLedger}
              >
                <span>{t('nav.ledger')}</span>
                <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Button>
            ) : null}
          </CardContent>
        </Card>

        {/* KPI 4: Top Affordable Action */}
        <Card>
          <CardContent className="p-5 flex flex-col justify-between h-full space-y-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-medium text-muted-foreground">
                {t('overview.topAction')}
              </span>
              <Scale className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
            </div>

            {topAction ? (
              <div className="space-y-1.5">
                <p className="text-sm font-semibold text-foreground line-clamp-2">
                  {topAction.option.title}
                </p>
                <div className="grid grid-cols-2 gap-2 text-xs tabular-nums pt-1">
                  <div>
                    <span className="text-muted-foreground block text-[11px]">
                      {t('planning.paybackMonths')}
                    </span>
                    <span className="font-semibold text-foreground">
                      {topAction.simple_payback_months !== null
                        ? `${formatNumberIN(topAction.simple_payback_months, 1)} ${t('planning.months')}`
                        : '—'}
                    </span>
                  </div>
                  <div>
                    <span className="text-muted-foreground block text-[11px]">
                      {t('planning.annualNetSavings')}
                    </span>
                    <span className="font-semibold text-foreground">
                      {formatINR(topAction.annual_net_savings_inr)}
                    </span>
                  </div>
                </div>
              </div>
            ) : (
              <p className="text-xs text-muted-foreground leading-relaxed">
                {t('overview.noAffordableOption')}
              </p>
            )}

            {onOpenUpgrades ? (
              <Button
                variant="ghost"
                size="sm"
                className="justify-between px-0 h-7 text-xs text-primary hover:bg-transparent hover:underline"
                onClick={onOpenUpgrades}
              >
                <span>{t('nav.upgrades')}</span>
                <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Button>
            ) : null}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
