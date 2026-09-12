import React, { useState, useEffect } from 'react'
import type { AuditResult } from '@/types/audit'
import {
  ResponsiveContainer,
  ComposedChart,
  Bar,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  ReferenceLine,
} from 'recharts'
import {
  AlertCircle,
  Target,
  Zap,
  Flame,
  Droplets,
  ArrowUpRight,
  LayoutGrid,
  Table as TableIcon,
} from 'lucide-react'
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'

interface HotspotAnalyzerProps {
  auditResult: AuditResult
  onOpenSolutions?: () => void
}

export const HotspotAnalyzer: React.FC<HotspotAnalyzerProps> = ({
  auditResult,
  onOpenSolutions,
}) => {
  const [viewMode, setViewMode] = useState<'cards' | 'table'>('cards')
  const [isMobile, setIsMobile] = useState<boolean>(() =>
    typeof window !== 'undefined' ? window.innerWidth < 640 : false
  )

  useEffect(() => {
    const handleResize = () => {
      setIsMobile(window.innerWidth < 640)
    }
    window.addEventListener('resize', handleResize)
    return () => window.removeEventListener('resize', handleResize)
  }, [])

  const getShortStageName = (name: string): string => {
    const n = name.trim()
    if (n.toLowerCase().includes('boiler') || n.toLowerCase().includes('steam')) return 'Boiler Steam'
    if (n.toLowerCase().includes('dyeing')) return 'Jet Dyeing'
    if (n.toLowerCase().includes('stenter') || n.toLowerCase().includes('curing')) return 'Stenter'
    if (n.toLowerCase().includes('effluent') || n.toLowerCase().includes('etp')) return 'ETP Plant'
    if (n.toLowerCase().includes('melting') || n.toLowerCase().includes('furnace')) return 'Induction'
    if (n.toLowerCase().includes('mould') || n.toLowerCase().includes('sand')) return 'Moulding'
    if (n.toLowerCase().includes('blast') || n.toLowerCase().includes('fettling')) return 'Shot Blast'
    if (n.toLowerCase().includes('reaction') || n.toLowerCase().includes('synthesis')) return 'Reaction'
    if (n.toLowerCase().includes('solvent') || n.toLowerCase().includes('distill')) return 'Distillation'
    if (n.toLowerCase().includes('pasteur')) return 'Pasteurizer'
    if (n.toLowerCase().includes('homogen')) return 'Homogenizer'
    if (n.toLowerCase().includes('dryer') || n.toLowerCase().includes('evaporat')) return 'Evaporator'
    if (n.toLowerCase().includes('chilling') || n.toLowerCase().includes('hvac')) return 'Chilling'
    if (n.toLowerCase().includes('compressor') || n.toLowerCase().includes('utilit')) return 'Utilities'
    if (n.toLowerCase().includes('storage') || n.toLowerCase().includes('freezer')) return 'Freezers'
    return n.length > 12 ? n.substring(0, 10) + '..' : n
  }

  const chartData = auditResult.stage_breakdowns.map((stage) => ({
    name: getShortStageName(stage.stage_name),
    fullName: stage.stage_name,
    emissionsTonnes: Math.round((stage.total_co2e_kg / 1000) * 100) / 100,
    cumulativePct: stage.cumulative_percentage,
    isHotspot: stage.is_pareto_hotspot,
    severity: stage.leak_severity,
    scope1: Math.round((stage.scope1_co2e_kg / 1000) * 100) / 100,
    scope2: Math.round((stage.scope2_co2e_kg / 1000) * 100) / 100,
    scope3: Math.round((stage.scope3_co2e_kg / 1000) * 100) / 100,
  }))

  const getCategoryIcon = (category: string) => {
    switch (category) {
      case 'thermal':
        return <Flame className="w-4 h-4 text-orange-500" />
      case 'electrical':
        return <Zap className="w-4 h-4 text-amber-500" />
      default:
        return <Droplets className="w-4 h-4 text-blue-500" />
    }
  }

  return (
    <div className="space-y-4 sm:space-y-6">
      {/* Pareto Chart Card */}
      <Card>
        <CardHeader className="p-4 sm:p-6 pb-2">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-xl bg-rose-50 border border-rose-200 flex items-center justify-center text-rose-600 shrink-0">
                <Target className="w-4 h-4" />
              </div>
              <div>
                <CardTitle className="text-base sm:text-lg">
                  Pareto 80/20 Leak-Point Distribution
                </CardTitle>
                <p className="text-[11px] text-slate-400 mt-0.5">
                  Identifies the 20% of equipment cells generating ~80% of factory emissions
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <Badge variant="hotspot" className="text-[11px] gap-1 py-1">
                <AlertCircle className="w-3.5 h-3.5" />
                {auditResult.hotspots.length} Priority Hotspots
              </Badge>
              <div className="flex items-center bg-slate-100 p-0.5 rounded-xl border border-slate-200">
                <button
                  onClick={() => setViewMode('cards')}
                  className={`p-1.5 rounded-lg text-xs transition-all ${
                    viewMode === 'cards'
                      ? 'bg-white shadow-sm text-slate-900'
                      : 'text-slate-400 hover:text-slate-700'
                  }`}
                  title="Card View"
                >
                  <LayoutGrid className="w-3.5 h-3.5" />
                </button>
                <button
                  onClick={() => setViewMode('table')}
                  className={`p-1.5 rounded-lg text-xs transition-all ${
                    viewMode === 'table'
                      ? 'bg-white shadow-sm text-slate-900'
                      : 'text-slate-400 hover:text-slate-700'
                  }`}
                  title="Table View"
                >
                  <TableIcon className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          </div>
        </CardHeader>

        <CardContent className="p-3 sm:p-6 pt-2">
          {/* Responsive HTML Legend */}
          <div className="flex flex-wrap items-center justify-center gap-x-3.5 gap-y-1.5 text-xs mb-3 px-1">
            <div className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-sm bg-[#f97316] shrink-0" />
              <span className="text-[11px] font-medium text-slate-600">Scope 1 Fuel</span>
            </div>
            <div className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-sm bg-[#f59e0b] shrink-0" />
              <span className="text-[11px] font-medium text-slate-600">Scope 2 Grid</span>
            </div>
            <div className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-sm bg-[#3b82f6] shrink-0" />
              <span className="text-[11px] font-medium text-slate-600">Scope 3 Raw</span>
            </div>
            <div className="flex items-center gap-1.5">
              <div className="w-3.5 h-0.5 bg-emerald-600 rounded-full relative flex items-center justify-center shrink-0">
                <div className="w-1.5 h-1.5 rounded-full bg-emerald-600" />
              </div>
              <span className="text-[11px] font-semibold text-emerald-700">Cumulative %</span>
            </div>
          </div>

          <div className="h-72 sm:h-[380px] lg:h-[420px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart
                data={chartData}
                margin={
                  isMobile
                    ? { top: 10, right: 8, left: -18, bottom: 50 }
                    : { top: 15, right: 20, left: 5, bottom: 35 }
                }
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                <XAxis
                  dataKey="name"
                  stroke="#94a3b8"
                  fontSize={isMobile ? 10 : 11}
                  tickLine={false}
                  interval={0}
                  angle={isMobile ? -35 : -12}
                  textAnchor="end"
                  height={isMobile ? 55 : 40}
                />
                <YAxis
                  yAxisId="left"
                  stroke="#94a3b8"
                  fontSize={isMobile ? 10 : 11}
                  tickLine={false}
                  axisLine={false}
                  width={isMobile ? 32 : 44}
                  label={
                    !isMobile
                      ? {
                          value: 'tCO2e / mo',
                          angle: -90,
                          position: 'insideLeft',
                          fill: '#94a3b8',
                          fontSize: 11,
                          offset: 12,
                        }
                      : undefined
                  }
                />
                <YAxis
                  yAxisId="right"
                  orientation="right"
                  stroke="#94a3b8"
                  fontSize={isMobile ? 10 : 11}
                  tickLine={false}
                  axisLine={false}
                  domain={[0, 100]}
                  unit="%"
                  width={isMobile ? 30 : 40}
                />
                <Tooltip
                  content={({ active, payload }) => {
                    if (active && payload && payload.length) {
                      const d = payload[0].payload
                      return (
                        <div className="bg-white/95 backdrop-blur-md border border-slate-200/90 p-3 rounded-xl shadow-xl text-xs space-y-1.5 z-50">
                          <p className="font-bold text-slate-900">{d.fullName}</p>
                          <div className="text-[11px] text-slate-600 space-y-1 font-mono">
                            <div className="flex items-center justify-between gap-3">
                              <span className="text-orange-600 font-semibold">Scope 1 Fuel:</span>
                              <span className="font-bold text-slate-800">{d.scope1} t</span>
                            </div>
                            <div className="flex items-center justify-between gap-3">
                              <span className="text-amber-600 font-semibold">Scope 2 Grid:</span>
                              <span className="font-bold text-slate-800">{d.scope2} t</span>
                            </div>
                            <div className="flex items-center justify-between gap-3">
                              <span className="text-blue-600 font-semibold">Scope 3 Raw:</span>
                              <span className="font-bold text-slate-800">{d.scope3} t</span>
                            </div>
                            <div className="pt-1.5 border-t border-slate-100 flex items-center justify-between gap-3 font-sans">
                              <span className="font-bold text-slate-900">Total:</span>
                              <span className="font-black text-slate-950 font-mono">
                                {d.emissionsTonnes} tCO2e ({d.cumulativePct}%)
                              </span>
                            </div>
                          </div>
                        </div>
                      )
                    }
                    return null
                  }}
                />
                <Bar
                  yAxisId="left"
                  dataKey="scope1"
                  name="Scope 1 Direct"
                  stackId="a"
                  fill="#f97316"
                  maxBarSize={isMobile ? 36 : 60}
                  radius={[0, 0, 0, 0]}
                />
                <Bar
                  yAxisId="left"
                  dataKey="scope2"
                  name="Scope 2 Electricity"
                  stackId="a"
                  fill="#f59e0b"
                  maxBarSize={isMobile ? 36 : 60}
                  radius={[0, 0, 0, 0]}
                />
                <Bar
                  yAxisId="left"
                  dataKey="scope3"
                  name="Scope 3 Material"
                  stackId="a"
                  fill="#3b82f6"
                  maxBarSize={isMobile ? 36 : 60}
                  radius={[4, 4, 0, 0]}
                />
                <ReferenceLine
                  yAxisId="right"
                  y={80}
                  stroke="#ef4444"
                  strokeDasharray="4 4"
                  label={{
                    value: isMobile ? '80% Cutoff' : '80% Pareto Cutoff',
                    fill: '#ef4444',
                    fontSize: isMobile ? 9 : 10,
                    position: 'insideTopRight',
                  }}
                />
                <Line
                  yAxisId="right"
                  type="monotone"
                  dataKey="cumulativePct"
                  name="Cumulative %"
                  stroke="#059669"
                  strokeWidth={2.5}
                  dot={{ r: isMobile ? 2.5 : 3.5, fill: '#059669' }}
                />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </CardContent>
      </Card>

      {/* Stage Hotspots List: Low-Text Visual Cards */}
      {viewMode === 'cards' ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 sm:gap-5">
          {auditResult.stage_breakdowns.map((stage) => {
            const isHotspot = stage.is_pareto_hotspot
            const emissionsTonnes = (stage.total_co2e_kg / 1000).toFixed(1)

            return (
              <Card
                key={stage.stage_id}
                className={`transition-all ${
                  isHotspot
                    ? 'border-rose-200/80 bg-rose-50/20 hover:border-rose-300'
                    : 'border-slate-200/80 hover:border-slate-300'
                }`}
              >
                <CardContent className="p-4 sm:p-5 flex flex-col justify-between h-full space-y-3">
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      <div className="p-2 rounded-xl bg-white border border-slate-200 shadow-sm shrink-0">
                        {getCategoryIcon(stage.category)}
                      </div>
                      <div>
                        <h4 className="font-bold text-slate-900 text-sm leading-tight">
                          {stage.stage_name}
                        </h4>
                        <span className="text-[10px] text-slate-400 capitalize">
                          {stage.category} Stage
                        </span>
                      </div>
                    </div>

                    <Badge
                      variant={
                        stage.percentage_of_total >= 35
                          ? 'hotspot'
                          : isHotspot
                          ? 'destructive'
                          : 'outline'
                      }
                      className="text-[10px] shrink-0"
                    >
                      {stage.leak_severity}
                    </Badge>
                  </div>

                  {/* Visual Emission Contribution Bar */}
                  <div className="space-y-1">
                    <div className="flex justify-between items-baseline text-xs font-mono">
                      <span className="font-black text-slate-900 text-base">
                        {emissionsTonnes} <span className="text-xs font-normal text-slate-400">tCO2e</span>
                      </span>
                      <span className="font-bold text-slate-700">
                        {stage.percentage_of_total}% <span className="text-[10px] text-slate-400 font-normal">of total</span>
                      </span>
                    </div>

                    <div className="h-1.5 w-full rounded-full bg-slate-100 overflow-hidden">
                      <div
                        className={`h-full rounded-full transition-all ${
                          isHotspot ? 'bg-rose-500' : 'bg-slate-400'
                        }`}
                        style={{ width: `${Math.min(100, stage.percentage_of_total * 2)}%` }}
                      />
                    </div>
                  </div>

                  {/* Leak Diagnostic Pill & Solution Action */}
                  <div className="pt-2 border-t border-slate-100 flex items-center justify-between gap-2">
                    <div className="text-[11px] font-mono text-slate-600 bg-slate-100/80 px-2 py-1 rounded-lg truncate max-w-[200px]">
                      {stage.leak_point_type.replace(/_/g, ' ')}
                    </div>

                    {isHotspot && onOpenSolutions && (
                      <Button
                        size="sm"
                        variant="emerald"
                        className="h-7 text-[10px] px-2.5 rounded-lg gap-1 shrink-0"
                        onClick={onOpenSolutions}
                      >
                        Solutions
                        <ArrowUpRight className="w-3 h-3" />
                      </Button>
                    )}
                  </div>
                </CardContent>
              </Card>
            )
          })}
        </div>
      ) : (
        /* Detailed Table View for Technical Audits */
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 uppercase tracking-wider text-[10px]">
                <tr>
                  <th className="py-3 px-4">Stage</th>
                  <th className="py-3 px-4">Category</th>
                  <th className="py-3 px-4 text-right">Scope 1 (t)</th>
                  <th className="py-3 px-4 text-right">Scope 2 (t)</th>
                  <th className="py-3 px-4 text-right">Scope 3 (t)</th>
                  <th className="py-3 px-4 text-right">Total (t)</th>
                  <th className="py-3 px-4 text-right">Share %</th>
                  <th className="py-3 px-4 text-center">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 font-mono">
                {auditResult.stage_breakdowns.map((stage) => (
                  <tr
                    key={stage.stage_id}
                    className={`hover:bg-slate-50/80 ${
                      stage.is_pareto_hotspot ? 'bg-rose-50/30' : ''
                    }`}
                  >
                    <td className="py-3 px-4 font-sans font-bold text-slate-900">
                      {stage.stage_name}
                    </td>
                    <td className="py-3 px-4 font-sans capitalize text-slate-500">
                      {stage.category}
                    </td>
                    <td className="py-3 px-4 text-right text-orange-600">
                      {(stage.scope1_co2e_kg / 1000).toFixed(1)}
                    </td>
                    <td className="py-3 px-4 text-right text-amber-600">
                      {(stage.scope2_co2e_kg / 1000).toFixed(1)}
                    </td>
                    <td className="py-3 px-4 text-right text-blue-600">
                      {(stage.scope3_co2e_kg / 1000).toFixed(1)}
                    </td>
                    <td className="py-3 px-4 text-right font-black text-slate-950">
                      {(stage.total_co2e_kg / 1000).toFixed(1)}
                    </td>
                    <td className="py-3 px-4 text-right font-bold text-slate-700">
                      {stage.percentage_of_total}%
                    </td>
                    <td className="py-3 px-4 text-center">
                      <Badge
                        variant={stage.is_pareto_hotspot ? 'hotspot' : 'outline'}
                        className="text-[9px]"
                      >
                        {stage.is_pareto_hotspot ? 'Hotspot' : 'Baseline'}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  )
}
