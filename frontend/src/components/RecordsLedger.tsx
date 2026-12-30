import React, { useState, useEffect, useCallback, useRef, useMemo } from 'react'
import {
  AlertTriangle,
  Download,
  FileSpreadsheet,
  GitCompare,
  History,
  Link2,
  Loader2,
  Mic,
  Pencil,
  Plus,
  Search,
  Trash2,
  Upload,
} from 'lucide-react'
import { Card, CardContent } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { PageHeader } from '@/components/ui/page-header'
import { StatusBadge } from '@/components/ui/status-badge'
import { EmptyState } from '@/components/ui/empty-state'
import { ErrorState } from '@/components/ui/error-state'
import { toast } from '@/components/ui/sonner'
import { useI18n } from '@/lib/i18n'
import {
  formatDateIN,
  formatINR,
  formatNumberIN,
  formatTCO2e,
  parseNumberIN,
} from '@/lib/utils'
import { downloadCsvFile, downloadCsvText, getLedgerCsvTemplate } from '@/services/csvParser'
import {
  ApiError,
  commitCsvImport,
  createLedgerRecord,
  deleteLedgerRecord,
  getRecordDrilldown,
  listLedgerRecords,
  previewCsvImport,
  resolveLedgerRecord,
  updateLedgerRecord,
} from '@/services/api'
import type {
  ActivityRecord,
  CsvImportPreview,
  EstimationStatus,
  Facility,
  RecordKind,
  RecordLineage,
  ReportingPeriod,
  Role,
} from '@/types/platform'
import { VoiceEntryDialog } from '@/components/VoiceEntryDialog'

export interface RecordsLedgerProps {
  orgId: string
  facility: Facility | null
  period: ReportingPeriod | null
  role?: Role
  isDemo: boolean
  onDataChanged: () => void
  onNavigate?: (route: 'documents' | 'tally') => void
}

const RECORD_KINDS: RecordKind[] = [
  'electricity',
  'fuel_purchase',
  'fuel_consumption',
  'material_purchase',
  'process_stage',
  'waste',
]

const KANPUR_SAMPLE_HEADERS = [
  'record_kind',
  'activity_name',
  'fuel_or_material_type',
  'issuer',
  'document_type',
  'document_number',
  'line_number',
  'issue_date',
  'period',
  'quantity',
  'unit',
  'amount_inr',
  'notes',
]

const KANPUR_SAMPLE_ROWS: unknown[][] = [
  ['electricity', 'Electricity', 'electricity', 'Grid', 'utility_bill', 'E-11', 1, '2026-11-30', 'November 2026', 10000, 'kWh', 80000, 'Illustrative Demo v1 sample'],
  ['fuel_consumption', 'On-site Diesel', 'diesel', 'Depot', 'fuel_log', 'D-11', 1, '2026-11-28', 'November 2026', 500, 'L', '', 'Illustrative Demo v1 sample'],
  ['material_purchase', 'Purchased Steel', 'purchased_steel', 'Mill', 'purchase_invoice', 'S-17', 1, '2026-11-17', 'November 2026', 1000, 'kg', '', 'Illustrative Demo v1 sample'],
  ['material_purchase', 'Purchased Steel', 'purchased_steel', 'Mill', 'purchase_invoice', 'S-17', 1, '2026-11-17', 'November 2026', 1000, 'kg', '', 'Exact duplicate example'],
]

interface RecordFormState {
  record_kind: RecordKind
  activity_name: string
  issuer: string
  doc_number: string
  line_number: string
  quantity: string
  unit: string
  amount_inr: string
  fuel_type: string
  treatment_method: string
  estimation_status: EstimationStatus
  notes: string
  change_reason: string
}

const emptyForm = (): RecordFormState => ({
  record_kind: 'electricity',
  activity_name: '',
  issuer: '',
  doc_number: '',
  line_number: '1',
  quantity: '',
  unit: 'kWh',
  amount_inr: '',
  fuel_type: '',
  treatment_method: '',
  estimation_status: 'unknown',
  notes: '',
  change_reason: '',
})

export const RecordsLedger: React.FC<RecordsLedgerProps> = ({
  facility,
  period,
  role,
  isDemo,
  onDataChanged,
  onNavigate,
}) => {
  const { t, lang } = useI18n()
  const isOwner = role === 'owner'

  const [records, setRecords] = useState<ActivityRecord[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const abortRef = useRef<AbortController | null>(null)

  // Filters
  const [search, setSearch] = useState('')
  const [kindFilter, setKindFilter] = useState('all')
  const [reviewFilter, setReviewFilter] = useState('all')
  const [dupFilter, setDupFilter] = useState('all')

  // Create/Edit modal
  const [editorOpen, setEditorOpen] = useState(false)
  const [editingRecord, setEditingRecord] = useState<ActivityRecord | null>(null)
  const [form, setForm] = useState<RecordFormState>(emptyForm)
  const [saving, setSaving] = useState(false)
  const [editorError, setEditorError] = useState<string | null>(null)
  const [editorFieldErrors, setEditorFieldErrors] = useState<Record<string, string>>({})
  const [voiceOpen, setVoiceOpen] = useState(false)

  // Duplicate/conflict resolution modal
  const [resolveTarget, setResolveTarget] = useState<ActivityRecord | null>(null)
  const [resolutionAction, setResolutionAction] = useState<
    | 'exclude_duplicate'
    | 'keep_both'
    | 'resolve_conflict_keep_current'
    | 'resolve_conflict_keep_other'
    | 'resolve_conflict_with_quantity'
    | 'mark_unique'
    | 'link_consumption'
  >('exclude_duplicate')
  const [resolveQty, setResolveQty] = useState('')
  const [resolveUnit, setResolveUnit] = useState('')
  const [resolveReason, setResolveReason] = useState('')
  const [resolveError, setResolveError] = useState<string | null>(null)
  const [linkTargetId, setLinkTargetId] = useState('')
  const [resolving, setResolving] = useState(false)

  // Lineage Sheet
  const [sheetOpen, setSheetOpen] = useState(false)
  const [lineage, setLineage] = useState<RecordLineage | null>(null)
  const [lineageLoading, setLineageLoading] = useState(false)

  // Delete AlertDialog
  const [deleteTarget, setDeleteTarget] = useState<ActivityRecord | null>(null)

  // CSV Import Dialog
  const [csvOpen, setCsvOpen] = useState(false)
  const [csvMode, setCsvMode] = useState<'csv_ledger' | 'csv_stage'>('csv_ledger')
  const [csvFile, setCsvFile] = useState<File | null>(null)
  const [csvPreview, setCsvPreview] = useState<CsvImportPreview | null>(null)
  const [csvLoading, setCsvLoading] = useState(false)
  const [csvError, setCsvError] = useState<string | null>(null)

  const loadRecords = useCallback(async () => {
    if (!facility || !period) {
      setRecords([])
      return
    }
    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller
    setLoading(true)
    setError(null)
    try {
      const data = await listLedgerRecords(
        {
          facility_id: facility.id,
          period_id: period.id,
          record_kind: kindFilter !== 'all' ? kindFilter : undefined,
          review_status: reviewFilter !== 'all' ? reviewFilter : undefined,
          duplicate_status: dupFilter !== 'all' ? dupFilter : undefined,
          search: search.trim() || undefined,
        },
        { signal: controller.signal }
      )
      setRecords(data)
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') return
      setError(err instanceof ApiError ? err.message : t('errors.network'))
    } finally {
      if (!controller.signal.aborted) setLoading(false)
    }
  }, [facility, period, kindFilter, reviewFilter, dupFilter, search, t])

  useEffect(() => {
    const timer = setTimeout(() => {
      loadRecords()
    }, 150)
    return () => {
      clearTimeout(timer)
      abortRef.current?.abort()
    }
  }, [loadRecords])

  const fuelConsumptionCandidates = useMemo(
    () =>
      records.filter(
        (r) =>
          r.record_kind === 'fuel_consumption' &&
          r.duplicate_status !== 'excluded' &&
          r.id !== resolveTarget?.id
      ),
    [records, resolveTarget?.id]
  )

  const fuelPurchaseCandidates = useMemo(
    () =>
      records.filter(
        (r) =>
          r.record_kind === 'fuel_purchase' &&
          r.duplicate_status !== 'excluded' &&
          r.id !== resolveTarget?.id
      ),
    [records, resolveTarget?.id]
  )

  const clearEditorFieldError = (field: string) => {
    setEditorFieldErrors((prev) => {
      if (!(field in prev)) return prev
      const next = { ...prev }
      delete next[field]
      return next
    })
  }

  const openCreate = () => {
    setEditingRecord(null)
    setForm(emptyForm())
    setEditorError(null)
    setEditorFieldErrors({})
    setEditorOpen(true)
  }

  const openEdit = (rec: ActivityRecord) => {
    setEditingRecord(rec)
    setForm({
      record_kind: rec.record_kind,
      activity_name: rec.activity_name || '',
      issuer: rec.issuer || '',
      doc_number: rec.doc_number || '',
      line_number: rec.line_number !== null && rec.line_number !== undefined ? String(rec.line_number) : '1',
      quantity: rec.quantity !== null && rec.quantity !== undefined ? String(rec.quantity) : '',
      unit: rec.unit || '',
      amount_inr: rec.amount_inr !== null && rec.amount_inr !== undefined ? String(rec.amount_inr) : '',
      fuel_type: rec.fuel_type || '',
      treatment_method: rec.treatment_method || '',
      estimation_status: (rec.estimation_status as EstimationStatus) || 'unknown',
      notes: rec.notes || '',
      change_reason: '',
    })
    setEditorError(null)
    setEditorFieldErrors({})
    setEditorOpen(true)
  }

  const handleSaveRecord = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!facility || !period) return
    setEditorError(null)
    setEditorFieldErrors({})

    if (!form.activity_name.trim()) {
      setEditorFieldErrors({ activity_name: t('common.required') })
      setEditorError(t('errors.validation'))
      return
    }

    // Explicit 0 IS valid; blank stays null.
    const parsedQty = form.quantity.trim() === '' ? null : parseNumberIN(form.quantity)
    if (form.quantity.trim() !== '' && (parsedQty === null || parsedQty < 0)) {
      setEditorError(
        lang === 'hi'
          ? 'मात्रा शून्य या धनात्मक संख्या होनी चाहिए।'
          : 'Quantity must be zero or a positive number.'
      )
      return
    }

    const parsedAmt = form.amount_inr.trim() === '' ? null : parseNumberIN(form.amount_inr)
    if (form.amount_inr.trim() !== '' && parsedAmt === null) {
      setEditorError(lang === 'hi' ? 'अमान्य राशि।' : 'Invalid INR amount.')
      return
    }

    const parsedLine = form.line_number.trim() === '' ? null : Number(form.line_number)

    setSaving(true)
    try {
      const payload = {
        record_kind: form.record_kind,
        activity_name: form.activity_name.trim(),
        issuer: form.issuer.trim() || null,
        doc_number: form.doc_number.trim() || null,
        line_number: Number.isFinite(parsedLine) ? parsedLine : null,
        quantity: parsedQty,
        unit: form.unit.trim() || null,
        amount_inr: parsedAmt,
        fuel_type: form.fuel_type.trim() || null,
        treatment_method: form.treatment_method.trim() || null,
        estimation_status: form.estimation_status || 'unknown',
        notes: form.notes.trim() || null,
      }

      let savedRec: ActivityRecord
      if (editingRecord) {
        savedRec = await updateLedgerRecord(editingRecord.id, {
          ...payload,
          document_number: payload.doc_number,
          original_unit: payload.unit,
          fuel_or_material_type: payload.fuel_type,
          version: editingRecord.version,
          change_reason: form.change_reason.trim() || undefined,
        } as Record<string, unknown> as Parameters<typeof updateLedgerRecord>[1])
        if (editingRecord.review_status === 'approved' || (savedRec.invalidated_reports?.length ?? 0) > 0) {
          toast.warning(t('ledger.invalidatedReportsNotice'))
        } else {
          toast.success(lang === 'hi' ? 'रिकॉर्ड अपडेट किया गया।' : 'Record updated.')
        }
      } else {
        savedRec = await createLedgerRecord({
          ...payload,
          document_number: payload.doc_number,
          original_unit: payload.unit,
          fuel_or_material_type: payload.fuel_type,
          facility_id: facility.id,
          period_id: period.id,
        } as Record<string, unknown> as Parameters<typeof createLedgerRecord>[0])
        if ((savedRec.invalidated_reports?.length ?? 0) > 0) {
          toast.warning(t('ledger.invalidatedReportsNotice'))
        } else {
          toast.success(lang === 'hi' ? 'रिकॉर्ड जोड़ा गया।' : 'Record added.')
        }
      }
      setEditorOpen(false)
      await loadRecords()
      onDataChanged()
    } catch (err) {
      if (err instanceof ApiError && err.isConflict) {
        setEditorError(t('ledger.versionConflict'))
      } else if (err instanceof ApiError) {
        setEditorError(err.message)
        if (err.fieldErrors) setEditorFieldErrors(err.fieldErrors)
      } else {
        setEditorError(t('errors.network'))
      }
    } finally {
      setSaving(false)
    }
  }

  const handleOpenLineage = async (rec: ActivityRecord) => {
    setSheetOpen(true)
    setLineageLoading(true)
    setLineage(null)
    try {
      const data = await getRecordDrilldown(rec.id)
      setLineage(data)
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : t('errors.network'))
      setSheetOpen(false)
    } finally {
      setLineageLoading(false)
    }
  }

  const handleOpenResolve = (rec: ActivityRecord) => {
    setResolveTarget(rec)
    setResolveError(null)
    if (rec.duplicate_status === 'conflict') {
      setResolutionAction('resolve_conflict_with_quantity')
    } else if (rec.record_kind === 'fuel_purchase') {
      setResolutionAction('link_consumption')
      const cons = records.find(
        (r) => r.record_kind === 'fuel_consumption' && r.duplicate_status !== 'excluded' && r.id !== rec.id
      )
      setLinkTargetId(cons?.id || '')
    } else if (rec.record_kind === 'fuel_consumption' && rec.duplicate_status !== 'exact_duplicate' && rec.duplicate_status !== 'near_duplicate') {
      setResolutionAction('link_consumption')
      const purch = records.find(
        (r) => r.record_kind === 'fuel_purchase' && r.duplicate_status !== 'excluded' && r.id !== rec.id
      )
      setLinkTargetId(rec.linked_consumption_record_id || purch?.id || '')
    } else {
      setResolutionAction('exclude_duplicate')
      setLinkTargetId('')
    }
    setResolveQty(rec.quantity !== null && rec.quantity !== undefined ? String(rec.quantity) : '')
    setResolveUnit(rec.unit || '')
    setResolveReason('')
  }

  const handleConfirmResolve = async () => {
    if (!resolveTarget) return
    setResolveError(null)

    let preferredQty: number | null | undefined = undefined
    let preferredUnit: string | null | undefined = undefined
    if (resolutionAction === 'resolve_conflict_with_quantity') {
      if (resolveQty.trim() === '') {
        setResolveError(
          lang === 'hi'
            ? 'कृपया सही मात्रा दर्ज करें (0 मान्य है)।'
            : 'Enter a corrected quantity (0 is valid).'
        )
        return
      }
      const parsed = parseNumberIN(resolveQty)
      if (parsed === null || parsed < 0) {
        setResolveError(
          lang === 'hi'
            ? 'मात्रा शून्य या धनात्मक संख्या होनी चाहिए।'
            : 'Quantity must be zero or a positive number.'
        )
        return
      }
      preferredQty = parsed
      preferredUnit = resolveUnit.trim() || resolveTarget.unit || null
    }

    if (resolutionAction === 'link_consumption' && !linkTargetId) {
      setResolveError(
        resolveTarget.record_kind === 'fuel_purchase'
          ? t('ledger.selectConsumptionToLink')
          : t('ledger.selectPurchaseToLink')
      )
      return
    }

    setResolving(true)
    const targetId =
      resolutionAction === 'link_consumption'
        ? linkTargetId
        : resolutionAction === 'resolve_conflict_keep_current' ||
            resolutionAction === 'resolve_conflict_keep_other' ||
            resolutionAction === 'resolve_conflict_with_quantity'
          ? resolveTarget.duplicate_of_record_id || null
          : null

    try {
      const updated = await resolveLedgerRecord(resolveTarget.id, {
        resolution: resolutionAction,
        target_record_id: targetId,
        preferred_quantity: preferredQty,
        preferred_unit: preferredUnit,
        reason: resolveReason.trim() || 'manual_resolution',
        version: resolveTarget.version,
      })
      setResolveTarget(null)
      if (resolveTarget.review_status === 'approved' || (updated.invalidated_reports?.length ?? 0) > 0) {
        toast.warning(t('ledger.invalidatedReportsNotice'))
      } else {
        toast.success(lang === 'hi' ? 'स्थिति अपडेट की गई।' : 'Resolution applied.')
      }
      await loadRecords()
      onDataChanged()
    } catch (err) {
      if (err instanceof ApiError && err.isConflict) {
        setResolveError(t('ledger.versionConflict'))
      } else {
        setResolveError(err instanceof ApiError ? err.message : t('errors.network'))
      }
    } finally {
      setResolving(false)
    }
  }

  const handleDelete = async () => {
    if (!deleteTarget) return
    const wasApproved = deleteTarget.review_status === 'approved'
    try {
      await deleteLedgerRecord(deleteTarget.id)
      setDeleteTarget(null)
      if (wasApproved) {
        toast.warning(t('ledger.invalidatedReportsNotice'))
      } else {
        toast.success(lang === 'hi' ? 'रिकॉर्ड हटाया गया।' : 'Record removed.')
      }
      await loadRecords()
      onDataChanged()
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : t('errors.network'))
    }
  }

  const handleInlineVerify = async (rec: ActivityRecord) => {
    try {
      await updateLedgerRecord(rec.id, {
        review_status: 'approved',
        version: rec.version,
        change_reason: 'Inline approval from ledger',
      })
      toast.success(lang === 'hi' ? 'स्वीकृत।' : 'Marked approved.')
      await loadRecords()
      onDataChanged()
    } catch (err) {
      toast.error(
        err instanceof ApiError && err.isConflict
          ? t('ledger.versionConflict')
          : err instanceof ApiError
            ? err.message
            : t('errors.network')
      )
    }
  }

  const handlePreviewCsv = async () => {
    if (!csvFile || !facility || !period) return
    setCsvLoading(true)
    setCsvError(null)
    try {
      const preview = await previewCsvImport(csvFile, csvMode, facility.id, period.id)
      setCsvPreview(preview)
    } catch (err) {
      setCsvError(err instanceof ApiError ? err.message : t('errors.network'))
    } finally {
      setCsvLoading(false)
    }
  }

  const handleCommitCsv = async () => {
    if (!csvPreview || !facility || !period) return
    setCsvLoading(true)
    setCsvError(null)
    try {
      const committable = csvPreview.rows
        .filter((r) => r.status !== 'error')
        .map((r) => r.parsed ?? r.raw)
      const res = await commitCsvImport({
        mode: csvMode,
        facility_id: facility.id,
        period_id: period.id,
        filename: csvFile?.name,
        rows: committable,
      })
      toast.success(
        lang === 'hi'
          ? `${res.imported_count} पंक्तियाँ आयात की गईं।`
          : `Imported ${res.imported_count} row(s), ${res.duplicate_count} duplicate(s).`
      )
      setCsvOpen(false)
      setCsvPreview(null)
      setCsvFile(null)
      await loadRecords()
      onDataChanged()
    } catch (err) {
      setCsvError(err instanceof ApiError ? err.message : t('errors.network'))
    } finally {
      setCsvLoading(false)
    }
  }

  const handleExportFilteredCsv = () => {
    const header = [
      'record_kind',
      'activity_name',
      'fuel_or_material_type',
      'issuer',
      'document_type',
      'document_number',
      'line_number',
      'issue_date',
      'period',
      'quantity',
      'unit',
      'amount_inr',
      'treatment_method',
      'review_status',
      'duplicate_status',
      'factor_version_tag',
      'calculated_co2e_tonnes',
      'notes',
    ]
    const rows = records.map((r) => [
      r.record_kind,
      r.activity_name,
      r.fuel_type ?? r.material_code ?? '',
      r.issuer ?? '',
      r.doc_type ?? '',
      r.doc_number ?? '',
      r.line_number ?? '',
      '',
      period?.label ?? '',
      r.quantity ?? '',
      r.unit ?? '',
      r.amount_inr ?? '',
      r.treatment_method ?? '',
      r.review_status,
      r.duplicate_status,
      r.factor_version_tag ?? '',
      r.calculated_co2e_tonnes ?? '',
      r.notes ?? '',
    ])
    downloadCsvFile(`carbonkhata-ledger-${period?.label || 'export'}.csv`, header, rows)
  }

  const kindLabel = (kind: RecordKind) => {
    switch (kind) {
      case 'electricity':
        return t('ledger.kindElectricity')
      case 'fuel_purchase':
        return t('ledger.kindFuelPurchase')
      case 'fuel_consumption':
        return t('ledger.kindFuelConsumption')
      case 'material_purchase':
        return t('ledger.kindMaterialPurchase')
      case 'waste':
        return t('ledger.kindWaste')
      case 'process_stage':
        return t('ledger.kindProcessStage', undefined, 'Process stage')
      default:
        return kind
    }
  }

  const defaultUnitForKind = (kind: RecordKind): string => {
    if (kind === 'electricity') return 'kWh'
    if (kind === 'fuel_purchase' || kind === 'fuel_consumption') return 'L'
    return 'kg'
  }

  if (!facility || !period) {
    return (
      <div className="space-y-6">
        <PageHeader title={t('ledger.title')} description={t('ledger.subtitle')} />
        <EmptyState
          title={lang === 'hi' ? 'सुविधा और अवधि चुनें' : 'Select a facility and reporting period'}
          description={
            lang === 'hi'
              ? 'रिकॉर्ड जोड़ने या देखने के लिए ऊपर से सुविधा और रिपोर्टिंग अवधि चुनें।'
              : 'Choose a facility and reporting period to view or add ledger records.'
          }
        />
      </div>
    )
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title={t('ledger.title')}
        description={`${facility.name} · ${period.label} · ${t('ledger.subtitle')}`}
        actions={
          <>
            <Button
              variant="outline"
              size="sm"
              onClick={() => downloadCsvText('carbonkhata-ledger-template.csv', getLedgerCsvTemplate())}
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">{t('ledger.downloadTemplate')}</span>
            </Button>
            {isDemo ? (
              <Button
                variant="outline"
                size="sm"
                onClick={() =>
                  downloadCsvFile(
                    'kanpur-metal-works-sample.csv',
                    KANPUR_SAMPLE_HEADERS,
                    KANPUR_SAMPLE_ROWS
                  )
                }
              >
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                <span className="hidden md:inline">{t('ledger.downloadSample')}</span>
              </Button>
            ) : null}
            <Button
              variant="outline"
              size="sm"
              onClick={handleExportFilteredCsv}
              disabled={records.length === 0}
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              {t('ledger.exportCsv')}
            </Button>
            <Button
              variant="outline"
              size="sm"
              aria-label={t('ledger.voiceEntry')}
              onClick={() => setVoiceOpen(true)}
            >
              <Mic className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">{t('ledger.voiceEntry')}</span>
            </Button>
            <Button variant="outline" size="sm" onClick={() => setCsvOpen(true)}>
              <Upload className="h-3.5 w-3.5" aria-hidden="true" />
              {t('ledger.importCsv')}
            </Button>
            <Button size="sm" onClick={openCreate}>
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              {t('ledger.addRecord')}
            </Button>
          </>
        }
      />

      {/* Filter bar */}
      <Card>
        <CardContent className="p-3.5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <div className="relative lg:col-span-2">
            <Search
              className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground pointer-events-none"
              aria-hidden="true"
            />
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={t('ledger.searchPlaceholder')}
              className="pl-8 h-9 text-sm"
              aria-label={t('common.search')}
            />
          </div>

          <Select value={kindFilter} onValueChange={setKindFilter}>
            <SelectTrigger className="h-9 text-xs" aria-label={t('ledger.recordKind')}>
              <SelectValue placeholder={t('ledger.recordKind')} />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">{t('common.all')}: {t('ledger.recordKind')}</SelectItem>
              {RECORD_KINDS.map((k) => (
                <SelectItem key={k} value={k}>
                  {kindLabel(k)}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          <Select value={reviewFilter} onValueChange={setReviewFilter}>
            <SelectTrigger className="h-9 text-xs" aria-label={t('ledger.reviewStatus')}>
              <SelectValue placeholder={t('ledger.reviewStatus')} />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">{t('common.all')}: {t('ledger.reviewStatus')}</SelectItem>
              <SelectItem value="draft">{t('statuses.draft')}</SelectItem>
              <SelectItem value="needs_review">{t('statuses.needs_review')}</SelectItem>
              <SelectItem value="approved">{t('statuses.approved')}</SelectItem>
              <SelectItem value="conflict">{t('statuses.conflict')}</SelectItem>
              <SelectItem value="excluded">{t('statuses.excluded')}</SelectItem>
            </SelectContent>
          </Select>

          <Select value={dupFilter} onValueChange={setDupFilter}>
            <SelectTrigger className="h-9 text-xs" aria-label={t('ledger.duplicateStatus')}>
              <SelectValue placeholder={t('ledger.duplicateStatus')} />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">{t('common.all')}: {t('ledger.duplicateStatus')}</SelectItem>
              <SelectItem value="unique">{t('statuses.unique')}</SelectItem>
              <SelectItem value="exact_duplicate">{t('statuses.exact_duplicate')}</SelectItem>
              <SelectItem value="near_duplicate">{t('statuses.near_duplicate')}</SelectItem>
              <SelectItem value="conflict">{t('statuses.conflict')}</SelectItem>
              <SelectItem value="excluded">{t('statuses.excluded')}</SelectItem>
              <SelectItem value="linked_to_consumption">
                {t('ledger.linkFuelConsumption')}
              </SelectItem>
            </SelectContent>
          </Select>
        </CardContent>
      </Card>

      {error ? <ErrorState kind="unavailable" message={error} onRetry={loadRecords} /> : null}

      {loading ? (
        <div className="py-10 flex items-center justify-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
          {t('common.loadingSection')}
        </div>
      ) : records.length === 0 ? (
        <EmptyState
          icon={<FileSpreadsheet className="h-5 w-5" aria-hidden="true" />}
          title={t('overview.emptyTitle')}
          description={t('overview.emptyDescription')}
          actions={
            <>
              <Button size="sm" onClick={openCreate}>
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                {t('ledger.addRecord')}
              </Button>
              <Button variant="outline" size="sm" onClick={() => setCsvOpen(true)}>
                <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                {t('ledger.importCsv')}
              </Button>
              {onNavigate ? (
                <Button variant="outline" size="sm" onClick={() => onNavigate('documents')}>
                  {t('nav.documents')}
                </Button>
              ) : null}
            </>
          }
        />
      ) : (
        <Card className="overflow-hidden">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>{t('ledger.activityName')}</TableHead>
                <TableHead className="hidden md:table-cell">{t('ledger.recordKind')}</TableHead>
                <TableHead className="text-right">{t('common.quantity')}</TableHead>
                <TableHead className="hidden lg:table-cell text-right">{t('ledger.amountInr')}</TableHead>
                <TableHead className="hidden sm:table-cell text-right">tCO₂e</TableHead>
                <TableHead>{t('common.status')}</TableHead>
                <TableHead className="text-right">{t('common.actions')}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {records.map((rec) => {
                const isConflict = rec.duplicate_status === 'conflict'
                const isDup =
                  rec.duplicate_status === 'exact_duplicate' ||
                  rec.duplicate_status === 'near_duplicate'
                return (
                  <TableRow
                    key={rec.id}
                    className={isConflict ? 'bg-destructive/5' : undefined}
                  >
                    <TableCell>
                      <button
                        type="button"
                        onClick={() => handleOpenLineage(rec)}
                        className="text-left hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-sm"
                      >
                        <div className="font-medium text-foreground">{rec.activity_name}</div>
                        <div className="text-xs text-muted-foreground">
                          {rec.issuer ? `${rec.issuer} · ` : ''}
                          {rec.doc_number || t('common.optional')}
                          {rec.line_number ? ` #${rec.line_number}` : ''}
                          {rec.entry_method ? ` · ${rec.entry_method}` : ''}
                        </div>
                      </button>
                    </TableCell>
                    <TableCell className="hidden md:table-cell text-xs text-muted-foreground">
                      {kindLabel(rec.record_kind)}
                    </TableCell>
                    <TableCell className="text-right tabular-nums whitespace-nowrap">
                      {rec.quantity !== null && rec.quantity !== undefined ? (
                        <>
                          {formatNumberIN(rec.quantity, 2)}{' '}
                          <span className="text-xs text-muted-foreground">{rec.unit || ''}</span>
                        </>
                      ) : (
                        <span className="text-xs text-warning font-medium">
                          {t('statuses.needs_physical_quantity')}
                        </span>
                      )}
                    </TableCell>
                    <TableCell className="hidden lg:table-cell text-right tabular-nums text-xs text-muted-foreground">
                      {rec.amount_inr !== null && rec.amount_inr !== undefined
                        ? formatINR(rec.amount_inr)
                        : '—'}
                    </TableCell>
                    <TableCell className="hidden sm:table-cell text-right tabular-nums font-medium">
                      {rec.calculated_co2e_tonnes !== null &&
                      rec.calculated_co2e_tonnes !== undefined
                        ? formatNumberIN(rec.calculated_co2e_tonnes, 2)
                        : '—'}
                    </TableCell>
                    <TableCell>
                      <div className="flex flex-wrap items-center gap-1">
                        <StatusBadge status={rec.review_status} />
                        {rec.duplicate_status !== 'unique' &&
                        rec.duplicate_status !== rec.review_status ? (
                          <StatusBadge status={rec.duplicate_status} />
                        ) : null}
                      </div>
                    </TableCell>
                    <TableCell className="text-right">
                      <div className="inline-flex items-center justify-end gap-1">
                        {(isConflict || isDup || rec.record_kind === 'fuel_purchase' || rec.record_kind === 'fuel_consumption') ? (
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            className="h-7 px-2 text-[11px]"
                            onClick={() => handleOpenResolve(rec)}
                            title={
                              rec.record_kind === 'fuel_purchase'
                                ? t('ledger.linkFuelConsumption')
                                : rec.record_kind === 'fuel_consumption' && !isConflict && !isDup
                                  ? t('ledger.linkFuelPurchase')
                                  : t('ledger.resolveDuplicate')
                            }
                          >
                            {!isConflict && !isDup && (rec.record_kind === 'fuel_purchase' || rec.record_kind === 'fuel_consumption') ? (
                              <Link2 className="h-3.5 w-3.5" aria-hidden="true" />
                            ) : (
                              <GitCompare className="h-3.5 w-3.5" aria-hidden="true" />
                            )}
                          </Button>
                        ) : null}
                        {isOwner &&
                        rec.review_status !== 'approved' &&
                        rec.review_status !== 'excluded' &&
                        !isConflict ? (
                          <Button
                            type="button"
                            variant="ghost"
                            size="sm"
                            className="h-7 px-2 text-[11px]"
                            onClick={() => handleInlineVerify(rec)}
                          >
                            {t('ledger.approveAction')}
                          </Button>
                        ) : null}
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          className="h-7 w-7"
                          onClick={() => openEdit(rec)}
                          aria-label={t('common.edit')}
                        >
                          <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                        </Button>
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          className="h-7 w-7 text-destructive"
                          onClick={() => setDeleteTarget(rec)}
                          aria-label={t('common.delete')}
                        >
                          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                )
              })}
            </TableBody>
          </Table>
        </Card>
      )}

      {/* Manual Entry / Edit Dialog */}
      <Dialog open={editorOpen} onOpenChange={setEditorOpen}>
        <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>
              {editingRecord ? t('common.edit') : t('ledger.addRecord')}
            </DialogTitle>
            <DialogDescription>
              {editingRecord
                ? t('ledger.editRecordSubtitle')
                : t('ledger.addRecordSubtitle')}
            </DialogDescription>
          </DialogHeader>

          {editingRecord?.review_status === 'approved' ? (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-lg border border-warning/40 bg-warning-surface px-3 py-2.5 text-xs text-foreground"
            >
              <AlertTriangle className="h-4 w-4 text-warning shrink-0 mt-0.5" aria-hidden="true" />
              <span>{t('ledger.approvedEditWarning')}</span>
            </div>
          ) : null}

          {editorError ? <ErrorState kind="conflict" message={editorError} /> : null}

          <form onSubmit={handleSaveRecord} className="space-y-3.5">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <Label htmlFor="rec-kind">{t('ledger.recordKind')}</Label>
                <Select
                  value={form.record_kind}
                  onValueChange={(v) => {
                    const nextKind = v as RecordKind
                    setForm((prev) => ({
                      ...prev,
                      record_kind: nextKind,
                      unit: editingRecord ? prev.unit : defaultUnitForKind(nextKind),
                    }))
                  }}
                >
                  <SelectTrigger id="rec-kind">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {RECORD_KINDS.map((k) => (
                      <SelectItem key={k} value={k}>
                        {kindLabel(k)}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="rec-name">{t('ledger.activityName')}</Label>
                <Input
                  id="rec-name"
                  value={form.activity_name}
                  onChange={(e) => {
                    setForm((p) => ({ ...p, activity_name: e.target.value }))
                    clearEditorFieldError('activity_name')
                  }}
                  placeholder={lang === 'hi' ? 'जैसे ग्रिड बिजली' : 'e.g. Grid electricity'}
                  required
                />
                {editorFieldErrors.activity_name ? (
                  <p className="text-xs text-destructive">{editorFieldErrors.activity_name}</p>
                ) : null}
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="rec-issuer">
                  {t('ledger.issuer')} ({t('common.optional')})
                </Label>
                <Input
                  id="rec-issuer"
                  value={form.issuer}
                  onChange={(e) => setForm((p) => ({ ...p, issuer: e.target.value }))}
                />
              </div>
              <div className="grid grid-cols-3 gap-2">
                <div className="space-y-1.5 col-span-2">
                  <Label htmlFor="rec-doc">{t('ledger.docRef')}</Label>
                  <Input
                    id="rec-doc"
                    value={form.doc_number}
                    onChange={(e) => setForm((p) => ({ ...p, doc_number: e.target.value }))}
                  />
                  <p className="text-[11px] text-muted-foreground">{t('ledger.docRefOptional')}</p>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="rec-line">{t('ledger.lineNumber')}</Label>
                  <Input
                    id="rec-line"
                    type="number"
                    min={1}
                    className="tabular-nums"
                    value={form.line_number}
                    onChange={(e) => setForm((p) => ({ ...p, line_number: e.target.value }))}
                  />
                </div>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="rec-qty">{t('common.quantity')}</Label>
                <Input
                  id="rec-qty"
                  inputMode="decimal"
                  className="tabular-nums"
                  value={form.quantity}
                  onChange={(e) => {
                    setForm((p) => ({ ...p, quantity: e.target.value }))
                    clearEditorFieldError('quantity')
                  }}
                  placeholder="Blank stays unknown; 0 is valid"
                />
                {editorFieldErrors.quantity ? (
                  <p className="text-xs text-destructive">{editorFieldErrors.quantity}</p>
                ) : null}
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="rec-unit">{t('common.unit')}</Label>
                <Input
                  id="rec-unit"
                  value={form.unit}
                  onChange={(e) => setForm((p) => ({ ...p, unit: e.target.value }))}
                  placeholder="kWh / L / kg / m3"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="rec-amt">
                  {t('ledger.amountInr')} ({t('common.optional')})
                </Label>
                <Input
                  id="rec-amt"
                  inputMode="decimal"
                  className="tabular-nums"
                  value={form.amount_inr}
                  onChange={(e) => setForm((p) => ({ ...p, amount_inr: e.target.value }))}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="rec-fuel">
                  {lang === 'hi' ? 'ईंधन / सामग्री प्रकार' : 'Fuel or material type'} ({t('common.optional')})
                </Label>
                <Input
                  id="rec-fuel"
                  value={form.fuel_type}
                  onChange={(e) => setForm((p) => ({ ...p, fuel_type: e.target.value }))}
                  placeholder="diesel / coal / purchased_steel"
                />
              </div>
              <div className="space-y-1.5 sm:col-span-2">
                <Label htmlFor="rec-treatment">
                  {t('ledger.treatmentMethod')} ({t('common.optional')})
                </Label>
                <Input
                  id="rec-treatment"
                  value={form.treatment_method}
                  onChange={(e) => setForm((p) => ({ ...p, treatment_method: e.target.value }))}
                  placeholder="recycled_offsite / landfill / discharged"
                />
              </div>
              <div className="space-y-1.5 sm:col-span-2">
                <Label htmlFor="rec-est">{t('ledger.estimationStatus')}</Label>
                <Select
                  value={form.estimation_status}
                  onValueChange={(v) =>
                    setForm((p) => ({ ...p, estimation_status: v as EstimationStatus }))
                  }
                >
                  <SelectTrigger id="rec-est">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="unknown">{t('ledger.estUnknown')}</SelectItem>
                    <SelectItem value="measured">{t('ledger.estMeasured')}</SelectItem>
                    <SelectItem value="estimated">{t('ledger.estEstimated')}</SelectItem>
                    <SelectItem value="supplier_reported">{t('ledger.estSupplierReported')}</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="rec-notes">{t('common.notes')}</Label>
              <Textarea
                id="rec-notes"
                value={form.notes}
                onChange={(e) => setForm((p) => ({ ...p, notes: e.target.value }))}
                className="min-h-[64px]"
              />
            </div>
            {editingRecord ? (
              <div className="space-y-1.5">
                <Label htmlFor="rec-reason">
                  {lang === 'hi' ? 'संशोधन कारण' : 'Correction reason'}
                </Label>
                <Input
                  id="rec-reason"
                  value={form.change_reason}
                  onChange={(e) => setForm((p) => ({ ...p, change_reason: e.target.value }))}
                />
              </div>
            ) : null}
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setEditorOpen(false)}>
                {t('common.cancel')}
              </Button>
              <Button type="submit" disabled={saving}>
                {saving ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
                {t('common.save')}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Duplicate / Conflict Resolution Dialog */}
      <Dialog open={Boolean(resolveTarget)} onOpenChange={(o) => !o && setResolveTarget(null)}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>
              {resolveTarget?.record_kind === 'fuel_purchase' && resolveTarget.duplicate_status !== 'conflict'
                ? t('ledger.linkFuelConsumption')
                : resolveTarget?.record_kind === 'fuel_consumption' && resolveTarget.duplicate_status !== 'conflict'
                  ? t('ledger.linkFuelPurchase')
                  : t('ledger.resolveDuplicate')}
            </DialogTitle>
            <DialogDescription>
              {resolveTarget?.activity_name} · {resolveTarget?.doc_number || '—'}
              {resolveTarget?.quantity !== null && resolveTarget?.quantity !== undefined
                ? ` (${formatNumberIN(resolveTarget.quantity, 2)} ${resolveTarget.unit || ''})`
                : ''}
            </DialogDescription>
          </DialogHeader>
          {resolveError ? <ErrorState kind="conflict" message={resolveError} /> : null}
          <div className="space-y-3">
            <div className="space-y-1.5">
              <Label htmlFor="res-action">{t('common.actions')}</Label>
              <Select
                value={resolutionAction}
                onValueChange={(v) => {
                  setResolveError(null)
                  setResolutionAction(v as typeof resolutionAction)
                }}
              >
                <SelectTrigger id="res-action">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="exclude_duplicate">
                    {lang === 'hi' ? 'दोहराव बाहर रखें (साक्ष्य सुरक्षित)' : 'Exclude duplicate (keep evidence)'}
                  </SelectItem>
                  <SelectItem value="resolve_conflict_keep_current">
                    {t('ledger.keepCurrent')}
                  </SelectItem>
                  <SelectItem value="resolve_conflict_keep_other">
                    {t('ledger.keepOther')}
                  </SelectItem>
                  <SelectItem value="resolve_conflict_with_quantity">
                    {t('ledger.applyCorrectedQty')}
                  </SelectItem>
                  <SelectItem value="keep_both">
                    {lang === 'hi' ? 'दोनों रिकॉर्ड रखें (अलग डिलीवरी)' : 'Keep both (distinct transaction)'}
                  </SelectItem>
                  <SelectItem value="mark_unique">
                    {lang === 'hi' ? 'अद्वितीय चिह्नित करें' : 'Mark unique'}
                  </SelectItem>
                  {(resolveTarget?.record_kind === 'fuel_purchase' ||
                    resolveTarget?.record_kind === 'fuel_consumption') ? (
                    <SelectItem value="link_consumption">
                      {resolveTarget.record_kind === 'fuel_purchase'
                        ? t('ledger.linkFuelConsumption')
                        : t('ledger.linkFuelPurchase')}
                    </SelectItem>
                  ) : null}
                </SelectContent>
              </Select>
            </div>

            {resolutionAction === 'resolve_conflict_with_quantity' ? (
              <div className="grid grid-cols-3 gap-2">
                <div className="space-y-1.5 col-span-2">
                  <Label htmlFor="res-qty">{t('common.quantity')}</Label>
                  <Input
                    id="res-qty"
                    inputMode="decimal"
                    className="tabular-nums"
                    value={resolveQty}
                    onChange={(e) => setResolveQty(e.target.value)}
                    placeholder="0 is valid"
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="res-unit">{t('common.unit')}</Label>
                  <Input
                    id="res-unit"
                    value={resolveUnit}
                    onChange={(e) => setResolveUnit(e.target.value)}
                    placeholder="kg / L / kWh"
                  />
                </div>
              </div>
            ) : null}

            {resolutionAction === 'link_consumption' ? (
              <div className="space-y-1.5">
                <Label htmlFor="res-link">
                  {resolveTarget?.record_kind === 'fuel_purchase'
                    ? t('ledger.selectConsumptionToLink')
                    : t('ledger.selectPurchaseToLink')}
                </Label>
                <p className="text-[11px] text-muted-foreground leading-snug">
                  {t('ledger.fuelLinkDirectionHint')}
                </p>
                <Select value={linkTargetId} onValueChange={setLinkTargetId}>
                  <SelectTrigger id="res-link">
                    <SelectValue
                      placeholder={
                        resolveTarget?.record_kind === 'fuel_purchase'
                          ? t('ledger.kindFuelConsumption')
                          : t('ledger.kindFuelPurchase')
                      }
                    />
                  </SelectTrigger>
                  <SelectContent>
                    {(resolveTarget?.record_kind === 'fuel_purchase'
                      ? fuelConsumptionCandidates
                      : fuelPurchaseCandidates
                    ).map((c) => (
                      <SelectItem key={c.id} value={c.id}>
                        {c.activity_name} · {c.doc_number || c.id.slice(0, 6)} ({c.quantity ?? '—'} {c.unit || ''})
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            ) : null}

            <div className="space-y-1.5">
              <Label htmlFor="res-reason">{t('common.notes')}</Label>
              <Textarea
                id="res-reason"
                value={resolveReason}
                onChange={(e) => setResolveReason(e.target.value)}
                placeholder={lang === 'hi' ? 'निर्णय का कारण दर्ज करें…' : 'Document the review rationale…'}
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setResolveTarget(null)}>
              {t('common.cancel')}
            </Button>
            <Button onClick={handleConfirmResolve} disabled={resolving}>
              {resolving ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
              {t('common.confirm')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Bulk CSV Import Dialog */}
      <Dialog
        open={csvOpen}
        onOpenChange={(o) => {
          setCsvOpen(o)
          if (!o) {
            setCsvPreview(null)
            setCsvError(null)
          }
        }}
      >
        <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>{t('ledger.importCsv')}</DialogTitle>
            <DialogDescription>{t('ledger.previewBeforeCommit')}</DialogDescription>
          </DialogHeader>

          {csvError ? <ErrorState message={csvError} /> : null}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 items-end">
            <div className="space-y-1.5">
              <Label htmlFor="csv-mode">{lang === 'hi' ? 'CSV प्रकार' : 'CSV format'}</Label>
              <Select value={csvMode} onValueChange={(v) => setCsvMode(v as typeof csvMode)}>
                <SelectTrigger id="csv-mode">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="csv_ledger">{t('ledger.csvModeLedger')}</SelectItem>
                  <SelectItem value="csv_stage">{t('ledger.csvModeStage')}</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="csv-file">CSV file</Label>
              <Input
                id="csv-file"
                type="file"
                accept=".csv,text/csv"
                onChange={(e) => {
                  setCsvFile(e.target.files?.[0] || null)
                  setCsvPreview(null)
                }}
              />
            </div>
          </div>

          <div className="flex items-center gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={handlePreviewCsv}
              disabled={!csvFile || csvLoading}
            >
              {csvLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" /> : null}
              {t('common.preview')}
            </Button>
          </div>

          {csvPreview ? (
            <div className="space-y-3">
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-xs tabular-nums">
                <div className="rounded-md border border-border p-2">
                  <span className="text-muted-foreground block">Ready</span>
                  <span className="font-semibold text-foreground">{csvPreview.ready_count}</span>
                </div>
                <div className="rounded-md border border-border p-2">
                  <span className="text-muted-foreground block">Duplicates</span>
                  <span className="font-semibold text-warning">{csvPreview.duplicate_count}</span>
                </div>
                <div className="rounded-md border border-border p-2">
                  <span className="text-muted-foreground block">Conflicts</span>
                  <span className="font-semibold text-destructive">{csvPreview.conflict_count}</span>
                </div>
                <div className="rounded-md border border-border p-2">
                  <span className="text-muted-foreground block">{t('tally.needsPhysicalQty')}</span>
                  <span className="font-semibold text-warning">{csvPreview.missing_quantity_count ?? 0}</span>
                </div>
                <div className="rounded-md border border-border p-2">
                  <span className="text-muted-foreground block">Errors</span>
                  <span className="font-semibold text-destructive">{csvPreview.error_count}</span>
                </div>
              </div>

              <div className="max-h-64 overflow-y-auto border border-border rounded-lg">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>#</TableHead>
                      <TableHead>{t('common.status')}</TableHead>
                      <TableHead>{t('ledger.activityName')}</TableHead>
                      <TableHead>Preserved fields / Notes</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {csvPreview.rows.map((r) => {
                      const stageBits: string[] = []
                      if (csvPreview.mode === 'csv_stage') {
                        if (r.raw.electricity_kwh) stageBits.push(`Elec: ${r.raw.electricity_kwh} kWh`)
                        if (r.raw.fuel_consumption_amount) {
                          stageBits.push(`Fuel: ${r.raw.fuel_type || ''} ${r.raw.fuel_consumption_amount} ${r.raw.fuel_unit || ''}`.trim())
                        }
                        if (r.raw.raw_materials) stageBits.push(`Materials: ${r.raw.raw_materials}`)
                        else if (r.raw.material_name || r.raw.material_amount_kg) {
                          stageBits.push(`Material: ${r.raw.material_name || ''} ${r.raw.material_amount_kg || ''} kg`.trim())
                        }
                        if (r.raw.waste_streams) stageBits.push(`Waste: ${r.raw.waste_streams}`)
                        else if (r.raw.waste_name || r.raw.waste_amount_kg) {
                          stageBits.push(`Waste: ${r.raw.waste_name || ''} ${r.raw.waste_amount_kg || ''} kg (${r.raw.treatment_method || ''})`.trim())
                        }
                      }
                      const detail = [...stageBits, ...r.errors, ...r.warnings].join('; ')
                      return (
                        <TableRow key={`${r.row_number}-${r.status}`}>
                          <TableCell className="tabular-nums text-xs">{r.row_number}</TableCell>
                          <TableCell>
                            <StatusBadge status={r.status} />
                          </TableCell>
                          <TableCell className="text-xs">
                            {r.raw.activity_name || r.raw.stage_name || Object.values(r.raw)[0] || '—'}
                          </TableCell>
                          <TableCell className="text-xs text-muted-foreground">
                            {detail || '—'}
                          </TableCell>
                        </TableRow>
                      )
                    })}
                  </TableBody>
                </Table>
              </div>
            </div>
          ) : null}

          <DialogFooter>
            <Button variant="outline" onClick={() => setCsvOpen(false)}>
              {t('common.cancel')}
            </Button>
            {csvPreview ? (
              <Button
                onClick={handleCommitCsv}
                disabled={csvLoading || csvPreview.rows.filter((r) => r.status !== 'error').length === 0}
              >
                {csvLoading ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
                {t('ledger.commitImport')}
              </Button>
            ) : null}
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Detail & Correction History Sheet */}
      <Sheet open={sheetOpen} onOpenChange={setSheetOpen}>
        <SheetContent side="right" className="sm:max-w-lg">
          <SheetHeader>
            <SheetTitle className="flex items-center gap-2">
              <History className="h-4 w-4" aria-hidden="true" />
              {t('ledger.lineageTitle')}
            </SheetTitle>
            <SheetDescription>{lineage?.record.activity_name}</SheetDescription>
          </SheetHeader>

          {lineageLoading ? (
            <div className="py-10 flex items-center justify-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              {t('common.loadingSection')}
            </div>
          ) : lineage ? (
            <div className="space-y-4 text-sm">
              <div className="rounded-lg border border-border bg-muted/40 p-3 space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-foreground">{lineage.record.activity_name}</span>
                  <span className="text-muted-foreground">v{lineage.record.version}</span>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  <StatusBadge status={lineage.record.review_status} />
                  <StatusBadge status={lineage.record.duplicate_status} />
                </div>
                <p className="font-mono text-xs text-foreground">
                  {lineage.formula || t('app.notCalculated')}
                </p>
                <p className="text-sm font-semibold text-foreground tabular-nums">
                  {formatTCO2e(lineage.co2e_tonnes, 4)}
                </p>
              </div>

              {lineage.record.source_excerpt ? (
                <div className="space-y-1">
                  <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                    {t('common.source')}
                  </h4>
                  <blockquote className="rounded-md border border-border bg-card p-3 text-xs italic text-muted-foreground">
                    {lineage.record.source_excerpt}
                  </blockquote>
                </div>
              ) : null}

              <div className="space-y-2">
                <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                  {t('ledger.revisionHistory')}
                </h4>
                {lineage.revisions.length === 0 ? (
                  <p className="text-xs text-muted-foreground">{t('common.noData')}</p>
                ) : (
                  <ul className="space-y-2 text-xs">
                    {lineage.revisions.map((rev) => (
                      <li key={rev.id} className="rounded-md border border-border p-2.5 space-y-1">
                        <div className="flex justify-between text-muted-foreground">
                          <span className="font-medium text-foreground">
                            Rev {rev.revision_number}
                          </span>
                          <span>{formatDateIN(rev.created_at, lang, true)}</span>
                        </div>
                        {rev.change_reason ? <p>{rev.change_reason}</p> : null}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          ) : null}
        </SheetContent>
      </Sheet>

      {/* Voice-Assisted Entry Dialog */}
      <VoiceEntryDialog
        open={voiceOpen}
        onOpenChange={setVoiceOpen}
        facility={facility}
        period={period}
        onSavedDrafts={() => {
          loadRecords()
          onDataChanged()
        }}
      />

      {/* Delete confirmation */}
      <AlertDialog open={Boolean(deleteTarget)} onOpenChange={(o) => !o && setDeleteTarget(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              {lang === 'hi' ? 'रिकॉर्ड हटाएं?' : 'Delete or exclude record?'}
            </AlertDialogTitle>
            <AlertDialogDescription>
              {deleteTarget?.activity_name} —{' '}
              {lang === 'hi'
                ? 'यह रिकॉर्ड गणना से हटा दिया जाएगा।'
                : 'This record will be removed from active calculations.'}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>{t('common.cancel')}</AlertDialogCancel>
            <AlertDialogAction onClick={handleDelete}>{t('common.delete')}</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}
