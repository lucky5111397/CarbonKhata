import React, { useState, useRef, useEffect } from 'react'
import type { AuditInput, ProcessStage, ParsedBillResponse, QuickEstimateRequest } from '@/types/audit'
import { parseAuditCSV } from '@/services/csvParser'
import { parseUtilityBill, generateQuickEstimate } from '@/services/api'
import {
  Plus,
  Trash2,
  Check,
  Upload,
  FileSpreadsheet,
  Download,
  Sparkles,
  CheckCircle2,
  Loader2,
  Zap,
  Flame,
  Factory,
  Sliders,
  Building2,
  MapPin,
  Clock,
  AlertTriangle,
  AlertCircle,
  Info,
  RotateCcw,
} from 'lucide-react'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'

interface AuditWizardProps {
  isOpen: boolean
  onClose: () => void
  auditInput: AuditInput
  onSaveAudit: (updated: AuditInput) => void
}

type WizardMode = 'quick' | 'bill' | 'advanced'

const GUJARAT_CLUSTERS = [
  'Surat (Pandesara / Sachin GIDC)',
  'Rajkot (Aji / Metoda GIDC)',
  'Ankleshwar (Chemical GIDC)',
  'Vapi (Industrial GIDC)',
  'Ahmedabad (Vatva / Naroda GIDC)',
  'Morbi (Ceramic Industrial Zone)',
  'Vadodara (Makarpura GIDC)',
]

const SECTORS = [
  {
    key: 'textile',
    name: 'Textile & Dyeing',
    stagesText: 'Boilers, Jet Dyeing, Stenter Finishing, ETP',
    image: '/assets/sector-textile.jpg',
    defaultPowerInr: 280000,
    defaultFuel: 'coal',
    defaultFuelInr: 150000,
  },
  {
    key: 'foundry',
    name: 'Metal Casting & Foundry',
    stagesText: 'Induction Furnaces, Sand Molds, Pouring, Fettling',
    image: '/assets/sector-steel.jpg',
    defaultPowerInr: 450000,
    defaultFuel: 'none',
    defaultFuelInr: 0,
  },
  {
    key: 'chemical',
    name: 'Chemical & Intermediates',
    stagesText: 'Reaction Vessels, Distillation, Scrubbers, MEE',
    image: '/assets/sector-chemical.jpg',
    defaultPowerInr: 360000,
    defaultFuel: 'natural_gas',
    defaultFuelInr: 180000,
  },
  {
    key: 'food_processing',
    name: 'Food & Dairy Processing',
    stagesText: 'Boilers, Pasteurization, Cold Storage, CIP',
    image: '/assets/sector-dairy.jpg',
    defaultPowerInr: 220000,
    defaultFuel: 'biomass',
    defaultFuelInr: 90000,
  },
  {
    key: 'engineering',
    name: 'Engineering & Plastics',
    stagesText: 'Injection Molding, Compressors, Annealing, Assembly',
    image: '/assets/sector-steel.jpg',
    defaultPowerInr: 240000,
    defaultFuel: 'none',
    defaultFuelInr: 0,
  },
]

const FUEL_RATES: Record<string, { price: number; unit: string; label: string }> = {
  coal: { price: 7.5, unit: 'kg', label: 'Steam Coal (Grade G11)' },
  natural_gas: { price: 52.0, unit: 'm3', label: 'Natural Gas (PNG)' },
  diesel: { price: 92.0, unit: 'L', label: 'High Speed Diesel (HSD)' },
  biomass: { price: 6.0, unit: 'kg', label: 'Biomass Briquettes' },
  none: { price: 0, unit: 'kg', label: 'None (All Electric)' },
}

const GERC_KWH_RATE = 8.42
const STORAGE_KEY = 'ecospot_wizard_quick_inputs'

export const AuditWizard: React.FC<AuditWizardProps> = ({
  isOpen,
  onClose,
  auditInput,
  onSaveAudit,
}) => {
  const [mode, setMode] = useState<WizardMode>('quick')

  // Quick setup form state
  const [quickFacilityName, setQuickFacilityName] = useState(auditInput.facility_name || 'My Industrial Facility')
  const [quickLocation, setQuickLocation] = useState(auditInput.location || GUJARAT_CLUSTERS[0])
  const [quickSector, setQuickSector] = useState(auditInput.industry_type || 'textile')
  
  // Power state
  const [powerInputType, setPowerInputType] = useState<'inr' | 'kwh'>('inr')
  const [powerInr, setPowerInr] = useState<number>(280000)
  const [powerKwh, setPowerKwh] = useState<number>(33250)

  // Fuel state
  const [fuelType, setFuelType] = useState<string>('coal')
  const [fuelInputType, setFuelInputType] = useState<'inr' | 'qty'>('inr')
  const [fuelInr, setFuelInr] = useState<number>(150000)
  const [fuelQty, setFuelQty] = useState<number>(20000)

  // Production state
  const [outputTonnes, setOutputTonnes] = useState<number>(50)
  const [shiftHours, setShiftHours] = useState<number>(16)
  const [isGeneratingQuick, setIsGeneratingQuick] = useState(false)

  // Advanced / Raw Machinery state
  const [formData, setFormData] = useState<AuditInput>(
    JSON.parse(JSON.stringify(auditInput))
  )
  const [csvError, setCsvError] = useState<string | null>(null)
  const [billError, setBillError] = useState<string | null>(null)
  const [isExtractingBill, setIsExtractingBill] = useState(false)
  const [parsedBill, setParsedBill] = useState<ParsedBillResponse | null>(null)

  const fileInputRef = useRef<HTMLInputElement>(null)
  const billInputRef = useRef<HTMLInputElement>(null)

  // Load persistent inputs on open or when auditInput changes
  useEffect(() => {
    if (!isOpen) return

    setFormData(JSON.parse(JSON.stringify(auditInput)))
    setCsvError(null)
    setBillError(null)
    setParsedBill(null)

    // Check if saved state in localStorage matches this facility
    try {
      const savedRaw = localStorage.getItem(STORAGE_KEY)
      if (savedRaw) {
        const saved = JSON.parse(savedRaw)
        if (saved && saved.facilityName === auditInput.facility_name) {
          setQuickFacilityName(saved.facilityName || auditInput.facility_name)
          setQuickLocation(saved.location || auditInput.location || GUJARAT_CLUSTERS[0])
          setQuickSector(saved.sector || auditInput.industry_type || 'textile')
          setPowerInr(Number(saved.powerInr) || 280000)
          setPowerKwh(Number(saved.powerKwh) || Math.round(Number(saved.powerInr || 280000) / GERC_KWH_RATE))
          setPowerInputType(saved.powerInputType || 'inr')
          setFuelType(saved.fuelType || 'coal')
          setFuelInr(Number(saved.fuelInr) || 150000)
          setFuelQty(Number(saved.fuelQty) || 20000)
          setFuelInputType(saved.fuelInputType || 'inr')
          setOutputTonnes(Number(saved.outputTonnes) || 50)
          setShiftHours(Number(saved.shiftHours) || 16)
          return
        }
      }
    } catch {
      // ignore storage read issues
    }

    // Otherwise derive from current auditInput stages
    setQuickFacilityName(auditInput.facility_name || 'My Industrial Facility')
    setQuickLocation(auditInput.location || GUJARAT_CLUSTERS[0])
    setQuickSector(auditInput.industry_type || 'textile')

    if (auditInput.stages && auditInput.stages.length > 0) {
      const totalKwh = Math.round(
        auditInput.stages.reduce((sum, s) => sum + (s.electricity_kwh || 0), 0)
      )
      const fuelStage = auditInput.stages.find((s) => s.fuel_type && s.fuel_type !== 'none')
      const activeFuel = fuelStage?.fuel_type || 'none'
      const totalFuelAmount = Math.round(
        auditInput.stages.reduce(
          (sum, s) => sum + (s.fuel_type !== 'none' ? s.fuel_consumption_amount || 0 : 0),
          0
        )
      )
      const maxOutputKg = Math.max(
        ...auditInput.stages.map((s) => s.monthly_production_output_kg || 0),
        10000
      )
      const derivedShifts = Math.max(
        8,
        Math.min(
          24,
          Math.round((auditInput.stages[0]?.operating_hours_per_month || 416) / 26)
        )
      )

      const resolvedKwh = totalKwh > 0 ? totalKwh : 33250
      setPowerKwh(resolvedKwh)
      setPowerInr(Math.round(resolvedKwh * GERC_KWH_RATE))

      setFuelType(activeFuel)
      const fuelPrice = FUEL_RATES[activeFuel]?.price || 7.5
      setFuelQty(totalFuelAmount)
      setFuelInr(Math.round(totalFuelAmount * fuelPrice))

      setOutputTonnes(Math.max(5, Math.round(maxOutputKg / 1000)))
      setShiftHours(derivedShifts)
    }
  }, [isOpen, auditInput])

  // Save changes to localStorage whenever quick inputs change
  useEffect(() => {
    if (!isOpen) return
    try {
      const dataToSave = {
        facilityName: quickFacilityName,
        location: quickLocation,
        sector: quickSector,
        powerInr,
        powerKwh,
        powerInputType,
        fuelType,
        fuelInr,
        fuelQty,
        fuelInputType,
        outputTonnes,
        shiftHours,
      }
      localStorage.setItem(STORAGE_KEY, JSON.stringify(dataToSave))
    } catch {
      // ignore storage quota issues
    }
  }, [
    isOpen,
    quickFacilityName,
    quickLocation,
    quickSector,
    powerInr,
    powerKwh,
    powerInputType,
    fuelType,
    fuelInr,
    fuelQty,
    fuelInputType,
    outputTonnes,
    shiftHours,
  ])

  // Sync Power INR <-> kWh
  const handlePowerInrChange = (val: number) => {
    const safeVal = Math.max(0, isNaN(val) ? 0 : val)
    setPowerInr(safeVal)
    setPowerKwh(Math.round(safeVal / GERC_KWH_RATE))
  }

  const handlePowerKwhChange = (val: number) => {
    const safeVal = Math.max(0, isNaN(val) ? 0 : val)
    setPowerKwh(safeVal)
    setPowerInr(Math.round(safeVal * GERC_KWH_RATE))
  }

  // Sync Fuel INR <-> Quantity
  const handleFuelInrChange = (val: number) => {
    const safeVal = Math.max(0, isNaN(val) ? 0 : val)
    setFuelInr(safeVal)
    const price = FUEL_RATES[fuelType]?.price || 7.5
    setFuelQty(price > 0 ? Math.round(safeVal / price) : 0)
  }

  const handleFuelQtyChange = (val: number) => {
    const safeVal = Math.max(0, isNaN(val) ? 0 : val)
    setFuelQty(safeVal)
    const price = FUEL_RATES[fuelType]?.price || 7.5
    setFuelInr(Math.round(safeVal * price))
  }

  const handleFuelTypeChange = (newType: string) => {
    setFuelType(newType)
    const price = FUEL_RATES[newType]?.price || 0
    if (newType === 'none') {
      setFuelInr(0)
      setFuelQty(0)
    } else {
      const defaultQty = newType === 'coal' ? 20000 : newType === 'natural_gas' ? 3500 : 2500
      setFuelQty(defaultQty)
      setFuelInr(Math.round(defaultQty * price))
    }
  }

  const handleSectorSelect = (sectorKey: string) => {
    setQuickSector(sectorKey)
  }

  const handleResetSectorDefaults = () => {
    const sectorConfig = SECTORS.find((s) => s.key === quickSector)
    if (sectorConfig) {
      handlePowerInrChange(sectorConfig.defaultPowerInr)
      handleFuelTypeChange(sectorConfig.defaultFuel)
      if (sectorConfig.defaultFuelInr > 0) {
        handleFuelInrChange(sectorConfig.defaultFuelInr)
      }
    }
  }

  // Real-time validation
  const electricityErrors: string[] = []
  const electricityWarnings: string[] = []

  if (powerInr <= 0 || powerKwh <= 0) {
    electricityErrors.push('Electricity spend cannot be zero. Manufacturing plants require active grid power.')
  } else if (outputTonnes > 0) {
    const kwhPerTonne = powerKwh / outputTonnes
    if (kwhPerTonne < 40) {
      electricityWarnings.push(
        `Unusually low power (${powerKwh.toLocaleString()} kWh for ${outputTonnes} tonnes). Typical SME plants require at least 150-400 kWh per tonne.`
      )
    } else if (kwhPerTonne > 4500) {
      electricityWarnings.push(
        `High electricity intensity (${Math.round(kwhPerTonne).toLocaleString()} kWh/tonne). Please check if monthly rupees or units were entered correctly.`
      )
    }
  }

  const fuelErrors: string[] = []
  const fuelWarnings: string[] = []

  if (fuelType !== 'none') {
    if (fuelInr <= 0 || fuelQty <= 0) {
      fuelErrors.push(
        `Fuel is selected (${FUEL_RATES[fuelType]?.label}) but consumption is 0. Please enter your monthly fuel bill or choose 'All Electric'.`
      )
    }
    if (fuelType === 'diesel' && fuelInr > 80000) {
      fuelWarnings.push(
        `High Diesel Expense: Diesel at ₹92/L is very costly for continuous boiler baseload (₹${fuelInr.toLocaleString()}/mo). Gujarat industrial facilities typically use Piped Gas (PNG) or Steam Coal, reserving diesel for standby generators.`
      )
    }
    if (fuelType === 'coal' && outputTonnes > 0 && fuelQty > outputTonnes * 1000 * 2.5) {
      fuelWarnings.push(
        `High Fuel Ratio: ${fuelQty.toLocaleString()} kg coal for ${outputTonnes} tonnes output indicates severe boiler thermal loss or an input error.`
      )
    }
  } else {
    if (quickSector === 'textile' || quickSector === 'chemical') {
      fuelWarnings.push(
        'Notice: Textile dyeing and chemical plants typically depend on steam boilers (Coal, Gas, or Biomass). Running 100% electric boilers substantially inflates electricity costs.'
      )
    }
  }

  const productionErrors: string[] = []
  if (outputTonnes <= 0) {
    productionErrors.push('Monthly production output must be at least 1 tonne.')
  }

  const facilityErrors: string[] = []
  if (!quickFacilityName.trim()) {
    facilityErrors.push('Facility or company name cannot be empty.')
  }

  const hasBlockingErrors =
    electricityErrors.length > 0 ||
    fuelErrors.length > 0 ||
    productionErrors.length > 0 ||
    facilityErrors.length > 0

  const handleQuickSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (hasBlockingErrors) return

    setIsGeneratingQuick(true)
    try {
      const req: QuickEstimateRequest = {
        facility_name: quickFacilityName.trim() || 'Gujarat Industrial Facility',
        industry_type: quickSector,
        location: quickLocation,
        monthly_electricity_kwh: powerKwh,
        monthly_electricity_bill_inr: powerInr,
        fuel_type: fuelType,
        monthly_fuel_amount: fuelType === 'none' ? 0 : fuelQty,
        monthly_fuel_spend_inr: fuelType === 'none' ? 0 : fuelInr,
        fuel_unit: FUEL_RATES[fuelType]?.unit || 'kg',
        monthly_production_output_kg: outputTonnes * 1000,
        shift_hours_per_day: shiftHours,
      }
      const estimated = await generateQuickEstimate(req)
      onSaveAudit(estimated)
      onClose()
    } catch (err: any) {
      alert(err.message || 'Failed to generate factory model.')
    } finally {
      setIsGeneratingQuick(false)
    }
  }

  // Advanced stage changes
  const handleStageChange = (
    index: number,
    field: keyof ProcessStage,
    value: any
  ) => {
    const updatedStages = [...formData.stages]
    updatedStages[index] = { ...updatedStages[index], [field]: value }
    setFormData({ ...formData, stages: updatedStages })
  }

  const handleAddStage = () => {
    const newStage: ProcessStage = {
      id: `stg-custom-${Date.now().toString().slice(-4)}`,
      name: 'New Manufacturing Stage',
      category: 'thermal',
      fuel_type: 'coal',
      fuel_consumption_amount: 5000,
      fuel_unit: 'kg',
      electricity_kwh: 4500,
      raw_materials: [],
      waste_streams: [],
      operating_hours_per_month: 400,
      monthly_production_output_kg: 10000,
    }
    setFormData({ ...formData, stages: [...formData.stages, newStage] })
  }

  const handleRemoveStage = (index: number) => {
    const updatedStages = formData.stages.filter((_, i) => i !== index)
    setFormData({ ...formData, stages: updatedStages })
  }

  const handleCSVUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    setCsvError(null)
    if (e.target.files && e.target.files[0]) {
      const file = e.target.files[0]
      const reader = new FileReader()
      reader.onload = (event) => {
        try {
          const content = event.target?.result as string
          const parsed = parseAuditCSV(
            content,
            file.name.replace('.csv', ''),
            formData.industry_type
          )
          setFormData(parsed)
        } catch (err: any) {
          setCsvError(err.message || 'Failed to parse CSV file.')
        }
      }
      reader.readAsText(file)
    }
  }

  const handleBillUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    setBillError(null)
    if (e.target.files && e.target.files[0]) {
      const file = e.target.files[0]
      setIsExtractingBill(true)
      try {
        const result = await parseUtilityBill(file)
        setParsedBill(result)
      } catch (err: any) {
        setBillError(err.message || 'Failed to extract utility bill data.')
      } finally {
        setIsExtractingBill(false)
      }
    }
  }

  const handleApplyExtractedBill = () => {
    if (!parsedBill) return
    const updated: AuditInput = {
      ...formData,
      facility_name: parsedBill.consumer_name,
      stages: parsedBill.suggested_stages,
    }
    setFormData(updated)
    onSaveAudit(updated)
    onClose()
  }

  const triggerDownload = (url: string, filename: string) => {
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
  }

  const handleAdvancedSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    onSaveAudit(formData)
    onClose()
  }

  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="w-[96vw] sm:w-[92vw] md:w-[90vw] max-w-4xl h-[92vh] max-h-[92vh] p-0 overflow-hidden border border-slate-200 shadow-2xl flex flex-col rounded-2xl bg-white">
        {/* Modal Header */}
        <DialogHeader className="p-3.5 sm:p-5 pr-12 sm:pr-14 pb-3 border-b border-slate-100 bg-white shrink-0">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div className="flex items-center gap-2.5 min-w-0">
              <div className="w-8 h-8 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-700 flex items-center justify-center shrink-0">
                <Factory className="w-4 h-4" />
              </div>
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <DialogTitle className="text-sm sm:text-base text-slate-950 font-bold truncate">
                    Factory Onboarding & Machinery Setup
                  </DialogTitle>
                  <Badge variant="outline" className="text-[9px] sm:text-[10px] text-emerald-700 bg-emerald-50 border-emerald-200 font-mono shrink-0">
                    GERC HTP-I Calibrated
                  </Badge>
                </div>
                <p className="text-[11px] sm:text-xs text-slate-500 truncate">
                  Onboard a new company or customize operational energy and process flows
                </p>
              </div>
            </div>
          </div>

          {/* Mode Selector Navigation */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-1.5 p-1 bg-slate-100/90 rounded-xl border border-slate-200/80 mt-2.5 sm:mt-3">
            <button
              type="button"
              onClick={() => setMode('quick')}
              className={`flex items-center justify-center gap-1.5 py-1.5 sm:py-2 px-2.5 rounded-lg text-xs font-semibold transition-all ${
                mode === 'quick'
                  ? 'bg-white text-slate-950 shadow-xs ring-1 ring-slate-200'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Zap className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
              <span className="truncate">30-Sec Quick Setup</span>
              <span className="hidden md:inline-block text-[9px] font-bold text-emerald-700 bg-emerald-50 border border-emerald-200 px-1 py-0.2 rounded-full">
                Zero Jargon
              </span>
            </button>

            <button
              type="button"
              onClick={() => setMode('bill')}
              className={`flex items-center justify-center gap-1.5 py-1.5 sm:py-2 px-2.5 rounded-lg text-xs font-semibold transition-all ${
                mode === 'bill'
                  ? 'bg-white text-slate-950 shadow-xs ring-1 ring-slate-200'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Upload className="w-3.5 h-3.5 text-blue-600 shrink-0" />
              <span className="truncate">Bill / Invoice OCR</span>
            </button>

            <button
              type="button"
              onClick={() => setMode('advanced')}
              className={`flex items-center justify-center gap-1.5 py-1.5 sm:py-2 px-2.5 rounded-lg text-xs font-semibold transition-all ${
                mode === 'advanced'
                  ? 'bg-white text-slate-950 shadow-xs ring-1 ring-slate-200'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Sliders className="w-3.5 h-3.5 text-slate-600 shrink-0" />
              <span className="truncate">Machinery & CSV</span>
            </button>
          </div>
        </DialogHeader>

        {/* ========================================================================= */}
        {/* MODE 1: 30-SECOND QUICK SETUP */}
        {/* ========================================================================= */}
        {mode === 'quick' && (
          <form
            onSubmit={handleQuickSubmit}
            className="flex-1 flex flex-col min-h-0 overflow-hidden"
          >
            <div className="flex-1 overflow-y-auto p-3.5 sm:p-5 space-y-4 sm:space-y-5 text-xs bg-slate-50/40">
              {/* Step 1: Company & Sector Profile */}
              <div className="bg-white p-3.5 sm:p-5 rounded-2xl border border-slate-200 shadow-xs space-y-3.5">
                <div className="flex items-center gap-2 pb-2 border-b border-slate-100">
                  <span className="w-5 h-5 rounded-full bg-emerald-600 text-white font-bold flex items-center justify-center text-[10px]">
                    1
                  </span>
                  <h3 className="font-bold text-slate-900 text-sm">
                    Facility Profile & Industrial Sector
                  </h3>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-slate-700 font-semibold mb-1">
                      Company / Factory Name
                    </label>
                    <div className="relative">
                      <Building2 className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                      <input
                        type="text"
                        required
                        value={quickFacilityName}
                        onChange={(e) => setQuickFacilityName(e.target.value)}
                        placeholder="e.g., Shree Ram Texweave Pvt Ltd"
                        className="w-full bg-slate-50/50 border border-slate-300 rounded-xl pl-9 pr-3 py-2 text-slate-900 font-medium focus:border-emerald-600 focus:bg-white focus:outline-none"
                      />
                    </div>
                    {facilityErrors.map((err, i) => (
                      <div key={i} className="flex items-center gap-1 text-rose-600 text-[11px] mt-1 font-medium">
                        <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                        <span>{err}</span>
                      </div>
                    ))}
                  </div>

                  <div>
                    <label className="block text-slate-700 font-semibold mb-1">
                      Industrial Cluster / GIDC Hub
                    </label>
                    <div className="relative">
                      <MapPin className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                      <select
                        value={quickLocation}
                        onChange={(e) => setQuickLocation(e.target.value)}
                        className="w-full bg-slate-50/50 border border-slate-300 rounded-xl pl-9 pr-3 py-2 text-slate-900 font-medium focus:border-emerald-600 focus:bg-white focus:outline-none"
                      >
                        {GUJARAT_CLUSTERS.map((loc) => (
                          <option key={loc} value={loc}>
                            {loc}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>
                </div>

                {/* Sector Tiles */}
                <div>
                  <div className="flex flex-wrap items-center justify-between gap-1.5 mb-2">
                    <label className="block text-slate-700 font-semibold">
                      Select Industry Sector (Calibrates Machinery Templates)
                    </label>
                    <button
                      type="button"
                      onClick={handleResetSectorDefaults}
                      className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-700 hover:text-emerald-800 hover:underline"
                      title="Load standard power and fuel benchmarks for the selected sector"
                    >
                      <RotateCcw className="w-3 h-3" />
                      Load Sector Energy Baselines
                    </button>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
                    {SECTORS.map((sec) => (
                      <button
                        type="button"
                        key={sec.key}
                        onClick={() => handleSectorSelect(sec.key)}
                        className={`flex items-start gap-2.5 p-3 rounded-xl border text-left transition-all ${
                          quickSector === sec.key
                            ? 'bg-emerald-50/90 border-emerald-500 ring-2 ring-emerald-500/20 shadow-xs'
                            : 'bg-white border-slate-200 hover:border-slate-300 hover:bg-slate-50'
                        }`}
                      >
                        <img
                          src={sec.image}
                          alt={sec.name}
                          className="w-10 h-10 rounded-lg object-cover border border-slate-200 shrink-0"
                        />
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center justify-between">
                            <span className="font-bold text-slate-900 text-xs truncate">
                              {sec.name}
                            </span>
                            {quickSector === sec.key && (
                              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                            )}
                          </div>
                          <p className="text-[10px] text-slate-500 line-clamp-2 mt-0.5">
                            {sec.stagesText}
                          </p>
                        </div>
                      </button>
                    ))}
                  </div>
                </div>
              </div>

              {/* Step 2: Energy & Fuel Usage */}
              <div className="bg-white p-3.5 sm:p-5 rounded-2xl border border-slate-200 shadow-xs space-y-3.5">
                <div className="flex items-center gap-2 pb-2 border-b border-slate-100">
                  <span className="w-5 h-5 rounded-full bg-emerald-600 text-white font-bold flex items-center justify-center text-[10px]">
                    2
                  </span>
                  <h3 className="font-bold text-slate-900 text-sm">
                    Monthly Energy & Utility Bills
                  </h3>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {/* Electricity Section */}
                  <div className="p-3.5 rounded-xl bg-slate-50/70 border border-slate-200 space-y-3">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-1.5 font-bold text-slate-900 text-xs">
                        <Zap className="w-4 h-4 text-emerald-600" />
                        <span>Factory Electricity</span>
                      </div>

                      <div className="flex items-center bg-white border border-slate-200 rounded-lg p-0.5 text-[10px]">
                        <button
                          type="button"
                          onClick={() => setPowerInputType('inr')}
                          className={`px-2 py-0.5 rounded font-semibold transition-colors ${
                            powerInputType === 'inr'
                              ? 'bg-emerald-600 text-white'
                              : 'text-slate-600 hover:text-slate-900'
                          }`}
                        >
                          INR (₹/mo)
                        </button>
                        <button
                          type="button"
                          onClick={() => setPowerInputType('kwh')}
                          className={`px-2 py-0.5 rounded font-semibold transition-colors ${
                            powerInputType === 'kwh'
                              ? 'bg-emerald-600 text-white'
                              : 'text-slate-600 hover:text-slate-900'
                          }`}
                        >
                          Units (kWh)
                        </button>
                      </div>
                    </div>

                    {powerInputType === 'inr' ? (
                      <div>
                        <div className="relative">
                          <span className="text-slate-400 font-bold absolute left-3 top-2 text-xs">₹</span>
                          <input
                            type="number"
                            min="0"
                            step="1000"
                            value={powerInr === 0 ? '' : powerInr}
                            onChange={(e) => handlePowerInrChange(parseFloat(e.target.value) || 0)}
                            placeholder="e.g., 280000"
                            className="w-full bg-white border border-slate-300 rounded-xl pl-7 pr-3 py-1.5 text-slate-900 font-mono font-bold text-sm focus:border-emerald-600 focus:outline-none"
                          />
                        </div>
                        <span className="text-[11px] text-slate-500 mt-1 block">
                          Equates to <b className="text-emerald-700 font-mono">{powerKwh.toLocaleString()} kWh</b> at Gujarat HTP-I tariff (₹8.42/kWh)
                        </span>
                      </div>
                    ) : (
                      <div>
                        <div className="relative">
                          <input
                            type="number"
                            min="0"
                            step="100"
                            value={powerKwh === 0 ? '' : powerKwh}
                            onChange={(e) => handlePowerKwhChange(parseFloat(e.target.value) || 0)}
                            placeholder="e.g., 33250"
                            className="w-full bg-white border border-slate-300 rounded-xl px-3 py-1.5 text-slate-900 font-mono font-bold text-sm focus:border-emerald-600 focus:outline-none"
                          />
                        </div>
                        <span className="text-[11px] text-slate-500 mt-1 block">
                          Estimated monthly electric bill: <b className="text-emerald-700 font-mono">₹{powerInr.toLocaleString()}</b>
                        </span>
                      </div>
                    )}

                    {/* Quick Power Presets */}
                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {[100000, 250000, 500000, 1000000].map((amt) => (
                        <button
                          type="button"
                          key={amt}
                          onClick={() => handlePowerInrChange(amt)}
                          className={`text-[10px] px-2 py-0.5 rounded-md border font-medium transition-colors ${
                            Math.abs(powerInr - amt) < 500
                              ? 'bg-emerald-100 border-emerald-300 text-emerald-800 font-bold'
                              : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-100'
                          }`}
                        >
                          ₹{(amt / 100000).toFixed(amt % 100000 === 0 ? 0 : 1)} Lakhs
                        </button>
                      ))}
                    </div>

                    {/* Real-time Electricity Validation Messages */}
                    {electricityErrors.map((err, i) => (
                      <div key={i} className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-[11px] flex items-start gap-2">
                        <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                        <span>{err}</span>
                      </div>
                    ))}

                    {electricityWarnings.map((warn, i) => (
                      <div key={i} className="p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-amber-900 text-[11px] flex items-start gap-2">
                        <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                        <span>{warn}</span>
                      </div>
                    ))}
                  </div>

                  {/* Thermal Fuel Section */}
                  <div className="p-3.5 rounded-xl bg-slate-50/70 border border-slate-200 space-y-3">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-1.5 font-bold text-slate-900 text-xs">
                        <Flame className="w-4 h-4 text-amber-600" />
                        <span>Boiler / Thermal Fuel</span>
                      </div>

                      {fuelType !== 'none' && (
                        <div className="flex items-center bg-white border border-slate-200 rounded-lg p-0.5 text-[10px]">
                          <button
                            type="button"
                            onClick={() => setFuelInputType('inr')}
                            className={`px-2 py-0.5 rounded font-semibold transition-colors ${
                              fuelInputType === 'inr'
                                ? 'bg-amber-600 text-white'
                                : 'text-slate-600 hover:text-slate-900'
                            }`}
                          >
                            INR (₹/mo)
                          </button>
                          <button
                            type="button"
                            onClick={() => setFuelInputType('qty')}
                            className={`px-2 py-0.5 rounded font-semibold transition-colors ${
                              fuelInputType === 'qty'
                                ? 'bg-amber-600 text-white'
                                : 'text-slate-600 hover:text-slate-900'
                            }`}
                          >
                            Quantity
                          </button>
                        </div>
                      )}
                    </div>

                    {/* Fuel Type Pills */}
                    <div className="grid grid-cols-3 sm:grid-cols-5 gap-1">
                      {[
                        { key: 'coal', label: 'Coal' },
                        { key: 'natural_gas', label: 'Gas (PNG)' },
                        { key: 'diesel', label: 'Diesel' },
                        { key: 'biomass', label: 'Biomass' },
                        { key: 'none', label: 'All Electric' },
                      ].map((f) => (
                        <button
                          type="button"
                          key={f.key}
                          onClick={() => handleFuelTypeChange(f.key)}
                          className={`text-[10px] py-1 px-1.5 rounded-lg border font-semibold text-center truncate transition-colors ${
                            fuelType === f.key
                              ? 'bg-amber-100/80 border-amber-400 text-amber-900 shadow-2xs'
                              : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-100'
                          }`}
                        >
                          {f.label}
                        </button>
                      ))}
                    </div>

                    {fuelType !== 'none' ? (
                      fuelInputType === 'inr' ? (
                        <div>
                          <div className="relative">
                            <span className="text-slate-400 font-bold absolute left-3 top-2 text-xs">₹</span>
                            <input
                              type="number"
                              min="0"
                              step="1000"
                              value={fuelInr === 0 ? '' : fuelInr}
                              onChange={(e) => handleFuelInrChange(parseFloat(e.target.value) || 0)}
                              placeholder="e.g., 150000"
                              className="w-full bg-white border border-slate-300 rounded-xl pl-7 pr-3 py-1.5 text-slate-900 font-mono font-bold text-sm focus:border-amber-600 focus:outline-none"
                            />
                          </div>
                          <span className="text-[11px] text-slate-500 mt-1 block">
                            Equates to <b className="text-amber-800 font-mono">{fuelQty.toLocaleString()} {FUEL_RATES[fuelType]?.unit}</b> of {FUEL_RATES[fuelType]?.label} (₹{FUEL_RATES[fuelType]?.price}/{FUEL_RATES[fuelType]?.unit})
                          </span>
                        </div>
                      ) : (
                        <div>
                          <div className="relative">
                            <input
                              type="number"
                              min="0"
                              step="100"
                              value={fuelQty === 0 ? '' : fuelQty}
                              onChange={(e) => handleFuelQtyChange(parseFloat(e.target.value) || 0)}
                              placeholder="e.g., 20000"
                              className="w-full bg-white border border-slate-300 rounded-xl px-3 py-1.5 text-slate-900 font-mono font-bold text-sm focus:border-amber-600 focus:outline-none"
                            />
                            <span className="absolute right-3 top-2 text-slate-400 font-mono text-xs">
                              {FUEL_RATES[fuelType]?.unit}
                            </span>
                          </div>
                          <span className="text-[11px] text-slate-500 mt-1 block">
                            Estimated monthly fuel spend: <b className="text-amber-800 font-mono">₹{fuelInr.toLocaleString()}</b>
                          </span>
                        </div>
                      )
                    ) : (
                      <div className="p-2.5 rounded-lg bg-emerald-50/70 border border-emerald-200 text-emerald-900 text-[11px] flex items-center gap-2">
                        <Info className="w-4 h-4 text-emerald-600 shrink-0" />
                        <span>No boiler or on-site combustion fuel configured (100% electric operations).</span>
                      </div>
                    )}

                    {/* Real-time Fuel Validation Messages */}
                    {fuelErrors.map((err, i) => (
                      <div key={i} className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-[11px] flex items-start gap-2">
                        <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                        <span>{err}</span>
                      </div>
                    ))}

                    {fuelWarnings.map((warn, i) => (
                      <div key={i} className="p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-amber-900 text-[11px] flex items-start gap-2">
                        <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                        <span>{warn}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              {/* Step 3: Production Scale & Shift Hours */}
              <div className="bg-white p-3.5 sm:p-5 rounded-2xl border border-slate-200 shadow-xs space-y-3.5">
                <div className="flex items-center gap-2 pb-2 border-b border-slate-100">
                  <span className="w-5 h-5 rounded-full bg-emerald-600 text-white font-bold flex items-center justify-center text-[10px]">
                    3
                  </span>
                  <h3 className="font-bold text-slate-900 text-sm">
                    Production Scale & Plant Operating Shifts
                  </h3>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label className="block text-slate-700 font-semibold mb-1">
                      Monthly Finished Goods Output: <b className="font-mono text-emerald-700">{outputTonnes} Tonnes</b> ({outputTonnes * 1000} kg)
                    </label>
                    <input
                      type="range"
                      min="5"
                      max="500"
                      step="5"
                      value={outputTonnes}
                      onChange={(e) => setOutputTonnes(parseInt(e.target.value) || 10)}
                      className="w-full accent-emerald-600 cursor-pointer"
                    />
                    <div className="flex items-center justify-between gap-1 pt-1.5">
                      {[15, 50, 150, 300].map((t) => (
                        <button
                          type="button"
                          key={t}
                          onClick={() => setOutputTonnes(t)}
                          className={`text-[10px] px-2 py-0.5 rounded border font-medium ${
                            outputTonnes === t
                              ? 'bg-emerald-100 border-emerald-300 text-emerald-800 font-bold'
                              : 'bg-white border-slate-200 text-slate-500 hover:bg-slate-100'
                          }`}
                        >
                          {t} Tonnes
                        </button>
                      ))}
                    </div>

                    {productionErrors.map((err, i) => (
                      <div key={i} className="flex items-center gap-1 text-rose-600 text-[11px] mt-1 font-medium">
                        <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                        <span>{err}</span>
                      </div>
                    ))}
                  </div>

                  <div>
                    <label className="block text-slate-700 font-semibold mb-1">
                      Daily Plant Operating Shifts
                    </label>
                    <div className="grid grid-cols-3 gap-2">
                      {[
                        { hours: 8, label: '1 Shift (8h/day)' },
                        { hours: 16, label: '2 Shifts (16h/day)' },
                        { hours: 24, label: '3 Shifts (24h/day)' },
                      ].map((s) => (
                        <button
                          type="button"
                          key={s.hours}
                          onClick={() => setShiftHours(s.hours)}
                          className={`p-2 rounded-xl border text-center font-medium transition-all ${
                            shiftHours === s.hours
                              ? 'bg-emerald-50 border-emerald-500 text-emerald-950 font-bold ring-1 ring-emerald-400'
                              : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
                          }`}
                        >
                          <Clock className="w-3.5 h-3.5 mx-auto mb-1 text-slate-400" />
                          <span className="text-[11px] block">{s.label}</span>
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              </div>
            </div>

            {/* Sticky Action Footer */}
            <div className="p-3 sm:p-4 border-t border-slate-200 bg-white flex flex-col sm:flex-row items-center justify-between gap-2.5 shrink-0">
              <span className="text-[11px] text-slate-500 text-center sm:text-left truncate">
                EcoSpot automatically builds calibrated continuous process stages based on these totals.
              </span>

              <div className="flex items-center gap-2 w-full sm:w-auto justify-end">
                <Button
                  type="button"
                  variant="outline"
                  onClick={onClose}
                  className="border-slate-300 h-8 sm:h-9 text-xs"
                >
                  Cancel
                </Button>
                <Button
                  type="submit"
                  disabled={isGeneratingQuick || hasBlockingErrors}
                  className={`h-8 sm:h-9 px-4 gap-1.5 text-xs font-bold shadow-xs transition-colors ${
                    hasBlockingErrors
                      ? 'bg-slate-300 text-slate-500 cursor-not-allowed'
                      : 'bg-emerald-600 hover:bg-emerald-700 text-white'
                  }`}
                >
                  {isGeneratingQuick ? (
                    <>
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      Synthesizing Factory Twin...
                    </>
                  ) : (
                    <>
                      <Sparkles className="w-3.5 h-3.5" />
                      Generate Factory Twin
                    </>
                  )}
                </Button>
              </div>
            </div>
          </form>
        )}

        {/* ========================================================================= */}
        {/* MODE 2: UTILITY BILL / INVOICE OCR */}
        {/* ========================================================================= */}
        {mode === 'bill' && (
          <div className="flex-1 flex flex-col min-h-0 overflow-hidden">
            <div className="flex-1 overflow-y-auto p-3.5 sm:p-5 space-y-4 text-xs bg-slate-50/40">
              <div className="p-4 sm:p-5 rounded-2xl bg-white border border-emerald-200 shadow-xs space-y-3.5">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 rounded-xl bg-emerald-600 text-white flex items-center justify-center shadow-xs shrink-0">
                      <Zap className="w-5 h-5" />
                    </div>
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-slate-950 text-sm">
                          Gujarat Utility Bill & Fuel Invoice OCR
                        </span>
                        <Badge variant="outline" className="text-[9px] bg-emerald-50 text-emerald-700 border-emerald-200 font-mono">
                          DGVCL / Torrent / Challan
                        </Badge>
                      </div>
                      <p className="text-slate-500 text-[11px] mt-0.5">
                        Upload scanned bill photos or PDF invoices to extract consumer number, kWh, kVA, and fuel deliveries automatically.
                      </p>
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    <input
                      type="file"
                      ref={billInputRef}
                      onChange={handleBillUpload}
                      accept=".pdf,.png,.jpg,.jpeg,.txt,.csv"
                      className="hidden"
                    />
                    <Button
                      type="button"
                      variant="default"
                      size="sm"
                      disabled={isExtractingBill}
                      onClick={() => billInputRef.current?.click()}
                      className="bg-emerald-600 hover:bg-emerald-700 text-white gap-1.5 h-8 shadow-xs font-semibold text-xs"
                    >
                      {isExtractingBill ? (
                        <>
                          <Loader2 className="w-3.5 h-3.5 animate-spin" />
                          Extracting Telemetry...
                        </>
                      ) : (
                        <>
                          <Upload className="w-3.5 h-3.5" />
                          Upload Bill / Challan
                        </>
                      )}
                    </Button>
                  </div>
                </div>

                {/* Sample Bills Bar */}
                <div className="pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2 text-[11px]">
                  <span className="text-slate-500 font-medium flex items-center gap-1.5">
                    <Sparkles className="w-3.5 h-3.5 text-emerald-600" />
                    Try Sample Real-World Documents:
                  </span>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <button
                      type="button"
                      onClick={() => triggerDownload('/samples/sample_dgvcl_industrial_electricity_bill.txt', 'sample_dgvcl_industrial_electricity_bill.txt')}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-slate-200 hover:border-emerald-300 hover:bg-emerald-50 text-slate-700 hover:text-emerald-800 transition-colors font-medium shadow-2xs"
                    >
                      <Download className="w-3 h-3 text-emerald-600" />
                      DGVCL Electricity Bill
                    </button>
                    <button
                      type="button"
                      onClick={() => triggerDownload('/samples/sample_steam_coal_delivery_challan.txt', 'sample_steam_coal_delivery_challan.txt')}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-slate-200 hover:border-emerald-300 hover:bg-emerald-50 text-slate-700 hover:text-emerald-800 transition-colors font-medium shadow-2xs"
                    >
                      <Download className="w-3 h-3 text-emerald-600" />
                      Coal Delivery Challan
                    </button>
                  </div>
                </div>

                {/* Extracted Bill Review Card */}
                {parsedBill && (
                  <div className="p-4 rounded-xl bg-emerald-50/40 border border-emerald-300 shadow-sm space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-emerald-100 pb-2.5">
                      <div className="flex items-center gap-2">
                        <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                        <span className="font-bold text-slate-900 text-xs">
                          Extracted Telemetry: {parsedBill.issuer}
                        </span>
                        <Badge variant="outline" className="text-[9px] bg-white text-slate-600">
                          {parsedBill.tariff_category}
                        </Badge>
                      </div>
                      <span className="text-[11px] font-mono text-emerald-700 font-semibold">
                        Confidence: {(parsedBill.confidence_score * 100).toFixed(0)}%
                      </span>
                    </div>

                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-[11px]">
                      <div className="p-2 rounded-lg bg-white border border-slate-200">
                        <span className="text-slate-400 block text-[10px]">Consumer</span>
                        <span className="font-bold text-slate-900 truncate block">
                          {parsedBill.consumer_name}
                        </span>
                      </div>
                      <div className="p-2 rounded-lg bg-white border border-slate-200">
                        <span className="text-slate-400 block text-[10px]">Active Energy</span>
                        <span className="font-bold text-emerald-700 block font-mono">
                          {parsedBill.active_energy_kwh.toLocaleString()} kWh
                        </span>
                      </div>
                      <div className="p-2 rounded-lg bg-white border border-slate-200">
                        <span className="text-slate-400 block text-[10px]">Maximum Demand</span>
                        <span className="font-bold text-slate-900 block font-mono">
                          {parsedBill.maximum_demand_kva} kVA (PF: {parsedBill.power_factor})
                        </span>
                      </div>
                      <div className="p-2 rounded-lg bg-white border border-slate-200">
                        <span className="text-slate-400 block text-[10px]">Effective Tariff</span>
                        <span className="font-bold text-slate-900 block font-mono">
                          INR {parsedBill.effective_rate_per_kwh.toFixed(2)} / kWh
                        </span>
                      </div>
                    </div>

                    {parsedBill.fuel_amount > 0 && (
                      <div className="flex items-center gap-2 p-2 rounded-lg bg-amber-50/70 border border-amber-200/80 text-[11px] text-amber-900">
                        <Flame className="w-3.5 h-3.5 text-amber-600 shrink-0" />
                        <span>
                          Detected On-Site Fuel Delivery: <b>{parsedBill.fuel_amount.toLocaleString()} {parsedBill.fuel_unit}</b> of {(parsedBill.fuel_type || 'fuel').toUpperCase()}
                        </span>
                      </div>
                    )}

                    <div className="flex items-center justify-between pt-1">
                      <p className="text-[11px] text-slate-500">
                        Ready to populate <b>{parsedBill.suggested_stages.length} continuous stages</b> into your facility model.
                      </p>
                      <Button
                        type="button"
                        size="sm"
                        onClick={handleApplyExtractedBill}
                        className="bg-emerald-600 hover:bg-emerald-700 text-white font-semibold text-xs h-8 gap-1.5 shadow-xs"
                      >
                        <Check className="w-3.5 h-3.5" />
                        Apply Extracted Bill to Factory Audit
                      </Button>
                    </div>
                  </div>
                )}

                {billError && (
                  <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs">
                    {billError}
                  </div>
                )}
              </div>
            </div>

            {/* Sticky Action Footer */}
            <div className="p-3 sm:p-4 border-t border-slate-200 bg-white flex items-center justify-end gap-2 shrink-0">
              <Button
                type="button"
                variant="outline"
                onClick={onClose}
                className="border-slate-300 h-8 sm:h-9 text-xs"
              >
                Close
              </Button>
            </div>
          </div>
        )}

        {/* ========================================================================= */}
        {/* MODE 3: ADVANCED PROCESS MACHINERY & CSV */}
        {/* ========================================================================= */}
        {mode === 'advanced' && (
          <form
            onSubmit={handleAdvancedSubmit}
            className="flex-1 flex flex-col min-h-0 overflow-hidden"
          >
            <div className="flex-1 overflow-y-auto p-3.5 sm:p-5 space-y-4 text-xs bg-slate-50/40">
              {/* CSV Spreadsheet Upload Banner */}
              <div className="p-3.5 rounded-xl bg-white border border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3 shadow-xs">
                <div className="flex items-center gap-3 min-w-0">
                  <div className="w-9 h-9 rounded-xl bg-slate-100 border border-slate-200 flex items-center justify-center text-slate-700 shrink-0">
                    <FileSpreadsheet className="w-4 h-4 text-emerald-600" />
                  </div>
                  <div className="min-w-0">
                    <span className="font-bold text-slate-900 text-xs block truncate">
                      Upload Custom Plant Spreadsheet (.csv)
                    </span>
                    <span className="text-slate-500 text-[11px] block truncate">
                      Upload multi-stage CSV with custom machine power, fuel splits and waste streams
                    </span>
                  </div>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <button
                    type="button"
                    onClick={() => triggerDownload('/samples/sample_industrial_audit_template.csv', 'sample_industrial_audit_template.csv')}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-white border border-slate-200 hover:bg-slate-50 text-slate-700 text-xs font-medium"
                  >
                    <Download className="w-3 h-3 text-slate-500" />
                    Template
                  </button>
                  <input
                    type="file"
                    ref={fileInputRef}
                    onChange={handleCSVUpload}
                    accept=".csv"
                    className="hidden"
                  />
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => fileInputRef.current?.click()}
                    className="gap-1.5 h-8 border-slate-300 text-xs"
                  >
                    <Upload className="w-3.5 h-3.5 text-slate-600" />
                    Upload CSV
                  </Button>
                </div>
              </div>

              {csvError && (
                <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs">
                  {csvError}
                </div>
              )}

              {/* General Facility Info */}
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 bg-white p-3.5 sm:p-4 rounded-xl border border-slate-200 shadow-xs">
                <div>
                  <label className="block text-slate-600 font-bold mb-1">
                    Facility Name
                  </label>
                  <input
                    type="text"
                    value={formData.facility_name}
                    onChange={(e) =>
                      setFormData({ ...formData, facility_name: e.target.value })
                    }
                    className="w-full bg-slate-50/50 border border-slate-300 rounded-lg px-3 py-1.5 text-slate-900 font-semibold focus:border-emerald-600 focus:bg-white focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-slate-600 font-bold mb-1">
                    Industry Sector
                  </label>
                  <input
                    type="text"
                    value={formData.industry_type}
                    onChange={(e) =>
                      setFormData({ ...formData, industry_type: e.target.value })
                    }
                    className="w-full bg-slate-50/50 border border-slate-300 rounded-lg px-3 py-1.5 text-slate-900 font-semibold focus:border-emerald-600 focus:bg-white focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-slate-600 font-bold mb-1">
                    Operating Location
                  </label>
                  <input
                    type="text"
                    value={formData.location}
                    onChange={(e) =>
                      setFormData({ ...formData, location: e.target.value })
                    }
                    className="w-full bg-slate-50/50 border border-slate-300 rounded-lg px-3 py-1.5 text-slate-900 font-semibold focus:border-emerald-600 focus:bg-white focus:outline-none"
                  />
                </div>
              </div>

              {/* Process Stages List */}
              <div className="space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-xs font-bold text-slate-950 uppercase tracking-wider">
                    Process Machinery Stages ({formData.stages.length})
                  </h3>
                  <Button
                    type="button"
                    size="sm"
                    onClick={handleAddStage}
                    className="h-8 bg-emerald-600 hover:bg-emerald-700 text-white gap-1.5 text-xs shadow-xs"
                  >
                    <Plus className="w-3.5 h-3.5" /> Add Stage
                  </Button>
                </div>

                <div className="space-y-3">
                  {formData.stages.map((stage, idx) => (
                    <div
                      key={stage.id}
                      className="bg-white border border-slate-200 rounded-xl p-3.5 space-y-3 shadow-xs"
                    >
                      <div className="flex flex-wrap sm:flex-nowrap items-center justify-between gap-2.5">
                        <span className="font-mono font-bold text-emerald-700 shrink-0">
                          #{idx + 1}
                        </span>
                        <input
                          type="text"
                          value={stage.name}
                          onChange={(e) =>
                            handleStageChange(idx, 'name', e.target.value)
                          }
                          placeholder="Stage Name"
                          className="flex-1 min-w-[140px] bg-slate-50 border border-slate-300 rounded-lg px-3 py-1.5 text-slate-900 font-semibold focus:border-emerald-600 focus:bg-white focus:outline-none"
                        />
                        <select
                          value={stage.category}
                          onChange={(e) =>
                            handleStageChange(idx, 'category', e.target.value)
                          }
                          className="shrink-0 bg-slate-50 border border-slate-300 rounded-lg px-2.5 py-1.5 text-slate-700 focus:border-emerald-600 focus:bg-white focus:outline-none font-medium"
                        >
                          <option value="thermal">Thermal</option>
                          <option value="electrical">Electrical</option>
                          <option value="chemical">Chemical</option>
                          <option value="mechanical">Mechanical</option>
                          <option value="effluent">Effluent</option>
                        </select>
                        {formData.stages.length > 1 && (
                          <button
                            type="button"
                            onClick={() => handleRemoveStage(idx)}
                            className="shrink-0 text-slate-400 hover:text-rose-600 p-1.5 transition-colors"
                            title="Delete Stage"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        )}
                      </div>

                      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5 sm:gap-3">
                        <div>
                          <label className="block text-[11px] text-slate-500 mb-1">
                            Fuel Type
                          </label>
                          <select
                            value={stage.fuel_type || 'none'}
                            onChange={(e) =>
                              handleStageChange(idx, 'fuel_type', e.target.value)
                            }
                            className="w-full bg-slate-50 border border-slate-300 rounded-lg px-2 py-1.5 text-slate-900 focus:border-emerald-600 focus:bg-white focus:outline-none"
                          >
                            <option value="none">None (Electric Only)</option>
                            <option value="coal">Coal</option>
                            <option value="natural_gas">Natural Gas</option>
                            <option value="diesel">Diesel</option>
                            <option value="furnace_oil">Furnace Oil</option>
                            <option value="lpg">LPG</option>
                            <option value="biomass">Biomass Pellets</option>
                          </select>
                        </div>

                        <div>
                          <label className="block text-[11px] text-slate-500 mb-1">
                            Fuel Usage ({stage.fuel_unit || 'kg'})
                          </label>
                          <input
                            type="number"
                            min="0"
                            value={stage.fuel_consumption_amount}
                            onChange={(e) =>
                              handleStageChange(
                                idx,
                                'fuel_consumption_amount',
                                parseFloat(e.target.value) || 0
                              )
                            }
                            className="w-full bg-slate-50 border border-slate-300 rounded-lg px-2 py-1.5 text-slate-900 font-mono focus:border-emerald-600 focus:bg-white focus:outline-none"
                          />
                        </div>

                        <div>
                          <label className="block text-[11px] text-slate-500 mb-1">
                            Electricity (kWh/mo)
                          </label>
                          <input
                            type="number"
                            min="0"
                            value={stage.electricity_kwh}
                            onChange={(e) =>
                              handleStageChange(
                                idx,
                                'electricity_kwh',
                                parseFloat(e.target.value) || 0
                              )
                            }
                            className="w-full bg-slate-50 border border-slate-300 rounded-lg px-2 py-1.5 text-slate-900 font-mono focus:border-emerald-600 focus:bg-white focus:outline-none"
                          />
                        </div>

                        <div>
                          <label className="block text-[11px] text-slate-500 mb-1">
                            Output (kg/mo)
                          </label>
                          <input
                            type="number"
                            min="1"
                            value={stage.monthly_production_output_kg}
                            onChange={(e) =>
                              handleStageChange(
                                idx,
                                'monthly_production_output_kg',
                                parseFloat(e.target.value) || 1
                              )
                            }
                            className="w-full bg-slate-50 border border-slate-300 rounded-lg px-2 py-1.5 text-slate-900 font-mono focus:border-emerald-600 focus:bg-white focus:outline-none"
                          />
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Sticky Action Footer */}
            <div className="p-3 sm:p-4 border-t border-slate-200 bg-white flex items-center justify-end gap-2 shrink-0">
              <Button
                type="button"
                variant="outline"
                onClick={onClose}
                className="border-slate-300 h-8 sm:h-9 text-xs"
              >
                Cancel
              </Button>
              <Button
                type="submit"
                className="bg-emerald-600 hover:bg-emerald-700 text-white font-semibold gap-1.5 shadow-xs h-8 sm:h-9 text-xs"
              >
                <Check className="w-4 h-4" /> Save & Re-Audit Factory
              </Button>
            </div>
          </form>
        )}
      </DialogContent>
    </Dialog>
  )
}
