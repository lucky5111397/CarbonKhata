import React, { useState, useEffect, useCallback } from 'react'
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  FileSpreadsheet,
  Loader2,
  Save,
  Upload,
} from 'lucide-react'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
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
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from '@/components/ui/collapsible'
import { PageHeader } from '@/components/ui/page-header'
import { StatusBadge } from '@/components/ui/status-badge'
import { EmptyState } from '@/components/ui/empty-state'
import { ErrorState } from '@/components/ui/error-state'
import { toast } from '@/components/ui/sonner'
import { useI18n } from '@/lib/i18n'
import { formatINR, formatNumberIN } from '@/lib/utils'
import {
  ApiError,
  commitTallyImport,
  listTallyMappings,
  previewTallyImport,
  saveTallyMapping,
} from '@/services/api'
import type { Facility, ReportingPeriod, TallyMapping, TallyPreview } from '@/types/platform'

export interface TallyImportViewProps {
  facility: Facility | null
  period: ReportingPeriod | null
  onImported: () => void
}

const TARGET_FIELDS = [
  { key: 'voucher_number', label: 'Voucher / invoice no.' },
  { key: 'voucher_type', label: 'Voucher type' },
  { key: 'date', label: 'Date' },
  { key: 'issuer', label: 'Party / issuer' },
  { key: 'item_name', label: 'Item / ledger name' },
  { key: 'physical_quantity', label: 'Physical quantity' },
  { key: 'physical_unit', label: 'Unit' },
  { key: 'amount_inr', label: 'Amount (INR)' },
] as const

export const TallyImportView: React.FC<TallyImportViewProps> = ({
  facility,
  period,
  onImported,
}) => {
  const { t, lang } = useI18n()

  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState<TallyPreview | null>(null)
  const [mappings, setMappings] = useState<TallyMapping[]>([])
  const [selectedMappingId, setSelectedMappingId] = useState<string>('auto')
  const [columnMapping, setColumnMapping] = useState<Record<string, string>>({})
  const [newPresetName, setNewPresetName] = useState('')
  const [savingPreset, setSavingPreset] = useState(false)

  const [loading, setLoading] = useState(false)
  const [committing, setCommitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // Optional read-only local endpoint config note — saved locally in memory only, NEVER probed!
  const [connectorOpen, setConnectorOpen] = useState(false)
  const [connectorUrlNote, setConnectorUrlNote] = useState('')

  const loadMappings = useCallback(async () => {
    try {
      const list = await listTallyMappings()
      setMappings(list)
    } catch {
      // Mappings are optional; manual preview still works.
    }
  }, [])

  useEffect(() => {
    loadMappings()
  }, [loadMappings])

  const handleSelectMappingPreset = (id: string) => {
    setSelectedMappingId(id)
    if (id === 'auto') {
      setColumnMapping(preview?.suggested_mapping ?? {})
      return
    }
    const found = mappings.find((m) => m.id === id)
    if (found) {
      setColumnMapping(found.mapping_json || {})
    }
  }

  const handlePreview = async () => {
    if (!file || !facility || !period) return
    setLoading(true)
    setError(null)
    try {
      const res = await previewTallyImport(file, {
        facility_id: facility.id,
        period_id: period.id,
        mapping_json: Object.keys(columnMapping).length > 0 ? columnMapping : undefined,
      })
      setPreview(res)
      if (res.suggested_mapping && Object.keys(columnMapping).length === 0) {
        setColumnMapping(res.suggested_mapping)
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.network'))
    } finally {
      setLoading(false)
    }
  }

  const handleSavePreset = async () => {
    if (!newPresetName.trim() || Object.keys(columnMapping).length === 0) return
    setSavingPreset(true)
    setError(null)
    try {
      const saved = await saveTallyMapping({
        name: newPresetName.trim(),
        package_type: file?.name.toLowerCase().endsWith('.xml') ? 'tallyprime' : 'other_csv',
        mapping_json: columnMapping,
      })
      setNewPresetName('')
      await loadMappings()
      setSelectedMappingId(saved.id)
      toast.success(lang === 'hi' ? 'मैपिंग प्रीसेट सहेजा गया।' : 'Mapping preset saved.')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.network'))
    } finally {
      setSavingPreset(false)
    }
  }

  const handleCommit = async () => {
    if (!preview || !facility || !period) return
    const committable = preview.rows.filter(
      (r) => r.status !== 'error'
    ) as unknown as Array<Record<string, unknown>>
    if (committable.length === 0) {
      setError(lang === 'hi' ? 'आयात योग्य कोई पंक्ति नहीं।' : 'No committable rows found.')
      return
    }
    setCommitting(true)
    setError(null)
    try {
      const res = await commitTallyImport({
        facility_id: facility.id,
        period_id: period.id,
        filename: file?.name,
        source_format: preview.source_format === 'csv' ? 'csv' : 'tallyprime_xml',
        rows: committable,
      })
      toast.success(
        lang === 'hi'
          ? `${res.imported_count} वाउचर आयात, ${res.duplicate_count} दोहराव।`
          : `Imported ${res.imported_count} row(s), skipped ${res.skipped_count}, ${res.duplicate_count} duplicate(s).`
      )
      setPreview(null)
      setFile(null)
      onImported()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.network'))
    } finally {
      setCommitting(false)
    }
  }

  if (!facility || !period) {
    return (
      <div className="space-y-6">
        <PageHeader title={t('tally.title')} description={t('tally.subtitle')} />
        <EmptyState
          title={lang === 'hi' ? 'सुविधा और अवधि चुनें' : 'Select a facility and reporting period'}
        />
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={t('tally.title')}
        description={`${facility.name} · ${period.label} · ${t('tally.subtitle')}`}
      />

      <div className="flex items-start gap-2.5 rounded-lg border border-warning/35 bg-warning-surface px-4 py-3 text-xs text-foreground">
        <AlertCircle className="h-4 w-4 text-warning shrink-0 mt-0.5" aria-hidden="true" />
        <span>{t('tally.rupeeOnlyRule')}</span>
      </div>

      {error ? <ErrorState message={error} /> : null}

      {/* Upload & mapping preset selection */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base">{t('tally.uploadXmlOrCsv')}</CardTitle>
          <CardDescription className="text-xs">
            {lang === 'hi'
              ? 'XML सुरक्षित रूप से DTD/XXE सुरक्षा के साथ पार्स होता है।'
              : 'XML exports are parsed safely with external entity expansion disabled. Accounting CSVs support reusable column mappings.'}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 items-end">
            <div className="space-y-1.5 sm:col-span-2">
              <Label htmlFor="tally-file">{t('tally.uploadXmlOrCsv')}</Label>
              <Input
                id="tally-file"
                type="file"
                accept=".xml,.csv,text/xml,application/xml,text/csv"
                onChange={(e) => {
                  setFile(e.target.files?.[0] || null)
                  setPreview(null)
                }}
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="tally-preset">{t('tally.mappingPreset')}</Label>
              <Select value={selectedMappingId} onValueChange={handleSelectMappingPreset}>
                <SelectTrigger id="tally-preset">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="auto">
                    {lang === 'hi' ? 'स्वतः पहचान' : 'Auto-detect columns'}
                  </SelectItem>
                  {mappings.map((m) => (
                    <SelectItem key={m.id} value={m.id}>
                      {m.name} ({m.package_type})
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              size="sm"
              onClick={handlePreview}
              disabled={!file || loading}
            >
              {loading ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <Upload className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              {t('common.preview')}
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Column Mapping Editor (shown when CSV columns detected) */}
      {preview?.detected_columns && preview.detected_columns.length > 0 ? (
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm font-semibold">{t('tally.mappingPreset')}</CardTitle>
            <CardDescription className="text-xs">
              {lang === 'hi'
                ? 'CSV कॉलम को कार्बनखाता फ़ील्ड से जोड़ें और पुनः उपयोग के लिए सहेजें।'
                : 'Map source columns to CarbonKhata fields and save for future imports.'}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              {TARGET_FIELDS.map((tf) => (
                <div key={tf.key} className="space-y-1">
                  <Label className="text-[11px]">{tf.label}</Label>
                  <Select
                    value={columnMapping[tf.key] || '__none__'}
                    onValueChange={(v) =>
                      setColumnMapping((prev) => {
                        const next = { ...prev }
                        if (v === '__none__') delete next[tf.key]
                        else next[tf.key] = v
                        return next
                      })
                    }
                  >
                    <SelectTrigger className="h-8 text-xs">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="__none__">{t('common.none')}</SelectItem>
                      {preview.detected_columns!.map((col) => (
                        <SelectItem key={col} value={col}>
                          {col}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
              ))}
            </div>

            <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-border">
              <Button variant="outline" size="sm" onClick={handlePreview} disabled={loading}>
                {lang === 'hi' ? 'मैपिंग लागू करें' : 'Re-preview with mapping'}
              </Button>
              <Input
                value={newPresetName}
                onChange={(e) => setNewPresetName(e.target.value)}
                placeholder={lang === 'hi' ? 'प्रीसेट नाम (जैसे Tally Purchase CSV)' : 'Preset name'}
                className="h-8 text-xs w-56"
              />
              <Button
                variant="outline"
                size="sm"
                onClick={handleSavePreset}
                disabled={savingPreset || !newPresetName.trim()}
              >
                <Save className="h-3.5 w-3.5" aria-hidden="true" />
                {t('tally.savePreset')}
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {/* Reconciliation preview */}
      {preview ? (
        <Card>
          <CardHeader className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3">
            <div>
              <CardTitle className="text-base">{t('tally.previewSummary')}</CardTitle>
              <CardDescription className="text-xs">
                {preview.source_format} · {preview.total_rows} rows
              </CardDescription>
            </div>
            <Button
              size="sm"
              onClick={handleCommit}
              disabled={committing || preview.rows.filter((r) => r.status !== 'error').length === 0}
            >
              {committing ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              {t('tally.commitButton')}
            </Button>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5 text-xs tabular-nums">
              <div className="rounded-md border border-border p-2.5">
                <span className="text-muted-foreground block">Ready</span>
                <span className="text-base font-semibold text-success">{preview.ready}</span>
              </div>
              <div className="rounded-md border border-border p-2.5">
                <span className="text-muted-foreground block">Duplicates</span>
                <span className="text-base font-semibold text-warning">{preview.duplicates}</span>
              </div>
              <div className="rounded-md border border-border p-2.5">
                <span className="text-muted-foreground block">Conflicts</span>
                <span className="text-base font-semibold text-destructive">{preview.conflicts}</span>
              </div>
              <div className="rounded-md border border-border p-2.5">
                <span className="text-muted-foreground block">{t('tally.needsPhysicalQty')}</span>
                <span className="text-base font-semibold text-warning">
                  {preview.missing_quantity}
                </span>
              </div>
              <div className="rounded-md border border-border p-2.5">
                <span className="text-muted-foreground block">{t('tally.creditNote')}</span>
                <span className="text-base font-semibold text-info">{preview.credit_notes}</span>
              </div>
              <div className="rounded-md border border-border p-2.5">
                <span className="text-muted-foreground block">Errors</span>
                <span className="text-base font-semibold text-destructive">{preview.errors}</span>
              </div>
            </div>

            {preview.missing_quantity > 0 ? (
              <div
                role="status"
                className="flex items-start gap-2 rounded-lg border border-warning/40 bg-warning-surface px-3 py-2 text-xs text-foreground"
              >
                <AlertCircle className="h-4 w-4 text-warning shrink-0 mt-0.5" aria-hidden="true" />
                <span>
                  {preview.missing_quantity} {t('tally.needsPhysicalQty')} — {t('tally.rupeeOnlyRule')}
                </span>
              </div>
            ) : null}

            {preview.credit_notes > 0 ? (
              <div
                role="status"
                className="flex items-start gap-2 rounded-lg border border-info/40 bg-[hsl(var(--info-surface))] px-3 py-2 text-xs text-foreground"
              >
                <CheckCircle2 className="h-4 w-4 text-info shrink-0 mt-0.5" aria-hidden="true" />
                <span>
                  {preview.credit_notes} {t('tally.creditNote')}
                </span>
              </div>
            ) : null}

            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>#</TableHead>
                  <TableHead>{t('ledger.docRef')}</TableHead>
                  <TableHead>{t('tally.voucherType')}</TableHead>
                  <TableHead>{t('ledger.activityName')}</TableHead>
                  <TableHead className="text-right">{t('common.quantity')}</TableHead>
                  <TableHead className="text-right">{t('ledger.amountInr')}</TableHead>
                  <TableHead>{t('common.status')}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {preview.rows.map((r) => (
                  <TableRow key={r.row_number}>
                    <TableCell className="tabular-nums text-xs">{r.row_number}</TableCell>
                    <TableCell className="text-xs">
                      <div className="font-mono">{r.voucher_number || '—'}</div>
                      {r.issuer ? (
                        <div className="text-muted-foreground">{r.issuer}</div>
                      ) : null}
                    </TableCell>
                    <TableCell className="text-xs">
                      <StatusBadge
                        status={r.voucher_type === 'normal' ? 'active' : r.voucher_type}
                        label={
                          r.voucher_type === 'credit_note' || r.voucher_type === 'return'
                            ? t(`statuses.${r.voucher_type}`, undefined, r.voucher_type.replace(/_/g, ' '))
                            : r.voucher_type
                        }
                      />
                    </TableCell>
                    <TableCell className="text-xs">
                      <div className="font-medium text-foreground">{r.item_name}</div>
                      {r.errors.length > 0 || r.warnings.length > 0 ? (
                        <div className="text-[11px] text-muted-foreground">
                          {[...r.errors, ...r.warnings].join('; ')}
                        </div>
                      ) : null}
                    </TableCell>
                    <TableCell className="text-right tabular-nums text-xs whitespace-nowrap">
                      {r.physical_quantity !== null && r.physical_quantity !== undefined ? (
                        <>
                          {formatNumberIN(r.physical_quantity, 2)} {r.physical_unit || ''}
                        </>
                      ) : (
                        <span className="text-warning font-medium">
                          {t('tally.needsPhysicalQty')}
                        </span>
                      )}
                    </TableCell>
                    <TableCell className="text-right tabular-nums text-xs">
                      {r.amount_inr !== null && r.amount_inr !== undefined
                        ? formatINR(r.amount_inr)
                        : '—'}
                    </TableCell>
                    <TableCell>
                      <StatusBadge status={r.status} />
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      ) : (
        <EmptyState
          icon={<FileSpreadsheet className="h-5 w-5" aria-hidden="true" />}
          title={lang === 'hi' ? 'पूर्वावलोकन के लिए फ़ाइल चुनें' : 'Upload a TallyPrime XML or CSV file'}
          description={t('tally.rupeeOnlyRule')}
        />
      )}

      {/* Optional read-only local Tally endpoint configuration note (NEVER probed!) */}
      <Collapsible open={connectorOpen} onOpenChange={setConnectorOpen}>
        <Card>
          <CollapsibleTrigger asChild>
            <button
              type="button"
              className="flex w-full items-center justify-between px-5 py-3.5 text-left text-sm font-medium text-foreground hover:bg-muted/40 transition-colors rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <span>{t('tally.connectorTitle')}</span>
              <ChevronDown
                className={`h-4 w-4 text-muted-foreground transition-transform ${
                  connectorOpen ? 'rotate-180' : ''
                }`}
                aria-hidden="true"
              />
            </button>
          </CollapsibleTrigger>
          <CollapsibleContent>
            <CardContent className="pt-0 space-y-3 text-xs text-muted-foreground border-t border-border">
              <p className="pt-3 leading-relaxed">{t('tally.connectorNote')}</p>
              <div className="space-y-1.5 max-w-md">
                <Label htmlFor="tally-endpoint-note" className="text-xs">
                  {t('tally.connectorAddress')}
                </Label>
                <Input
                  id="tally-endpoint-note"
                  value={connectorUrlNote}
                  onChange={(e) => setConnectorUrlNote(e.target.value)}
                  placeholder="http://127.0.0.1:9000"
                  className="font-mono text-xs h-8"
                />
                <p className="text-[11px]">
                  {lang === 'hi'
                    ? 'यह फ़ील्ड केवल संदर्भ हेतु है — कोई नेटवर्क जांच या लेखन नहीं किया जाता।'
                    : 'Reference note only — the browser never probes or sends requests to this endpoint.'}
                </p>
              </div>
            </CardContent>
          </CollapsibleContent>
        </Card>
      </Collapsible>
    </div>
  )
}
