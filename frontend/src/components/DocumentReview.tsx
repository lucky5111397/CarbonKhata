import React, { useState, useEffect, useCallback, useRef } from 'react'
import {
  CheckCircle2,
  FileText,
  FileUp,
  Loader2,
  ShieldAlert,
  Trash2,
  Wand2,
} from 'lucide-react'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Badge } from '@/components/ui/badge'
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
import { formatDateIN, parseNumberIN } from '@/lib/utils'
import {
  ApiError,
  confirmDocument,
  deleteDocument,
  extractDocument,
  fetchDocumentFile,
  listDocuments,
  uploadDocument,
} from '@/services/api'
import type {
  ConsentMode,
  DocumentItem,
  Facility,
  RecordKind,
  ReportingPeriod,
} from '@/types/platform'

export interface DocumentReviewProps {
  facility: Facility | null
  period: ReportingPeriod | null
  onConfirmedToLedger: () => void
}

interface EditableRow {
  key: string
  record_kind: RecordKind
  activity_name: string
  issuer: string
  invoice_number: string
  account_number: string
  billing_period: string
  consumed_kwh: string
  meter_reading_kwh: string
  contract_demand_kva: string
  bill_amount_inr: string
  fuel_type: string
  fuel_quantity: string
  fuel_unit: string
  material_name: string
  material_quantity: string
  material_unit: string
  estimation_status: 'measured' | 'supplier_reported' | 'estimated' | 'unknown'
  source_page: number | null
  source_excerpt: string
  review_status: string
}

function suggestionsToRows(doc: DocumentItem): EditableRow[] {
  const list = doc.extracted_suggestions || []
  if (list.length === 0) return []
  return list.map((s, idx) => {
    const hasQty =
      (s.consumed_kwh?.value !== null && s.consumed_kwh?.value !== undefined) ||
      (s.fuel_quantity?.value !== null && s.fuel_quantity?.value !== undefined) ||
      (s.material_quantity?.value !== null && s.material_quantity?.value !== undefined)
    return {
      key: `${doc.id}-${idx}`,
      record_kind:
        s.record_kind ||
        (s.consumed_kwh?.value !== null && s.consumed_kwh?.value !== undefined
          ? 'electricity'
          : s.fuel_quantity?.value !== null && s.fuel_quantity?.value !== undefined
            ? 'fuel_purchase'
            : 'material_purchase'),
      activity_name: s.activity_name?.value || s.material_name?.value || s.fuel_type?.value || '',
      issuer: s.issuer?.value || '',
      // Keep bill/invoice number and account/consumer number strictly separate!
      invoice_number: s.invoice_number?.value || '',
      account_number: s.account_number?.value || '',
      billing_period: s.billing_period?.value || '',
      consumed_kwh:
        s.consumed_kwh?.value !== null && s.consumed_kwh?.value !== undefined
          ? String(s.consumed_kwh.value)
          : '',
      meter_reading_kwh:
        s.meter_reading_kwh?.value !== null && s.meter_reading_kwh?.value !== undefined
          ? String(s.meter_reading_kwh.value)
          : '',
      contract_demand_kva:
        s.contract_demand_kva?.value !== null && s.contract_demand_kva?.value !== undefined
          ? String(s.contract_demand_kva.value)
          : '',
      bill_amount_inr:
        s.bill_amount_inr?.value !== null && s.bill_amount_inr?.value !== undefined
          ? String(s.bill_amount_inr.value)
          : '',
      fuel_type: s.fuel_type?.value || '',
      fuel_quantity:
        s.fuel_quantity?.value !== null && s.fuel_quantity?.value !== undefined
          ? String(s.fuel_quantity.value)
          : '',
      fuel_unit: s.fuel_unit?.value || 'L',
      material_name: s.material_name?.value || '',
      material_quantity:
        s.material_quantity?.value !== null && s.material_quantity?.value !== undefined
          ? String(s.material_quantity.value)
          : '',
      material_unit: s.material_unit?.value || 'kg',
      estimation_status: hasQty ? 'supplier_reported' : 'unknown',
      source_page:
        s.consumed_kwh?.source_page ??
        s.fuel_quantity?.source_page ??
        s.material_quantity?.source_page ??
        null,
      source_excerpt:
        s.consumed_kwh?.source_excerpt ||
        s.fuel_quantity?.source_excerpt ||
        s.material_quantity?.source_excerpt ||
        '',
      review_status: s.consumed_kwh?.review_status || 'needs_review',
    }
  })
}

export const DocumentReview: React.FC<DocumentReviewProps> = ({
  facility,
  period,
  onConfirmedToLedger,
}) => {
  const { t, lang } = useI18n()

  const [documents, setDocuments] = useState<DocumentItem[]>([])
  const [selectedDocId, setSelectedDocId] = useState<string | null>(null)
  const [loadingList, setLoadingList] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [extracting, setExtracting] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [consentMode, setConsentMode] = useState<ConsentMode>('local_only')
  const [rows, setRows] = useState<EditableRow[]>([])
  const [previewUrl, setPreviewUrl] = useState<string | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<DocumentItem | null>(null)

  // Request-token & AbortController guards to ignore stale extraction/preview responses!
  const extractAbortRef = useRef<AbortController | null>(null)
  const extractSeqRef = useRef(0)
  const previewAbortRef = useRef<AbortController | null>(null)
  const previewUrlRef = useRef<string | null>(null)
  // Preserve manual edits (including blank clears "" -> null) across re-renders/reloads!
  const draftEditsByDocRef = useRef<Map<string, EditableRow[]>>(new Map())

  const selectedDoc = documents.find((d) => d.id === selectedDocId) ?? null

  const revokePreview = useCallback(() => {
    if (previewUrlRef.current) {
      URL.revokeObjectURL(previewUrlRef.current)
      previewUrlRef.current = null
    }
    setPreviewUrl(null)
  }, [])

  const loadDocuments = useCallback(async () => {
    if (!facility) {
      setDocuments([])
      return
    }
    setLoadingList(true)
    setError(null)
    try {
      const list = await listDocuments({
        facility_id: facility.id,
        period_id: period?.id,
      })
      setDocuments(list)
      setSelectedDocId((prev) =>
        prev && list.some((d) => d.id === prev) ? prev : list[0]?.id ?? null
      )
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.network'))
    } finally {
      setLoadingList(false)
    }
  }, [facility, period?.id, t])

  useEffect(() => {
    loadDocuments()
  }, [loadDocuments])

  // Sync editable fields & authorised source preview when switching documents.
  useEffect(() => {
    // Cancel any in-flight extraction from previous document
    extractAbortRef.current?.abort()
    extractSeqRef.current += 1
    setExtracting(false)

    previewAbortRef.current?.abort()
    revokePreview()

    if (!selectedDoc) {
      setRows([])
      return
    }

    const savedEdits = draftEditsByDocRef.current.get(selectedDoc.id)
    setRows(savedEdits ? savedEdits : suggestionsToRows(selectedDoc))
    if (selectedDoc.storage_status !== 'stored') return

    const controller = new AbortController()
    previewAbortRef.current = controller
    fetchDocumentFile(selectedDoc.id, { signal: controller.signal })
      .then((blob) => {
        if (controller.signal.aborted) return
        if (
          selectedDoc.mime_type.startsWith('image/') ||
          selectedDoc.mime_type === 'application/pdf'
        ) {
          const url = URL.createObjectURL(blob)
          previewUrlRef.current = url
          setPreviewUrl(url)
        }
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        // Preview failure does not block text/excerpt review.
      })

    return () => {
      controller.abort()
      revokePreview()
    }
  }, [selectedDocId, selectedDoc?.id, selectedDoc?.storage_status, selectedDoc?.mime_type, revokePreview])

  useEffect(() => {
    return () => {
      extractAbortRef.current?.abort()
      previewAbortRef.current?.abort()
      revokePreview()
    }
  }, [revokePreview])

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file || !facility) return
    setUploading(true)
    setError(null)
    try {
      const created = await uploadDocument(file, {
        facility_id: facility.id,
        period_id: period?.id,
      })
      setDocuments((prev) => [created, ...prev])
      setSelectedDocId(created.id)
      toast.success(lang === 'hi' ? 'दस्तावेज़ निजी स्टोरेज में अपलोड।' : 'Document uploaded privately.')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.network'))
    } finally {
      setUploading(false)
    }
  }

  const handleExtract = async () => {
    if (!selectedDoc) return
    extractAbortRef.current?.abort()
    const controller = new AbortController()
    extractAbortRef.current = controller
    const reqToken = ++extractSeqRef.current
    const targetId = selectedDoc.id

    setExtracting(true)
    setError(null)
    try {
      const updated = await extractDocument(
        targetId,
        { consent_mode: consentMode, language: lang },
        { signal: controller.signal }
      )
      // Ignore stale response if user switched documents!
      if (reqToken !== extractSeqRef.current || controller.signal.aborted) return
      setDocuments((prev) => prev.map((d) => (d.id === updated.id ? updated : d)))
      const freshRows = suggestionsToRows(updated)
      draftEditsByDocRef.current.delete(updated.id)
      setRows(freshRows)
      toast.success(
        updated.extraction_source
          ? t(`extractionSources.${updated.extraction_source}`, undefined, updated.extraction_source)
          : t('common.confirm')
      )
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') return
      if (reqToken !== extractSeqRef.current) return
      setError(err instanceof ApiError ? err.message : t('errors.network'))
    } finally {
      if (reqToken === extractSeqRef.current) {
        setExtracting(false)
      }
    }
  }

  const updateRow = (idx: number, patch: Partial<EditableRow>) => {
    setRows((prev) => {
      const next = prev.map((r, i) => (i === idx ? { ...r, ...patch } : r))
      if (selectedDocId) {
        draftEditsByDocRef.current.set(selectedDocId, next)
      }
      return next
    })
  }

  const handleConfirm = async () => {
    if (!selectedDoc || !facility || !period) return
    if (rows.length === 0) return
    setConfirming(true)
    setError(null)
    try {
      const records = rows.map((r, idx) => {
        const consumedVal = r.consumed_kwh.trim() === '' ? null : parseNumberIN(r.consumed_kwh)
        const fuelVal = r.fuel_quantity.trim() === '' ? null : parseNumberIN(r.fuel_quantity)
        const matVal = r.material_quantity.trim() === '' ? null : parseNumberIN(r.material_quantity)
        const amountVal = r.bill_amount_inr.trim() === '' ? null : parseNumberIN(r.bill_amount_inr)

        const isElec = r.record_kind === 'electricity'
        const isFuel = r.record_kind === 'fuel_purchase' || r.record_kind === 'fuel_consumption'
        // Explicitly send "" as null so backend never silently restores extracted values!
        const invoiceNumClean = r.invoice_number.trim() === '' ? null : r.invoice_number.trim()
        const accountNumClean = r.account_number.trim() === '' ? null : r.account_number.trim()
        return {
          record_kind: r.record_kind,
          activity_name:
            r.activity_name.trim() ||
            (isElec ? 'Electricity consumption' : isFuel ? r.fuel_type || 'Fuel' : r.material_name || 'Material'),
          fuel_or_material_type:
            (isElec ? 'electricity' : isFuel ? r.fuel_type.trim() : r.material_name.trim()) || null,
          issuer: r.issuer.trim() || null,
          document_type: isElec ? 'utility_bill' : isFuel ? 'fuel_invoice' : 'purchase_invoice',
          document_number: invoiceNumClean,
          doc_number: invoiceNumClean,
          line_number: idx + 1,
          quantity: isElec ? consumedVal : isFuel ? fuelVal : matVal,
          unit: isElec ? 'kWh' : isFuel ? r.fuel_unit || 'L' : r.material_unit || 'kg',
          original_unit: isElec ? 'kWh' : isFuel ? r.fuel_unit || 'L' : r.material_unit || 'kg',
          amount_inr: amountVal,
          fuel_type: r.fuel_type.trim() || null,
          entry_method: 'document_extraction',
          estimation_status: r.estimation_status || ((isElec ? consumedVal : isFuel ? fuelVal : matVal) !== null ? 'supplier_reported' : 'unknown'),
          notes: accountNumClean ? `Account / consumer no: ${accountNumClean}` : null,
          source_page: r.source_page,
          source_excerpt: r.source_excerpt || null,
        }
      })

      const res = await confirmDocument(selectedDoc.id, {
        facility_id: facility.id,
        period_id: period.id,
        records,
      })
      draftEditsByDocRef.current.delete(selectedDoc.id)
      const createdList = Array.isArray(res) ? res : res?.created_records ?? []
      const dupCount = Array.isArray(res)
        ? createdList.filter((c) => c.duplicate_status === 'exact_duplicate' || c.duplicate_status === 'near_duplicate').length
        : res?.duplicate_count ?? 0
      const confCount = Array.isArray(res)
        ? createdList.filter((c) => c.duplicate_status === 'conflict').length
        : res?.conflict_count ?? 0
      toast.success(
        lang === 'hi'
          ? `${createdList.length} रिकॉर्ड लेजर में जोड़े गए।`
          : `Added ${createdList.length} record(s) to ledger (${dupCount} dup, ${confCount} conflict).`
      )
      await loadDocuments()
      onConfirmedToLedger()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.network'))
    } finally {
      setConfirming(false)
    }
  }

  const handleDelete = async () => {
    if (!deleteTarget) return
    try {
      await deleteDocument(deleteTarget.id)
      setDeleteTarget(null)
      toast.success(lang === 'hi' ? 'फ़ाइल हटाई गई।' : 'Document file deleted.')
      await loadDocuments()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.network'))
    }
  }

  const extractionBadgeLabel = (src?: string | null) => {
    if (!src) return null
    return t(`extractionSources.${src}`, undefined, src)
  }

  if (!facility) {
    return (
      <div className="space-y-6">
        <PageHeader title={t('documents.title')} description={t('documents.subtitle')} />
        <EmptyState title={lang === 'hi' ? 'सुविधा चुनें' : 'Select a facility first'} />
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={t('documents.title')}
        description={t('documents.subtitle')}
        actions={
          <Label className="cursor-pointer inline-flex">
            <span className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-primary px-3 text-xs font-medium text-primary-foreground hover:bg-primary/90">
              {uploading ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <FileUp className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              {t('documents.uploadTitle')}
            </span>
            <input
              type="file"
              accept=".pdf,.png,.jpg,.jpeg,.txt,.csv"
              className="sr-only"
              onChange={handleUpload}
              disabled={uploading}
            />
          </Label>
        }
      />

      {/* Explicit Privacy Consent Card BEFORE cloud extraction */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-sm font-semibold flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-primary" aria-hidden="true" />
            {t('documents.privacyTitle')}
          </CardTitle>
          <CardDescription className="text-xs leading-relaxed">
            {t('documents.privacyDescription')} {t('documents.acceptedTypes')}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <fieldset className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
            <legend className="sr-only">{t('documents.privacyTitle')}</legend>
            {(
              [
                { value: 'local_only', label: t('documents.consentLocalOnly') },
                { value: 'amd_only', label: t('documents.consentAmdOnly') },
                { value: 'amd_with_gemini_fallback', label: t('documents.consentAmdGemini') },
              ] as const
            ).map((opt) => (
              <label
                key={opt.value}
                className={`flex items-start gap-2 rounded-lg border px-3 py-2.5 text-xs cursor-pointer transition-colors ${
                  consentMode === opt.value
                    ? 'border-primary bg-accent/50 text-foreground font-medium'
                    : 'border-border bg-card text-muted-foreground hover:text-foreground'
                }`}
              >
                <input
                  type="radio"
                  name="consent_mode"
                  value={opt.value}
                  checked={consentMode === opt.value}
                  onChange={() => setConsentMode(opt.value)}
                  className="mt-0.5 accent-primary"
                />
                <span>{opt.label}</span>
              </label>
            ))}
          </fieldset>
        </CardContent>
      </Card>

      {error ? <ErrorState message={error} /> : null}

      {loadingList ? (
        <div className="py-8 flex items-center justify-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
          {t('common.loadingSection')}
        </div>
      ) : documents.length === 0 ? (
        <EmptyState
          icon={<FileText className="h-5 w-5" aria-hidden="true" />}
          title={lang === 'hi' ? 'कोई दस्तावेज़ अपलोड नहीं हुआ' : 'No documents uploaded yet'}
          description={t('documents.acceptedTypes')}
        />
      ) : (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
          {/* Document list */}
          <Card className="xl:col-span-3">
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">{lang === 'hi' ? 'दस्तावेज़' : 'Uploaded files'}</CardTitle>
            </CardHeader>
            <CardContent className="p-2 space-y-1">
              {documents.map((doc) => (
                <button
                  key={doc.id}
                  type="button"
                  onClick={() => setSelectedDocId(doc.id)}
                  className={`w-full text-left rounded-md px-3 py-2 text-xs transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${
                    doc.id === selectedDocId
                      ? 'bg-accent text-accent-foreground font-medium'
                      : 'hover:bg-muted/70 text-foreground'
                  }`}
                >
                  <div className="truncate">{doc.original_filename}</div>
                  <div className="flex items-center justify-between gap-2 mt-1 text-[11px] text-muted-foreground">
                    <span>{formatDateIN(doc.created_at, lang)}</span>
                    <StatusBadge status={doc.extraction_status} />
                  </div>
                </button>
              ))}
            </CardContent>
          </Card>

          {/* Split side-by-side preview & review */}
          {selectedDoc ? (
            <div className="xl:col-span-9 space-y-4">
              <Card>
                <CardContent className="p-4 flex flex-wrap items-center justify-between gap-3">
                  <div className="space-y-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="text-sm font-semibold text-foreground truncate">
                        {selectedDoc.original_filename}
                      </h2>
                      <StatusBadge status={selectedDoc.extraction_status} />
                      {selectedDoc.extraction_source ? (
                        <Badge variant="outline" className="text-[11px] font-mono">
                          {extractionBadgeLabel(selectedDoc.extraction_source)}
                        </Badge>
                      ) : null}
                    </div>
                    <p className="text-xs text-muted-foreground tabular-nums">
                      {(selectedDoc.size_bytes / 1024).toFixed(1)} KB
                      {selectedDoc.page_count ? ` · ${selectedDoc.page_count} page(s)` : ''}
                      {selectedDoc.consent_mode ? ` · ${selectedDoc.consent_mode}` : ''}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <Button
                      size="sm"
                      onClick={handleExtract}
                      disabled={extracting || selectedDoc.storage_status !== 'stored'}
                    >
                      {extracting ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                      ) : (
                        <Wand2 className="h-3.5 w-3.5" aria-hidden="true" />
                      )}
                      {extracting ? t('documents.extracting') : t('documents.runExtraction')}
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon"
                      className="h-8 w-8 text-destructive"
                      onClick={() => setDeleteTarget(selectedDoc)}
                      aria-label={t('documents.deleteDocument')}
                    >
                      <Trash2 className="h-4 w-4" aria-hidden="true" />
                    </Button>
                  </div>
                </CardContent>
              </Card>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                {/* Left: Authorised source preview */}
                <Card>
                  <CardHeader className="pb-2">
                    <CardTitle className="text-sm">{t('documents.sideBySideSource')}</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    {selectedDoc.storage_status === 'deleted' ? (
                      <p className="text-xs text-muted-foreground">
                        {lang === 'hi'
                          ? 'फ़ाइल निजी स्टोरेज से हटा दी गई है।'
                          : 'Stored file deleted from private storage.'}
                      </p>
                    ) : previewUrl && selectedDoc.mime_type.startsWith('image/') ? (
                      <img
                        src={previewUrl}
                        alt={selectedDoc.original_filename}
                        className="w-full max-h-[420px] object-contain rounded-md border border-border bg-muted/30"
                      />
                    ) : previewUrl && selectedDoc.mime_type === 'application/pdf' ? (
                      <iframe
                        src={previewUrl}
                        title={selectedDoc.original_filename}
                        className="w-full h-[420px] rounded-md border border-border bg-muted/20"
                      />
                    ) : null}

                    {selectedDoc.redacted_text_snippet ? (
                      <div className="space-y-1">
                        <span className="text-[11px] font-medium text-muted-foreground">
                          {lang === 'hi' ? 'रेडैक्ट किया गया पाठ अंश' : 'Redacted text excerpt'}
                        </span>
                        <pre className="max-h-56 overflow-auto rounded-md border border-border bg-muted/40 p-3 text-xs whitespace-pre-wrap break-words font-mono text-foreground">
                          {selectedDoc.redacted_text_snippet}
                        </pre>
                      </div>
                    ) : !previewUrl ? (
                      <p className="text-xs text-muted-foreground">
                        {lang === 'hi'
                          ? 'स्रोत पूर्वावलोकन उपलब्ध नहीं। फ़ील्ड निकालने के लिए ऊपर क्लिक करें।'
                          : 'Run extraction to populate redacted text and field suggestions.'}
                      </p>
                    ) : null}
                  </CardContent>
                </Card>

                {/* Right: Editable Pydantic-extracted fields */}
                <Card>
                  <CardHeader className="pb-2">
                    <CardTitle className="text-sm">{t('documents.sideBySideFields')}</CardTitle>
                    <CardDescription className="text-xs">
                      {t('documents.missingValueNotice')} {t('documents.manualClearNote')}
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    {rows.length === 0 ? (
                      <div className="space-y-3 text-xs text-muted-foreground">
                        <p>
                          {selectedDoc.extraction_status === 'manual_required'
                            ? lang === 'hi'
                              ? 'स्वचालित निष्कर्षण संभव नहीं हुआ — कृपया नीचे मैनुअल प्रविष्टि जोड़ें।'
                              : 'Automatic extraction unavailable for this file. Add a manual review row below.'
                            : lang === 'hi'
                              ? 'निकालने के बाद फ़ील्ड यहाँ संपादन हेतु दिखेंगे।'
                              : 'Extracted fields will appear here for review before confirming to the ledger.'}
                        </p>
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          onClick={() => {
                            const manualRows: EditableRow[] = [
                              {
                                key: `${selectedDoc.id}-manual-0`,
                                record_kind: 'electricity',
                                activity_name: '',
                                issuer: '',
                                invoice_number: '',
                                account_number: '',
                                billing_period: '',
                                consumed_kwh: '',
                                meter_reading_kwh: '',
                                contract_demand_kva: '',
                                bill_amount_inr: '',
                                fuel_type: '',
                                fuel_quantity: '',
                                fuel_unit: 'L',
                                material_name: '',
                                material_quantity: '',
                                material_unit: 'kg',
                                estimation_status: 'unknown',
                                source_page: null,
                                source_excerpt: '',
                                review_status: 'needs_review',
                              },
                            ]
                            draftEditsByDocRef.current.set(selectedDoc.id, manualRows)
                            setRows(manualRows)
                          }}
                        >
                          {lang === 'hi' ? 'मैनुअल पंक्ति जोड़ें' : 'Add manual row'}
                        </Button>
                      </div>
                    ) : (
                      rows.map((r, idx) => (
                        <div
                          key={r.key}
                          className="rounded-lg border border-border p-3.5 space-y-3 text-xs"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-foreground">
                              Row #{idx + 1} · {r.record_kind}
                            </span>
                            <StatusBadge status={r.review_status} />
                          </div>

                          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                            <div className="space-y-1">
                              <Label className="text-[11px]">{t('documents.issuer')}</Label>
                              <Input
                                className="h-8 text-xs"
                                value={r.issuer}
                                onChange={(e) => updateRow(idx, { issuer: e.target.value })}
                              />
                            </div>
                            <div className="space-y-1">
                              <Label htmlFor={`doc-inv-${idx}`} className="text-[11px]">
                                {t('documents.invoiceNumber')}
                              </Label>
                              <Input
                                id={`doc-inv-${idx}`}
                                className="h-8 text-xs font-mono"
                                value={r.invoice_number}
                                onChange={(e) => updateRow(idx, { invoice_number: e.target.value })}
                                placeholder="e.g. EB-2026-1001"
                              />
                            </div>
                            <div className="space-y-1">
                              <Label htmlFor={`doc-acct-${idx}`} className="text-[11px]">
                                {t('documents.accountNumber')}
                              </Label>
                              <Input
                                id={`doc-acct-${idx}`}
                                className="h-8 text-xs font-mono"
                                value={r.account_number}
                                onChange={(e) => updateRow(idx, { account_number: e.target.value })}
                                placeholder="e.g. 9988776655"
                              />
                            </div>
                            <div className="space-y-1">
                              <Label htmlFor={`doc-est-${idx}`} className="text-[11px]">
                                {t('documents.estimationStatus')}
                              </Label>
                              <select
                                id={`doc-est-${idx}`}
                                value={r.estimation_status}
                                onChange={(e) =>
                                  updateRow(idx, {
                                    estimation_status: e.target.value as EditableRow['estimation_status'],
                                  })
                                }
                                className="flex h-8 w-full rounded-md border border-input bg-background px-2 py-1 text-xs ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                              >
                                <option value="supplier_reported">{t('ledger.estSupplierReported')}</option>
                                <option value="measured">{t('ledger.estMeasured')}</option>
                                <option value="estimated">{t('ledger.estEstimated')}</option>
                                <option value="unknown">{t('ledger.estUnknown')}</option>
                              </select>
                            </div>
                            <div className="space-y-1">
                              <Label className="text-[11px]">{t('documents.billingPeriod')}</Label>
                              <Input
                                className="h-8 text-xs"
                                value={r.billing_period}
                                onChange={(e) => updateRow(idx, { billing_period: e.target.value })}
                              />
                            </div>
                            <div className="space-y-1">
                              <Label className="text-[11px]">{t('documents.consumedKwh')}</Label>
                              <Input
                                className="h-8 text-xs tabular-nums"
                                inputMode="decimal"
                                value={r.consumed_kwh}
                                onChange={(e) => updateRow(idx, { consumed_kwh: e.target.value })}
                                placeholder=""
                              />
                            </div>
                            <div className="space-y-1">
                              <Label className="text-[11px] text-muted-foreground">
                                {t('documents.meterReading')}
                              </Label>
                              <Input
                                className="h-8 text-xs tabular-nums"
                                inputMode="decimal"
                                value={r.meter_reading_kwh}
                                onChange={(e) =>
                                  updateRow(idx, { meter_reading_kwh: e.target.value })
                                }
                              />
                            </div>
                            <div className="space-y-1">
                              <Label className="text-[11px] text-muted-foreground">
                                {t('documents.contractDemand')}
                              </Label>
                              <Input
                                className="h-8 text-xs tabular-nums"
                                inputMode="decimal"
                                value={r.contract_demand_kva}
                                onChange={(e) =>
                                  updateRow(idx, { contract_demand_kva: e.target.value })
                                }
                              />
                            </div>
                            <div className="space-y-1">
                              <Label className="text-[11px]">{t('documents.billAmountInr')}</Label>
                              <Input
                                className="h-8 text-xs tabular-nums"
                                inputMode="decimal"
                                value={r.bill_amount_inr}
                                onChange={(e) =>
                                  updateRow(idx, { bill_amount_inr: e.target.value })
                                }
                              />
                            </div>
                            <div className="space-y-1">
                              <Label className="text-[11px]">
                                {lang === 'hi' ? 'ईंधन मात्रा / इकाई' : 'Fuel quantity'}
                              </Label>
                              <div className="flex gap-1.5">
                                <Input
                                  className="h-8 text-xs tabular-nums flex-1"
                                  inputMode="decimal"
                                  value={r.fuel_quantity}
                                  onChange={(e) =>
                                    updateRow(idx, { fuel_quantity: e.target.value })
                                  }
                                />
                                <Input
                                  className="h-8 text-xs w-16"
                                  value={r.fuel_unit}
                                  onChange={(e) => updateRow(idx, { fuel_unit: e.target.value })}
                                />
                              </div>
                            </div>
                          </div>

                          {r.source_excerpt ? (
                            <p className="text-[11px] text-muted-foreground border-l-2 border-border pl-2">
                              {r.source_page ? `p.${r.source_page}: ` : ''}
                              {r.source_excerpt}
                            </p>
                          ) : null}
                        </div>
                      ))
                    )}

                    {rows.length > 0 && period ? (
                      <div className="flex justify-end pt-2 border-t border-border">
                        <Button size="sm" onClick={handleConfirm} disabled={confirming}>
                          {confirming ? (
                            <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                          ) : (
                            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                          )}
                          {t('documents.confirmToLedger')}
                        </Button>
                      </div>
                    ) : null}
                  </CardContent>
                </Card>
              </div>
            </div>
          ) : null}
        </div>
      )}

      <AlertDialog open={Boolean(deleteTarget)} onOpenChange={(o) => !o && setDeleteTarget(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{t('documents.deleteDocument')}</AlertDialogTitle>
            <AlertDialogDescription>{t('documents.deleteConfirm')}</AlertDialogDescription>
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
