import React, { useEffect, useRef, useState } from 'react'
import {
  AlertTriangle,
  Download,
  Factory,
  Loader2,
  Plus,
  Trash2,
  Upload,
} from 'lucide-react'
import { PRESET_AUDITS, PRESET_METADATA } from '@/data/presetAudits'
import {
  generateQuickEstimate,
  getTariffSchedule,
  parseUtilityBill,
} from '@/services/api'
import {
  downloadCsvFile,
  exportOperationalCSV,
  getProcessStageCsvTemplate,
  parseProcessStageCSVWithValidation,
  type CsvValidationError,
} from '@/services/csvParser'
import type {
  AuditInput,
  ParsedBillResponse,
  ProcessStage,
  TariffSchedule,
} from '@/types/audit'
import { useI18n } from '@/lib/i18n'
import { formatINR, formatNumberIN, parseNumberIN } from '@/lib/utils'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Card, CardContent } from '@/components/ui/card'
import { StatusBadge } from '@/components/ui/status-badge'
import { toast } from '@/components/ui/sonner'

export interface AuditWizardProps {
  isOpen: boolean
  onClose: () => void
  auditInput: AuditInput
  onSaveAudit: (updated: AuditInput) => void
  onSelectPreset?: (key: string) => void
  orgId?: string
  facilityId?: string
  periodId?: string
  isDemo?: boolean
  onSavedLedger?: () => void
}

const FUEL_OPTIONS = [
  { value: 'none', label: 'None (Electric only)', unit: 'kg' },
  { value: 'coal', label: 'Coal', unit: 'kg' },
  { value: 'natural_gas', label: 'Natural gas (PNG)', unit: 'm3' },
  { value: 'diesel', label: 'Diesel', unit: 'L' },
  { value: 'furnace_oil', label: 'Furnace oil', unit: 'L' },
  { value: 'lpg', label: 'LPG', unit: 'kg' },
  { value: 'biomass', label: 'Biomass', unit: 'kg' },
]

const SECTOR_OPTIONS = [
  { value: 'textile', label: 'Textile & Dyeing' },
  { value: 'foundry', label: 'Metal & Foundry' },
  { value: 'chemical', label: 'Chemical & Pharma' },
  { value: 'food_processing', label: 'Food & Dairy' },
  { value: 'engineering', label: 'Engineering & Plastics' },
]

function getHonestSourceBadge(
  source: string | null | undefined,
  t: (k: string, vars?: Record<string, string | number>, fb?: string) => string
): { label: string; variant: 'success' | 'info' | 'warning' | 'muted' } {
  const s = (source || '').toLowerCase()
  if (s.startsWith('gemini_vision')) {
    return { label: t('extractionSources.gemini_vision', undefined, 'Gemini (Vision)'), variant: 'info' }
  }
  if (s.startsWith('gemini')) {
    return { label: t('extractionSources.gemini_text', undefined, 'Gemini (Text)'), variant: 'info' }
  }
  if (s.includes('pypdf')) {
    return { label: t('extractionSources.pypdf_local_rules', undefined, 'Local PDF text rules'), variant: 'muted' }
  }
  if (s.includes('plain_text') || s.includes('txt')) {
    return { label: t('extractionSources.plain_text_local_rules', undefined, 'Local text rules'), variant: 'muted' }
  }
  if (s.includes('csv')) {
    return { label: t('extractionSources.csv_local_rules', undefined, 'Local CSV parser'), variant: 'muted' }
  }
  if (s.includes('manual')) {
    return { label: t('extractionSources.manual_required', undefined, 'Manual entry required'), variant: 'warning' }
  }
  return { label: source || 'Unknown source', variant: 'muted' }
}

export const AuditWizard: React.FC<AuditWizardProps> = ({
  isOpen,
  onClose,
  auditInput,
  onSaveAudit,
  onSelectPreset,
}) => {
  const { t, lang } = useI18n()
  const [tab, setTab] = useState<'quick' | 'presets' | 'stages'>('quick')

  // In-memory state ONLY — zero localStorage persistence of private bill/plant inputs!
  const [facilityName, setFacilityName] = useState('')
  const [location, setLocation] = useState('')
  const [industry, setIndustry] = useState('textile')
  const [electricityKwh, setElectricityKwh] = useState('')
  const [electricityBillInr, setElectricityBillInr] = useState('')
  const [fuelType, setFuelType] = useState('none')
  const [fuelQty, setFuelQty] = useState('')
  const [fuelSpendInr, setFuelSpendInr] = useState('')
  const [outputTonnes, setOutputTonnes] = useState('')
  const [shiftHours, setShiftHours] = useState('16')
  const [tariffSchedule, setTariffSchedule] = useState<TariffSchedule | null>(null)
  const [tariffError, setTariffError] = useState<string | null>(null)
  const [submittingQuick, setSubmittingQuick] = useState(false)
  const [quickError, setQuickError] = useState<string | null>(null)

  // Quick Bill Parse (calls /api/audit/parse-bill)
  const [billFileLoading, setBillFileLoading] = useState(false)
  const [billError, setBillError] = useState<string | null>(null)
  const [parsedBill, setParsedBill] = useState<ParsedBillResponse | null>(null)
  const billInputRef = useRef<HTMLInputElement>(null)

  // Process Stage Editor state (in-memory only)
  const [stageForm, setStageForm] = useState<AuditInput>(() =>
    JSON.parse(JSON.stringify(auditInput))
  )
  const [csvErrors, setCsvErrors] = useState<CsvValidationError[]>([])
  const [csvWarnings, setCsvWarnings] = useState<string[]>([])
  const csvInputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (!isOpen) return
    setStageForm(JSON.parse(JSON.stringify(auditInput)))
    setFacilityName(auditInput.facility_name || '')
    setLocation(auditInput.location || '')
    setIndustry(auditInput.industry_type || 'textile')
    setQuickError(null)
    setBillError(null)
    setParsedBill(null)
    setCsvErrors([])
    setCsvWarnings([])

    // Derive initial displayed quick inputs purely in memory from current auditInput
    const totalKwh = auditInput.stages.reduce((sum, s) => sum + (s.electricity_kwh || 0), 0)
    setElectricityKwh(totalKwh > 0 ? String(Math.round(totalKwh)) : '')
    const fuelStage = auditInput.stages.find((s) => s.fuel_type && s.fuel_type !== 'none')
    setFuelType(fuelStage?.fuel_type || 'none')
    const totalFuel = auditInput.stages.reduce(
      (sum, s) => sum + (s.fuel_type && s.fuel_type !== 'none' ? s.fuel_consumption_amount || 0 : 0),
      0
    )
    setFuelQty(totalFuel > 0 ? String(Math.round(totalFuel)) : '')
    const maxOutputKg = Math.max(0, ...auditInput.stages.map((s) => s.monthly_production_output_kg || 0))
    setOutputTonnes(maxOutputKg > 0 ? String(Math.round(maxOutputKg / 1000)) : '')

    // Fetch tariff reference from backend (zero hardcoded tariff fallback!)
    const controller = new AbortController()
    setTariffError(null)
    getTariffSchedule('HTP-I', { signal: controller.signal })
      .then((res) => setTariffSchedule(res))
      .catch((err) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setTariffSchedule(null)
        setTariffError(err instanceof Error ? err.message : 'Tariff schedule unavailable.')
      })
    return () => controller.abort()
  }, [isOpen, auditInput])

  const handleQuickSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setQuickError(null)
    const kwh = parseNumberIN(electricityKwh)
    const elecInr = parseNumberIN(electricityBillInr)
    const fQty = parseNumberIN(fuelQty)
    const fInr = parseNumberIN(fuelSpendInr)
    const outT = parseNumberIN(outputTonnes)
    const shifts = parseNumberIN(shiftHours) ?? 16

    if (!facilityName.trim()) {
      setQuickError('Facility name is required.')
      return
    }
    if ((kwh === null || kwh < 0) && (elecInr === null || elecInr < 0)) {
      setQuickError('Enter monthly electricity consumption (kWh) or bill amount (₹).')
      return
    }
    if (outT !== null && outT <= 0) {
      setQuickError('Monthly production output must be positive when supplied.')
      return
    }

    setSubmittingQuick(true)
    try {
      const unit = FUEL_OPTIONS.find((f) => f.value === fuelType)?.unit || 'kg'
      const result = await generateQuickEstimate({
        facility_name: facilityName.trim(),
        industry_type: industry,
        location: location.trim() || undefined,
        monthly_electricity_kwh: kwh,
        monthly_electricity_bill_inr: elecInr,
        fuel_type: fuelType,
        monthly_fuel_amount: fuelType === 'none' ? 0 : fQty,
        monthly_fuel_spend_inr: fuelType === 'none' ? 0 : fInr,
        fuel_unit: unit,
        monthly_production_output_kg: outT !== null ? outT * 1000 : null,
        shift_hours_per_day: Math.min(24, Math.max(1, shifts)),
      })
      onSaveAudit(result)
      toast.success(t('wizard.stageEstimateReady'))
      onClose()
    } catch (err) {
      setQuickError(err instanceof Error ? err.message : 'Quick estimate failed.')
    } finally {
      setSubmittingQuick(false)
    }
  }

  const handleBillParse = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    setBillFileLoading(true)
    setBillError(null)
    setParsedBill(null)
    try {
      const res = await parseUtilityBill(file)
      setParsedBill(res)
      if (res.active_energy_kwh !== null && res.active_energy_kwh !== undefined) {
        setElectricityKwh(String(res.active_energy_kwh))
      }
      if (res.total_bill_amount_inr !== null && res.total_bill_amount_inr !== undefined) {
        setElectricityBillInr(String(res.total_bill_amount_inr))
      }
      if (res.fuel_type && res.fuel_type !== 'none') {
        setFuelType(res.fuel_type)
      }
      if (res.fuel_amount !== null && res.fuel_amount !== undefined) {
        setFuelQty(String(res.fuel_amount))
      }
      if (res.consumer_name) {
        setFacilityName(res.consumer_name)
      }
    } catch (err) {
      setBillError(err instanceof Error ? err.message : 'Failed to parse document.')
    } finally {
      setBillFileLoading(false)
    }
  }

  const handleSelectPresetCard = (key: string) => {
    if (onSelectPreset) {
      onSelectPreset(key)
    } else if (PRESET_AUDITS[key]) {
      onSaveAudit(JSON.parse(JSON.stringify(PRESET_AUDITS[key])))
    }
    toast.success(`Loaded Gujarat preset: ${PRESET_METADATA[key]?.label || key}`)
    onClose()
  }

  const handleStageChange = (idx: number, field: keyof ProcessStage, val: unknown) => {
    setStageForm((prev) => {
      const stages = [...prev.stages]
      stages[idx] = { ...stages[idx], [field]: val }
      return { ...prev, stages }
    })
  }

  const handleAddStage = () => {
    setStageForm((prev) => ({
      ...prev,
      stages: [
        ...prev.stages,
        {
          id: `stg-${Date.now().toString().slice(-5)}`,
          name: 'New Process Stage',
          category: 'thermal',
          fuel_type: 'none',
          fuel_consumption_amount: 0,
          fuel_unit: 'kg',
          electricity_kwh: 0,
          raw_materials: [],
          waste_streams: [],
          operating_hours_per_month: 400,
          monthly_production_output_kg: 0,
        },
      ],
    }))
  }

  const handleRemoveStage = (idx: number) => {
    setStageForm((prev) => ({
      ...prev,
      stages: prev.stages.filter((_, i) => i !== idx),
    }))
  }

  const handleImportStageCsv = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    setCsvErrors([])
    setCsvWarnings([])
    try {
      const text = await file.text()
      const parsed = parseProcessStageCSVWithValidation(
        text,
        stageForm.facility_name,
        stageForm.industry_type,
        stageForm.location,
        stageForm.reporting_period,
        stageForm.grid_region
      )
      setCsvErrors(parsed.errors)
      setCsvWarnings(parsed.warnings)
      if (parsed.auditInput.stages.length > 0) {
        setStageForm(parsed.auditInput)
        toast.success(`Parsed ${parsed.auditInput.stages.length} stage rows.`)
      } else {
        toast.error('No valid stage rows found in CSV.')
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Failed to parse CSV.')
    }
  }

  const handleDownloadTemplate = () => {
    const content = getProcessStageCsvTemplate()
    const blob = new Blob([`\uFEFF${content}`], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = 'carbonkhata_process_stage_template.csv'
    document.body.appendChild(link)
    link.click()
    setTimeout(() => {
      document.body.removeChild(link)
      URL.revokeObjectURL(url)
    }, 1000)
  }

  const handleExportStages = () => {
    exportOperationalCSV(stageForm)
  }

  const handleDownloadSampleNote = () => {
    downloadCsvFile(
      'carbonkhata_stage_example.csv',
      ['Stage_ID', 'Stage_Name', 'Category', 'Fuel_Type', 'Fuel_Amount', 'Fuel_Unit', 'Electricity_kWh', 'Raw_Materials', 'Waste_Streams', 'Monthly_Output_kg', 'Operating_Hours'],
      stageForm.stages.map((s) => [
        s.id,
        s.name,
        s.category,
        s.fuel_type || 'none',
        s.fuel_consumption_amount,
        s.fuel_unit || 'kg',
        s.electricity_kwh,
        s.raw_materials.map((m) => `${m.name}:${m.amount_kg}`).join(';'),
        s.waste_streams.map((w) => `${w.name}:${w.amount_kg}:${w.waste_type}:${w.treatment_method || 'unspecified'}`).join(';'),
        s.monthly_production_output_kg,
        s.operating_hours_per_month,
      ])
    )
  }

  const sourceBadge = parsedBill ? getHonestSourceBadge(parsedBill.extraction_source, t) : null

  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-4xl max-h-[92vh] overflow-y-auto">
        <DialogHeader>
          <div className="flex flex-wrap items-center gap-2">
            <Factory className="h-4 w-4 text-primary" aria-hidden="true" />
            <DialogTitle>{t('wizard.title')}</DialogTitle>
            <StatusBadge status="illustrative" />
          </div>
          <DialogDescription>{t('wizard.subtitle')}</DialogDescription>
        </DialogHeader>

        <div className="rounded-lg border border-border bg-muted/40 px-3 py-2 text-xs text-muted-foreground">
          {t('wizard.inMemoryNotice')}
        </div>

        <Tabs value={tab} onValueChange={(v) => setTab(v as typeof tab)}>
          <TabsList className="grid w-full grid-cols-3">
            <TabsTrigger value="quick">{t('wizard.quickTab')}</TabsTrigger>
            <TabsTrigger value="presets">{t('wizard.presetsTab')}</TabsTrigger>
            <TabsTrigger value="stages">{t('wizard.stagesTab')}</TabsTrigger>
          </TabsList>

          {/* TAB 1: QUICK SETUP */}
          <TabsContent value="quick" className="mt-4 space-y-4">
            <form onSubmit={handleQuickSubmit} className="space-y-4 text-sm">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div className="space-y-1">
                  <Label htmlFor="wiz-name" className="text-xs">{lang === 'hi' ? 'इकाई का नाम *' : 'Facility name *'}</Label>
                  <Input id="wiz-name" required value={facilityName} onChange={(e) => setFacilityName(e.target.value)} />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="wiz-sector" className="text-xs">{lang === 'hi' ? 'क्षेत्र' : 'Sector'}</Label>
                  <Select value={industry} onValueChange={setIndustry}>
                    <SelectTrigger id="wiz-sector"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      {SECTOR_OPTIONS.map((s) => (
                        <SelectItem key={s.value} value={s.value}>{s.label}</SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-1">
                  <Label htmlFor="wiz-loc" className="text-xs">{lang === 'hi' ? 'स्थान' : 'Location'}</Label>
                  <Input id="wiz-loc" value={location} onChange={(e) => setLocation(e.target.value)} placeholder={lang === 'hi' ? 'शहर, राज्य' : 'City, State'} />
                </div>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div className="space-y-1">
                  <Label htmlFor="wiz-kwh" className="text-xs">{lang === 'hi' ? 'मासिक बिजली (kWh)' : 'Monthly electricity (kWh)'}</Label>
                  <Input id="wiz-kwh" type="number" min={0} value={electricityKwh} onChange={(e) => setElectricityKwh(e.target.value)} className="tabular-nums" />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="wiz-elec-inr" className="text-xs">{lang === 'hi' ? 'मासिक बिजली बिल (₹, वैकल्पिक)' : 'Monthly electricity bill (₹, optional)'}</Label>
                  <Input id="wiz-elec-inr" type="number" min={0} value={electricityBillInr} onChange={(e) => setElectricityBillInr(e.target.value)} className="tabular-nums" />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="wiz-fuel-type" className="text-xs">{lang === 'hi' ? 'तापीय ईंधन प्रकार' : 'Thermal fuel type'}</Label>
                  <Select value={fuelType} onValueChange={setFuelType}>
                    <SelectTrigger id="wiz-fuel-type"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      {FUEL_OPTIONS.map((f) => (
                        <SelectItem key={f.value} value={f.value}>{f.label}</SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-1">
                  <Label htmlFor="wiz-fuel-qty" className="text-xs">
                    {lang === 'hi' ? 'ईंधन मात्रा' : 'Fuel quantity'} ({FUEL_OPTIONS.find((f) => f.value === fuelType)?.unit || 'kg'})
                  </Label>
                  <Input
                    id="wiz-fuel-qty"
                    type="number"
                    min={0}
                    disabled={fuelType === 'none'}
                    value={fuelQty}
                    onChange={(e) => setFuelQty(e.target.value)}
                    className="tabular-nums"
                  />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="wiz-fuel-inr" className="text-xs">{lang === 'hi' ? 'मासिक ईंधन खर्च (₹, वैकल्पिक)' : 'Monthly fuel spend (₹, optional)'}</Label>
                  <Input
                    id="wiz-fuel-inr"
                    type="number"
                    min={0}
                    disabled={fuelType === 'none'}
                    value={fuelSpendInr}
                    onChange={(e) => setFuelSpendInr(e.target.value)}
                    className="tabular-nums"
                  />
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div className="space-y-1">
                    <Label htmlFor="wiz-out" className="text-xs">{lang === 'hi' ? 'उत्पादन (टन/माह)' : 'Output (tonnes/mo)'}</Label>
                    <Input id="wiz-out" type="number" min={0} step="0.1" value={outputTonnes} onChange={(e) => setOutputTonnes(e.target.value)} className="tabular-nums" />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="wiz-hrs" className="text-xs">{lang === 'hi' ? 'घंटे / दिन' : 'Hours / day'}</Label>
                    <Input id="wiz-hrs" type="number" min={1} max={24} value={shiftHours} onChange={(e) => setShiftHours(e.target.value)} className="tabular-nums" />
                  </div>
                </div>
              </div>

              {tariffSchedule ? (
                <p className="text-xs text-muted-foreground tabular-nums">
                  {lang === 'hi' ? 'संदर्भ टैरिफ' : 'Reference tariff'} ({tariffSchedule.regulatory_body} · {tariffSchedule.category}):{' '}
                  {formatINR(tariffSchedule.effective_rate_inr_per_kwh, 2)}/kWh
                </p>
              ) : tariffError ? (
                <p className="text-xs text-muted-foreground">
                  {lang === 'hi' ? 'टैरिफ संदर्भ उपलब्ध नहीं है' : 'Tariff reference unavailable'} ({tariffError}). {lang === 'hi' ? 'ऊपर स्पष्ट kWh या बिल राशि दर्ज करें।' : 'Enter explicit kWh or bill amount above.'}
                </p>
              ) : null}

              {/* Quick Bill Pre-Fill (honest BUG-02 tags, zero fake defaults) */}
              <div className="rounded-lg border border-dashed border-border p-3 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-foreground">
                    {lang === 'hi' ? 'वैकल्पिक: उपयोगिता बिल / इनवॉइस से भरें' : 'Optional: Pre-fill from utility bill / invoice'}
                  </span>
                  <input
                    ref={billInputRef}
                    type="file"
                    accept=".pdf,.png,.jpg,.jpeg,.txt,.csv"
                    onChange={handleBillParse}
                    className="hidden"
                  />
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={billFileLoading}
                    onClick={() => billInputRef.current?.click()}
                  >
                    {billFileLoading ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                    ) : (
                      <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                    )}
                    {lang === 'hi' ? 'बिल पढ़ें' : 'Parse bill'}
                  </Button>
                </div>

                {billError ? (
                  <p className="text-xs text-destructive">{billError}</p>
                ) : null}

                {parsedBill && sourceBadge ? (
                  <div className="rounded-md border border-border bg-muted/30 p-2.5 text-xs space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant={sourceBadge.variant}>{sourceBadge.label}</Badge>
                      {parsedBill.confidence_score !== null && parsedBill.confidence_score !== undefined ? (
                        <span className="tabular-nums text-muted-foreground">
                          {lang === 'hi' ? 'स्कोर' : 'Score'}: {formatNumberIN(parsedBill.confidence_score * 100, 0)}%
                        </span>
                      ) : null}
                    </div>
                    <p className="text-muted-foreground tabular-nums">
                      kWh: {parsedBill.active_energy_kwh ?? '—'} · Bill: {formatINR(parsedBill.total_bill_amount_inr)} · Period: {parsedBill.billing_period || '—'}
                    </p>
                    {parsedBill.missing_data_warnings?.length ? (
                      <p className="text-warning">{parsedBill.missing_data_warnings.join(' ')}</p>
                    ) : null}
                  </div>
                ) : null}
              </div>

              {quickError ? (
                <div className="flex items-start gap-2 rounded-lg border border-destructive/40 bg-card p-2.5 text-xs text-destructive">
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>{quickError}</span>
                </div>
              ) : null}

              <DialogFooter>
                <Button type="button" variant="outline" onClick={onClose}>
                  {t('common.cancel')}
                </Button>
                <Button type="submit" disabled={submittingQuick}>
                  {submittingQuick ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  ) : null}
                  {lang === 'hi' ? 'अनुमान बनाएँ' : 'Generate estimate'}
                </Button>
              </DialogFooter>
            </form>
          </TabsContent>

          {/* TAB 2: 4 GUJARAT INDUSTRIAL PRESETS */}
          <TabsContent value="presets" className="mt-4 space-y-4">
            <div className="rounded-lg border border-info/40 bg-[hsl(var(--info-surface))] p-3 text-xs text-foreground">
              {lang === 'hi' ? 'ये 4 गुजरात औद्योगिक क्षेत्र टेम्पलेट कानपुर मेटल वर्क्स नमूना कार्यक्षेत्र से अलग रखे गए हैं। ये केवल त्वरित परिचय के लिए उदाहरणात्मक प्रक्रिया-चरण आँकड़े उपयोग करते हैं।' : 'These 4 Gujarat industrial sector templates are kept separate from the isolated Kanpur Metal Works sample workspace. They use illustrative process-stage figures for rapid walkthroughs only.'}
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {Object.values(PRESET_METADATA).map((meta) => {
                const preset = PRESET_AUDITS[meta.key]
                if (!preset) return null
                return (
                  <Card key={meta.key} className="hover:border-primary/50 transition-colors">
                    <CardContent className="pt-4 space-y-2.5">
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <h3 className="text-sm font-semibold text-foreground">
                            {lang === 'hi' ? meta.labelHi : meta.label}
                          </h3>
                          <p className="text-xs text-muted-foreground mt-0.5">
                            {preset.location}
                          </p>
                        </div>
                        <StatusBadge status="illustrative" />
                      </div>
                      <p className="text-xs text-muted-foreground">
                        {preset.stages.length} process stages · {meta.note}
                      </p>
                      <Button
                        size="sm"
                        variant="outline"
                        className="w-full"
                        onClick={() => handleSelectPresetCard(meta.key)}
                      >
                        {lang === 'hi' ? 'टेम्पलेट लोड करें' : 'Load preset'}
                      </Button>
                    </CardContent>
                  </Card>
                )
              })}
            </div>
          </TabsContent>

          {/* TAB 3: PROCESS STAGE EDITOR + CSV IMPORT/EXPORT */}
          <TabsContent value="stages" className="mt-4 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <input
                  ref={csvInputRef}
                  type="file"
                  accept=".csv"
                  onChange={handleImportStageCsv}
                  className="hidden"
                />
                <Button size="sm" variant="outline" onClick={() => csvInputRef.current?.click()}>
                  <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                  {lang === 'hi' ? 'चरण CSV आयात करें' : 'Import stage CSV'}
                </Button>
                <Button size="sm" variant="outline" onClick={handleDownloadTemplate}>
                  <Download className="h-3.5 w-3.5" aria-hidden="true" />
                  {lang === 'hi' ? 'CSV टेम्पलेट' : 'CSV template'}
                </Button>
                <Button size="sm" variant="outline" onClick={handleExportStages}>
                  {lang === 'hi' ? 'चरण CSV निर्यात करें' : 'Export stage CSV'}
                </Button>
                <Button size="sm" variant="ghost" onClick={handleDownloadSampleNote}>
                  {lang === 'hi' ? 'सुरक्षित निर्यात प्रति' : 'Safe export copy'}
                </Button>
              </div>
              <Button size="sm" onClick={handleAddStage}>
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                {lang === 'hi' ? 'चरण जोड़ें' : 'Add stage'}
              </Button>
            </div>

            {csvErrors.length > 0 ? (
              <div className="rounded-lg border border-destructive/40 bg-card p-3 text-xs text-destructive space-y-1">
                <div className="font-semibold">{lang === 'hi' ? 'CSV सत्यापन त्रुटियाँ' : 'CSV validation errors'} ({csvErrors.length})</div>
                {csvErrors.slice(0, 8).map((err, i) => (
                  <p key={i}>Row {err.row} ({err.column}): {err.message}</p>
                ))}
              </div>
            ) : null}

            {csvWarnings.length > 0 ? (
              <div className="rounded-lg border border-warning/40 bg-[hsl(var(--warning-surface))] p-3 text-xs text-foreground space-y-1">
                {csvWarnings.slice(0, 5).map((w, i) => (
                  <p key={i}>• {w}</p>
                ))}
              </div>
            ) : null}

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div className="space-y-1">
                <Label className="text-xs">{lang === 'hi' ? 'इकाई का नाम' : 'Facility name'}</Label>
                <Input
                  value={stageForm.facility_name}
                  onChange={(e) => setStageForm({ ...stageForm, facility_name: e.target.value })}
                />
              </div>
              <div className="space-y-1">
                <Label className="text-xs">{lang === 'hi' ? 'क्षेत्र' : 'Sector'}</Label>
                <Input
                  value={stageForm.industry_type}
                  onChange={(e) => setStageForm({ ...stageForm, industry_type: e.target.value })}
                />
              </div>
              <div className="space-y-1">
                <Label className="text-xs">{lang === 'hi' ? 'स्थान' : 'Location'}</Label>
                <Input
                  value={stageForm.location}
                  onChange={(e) => setStageForm({ ...stageForm, location: e.target.value })}
                />
              </div>
            </div>

            <div className="space-y-3">
              {stageForm.stages.map((stage, idx) => (
                <div key={stage.id} className="rounded-lg border border-border bg-card p-3.5 space-y-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-semibold tabular-nums text-muted-foreground">
                      #{idx + 1}
                    </span>
                    <Input
                      className="flex-1 min-w-[160px]"
                      value={stage.name}
                      onChange={(e) => handleStageChange(idx, 'name', e.target.value)}
                      placeholder={lang === 'hi' ? 'चरण का नाम' : 'Stage name'}
                    />
                    <Select
                      value={stage.category}
                      onValueChange={(v) => handleStageChange(idx, 'category', v)}
                    >
                      <SelectTrigger className="w-36"><SelectValue /></SelectTrigger>
                      <SelectContent>
                        <SelectItem value="thermal">{lang === 'hi' ? 'तापीय' : 'Thermal'}</SelectItem>
                        <SelectItem value="electrical">{lang === 'hi' ? 'विद्युत' : 'Electrical'}</SelectItem>
                        <SelectItem value="chemical">{lang === 'hi' ? 'रासायनिक' : 'Chemical'}</SelectItem>
                        <SelectItem value="mechanical">{lang === 'hi' ? 'यांत्रिक' : 'Mechanical'}</SelectItem>
                        <SelectItem value="effluent">{lang === 'hi' ? 'अपशिष्ट जल' : 'Effluent'}</SelectItem>
                      </SelectContent>
                    </Select>
                    {stageForm.stages.length > 1 ? (
                      <Button
                        type="button"
                        size="icon"
                        variant="ghost"
                        aria-label={lang === 'hi' ? 'चरण हटाएँ' : 'Delete stage'}
                        onClick={() => handleRemoveStage(idx)}
                      >
                        <Trash2 className="h-4 w-4 text-destructive" aria-hidden="true" />
                      </Button>
                    ) : null}
                  </div>
                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 text-xs">
                    <div className="space-y-1">
                      <Label className="text-[11px]">{lang === 'hi' ? 'ईंधन' : 'Fuel'}</Label>
                      <Select
                        value={stage.fuel_type || 'none'}
                        onValueChange={(v) => handleStageChange(idx, 'fuel_type', v)}
                      >
                        <SelectTrigger><SelectValue /></SelectTrigger>
                        <SelectContent>
                          {FUEL_OPTIONS.map((f) => (
                            <SelectItem key={f.value} value={f.value}>{f.label}</SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    </div>
                    <div className="space-y-1">
                      <Label className="text-[11px]">{lang === 'hi' ? 'ईंधन मात्रा' : 'Fuel qty'} ({stage.fuel_unit})</Label>
                      <Input
                        type="number"
                        min={0}
                        value={stage.fuel_consumption_amount}
                        onChange={(e) => handleStageChange(idx, 'fuel_consumption_amount', Math.max(0, Number(e.target.value) || 0))}
                        className="tabular-nums"
                      />
                    </div>
                    <div className="space-y-1">
                      <Label className="text-[11px]">{lang === 'hi' ? 'बिजली (kWh)' : 'Electricity (kWh)'}</Label>
                      <Input
                        type="number"
                        min={0}
                        value={stage.electricity_kwh}
                        onChange={(e) => handleStageChange(idx, 'electricity_kwh', Math.max(0, Number(e.target.value) || 0))}
                        className="tabular-nums"
                      />
                    </div>
                    <div className="space-y-1">
                      <Label className="text-[11px]">{lang === 'hi' ? 'उत्पादन (kg/माह)' : 'Output (kg/mo)'}</Label>
                      <Input
                        type="number"
                        min={0}
                        value={stage.monthly_production_output_kg}
                        onChange={(e) => handleStageChange(idx, 'monthly_production_output_kg', Math.max(0, Number(e.target.value) || 0))}
                        className="tabular-nums"
                      />
                    </div>
                  </div>
                </div>
              ))}
            </div>

            <DialogFooter>
              <Button type="button" variant="outline" onClick={onClose}>
                {t('common.cancel')}
              </Button>
              <Button
                type="button"
                onClick={() => {
                  onSaveAudit(stageForm)
                  toast.success(lang === 'hi' ? 'प्रक्रिया चरण अपडेट किए गए।' : 'Process stages updated.')
                  onClose()
                }}
              >
                {lang === 'hi' ? 'सहेजें और पुनः गणना करें' : 'Save & recalculate'}
              </Button>
            </DialogFooter>
          </TabsContent>
        </Tabs>
      </DialogContent>
    </Dialog>
  )
}
