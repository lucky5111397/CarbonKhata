import React, { useState } from 'react'
import type { AuditResult, AuditInput } from '@/types/audit'
import {
  Zap,
  Flame,
  Box,
  Recycle,
  AlertTriangle,
  GitFork,
  CheckCircle2,
  ArrowRight,
  Activity,
  Sparkles,
} from 'lucide-react'
import { Card, CardTitle, CardContent } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'

interface SankeyFlowProps {
  auditResult: AuditResult
  auditInput: AuditInput
  onOpenSolutions?: () => void
}

export const SankeyFlow: React.FC<SankeyFlowProps> = ({
  auditResult,
  auditInput,
  onOpenSolutions,
}) => {
  const [selectedNode, setSelectedNode] = useState<string>(
    auditResult.hotspots[0]?.stage_id || 'fuel'
  )

  const scope1Tonnes = (auditResult.scope1_total_kg / 1000).toFixed(1)
  const scope2Tonnes = (auditResult.scope2_total_kg / 1000).toFixed(1)
  const scope3Tonnes = (auditResult.scope3_total_kg / 1000).toFixed(1)
  const totalTonnes = auditResult.total_emissions_co2e_tonnes.toFixed(1)
  const totalOutputTonnes = (
    auditResult.total_production_output_kg / 1000
  ).toFixed(1)

  const selectedStage = auditResult.stage_breakdowns.find(
    (s) => s.stage_id === selectedNode
  )
  const selectedStageInput = auditInput.stages.find(
    (s) => s.id === selectedNode
  )

  return (
    <div className="space-y-4 sm:space-y-6">
      {/* Header */}
      <Card>
        <CardContent className="p-4 sm:p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-xl bg-blue-50 border border-blue-200 flex items-center justify-center text-blue-600 shrink-0">
              <GitFork className="w-4 h-4" />
            </div>
            <div>
              <CardTitle className="text-base sm:text-lg">
                Where Energy & Materials Flow
              </CardTitle>
              <p className="text-[11px] text-slate-400 mt-0.5">
                Follow how fuel, electricity, and raw materials get turned into real product vs. what gets lost or wasted
              </p>
            </div>
          </div>

          <Badge variant="outline" className="text-xs self-start sm:self-auto">
            Waste vs. Recycling
          </Badge>
        </CardContent>
      </Card>

      {/* 3-Tier Flow Grid */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 relative">
        
        {/* Tier 1: Inflow */}
        <Card className="space-y-3 p-4 sm:p-5">
          <div className="text-xs font-bold uppercase tracking-wider text-slate-400 flex items-center justify-between pb-2 border-b border-slate-100">
            <span>1. What Goes In</span>
            <span className="text-[10px] text-slate-400 font-mono">Energy & Materials</span>
          </div>

          <div className="space-y-2.5">
            <div
              onClick={() => setSelectedNode('fuel')}
              className={`p-3 rounded-xl border transition-all cursor-pointer ${
                selectedNode === 'fuel'
                  ? 'border-orange-500 bg-orange-50/50 shadow-sm ring-2 ring-orange-500/20'
                  : 'border-slate-200 bg-white hover:border-slate-300'
              }`}
            >
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-slate-900 flex items-center gap-1.5">
                  <Flame className="w-3.5 h-3.5 text-orange-500" /> Boiler & Heating Fuels
                </span>
                <span className="font-mono font-bold text-orange-600">
                  {scope1Tonnes} t
                </span>
              </div>
              <p className="text-[10px] text-slate-400 mt-0.5">Fuels burned on-site (coal, gas, oil)</p>
            </div>

            <div
              onClick={() => setSelectedNode('grid')}
              className={`p-3 rounded-xl border transition-all cursor-pointer ${
                selectedNode === 'grid'
                  ? 'border-amber-500 bg-amber-50/50 shadow-sm ring-2 ring-amber-500/20'
                  : 'border-slate-200 bg-white hover:border-slate-300'
              }`}
            >
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-slate-900 flex items-center gap-1.5">
                  <Zap className="w-3.5 h-3.5 text-amber-500" /> Electricity from Grid
                </span>
                <span className="font-mono font-bold text-amber-600">
                  {scope2Tonnes} t
                </span>
              </div>
              <p className="text-[10px] text-slate-400 mt-0.5">Power lines & monthly electric bill</p>
            </div>

            <div
              onClick={() => setSelectedNode('feedstocks')}
              className={`p-3 rounded-xl border transition-all cursor-pointer ${
                selectedNode === 'feedstocks'
                  ? 'border-blue-500 bg-blue-50/50 shadow-sm ring-2 ring-blue-500/20'
                  : 'border-slate-200 bg-white hover:border-slate-300'
              }`}
            >
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-slate-900 flex items-center gap-1.5">
                  <Box className="w-3.5 h-3.5 text-blue-500" /> Raw Materials & Supplies
                </span>
                <span className="font-mono font-bold text-blue-600">
                  {scope3Tonnes} t
                </span>
              </div>
              <p className="text-[10px] text-slate-400 mt-0.5">Cotton, scrap iron, chemicals, packaging</p>
            </div>
          </div>
        </Card>

        {/* Tier 2: Transformation Nodes */}
        <Card className="space-y-3 p-4 sm:p-5">
          <div className="text-xs font-bold uppercase tracking-wider text-slate-400 flex items-center justify-between pb-2 border-b border-slate-100">
            <span>2. Factory Machines & Stages</span>
            <span className="text-[10px] text-slate-400 font-mono">
              {auditResult.stage_breakdowns.length} Stages
            </span>
          </div>

          <div className="space-y-2.5">
            {auditResult.stage_breakdowns.map((stage) => {
              const isHotspot = stage.is_pareto_hotspot
              const isSelected = selectedNode === stage.stage_id

              return (
                <div
                  key={stage.stage_id}
                  onClick={() => setSelectedNode(stage.stage_id)}
                  className={`p-3 rounded-xl border transition-all cursor-pointer ${
                    isSelected
                      ? 'border-emerald-500 bg-emerald-50/50 shadow-sm ring-2 ring-emerald-500/20'
                      : isHotspot
                      ? 'border-rose-200 bg-rose-50/20 hover:border-rose-300'
                      : 'border-slate-200 bg-white hover:border-slate-300'
                  }`}
                >
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-bold text-slate-900 truncate mr-2">
                      {stage.stage_name}
                    </span>
                    <span className="font-mono font-bold text-slate-700 shrink-0">
                      {(stage.total_co2e_kg / 1000).toFixed(1)} t
                    </span>
                  </div>
                  <div className="flex items-center justify-between text-[10px] mt-1">
                    <span className="text-slate-400 capitalize">{stage.category} Stage</span>
                    <Badge
                      variant={isHotspot ? 'hotspot' : 'outline'}
                      className="text-[9px] py-0 px-1.5"
                    >
                      {stage.percentage_of_total}% share
                    </Badge>
                  </div>
                </div>
              )
            })}
          </div>
        </Card>

        {/* Tier 3: Partitioning */}
        <Card className="space-y-3 p-4 sm:p-5">
          <div className="text-xs font-bold uppercase tracking-wider text-slate-400 flex items-center justify-between pb-2 border-b border-slate-100">
            <span>3. What Comes Out</span>
            <span className="text-[10px] text-slate-400 font-mono">Product vs. Lost Waste</span>
          </div>

          <div className="space-y-2.5">
            <div
              onClick={() => setSelectedNode('product')}
              className={`p-3 rounded-xl border transition-all cursor-pointer ${
                selectedNode === 'product'
                  ? 'border-emerald-500 bg-emerald-50/50 shadow-sm ring-2 ring-emerald-500/20'
                  : 'border-emerald-200 bg-emerald-50/30 hover:border-emerald-300'
              }`}
            >
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-emerald-950 flex items-center gap-1.5">
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" /> Finished Goods (Sold)
                </span>
                <span className="font-mono font-bold text-emerald-700">
                  {totalOutputTonnes} t
                </span>
              </div>
              <p className="text-[10px] text-emerald-800/80 mt-0.5">
                Good quality products ready for customers
              </p>
            </div>

            <div
              onClick={() => setSelectedNode('stack')}
              className={`p-3 rounded-xl border transition-all cursor-pointer ${
                selectedNode === 'stack'
                  ? 'border-rose-500 bg-rose-50/50 shadow-sm ring-2 ring-rose-500/20'
                  : 'border-rose-200 bg-rose-50/30 hover:border-rose-300'
              }`}
            >
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-rose-950 flex items-center gap-1.5">
                  <AlertTriangle className="w-3.5 h-3.5 text-rose-600" /> Smoke & Heat Lost to Air
                </span>
                <span className="font-mono font-bold text-rose-700">
                  {totalTonnes} t
                </span>
              </div>
              <p className="text-[10px] text-rose-800/80 mt-0.5">
                Hot chimney smoke and electrical heat losses
              </p>
            </div>

            <div
              onClick={() => setSelectedNode('effluent')}
              className={`p-3 rounded-xl border transition-all cursor-pointer ${
                selectedNode === 'effluent'
                  ? 'border-amber-500 bg-amber-50/50 shadow-sm ring-2 ring-amber-500/20'
                  : 'border-amber-200 bg-amber-50/30 hover:border-amber-300'
              }`}
            >
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-amber-950 flex items-center gap-1.5">
                  <Recycle className="w-3.5 h-3.5 text-amber-600" /> Recycling Opportunity
                </span>
                <span className="font-mono font-bold text-amber-700">
                  {auditResult.circularity_index}%
                </span>
              </div>
              <p className="text-[10px] text-amber-800/80 mt-0.5">
                Hot water, chimney heat, and scrap ready to reuse
              </p>
            </div>
          </div>
        </Card>

      </div>

      {/* Dynamic Node Detail Inspector */}
      <Card className="border-slate-200 bg-white overflow-hidden shadow-sm">
        <CardContent className="p-4 sm:p-6 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-100 pb-3.5">
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-xl bg-slate-100 border border-slate-200 flex items-center justify-center text-slate-700 shrink-0">
                {selectedNode === 'fuel' && <Flame className="w-4 h-4 text-orange-500" />}
                {selectedNode === 'grid' && <Zap className="w-4 h-4 text-amber-500" />}
                {selectedNode === 'feedstocks' && <Box className="w-4 h-4 text-blue-500" />}
                {selectedNode === 'product' && <CheckCircle2 className="w-4 h-4 text-emerald-600" />}
                {selectedNode === 'stack' && <AlertTriangle className="w-4 h-4 text-rose-600" />}
                {selectedNode === 'effluent' && <Recycle className="w-4 h-4 text-amber-600" />}
                {selectedStage && <Activity className="w-4 h-4 text-emerald-600" />}
              </div>
              <div>
                <span className="text-[10px] uppercase font-bold text-slate-400 block">
                  Interactive Node Inspector
                </span>
                <h3 className="text-sm sm:text-base font-bold text-slate-950">
                  {selectedNode === 'fuel' && 'Boiler & Heating Fuels (Scope 1)'}
                  {selectedNode === 'grid' && 'Electricity from the Grid (Scope 2)'}
                  {selectedNode === 'feedstocks' && 'Raw Materials & Factory Supplies (Scope 3)'}
                  {selectedNode === 'product' && 'Finished Commercial Products'}
                  {selectedNode === 'stack' && 'Hot Chimney Smoke & Heat Loss'}
                  {selectedNode === 'effluent' && 'Recycling & Reuse Opportunity'}
                  {selectedStage && `${selectedStage.stage_name} (${selectedStage.category.toUpperCase()} STAGE)`}
                </h3>
              </div>
            </div>

            {onOpenSolutions && (
              <Button
                size="sm"
                onClick={onOpenSolutions}
                className="h-8 text-xs bg-emerald-600 hover:bg-emerald-700 text-white gap-1.5 self-start sm:self-auto rounded-xl shadow-xs"
              >
                <Sparkles className="w-3.5 h-3.5" />
                <span>View Solutions & Savings</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </Button>
            )}
          </div>

          {/* Detailed Inspector Metrics */}
          {selectedNode === 'fuel' && (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5 text-xs">
              <div className="bg-orange-50/60 border border-orange-200/80 p-3.5 rounded-xl space-y-1">
                <span className="text-[10px] font-bold text-orange-800 uppercase block">Total Smoke from Burning Fuel</span>
                <span className="text-xl font-black text-orange-950 font-mono">{scope1Tonnes} tonnes CO2/mo</span>
                <p className="text-[11px] text-orange-700/90">{auditResult.scope1_percentage}% of total factory smoke</p>
              </div>
              <div className="bg-slate-50 border border-slate-200 p-3.5 rounded-xl space-y-1">
                <span className="text-[10px] font-bold text-slate-500 uppercase block">Fuels Burned</span>
                <p className="text-slate-800 font-semibold">
                  {Array.from(new Set(auditInput.stages.map((s) => s.fuel_type).filter((f) => f && f !== 'none'))).join(', ') || 'Solid/Liquid Fuels'}
                </p>
                <p className="text-[11px] text-slate-500">Hot smoke escaping up chimney and heat leaking from pipes</p>
              </div>
              <div className="bg-emerald-50/60 border border-emerald-200/80 p-3.5 rounded-xl space-y-1">
                <span className="text-[10px] font-bold text-emerald-800 uppercase block">Best Way to Cut this Waste</span>
                <p className="font-semibold text-emerald-950">Chimney Heat Saver + Clean Crop Pellets</p>
                <p className="text-[11px] text-emerald-700">Cuts up to 65% of boiler smoke and fuel bills</p>
              </div>
            </div>
          )}

          {selectedNode === 'grid' && (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5 text-xs">
              <div className="bg-amber-50/60 border border-amber-200/80 p-3.5 rounded-xl space-y-1">
                <span className="text-[10px] font-bold text-amber-800 uppercase block">Electricity Smoke & Pollution</span>
                <span className="text-xl font-black text-amber-950 font-mono">{scope2Tonnes} tonnes CO2/mo</span>
                <p className="text-[11px] text-amber-700/90">{auditResult.scope2_percentage}% of total factory smoke</p>
              </div>
              <div className="bg-slate-50 border border-slate-200 p-3.5 rounded-xl space-y-1">
                <span className="text-[10px] font-bold text-slate-500 uppercase block">Power Grid Cleanliness</span>
                <span className="font-mono font-bold text-slate-900 block text-base">0.81 kg CO2 per unit</span>
                <p className="text-[11px] text-slate-500">{auditResult.grid_region} regional electricity grid</p>
              </div>
              <div className="bg-emerald-50/60 border border-emerald-200/80 p-3.5 rounded-xl space-y-1">
                <span className="text-[10px] font-bold text-emerald-800 uppercase block">Best Way to Cut this Waste</span>
                <p className="font-semibold text-emerald-950">Smart Energy-Saving Motors + Rooftop Solar Panels</p>
                <p className="text-[11px] text-emerald-700">Pays for itself in under 28 months</p>
              </div>
            </div>
          )}

          {selectedNode === 'feedstocks' && (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5 text-xs">
              <div className="bg-blue-50/60 border border-blue-200/80 p-3.5 rounded-xl space-y-1">
                <span className="text-[10px] font-bold text-blue-800 uppercase block">Raw Material Footprint</span>
                <span className="text-xl font-black text-blue-950 font-mono">{scope3Tonnes} tonnes CO2/mo</span>
                <p className="text-[11px] text-blue-700/90">{auditResult.scope3_percentage}% of total factory smoke</p>
              </div>
              <div className="bg-slate-50 border border-slate-200 p-3.5 rounded-xl space-y-1">
                <span className="text-[10px] font-bold text-slate-500 uppercase block">Materials Used</span>
                <p className="text-slate-800 font-semibold truncate">
                  {Array.from(new Set(auditInput.stages.flatMap((s) => s.raw_materials.map((m) => m.name)))).slice(0, 4).join(', ') || 'Industrial feedstocks'}
                </p>
                <p className="text-[11px] text-slate-500">Pollution created when miners or suppliers made these raw items</p>
              </div>
              <div className="bg-emerald-50/60 border border-emerald-200/80 p-3.5 rounded-xl space-y-1">
                <span className="text-[10px] font-bold text-emerald-800 uppercase block">Best Way to Cut this Waste</span>
                <p className="font-semibold text-emerald-950">Crush & Melt Scrap Metal + Filter & Reuse Chemicals</p>
                <p className="text-[11px] text-emerald-700">Replaces up to 35% of expensive new raw materials</p>
              </div>
            </div>
          )}

          {selectedStage && (
            <div className="grid grid-cols-1 sm:grid-cols-4 gap-3.5 text-xs">
              <div className="bg-slate-50 border border-slate-200 p-3.5 rounded-xl space-y-1">
                <span className="text-[10px] font-bold text-slate-500 uppercase block">Total Machine Smoke</span>
                <span className="text-xl font-black text-slate-900 font-mono">{(selectedStage.total_co2e_kg / 1000).toFixed(1)} t</span>
                <div className="flex items-center gap-1.5 mt-1">
                  <Badge variant={selectedStage.is_pareto_hotspot ? 'hotspot' : 'outline'} className="text-[10px]">
                    {selectedStage.percentage_of_total}% share
                  </Badge>
                  <span className="text-[10px] text-slate-500">{selectedStage.leak_severity}</span>
                </div>
              </div>

              <div className="bg-slate-50 border border-slate-200 p-3.5 rounded-xl space-y-1">
                <span className="text-[10px] font-bold text-slate-500 uppercase block">Smoke Breakdown</span>
                <div className="space-y-0.5 font-mono text-[11px]">
                  <p className="text-orange-600">Fuel: {(selectedStage.scope1_co2e_kg / 1000).toFixed(1)} t</p>
                  <p className="text-amber-600">Power: {(selectedStage.scope2_co2e_kg / 1000).toFixed(1)} t</p>
                  <p className="text-blue-600">Materials: {(selectedStage.scope3_co2e_kg / 1000).toFixed(1)} t</p>
                </div>
              </div>

              <div className="bg-slate-50 border border-slate-200 p-3.5 rounded-xl space-y-1">
                <span className="text-[10px] font-bold text-slate-500 uppercase block">Energy Efficiency</span>
                <div className="flex items-baseline gap-1">
                  <span className="text-xl font-black text-emerald-600 font-mono">{selectedStage.efficiency_score}</span>
                  <span className="text-xs text-slate-400">/ 100</span>
                </div>
                <p className="text-[10px] text-slate-500 font-mono">
                  {selectedStageInput ? `${selectedStageInput.electricity_kwh.toLocaleString()} kWh/mo` : 'Metered load'}
                </p>
              </div>

              <div className="bg-emerald-50/60 border border-emerald-200/80 p-3.5 rounded-xl space-y-1">
                <span className="text-[10px] font-bold text-emerald-800 uppercase block">Main Problem Found</span>
                <p className="font-semibold text-emerald-950 capitalize">
                  {selectedStage.leak_point_type === 'thermal_combustion_inefficiency'
                    ? 'Heat Leaking from Chimney'
                    : selectedStage.leak_point_type === 'grid_electricity_overdraw'
                    ? 'High Power Consumption'
                    : selectedStage.leak_point_type === 'embedded_material_waste_stream'
                    ? 'Wasting Raw Materials'
                    : 'Normal Operation'}
                </p>
                <p className="text-[10px] text-emerald-700">High-priority machine to upgrade for fast savings</p>
              </div>
            </div>
          )}

          {selectedNode === 'product' && (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5 text-xs">
              <div className="bg-emerald-50/60 border border-emerald-200/80 p-3.5 rounded-xl space-y-1">
                <span className="text-[10px] font-bold text-emerald-800 uppercase block">Finished Goods Shipped</span>
                <span className="text-xl font-black text-emerald-950 font-mono">{totalOutputTonnes} tonnes/mo</span>
                <p className="text-[11px] text-emerald-700">High quality products sent to customers</p>
              </div>
              <div className="bg-slate-50 border border-slate-200 p-3.5 rounded-xl space-y-1">
                <span className="text-[10px] font-bold text-slate-500 uppercase block">Pollution per Kg of Product</span>
                <span className="font-mono font-bold text-slate-900 block text-base">{auditResult.emission_intensity_kg_per_unit.toFixed(2)} kg CO2 / kg</span>
                <p className="text-[11px] text-slate-500">Industry goal: Under 0.40 kg CO2 per kg product</p>
              </div>
              <div className="bg-slate-50 border border-slate-200 p-3.5 rounded-xl space-y-1">
                <span className="text-[10px] font-bold text-slate-500 uppercase block">Export & Customer Advantage</span>
                <p className="font-semibold text-slate-900">Green Certified & Export Ready</p>
                <p className="text-[11px] text-slate-500">Helps qualify for premium global buyers and avoids carbon import taxes</p>
              </div>
            </div>
          )}

          {selectedNode === 'stack' && (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5 text-xs">
              <div className="bg-rose-50/60 border border-rose-200/80 p-3.5 rounded-xl space-y-1">
                <span className="text-[10px] font-bold text-rose-800 uppercase block">Total Smoke Released to Air</span>
                <span className="text-xl font-black text-rose-950 font-mono">{totalTonnes} tonnes CO2/mo</span>
                <p className="text-[11px] text-rose-700">Smoke from burning coal/gas plus lost power line heat</p>
              </div>
              <div className="bg-amber-50/60 border border-amber-200/80 p-3.5 rounded-xl space-y-1">
                <span className="text-[10px] font-bold text-amber-800 uppercase block">Heat You Can Trap & Reuse</span>
                <span className="font-mono font-bold text-amber-950 block text-base">~{(parseFloat(totalTonnes) * 0.22).toFixed(1)} tonnes CO2 / mo</span>
                <p className="text-[11px] text-amber-700">Caught using heat pipes to warm water for free</p>
              </div>
              <div className="bg-slate-50 border border-slate-200 p-3.5 rounded-xl space-y-1">
                <span className="text-[10px] font-bold text-slate-500 uppercase block">Govt Pollution Compliance</span>
                <p className="font-semibold text-slate-900">Meets State Pollution Board Limits</p>
                <p className="text-[11px] text-slate-500">Cuts air pollution fines and cools down chimney fumes</p>
              </div>
            </div>
          )}

          {selectedNode === 'effluent' && (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5 text-xs">
              <div className="bg-amber-50/60 border border-amber-200/80 p-3.5 rounded-xl space-y-1">
                <span className="text-[10px] font-bold text-amber-800 uppercase block">Current Factory Recycling Score</span>
                <span className="text-xl font-black text-amber-950 font-mono">{auditResult.circularity_index} / 100</span>
                <p className="text-[11px] text-amber-700">Currently mostly one-time use and throw away</p>
              </div>
              <div className="bg-emerald-50/60 border border-emerald-200/80 p-3.5 rounded-xl space-y-1">
                <span className="text-[10px] font-bold text-emerald-800 uppercase block">Potential Score with Upgrades</span>
                <span className="font-mono font-bold text-emerald-950 block text-base">82 - 94 / 100</span>
                <p className="text-[11px] text-emerald-700">Achieved by filtering water and recycling metal scrap</p>
              </div>
              <div className="bg-slate-50 border border-slate-200 p-3.5 rounded-xl space-y-1">
                <span className="text-[10px] font-bold text-slate-500 uppercase block">What You Save</span>
                <p className="font-semibold text-slate-900">Save Water, Fuel, and Chemicals</p>
                <p className="text-[11px] text-slate-500">Recovers up to 85% of factory water and washing chemicals</p>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
