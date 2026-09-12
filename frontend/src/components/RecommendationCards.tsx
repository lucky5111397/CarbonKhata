import React from 'react'
import type { CircularIntervention } from '@/types/audit'
import {
  Sliders,
  ShieldCheck,
  Plus,
  Sparkles,
  Timer,
  Check,
} from 'lucide-react'
import { Card, CardTitle, CardContent } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'

interface RecommendationCardsProps {
  recommendations: CircularIntervention[]
  activeInterventionIds: string[];
  onToggleIntervention: (id: string) => void
  onOpenSimulator: () => void
}

const formatInterventionType = (type: string): string => {
  switch (type) {
    case 'heat_recovery':
      return 'Chimney Heat Saver'
    case 'fuel_substitution':
      return 'Clean Crop Pellets'
    case 'steam_recovery':
      return 'Steam & Water Recycler'
    case 'material_circularity':
      return 'Scrap Crusher & Melter'
    case 'sand_reclamation':
      return 'Sand Cleaner'
    case 'water_closed_loop':
      return 'Water Filter Recycler'
    case 'energy_efficiency':
      return 'Energy-Saving Motors'
    case 'renewable_energy':
      return 'Rooftop Solar'
    case 'solvent_recovery':
      return 'Solvent Recycler'
    default:
      return type.replace(/_/g, ' ')
  }
}

const getSolutionImage = (rec: CircularIntervention): string => {
  const id = (rec.id || '').toUpperCase()
  const text = ((rec.title || '') + ' ' + (rec.description || '') + ' ' + (rec.intervention_type || '')).toLowerCase()

  // 1. Steam Condensate Return System
  if (id.includes('INT-STEAM') || text.includes('condensate') || text.includes('steam trap') || text.includes('steam & water')) {
    return '/assets/solution-condensate.jpg'
  }

  // 2. Secondary Scrap Re-melting & Briquetting
  if (id.includes('INT-MAT') || text.includes('scrap') || text.includes('re-melting') || text.includes('briquetting') || text.includes('crusher') || text.includes('swarf') || text.includes('sand')) {
    return '/assets/solution-scrap.jpg'
  }

  // 3. Flue Gas Economizer / Recuperator
  if (id.includes('INT-HEAT') || text.includes('economizer') || text.includes('flue gas') || text.includes('chimney') || text.includes('heat saver') || text.includes('preheater')) {
    return '/assets/solution-heat.jpg'
  }

  // 4. Biomass Pellet Fuel Substitution
  if (id.includes('INT-FUEL') || text.includes('biomass') || text.includes('pellet') || text.includes('crop-waste') || text.includes('briquette')) {
    return '/assets/solution-biomass.jpg'
  }

  // 5. Water & Effluent Recycling (ZLD, RO, UF)
  if (id.includes('INT-WATER') || text.includes('water') || text.includes('effluent') || text.includes('filter recycler') || text.includes('zld') || text.includes('membrane') || text.includes('reverse osmosis')) {
    return '/assets/solution-water.jpg'
  }

  // 6. Super-Premium Motors & VFDs
  if (id.includes('INT-VFD') || text.includes('vfd') || text.includes('motor') || text.includes('variable frequency') || text.includes('energy-saving')) {
    return '/assets/solution-vfd.jpg'
  }

  // 7. Rooftop Solar PV & Storage
  if (id.includes('INT-SOLAR') || text.includes('solar') || text.includes('rooftop') || text.includes('photovoltaic')) {
    return '/assets/solution-solar.jpg'
  }

  // 8. Fractional Solvent Recovery
  if (id.includes('INT-SOLVENT') || text.includes('solvent') || text.includes('distillation') || text.includes('chemical & solvent') || text.includes('scrubber')) {
    return '/assets/solution-solvent.jpg'
  }

  return '/assets/solution-heat.jpg'
}

export const RecommendationCards: React.FC<RecommendationCardsProps> = ({
  recommendations,
  activeInterventionIds,
  onToggleIntervention,
  onOpenSimulator,
}) => {
  const formatCurrency = (amount: number) => {
    return new Intl.NumberFormat('en-IN', {
      style: 'currency',
      currency: 'INR',
      maximumFractionDigits: 0,
    }).format(amount)
  }

  const activeCount = activeInterventionIds.length

  return (
    <div className="space-y-4 sm:space-y-6">
      {/* Header Card */}
      <Card>
        <CardContent className="p-4 sm:p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-xl bg-emerald-50 border border-emerald-200 flex items-center justify-center text-emerald-600 shrink-0">
              <Sparkles className="w-4 h-4" />
            </div>
            <div>
              <CardTitle className="text-base sm:text-lg">
                Clean Money-Saving Solutions
              </CardTitle>
              <p className="text-[11px] text-slate-400 mt-0.5">
                Ranked by how quickly you get your investment money back (fastest payback first)
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 self-start sm:self-auto">
            <Badge variant="success" className="text-xs py-1 px-2.5">
              {recommendations.length} Solutions
            </Badge>
            <Button
              size="sm"
              onClick={onOpenSimulator}
              className="h-8 bg-emerald-600 hover:bg-emerald-700 text-white gap-1.5"
            >
              <Sliders className="w-3.5 h-3.5" />
              Test in Simulator ({activeCount})
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Solutions Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {recommendations.map((rec) => {
          const isActive = activeInterventionIds.includes(rec.id)

          return (
            <Card
              key={rec.id}
              className={`overflow-hidden transition-all duration-200 ${
                isActive
                  ? 'border-emerald-500 ring-2 ring-emerald-500/20 shadow-md'
                  : 'hover:border-slate-300 hover:shadow-sm'
              }`}
            >
              {/* Solution Photo Banner */}
              <div className="relative h-40 w-full overflow-hidden bg-slate-100">
                <img
                  src={getSolutionImage(rec)}
                  alt={rec.title}
                  className="w-full h-full object-cover transition-transform duration-300 hover:scale-105"
                  loading="lazy"
                />
                <div className="absolute inset-0 bg-gradient-to-t from-slate-950/75 via-slate-950/20 to-transparent" />
                <div className="absolute top-2.5 left-2.5">
                  <span className="text-[10px] font-semibold text-white bg-slate-950/60 backdrop-blur-md px-2 py-0.5 rounded-md border border-white/10">
                    {rec.target_stage_name}
                  </span>
                </div>
                <div className="absolute top-2.5 right-2.5">
                  <Badge
                    variant={isActive ? 'success' : 'outline'}
                    className={`text-[10px] capitalize backdrop-blur-md ${
                      isActive
                        ? 'bg-emerald-600 text-white border-transparent'
                        : 'bg-white/90 text-slate-900 border-white/40'
                    }`}
                  >
                    {formatInterventionType(rec.intervention_type)}
                  </Badge>
                </div>
                <div className="absolute bottom-2 left-3 right-3 flex items-center justify-between text-white text-[11px] font-mono">
                  <span className="font-bold flex items-center gap-1">
                    <Sparkles className="w-3 h-3 text-emerald-400" /> Cuts {rec.annual_co2_reduction_tonnes} t smoke/yr
                  </span>
                  <span className="text-emerald-300 font-bold bg-emerald-950/60 px-1.5 py-0.5 rounded border border-emerald-500/30">
                    {rec.roi_percentage}% ROI
                  </span>
                </div>
              </div>

              <CardContent className="p-4 sm:p-5 flex flex-col justify-between space-y-3.5">
                {/* Title */}
                <div>
                  <h3 className="font-bold text-slate-950 text-sm leading-snug">
                    {rec.title}
                  </h3>
                  <p className="text-[11px] text-slate-500 mt-1 line-clamp-2 leading-relaxed">
                    {rec.description}
                  </p>
                </div>

                {/* Visual Financial & Carbon KPI Strip */}
                <div className="grid grid-cols-3 gap-2 bg-slate-50 border border-slate-100 p-2.5 rounded-xl font-mono text-center">
                  <div>
                    <span className="text-[9px] uppercase font-bold text-slate-400 block font-sans">
                      Setup Cost
                    </span>
                    <span className="text-xs font-black text-slate-900 block mt-0.5">
                      {formatCurrency(rec.estimated_capex_inr)}
                    </span>
                  </div>
                  <div>
                    <span className="text-[9px] uppercase font-bold text-emerald-700 block font-sans">
                      Yearly Savings
                    </span>
                    <span className="text-xs font-black text-emerald-700 block mt-0.5">
                      {formatCurrency(rec.annual_opex_savings_inr)}
                    </span>
                  </div>
                  <div>
                    <span className="text-[9px] uppercase font-bold text-blue-700 block font-sans">
                      Pollution Cut
                    </span>
                    <span className="text-xs font-black text-blue-700 block mt-0.5">
                      {rec.annual_co2_reduction_tonnes} t/yr
                    </span>
                  </div>
                </div>

                {/* Bottom Bar: Payback Pill & Toggle Button */}
                <div className="pt-2 border-t border-slate-100 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 text-[11px] font-bold text-slate-700 font-mono">
                    <Timer className="w-3.5 h-3.5 text-emerald-600" />
                    <span>Pays back in {rec.payback_period_months} months</span>
                  </div>

                  <Button
                    size="sm"
                    variant={isActive ? 'default' : 'outline'}
                    className={`h-8 text-xs px-3 rounded-xl gap-1.5 transition-all ${
                      isActive
                        ? 'bg-emerald-600 hover:bg-emerald-700 text-white'
                        : 'text-slate-700 hover:bg-emerald-50 hover:text-emerald-800'
                    }`}
                    onClick={() => onToggleIntervention(rec.id)}
                  >
                    {isActive ? (
                      <>
                        <Check className="w-3.5 h-3.5" />
                        In Plan
                      </>
                    ) : (
                      <>
                        <Plus className="w-3.5 h-3.5" />
                        Add to Plan
                      </>
                    )}
                  </Button>
                </div>

                {/* Standards Pills */}
                <div className="flex flex-wrap items-center gap-1 pt-0.5">
                  {rec.applicable_standards.map((std) => (
                    <span
                      key={std}
                      className="inline-flex items-center gap-1 text-[9px] font-medium text-slate-500 bg-slate-100/90 px-1.5 py-0.5 rounded-md"
                    >
                      <ShieldCheck className="w-2.5 h-2.5 text-slate-400" />
                      {std}
                    </span>
                  ))}
                </div>
              </CardContent>
            </Card>
          )
        })}
      </div>
    </div>
  )
}
