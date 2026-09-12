import React, { useState, useMemo } from 'react'
import type { CircularIntervention } from '@/types/audit'
import {
  Sliders,
  ShieldCheck,
  Plus,
  Sparkles,
  Timer,
  Check,
  LayoutGrid,
  Table,
  Search,
  ArrowUpDown,
  RotateCcw,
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
  const [viewMode, setViewMode] = useState<'grid' | 'table'>('grid')
  const [searchTerm, setSearchTerm] = useState('')
  const [selectedCategory, setSelectedCategory] = useState<string>('all')
  const [sortField, setSortField] = useState<'payback' | 'capex' | 'savings' | 'pollution' | 'roi'>('payback')
  const [sortAsc, setSortAsc] = useState(true)

  const formatCurrency = (amount: number) => {
    return new Intl.NumberFormat('en-IN', {
      style: 'currency',
      currency: 'INR',
      maximumFractionDigits: 0,
    }).format(amount)
  }

  const activeCount = activeInterventionIds.length

  const availableCategories = useMemo(() => {
    const cats = new Set<string>()
    recommendations.forEach((r) => {
      if (r.intervention_type) cats.add(r.intervention_type)
    })
    return Array.from(cats).map((c) => ({
      value: c,
      label: formatInterventionType(c),
    }))
  }, [recommendations])

  const handleSort = (field: 'payback' | 'capex' | 'savings' | 'pollution' | 'roi') => {
    if (sortField === field) {
      setSortAsc(!sortAsc)
    } else {
      setSortField(field)
      setSortAsc(field === 'payback' || field === 'capex')
    }
  }

  const filteredRecommendations = useMemo(() => {
    return recommendations
      .filter((rec) => {
        const matchesCategory =
          selectedCategory === 'all' || rec.intervention_type === selectedCategory
        const term = searchTerm.toLowerCase().trim()
        const matchesSearch =
          !term ||
          rec.title.toLowerCase().includes(term) ||
          rec.description.toLowerCase().includes(term) ||
          rec.target_stage_name.toLowerCase().includes(term) ||
          formatInterventionType(rec.intervention_type).toLowerCase().includes(term)
        return matchesCategory && matchesSearch
      })
      .sort((a, b) => {
        let diff = 0
        switch (sortField) {
          case 'payback':
            diff = a.payback_period_months - b.payback_period_months
            break
          case 'capex':
            diff = a.estimated_capex_inr - b.estimated_capex_inr
            break
          case 'savings':
            diff = b.annual_opex_savings_inr - a.annual_opex_savings_inr
            break
          case 'pollution':
            diff = b.annual_co2_reduction_tonnes - a.annual_co2_reduction_tonnes
            break
          case 'roi':
            diff = b.roi_percentage - a.roi_percentage
            break
          default:
            diff = a.payback_period_months - b.payback_period_months
        }
        return sortAsc ? diff : -diff
      })
  }, [recommendations, selectedCategory, searchTerm, sortField, sortAsc])

  return (
    <div className="space-y-4 sm:space-y-5">
      {/* Header Card with View Switcher */}
      <Card className="border-slate-200 shadow-2xs">
        <CardContent className="p-3.5 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-xl bg-emerald-50 border border-emerald-200 flex items-center justify-center text-emerald-600 shrink-0 shadow-2xs">
              <Sparkles className="w-4 h-4" />
            </div>
            <div>
              <CardTitle className="text-base sm:text-lg text-slate-900">
                Clean Money-Saving Solutions
              </CardTitle>
              <p className="text-[11px] text-slate-500 mt-0.5">
                Ranked by payback velocity and operational savings (fastest payback first)
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 self-start sm:self-auto">
            {/* View Mode Segmented Control */}
            <div className="flex items-center p-0.5 bg-slate-100 rounded-xl border border-slate-200 shrink-0">
              <button
                type="button"
                onClick={() => setViewMode('grid')}
                className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-semibold transition-all ${
                  viewMode === 'grid'
                    ? 'bg-white text-slate-900 shadow-2xs'
                    : 'text-slate-500 hover:text-slate-900'
                }`}
                title="Cards Grid View"
              >
                <LayoutGrid className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Cards</span>
              </button>
              <button
                type="button"
                onClick={() => setViewMode('table')}
                className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-semibold transition-all ${
                  viewMode === 'table'
                    ? 'bg-white text-slate-900 shadow-2xs'
                    : 'text-slate-500 hover:text-slate-900'
                }`}
                title="Tabular Data View"
              >
                <Table className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Table View</span>
              </button>
            </div>

            <Badge variant="success" className="text-xs py-1 px-2.5">
              {recommendations.length} Solutions
            </Badge>

            <Button
              size="sm"
              onClick={onOpenSimulator}
              className="h-8 bg-emerald-600 hover:bg-emerald-700 text-white gap-1.5 shadow-2xs"
            >
              <Sliders className="w-3.5 h-3.5" />
              Test in Simulator ({activeCount})
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Search & Quick Filter Bar */}
      <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-2.5 p-2.5 bg-white border border-slate-200 rounded-xl shadow-2xs text-xs">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            type="text"
            placeholder="Search solutions, process stages, or keywords..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full pl-8 pr-3 py-1.5 bg-slate-50 border border-slate-200 rounded-lg text-slate-900 placeholder:text-slate-400 focus:outline-none focus:bg-white focus:border-emerald-600 transition-colors"
          />
        </div>

        <div className="flex items-center gap-2 overflow-x-auto pb-0.5 sm:pb-0">
          <select
            value={selectedCategory}
            onChange={(e) => setSelectedCategory(e.target.value)}
            className="bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1.5 text-xs text-slate-700 font-semibold focus:outline-none focus:bg-white focus:border-emerald-600 shrink-0"
          >
            <option value="all">All Solution Types ({recommendations.length})</option>
            {availableCategories.map((cat) => (
              <option key={cat.value} value={cat.value}>
                {cat.label}
              </option>
            ))}
          </select>

          <select
            value={`${sortField}-${sortAsc ? 'asc' : 'desc'}`}
            onChange={(e) => {
              const [field, dir] = e.target.value.split('-')
              setSortField(field as any)
              setSortAsc(dir === 'asc')
            }}
            className="bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1.5 text-xs text-slate-700 font-semibold focus:outline-none focus:bg-white focus:border-emerald-600 shrink-0"
          >
            <option value="payback-asc">Sort: Fastest Payback</option>
            <option value="savings-desc">Sort: Highest Yearly Savings</option>
            <option value="pollution-desc">Sort: Highest Pollution Cut</option>
            <option value="capex-asc">Sort: Lowest Setup Cost</option>
            <option value="roi-desc">Sort: Highest ROI %</option>
          </select>
        </div>
      </div>

      {/* Empty State */}
      {filteredRecommendations.length === 0 ? (
        <div className="p-8 text-center bg-white rounded-2xl border border-slate-200 shadow-2xs space-y-3">
          <p className="text-slate-600 text-xs">
            No solutions found matching your search or category filter.
          </p>
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              setSearchTerm('')
              setSelectedCategory('all')
            }}
            className="text-xs h-8 gap-1.5 border-slate-300"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            Reset Filters
          </Button>
        </div>
      ) : viewMode === 'table' ? (
        /* ========================================================================= */
        /* TABULAR DATA VIEW */
        /* ========================================================================= */
        <div className="w-full overflow-hidden rounded-2xl bg-white border border-slate-200 shadow-xs">
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs min-w-[760px]">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 text-[11px] font-bold tracking-wider uppercase">
                  <th className="py-3 px-3.5 sm:px-4">Solution & Target Stage</th>
                  <th
                    className="py-3 px-3 cursor-pointer hover:text-slate-900 transition-colors select-none"
                    onClick={() => handleSort('capex')}
                  >
                    <div className="flex items-center gap-1">
                      Setup Cost
                      <ArrowUpDown className="w-3 h-3 text-slate-400" />
                    </div>
                  </th>
                  <th
                    className="py-3 px-3 cursor-pointer hover:text-slate-900 transition-colors select-none"
                    onClick={() => handleSort('savings')}
                  >
                    <div className="flex items-center gap-1">
                      Yearly Savings
                      <ArrowUpDown className="w-3 h-3 text-slate-400" />
                    </div>
                  </th>
                  <th
                    className="py-3 px-3 cursor-pointer hover:text-slate-900 transition-colors select-none"
                    onClick={() => handleSort('pollution')}
                  >
                    <div className="flex items-center gap-1">
                      Pollution Cut
                      <ArrowUpDown className="w-3 h-3 text-slate-400" />
                    </div>
                  </th>
                  <th
                    className="py-3 px-3 cursor-pointer hover:text-slate-900 transition-colors select-none"
                    onClick={() => handleSort('payback')}
                  >
                    <div className="flex items-center gap-1">
                      Payback & ROI
                      <ArrowUpDown className="w-3 h-3 text-slate-400" />
                    </div>
                  </th>
                  <th className="py-3 px-3 hidden lg:table-cell">Standards</th>
                  <th className="py-3 px-3.5 sm:px-4 text-right">Simulation Plan</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredRecommendations.map((rec) => {
                  const isActive = activeInterventionIds.includes(rec.id)

                  return (
                    <tr
                      key={rec.id}
                      className={`transition-colors ${
                        isActive
                          ? 'bg-emerald-50/50 hover:bg-emerald-50/80 border-l-4 border-l-emerald-600'
                          : 'hover:bg-slate-50/70'
                      }`}
                    >
                      {/* Solution Info */}
                      <td className="py-3.5 px-3.5 sm:px-4">
                        <div className="flex items-center gap-3">
                          <img
                            src={getSolutionImage(rec)}
                            alt={rec.title}
                            className="w-10 h-10 rounded-lg object-cover border border-slate-200 shrink-0 shadow-2xs hidden sm:block"
                            loading="lazy"
                          />
                          <div className="min-w-0">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="font-bold text-slate-900 text-xs sm:text-sm">
                                {rec.title}
                              </span>
                              <Badge
                                variant="outline"
                                className="text-[9px] bg-slate-50 text-slate-600 border-slate-200 py-0"
                              >
                                {formatInterventionType(rec.intervention_type)}
                              </Badge>
                            </div>
                            <p className="text-[11px] text-slate-500 truncate max-w-xs sm:max-w-md mt-0.5">
                              Stage: <span className="font-semibold text-slate-700">{rec.target_stage_name}</span> - {rec.description}
                            </p>
                          </div>
                        </div>
                      </td>

                      {/* Setup Cost */}
                      <td className="py-3.5 px-3 font-mono">
                        <span className="font-bold text-slate-900 block text-xs">
                          {formatCurrency(rec.estimated_capex_inr)}
                        </span>
                        <span className="text-[10px] text-slate-400 font-sans block">One-time CAPEX</span>
                      </td>

                      {/* Yearly Savings */}
                      <td className="py-3.5 px-3 font-mono">
                        <span className="font-bold text-emerald-700 block text-xs">
                          {formatCurrency(rec.annual_opex_savings_inr)}
                        </span>
                        <span className="text-[10px] text-slate-400 font-sans block">/ year saved</span>
                      </td>

                      {/* Pollution Cut */}
                      <td className="py-3.5 px-3 font-mono">
                        <span className="font-bold text-blue-700 block text-xs">
                          {rec.annual_co2_reduction_tonnes} t/yr
                        </span>
                        <span className="text-[10px] text-slate-400 font-sans block">CO2e avoided</span>
                      </td>

                      {/* Payback & ROI */}
                      <td className="py-3.5 px-3">
                        <div className="flex items-center gap-1.5">
                          <span className="font-mono font-bold text-slate-900 text-xs">
                            {rec.payback_period_months} mo
                          </span>
                          <span className="text-[10px] text-emerald-700 font-mono font-bold bg-emerald-50 border border-emerald-200 px-1.5 py-0.5 rounded">
                            {rec.roi_percentage}% ROI
                          </span>
                        </div>
                      </td>

                      {/* Standards */}
                      <td className="py-3.5 px-3 hidden lg:table-cell">
                        <div className="flex flex-wrap gap-1 max-w-[170px]">
                          {rec.applicable_standards.slice(0, 2).map((std) => (
                            <span
                              key={std}
                              className="inline-flex items-center gap-1 text-[9px] font-medium text-slate-600 bg-slate-100 px-1.5 py-0.5 rounded"
                            >
                              <ShieldCheck className="w-2.5 h-2.5 text-slate-400" />
                              {std}
                            </span>
                          ))}
                        </div>
                      </td>

                      {/* Action Button */}
                      <td className="py-3.5 px-3.5 sm:px-4 text-right">
                        <Button
                          size="sm"
                          variant={isActive ? 'default' : 'outline'}
                          className={`h-7 sm:h-8 text-xs px-3 rounded-lg gap-1.5 transition-all ${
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
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        /* ========================================================================= */
        /* CARDS GRID VIEW */
        /* ========================================================================= */
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filteredRecommendations.map((rec) => {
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
      )}
    </div>
  )
}
