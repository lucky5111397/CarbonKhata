import React, { useEffect, useRef, useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  Loader2,
  Mic,
  MicOff,
  ShieldCheck,
  Sparkles,
  Trash2,
} from 'lucide-react'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { Badge } from '@/components/ui/badge'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { toast } from '@/components/ui/sonner'
import { useI18n } from '@/lib/i18n'
import { parseNumberIN } from '@/lib/utils'
import { ApiError, createLedgerRecord, parseVoiceTranscript } from '@/services/api'
import type {
  EstimationStatus,
  Facility,
  RecordKind,
  ReportingPeriod,
  VoiceParseLanguage,
} from '@/types/platform'

export interface VoiceEntryDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  facility: Facility | null
  period: ReportingPeriod | null
  onSavedDrafts: () => void
}

interface EditableVoiceDraft {
  localId: string
  selected: boolean
  record_kind: RecordKind
  activity_name: string
  fuel_or_material_type: string
  quantity: string
  original_unit: string
  amount_inr: string
  issue_date: string
  possible_dates: string[]
  date_is_ambiguous: boolean
  estimation_status: EstimationStatus
  unit_conversion_note: string
  source_clause: string
  flags: string[]
  warnings: string[]
  ready_to_save: boolean
}

interface BrowserSpeechRecognitionAlternative {
  transcript: string
}

interface BrowserSpeechRecognitionResult {
  isFinal: boolean
  0: BrowserSpeechRecognitionAlternative
}

interface BrowserSpeechRecognitionEvent {
  resultIndex: number
  results: ArrayLike<BrowserSpeechRecognitionResult>
}

interface BrowserSpeechRecognitionErrorEvent {
  error?: string
}

interface BrowserSpeechRecognition {
  lang: string
  interimResults: boolean
  continuous: boolean
  onresult: ((event: BrowserSpeechRecognitionEvent) => void) | null
  onerror: ((event: BrowserSpeechRecognitionErrorEvent) => void) | null
  onend: (() => void) | null
  start: () => void
  stop: () => void
  abort: () => void
}

type SpeechRecognitionCtor = new () => BrowserSpeechRecognition

function getSpeechRecognitionCtor(): SpeechRecognitionCtor | null {
  if (typeof window === 'undefined') return null
  const w = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor
    webkitSpeechRecognition?: SpeechRecognitionCtor
  }
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null
}

const RECORD_KIND_LABELS: Record<RecordKind, string> = {
  electricity: 'ledger.kindElectricity',
  fuel_consumption: 'ledger.kindFuelConsumption',
  fuel_purchase: 'ledger.kindFuelPurchase',
  material_purchase: 'ledger.kindMaterialPurchase',
  process_stage: 'ledger.kindProcessStage',
  waste: 'ledger.kindWaste',
}

export const VoiceEntryDialog: React.FC<VoiceEntryDialogProps> = ({
  open,
  onOpenChange,
  facility,
  period,
  onSavedDrafts,
}) => {
  const { t, lang } = useI18n()

  const [transcript, setTranscript] = useState('')
  const [parseLang, setParseLang] = useState<VoiceParseLanguage>(lang === 'hi' ? 'hi' : 'hinglish')
  const [consentChecked, setConsentChecked] = useState(false)
  const [listening, setListening] = useState(false)
  const [micError, setMicError] = useState<string | null>(null)
  const [parsing, setParsing] = useState(false)
  const [saving, setSaving] = useState(false)
  const [parseError, setParseError] = useState<string | null>(null)
  const [unresolvedWarnings, setUnresolvedWarnings] = useState<string[]>([])
  const [drafts, setDrafts] = useState<EditableVoiceDraft[]>([])

  const recognitionRef = useRef<BrowserSpeechRecognition | null>(null)

  useEffect(() => {
    setParseLang(lang === 'hi' ? 'hi' : 'hinglish')
  }, [lang])

  const stopMic = () => {
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop()
      } catch {
        // Ignore stop errors on already-ended instances
      }
      recognitionRef.current = null
    }
    setListening(false)
  }

  useEffect(() => {
    if (!open) {
      stopMic()
      setMicError(null)
      setParseError(null)
    }
    return () => {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.abort()
        } catch {
          // Ignore abort cleanup errors
        }
        recognitionRef.current = null
      }
    }
  }, [open])

  const handleStartMic = () => {
    setMicError(null)
    if (!consentChecked) {
      setMicError(
        lang === 'hi'
          ? 'माइक शुरू करने से पहले कृपया सहमति बॉक्स चुनें।'
          : 'Please confirm the privacy disclosure checkbox before starting the microphone.'
      )
      return
    }
    const Ctor = getSpeechRecognitionCtor()
    if (!Ctor) {
      setMicError(t('voice.micUnsupported'))
      return
    }
    try {
      const recog = new Ctor()
      recog.lang = parseLang === 'hi' ? 'hi-IN' : parseLang === 'en' ? 'en-IN' : 'en-IN'
      recog.interimResults = true
      recog.continuous = true

      const baseText = transcript.trim()
      let finalChunks = ''

      recog.onresult = (event: BrowserSpeechRecognitionEvent) => {
        let interim = ''
        for (let i = event.resultIndex; i < event.results.length; i += 1) {
          const item = event.results[i]
          const text = item?.[0]?.transcript ?? ''
          if (item?.isFinal) {
            finalChunks = `${finalChunks} ${text}`.trim()
          } else {
            interim = `${interim} ${text}`.trim()
          }
        }
        const combined = [baseText, finalChunks, interim].filter(Boolean).join(' ')
        setTranscript(combined)
      }

      recog.onerror = (event: BrowserSpeechRecognitionErrorEvent) => {
        const code = event?.error || ''
        if (code === 'not-allowed' || code === 'service-not-allowed') {
          setMicError(t('voice.micDenied'))
        } else if (code === 'audio-capture' || code === 'no-speech') {
          setMicError(
            lang === 'hi'
              ? 'कोई आवाज़ या माइक्रोफ़ोन नहीं मिला। नीचे टाइप या पेस्ट करें।'
              : 'No microphone audio captured. Type or paste your transcript below.'
          )
        } else {
          setMicError(t('voice.micUnsupported'))
        }
        stopMic()
      }

      recog.onend = () => {
        setListening(false)
        recognitionRef.current = null
      }

      recognitionRef.current = recog
      recog.start()
      setListening(true)
    } catch {
      setMicError(t('voice.micDenied'))
      setListening(false)
    }
  }

  const handleParse = async () => {
    const cleaned = transcript.trim()
    if (!cleaned) {
      setParseError(
        lang === 'hi'
          ? 'कृपया पहले एक ट्रांसक्रिप्ट लिखें या बोलें।'
          : 'Please speak or type a transcript before parsing.'
      )
      return
    }
    setParsing(true)
    setParseError(null)
    setUnresolvedWarnings([])
    try {
      const res = await parseVoiceTranscript({
        transcript: cleaned,
        language: parseLang,
        facility_id: facility?.id ?? null,
        period_id: period?.id ?? null,
      })
      setUnresolvedWarnings(res.unresolved_warnings || [])
      const mapped: EditableVoiceDraft[] = (res.drafts || []).map((d, idx) => ({
        localId: `${Date.now()}-${idx}-${d.draft_index}`,
        selected: d.ready_to_save,
        record_kind: d.record_kind,
        activity_name: d.activity_name || '',
        fuel_or_material_type: d.fuel_or_material_type || '',
        quantity: d.quantity_exact ?? (d.quantity !== null && d.quantity !== undefined ? String(d.quantity) : ''),
        original_unit: d.original_unit || '',
        amount_inr:
          d.amount_inr_exact ?? (d.amount_inr !== null && d.amount_inr !== undefined ? String(d.amount_inr) : ''),
        issue_date: d.issue_date || '',
        possible_dates: Array.isArray(d.possible_dates) ? d.possible_dates : [],
        date_is_ambiguous: Boolean(d.date_is_ambiguous),
        estimation_status: (d.estimation_status as EstimationStatus) || 'unknown',
        unit_conversion_note: d.unit_conversion_note || '',
        source_clause: d.source_clause || '',
        flags: Array.isArray(d.flags) ? d.flags : [],
        warnings: Array.isArray(d.warnings) ? d.warnings : [],
        ready_to_save: Boolean(d.ready_to_save),
      }))
      setDrafts(mapped)
    } catch (err) {
      setParseError(err instanceof ApiError ? err.message : t('errors.network'))
    } finally {
      setParsing(false)
    }
  }

  const updateDraft = (localId: string, patch: Partial<EditableVoiceDraft>) => {
    setDrafts((prev) => prev.map((row) => (row.localId === localId ? { ...row, ...patch } : row)))
  }

  const removeDraft = (localId: string) => {
    setDrafts((prev) => prev.filter((row) => row.localId !== localId))
  }

  const handleSaveSelected = async () => {
    if (!facility || !period) {
      setParseError(
        lang === 'hi'
          ? 'ड्राफ्ट सहेजने से पहले संयंत्र और रिपोर्टिंग अवधि चुनें।'
          : 'Select a facility and reporting period before saving drafts.'
      )
      return
    }
    const chosen = drafts.filter((d) => d.selected && d.activity_name.trim())
    if (chosen.length === 0) {
      setParseError(
        lang === 'hi'
          ? 'कृपया सहेजने के लिए कम से कम एक मान्य आइटम चुनें।'
          : 'Select at least one valid draft row with an activity name to save.'
      )
      return
    }

    setSaving(true)
    setParseError(null)
    let savedCount = 0
    try {
      for (const row of chosen) {
        const qtyVal = row.quantity.trim() === '' ? null : parseNumberIN(row.quantity)
        const amtVal = row.amount_inr.trim() === '' ? null : parseNumberIN(row.amount_inr)
        if (row.quantity.trim() !== '' && qtyVal === null) {
          throw new ApiError({
            status: 422,
            code: 'invalid_quantity',
            message: `Invalid quantity for "${row.activity_name}".`,
          })
        }
        if (row.amount_inr.trim() !== '' && amtVal === null) {
          throw new ApiError({
            status: 422,
            code: 'invalid_amount',
            message: `Invalid INR amount for "${row.activity_name}".`,
          })
        }

        await createLedgerRecord({
          facility_id: facility.id,
          period_id: period.id,
          record_kind: row.record_kind,
          activity_name: row.activity_name.trim(),
          fuel_type: row.fuel_or_material_type.trim() || null,
          quantity: qtyVal,
          unit: row.original_unit.trim() || null,
          amount_inr: amtVal,
          issue_date: row.issue_date.trim() || null,
          entry_method: 'voice_local',
          estimation_status: row.estimation_status || 'unknown',
          unit_conversion_note: row.unit_conversion_note.trim() || null,
          review_status: 'draft',
          notes: row.source_clause ? `Voice transcript clause: ${row.source_clause}` : null,
        })
        savedCount += 1
      }

      toast.success(t('voice.savedSummary', { count: savedCount }))
      setDrafts([])
      setTranscript('')
      setUnresolvedWarnings([])
      onSavedDrafts()
      onOpenChange(false)
    } catch (err) {
      if (savedCount > 0) {
        onSavedDrafts()
      }
      setParseError(err instanceof ApiError ? err.message : t('errors.network'))
    } finally {
      setSaving(false)
    }
  }

  const selectedCount = drafts.filter((d) => d.selected && d.activity_name.trim()).length

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="flex flex-wrap items-center gap-2 text-base">
            <Mic className="h-4 w-4 text-primary" aria-hidden="true" />
            <span>{t('voice.title')}</span>
            <Badge variant="outline" className="text-[11px] font-normal">
              {t('voice.localOnlyBadge')}
            </Badge>
          </DialogTitle>
          <DialogDescription className="text-xs leading-relaxed">
            {t('voice.subtitle')}
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          {/* Explicit Privacy Disclosure */}
          <div
            role="note"
            className="rounded-lg border border-primary/30 bg-accent/35 p-3 space-y-2.5 text-xs"
          >
            <div className="flex items-start gap-2 text-foreground leading-relaxed">
              <ShieldCheck className="h-4 w-4 text-primary shrink-0 mt-0.5" aria-hidden="true" />
              <span>{t('voice.privacyDisclosure')}</span>
            </div>
            <label className="flex items-start gap-2 cursor-pointer text-[11px] text-muted-foreground">
              <Checkbox
                checked={consentChecked}
                onCheckedChange={(v) => setConsentChecked(Boolean(v))}
                aria-label={t('voice.consentLabel')}
              />
              <span>{t('voice.consentLabel')}</span>
            </label>
          </div>

          {/* Language & Mic Controls */}
          <div className="flex flex-wrap items-end gap-2.5">
            <div className="space-y-1 min-w-[160px]">
              <Label htmlFor="voice-lang" className="text-xs">
                {t('voice.languageLabel')}
              </Label>
              <Select
                value={parseLang}
                onValueChange={(v) => setParseLang(v as VoiceParseLanguage)}
              >
                <SelectTrigger id="voice-lang" className="h-8 text-xs">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="hinglish">{t('voice.langHinglish')}</SelectItem>
                  <SelectItem value="hi">{t('voice.langHi')}</SelectItem>
                  <SelectItem value="en">{t('voice.langEn')}</SelectItem>
                </SelectContent>
              </Select>
            </div>

            {listening ? (
              <Button
                type="button"
                variant="destructive"
                size="sm"
                className="h-8 text-xs"
                onClick={stopMic}
              >
                <MicOff className="h-3.5 w-3.5" aria-hidden="true" />
                {t('voice.stopMic')}
              </Button>
            ) : (
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="h-8 text-xs"
                onClick={handleStartMic}
              >
                <Mic className="h-3.5 w-3.5" aria-hidden="true" />
                {t('voice.startMic')}
              </Button>
            )}

            {listening ? (
              <Badge variant="warning" className="text-[11px] animate-pulse">
                {t('voice.listening')}
              </Badge>
            ) : null}
          </div>

          {micError ? (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-md border border-warning/40 bg-warning-surface px-3 py-2 text-xs text-foreground"
            >
              <AlertTriangle className="h-4 w-4 text-warning shrink-0 mt-0.5" aria-hidden="true" />
              <span>{micError}</span>
            </div>
          ) : null}

          {/* Editable Transcript Box */}
          <div className="space-y-1.5">
            <Label htmlFor="voice-transcript" className="text-xs">
              {t('voice.transcriptLabel')}
            </Label>
            <Textarea
              id="voice-transcript"
              rows={3}
              value={transcript}
              onChange={(e) => setTranscript(e.target.value)}
              placeholder={t('voice.transcriptPlaceholder')}
              className="text-sm"
            />
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-[11px] text-muted-foreground">{t('voice.neverAutoApproved')}</p>
              <Button
                type="button"
                size="sm"
                className="h-8 text-xs"
                onClick={handleParse}
                disabled={parsing}
              >
                {parsing ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                ) : (
                  <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                )}
                {parsing ? t('voice.parsing') : t('voice.parseButton')}
              </Button>
            </div>
          </div>

          {parseError ? (
            <div
              role="alert"
              className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive"
            >
              {parseError}
            </div>
          ) : null}

          {unresolvedWarnings.length > 0 ? (
            <div className="rounded-md border border-warning/40 bg-warning-surface px-3 py-2 space-y-1 text-xs text-foreground">
              {unresolvedWarnings.map((w, i) => (
                <p key={i} className="flex items-start gap-1.5">
                  <AlertTriangle className="h-3.5 w-3.5 text-warning shrink-0 mt-0.5" aria-hidden="true" />
                  <span>{w}</span>
                </p>
              ))}
            </div>
          ) : null}

          {/* Editable Draft Cards */}
          <div className="space-y-2.5">
            <h3 className="text-xs font-semibold text-foreground">{t('voice.draftsTitle')}</h3>
            {drafts.length === 0 ? (
              <p className="text-xs text-muted-foreground rounded-md border border-dashed border-border p-4 text-center">
                {t('voice.noDrafts')}
              </p>
            ) : (
              <div className="space-y-3">
                {drafts.map((d, idx) => (
                  <div
                    key={d.localId}
                    role="group"
                    aria-labelledby={`voice-draft-${d.localId}`}
                    className="rounded-lg border border-border bg-card p-3.5 space-y-3 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <label className="inline-flex items-center gap-2 font-medium text-foreground cursor-pointer">
                        <Checkbox
                          checked={d.selected}
                          onCheckedChange={(v) => updateDraft(d.localId, { selected: Boolean(v) })}
                          aria-label={`${t('voice.selectToSave')} #${idx + 1}`}
                        />
                        <span id={`voice-draft-${d.localId}`}>
                          #{idx + 1} · {d.activity_name || t(RECORD_KIND_LABELS[d.record_kind])}
                        </span>
                      </label>
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge variant="outline" className="text-[10px]">
                          {t('status.draft')}
                        </Badge>
                        {d.flags.length > 0 ? (
                          <Badge variant="warning" className="text-[10px]">
                            {d.flags.length} {t('voice.needsReviewFlag')}
                          </Badge>
                        ) : (
                          <Badge variant="secondary" className="text-[10px]">
                            <CheckCircle2 className="h-3 w-3 mr-1" aria-hidden="true" />
                            OK
                          </Badge>
                        )}
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          className="h-7 w-7 text-destructive"
                          onClick={() => removeDraft(d.localId)}
                          aria-label={t('voice.removeRow')}
                        >
                          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                        </Button>
                      </div>
                    </div>

                    {d.warnings.length > 0 ? (
                      <ul className="space-y-1 text-[11px] text-warning-foreground bg-warning-surface border border-warning/30 rounded-md px-2.5 py-2">
                        {d.warnings.map((w, wi) => (
                          <li key={wi} className="flex items-start gap-1.5 text-foreground">
                            <AlertTriangle className="h-3 w-3 text-warning shrink-0 mt-0.5" aria-hidden="true" />
                            <span>{w}</span>
                          </li>
                        ))}
                      </ul>
                    ) : null}

                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                      <div className="space-y-1">
                        <Label htmlFor={`voice-kind-${d.localId}`} className="text-[11px]">
                          {t('ledger.recordKind')}
                        </Label>
                        <Select
                          value={d.record_kind}
                          onValueChange={(v) =>
                            updateDraft(d.localId, { record_kind: v as RecordKind })
                          }
                        >
                          <SelectTrigger id={`voice-kind-${d.localId}`} className="h-8 text-xs">
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent>
                            {Object.entries(RECORD_KIND_LABELS).map(([k, label]) => (
                              <SelectItem key={k} value={k}>
                                {t(label)}
                              </SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                      </div>
                      <div className="space-y-1 sm:col-span-2">
                        <Label htmlFor={`voice-activity-${d.localId}`} className="text-[11px]">
                          {t('ledger.activityName')}
                        </Label>
                        <Input
                          id={`voice-activity-${d.localId}`}
                          className="h-8 text-xs"
                          value={d.activity_name}
                          onChange={(e) => updateDraft(d.localId, { activity_name: e.target.value })}
                        />
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor={`voice-quantity-${d.localId}`} className="text-[11px]">
                          {t('common.quantity')}
                        </Label>
                        <Input
                          id={`voice-quantity-${d.localId}`}
                          className="h-8 text-xs tabular-nums"
                          inputMode="decimal"
                          value={d.quantity}
                          onChange={(e) => updateDraft(d.localId, { quantity: e.target.value })}
                          placeholder={lang === 'hi' ? 'खाली = अज्ञात' : 'Blank if missing'}
                        />
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor={`voice-unit-${d.localId}`} className="text-[11px]">
                          {t('common.unit')}
                        </Label>
                        <Input
                          id={`voice-unit-${d.localId}`}
                          className="h-8 text-xs"
                          value={d.original_unit}
                          onChange={(e) => updateDraft(d.localId, { original_unit: e.target.value })}
                          placeholder="kWh / L / kg / m3"
                        />
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor={`voice-amount-${d.localId}`} className="text-[11px]">
                          {t('ledger.amountInr')}
                        </Label>
                        <Input
                          id={`voice-amount-${d.localId}`}
                          className="h-8 text-xs tabular-nums"
                          inputMode="decimal"
                          value={d.amount_inr}
                          onChange={(e) => updateDraft(d.localId, { amount_inr: e.target.value })}
                        />
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor={`voice-date-${d.localId}`} className="text-[11px]">
                          {t('common.date')}
                        </Label>
                        <Input
                          id={`voice-date-${d.localId}`}
                          type="date"
                          className="h-8 text-xs tabular-nums"
                          value={d.issue_date}
                          onChange={(e) => updateDraft(d.localId, { issue_date: e.target.value })}
                        />
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor={`voice-estimation-${d.localId}`} className="text-[11px]">
                          {t('ledger.estimationStatus')}
                        </Label>
                        <Select
                          value={d.estimation_status}
                          onValueChange={(v) =>
                            updateDraft(d.localId, { estimation_status: v as EstimationStatus })
                          }
                        >
                          <SelectTrigger id={`voice-estimation-${d.localId}`} className="h-8 text-xs">
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent>
                            <SelectItem value="unknown">{t('ledger.estUnknown')}</SelectItem>
                            <SelectItem value="measured">{t('ledger.estMeasured')}</SelectItem>
                            <SelectItem value="estimated">{t('ledger.estEstimated')}</SelectItem>
                            <SelectItem value="supplier_reported">
                              {t('ledger.estSupplierReported')}
                            </SelectItem>
                          </SelectContent>
                        </Select>
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor={`voice-factor-type-${d.localId}`} className="text-[11px]">
                          {t('voice.fuelMaterialType')}
                        </Label>
                        <Input
                          id={`voice-factor-type-${d.localId}`}
                          className="h-8 text-xs"
                          value={d.fuel_or_material_type}
                          onChange={(e) =>
                            updateDraft(d.localId, { fuel_or_material_type: e.target.value })
                          }
                        />
                      </div>
                    </div>

                    {d.date_is_ambiguous && d.possible_dates.length > 0 ? (
                      <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                        <span className="text-muted-foreground">{t('voice.possibleDatesLabel')}:</span>
                        {d.possible_dates.map((dt) => (
                          <Button
                            key={dt}
                            type="button"
                            variant={d.issue_date === dt ? 'default' : 'outline'}
                            size="sm"
                            className="h-6 px-2 text-[11px] tabular-nums"
                            onClick={() => updateDraft(d.localId, { issue_date: dt })}
                          >
                            {dt}
                          </Button>
                        ))}
                      </div>
                    ) : null}

                    {d.unit_conversion_note ? (
                      <p className="text-[11px] text-muted-foreground">
                        {t('ledger.unitConversionNote')}: {d.unit_conversion_note}
                      </p>
                    ) : null}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        <DialogFooter className="gap-2">
          <Button type="button" variant="outline" size="sm" onClick={() => onOpenChange(false)}>
            {t('common.cancel')}
          </Button>
          <Button
            type="button"
            size="sm"
            onClick={handleSaveSelected}
            disabled={saving || selectedCount === 0}
          >
            {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" /> : null}
            {saving ? t('voice.savingDrafts') : `${t('voice.saveDrafts')} (${selectedCount})`}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
