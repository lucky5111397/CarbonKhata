import React, { useState, useEffect } from 'react'
import type {
  AuditInput,
  AuditResult,
  CircularIntervention,
  SimulationResult,
} from '@/types/audit'
import { simulateScenario } from '@/services/api'
import {
  Sliders,
  Sun,
  Layers,
  Flame,
  Check,
  RotateCcw,
  Zap,
} from 'lucide-react'
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Slider } from '@/components/ui/slider'

interface WhatIfSimulatorProps {
  auditInput: AuditInput
  auditResult: AuditResult
  recommendations: CircularIntervention[]
  activeInterventionIds: string[]
  onToggleIntervention: (id: string) => void
}

export const WhatIfSimulator: React.FC<WhatIfSimulatorProps> = ({
  auditInput,
  auditResult,
  recommendations,
  activeInterventionIds,
  onToggleIntervention,
}) => {
  const [solarOffsetPct, setSolarOffsetPct] = useState<number>(30)
  const [scrapBlendPct, setScrapBlendPct] = useState<number>(25)
  const [thermalTuningPct, setThermalTuningPct] = useState<number>(15)
  const [simResult, setSimResult] = useState<SimulationResult | null>(null)

  useEffect(() => {
    async function runSim() {
      try {
        const res = await simulateScenario({
          audit_input: auditInput,
          active_intervention_ids: activeInterventionIds,
          solar_offset_pct: solarOffsetPct,
          scrap_blend_pct: scrapBlendPct,
          thermal_tuning_pct: thermalTuningPct,
        })
        setSimResult(res)
      } catch (err) {
        console.error('Simulation error:', err)
      }
    }
    runSim()
  }, [auditInput, activeInterventionIds, solarOffsetPct, scrapBlendPct, thermalTuningPct])

  const handleResetDefaults = () => {
    setSolarOffsetPct(30)
    setScrapBlendPct(25)
    setThermalTuningPct(15)
  }

  const formatCurrency = (amount: number) => {
    return new Intl.NumberFormat('en-IN', {
      style: 'currency',
      currency: 'INR',
      maximumFractionDigits: 0,
    }).format(amount)
  }

  const baselineTonnes = auditResult.total_emissions_co2e_tonnes
  const simulatedTonnes = simResult ? simResult.simulated_co2e_tonnes : baselineTonnes
  const reductionPct = simResult ? simResult.reduction_percentage : 0
  const totalCapex = simResult ? simResult.total_capex_inr : 0
  const totalSavings = simResult ? simResult.total_annual_savings_inr : 0
  const paybackMonths = simResult ? simResult.overall_payback_months : 0
  const newCircularity = simResult
    ? simResult.simulated_circularity_index
    : auditResult.circularity_index

  return (
    <div className="space-y-4 sm:space-y-6">
      {/* Header Banner */}
      <Card>
        <CardContent className="p-4 sm:p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-xl bg-amber-50 border border-amber-200 flex items-center justify-center text-amber-600 shrink-0">
              <Sliders className="w-4 h-4" />
            </div>
            <div>
              <CardTitle className="text-base sm:text-lg">
                What-If Savings & Upgrade Simulator
              </CardTitle>
              <p className="text-[11px] text-slate-400 mt-0.5">
                Test different clean energy upgrades, see how much money you save, and check how fast it pays for itself
              </p>
            </div>
          </div>

          <Badge variant="success" className="text-xs py-1 px-2.5 self-start sm:self-auto">
            {activeInterventionIds.length} of {recommendations.length} Upgrades Selected
          </Badge>
        </CardContent>
      </Card>

      {/* Gujarat DISCOM Real Tariff Context Banner */}
      <div className="p-3.5 sm:p-4 rounded-2xl bg-white border border-emerald-200 shadow-xs flex flex-col sm:flex-row sm:items-center justify-between gap-3.5">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-emerald-50 text-emerald-700 border border-emerald-200 flex items-center justify-center shrink-0 shadow-2xs">
            <Zap className="w-4 h-4" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-bold text-xs sm:text-sm text-slate-900">
                Official Gujarat DISCOM Industrial Tariff Benchmark (GERC HTP-I)
              </span>
              <span className="text-[10px] text-emerald-800 border border-emerald-300/80 bg-emerald-50/80 px-2 py-0.5 rounded-md font-mono font-semibold shrink-0">
                Rs 8.42 / kWh Delivered
              </span>
            </div>
            <p className="text-[11px] text-slate-600 mt-0.5 leading-relaxed">
              Base Power: Rs 5.10 + FSA: Rs 2.85 + 15% State Electricity Duty. Every 1,000 kWh saved reduces your monthly DGVCL/Torrent bill by ~Rs 8,420.
            </p>
          </div>
        </div>

        <div className="text-left sm:text-right shrink-0 bg-emerald-50/70 px-3.5 py-2 rounded-xl border border-emerald-200/80">
          <span className="text-[10px] font-bold text-emerald-800 uppercase tracking-wider block">Monthly Bill Deduction</span>
          <span className="font-mono font-extrabold text-sm sm:text-base text-emerald-700">
            {formatCurrency(totalSavings / 12)} / month
          </span>
        </div>
      </div>

      {/* Before vs. After KPI Readout Grid */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        
        {/* Metric 1: Carbon Reduction */}
        <Card className="border-emerald-200 bg-emerald-50/20">
          <CardContent className="p-4 flex flex-col justify-between h-full space-y-2">
            <span className="text-[10px] font-bold uppercase tracking-wider text-emerald-800">
              Smoke & Pollution Cut
            </span>
            <div>
              <div className="flex items-baseline gap-1">
                <span className="text-2xl sm:text-3xl font-black text-emerald-600 font-mono">
                  -{reductionPct}%
                </span>
              </div>
              <p className="text-[10px] text-slate-500 mt-1 font-mono">
                {baselineTonnes.toFixed(1)}t → {simulatedTonnes.toFixed(1)}t smoke/mo
              </p>
            </div>
          </CardContent>
        </Card>

        {/* Metric 2: New Circularity Score */}
        <Card className="border-blue-200 bg-blue-50/20">
          <CardContent className="p-4 flex flex-col justify-between h-full space-y-2">
            <span className="text-[10px] font-bold uppercase tracking-wider text-blue-800">
              Material Recycling Score
            </span>
            <div>
              <div className="flex items-baseline gap-1">
                <span className="text-2xl sm:text-3xl font-black text-blue-600 font-mono">
                  {newCircularity}
                </span>
                <span className="text-xs text-slate-400 font-mono">/ 100</span>
              </div>
              <p className="text-[10px] text-slate-500 mt-1 font-mono">
                +{Math.max(0, Math.round(newCircularity - auditResult.circularity_index))} pts recycling boost
              </p>
            </div>
          </CardContent>
        </Card>

        {/* Metric 3: Total CapEx */}
        <Card>
          <CardContent className="p-4 flex flex-col justify-between h-full space-y-2">
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
              One-Time Setup Cost
            </span>
            <div>
              <span className="text-xl sm:text-2xl font-black text-slate-900 font-mono">
                {formatCurrency(totalCapex)}
              </span>
              <p className="text-[10px] text-slate-500 mt-1 font-mono">
                Total equipment & installation cost
              </p>
            </div>
          </CardContent>
        </Card>

        {/* Metric 4: Blended Payback */}
        <Card>
          <CardContent className="p-4 flex flex-col justify-between h-full space-y-2">
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
              Payback Timeline
            </span>
            <div>
              <div className="flex items-baseline gap-1">
                <span className="text-2xl sm:text-3xl font-black text-slate-900 font-mono">
                  {paybackMonths}
                </span>
                <span className="text-xs text-slate-500">months to break even</span>
              </div>
              <p className="text-[10px] text-emerald-600 font-mono font-semibold mt-1">
                {formatCurrency(totalSavings)}/yr saved on bills
              </p>
            </div>
          </CardContent>
        </Card>

      </div>

      {/* Interactive Controls & Active Interventions */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        
        {/* Interactive Sliders Card */}
        <Card>
          <CardHeader className="p-4 sm:p-5 pb-2 flex flex-row items-center justify-between gap-2">
            <div>
              <CardTitle className="text-sm sm:text-base">Factory Adjustments</CardTitle>
              <p className="text-[11px] text-slate-400">
                Move the sliders to see what happens if you add solar panels, reuse scrap, or trap waste heat
              </p>
            </div>
            <button
              onClick={handleResetDefaults}
              className="text-xs font-semibold text-slate-600 hover:text-emerald-700 flex items-center gap-1.5 bg-slate-50 border border-slate-200 px-2.5 py-1 rounded-xl hover:bg-slate-100 transition-colors shrink-0 shadow-xs"
              title="Reset sliders to defaults"
            >
              <RotateCcw className="w-3 h-3 text-slate-500" />
              <span>Reset</span>
            </button>
          </CardHeader>

          <CardContent className="p-4 sm:p-5 pt-2 space-y-5">
            {/* Slider 1: Captive Solar */}
            <div className="space-y-2">
              <div className="flex justify-between items-center text-xs">
                <span className="flex items-center gap-1.5 font-semibold text-slate-700">
                  <Sun className="w-3.5 h-3.5 text-amber-500" />
                  Add Rooftop Solar Panels
                </span>
                <span className="font-mono font-bold text-slate-900 text-xs bg-slate-100 px-2 py-0.5 rounded-md">
                  {solarOffsetPct}% electricity from sun
                </span>
              </div>
              <Slider
                value={[solarOffsetPct]}
                max={100}
                step={5}
                onValueChange={(val) => setSolarOffsetPct(val[0])}
              />
            </div>

            {/* Slider 2: Scrap Blend */}
            <div className="space-y-2">
              <div className="flex justify-between items-center text-xs">
                <span className="flex items-center gap-1.5 font-semibold text-slate-700">
                  <Layers className="w-3.5 h-3.5 text-blue-500" />
                  Reuse Factory Scrap & Waste
                </span>
                <span className="font-mono font-bold text-slate-900 text-xs bg-slate-100 px-2 py-0.5 rounded-md">
                  {scrapBlendPct}% scrap reused
                </span>
              </div>
              <Slider
                value={[scrapBlendPct]}
                max={50}
                step={5}
                onValueChange={(val) => setScrapBlendPct(val[0])}
              />
            </div>

            {/* Slider 3: Thermal Tuning */}
            <div className="space-y-2">
              <div className="flex justify-between items-center text-xs">
                <span className="flex items-center gap-1.5 font-semibold text-slate-700">
                  <Flame className="w-3.5 h-3.5 text-orange-500" />
                  Trap Chimney Waste Heat
                </span>
                <span className="font-mono font-bold text-slate-900 text-xs bg-slate-100 px-2 py-0.5 rounded-md">
                  +{thermalTuningPct}% heat saved
                </span>
              </div>
              <Slider
                value={[thermalTuningPct]}
                max={30}
                step={5}
                onValueChange={(val) => setThermalTuningPct(val[0])}
              />
            </div>
          </CardContent>
        </Card>

        {/* Selected Interventions Checklist */}
        <Card>
          <CardHeader className="p-4 sm:p-5 pb-2">
            <CardTitle className="text-sm sm:text-base">Selected Solutions & Upgrades</CardTitle>
            <p className="text-[11px] text-slate-400">
              Check or uncheck upgrades to see how overall cost and savings change
            </p>
          </CardHeader>

          <CardContent className="p-4 sm:p-5 pt-2 space-y-2">
            {recommendations.map((rec) => {
              const isActive = activeInterventionIds.includes(rec.id)

              return (
                <button
                  key={rec.id}
                  onClick={() => onToggleIntervention(rec.id)}
                  className={`w-full flex items-center justify-between p-3 rounded-xl border text-left text-xs transition-all ${
                    isActive
                      ? 'bg-emerald-50/70 border-emerald-300 text-emerald-950 font-medium shadow-sm'
                      : 'bg-white border-slate-200 text-slate-500 hover:bg-slate-50'
                  }`}
                >
                  <div className="flex items-center gap-2.5 truncate mr-2">
                    <div
                      className={`w-5 h-5 rounded-md flex items-center justify-center border shrink-0 transition-colors ${
                        isActive
                          ? 'bg-emerald-600 border-emerald-600 text-white'
                          : 'border-slate-300 bg-white'
                      }`}
                    >
                      {isActive && <Check className="w-3 h-3" />}
                    </div>
                    <span className="truncate">{rec.title}</span>
                  </div>

                  <div className="flex items-center gap-2 font-mono text-[11px] shrink-0">
                    <span className="text-slate-400 font-sans">{rec.payback_period_months}mo</span>
                    <span className="font-bold text-emerald-700">
                      {formatCurrency(rec.annual_opex_savings_inr)}/yr
                    </span>
                  </div>
                </button>
              )
            })}
          </CardContent>
        </Card>

      </div>
    </div>
  )
}
