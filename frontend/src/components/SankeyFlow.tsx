import React, { useMemo, useState } from 'react'
import { ArrowRight, GitFork, Info } from 'lucide-react'
import type { AuditInput, AuditResult } from '@/types/audit'
import type { LedgerCalculation } from '@/types/platform'
import { useI18n } from '@/lib/i18n'
import { formatNumberIN } from '@/lib/utils'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { EmptyState } from '@/components/ui/empty-state'
import { StatusBadge } from '@/components/ui/status-badge'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'

export type FlowUnit = 'tco2e' | 'kwh' | 'kg'

export interface SankeyFlowProps {
  auditResult?: AuditResult | null
  auditInput?: AuditInput | null
  ledgerCalc?: LedgerCalculation | null
  onOpenSolutions?: () => void
}

interface RawLink {
  id: string
  source: string
  sourceLabel: string
  sourceColor: string
  target: string
  targetLabel: string
  targetColor: string
  value: number
  sourceCol: 0 | 1
  targetCol: 1 | 2
  meta?: {
    factorVersion?: string | null
    factorValue?: number | null
    factorUnit?: string | null
    isIllustrative?: boolean
    detail?: string | null
  }
}

interface LayoutNode {
  id: string
  label: string
  col: 0 | 1 | 2
  value: number
  color: string
  x: number
  y: number
  width: number
  height: number
  meta?: RawLink['meta']
}

interface LayoutLink {
  id: string
  source: LayoutNode
  target: LayoutNode
  value: number
  thickness: number
  sy: number
  ty: number
  color: string
  path: string
  meta?: RawLink['meta']
}

const SVG_WIDTH = 920
const SVG_HEIGHT = 420
const NODE_WIDTH = 18
const PAD_TOP = 24
const PAD_BOTTOM = 24
const COL_X: [number, number, number] = [175, 451, 727]
const NODE_GAP = 16

function truncate(val: string, max = 22): string {
  const s = val.trim()
  return s.length <= max ? s : `${s.slice(0, max - 1)}…`
}

function buildSankeyLayout(links: RawLink[]): {
  nodes: LayoutNode[]
  layoutLinks: LayoutLink[]
} {
  const validLinks = links.filter((l) => Number.isFinite(l.value) && l.value > 0)
  if (validLinks.length === 0) return { nodes: [], layoutLinks: [] }

  const nodeMap = new Map<
    string,
    { id: string; label: string; col: 0 | 1 | 2; color: string; inVal: number; outVal: number; meta?: RawLink['meta'] }
  >()

  const ensureNode = (
    id: string,
    label: string,
    col: 0 | 1 | 2,
    color: string,
    meta?: RawLink['meta']
  ) => {
    const existing = nodeMap.get(id)
    if (existing) {
      if (!existing.meta && meta) existing.meta = meta
      return existing
    }
    const created = { id, label, col, color, inVal: 0, outVal: 0, meta }
    nodeMap.set(id, created)
    return created
  }

  for (const link of validLinks) {
    const src = ensureNode(link.source, link.sourceLabel, link.sourceCol, link.sourceColor, link.meta)
    const dst = ensureNode(link.target, link.targetLabel, link.targetCol, link.targetColor, link.meta)
    src.outVal += link.value
    dst.inVal += link.value
  }

  const columns: [typeof nodeMap extends Map<string, infer V> ? V[] : never, typeof nodeMap extends Map<string, infer V> ? V[] : never, typeof nodeMap extends Map<string, infer V> ? V[] : never] = [[], [], []]
  for (const n of nodeMap.values()) {
    columns[n.col].push(n)
  }
  columns.forEach((col) => col.sort((a, b) => Math.max(b.inVal, b.outVal) - Math.max(a.inVal, a.outVal)))

  const usableHeight = SVG_HEIGHT - PAD_TOP - PAD_BOTTOM
  let scale = Infinity
  for (const col of columns) {
    if (col.length === 0) continue
    const totalValue = col.reduce((sum, n) => sum + Math.max(n.inVal, n.outVal), 0)
    const gapTotal = Math.max(0, col.length - 1) * NODE_GAP
    const avail = Math.max(80, usableHeight - gapTotal)
    if (totalValue > 0) {
      scale = Math.min(scale, avail / totalValue)
    }
  }
  if (!Number.isFinite(scale) || scale <= 0) scale = 1

  const layoutNodeMap = new Map<string, LayoutNode>()
  columns.forEach((col, colIdx) => {
    const totalH =
      col.reduce((sum, n) => sum + Math.max(6, Math.max(n.inVal, n.outVal) * scale), 0) +
      Math.max(0, col.length - 1) * NODE_GAP
    let currentY = PAD_TOP + Math.max(0, (usableHeight - totalH) / 2)
    for (const n of col) {
      const value = Math.max(n.inVal, n.outVal)
      const height = Math.max(6, value * scale)
      const layoutNode: LayoutNode = {
        id: n.id,
        label: n.label,
        col: colIdx as 0 | 1 | 2,
        value,
        color: n.color,
        x: COL_X[colIdx as 0 | 1 | 2],
        y: currentY,
        width: NODE_WIDTH,
        height,
        meta: n.meta,
      }
      layoutNodeMap.set(n.id, layoutNode)
      currentY += height + NODE_GAP
    }
  })

  const outOffsets = new Map<string, number>()
  const inOffsets = new Map<string, number>()
  const layoutLinks: LayoutLink[] = []

  for (const link of validLinks) {
    const source = layoutNodeMap.get(link.source)
    const target = layoutNodeMap.get(link.target)
    if (!source || !target) continue
    const thickness = Math.max(2, link.value * scale)
    const sOff = outOffsets.get(source.id) ?? 0
    const tOff = inOffsets.get(target.id) ?? 0
    const sy = Math.min(source.y + source.height - thickness / 2, source.y + sOff + thickness / 2)
    const ty = Math.min(target.y + target.height - thickness / 2, target.y + tOff + thickness / 2)
    outOffsets.set(source.id, sOff + thickness)
    inOffsets.set(target.id, tOff + thickness)

    const x0 = source.x + source.width
    const x1 = target.x
    const y0Top = source.y + Math.min(source.height - 1, sOff)
    const y0Bot = Math.min(source.y + source.height, y0Top + thickness)
    const y1Top = target.y + Math.min(target.height - 1, tOff)
    const y1Bot = Math.min(target.y + target.height, y1Top + thickness)
    const cx = (x0 + x1) / 2

    const path = [
      `M ${x0} ${y0Top}`,
      `C ${cx} ${y0Top}, ${cx} ${y1Top}, ${x1} ${y1Top}`,
      `L ${x1} ${y1Bot}`,
      `C ${cx} ${y1Bot}, ${cx} ${y0Bot}, ${x0} ${y0Bot}`,
      'Z',
    ].join(' ')

    layoutLinks.push({
      id: link.id,
      source,
      target,
      value: link.value,
      thickness,
      sy,
      ty,
      color: link.sourceColor,
      path,
      meta: link.meta,
    })
  }

  return { nodes: Array.from(layoutNodeMap.values()), layoutLinks }
}

function normalizeToKg(qty: number | null | undefined, unit: string | null | undefined): number | null {
  if (qty === null || qty === undefined || !Number.isFinite(qty) || qty <= 0) return null
  const u = (unit || '').trim().toLowerCase()
  if (u === 'kg' || u === 'kilogram' || u === 'kilograms') return qty
  if (u === 'g' || u === 'gram' || u === 'grams') return qty / 1000
  if (u === 't' || u === 'tonne' || u === 'tonnes' || u === 'mt') return qty * 1000
  return null
}

function normalizeToKwh(qty: number | null | undefined, unit: string | null | undefined): number | null {
  if (qty === null || qty === undefined || !Number.isFinite(qty) || qty <= 0) return null
  const u = (unit || '').trim().toLowerCase()
  if (u === 'kwh') return qty
  if (u === 'mwh') return qty * 1000
  if (u === 'wh') return qty / 1000
  return null
}

const CHART_COLORS = {
  scope1: 'hsl(var(--chart-4))',
  scope2: 'hsl(var(--chart-1))',
  scope3: 'hsl(var(--chart-2))',
  active: 'hsl(var(--chart-3))',
  neutral: 'hsl(var(--chart-5))',
}

export const SankeyFlow: React.FC<SankeyFlowProps> = ({
  auditResult,
  auditInput,
  ledgerCalc,
  onOpenSolutions,
}) => {
  const { t } = useI18n()
  const [unit, setUnit] = useState<FlowUnit>('tco2e')
  const [activeNodeId, setActiveNodeId] = useState<string | null>(null)
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null)

  const unitLabel = unit === 'tco2e' ? 'tCO₂e' : unit === 'kwh' ? 'kWh' : 'kg'

  const { links, excludedNonUnitCount } = useMemo<{
    links: RawLink[]
    excludedNonUnitCount: number
  }>(() => {
    const out: RawLink[] = []
    let skipped = 0

    if (ledgerCalc && ledgerCalc.inclusions && ledgerCalc.inclusions.length > 0) {
      if (unit === 'tco2e') {
        for (const item of ledgerCalc.inclusions) {
          if (item.co2e_tonnes <= 0) continue
          const scopeKey = item.scope === 1 ? 'src-s1' : item.scope === 2 ? 'src-s2' : 'src-s3'
          const scopeName =
            item.scope === 1
              ? t('overview.scope1')
              : item.scope === 2
                ? t('overview.scope2')
                : t('overview.scope3')
          const scopeColor =
            item.scope === 1
              ? CHART_COLORS.scope1
              : item.scope === 2
                ? CHART_COLORS.scope2
                : CHART_COLORS.scope3
          const midId = `mid-${item.record_id}`
          const meta: RawLink['meta'] = {
            factorVersion: item.factor_version_tag,
            factorValue: item.factor_value,
            factorUnit: item.factor_unit,
            isIllustrative: item.is_illustrative,
            detail: item.formula || null,
          }
          out.push({
            id: `l1-${item.record_id}`,
            source: scopeKey,
            sourceLabel: scopeName,
            sourceColor: scopeColor,
            target: midId,
            targetLabel: item.activity_name,
            targetColor: scopeColor,
            value: item.co2e_tonnes,
            sourceCol: 0,
            targetCol: 1,
            meta,
          })
          out.push({
            id: `l2-${item.record_id}`,
            source: midId,
            sourceLabel: item.activity_name,
            sourceColor: scopeColor,
            target: 'dst-active',
            targetLabel: t('overview.totalEmissions'),
            targetColor: CHART_COLORS.active,
            value: item.co2e_tonnes,
            sourceCol: 1,
            targetCol: 2,
            meta,
          })
        }
        return { links: out, excludedNonUnitCount: 0 }
      }

      if (unit === 'kwh') {
        for (const item of ledgerCalc.inclusions) {
          const kwh = normalizeToKwh(item.normalised_quantity ?? item.quantity, item.normalised_unit ?? item.unit)
          if (kwh === null) {
            skipped += 1
            continue
          }
          const midId = `mid-${item.record_id}`
          const meta: RawLink['meta'] = {
            factorVersion: item.factor_version_tag,
            factorValue: item.factor_value,
            factorUnit: item.factor_unit,
            isIllustrative: item.is_illustrative,
          }
          out.push({
            id: `lk1-${item.record_id}`,
            source: 'src-grid',
            sourceLabel: 'Grid electricity',
            sourceColor: CHART_COLORS.scope2,
            target: midId,
            targetLabel: item.activity_name,
            targetColor: CHART_COLORS.scope2,
            value: kwh,
            sourceCol: 0,
            targetCol: 1,
            meta,
          })
          out.push({
            id: `lk2-${item.record_id}`,
            source: midId,
            sourceLabel: item.activity_name,
            sourceColor: CHART_COLORS.scope2,
            target: 'dst-kwh-total',
            targetLabel: 'Total metered kWh',
            targetColor: CHART_COLORS.active,
            value: kwh,
            sourceCol: 1,
            targetCol: 2,
            meta,
          })
        }
        return { links: out, excludedNonUnitCount: skipped }
      }

      // kg mass-only view (never mixes litres, m3, or kWh!)
      for (const item of ledgerCalc.inclusions) {
        const kg = normalizeToKg(item.normalised_quantity ?? item.quantity, item.normalised_unit ?? item.unit)
        if (kg === null) {
          skipped += 1
          continue
        }
        const srcId =
          item.record_kind === 'waste'
            ? 'src-waste'
            : item.record_kind === 'fuel_consumption' || item.record_kind === 'fuel_purchase'
              ? 'src-fuel-kg'
              : 'src-mat-kg'
        const srcLabel =
          srcId === 'src-waste'
            ? 'Waste (kg)'
            : srcId === 'src-fuel-kg'
              ? 'Solid fuel (kg)'
              : 'Purchased materials (kg)'
        const srcColor =
          srcId === 'src-waste'
            ? CHART_COLORS.neutral
            : srcId === 'src-fuel-kg'
              ? CHART_COLORS.scope1
              : CHART_COLORS.scope3
        const midId = `mid-${item.record_id}`
        const meta: RawLink['meta'] = {
          factorVersion: item.factor_version_tag,
          factorValue: item.factor_value,
          factorUnit: item.factor_unit,
          isIllustrative: item.is_illustrative,
        }
        out.push({
          id: `lm1-${item.record_id}`,
          source: srcId,
          sourceLabel: srcLabel,
          sourceColor: srcColor,
          target: midId,
          targetLabel: item.activity_name,
          targetColor: srcColor,
          value: kg,
          sourceCol: 0,
          targetCol: 1,
          meta,
        })
        out.push({
          id: `lm2-${item.record_id}`,
          source: midId,
          sourceLabel: item.activity_name,
          sourceColor: srcColor,
          target: item.record_kind === 'waste' ? 'dst-waste' : 'dst-inputs-kg',
          targetLabel: item.record_kind === 'waste' ? 'Waste streams (kg)' : 'Active mass inputs (kg)',
          targetColor: item.record_kind === 'waste' ? CHART_COLORS.neutral : CHART_COLORS.active,
          value: kg,
          sourceCol: 1,
          targetCol: 2,
          meta,
        })
      }
      return { links: out, excludedNonUnitCount: skipped }
    }

    // Legacy preset / stage view
    if (auditResult && auditResult.stage_breakdowns.length > 0) {
      const factorLabel = auditResult.factor_versions?.join(', ') || null
      if (unit === 'tco2e') {
        for (const s of auditResult.stage_breakdowns) {
          const midId = `stg-${s.stage_id}`
          const meta: RawLink['meta'] = {
            factorVersion: factorLabel,
            isIllustrative: auditResult.is_illustrative,
          }
          if (s.scope1_co2e_kg > 0) {
            out.push({
              id: `ls1-${s.stage_id}`,
              source: 'src-s1',
              sourceLabel: t('overview.scope1'),
              sourceColor: CHART_COLORS.scope1,
              target: midId,
              targetLabel: s.stage_name,
              targetColor: CHART_COLORS.scope1,
              value: s.scope1_co2e_kg / 1000,
              sourceCol: 0,
              targetCol: 1,
              meta,
            })
          }
          if (s.scope2_co2e_kg > 0) {
            out.push({
              id: `ls2-${s.stage_id}`,
              source: 'src-s2',
              sourceLabel: t('overview.scope2'),
              sourceColor: CHART_COLORS.scope2,
              target: midId,
              targetLabel: s.stage_name,
              targetColor: CHART_COLORS.scope2,
              value: s.scope2_co2e_kg / 1000,
              sourceCol: 0,
              targetCol: 1,
              meta,
            })
          }
          if (s.scope3_co2e_kg > 0) {
            out.push({
              id: `ls3-${s.stage_id}`,
              source: 'src-s3',
              sourceLabel: t('overview.scope3'),
              sourceColor: CHART_COLORS.scope3,
              target: midId,
              targetLabel: s.stage_name,
              targetColor: CHART_COLORS.scope3,
              value: s.scope3_co2e_kg / 1000,
              sourceCol: 0,
              targetCol: 1,
              meta,
            })
          }
          if (s.total_co2e_kg > 0) {
            out.push({
              id: `lout-${s.stage_id}`,
              source: midId,
              sourceLabel: s.stage_name,
              sourceColor: s.is_pareto_hotspot ? CHART_COLORS.scope1 : CHART_COLORS.active,
              target: 'dst-em-total',
              targetLabel: t('overview.totalEmissions'),
              targetColor: CHART_COLORS.active,
              value: s.total_co2e_kg / 1000,
              sourceCol: 1,
              targetCol: 2,
              meta,
            })
          }
        }
        return { links: out, excludedNonUnitCount: 0 }
      }

      if (unit === 'kwh' && auditInput) {
        for (const s of auditInput.stages) {
          if (s.electricity_kwh <= 0) {
            skipped += 1
            continue
          }
          const midId = `stg-${s.id}`
          out.push({
            id: `lsk1-${s.id}`,
            source: 'src-grid',
            sourceLabel: 'Grid electricity',
            sourceColor: CHART_COLORS.scope2,
            target: midId,
            targetLabel: s.name,
            targetColor: CHART_COLORS.scope2,
            value: s.electricity_kwh,
            sourceCol: 0,
            targetCol: 1,
            meta: { factorVersion: factorLabel, isIllustrative: auditResult.is_illustrative },
          })
          out.push({
            id: `lsk2-${s.id}`,
            source: midId,
            sourceLabel: s.name,
            sourceColor: CHART_COLORS.scope2,
            target: 'dst-kwh-total',
            targetLabel: 'Stage electricity (kWh)',
            targetColor: CHART_COLORS.active,
            value: s.electricity_kwh,
            sourceCol: 1,
            targetCol: 2,
          })
        }
        return { links: out, excludedNonUnitCount: skipped }
      }

      if (unit === 'kg' && auditInput) {
        for (const s of auditInput.stages) {
          const midId = `stg-${s.id}`
          const matKg = s.raw_materials.reduce((acc, m) => acc + Math.max(0, m.amount_kg), 0)
          const fuelKg =
            s.fuel_type && s.fuel_type !== 'none'
              ? normalizeToKg(s.fuel_consumption_amount, s.fuel_unit) ?? 0
              : 0
          const wasteKg = s.waste_streams.reduce((acc, w) => acc + Math.max(0, w.amount_kg), 0)
          if (
            s.fuel_type &&
            s.fuel_type !== 'none' &&
            s.fuel_consumption_amount > 0 &&
            normalizeToKg(s.fuel_consumption_amount, s.fuel_unit) === null
          ) {
            skipped += 1
          }
          if (matKg > 0) {
            out.push({
              id: `lsm-${s.id}`,
              source: 'src-mat-kg',
              sourceLabel: 'Raw materials (kg)',
              sourceColor: CHART_COLORS.scope3,
              target: midId,
              targetLabel: s.name,
              targetColor: CHART_COLORS.scope3,
              value: matKg,
              sourceCol: 0,
              targetCol: 1,
            })
          }
          if (fuelKg > 0) {
            out.push({
              id: `lsf-${s.id}`,
              source: 'src-fuel-kg',
              sourceLabel: 'Solid fuel (kg)',
              sourceColor: CHART_COLORS.scope1,
              target: midId,
              targetLabel: s.name,
              targetColor: CHART_COLORS.scope1,
              value: fuelKg,
              sourceCol: 0,
              targetCol: 1,
            })
          }
          const outProductKg = Math.max(0, s.monthly_production_output_kg)
          if (outProductKg > 0 && (matKg > 0 || fuelKg > 0)) {
            out.push({
              id: `lsp-${s.id}`,
              source: midId,
              sourceLabel: s.name,
              sourceColor: CHART_COLORS.active,
              target: 'dst-product-kg',
              targetLabel: 'Finished output (kg)',
              targetColor: CHART_COLORS.active,
              value: outProductKg,
              sourceCol: 1,
              targetCol: 2,
            })
          }
          if (wasteKg > 0) {
            out.push({
              id: `lsw-${s.id}`,
              source: midId,
              sourceLabel: s.name,
              sourceColor: CHART_COLORS.neutral,
              target: 'dst-waste',
              targetLabel: 'Waste streams (kg)',
              targetColor: CHART_COLORS.neutral,
              value: wasteKg,
              sourceCol: 1,
              targetCol: 2,
            })
          }
        }
        return { links: out, excludedNonUnitCount: skipped }
      }
    }

    return { links: out, excludedNonUnitCount: 0 }
  }, [ledgerCalc, auditResult, auditInput, unit, t])

  const { nodes, layoutLinks } = useMemo(() => buildSankeyLayout(links), [links])
  const highlightId = activeNodeId ?? selectedNodeId

  const selectedNode = useMemo(
    () => nodes.find((n) => n.id === selectedNodeId) ?? null,
    [nodes, selectedNodeId]
  )

  const factorSummary: Array<{
    version_tag: string
    code?: string
    is_illustrative?: boolean
  }> = useMemo(() => {
    if (ledgerCalc?.factor_versions_used?.length) {
      return ledgerCalc.factor_versions_used
    }
    if (auditResult?.factor_versions?.length) {
      return auditResult.factor_versions.map((tag) => ({
        version_tag: tag,
        is_illustrative: auditResult.is_illustrative,
      }))
    }
    return []
  }, [ledgerCalc, auditResult])

  const formatVal = (val: number) => `${formatNumberIN(val, unit === 'tco2e' ? 2 : 0)} ${unitLabel}`

  return (
    <div className="space-y-5">
      <Card>
        <CardHeader className="pb-3">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <CardTitle className="flex items-center gap-2 text-lg">
                  <GitFork className="h-4 w-4 text-primary" aria-hidden="true" />
                  {t('flow.title')}
                </CardTitle>
                <Badge variant="outline" className="tabular-nums">
                  {unitLabel}
                </Badge>
                {ledgerCalc?.is_illustrative || auditResult?.is_illustrative ? (
                  <StatusBadge status="illustrative" />
                ) : null}
              </div>
              <CardDescription>{t('flow.subtitle')}</CardDescription>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div
                className="inline-flex rounded-lg border border-border bg-muted p-0.5"
                role="tablist"
                aria-label={t('common.unit')}
              >
                {(['tco2e', 'kwh', 'kg'] as FlowUnit[]).map((u) => (
                  <button
                    key={u}
                    type="button"
                    role="tab"
                    aria-selected={unit === u}
                    onClick={() => {
                      setUnit(u)
                      setActiveNodeId(null)
                      setSelectedNodeId(null)
                    }}
                    className={`rounded-md px-3 py-1 text-xs font-medium transition-colors ${
                      unit === u
                        ? 'bg-card text-foreground shadow-sm'
                        : 'text-muted-foreground hover:text-foreground'
                    }`}
                  >
                    {u === 'tco2e'
                      ? t('flow.unitTco2e')
                      : u === 'kwh'
                        ? t('flow.unitKwh')
                        : t('flow.unitKg')}
                  </button>
                ))}
              </div>
              {onOpenSolutions ? (
                <Button size="sm" variant="outline" onClick={onOpenSolutions}>
                  {t('nav.upgrades')}
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Button>
              ) : null}
            </div>
          </div>
        </CardHeader>

        <CardContent className="space-y-4">
          <div className="flex items-start gap-2 rounded-lg border border-border bg-muted/40 px-3 py-2 text-xs text-muted-foreground">
            <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" aria-hidden="true" />
            <span>
              {t('flow.oneUnitRule')}
              {excludedNonUnitCount > 0
                ? ` (${excludedNonUnitCount} records in other units excluded from ${unitLabel} scale.)`
                : ''}
            </span>
          </div>

          {layoutLinks.length === 0 ? (
            <EmptyState
              icon={<GitFork className="h-5 w-5" aria-hidden="true" />}
              title={`No ${unitLabel} flow data`}
              description={`No active records or process stages contain values convertible to ${unitLabel} for this view. Switch units above or add records in the ledger.`}
            />
          ) : (
            <>
              {/* Desktop / Tablet Responsive True SVG Sankey */}
              <div className="hidden md:block rounded-xl border border-border bg-card p-3 overflow-x-auto">
                <svg
                  viewBox={`0 0 ${SVG_WIDTH} ${SVG_HEIGHT}`}
                  className="w-full h-auto max-h-[460px]"
                  role="img"
                  aria-label={`${t('flow.title')} (${unitLabel})`}
                >
                  <title>{`${t('flow.title')} — ${unitLabel}`}</title>
                  {/* Column Headers */}
                  <text
                    x={COL_X[0] + NODE_WIDTH / 2}
                    y={14}
                    textAnchor="middle"
                    fill="hsl(var(--muted-foreground))"
                    fontSize={11}
                    fontWeight={600}
                  >
                    1. Sources ({unitLabel})
                  </text>
                  <text
                    x={COL_X[1] + NODE_WIDTH / 2}
                    y={14}
                    textAnchor="middle"
                    fill="hsl(var(--muted-foreground))"
                    fontSize={11}
                    fontWeight={600}
                  >
                    2. Records / Stages ({unitLabel})
                  </text>
                  <text
                    x={COL_X[2] + NODE_WIDTH / 2}
                    y={14}
                    textAnchor="middle"
                    fill="hsl(var(--muted-foreground))"
                    fontSize={11}
                    fontWeight={600}
                  >
                    3. Totals ({unitLabel})
                  </text>

                  {/* Bezier Ribbons */}
                  <g>
                    {layoutLinks.map((link) => {
                      const isConnected =
                        !highlightId ||
                        link.source.id === highlightId ||
                        link.target.id === highlightId
                      return (
                        <path
                          key={link.id}
                          d={link.path}
                          fill={link.color}
                          fillOpacity={isConnected ? (highlightId ? 0.55 : 0.28) : 0.06}
                          stroke={link.color}
                          strokeOpacity={isConnected ? 0.4 : 0.05}
                          strokeWidth={0.5}
                          className="transition-all duration-150 cursor-pointer"
                          onMouseEnter={() => setActiveNodeId(link.source.col === 0 ? link.target.id : link.source.id)}
                          onMouseLeave={() => setActiveNodeId(null)}
                          onClick={() => setSelectedNodeId(link.source.col === 0 ? link.target.id : link.source.id)}
                        >
                          <title>{`${link.source.label} → ${link.target.label}: ${formatVal(link.value)}`}</title>
                        </path>
                      )
                    })}
                  </g>

                  {/* Nodes */}
                  <g>
                    {nodes.map((node) => {
                      const isHighlighted =
                        !highlightId ||
                        node.id === highlightId ||
                        layoutLinks.some(
                          (l) =>
                            (l.source.id === highlightId && l.target.id === node.id) ||
                            (l.target.id === highlightId && l.source.id === node.id)
                        )
                      const labelOnLeft = node.col === 0
                      const labelOnRight = node.col === 2
                      const textX = labelOnLeft
                        ? node.x - 10
                        : labelOnRight
                          ? node.x + node.width + 10
                          : node.x + node.width / 2
                      const textAnchor = labelOnLeft ? 'end' : labelOnRight ? 'start' : 'middle'
                      const labelY = node.col === 1 ? node.y - 4 : node.y + node.height / 2

                      return (
                        <g
                          key={node.id}
                          tabIndex={0}
                          role="button"
                          aria-label={`${node.label}: ${formatVal(node.value)}`}
                          onMouseEnter={() => setActiveNodeId(node.id)}
                          onMouseLeave={() => setActiveNodeId(null)}
                          onFocus={() => setActiveNodeId(node.id)}
                          onBlur={() => setActiveNodeId(null)}
                          onClick={() => setSelectedNodeId(node.id)}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter' || e.key === ' ') {
                              e.preventDefault()
                              setSelectedNodeId(node.id)
                            }
                          }}
                          className="cursor-pointer focus:outline-none"
                          opacity={isHighlighted ? 1 : 0.35}
                        >
                          <rect
                            x={node.x}
                            y={node.y}
                            width={node.width}
                            height={node.height}
                            rx={3}
                            fill={node.color}
                            stroke={selectedNodeId === node.id ? 'hsl(var(--foreground))' : 'hsl(var(--card))'}
                            strokeWidth={selectedNodeId === node.id ? 2 : 1}
                          />
                          {node.col === 1 ? (
                            <text
                              x={textX}
                              y={Math.max(26, labelY)}
                              textAnchor={textAnchor}
                              fill="hsl(var(--foreground))"
                              fontSize={10.5}
                              fontWeight={600}
                            >
                              {truncate(node.label, 24)} · {formatNumberIN(node.value, unit === 'tco2e' ? 2 : 0)}
                            </text>
                          ) : (
                            <>
                              <text
                                x={textX}
                                y={labelY - 3}
                                textAnchor={textAnchor}
                                fill="hsl(var(--foreground))"
                                fontSize={11.5}
                                fontWeight={600}
                              >
                                {truncate(node.label, 22)}
                              </text>
                              <text
                                x={textX}
                                y={labelY + 11}
                                textAnchor={textAnchor}
                                fill="hsl(var(--muted-foreground))"
                                fontSize={10.5}
                                className="tabular-nums"
                              >
                                {formatVal(node.value)}
                              </text>
                            </>
                          )}
                        </g>
                      )
                    })}
                  </g>
                </svg>
              </div>

              {/* Accessible Mobile List Alternative */}
              <div className="md:hidden space-y-2">
                {nodes
                  .filter((n) => n.col === 1)
                  .map((n) => (
                    <button
                      key={n.id}
                      type="button"
                      onClick={() => setSelectedNodeId(n.id)}
                      className={`w-full rounded-lg border p-3 text-left transition-colors ${
                        selectedNodeId === n.id
                          ? 'border-primary bg-accent/40'
                          : 'border-border bg-card hover:bg-muted/40'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2 text-sm">
                        <span className="font-medium text-foreground truncate">{n.label}</span>
                        <span className="font-semibold tabular-nums shrink-0">{formatVal(n.value)}</span>
                      </div>
                      {n.meta?.factorVersion ? (
                        <p className="mt-1 text-xs text-muted-foreground">
                          {t('ledger.factorVersion')}: {n.meta.factorVersion}
                        </p>
                      ) : null}
                    </button>
                  ))}
              </div>

              {/* Node / Factor Drill-down Panel (Zero hardcoded 0.81!) */}
              <div className="rounded-xl border border-border bg-muted/30 p-4 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="text-sm font-semibold text-foreground">
                    {selectedNode
                      ? `${selectedNode.label} — ${formatVal(selectedNode.value)}`
                      : `Factor & conversion basis (${unitLabel})`}
                  </div>
                  {selectedNode?.meta?.isIllustrative ? (
                    <StatusBadge status="illustrative" />
                  ) : null}
                </div>

                {selectedNode?.meta ? (
                  <div className="text-xs text-muted-foreground space-y-1">
                    <p>
                      {t('ledger.factorVersion')}:{' '}
                      <span className="font-medium text-foreground">
                        {selectedNode.meta.factorVersion || t('app.notAvailable')}
                      </span>
                      {selectedNode.meta.factorValue !== null &&
                      selectedNode.meta.factorValue !== undefined
                        ? ` (${selectedNode.meta.factorValue} ${selectedNode.meta.factorUnit || ''})`
                        : ''}
                    </p>
                    {selectedNode.meta.detail ? (
                      <p className="font-mono text-[11px] text-foreground tabular-nums">
                        {selectedNode.meta.detail}
                      </p>
                    ) : null}
                  </div>
                ) : factorSummary.length > 0 ? (
                  <div className="flex flex-wrap gap-2 text-xs">
                    {factorSummary.map((f, idx) => (
                      <Badge key={`${f.version_tag}-${idx}`} variant="outline">
                        {f.version_tag}
                        {f.code ? ` · ${f.code}` : ''}
                        {f.is_illustrative ? ` (${t('statuses.illustrative')})` : ''}
                      </Badge>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-muted-foreground">
                    Select any node above to inspect its exact value and factor version metadata from the backend calculation.
                  </p>
                )}
              </div>

              {/* Accessible Flow Table Alternative */}
              <details className="rounded-lg border border-border bg-card">
                <summary className="cursor-pointer px-4 py-2.5 text-xs font-semibold text-foreground hover:bg-muted/40">
                  Accessible flow table ({layoutLinks.length} links, {unitLabel})
                </summary>
                <div className="border-t border-border p-2">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>From</TableHead>
                        <TableHead>To</TableHead>
                        <TableHead className="text-right">{unitLabel}</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {layoutLinks.map((l) => (
                        <TableRow key={l.id}>
                          <TableCell className="font-medium">{l.source.label}</TableCell>
                          <TableCell>{l.target.label}</TableCell>
                          <TableCell className="text-right tabular-nums">
                            {formatNumberIN(l.value, unit === 'tco2e' ? 2 : 0)}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              </details>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
