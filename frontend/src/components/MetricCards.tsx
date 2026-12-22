import React from 'react'
import type { AuditResult } from '@/types/audit'
import {
  Flame,
  Zap,
  RefreshCw,
  Info,
  Scale,
  Sparkles,
} from 'lucide-react'
import { Card, CardContent } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Progress } from '@/components/ui/progress'
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from '@/components/ui/tooltip'

interface MetricCardsProps {
  auditResult: AuditResult
}

const getSectorImage = (industry: string) => {
  const ind = (industry || '').toLowerCase()
  if (ind.includes('steel') || ind.includes('foundry') || ind.includes('metal')) {
    return '/assets/sector-steel.jpg'
  }
  if (ind.includes('chem') || ind.includes('pharma')) {
    return '/assets/sector-chemical.jpg'
  }
  if (ind.includes('dairy') || ind.includes('food') || ind.includes('agro')) {
    return '/assets/sector-dairy.jpg'
  }
  return '/assets/sector-textile.jpg'
}

export const MetricCards: React.FC<MetricCardsProps> = ({ auditResult }) => {
  const {
    total_emissions_co2e_tonnes,
    scope1_percentage,
    scope2_percentage,
    scope3_percentage,
    scope1_total_kg,
    scope2_total_kg,
    scope3_total_kg,
    emission_intensity_kg_per_unit,
    circularity_index,
    hotspots,
    facility_name,
    location,
    industry_type,
    reporting_period,
  } = auditResult

  return (
    <TooltipProvider delayDuration={150}>
      <div className="space-y-4">
        {/* Compact Facility Header Card */}
        <Card className="border-slate-200/80 bg-white overflow-hidden">
          <CardContent className="p-4 sm:p-5 flex flex-col md:flex-row md:items-center justify-between gap-3.5">
            <div className="flex items-center gap-3.5">
              <div className="relative shrink-0">
                <img
                  src={getSectorImage(industry_type)}
                  alt={industry_type}
                  className="w-14 h-14 sm:w-16 sm:h-16 rounded-2xl object-cover border border-slate-200 shadow-sm"
                />
                <img
                  src="/carbonkhata-logo.png"
                  alt="CarbonKhata"
                  className="w-5 h-5 rounded-md object-contain border border-white p-0.5 bg-white shadow-xs absolute -bottom-1 -right-1"
                />
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h1 className="text-base sm:text-lg font-bold text-slate-950 tracking-tight">
                    {facility_name}
                  </h1>
                  <Badge variant="outline" className="text-[10px] uppercase font-bold text-slate-700 bg-slate-50">
                    {industry_type}
                  </Badge>
                  <Badge variant="hotspot" className="text-[10px]">
                    {hotspots.length} Big Pollution Spots
                  </Badge>
                </div>
                <p className="text-[11px] text-slate-500 mt-0.5">
                  {location} (Period: {reporting_period})
                </p>
              </div>
            </div>

            {/* Quick Status Badges */}
            <div className="flex items-center gap-2 text-xs self-start md:self-auto">
              <div className="bg-slate-50 border border-slate-200 px-3 py-1.5 rounded-xl flex items-center gap-2">
                <span className="text-[10px] text-slate-400 font-semibold uppercase">State Grid Power:</span>
                <span className="font-mono font-bold text-slate-700 text-xs">0.81 kg CO2/unit</span>
              </div>
              <div className="bg-emerald-50 border border-emerald-200 px-3 py-1.5 rounded-xl flex items-center gap-1.5 text-emerald-800 font-bold text-xs">
                <Sparkles className="w-3.5 h-3.5 text-emerald-600" />
                <span>Meets Govt Green Standards</span>
              </div>
            </div>
          </CardContent>
        </Card>

        {/* 4 Visual Glanceable KPI Cards */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-5">
          
          {/* Card 1: Gross Carbon Footprint */}
          <Card className="hover:border-slate-300 hover:shadow-md transition-all">
            <CardContent className="p-5 sm:p-6 flex flex-col justify-between h-full space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
                  Total Monthly Smoke & CO2
                </span>
                <Tooltip>
                  <TooltipTrigger asChild>
                    <button className="text-slate-400 hover:text-slate-600">
                      <Info className="w-3.5 h-3.5" />
                    </button>
                  </TooltipTrigger>
                  <TooltipContent>
                    Total greenhouse gas smoke produced by this factory each month from burning fuel, electricity, and raw materials.
                  </TooltipContent>
                </Tooltip>
              </div>

              <div>
                <div className="flex items-baseline gap-1.5">
                  <span className="text-2xl sm:text-3xl font-black text-slate-950 font-mono tracking-tight">
                    {total_emissions_co2e_tonnes.toFixed(1)}
                  </span>
                  <span className="text-xs font-semibold text-slate-500">tonnes CO2 / mo</span>
                </div>
                
                {/* Visual Scope Split Bar */}
                <div className="mt-3 space-y-1">
                  <div className="flex h-2 w-full overflow-hidden rounded-full bg-slate-100">
                    <div
                      style={{ width: `${scope1_percentage}%` }}
                      className="bg-orange-500 transition-all"
                      title={`Boiler Fuel: ${scope1_percentage}%`}
                    />
                    <div
                      style={{ width: `${scope2_percentage}%` }}
                      className="bg-amber-500 transition-all"
                      title={`Grid Power: ${scope2_percentage}%`}
                    />
                    <div
                      style={{ width: `${scope3_percentage}%` }}
                      className="bg-blue-500 transition-all"
                      title={`Raw Materials: ${scope3_percentage}%`}
                    />
                  </div>
                  <div className="flex justify-between text-[10px] text-slate-400 font-mono">
                    <span className="text-orange-600 font-semibold">S1 Fuel: {scope1_percentage}%</span>
                    <span className="text-amber-600 font-semibold">S2 Power: {scope2_percentage}%</span>
                    <span className="text-blue-600 font-semibold">S3 Materials: {scope3_percentage}%</span>
                  </div>
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Card 2: Thermal & Electric Breakdown */}
          <Card className="hover:border-slate-300 hover:shadow-md transition-all">
            <CardContent className="p-5 sm:p-6 flex flex-col justify-between h-full space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
                  Boiler Fuel vs. Electricity
                </span>
                <div className="flex items-center gap-1">
                  <Flame className="w-3.5 h-3.5 text-orange-500" />
                  <Zap className="w-3.5 h-3.5 text-amber-500" />
                </div>
              </div>

              <div>
                <div className="grid grid-cols-2 gap-2 text-left">
                  <div className="bg-orange-50/70 border border-orange-200/60 p-2.5 rounded-xl">
                    <span className="text-[10px] text-orange-700 font-bold block uppercase">Boiler Fuel (S1)</span>
                    <span className="text-base sm:text-lg font-black text-orange-950 font-mono">
                      {(scope1_total_kg / 1000).toFixed(1)}
                    </span>
                    <span className="text-[10px] text-orange-600 block">tonnes CO2</span>
                  </div>
                  <div className="bg-amber-50/70 border border-amber-200/60 p-2.5 rounded-xl">
                    <span className="text-[10px] text-amber-700 font-bold block uppercase">Grid Power (S2)</span>
                    <span className="text-base sm:text-lg font-black text-amber-950 font-mono">
                      {(scope2_total_kg / 1000).toFixed(1)}
                    </span>
                    <span className="text-[10px] text-amber-600 block">tonnes CO2</span>
                  </div>
                </div>

                <div className="mt-2.5 text-right">
                  <span className="text-[10px] text-slate-500 font-mono">
                    Raw Materials & Waste (S3): {(scope3_total_kg / 1000).toFixed(1)} t
                  </span>
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Card 3: Circularity Index */}
          <Card className="hover:border-slate-300 hover:shadow-md transition-all">
            <CardContent className="p-5 sm:p-6 flex flex-col justify-between h-full space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
                  Material Recycling Score
                </span>
                <span className="p-1.5 rounded-lg bg-emerald-50 text-emerald-600 border border-emerald-200">
                  <RefreshCw className="w-3.5 h-3.5" />
                </span>
              </div>

              <div>
                <div className="flex items-baseline justify-between">
                  <div className="flex items-baseline gap-1">
                    <span className="text-2xl sm:text-3xl font-black text-emerald-600 font-mono">
                      {circularity_index}
                    </span>
                    <span className="text-xs text-slate-400 font-medium">/ 100</span>
                  </div>
                  <Badge variant={circularity_index < 25 ? 'destructive' : 'success'} className="text-[10px]">
                    {circularity_index < 25 ? 'Needs Recycling' : 'Partial Reuse Loop'}
                  </Badge>
                </div>

                <div className="mt-3">
                  <Progress value={circularity_index} className="h-2" />
                  <div className="flex justify-between text-[10px] text-slate-400 mt-1">
                    <span>Zero Recycling (0)</span>
                    <span className="text-emerald-600 font-semibold">Ideal Target (80+)</span>
                  </div>
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Card 4: Emission Intensity */}
          <Card className="hover:border-slate-300 hover:shadow-md transition-all">
            <CardContent className="p-5 sm:p-6 flex flex-col justify-between h-full space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
                  Pollution per Kg of Product
                </span>
                <Scale className="w-3.5 h-3.5 text-slate-400" />
              </div>

              <div>
                <div className="flex items-baseline gap-1.5">
                  <span className="text-2xl sm:text-3xl font-black text-slate-950 font-mono">
                    {emission_intensity_kg_per_unit.toFixed(2)}
                  </span>
                  <span className="text-xs font-semibold text-slate-500">kg CO2 / kg product</span>
                </div>

                <div className="mt-3 bg-slate-50 border border-slate-100 p-2.5 rounded-xl flex items-center justify-between text-[11px]">
                  <span className="text-slate-500 font-medium">Finished Goods Output</span>
                  <span className="font-mono font-bold text-slate-800">
                    {auditResult.total_production_output_kg.toLocaleString()} kg/mo
                  </span>
                </div>
              </div>
            </CardContent>
          </Card>

        </div>
      </div>
    </TooltipProvider>
  )
}
