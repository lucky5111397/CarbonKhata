import React, { useState, useRef, useEffect } from 'react'
import type { AuditInput, ProcessStage, ParsedBillResponse, QuickEstimateRequest } from '@/types/audit'
import { parseUtilityBill, generateQuickEstimate } from '@/services/api'
import {
  Plus,
  Trash2,
  Check,
  Upload,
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
  AlertTriangle,
  AlertCircle,
  Info,
  RotateCcw,
  Shirt,
  FlaskConical,
  UtensilsCrossed,
  Cog,
  ChevronDown,
  ChevronUp,
  FileText,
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
    stagesText: 'Boilers, Dyeing, Stenter, ETP',
    icon: Shirt,
    defaultPowerInr: 280000,
    defaultFuel: 'coal',
    defaultFuelInr: 150000,
  },
  {
    key: 'foundry',
    name: 'Metal & Foundry',
    stagesText: 'Induction, Sand Molds, Pouring',
    icon: Flame,
    defaultPowerInr: 450000,
    defaultFuel: 'none',
    defaultFuelInr: 0,
  },
  {
    key: 'chemical',
    name: 'Chemical & Pharma',
    stagesText: 'Reactors, Distillation, Scrubbers',
    icon: FlaskConical,
    defaultPowerInr: 360000,
    defaultFuel: 'natural_gas',
    defaultFuelInr: 180000,
  },
  {
    key: 'food_processing',
    name: 'Food & Dairy',
    stagesText: 'Boilers, Pasteurization, Chillers',
    icon: UtensilsCrossed,
    defaultPowerInr: 220000,
    defaultFuel: 'biomass',
    defaultFuelInr: 90000,
  },
  {
    key: 'engineering',
    name: 'Engineering & Plastics',
    stagesText: 'Molding, Compressors, Assembly',
    icon: Cog,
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
const STORAGE_KEY = 'carbonkhata_wizard_quick_inputs'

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
  const [shiftInputType, setShiftInputType] = useState<'shifts' | 'hours'>('shifts')
  const [isGeneratingQuick, setIsGeneratingQuick] = useState(false)

  // Advanced / Raw Machinery state
  const [formData, setFormData] = useState<AuditInput>(
    JSON.parse(JSON.stringify(auditInput))
  )
  const [billError, setBillError] = useState<string | null>(null)
  const [isExtractingBill, setIsExtractingBill] = useState(false)
  const [parsedBill, setParsedBill] = useState<ParsedBillResponse | null>(null)
  const billInputRef = useRef<HTMLInputElement>(null)
  const companionBillInputRef = useRef<HTMLInputElement>(null)

  // Companion states for Bill / OCR mode (bridges Scope 1 & 2 gap)
  const [companionFuelType, setCompanionFuelType] = useState<string>('coal')
  const [companionFuelQty, setCompanionFuelQty] = useState<number>(18500)
  const [companionFuelInr, setCompanionFuelInr] = useState<number>(138750)
  const [companionPowerKwh, setCompanionPowerKwh] = useState<number>(27600)
  const [companionPowerInr, setCompanionPowerInr] = useState<number>(232392)
  const [companionSector, setCompanionSector] = useState<string>('textile')
  const [companionOutputTonnes, setCompanionOutputTonnes] = useState<number>(50)
  const [showRawSnippet, setShowRawSnippet] = useState<boolean>(false)

  // Load persistent inputs on open or when auditInput changes
  useEffect(() => {
    if (!isOpen) return

    setFormData(JSON.parse(JSON.stringify(auditInput)))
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
          setShiftInputType(saved.shiftInputType || 'shifts')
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
        shiftInputType,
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
    shiftInputType,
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

  const shiftErrors: string[] = []
  if (shiftHours <= 0) {
    shiftErrors.push('Operating schedule must be greater than 0.')
  } else if (shiftHours > 24) {
    shiftErrors.push('Daily operating hours cannot exceed 24 hours per day.')
  }

  const facilityErrors: string[] = []
  if (!quickFacilityName.trim()) {
    facilityErrors.push('Facility or company name cannot be empty.')
  }

  const hasBlockingErrors =
    electricityErrors.length > 0 ||
    fuelErrors.length > 0 ||
    productionErrors.length > 0 ||
    shiftErrors.length > 0 ||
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

  const handleBillUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    setBillError(null)
    if (e.target.files && e.target.files[0]) {
      const file = e.target.files[0]
      setIsExtractingBill(true)
      try {
        const result = await parseUtilityBill(file)
        setParsedBill(result)
        if (result.fuel_type && result.fuel_type !== 'none' && result.fuel_amount > 0) {
          setCompanionFuelType(result.fuel_type)
          setCompanionFuelQty(result.fuel_amount)
          const price = FUEL_RATES[result.fuel_type]?.price || 7.5
          setCompanionFuelInr(Math.round(result.fuel_amount * price))
        }
        if (result.active_energy_kwh > 0) {
          setCompanionPowerKwh(result.active_energy_kwh)
          setCompanionPowerInr(Math.round(result.total_bill_amount_inr || result.active_energy_kwh * GERC_KWH_RATE))
        }
      } catch (err: any) {
        setBillError(err.message || 'Failed to extract utility bill data.')
      } finally {
        setIsExtractingBill(false)
      }
    }
  }

  const handleCompanionBillUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    setBillError(null)
    if (e.target.files && e.target.files[0]) {
      const file = e.target.files[0]
      setIsExtractingBill(true)
      try {
        const result = await parseUtilityBill(file)
        if (result.fuel_type && result.fuel_type !== 'none' && result.fuel_amount > 0) {
          setCompanionFuelType(result.fuel_type)
          setCompanionFuelQty(result.fuel_amount)
          const price = FUEL_RATES[result.fuel_type]?.price || 7.5
          setCompanionFuelInr(Math.round(result.fuel_amount * price))
        }
        if (result.active_energy_kwh > 0) {
          setCompanionPowerKwh(result.active_energy_kwh)
          setCompanionPowerInr(Math.round(result.total_bill_amount_inr || result.active_energy_kwh * GERC_KWH_RATE))
        }
      } catch (err: any) {
        setBillError(err.message || 'Failed to extract companion document.')
      } finally {
        setIsExtractingBill(false)
      }
    }
  }

  const handleCompanionFuelTypeChange = (newType: string) => {
    setCompanionFuelType(newType)
    const price = FUEL_RATES[newType]?.price || 0
    if (newType === 'none') {
      setCompanionFuelInr(0)
      setCompanionFuelQty(0)
    } else {
      const defaultQty = newType === 'coal' ? 18500 : newType === 'natural_gas' ? 3500 : 2500
      setCompanionFuelQty(defaultQty)
      setCompanionFuelInr(Math.round(defaultQty * price))
    }
  }

  const handleCompanionFuelQtyChange = (qty: number) => {
    const safeQty = Math.max(0, isNaN(qty) ? 0 : qty)
    setCompanionFuelQty(safeQty)
    const price = FUEL_RATES[companionFuelType]?.price || 7.5
    setCompanionFuelInr(Math.round(safeQty * price))
  }

  const handleCompanionFuelInrChange = (inr: number) => {
    const safeInr = Math.max(0, isNaN(inr) ? 0 : inr)
    setCompanionFuelInr(safeInr)
    const price = FUEL_RATES[companionFuelType]?.price || 7.5
    setCompanionFuelQty(price > 0 ? Math.round(safeInr / price) : 0)
  }

  const handleCompanionPowerKwhChange = (kwh: number) => {
    const safeKwh = Math.max(0, isNaN(kwh) ? 0 : kwh)
    setCompanionPowerKwh(safeKwh)
    setCompanionPowerInr(Math.round(safeKwh * GERC_KWH_RATE))
  }

  const handleCompanionPowerInrChange = (inr: number) => {
    const safeInr = Math.max(0, isNaN(inr) ? 0 : inr)
    setCompanionPowerInr(safeInr)
    setCompanionPowerKwh(Math.round(safeInr / GERC_KWH_RATE))
  }

  const handleApplyExtractedBill = async () => {
    if (!parsedBill) return
    setIsGeneratingQuick(true)
    try {
      const resolvedKwh = parsedBill.active_energy_kwh > 0 ? parsedBill.active_energy_kwh : companionPowerKwh
      const resolvedPowerInr = (parsedBill.total_bill_amount_inr > 0 && parsedBill.active_energy_kwh > 0)
        ? parsedBill.total_bill_amount_inr
        : companionPowerInr

      const req: QuickEstimateRequest = {
        facility_name: (parsedBill.consumer_name && parsedBill.consumer_name !== 'Industrial Consumer')
          ? parsedBill.consumer_name
          : quickFacilityName,
        industry_type: companionSector,
        location: quickLocation,
        monthly_electricity_kwh: resolvedKwh,
        monthly_electricity_bill_inr: resolvedPowerInr,
        fuel_type: companionFuelType,
        monthly_fuel_amount: companionFuelType === 'none' ? 0 : companionFuelQty,
        monthly_fuel_spend_inr: companionFuelType === 'none' ? 0 : companionFuelInr,
        fuel_unit: FUEL_RATES[companionFuelType]?.unit || 'kg',
        monthly_production_output_kg: companionOutputTonnes * 1000,
        shift_hours_per_day: shiftHours,
      }
      const estimated = await generateQuickEstimate(req)
      onSaveAudit(estimated)
      onClose()
    } catch {
      const updated: AuditInput = {
        ...formData,
        facility_name: parsedBill.consumer_name,
        stages: parsedBill.suggested_stages,
      }
      setFormData(updated)
      onSaveAudit(updated)
      onClose()
    } finally {
      setIsGeneratingQuick(false)
    }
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
      <DialogContent className="w-[96vw] sm:w-[92vw] md:w-[90vw] max-w-4xl max-h-[92vh] sm:max-h-[90vh] p-0 overflow-hidden border border-slate-200 shadow-2xl flex flex-col rounded-2xl bg-white">
        {/* Modal Header */}
        <DialogHeader className="px-3.5 sm:px-6 py-3 sm:py-3.5 pr-12 sm:pr-14 border-b border-slate-100 bg-white shrink-0">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5 min-w-0">
              <div className="w-8 h-8 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-700 flex items-center justify-center shrink-0">
                <Factory className="w-4 h-4" />
              </div>
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <DialogTitle className="text-sm sm:text-base text-slate-950 font-bold truncate">
                    Factory Setup
                  </DialogTitle>
                  <Badge variant="outline" className="text-[10px] text-emerald-700 bg-emerald-50 border-emerald-200 font-mono shrink-0">
                    GERC Calibrated
                  </Badge>
                </div>
                <p className="text-[11px] sm:text-xs text-slate-500 leading-tight">
                  Configure plant baseline telemetry or upload utility invoices
                </p>
              </div>
            </div>
          </div>

          {/* Mode Selector Navigation - Responsive & Never Truncates */}
          <div className="grid grid-cols-3 gap-1 p-1 bg-slate-100 rounded-xl mt-2.5">
            <button
              type="button"
              onClick={() => setMode('quick')}
              className={`flex items-center justify-center gap-1 sm:gap-1.5 py-1.5 px-1 sm:px-3 rounded-lg text-xs font-semibold transition-all ${
                mode === 'quick'
                  ? 'bg-white text-slate-950 shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Zap className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
              <span className="sm:hidden">Quick</span>
              <span className="hidden sm:inline">Quick Setup</span>
            </button>

            <button
              type="button"
              onClick={() => setMode('bill')}
              className={`flex items-center justify-center gap-1 sm:gap-1.5 py-1.5 px-1 sm:px-3 rounded-lg text-xs font-semibold transition-all ${
                mode === 'bill'
                  ? 'bg-white text-slate-950 shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Upload className="w-3.5 h-3.5 text-blue-600 shrink-0" />
              <span className="sm:hidden">Bill OCR</span>
              <span className="hidden sm:inline">Bill / OCR</span>
            </button>

            <button
              type="button"
              onClick={() => setMode('advanced')}
              className={`flex items-center justify-center gap-1 sm:gap-1.5 py-1.5 px-1 sm:px-3 rounded-lg text-xs font-semibold transition-all ${
                mode === 'advanced'
                  ? 'bg-white text-slate-950 shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Sliders className="w-3.5 h-3.5 text-slate-600 shrink-0" />
              <span className="sm:hidden">Machinery</span>
              <span className="hidden sm:inline">Machinery Stages</span>
            </button>
          </div>
        </DialogHeader>

        {/* ========================================================================= */}
        {/* MODE 1: 30-SECOND QUICK SETUP */}
        {/* ========================================================================= */}
        {mode === 'quick' && (
          <form
            onSubmit={handleQuickSubmit}
            noValidate
            className="flex-1 flex flex-col min-h-0 overflow-hidden"
          >
            <div className="flex-1 overflow-y-auto px-3.5 sm:px-6 py-3.5 sm:py-4 space-y-4 text-xs bg-white">
              {/* Section 1: Facility Profile & Sector */}
              <div className="space-y-3">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-700 uppercase tracking-wider mb-1">
                      Company / Factory Name
                    </label>
                    <div className="relative">
                      <Building2 className="w-4 h-4 text-slate-400 absolute left-3 top-2.5 pointer-events-none" />
                      <input
                        type="text"
                        required
                        value={quickFacilityName}
                        onChange={(e) => setQuickFacilityName(e.target.value)}
                        placeholder="e.g. Shree Ram Texweave Pvt Ltd"
                        className="w-full bg-slate-50 border border-slate-200 rounded-xl pl-9 pr-3 py-2 text-slate-900 font-medium text-xs focus:border-emerald-500 focus:bg-white focus:outline-none transition-colors"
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
                    <label className="block text-[11px] font-semibold text-slate-700 uppercase tracking-wider mb-1">
                      Industrial Cluster (GIDC Hub)
                    </label>
                    <div className="relative">
                      <MapPin className="w-4 h-4 text-slate-400 absolute left-3 top-2.5 pointer-events-none" />
                      <select
                        value={quickLocation}
                        onChange={(e) => setQuickLocation(e.target.value)}
                        className="w-full bg-slate-50 border border-slate-200 rounded-xl pl-9 pr-3 py-2 text-slate-900 font-medium text-xs focus:border-emerald-500 focus:bg-white focus:outline-none transition-colors cursor-pointer"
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

                {/* Sector Selector Chips - 1-col on mobile for 100% legibility, 5-col on desktop */}
                <div>
                  <div className="flex items-center justify-between mb-1.5">
                    <span className="text-[11px] font-semibold text-slate-700 uppercase tracking-wider">
                      Industry Sector
                    </span>
                    <button
                      type="button"
                      onClick={handleResetSectorDefaults}
                      className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-700 hover:text-emerald-800 transition-colors"
                    >
                      <RotateCcw className="w-3 h-3" />
                      Load Sector Baselines
                    </button>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2">
                    {SECTORS.map((sec) => {
                      const Icon = sec.icon
                      const isSelected = quickSector === sec.key
                      return (
                        <button
                          key={sec.key}
                          type="button"
                          onClick={() => handleSectorSelect(sec.key)}
                          className={`p-2.5 sm:p-3 rounded-xl border text-left transition-all relative flex flex-row sm:flex-col items-center sm:items-start justify-between sm:justify-between gap-3 sm:gap-2 ${
                            isSelected
                              ? 'bg-emerald-50/70 border-emerald-500 ring-1 ring-emerald-500 text-slate-900 shadow-xs'
                              : 'bg-slate-50/70 border-slate-200 text-slate-600 hover:border-slate-300 hover:bg-slate-100/70'
                          }`}
                        >
                          <div className="flex items-center gap-3 sm:w-full sm:justify-between min-w-0">
                            <div className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 ${
                              isSelected ? 'bg-emerald-600 text-white shadow-xs' : 'bg-white border border-slate-200 text-slate-600'
                            }`}>
                              <Icon className="w-4 h-4" />
                            </div>
                            <div className="min-w-0 sm:hidden">
                              <div className="font-bold text-xs text-slate-900 leading-tight">{sec.name}</div>
                              <div className="text-[11px] text-slate-500 mt-0.5">{sec.stagesText}</div>
                            </div>
                            {isSelected && <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 hidden sm:block" />}
                          </div>

                          <div className="hidden sm:block">
                            <div className="font-bold text-xs text-slate-900 leading-tight">{sec.name}</div>
                            <div className="text-[10px] text-slate-500 line-clamp-1 mt-0.5 font-normal">{sec.stagesText}</div>
                          </div>

                          {isSelected && <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 sm:hidden" />}
                        </button>
                      )
                    })}
                  </div>
                </div>
              </div>

              {/* Section 2: Monthly Energy & Utility Bills */}
              <div className="pt-3 border-t border-slate-100">
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
                  {/* Electricity Card */}
                  <div className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/40 space-y-2.5">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-1.5 font-semibold text-xs text-slate-900">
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
                          INR (₹)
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

                    <div className="relative">
                      {powerInputType === 'inr' && (
                        <span className="text-slate-400 font-bold absolute left-3 top-2 text-xs">₹</span>
                      )}
                      <input
                        type="number"
                        min="0"
                        step="any"
                        value={powerInputType === 'inr' ? (powerInr || '') : (powerKwh || '')}
                        onChange={(e) => {
                          const val = parseFloat(e.target.value) || 0
                          if (powerInputType === 'inr') handlePowerInrChange(val)
                          else handlePowerKwhChange(val)
                        }}
                        placeholder={powerInputType === 'inr' ? 'e.g. 280000' : 'e.g. 33250'}
                        className={`w-full bg-white border border-slate-300 rounded-xl ${
                          powerInputType === 'inr' ? 'pl-7' : 'pl-3'
                        } pr-3 py-1.5 text-slate-900 font-mono font-bold text-sm focus:border-emerald-600 focus:outline-none`}
                      />
                    </div>

                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-1 text-[11px] text-slate-500">
                      <span>
                        {powerInputType === 'inr' ? (
                          <>
                            ≈ <strong className="text-emerald-700 font-mono">{powerKwh.toLocaleString()} kWh</strong> at ₹8.42/kWh
                          </>
                        ) : (
                          <>
                            ≈ <strong className="text-emerald-700 font-mono">₹{powerInr.toLocaleString()}</strong> monthly bill
                          </>
                        )}
                      </span>
                      <div className="flex items-center gap-1 self-end sm:self-auto">
                        {[100000, 250000, 500000, 1000000].map((amt) => (
                          <button
                            key={amt}
                            type="button"
                            onClick={() => handlePowerInrChange(amt)}
                            className="text-[9px] px-1.5 py-0.5 rounded bg-white border border-slate-200 text-slate-600 hover:border-emerald-300 font-mono transition-colors"
                          >
                            ₹{amt / 100000}L
                          </button>
                        ))}
                      </div>
                    </div>

                    {/* Validation alerts */}
                    {electricityErrors.map((err, i) => (
                      <div key={i} className="p-2 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-[11px] flex items-start gap-1.5">
                        <AlertCircle className="w-3.5 h-3.5 text-rose-600 shrink-0 mt-0.5" />
                        <span>{err}</span>
                      </div>
                    ))}
                    {electricityWarnings.map((warn, i) => (
                      <div key={i} className="p-2 rounded-lg bg-amber-50 border border-amber-200 text-amber-900 text-[11px] flex items-start gap-1.5">
                        <AlertTriangle className="w-3.5 h-3.5 text-amber-600 shrink-0 mt-0.5" />
                        <span>{warn}</span>
                      </div>
                    ))}
                  </div>

                  {/* Thermal Fuel Card */}
                  <div className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/40 space-y-2.5">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-1.5 font-semibold text-xs text-slate-900">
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
                            INR (₹)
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

                    {/* Fuel Type Chips - 3-col on mobile for clean fit, 5-col on desktop */}
                    <div className="grid grid-cols-3 sm:grid-cols-5 gap-1.5 sm:gap-1">
                      {[
                        { key: 'coal', label: 'Coal' },
                        { key: 'natural_gas', label: 'Gas (PNG)' },
                        { key: 'diesel', label: 'Diesel' },
                        { key: 'biomass', label: 'Biomass' },
                        { key: 'none', label: 'Electric' },
                      ].map((f) => (
                        <button
                          key={f.key}
                          type="button"
                          onClick={() => handleFuelTypeChange(f.key)}
                          className={`py-1 px-1 rounded-lg text-[10px] sm:text-[11px] font-semibold truncate transition-colors text-center border ${
                            fuelType === f.key
                              ? 'bg-amber-100 border-amber-400 text-amber-900 shadow-2xs'
                              : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-100'
                          }`}
                        >
                          {f.label}
                        </button>
                      ))}
                    </div>

                    {fuelType !== 'none' ? (
                      <>
                        <div className="relative">
                          {fuelInputType === 'inr' && (
                            <span className="text-slate-400 font-bold absolute left-3 top-2 text-xs">₹</span>
                          )}
                          <input
                            type="number"
                            min="0"
                            step="any"
                            value={fuelInputType === 'inr' ? (fuelInr || '') : (fuelQty || '')}
                            onChange={(e) => {
                              const val = parseFloat(e.target.value) || 0
                              if (fuelInputType === 'inr') handleFuelInrChange(val)
                              else handleFuelQtyChange(val)
                            }}
                            placeholder={fuelInputType === 'inr' ? 'e.g. 150000' : 'e.g. 20000'}
                            className={`w-full bg-white border border-slate-300 rounded-xl ${
                              fuelInputType === 'inr' ? 'pl-7' : 'pl-3'
                            } pr-8 py-1.5 text-slate-900 font-mono font-bold text-sm focus:border-amber-600 focus:outline-none`}
                          />
                          {fuelInputType === 'qty' && (
                            <span className="text-slate-400 font-mono text-xs absolute right-3 top-2">
                              {FUEL_RATES[fuelType]?.unit}
                            </span>
                          )}
                        </div>
                        <div className="text-[11px] text-slate-500">
                          {fuelInputType === 'inr' ? (
                            <>
                              ≈ <strong className="text-amber-800 font-mono">{fuelQty.toLocaleString()} {FUEL_RATES[fuelType]?.unit}</strong> ({FUEL_RATES[fuelType]?.label})
                            </>
                          ) : (
                            <>
                              ≈ <strong className="text-amber-800 font-mono">₹{fuelInr.toLocaleString()}</strong> monthly fuel spend
                            </>
                          )}
                        </div>
                      </>
                    ) : (
                      <div className="p-2.5 rounded-lg bg-emerald-50/80 border border-emerald-200 text-emerald-900 text-[11px] flex items-center gap-1.5">
                        <Info className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                        <span>All electric operations. No combustion fuel configured.</span>
                      </div>
                    )}

                    {/* Validation alerts */}
                    {fuelErrors.map((err, i) => (
                      <div key={i} className="p-2 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-[11px] flex items-start gap-1.5">
                        <AlertCircle className="w-3.5 h-3.5 text-rose-600 shrink-0 mt-0.5" />
                        <span>{err}</span>
                      </div>
                    ))}
                    {fuelWarnings.map((warn, i) => (
                      <div key={i} className="p-2 rounded-lg bg-amber-50 border border-amber-200 text-amber-900 text-[11px] flex items-start gap-1.5">
                        <AlertTriangle className="w-3.5 h-3.5 text-amber-600 shrink-0 mt-0.5" />
                        <span>{warn}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              {/* Section 3: Production Scale & Shift Hours */}
              <div className="pt-3 border-t border-slate-100">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                  {/* Production Output */}
                  <div className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/40 space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-semibold text-slate-900">
                        Monthly Production Output
                      </span>
                      <span className="font-mono font-bold text-emerald-700 text-xs">
                        {outputTonnes} Tonnes <span className="text-slate-400 font-normal text-[10px]">({(outputTonnes * 1000).toLocaleString()} kg)</span>
                      </span>
                    </div>
                    <input
                      type="range"
                      min="5"
                      max="500"
                      step="5"
                      value={outputTonnes}
                      onChange={(e) => setOutputTonnes(parseInt(e.target.value) || 10)}
                      className="w-full accent-emerald-600 cursor-pointer h-1.5 bg-slate-200 rounded-lg"
                    />
                    <div className="flex items-center justify-between gap-1 pt-0.5">
                      {[15, 50, 150, 300].map((t) => (
                        <button
                          key={t}
                          type="button"
                          onClick={() => setOutputTonnes(t)}
                          className={`text-[10px] px-2 py-0.5 rounded font-mono transition-colors ${
                            outputTonnes === t
                              ? 'bg-emerald-600 text-white font-bold'
                              : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-100'
                          }`}
                        >
                          {t}T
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

                  {/* Operating Shifts */}
                  <div className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/40 space-y-2.5">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-semibold text-slate-900">
                        Daily Operating Schedule
                      </span>
                      <div className="flex items-center bg-white border border-slate-200 rounded-lg p-0.5 text-[10px]">
                        <button
                          type="button"
                          onClick={() => setShiftInputType('shifts')}
                          className={`px-2 py-0.5 rounded font-semibold transition-colors ${
                            shiftInputType === 'shifts'
                              ? 'bg-emerald-600 text-white'
                              : 'text-slate-600 hover:text-slate-900'
                          }`}
                        >
                          Shifts
                        </button>
                        <button
                          type="button"
                          onClick={() => setShiftInputType('hours')}
                          className={`px-2 py-0.5 rounded font-semibold transition-colors ${
                            shiftInputType === 'hours'
                              ? 'bg-emerald-600 text-white'
                              : 'text-slate-600 hover:text-slate-900'
                          }`}
                        >
                          Hours/day
                        </button>
                      </div>
                    </div>

                    {/* Manual Entry Input */}
                    <div className="relative">
                      <input
                        type="number"
                        min="0.1"
                        max={shiftInputType === 'shifts' ? 3 : 24}
                        step="any"
                        value={
                          shiftHours === 0
                            ? ''
                            : shiftInputType === 'shifts'
                            ? Math.round((shiftHours / 8) * 100) / 100
                            : shiftHours
                        }
                        onChange={(e) => {
                          const val = parseFloat(e.target.value)
                          if (isNaN(val) || val <= 0) {
                            setShiftHours(0)
                          } else if (shiftInputType === 'shifts') {
                            const clamped = Math.max(0.25, Math.min(3, val))
                            setShiftHours(Math.round(clamped * 8 * 10) / 10)
                          } else {
                            const clamped = Math.max(1, Math.min(24, val))
                            setShiftHours(clamped)
                          }
                        }}
                        placeholder={shiftInputType === 'shifts' ? 'e.g. 2' : 'e.g. 16'}
                        className="w-full bg-white border border-slate-300 rounded-xl pl-3 pr-20 py-1.5 text-slate-900 font-mono font-bold text-sm focus:border-emerald-600 focus:outline-none"
                      />
                      <span className="text-slate-400 font-medium text-xs absolute right-3 top-2 pointer-events-none">
                        {shiftInputType === 'shifts' ? 'Shifts' : 'Hours/day'}
                      </span>
                    </div>

                    {/* Quick Preset Buttons */}
                    <div className="grid grid-cols-3 gap-1.5">
                      {[
                        { hours: 8, label: '1 Shift', sub: '8h/day' },
                        { hours: 16, label: '2 Shifts', sub: '16h/day' },
                        { hours: 24, label: '3 Shifts', sub: '24h/day' },
                      ].map((s) => (
                        <button
                          key={s.hours}
                          type="button"
                          onClick={() => setShiftHours(s.hours)}
                          className={`py-1.5 px-1.5 rounded-xl border text-center transition-all ${
                            shiftHours === s.hours
                              ? 'bg-emerald-50 border-emerald-500 text-emerald-950 font-bold ring-1 ring-emerald-500 shadow-2xs'
                              : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
                          }`}
                        >
                          <span className="text-xs font-bold block">{s.label}</span>
                          <span className="text-[10px] text-slate-500 block mt-0.5">{s.sub}</span>
                        </button>
                      ))}
                    </div>

                    {/* Helper / Equivalence */}
                    <div className="flex items-center justify-between text-[11px] text-slate-500">
                      <span>
                        {shiftHours > 0 ? (
                          shiftInputType === 'shifts' ? (
                            <>
                              ≈ <strong className="text-emerald-700 font-mono">{shiftHours} operating hours/day</strong>
                            </>
                          ) : (
                            <>
                              ≈ <strong className="text-emerald-700 font-mono">{(shiftHours / 8).toFixed(1)} shifts/day</strong>
                            </>
                          )
                        ) : (
                          <span className="text-rose-600 font-medium">Please enter operating schedule</span>
                        )}
                      </span>
                      {shiftHours > 0 && shiftHours !== 8 && shiftHours !== 16 && shiftHours !== 24 && (
                        <span className="text-[9px] font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200 px-1.5 py-0.2 rounded-md">
                          Custom
                        </span>
                      )}
                    </div>

                    {/* Shift error message */}
                    {shiftErrors.map((err, i) => (
                      <div key={i} className="flex items-center gap-1 text-rose-600 text-[11px] font-medium">
                        <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                        <span>{err}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>

            {/* Sticky Action Footer */}
            <div className="px-4 sm:px-6 py-3 border-t border-slate-100 bg-white flex flex-col sm:flex-row items-center justify-between gap-2 shrink-0">
              <span className="text-[11px] text-slate-500 truncate hidden sm:inline">
                Calculates Scope 1, 2, 3 GHG inventory and Pareto hotspots automatically.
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
                  <div className="p-4 rounded-xl bg-white border border-emerald-200 shadow-xs space-y-4">
                    {/* Header: Issuer, Category, Engine & Confidence */}
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                      <div className="flex flex-wrap items-center gap-2">
                        <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                        <span className="font-bold text-slate-900 text-xs">
                          Extracted Telemetry: {parsedBill.issuer}
                        </span>
                        <Badge variant="outline" className="text-[10px] bg-slate-50 text-slate-700 border-slate-200">
                          {parsedBill.tariff_category}
                        </Badge>
                        {/* Scope pill */}
                        {parsedBill.is_fuel_missing ? (
                          <Badge variant="outline" className="text-[10px] bg-blue-50 text-blue-700 border-blue-200">
                            Scope 2 Grid Electricity
                          </Badge>
                        ) : parsedBill.is_power_missing ? (
                          <Badge variant="outline" className="text-[10px] bg-amber-50 text-amber-800 border-amber-200">
                            Scope 1 Thermal Fuel
                          </Badge>
                        ) : (
                          <Badge variant="outline" className="text-[10px] bg-emerald-50 text-emerald-800 border-emerald-200">
                            Scope 1 & 2 Combined
                          </Badge>
                        )}
                      </div>

                      <div className="flex items-center gap-2">
                        {parsedBill.extraction_source === 'ollama_qwen3_8b' ? (
                          <Badge variant="outline" className="text-[10px] bg-emerald-50 text-emerald-800 border-emerald-300 font-mono gap-1">
                            <Sparkles className="w-2.5 h-2.5 text-emerald-600" />
                            Ollama qwen3:8b AI Parsing
                          </Badge>
                        ) : parsedBill.extraction_source === 'pypdf_stream' ? (
                          <Badge variant="outline" className="text-[10px] bg-blue-50 text-blue-800 border-blue-300 font-mono gap-1">
                            <FileText className="w-2.5 h-2.5 text-blue-600" />
                            pypdf Digital Extraction
                          </Badge>
                        ) : parsedBill.extraction_source === 'gemini_multimodal' ? (
                          <Badge variant="outline" className="text-[10px] bg-purple-50 text-purple-700 border-purple-200 font-mono gap-1">
                            <Sparkles className="w-2.5 h-2.5 text-purple-600" />
                            Gemini Vision OCR
                          </Badge>
                        ) : (
                          <Badge variant="outline" className="text-[10px] bg-slate-50 text-slate-700 border-slate-200 font-mono">
                            DISCOM Heuristic Parser
                          </Badge>
                        )}
                        <span className="text-[11px] font-mono text-emerald-700 font-semibold">
                          Confidence: {(parsedBill.confidence_score * 100).toFixed(0)}%
                        </span>
                      </div>
                    </div>

                    {/* Extracted Metrics Grid */}
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-[11px]">
                      <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200">
                        <span className="text-slate-500 block text-[10px] font-medium">Consumer / Account</span>
                        <span className="font-bold text-slate-900 truncate block mt-0.5">
                          {parsedBill.consumer_name}
                        </span>
                      </div>
                      <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200">
                        <span className="text-slate-500 block text-[10px] font-medium">Active Energy</span>
                        <span className="font-bold text-emerald-700 block font-mono mt-0.5">
                          {parsedBill.active_energy_kwh > 0 ? `${parsedBill.active_energy_kwh.toLocaleString()} kWh` : 'Not in Document'}
                        </span>
                      </div>
                      <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200">
                        <span className="text-slate-500 block text-[10px] font-medium">Billing Demand & PF</span>
                        <span className="font-bold text-slate-900 block font-mono mt-0.5">
                          {parsedBill.maximum_demand_kva > 0 ? `${parsedBill.maximum_demand_kva} kVA (PF: ${parsedBill.power_factor})` : 'Not in Document'}
                        </span>
                      </div>
                      <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200">
                        <span className="text-slate-500 block text-[10px] font-medium">Effective Tariff</span>
                        <span className="font-bold text-slate-900 block font-mono mt-0.5">
                          {parsedBill.effective_rate_per_kwh > 0 ? `INR ${parsedBill.effective_rate_per_kwh.toFixed(2)} / kWh` : 'Standard GERC'}
                        </span>
                      </div>
                    </div>

                    {/* Detected Fuel Delivery (if present in challan) */}
                    {parsedBill.fuel_amount > 0 && (
                      <div className="flex items-center gap-2.5 p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-[11px] text-amber-900">
                        <Flame className="w-4 h-4 text-amber-600 shrink-0" />
                        <div>
                          <span className="font-semibold">Detected On-Site Fuel Delivery:</span>{' '}
                          <span className="font-bold font-mono">{parsedBill.fuel_amount.toLocaleString()} {parsedBill.fuel_unit}</span> of {(parsedBill.fuel_type || 'fuel').toUpperCase()}
                        </div>
                      </div>
                    )}

                    {/* Collapsible Verifiable Raw Extracted Text */}
                    {parsedBill.raw_text_snippet && (
                      <div className="rounded-lg border border-slate-200 overflow-hidden bg-slate-50">
                        <button
                          type="button"
                          onClick={() => setShowRawSnippet(!showRawSnippet)}
                          className="w-full flex items-center justify-between p-2.5 text-left text-slate-700 hover:bg-slate-100 transition-colors text-[11px] font-semibold"
                        >
                          <span className="flex items-center gap-1.5">
                            <FileText className="w-3.5 h-3.5 text-emerald-600" />
                            <span>View Verifiable Raw Document Text ({parsedBill.raw_text_snippet.length} chars)</span>
                          </span>
                          <span className="flex items-center gap-1 text-[10px] text-slate-500 font-normal">
                            {showRawSnippet ? 'Hide' : 'Inspect Verbatim Text'}
                            {showRawSnippet ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                          </span>
                        </button>
                        {showRawSnippet && (
                          <div className="p-3 border-t border-slate-200 bg-slate-100/70 space-y-1.5">
                            <pre className="p-2.5 bg-white text-slate-800 font-mono text-[10px] rounded max-h-44 overflow-y-auto whitespace-pre-wrap leading-relaxed border border-slate-300 selection:bg-emerald-100 selection:text-emerald-900">
                              {parsedBill.raw_text_snippet}
                            </pre>
                            <p className="text-[10px] text-slate-500 italic">
                              Extracted verbatim via digital stream parser and structured by local Ollama qwen3:8b.
                            </p>
                          </div>
                        )}
                      </div>
                    )}

                    {/* Scope 1 / Scope 2 Bridging Form ("Complete the Plant Picture") */}
                    <div className="p-3.5 sm:p-4 rounded-xl bg-amber-50/70 border border-amber-200 space-y-3">
                      <div className="flex items-start gap-2.5">
                        <AlertTriangle className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
                        <div className="space-y-0.5">
                          <h4 className="font-bold text-xs text-amber-950">
                            Industrial Boundary: Complete the Plant Picture
                          </h4>
                          <p className="text-[11px] text-amber-800 leading-relaxed">
                            {parsedBill.is_fuel_missing
                              ? 'An electricity bill accounts strictly for Scope 2 grid power. To compute total plant emissions (kg CO2e/kg product) and calibrate boiler optimization, please confirm your boiler fuel and monthly output.'
                              : parsedBill.is_power_missing
                              ? 'This fuel challan accounts for Scope 1 thermal fuel. To compute complete baseline emissions and electrical savings, please confirm your monthly grid power.'
                              : 'Review and confirm your facility sector and monthly production output to complete the calibrated model.'}
                          </p>
                        </div>
                      </div>

                      {/* Hidden companion file input */}
                      <input
                        type="file"
                        ref={companionBillInputRef}
                        onChange={handleCompanionBillUpload}
                        accept=".pdf,.png,.jpg,.jpeg,.txt,.csv"
                        className="hidden"
                      />

                      {/* Scope 1 Fuel Inputs (if electricity bill uploaded) */}
                      {parsedBill.is_fuel_missing && (
                        <div className="space-y-2.5 pt-2 border-t border-amber-200/80">
                          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                            <span className="font-bold text-xs text-slate-900 flex items-center gap-1.5">
                              <Flame className="w-3.5 h-3.5 text-amber-600" />
                              Boiler Thermal Fuel (Scope 1)
                            </span>
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              disabled={isExtractingBill}
                              onClick={() => companionBillInputRef.current?.click()}
                              className="h-7 text-[11px] bg-white border-amber-300 hover:bg-amber-100/60 text-amber-900 gap-1.5 font-semibold shadow-2xs"
                            >
                              <Upload className="w-3 h-3" />
                              Pair Fuel Delivery Challan
                            </Button>
                          </div>

                          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                            <div>
                              <label className="block text-[10px] font-bold text-slate-600 mb-1">
                                Primary Fuel Type
                              </label>
                              <select
                                value={companionFuelType}
                                onChange={(e) => handleCompanionFuelTypeChange(e.target.value)}
                                className="w-full bg-white border border-slate-300 rounded-lg px-2.5 py-1.5 text-xs text-slate-900 font-semibold focus:border-emerald-600 focus:outline-none"
                              >
                                {Object.entries(FUEL_RATES).map(([key, info]) => (
                                  <option key={key} value={key}>
                                    {info.label}
                                  </option>
                                ))}
                              </select>
                            </div>

                            {companionFuelType !== 'none' && (
                              <>
                                <div>
                                  <label className="block text-[10px] font-bold text-slate-600 mb-1">
                                    Monthly Quantity ({FUEL_RATES[companionFuelType]?.unit || 'kg'})
                                  </label>
                                  <input
                                    type="number"
                                    min="0"
                                    value={companionFuelQty}
                                    onChange={(e) => handleCompanionFuelQtyChange(Number(e.target.value))}
                                    className="w-full bg-white border border-slate-300 rounded-lg px-2.5 py-1.5 text-xs text-slate-900 font-semibold font-mono focus:border-emerald-600 focus:outline-none"
                                  />
                                </div>
                                <div>
                                  <label className="block text-[10px] font-bold text-slate-600 mb-1">
                                    Estimated Fuel Spend (INR / month)
                                  </label>
                                  <input
                                    type="number"
                                    min="0"
                                    value={companionFuelInr}
                                    onChange={(e) => handleCompanionFuelInrChange(Number(e.target.value))}
                                    className="w-full bg-white border border-slate-300 rounded-lg px-2.5 py-1.5 text-xs text-slate-900 font-semibold font-mono focus:border-emerald-600 focus:outline-none"
                                  />
                                </div>
                              </>
                            )}
                          </div>
                        </div>
                      )}

                      {/* Scope 2 Grid Power Inputs (if fuel challan uploaded) */}
                      {parsedBill.is_power_missing && (
                        <div className="space-y-2.5 pt-2 border-t border-amber-200/80">
                          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                            <span className="font-bold text-xs text-slate-900 flex items-center gap-1.5">
                              <Zap className="w-3.5 h-3.5 text-emerald-600" />
                              Grid Electricity (Scope 2)
                            </span>
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              disabled={isExtractingBill}
                              onClick={() => companionBillInputRef.current?.click()}
                              className="h-7 text-[11px] bg-white border-amber-300 hover:bg-amber-100/60 text-amber-900 gap-1.5 font-semibold shadow-2xs"
                            >
                              <Upload className="w-3 h-3" />
                              Pair DGVCL Electricity Bill
                            </Button>
                          </div>

                          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                            <div>
                              <label className="block text-[10px] font-bold text-slate-600 mb-1">
                                Active Energy (kWh / month)
                              </label>
                              <input
                                type="number"
                                min="0"
                                value={companionPowerKwh}
                                onChange={(e) => handleCompanionPowerKwhChange(Number(e.target.value))}
                                className="w-full bg-white border border-slate-300 rounded-lg px-2.5 py-1.5 text-xs text-slate-900 font-semibold font-mono focus:border-emerald-600 focus:outline-none"
                              />
                            </div>
                            <div>
                              <label className="block text-[10px] font-bold text-slate-600 mb-1">
                                Electricity Bill (INR / month)
                              </label>
                              <input
                                type="number"
                                min="0"
                                value={companionPowerInr}
                                onChange={(e) => handleCompanionPowerInrChange(Number(e.target.value))}
                                className="w-full bg-white border border-slate-300 rounded-lg px-2.5 py-1.5 text-xs text-slate-900 font-semibold font-mono focus:border-emerald-600 focus:outline-none"
                              />
                            </div>
                          </div>
                        </div>
                      )}

                      {/* Sector & Production Output Parameters */}
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-2 border-t border-amber-200/80">
                        <div>
                          <label className="block text-[10px] font-bold text-slate-600 mb-1">
                            Plant Sector (Machinery Template)
                          </label>
                          <select
                            value={companionSector}
                            onChange={(e) => setCompanionSector(e.target.value)}
                            className="w-full bg-white border border-slate-300 rounded-lg px-2.5 py-1.5 text-xs text-slate-900 font-semibold focus:border-emerald-600 focus:outline-none"
                          >
                            {SECTORS.map((s) => (
                              <option key={s.key} value={s.key}>
                                {s.name} ({s.stagesText})
                              </option>
                            ))}
                          </select>
                        </div>
                        <div>
                          <label className="block text-[10px] font-bold text-slate-600 mb-1">
                            Finished Product Output (Tonnes / month)
                          </label>
                          <input
                            type="number"
                            min="1"
                            value={companionOutputTonnes}
                            onChange={(e) => setCompanionOutputTonnes(Math.max(1, Number(e.target.value)))}
                            className="w-full bg-white border border-slate-300 rounded-lg px-2.5 py-1.5 text-xs text-slate-900 font-semibold font-mono focus:border-emerald-600 focus:outline-none"
                          />
                        </div>
                      </div>
                    </div>

                    {/* Synthesize & Apply Action */}
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-2 border-t border-slate-100">
                      <p className="text-[11px] text-slate-500">
                        Synthesizes extracted telemetry with confirmed boiler fuel into continuous plant stages.
                      </p>
                      <Button
                        type="button"
                        size="sm"
                        disabled={isGeneratingQuick}
                        onClick={handleApplyExtractedBill}
                        className="bg-emerald-600 hover:bg-emerald-700 text-white font-semibold text-xs h-9 px-4 gap-1.5 shadow-xs shrink-0"
                      >
                        {isGeneratingQuick ? (
                          <>
                            <Loader2 className="w-3.5 h-3.5 animate-spin" />
                            Calibrating Factory Twin...
                          </>
                        ) : (
                          <>
                            <Check className="w-3.5 h-3.5" />
                            Synthesize Factory Digital Twin & Baseline Audit
                          </>
                        )}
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
        {/* MODE 3: ADVANCED PROCESS MACHINERY STAGES */}
        {/* ========================================================================= */}
        {mode === 'advanced' && (
          <form
            onSubmit={handleAdvancedSubmit}
            noValidate
            className="flex-1 flex flex-col min-h-0 overflow-hidden"
          >
            <div className="flex-1 overflow-y-auto p-3.5 sm:p-5 space-y-4 text-xs bg-slate-50/40">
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
