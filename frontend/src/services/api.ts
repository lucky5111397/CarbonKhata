import type {
  AuditInput,
  AuditResult,
  CircularIntervention,
  ParsedBillResponse,
  QuickEstimateRequest,
  SimulationRequest,
  SimulationResult,
  TariffSchedule,
} from '@/types/audit'
import type {
  AIDiagnosticResult,
  AIStatusResponse,
  ChatRequest,
  ChatResponse,
} from '@/types/chat'
import type {
  AccessGrant,
  ActivityRecord,
  ActivityRevision,
  AuditEvent,
  AuthContext,
  BudgetOptimizationRequest,
  BudgetOptimizationResult,
  BuyerRelationship,
  BuyerReportPayload,
  BuyerRollup,
  ClarificationMessage,
  ClarificationThread,
  ConsentMode,
  CsvImportPreview,
  CsvImportRowPreview,
  DocumentItem,
  DuplicateResolution,
  EvaluatedUpgradeOption,
  ExtractionSuggestion,
  Facility,
  FactorVersion,
  ForecastResult,
  ImplementationItem,
  ImplementationReading,
  Invitation,
  LedgerCalculation,
  LedgerSourceBreakdownItem,
  Member,
  MonthlyTrendPoint,
  Organisation,
  PilotMetric,
  RecordLineage,
  Report,
  ReportingPeriod,
  ReportRevision,
  ReportStatus,
  Role,
  SavedScenario,
  TallyMapping,
  TallyPreview,
  TallyVoucherRow,
  UpgradeOption,
} from '@/types/platform'
import type { AIProviderHealthState, ProviderDetailStatus } from '@/types/chat'
import type { Language } from '@/lib/i18n'

function resolveApiBaseUrl(raw?: string): string {
  const fallback = 'http://127.0.0.1:8000/api'
  const trimmed = (raw || '').trim().replace(/\/+$/, '')
  if (!trimmed) return fallback
  if (trimmed.startsWith('/') && !trimmed.startsWith('//')) {
    return trimmed.endsWith('/api') ? trimmed : `${trimmed}/api`
  }
  const withScheme = /^https?:\/\//i.test(trimmed)
    ? trimmed
    : trimmed.startsWith('localhost') || trimmed.startsWith('127.0.0.1')
      ? `http://${trimmed}`
      : `https://${trimmed}`
  return withScheme.endsWith('/api') ? withScheme : `${withScheme}/api`
}

export const API_BASE_URL = resolveApiBaseUrl(import.meta.env.VITE_API_URL)

const SAFE_METHODS = new Set(['GET', 'HEAD', 'OPTIONS'])

export interface RequestOptions {
  signal?: AbortSignal
  headers?: Record<string, string>
}

export class ApiError extends Error {
  status: number
  code: string
  fieldErrors?: Record<string, string>
  details?: unknown

  constructor(params: {
    status: number
    code: string
    message: string
    fieldErrors?: Record<string, string>
    details?: unknown
  }) {
    super(params.message)
    this.name = 'ApiError'
    this.status = params.status
    this.code = params.code
    this.fieldErrors = params.fieldErrors
    this.details = params.details
  }

  get isUnauthorized(): boolean {
    return this.status === 401
  }
  get isForbidden(): boolean {
    return this.status === 403
  }
  get isConflict(): boolean {
    return this.status === 409
  }
  get isValidation(): boolean {
    return this.status === 422 || this.status === 400
  }
  get isUnavailable(): boolean {
    return this.status === 502 || this.status === 503 || this.status === 504
  }
  get isNetwork(): boolean {
    return this.status === 0
  }
}

function readCookie(name: string): string | null {
  if (typeof document === 'undefined' || !document.cookie) return null
  const prefix = `${name}=`
  const parts = document.cookie.split(';')
  for (const part of parts) {
    const trimmed = part.trim()
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length))
    }
  }
  return null
}

let pendingCsrfPromise: Promise<string | null> | null = null

export async function fetchCsrfToken(signal?: AbortSignal): Promise<string | null> {
  if (pendingCsrfPromise) return pendingCsrfPromise
  pendingCsrfPromise = (async () => {
    try {
      const response = await fetch(`${API_BASE_URL}/auth/csrf`, {
        method: 'GET',
        credentials: 'include',
        signal,
      })
      if (!response.ok) return null
      const data = (await response.json()) as { csrf_token?: string }
      return data.csrf_token || readCookie('ck_csrf')
    } catch {
      return null
    } finally {
      pendingCsrfPromise = null
    }
  })()
  return pendingCsrfPromise
}

function extractFieldErrors(body: unknown): Record<string, string> | undefined {
  if (!body || typeof body !== 'object') return undefined
  const record = body as Record<string, unknown>
  if (record.field_errors && typeof record.field_errors === 'object') {
    const out: Record<string, string> = {}
    for (const [k, v] of Object.entries(record.field_errors as Record<string, unknown>)) {
      out[k] = String(v)
    }
    return out
  }
  if (Array.isArray(record.detail)) {
    const out: Record<string, string> = {}
    for (const item of record.detail) {
      if (item && typeof item === 'object' && 'loc' in item && 'msg' in item) {
        const loc = (item as { loc: unknown[] }).loc
        const key = String(loc[loc.length - 1] ?? 'field')
        out[key] = String((item as { msg: unknown }).msg)
      }
    }
    if (Object.keys(out).length > 0) return out
  }
  return undefined
}

async function parseErrorResponse(response: Response): Promise<ApiError> {
  let body: unknown = null
  const contentType = response.headers.get('content-type') || ''
  try {
    if (contentType.includes('application/json')) {
      body = await response.json()
    } else {
      const text = await response.text()
      body = text ? { detail: text.slice(0, 300) } : null
    }
  } catch {
    body = null
  }

  const record = (body && typeof body === 'object' ? body : {}) as Record<string, unknown>
  const detail = record.detail ?? record.message ?? record.error
  const code =
    typeof record.code === 'string'
      ? record.code
      : response.status === 401
        ? 'unauthorized'
        : response.status === 403
          ? 'forbidden'
          : response.status === 409
            ? 'conflict'
            : response.status === 422
              ? 'validation_error'
              : response.status === 503
                ? 'service_unavailable'
                : `http_${response.status}`

  const message =
    typeof detail === 'string'
      ? detail
      : response.status === 401
        ? 'Your session has expired or you are not signed in.'
        : response.status === 403
          ? 'You do not have permission to perform this action.'
          : response.status === 409
            ? 'Version conflict detected. Refresh and try again.'
            : response.status === 422
              ? 'Please review the highlighted fields.'
              : response.status === 503
                ? 'CarbonKhata backend service is temporarily unavailable.'
                : `Request failed (HTTP ${response.status}).`

  return new ApiError({
    status: response.status,
    code,
    message,
    fieldErrors: extractFieldErrors(body),
    details: body,
  })
}

async function request<T>(
  path: string,
  init: {
    method?: string
    body?: unknown
    isFormData?: boolean
    signal?: AbortSignal
    headers?: Record<string, string>
  } = {}
): Promise<T> {
  const method = (init.method || 'GET').toUpperCase()
  const headers: Record<string, string> = { ...(init.headers || {}) }

  if (!init.isFormData && init.body !== undefined) {
    headers['Content-Type'] = headers['Content-Type'] || 'application/json'
  }

  if (!SAFE_METHODS.has(method)) {
    let csrf = readCookie('ck_csrf')
    if (!csrf) {
      csrf = await fetchCsrfToken(init.signal)
    }
    if (csrf) {
      headers['X-CSRF-Token'] = csrf
    }
  }

  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      credentials: 'include',
      headers,
      signal: init.signal,
      body: init.isFormData
        ? (init.body as FormData)
        : init.body !== undefined
          ? JSON.stringify(init.body)
          : undefined,
    })
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw err
    }
    throw new ApiError({
      status: 0,
      code: 'network_error',
      message: 'Unable to reach the CarbonKhata backend. Verify the server is running and retry.',
    })
  }

  if (!response.ok) {
    throw await parseErrorResponse(response)
  }

  if (response.status === 204) {
    return undefined as T
  }

  const contentType = response.headers.get('content-type') || ''
  if (contentType.includes('application/json')) {
    return (await response.json()) as T
  }
  return (await response.text()) as unknown as T
}

function buildQuery(params: Record<string, string | number | boolean | null | undefined>): string {
  const sp = new URLSearchParams()
  for (const [key, val] of Object.entries(params)) {
    if (val !== undefined && val !== null && val !== '') {
      sp.set(key, String(val))
    }
  }
  const qs = sp.toString()
  return qs ? `?${qs}` : ''
}

function numOrNull(v: unknown): number | null {
  if (v === null || v === undefined || v === '') return null
  const n = Number(v)
  return Number.isFinite(n) ? n : null
}

function numOrZero(v: unknown): number {
  return numOrNull(v) ?? 0
}

function strOrNull(v: unknown): string | null {
  if (v === null || v === undefined) return null
  return String(v)
}

function asObj(v: unknown): Record<string, unknown> {
  return v && typeof v === 'object' && !Array.isArray(v) ? (v as Record<string, unknown>) : {}
}

function formatSummaryText(val: unknown): string {
  if (typeof val === 'string') return val
  if (val === null || val === undefined) return '—'
  if (typeof val === 'number' || typeof val === 'boolean') return String(val)
  if (Array.isArray(val)) {
    return val.map((item) => formatSummaryText(item)).join(', ') || '—'
  }
  if (typeof val === 'object') {
    const obj = val as Record<string, unknown>
    const parts: string[] = []
    if (obj.total_included_lines !== undefined) parts.push(`Included lines: ${obj.total_included_lines}`)
    if (obj.total_excluded_lines !== undefined) parts.push(`Excluded lines: ${obj.total_excluded_lines}`)
    if (obj.duplicate_exclusions !== undefined) parts.push(`Duplicates excluded: ${obj.duplicate_exclusions}`)
    if (obj.by_scope && typeof obj.by_scope === 'object') {
      const scopes = Object.entries(obj.by_scope as Record<string, unknown>)
        .map(([k, v]) => `${k}: ${v}`)
        .join(', ')
      if (scopes) parts.push(scopes)
    }
    if (parts.length > 0) return parts.join(' | ')
    return Object.entries(obj)
      .filter(([, v]) => v !== null && v !== undefined && v !== '')
      .map(([k, v]) => `${k.replace(/_/g, ' ')}: ${typeof v === 'object' ? JSON.stringify(v) : String(v)}`)
      .join(' | ') || '—'
  }
  return String(val)
}

function normalizeFactorLabels(raw: unknown): string[] {
  if (!Array.isArray(raw)) return []
  return raw.map((item) => {
    if (typeof item === 'string') return item
    const obj = asObj(item)
    const code = strOrNull(obj.code) || strOrNull(obj.activity) || 'factor'
    const tag = strOrNull(obj.version_tag)
    const val = obj.value !== undefined && obj.value !== null ? String(obj.value) : null
    const unit = strOrNull(obj.unit)
    const parts = [code]
    if (val) parts.push(unit ? `${val} ${unit}` : val)
    if (tag) parts.push(`(${tag})`)
    return parts.join(' ')
  })
}

function normalizeInvitation(raw: unknown): Invitation {
  const o = asObj(raw)
  return {
    id: String(o.id ?? ''),
    org_id: String(o.org_id ?? ''),
    email: strOrNull(o.email ?? o.email_hint),
    role: (o.role as Role) ?? 'operator',
    facility_scope: Array.isArray(o.facility_scope)
      ? (o.facility_scope as string[])
      : Array.isArray(o.facility_ids)
        ? (o.facility_ids as string[])
        : null,
    expires_at: String(o.expires_at ?? ''),
    accepted_at: strOrNull(o.accepted_at),
    revoked_at: strOrNull(o.revoked_at),
    token_once: strOrNull(o.token_once ?? o.invitation_token),
    created_at: strOrNull(o.created_at) ?? undefined,
  }
}

function normalizeBuyerRelationship(raw: unknown): BuyerRelationship {
  const o = asObj(raw)
  const rawStatus = String(o.status ?? 'pending')
  return {
    id: String(o.id ?? ''),
    supplier_org_id: String(o.supplier_org_id ?? ''),
    buyer_org_id: strOrNull(o.buyer_org_id),
    buyer_name: String(o.buyer_name ?? o.buyer_label ?? ''),
    buyer_email: strOrNull(o.buyer_email ?? o.contact_note),
    status: rawStatus === 'approved' ? 'active' : rawStatus,
    created_at: strOrNull(o.created_at) ?? undefined,
    updated_at: strOrNull(o.updated_at) ?? undefined,
  }
}

function normalizeAuditEvent(raw: unknown): AuditEvent {
  const o = asObj(raw)
  return {
    id: String(o.id ?? ''),
    org_id: strOrNull(o.org_id),
    facility_id: strOrNull(o.facility_id),
    actor_user_id: strOrNull(o.actor_user_id),
    actor_name: strOrNull(o.actor_name),
    action: String(o.action ?? ''),
    entity_type: String(o.entity_type ?? ''),
    entity_id: strOrNull(o.entity_id),
    summary_safe: String(o.summary_safe ?? ''),
    metadata_safe_json: (o.metadata_safe_json ?? o.metadata_safe ?? null) as Record<string, unknown> | null,
    created_at: String(o.created_at ?? ''),
  }
}

function normalizeActivityRecord(raw: unknown): ActivityRecord {
  const o = asObj(raw)
  return {
    id: String(o.id ?? ''),
    org_id: String(o.org_id ?? ''),
    facility_id: String(o.facility_id ?? ''),
    period_id: String(o.period_id ?? ''),
    record_kind: (o.record_kind as ActivityRecord['record_kind']) ?? 'material_purchase',
    source_type: String(o.source_type ?? (o.document_id ? 'document' : 'manual')),
    document_id: strOrNull(o.document_id),
    source_page: numOrNull(o.source_page),
    source_excerpt: strOrNull(o.source_excerpt),
    issuer: strOrNull(o.issuer),
    doc_type: strOrNull(o.doc_type ?? o.document_type),
    doc_number: strOrNull(o.doc_number ?? o.document_number ?? o.internal_ref),
    line_number: numOrNull(o.line_number),
    voucher_type: strOrNull(o.voucher_type),
    activity_name: String(o.activity_name ?? ''),
    activity_category: strOrNull(o.activity_category),
    fuel_type: strOrNull(o.fuel_type ?? o.fuel_or_material_type),
    material_code: strOrNull(o.material_code ?? o.fuel_or_material_type),
    waste_type: strOrNull(o.waste_type),
    treatment_method: strOrNull(o.treatment_method),
    quantity: (o.quantity as number | string | null) ?? null,
    unit: strOrNull(o.unit ?? o.original_unit),
    normalised_quantity: (o.normalised_quantity as number | string | null) ?? null,
    normalised_unit: strOrNull(o.normalised_unit),
    amount_inr: (o.amount_inr as number | string | null) ?? null,
    review_status: (o.review_status as ActivityRecord['review_status']) ?? 'needs_review',
    duplicate_status: (o.duplicate_status as ActivityRecord['duplicate_status']) ?? 'unique',
    duplicate_of_record_id: strOrNull(o.duplicate_of_record_id),
    linked_consumption_record_id: strOrNull(o.linked_consumption_record_id ?? o.linked_purchase_record_id),
    factor_code: strOrNull(o.factor_code),
    factor_version_tag: strOrNull(o.factor_version_tag),
    calculated_co2e_kg: (o.calculated_co2e_kg as number | string | null) ?? null,
    calculated_co2e_tonnes: (o.calculated_co2e_tonnes as number | string | null) ?? null,
    notes: strOrNull(o.notes),
    version: numOrZero(o.version) || 1,
    created_at: strOrNull(o.created_at) ?? undefined,
    updated_at: strOrNull(o.updated_at) ?? undefined,
  }
}

function serializeRecordPayload(payload: Record<string, unknown>): Record<string, unknown> {
  const out: Record<string, unknown> = { ...payload }
  if ('doc_number' in out && !('document_number' in out)) out.document_number = out.doc_number
  if ('doc_type' in out && !('document_type' in out)) out.document_type = out.doc_type
  if ('unit' in out && !('original_unit' in out)) out.original_unit = out.unit
  if ('fuel_type' in out && !('fuel_or_material_type' in out)) {
    out.fuel_or_material_type = out.fuel_type
  }
  if ('material_code' in out && !('fuel_or_material_type' in out)) {
    out.fuel_or_material_type = out.material_code
  }
  if ('linked_consumption_record_id' in out && !('linked_purchase_record_id' in out)) {
    out.linked_purchase_record_id = out.linked_consumption_record_id
  }
  return out
}

function normalizeRevision(raw: unknown): ActivityRevision {
  const o = asObj(raw)
  return {
    id: String(o.id ?? ''),
    record_id: String(o.record_id ?? ''),
    revision_number: numOrZero(o.revision_number ?? o.revision),
    changed_by_user_id: strOrNull(o.changed_by_user_id),
    changed_by_name: strOrNull(o.changed_by_name),
    change_reason: strOrNull(o.change_reason),
    previous_values_json: asObj(o.previous_values_json ?? o.previous_snapshot_json),
    new_values_json: asObj(o.new_values_json ?? o.new_snapshot_json),
    created_at: String(o.created_at ?? o.changed_at ?? ''),
  }
}

function normalizeLedgerCalculation(raw: unknown): LedgerCalculation {
  const o = asObj(raw)
  const totalT = numOrZero(o.total_tco2e)
  const rawInc = Array.isArray(o.inclusions) ? o.inclusions : []
  const rawExc = Array.isArray(o.exclusions) ? o.exclusions : []
  const rawUnres = Array.isArray(o.unresolved) ? o.unresolved : []
  const rawMissing = Array.isArray(o.missing_factors) ? o.missing_factors : []

  const inclusions: LedgerSourceBreakdownItem[] = rawInc.map((item) => {
    const it = asObj(item)
    const co2eT = numOrZero(it.co2e_tonnes ?? it.emissions_tco2e)
    const co2eKg = it.co2e_kg !== undefined ? numOrZero(it.co2e_kg) : (it.emissions_kg !== undefined ? numOrZero(it.emissions_kg) : co2eT * 1000)
    const share = it.share_pct !== undefined ? numOrZero(it.share_pct) : (totalT > 0 ? (co2eT / totalT) * 100 : 0)
    const scopeVal = Number(it.scope ?? 3)
    return {
      record_id: String(it.record_id ?? ''),
      activity_name: String(it.activity_name ?? it.activity ?? 'Activity'),
      record_kind: (it.record_kind as LedgerSourceBreakdownItem['record_kind']) ?? 'material_purchase',
      scope: (scopeVal === 1 || scopeVal === 2 || scopeVal === 3 ? scopeVal : 3) as 1 | 2 | 3,
      issuer: strOrNull(it.issuer),
      doc_number: strOrNull(it.doc_number ?? it.document_number),
      line_number: numOrNull(it.line_number),
      quantity: numOrNull(it.quantity ?? it.original_quantity),
      unit: strOrNull(it.unit ?? it.original_unit),
      normalised_quantity: numOrNull(it.normalised_quantity),
      normalised_unit: strOrNull(it.normalised_unit),
      factor_code: strOrNull(it.factor_code),
      factor_value: numOrNull(it.factor_value),
      factor_unit: strOrNull(it.factor_unit),
      factor_version_tag: strOrNull(it.factor_version_tag),
      is_illustrative: Boolean(it.is_illustrative),
      co2e_kg: co2eKg,
      co2e_tonnes: co2eT,
      share_pct: share,
      formula: strOrNull(it.formula),
      status: String(it.status ?? 'included'),
    }
  })

  const exclusions = rawExc.map((item) => {
    const it = asObj(item)
    return {
      record_id: String(it.record_id ?? ''),
      activity_name: String(it.activity_name ?? it.activity ?? 'Activity'),
      reason: String(it.reason ?? it.exclusion_reason ?? 'excluded'),
      co2e_tonnes: numOrNull(it.co2e_tonnes ?? it.emissions_tco2e),
    }
  })

  const unresolved = rawUnres.map((item) => {
    const it = asObj(item)
    return {
      record_id: strOrNull(it.record_id) ?? undefined,
      activity_name: strOrNull(it.activity_name ?? it.activity) ?? undefined,
      issue_type: String(it.issue_type ?? it.reason ?? 'issue'),
      message: String(it.message ?? it.detail ?? it.reason ?? 'Needs review'),
    }
  })

  const missingFactors = rawMissing.map((item) => {
    const it = asObj(item)
    return {
      record_id: strOrNull(it.record_id) ?? undefined,
      activity_name: strOrNull(it.activity_name ?? it.activity) ?? undefined,
      reason: strOrNull(it.reason ?? it.message) ?? undefined,
    }
  })

  const conflictCount =
    numOrNull(o.conflict_count) ??
    unresolved.filter((u) => u.issue_type.includes('conflict')).length
  const missingValCount =
    numOrNull(o.missing_value_count) ??
    unresolved.filter((u) => u.issue_type.includes('missing') || u.issue_type.includes('blank')).length

  return {
    snapshot_id: strOrNull(o.snapshot_id),
    org_id: String(o.org_id ?? ''),
    facility_id: String(o.facility_id ?? ''),
    period_id: String(o.period_id ?? ''),
    period_label: strOrNull(o.period_label ?? o.period),
    calculated_at: strOrNull(o.calculated_at) ?? undefined,
    total_tco2e: totalT,
    raw_including_duplicates_tco2e: numOrZero(o.raw_including_duplicates_tco2e ?? totalT),
    excluded_tco2e: numOrZero(o.excluded_tco2e ?? o.duplicate_excluded_tco2e),
    duplicate_correction_tco2e: numOrNull(o.duplicate_correction_tco2e ?? o.duplicate_excluded_tco2e) ?? undefined,
    scope1_tco2e: numOrZero(o.scope1_tco2e),
    scope2_tco2e: numOrZero(o.scope2_tco2e),
    scope3_tco2e: numOrZero(o.scope3_tco2e),
    production_quantity: numOrNull(o.production_quantity ?? o.production_qty),
    production_unit: strOrNull(o.production_unit),
    intensity_per_unit: numOrNull(o.intensity_per_unit),
    is_partial: Boolean(o.is_partial),
    coverage_status: String(o.coverage_status ?? (o.is_partial ? 'partial' : 'complete')),
    active_record_count: numOrNull(o.active_record_count) ?? inclusions.length,
    excluded_record_count: numOrNull(o.excluded_record_count) ?? exclusions.length,
    conflict_count: conflictCount,
    missing_value_count: missingValCount,
    missing_factors: missingFactors,
    unresolved,
    inclusions,
    exclusions,
    factor_versions_used: Array.isArray(o.factor_versions_used)
      ? o.factor_versions_used.map((fv) => {
          if (typeof fv === 'string') return { version_tag: fv }
          const fo = asObj(fv)
          return {
            version_tag: String(fo.version_tag ?? ''),
            code: strOrNull(fo.code) ?? undefined,
            is_illustrative: Boolean(fo.is_illustrative),
            source_citation: strOrNull(fo.source_citation),
          }
        })
      : [],
    is_illustrative: Boolean(o.is_illustrative ?? o.is_demo),
    explanation: strOrNull(o.explanation ?? o.duplicate_delta_explanation),
  }
}

function normalizeDocumentItem(raw: unknown): DocumentItem {
  const o = asObj(raw)
  const rawExt = asObj(o.raw_extraction)
  const rawFields = asObj(rawExt.fields)
  const suggestions: ExtractionSuggestion[] = Array.isArray(o.extracted_suggestions)
    ? (o.extracted_suggestions as ExtractionSuggestion[])
    : Object.keys(rawFields).length > 0
      ? [
          {
            document_id: strOrNull(o.id) ?? undefined,
            issuer: rawFields.issuer as ExtractionSuggestion['issuer'],
            invoice_number: (rawFields.invoice_number ?? rawFields.bill_number) as ExtractionSuggestion['invoice_number'],
            issue_date: rawFields.issue_date as ExtractionSuggestion['issue_date'],
            billing_period: rawFields.billing_period as ExtractionSuggestion['billing_period'],
            consumed_kwh: (rawFields.consumed_kwh ?? rawFields.active_energy_kwh) as ExtractionSuggestion['consumed_kwh'],
            meter_reading_kwh: rawFields.meter_reading_kwh as ExtractionSuggestion['meter_reading_kwh'],
            contract_demand_kva: (rawFields.contract_demand_kva ?? rawFields.maximum_demand_kva) as ExtractionSuggestion['contract_demand_kva'],
            bill_amount_inr: (rawFields.bill_amount_inr ?? rawFields.total_bill_amount_inr) as ExtractionSuggestion['bill_amount_inr'],
            fuel_type: rawFields.fuel_type as ExtractionSuggestion['fuel_type'],
            fuel_quantity: (rawFields.fuel_quantity ?? rawFields.fuel_amount) as ExtractionSuggestion['fuel_quantity'],
            fuel_unit: rawFields.fuel_unit as ExtractionSuggestion['fuel_unit'],
            warnings: Array.isArray(rawExt.missing_data_warnings) ? (rawExt.missing_data_warnings as string[]) : [],
          },
        ]
      : []

  const warnings = Array.isArray(o.warnings)
    ? (o.warnings as string[])
    : Array.isArray(rawExt.missing_data_warnings)
      ? (rawExt.missing_data_warnings as string[])
      : Array.isArray(rawExt.notes)
        ? (rawExt.notes as string[])
        : []

  return {
    id: String(o.id ?? ''),
    org_id: String(o.org_id ?? ''),
    facility_id: String(o.facility_id ?? ''),
    period_id: strOrNull(o.period_id),
    original_filename: String(o.original_filename ?? 'document'),
    mime_type: String(o.mime_type ?? 'application/octet-stream'),
    size_bytes: numOrZero(o.size_bytes ?? o.file_size_bytes),
    page_count: numOrNull(o.page_count),
    storage_status: String(o.storage_status ?? 'stored'),
    extraction_status: String(o.extraction_status ?? 'uploaded'),
    extraction_source: strOrNull(
      o.extraction_source ?? rawExt.extraction_source ?? o.extraction_provider
    ),
    consent_mode: (strOrNull(o.consent_mode) as ConsentMode | null) ?? null,
    redacted_text_snippet: strOrNull(o.redacted_text_snippet ?? o.extracted_text_redacted),
    extracted_suggestions: suggestions,
    warnings,
    created_at: String(o.created_at ?? ''),
    updated_at: strOrNull(o.updated_at) ?? undefined,
  }
}

function normalizeUpgradeOption(raw: unknown): UpgradeOption {
  const o = asObj(raw)
  const deps = Array.isArray(o.depends_on) ? (o.depends_on as string[]) : []
  return {
    id: String(o.id ?? ''),
    org_id: strOrNull(o.org_id),
    facility_id: strOrNull(o.facility_id),
    title: String(o.title ?? o.name ?? ''),
    category: strOrNull(o.category),
    description: strOrNull(o.description),
    upfront_cost_inr: (o.upfront_cost_inr as number | string) ?? 0,
    monthly_kwh_saved: (o.monthly_kwh_saved as number | string) ?? 0,
    extra_annual_cost_inr: (o.extra_annual_cost_inr ?? o.annual_extra_cost_inr ?? 0) as number | string,
    lifetime_years: numOrZero(o.lifetime_years) || 10,
    depends_on_id: strOrNull(o.depends_on_id) ?? deps[0] ?? null,
    mutually_exclusive_group: strOrNull(o.mutually_exclusive_group),
    overlap_group: strOrNull(o.overlap_group),
    evidence_source: strOrNull(o.evidence_source),
    is_demo: Boolean(o.is_demo),
    version: numOrNull(o.version) ?? undefined,
    created_at: strOrNull(o.created_at) ?? undefined,
  }
}

function normalizeEvaluatedOption(raw: unknown): EvaluatedUpgradeOption {
  const o = asObj(raw)
  const optSource = o.option ? o.option : o
  const option = normalizeUpgradeOption(optSource)
  return {
    option,
    annual_kwh_avoided: numOrZero(o.annual_kwh_avoided),
    annual_gross_savings_inr: numOrZero(o.annual_gross_savings_inr),
    annual_net_savings_inr: numOrZero(o.annual_net_savings_inr),
    simple_payback_months: numOrNull(o.simple_payback_months),
    payback_note: strOrNull(o.payback_note ?? o.payback_reason),
    annual_avoided_tco2e: numOrZero(o.annual_avoided_tco2e),
    simple_annual_return_pct: numOrNull(o.simple_annual_return_pct),
    npv_inr: numOrNull(o.npv_inr),
    irr_pct: numOrNull(o.irr_pct),
    irr_status: String(o.irr_status ?? (numOrNull(o.irr_pct) !== null ? 'computed' : 'undefined')),
    irr_note: strOrNull(o.irr_note ?? o.irr_reason),
    eligible: Boolean(o.eligible),
    exclusion_reason: strOrNull(o.exclusion_reason),
    rank: numOrNull(o.rank),
    explanation_en: strOrNull(o.explanation_en),
    explanation_hi: strOrNull(o.explanation_hi),
  }
}

function normalizeScenario(raw: unknown): SavedScenario {
  const o = asObj(raw)
  return {
    id: String(o.id ?? ''),
    org_id: String(o.org_id ?? ''),
    facility_id: strOrNull(o.facility_id),
    name: String(o.name ?? ''),
    description: strOrNull(o.description),
    parameters_json: asObj(o.parameters_json ?? o.params),
    results_json: (o.results_json ?? o.result_summary ?? null) as Record<string, unknown> | null,
    is_projected: o.is_projected !== undefined ? Boolean(o.is_projected) : true,
    version: numOrZero(o.version) || 1,
    created_at: String(o.created_at ?? ''),
    updated_at: strOrNull(o.updated_at) ?? undefined,
  }
}

function normalizeImplementationReading(raw: unknown, fallbackId: string): ImplementationReading {
  const o = asObj(raw)
  return {
    id: String(o.id ?? fallbackId),
    implementation_id: String(o.implementation_id ?? ''),
    period_label: String(o.period_label ?? ''),
    measured_kwh_saved: (o.measured_kwh_saved as number | string | null) ?? null,
    measured_cost_savings_inr: (o.measured_cost_savings_inr ?? o.measured_savings_inr ?? null) as number | string | null,
    measured_tco2e_avoided: (o.measured_tco2e_avoided ?? o.measured_tco2e_saved ?? null) as number | string | null,
    notes: strOrNull(o.notes),
    recorded_at: String(o.recorded_at ?? o.reading_date ?? ''),
  }
}

function normalizeImplementation(raw: unknown): ImplementationItem {
  const o = asObj(raw)
  const rawReadings = Array.isArray(o.readings)
    ? o.readings
    : Array.isArray(o.actual_readings)
      ? o.actual_readings
      : []
  return {
    id: String(o.id ?? ''),
    org_id: String(o.org_id ?? ''),
    facility_id: strOrNull(o.facility_id),
    upgrade_option_id: strOrNull(o.upgrade_option_id),
    title: String(o.title ?? ''),
    status: String(o.status ?? 'planned'),
    start_date: strOrNull(o.start_date),
    target_completion_date: strOrNull(o.target_completion_date),
    projected_annual_savings_inr: (o.projected_annual_savings_inr ?? o.expected_annual_savings_inr ?? null) as number | string | null,
    projected_annual_avoided_tco2e: (o.projected_annual_avoided_tco2e ?? null) as number | string | null,
    notes: strOrNull(o.notes),
    readings: rawReadings.map((r, idx) => normalizeImplementationReading(r, `${String(o.id ?? 'impl')}-r${idx}`)),
    version: numOrZero(o.version) || 1,
    created_at: strOrNull(o.created_at) ?? undefined,
  }
}

function normalizeBuyerPayload(raw: unknown): BuyerReportPayload | null {
  if (!raw || typeof raw !== 'object') return null
  const o = asObj(raw)
  return {
    facility_label: String(o.facility_label ?? ''),
    period_label: String(o.period_label ?? ''),
    coverage_status: String(o.coverage_status ?? 'partial'),
    is_partial: Boolean(o.is_partial),
    scope1_tco2e: numOrZero(o.scope1_tco2e),
    scope2_tco2e: numOrZero(o.scope2_tco2e),
    scope3_tco2e: numOrZero(o.scope3_tco2e),
    total_tco2e: numOrZero(o.total_tco2e),
    intensity_per_unit: numOrNull(o.intensity_per_unit),
    production_unit: strOrNull(o.production_unit),
    methodology: String(o.methodology ?? ''),
    factor_versions: normalizeFactorLabels(o.factor_versions),
    exclusion_count: numOrZero(o.exclusion_count),
    inclusions_summary: formatSummaryText(o.inclusions_summary),
    exclusions_summary: formatSummaryText(o.exclusions_summary),
    approval_date: strOrNull(o.approval_date),
    report_revision: numOrZero(o.report_revision) || 1,
    boundary_note: strOrNull(o.boundary_note),
    is_demo: Boolean(o.is_demo),
    disclaimer: String(o.disclaimer ?? 'Illustrative/supplier-reported estimate; not regulatory compliance or external assurance.'),
  }
}

function normalizeReport(raw: unknown): Report {
  const o = asObj(raw)
  return {
    id: String(o.id ?? o.report_id ?? ''),
    org_id: String(o.org_id ?? ''),
    facility_id: String(o.facility_id ?? ''),
    period_id: String(o.period_id ?? ''),
    title: String(o.title ?? (o.payload ? asObj(o.payload).facility_label : '') ?? 'Report'),
    report_type: (o.report_type as Report['report_type']) ?? 'buyer_report',
    status: (o.status as ReportStatus) ?? 'draft',
    current_revision: numOrZero(o.current_revision ?? o.report_revision) || 1,
    calculation_snapshot_id: strOrNull(o.calculation_snapshot_id),
    boundary_note: strOrNull(o.boundary_note),
    superseded_by_report_id: strOrNull(o.superseded_by_report_id),
    approved_by_user_id: strOrNull(o.approved_by_user_id),
    approved_at: strOrNull(o.approved_at ?? o.granted_at),
    shared_at: strOrNull(o.shared_at ?? o.granted_at),
    withdrawn_at: strOrNull(o.withdrawn_at),
    buyer_payload: normalizeBuyerPayload(o.buyer_payload ?? o.buyer_preview ?? o.payload),
    internal_payload: (o.internal_payload ?? null) as Record<string, unknown> | null,
    blocking_issues: Array.isArray(o.blocking_issues) ? (o.blocking_issues as string[]) : undefined,
    version: numOrZero(o.version) || 1,
    created_at: strOrNull(o.created_at ?? o.granted_at) ?? undefined,
    updated_at: strOrNull(o.updated_at) ?? undefined,
  }
}

function normalizeProviderDetail(name: string, raw: unknown): ProviderDetailStatus {
  const o = asObj(raw)
  const rawState = String(o.state ?? o.status ?? 'manual_mode') as AIProviderHealthState
  return {
    name: String(o.name ?? o.provider ?? name),
    model: strOrNull(o.model),
    base_url: strOrNull(o.base_url),
    configured: Boolean(o.configured),
    state: rawState,
    supports_vision: o.supports_vision !== undefined ? Boolean(o.supports_vision) : undefined,
    last_success_at: strOrNull(o.last_success_at),
    last_error_code: strOrNull(o.last_error_code),
    cooldown_until: strOrNull(o.cooldown_until),
  }
}

function normalizeAIStatus(raw: unknown): AIStatusResponse {
  const o = asObj(raw)
  const providersObj = asObj(o.providers)
  const amdRaw = providersObj.amd_tokenlab ?? o.amd_tokenlab
  const gemRaw = providersObj.gemini ?? o.gemini
  const amd = amdRaw ? normalizeProviderDetail('amd_tokenlab', amdRaw) : undefined
  const gemini = gemRaw ? normalizeProviderDetail('gemini', gemRaw) : undefined
  return {
    status: String(o.status ?? 'manual_mode'),
    mode: strOrNull(o.mode) ?? String(o.status ?? 'manual_mode'),
    last_provider_used: strOrNull(o.last_provider_used),
    last_success_at: strOrNull(o.last_success_at),
    last_error_code: strOrNull(o.last_error_code),
    amd_tokenlab: amd,
    gemini,
    providers: amd || gemini ? { amd_tokenlab: amd, gemini } : undefined,
    chat_model: strOrNull(o.chat_model) ?? amd?.model ?? gemini?.model ?? null,
    pareto_ai: strOrNull(o.pareto_ai),
    circular_ai: strOrNull(o.circular_ai),
    supports_vision: Boolean(amd?.supports_vision || gemini?.supports_vision),
    zero_model_calls: true,
  }
}

function normalizeForecastResult(raw: unknown): ForecastResult {
  const o = asObj(raw)
  const histWrap = asObj(o.history)
  const fcWrap = asObj(o.forecast)
  const rawHist = Array.isArray(o.history)
    ? o.history
    : Array.isArray(fcWrap.history)
      ? fcWrap.history
      : Array.isArray(histWrap.history)
        ? histWrap.history
        : []
  const rawForecast = Array.isArray(o.forecast)
    ? o.forecast
    : Array.isArray(fcWrap.forecast)
      ? fcWrap.forecast
      : []

  const toPoint = (p: unknown, projected: boolean): MonthlyTrendPoint => {
    const po = asObj(p)
    const label = String(po.period_label ?? po.period ?? po.month_key ?? '')
    return {
      period_id: strOrNull(po.period_id),
      period_label: label,
      month_key: String(po.month_key ?? label),
      total_tco2e: numOrZero(po.total_tco2e ?? po.projected_tco2e ?? po.value),
      scope1_tco2e: numOrZero(po.scope1_tco2e),
      scope2_tco2e: numOrZero(po.scope2_tco2e),
      scope3_tco2e: numOrZero(po.scope3_tco2e),
      production_quantity: numOrNull(po.production_quantity ?? po.production_qty),
      production_unit: strOrNull(po.production_unit),
      intensity_per_unit: numOrNull(po.intensity_per_unit),
      is_partial: Boolean(po.is_partial),
      is_projected: projected || Boolean(po.is_projected) || po.data_status === 'projected',
    }
  }

  const missingMonths = Array.isArray(o.missing_months)
    ? (o.missing_months as string[])
    : Array.isArray(fcWrap.missing_months)
      ? (fcWrap.missing_months as string[])
      : Array.isArray(histWrap.missing_months)
        ? (histWrap.missing_months as string[])
        : []

  const sufficient = Boolean(o.has_sufficient_history ?? fcWrap.sufficient_history)
  const rawDecomp = o.decomposition ?? fcWrap.decomposition
  let decomposition: ForecastResult['decomposition'] = null
  if (rawDecomp && typeof rawDecomp === 'object') {
    const d = asObj(rawDecomp)
    decomposition = {
      from_period: String(d.from_period ?? ''),
      to_period: String(d.to_period ?? ''),
      previous_tco2e: numOrZero(d.previous_tco2e),
      current_tco2e: numOrZero(d.current_tco2e),
      total_change_tco2e: numOrZero(d.total_change_tco2e ?? d.total_delta_tco2e),
      consumption_change_tco2e: numOrZero(d.consumption_change_tco2e ?? d.total_consumption_change_tco2e),
      factor_update_tco2e: numOrZero(d.factor_update_tco2e ?? d.factor_update_change_tco2e ?? d.total_factor_update_change_tco2e),
      bridge_reconciles: d.bridge_reconciles !== undefined ? Boolean(d.bridge_reconciles) : undefined,
      notes: strOrNull(d.notes),
    }
  }

  return {
    facility_id: String(o.facility_id ?? ''),
    history_months_count: numOrZero(
      o.history_months_count ?? fcWrap.history_months ?? histWrap.month_count ?? rawHist.length
    ),
    has_sufficient_history: sufficient,
    has_seasonality: Boolean(o.has_seasonality ?? fcWrap.seasonality_modeled),
    status_label: String(
      o.status_label ?? fcWrap.status ?? (sufficient ? 'ready' : 'insufficient_history')
    ),
    message: String(o.message ?? fcWrap.explanation ?? ''),
    horizon_months: numOrZero(o.horizon_months ?? fcWrap.horizon_months) || 6,
    missing_months: missingMonths,
    history: rawHist.map((p) => toPoint(p, false)),
    forecast: rawForecast.map((p) => toPoint(p, true)),
    decomposition,
    method: strOrNull(o.method ?? fcWrap.method_used),
    is_projected: true,
  }
}

// ============================================================
// Auth & Context (/api/auth/*)
// ============================================================

export function signup(
  payload: {
    email: string
    password: string
    full_name: string
    org_name: string
    industry?: string
    state?: string
    facility_name?: string
    preferred_language?: Language
  },
  opts?: RequestOptions
): Promise<AuthContext> {
  return request<AuthContext>('/auth/signup', { method: 'POST', body: payload, ...opts })
}

export function login(
  payload: { email: string; password: string },
  opts?: RequestOptions
): Promise<AuthContext> {
  return request<AuthContext>('/auth/login', { method: 'POST', body: payload, ...opts })
}

export function logout(opts?: RequestOptions): Promise<void> {
  return request<void>('/auth/logout', { method: 'POST', ...opts })
}

export function getMe(opts?: RequestOptions): Promise<AuthContext> {
  return request<AuthContext>('/auth/me', opts)
}

export function updatePreferences(
  payload: { preferred_language: Language },
  opts?: RequestOptions
): Promise<AuthContext> {
  return request<AuthContext>('/auth/preferences', { method: 'PATCH', body: payload, ...opts })
}

export function switchContext(
  payload: { org_id: string; facility_id?: string | null },
  opts?: RequestOptions
): Promise<AuthContext> {
  return request<AuthContext>('/auth/switch-context', { method: 'POST', body: payload, ...opts })
}

export function enterDemoWorkspace(opts?: RequestOptions): Promise<AuthContext> {
  return request<AuthContext>('/auth/demo/enter', { method: 'POST', ...opts })
}

export function resetDemoWorkspace(opts?: RequestOptions): Promise<AuthContext> {
  return request<AuthContext>('/auth/demo/reset', { method: 'POST', ...opts })
}

// ============================================================
// Organisations, Facilities, Periods, Team, Buyers (/api/orgs/*)
// ============================================================

export function getCurrentOrg(opts?: RequestOptions): Promise<Organisation> {
  return request<Organisation>('/orgs/current', opts)
}

export function updateCurrentOrg(
  payload: Partial<
    Pick<
      Organisation,
      | 'name'
      | 'industry'
      | 'state'
      | 'currency'
      | 'electricity_tariff_inr'
      | 'available_budget_inr'
      | 'onboarding_completed'
    >
  > & { version: number },
  opts?: RequestOptions
): Promise<Organisation> {
  return request<Organisation>('/orgs/current', { method: 'PATCH', body: payload, ...opts })
}

export function listFacilities(opts?: RequestOptions): Promise<Facility[]> {
  return request<Facility[]>('/orgs/facilities', opts)
}

export function createFacility(
  payload: {
    name: string
    code?: string
    state: string
    industry: string
    grid_region?: string
  },
  opts?: RequestOptions
): Promise<Facility> {
  return request<Facility>('/orgs/facilities', { method: 'POST', body: payload, ...opts })
}

export function updateFacility(
  facilityId: string,
  payload: Partial<Pick<Facility, 'name' | 'code' | 'state' | 'industry' | 'grid_region' | 'active'>> & {
    version: number
  },
  opts?: RequestOptions
): Promise<Facility> {
  return request<Facility>(`/orgs/facilities/${encodeURIComponent(facilityId)}`, {
    method: 'PATCH',
    body: payload,
    ...opts,
  })
}

export function listPeriods(facilityId?: string, opts?: RequestOptions): Promise<ReportingPeriod[]> {
  return request<ReportingPeriod[]>(`/orgs/periods${buildQuery({ facility_id: facilityId })}`, opts)
}

export function createPeriod(
  payload: {
    facility_id: string
    label: string
    start_date: string
    end_date: string
    production_quantity?: number | null
    production_unit?: string | null
  },
  opts?: RequestOptions
): Promise<ReportingPeriod> {
  return request<ReportingPeriod>('/orgs/periods', { method: 'POST', body: payload, ...opts })
}

export function updatePeriod(
  periodId: string,
  payload: Partial<
    Pick<ReportingPeriod, 'label' | 'start_date' | 'end_date' | 'production_quantity' | 'production_unit' | 'status'>
  > & { version: number },
  opts?: RequestOptions
): Promise<ReportingPeriod> {
  return request<ReportingPeriod>(`/orgs/periods/${encodeURIComponent(periodId)}`, {
    method: 'PATCH',
    body: payload,
    ...opts,
  })
}

export function listMembers(opts?: RequestOptions): Promise<Member[]> {
  return request<Member[]>('/orgs/members', opts)
}

export function updateMember(
  memberId: string,
  payload: { role?: Role; facility_scope?: string[] | null; status?: string },
  opts?: RequestOptions
): Promise<Member> {
  return request<Member>(`/orgs/members/${encodeURIComponent(memberId)}`, {
    method: 'PATCH',
    body: payload,
    ...opts,
  })
}

export async function listInvitations(opts?: RequestOptions): Promise<Invitation[]> {
  const data = await request<unknown[]>('/orgs/invitations', opts)
  return Array.isArray(data) ? data.map(normalizeInvitation) : []
}

export async function createInvitation(
  payload: {
    email?: string | null
    role: Role
    facility_scope?: string[] | null
    expires_in_hours?: number
  },
  opts?: RequestOptions
): Promise<Invitation> {
  const body = {
    email_hint: payload.email ?? null,
    email: payload.email ?? null,
    role: payload.role,
    facility_ids: payload.facility_scope ?? null,
    facility_scope: payload.facility_scope ?? null,
    expires_hours: payload.expires_in_hours ?? 72,
    expires_in_hours: payload.expires_in_hours ?? 72,
  }
  const data = await request<unknown>('/orgs/invitations', { method: 'POST', body, ...opts })
  return normalizeInvitation(data)
}

export function deleteInvitation(invitationId: string, opts?: RequestOptions): Promise<void> {
  return request<void>(`/orgs/invitations/${encodeURIComponent(invitationId)}`, {
    method: 'DELETE',
    ...opts,
  })
}

export async function acceptInvitation(
  payload: { token: string },
  opts?: RequestOptions
): Promise<AuthContext> {
  const res = await request<unknown>('/orgs/invitations/accept', { method: 'POST', body: payload, ...opts })
  const obj = asObj(res)
  if (obj.user && obj.orgs) {
    return res as AuthContext
  }
  return getMe(opts)
}

export async function listBuyerRelationships(opts?: RequestOptions): Promise<BuyerRelationship[]> {
  const data = await request<unknown[]>('/orgs/buyer-relationships', opts)
  return Array.isArray(data) ? data.map(normalizeBuyerRelationship) : []
}

export async function createBuyerRelationship(
  payload: { buyer_name: string; buyer_email?: string | null },
  opts?: RequestOptions
): Promise<BuyerRelationship> {
  const body = {
    buyer_label: payload.buyer_name,
    buyer_name: payload.buyer_name,
    contact_note: payload.buyer_email ?? null,
  }
  const data = await request<unknown>('/orgs/buyer-relationships', {
    method: 'POST',
    body,
    ...opts,
  })
  return normalizeBuyerRelationship(data)
}

export async function updateBuyerRelationship(
  relationshipId: string,
  payload: { status: string },
  opts?: RequestOptions
): Promise<BuyerRelationship> {
  const mappedStatus = payload.status === 'active' ? 'approved' : payload.status
  const data = await request<unknown>(`/orgs/buyer-relationships/${encodeURIComponent(relationshipId)}`, {
    method: 'PATCH',
    body: { status: mappedStatus },
    ...opts,
  })
  return normalizeBuyerRelationship(data)
}

export async function listAuditEvents(
  params?: { limit?: number; entity_type?: string },
  opts?: RequestOptions
): Promise<AuditEvent[]> {
  const data = await request<unknown[]>(`/orgs/audit-events${buildQuery(params || {})}`, opts)
  return Array.isArray(data) ? data.map(normalizeAuditEvent) : []
}

export function listPilotMetrics(
  params?: { facility_id?: string; period_id?: string },
  opts?: RequestOptions
): Promise<PilotMetric[]> {
  return request<PilotMetric[]>(`/orgs/pilot-metrics${buildQuery(params || {})}`, opts)
}

export function createPilotMetric(
  payload: {
    facility_id?: string | null
    period_id?: string | null
    preparation_minutes?: number | null
    unresolved_differences_count?: number | null
    buyer_followup_questions_count?: number | null
    notes?: string | null
  },
  opts?: RequestOptions
): Promise<PilotMetric> {
  return request<PilotMetric>('/orgs/pilot-metrics', { method: 'POST', body: payload, ...opts })
}

// ============================================================
// Ledger & Tally (/api/ledger/*)
// ============================================================

export async function listLedgerRecords(
  params?: {
    facility_id?: string
    period_id?: string
    record_kind?: string
    review_status?: string
    duplicate_status?: string
    search?: string
  },
  opts?: RequestOptions
): Promise<ActivityRecord[]> {
  const data = await request<unknown[]>(`/ledger/records${buildQuery(params || {})}`, opts)
  return Array.isArray(data) ? data.map(normalizeActivityRecord) : []
}

export async function createLedgerRecord(
  payload: Partial<ActivityRecord> & {
    facility_id: string
    period_id: string
    record_kind: ActivityRecord['record_kind']
    activity_name: string
  },
  opts?: RequestOptions
): Promise<ActivityRecord> {
  const data = await request<unknown>('/ledger/records', {
    method: 'POST',
    body: serializeRecordPayload(payload as Record<string, unknown>),
    ...opts,
  })
  return normalizeActivityRecord(data)
}

export async function getLedgerRecord(recordId: string, opts?: RequestOptions): Promise<ActivityRecord> {
  const data = await request<unknown>(`/ledger/records/${encodeURIComponent(recordId)}`, opts)
  return normalizeActivityRecord(data)
}

export async function updateLedgerRecord(
  recordId: string,
  payload: Partial<ActivityRecord> & { version: number; change_reason?: string },
  opts?: RequestOptions
): Promise<ActivityRecord> {
  const data = await request<unknown>(`/ledger/records/${encodeURIComponent(recordId)}`, {
    method: 'PATCH',
    body: serializeRecordPayload(payload as Record<string, unknown>),
    ...opts,
  })
  return normalizeActivityRecord(data)
}

export function deleteLedgerRecord(recordId: string, opts?: RequestOptions): Promise<void> {
  return request<void>(`/ledger/records/${encodeURIComponent(recordId)}`, {
    method: 'DELETE',
    ...opts,
  })
}

export async function resolveLedgerRecord(
  recordId: string,
  payload: DuplicateResolution & Record<string, unknown>,
  opts?: RequestOptions
): Promise<ActivityRecord> {
  const rawRes = String(payload.resolution ?? '')
  const mappedRes =
    rawRes === 'exclude_duplicate'
      ? 'exclude_duplicate'
      : rawRes === 'keep_both' || rawRes === 'mark_unique'
        ? 'keep_unique'
        : rawRes === 'resolve_conflict'
          ? 'resolve_conflict_keep_current'
          : rawRes === 'link_consumption'
            ? 'link_consumption_to_purchase'
            : rawRes
  const body = {
    ...payload,
    resolution: mappedRes,
    version: payload.version ?? payload.expected_version,
    linked_purchase_record_id: payload.linked_purchase_record_id ?? payload.target_record_id,
    note: payload.note ?? payload.reason,
  }
  const data = await request<unknown>(`/ledger/records/${encodeURIComponent(recordId)}/resolve`, {
    method: 'POST',
    body,
    ...opts,
  })
  return normalizeActivityRecord(data)
}

export async function getRecordRevisions(recordId: string, opts?: RequestOptions): Promise<ActivityRevision[]> {
  const data = await request<unknown[]>(`/ledger/records/${encodeURIComponent(recordId)}/revisions`, opts)
  return Array.isArray(data) ? data.map(normalizeRevision) : []
}

export async function calculateLedger(
  params: { facility_id: string; period_id: string },
  opts?: RequestOptions
): Promise<LedgerCalculation> {
  const data = await request<unknown>(`/ledger/calculate${buildQuery(params)}`, opts)
  return normalizeLedgerCalculation(data)
}

export async function getRecordDrilldown(recordId: string, opts?: RequestOptions): Promise<RecordLineage> {
  const data = await request<unknown>(`/ledger/drilldown/${encodeURIComponent(recordId)}`, opts)
  const o = asObj(data)
  const rec = normalizeActivityRecord(o.record)
  const srcDoc = o.source_document ? asObj(o.source_document) : null
  const lineageArr = Array.isArray(o.calculation_lineage) ? o.calculation_lineage : []
  const firstLin = lineageArr.length > 0 ? asObj(lineageArr[0]) : null
  const incArr = Array.isArray(o.inclusions) ? o.inclusions : []
  const firstInc = incArr.length > 0 ? asObj(incArr[0]) : null
  const factorVal = firstInc?.factor_value ?? firstLin?.factor_value

  return {
    record: rec,
    document: srcDoc
      ? {
          id: String(srcDoc.id ?? ''),
          filename: String(srcDoc.original_filename ?? srcDoc.filename ?? 'document'),
          document_type: String(srcDoc.mime_type ?? srcDoc.document_type ?? 'document'),
          source_page: numOrNull(srcDoc.source_page),
          source_excerpt: strOrNull(srcDoc.source_excerpt),
        }
      : null,
    conversion:
      firstLin || rec.normalised_quantity !== null
        ? {
            original_quantity: (firstLin?.original_quantity ?? rec.quantity) as number | string | null,
            original_unit: strOrNull(firstLin?.original_unit ?? rec.unit),
            normalised_quantity: (firstLin?.normalised_quantity ?? rec.normalised_quantity) as number | string | null,
            normalised_unit: strOrNull(firstLin?.normalised_unit ?? rec.normalised_unit),
            conversion_factor: strOrNull(firstLin?.conversion_factor),
          }
        : null,
    factor:
      factorVal !== undefined && factorVal !== null
        ? {
            code: String(firstInc?.factor_code ?? firstLin?.factor_code ?? rec.factor_code ?? ''),
            activity: String(firstInc?.activity ?? rec.activity_name),
            scope: (Number(firstInc?.scope ?? 3) as 1 | 2 | 3),
            category: String(firstInc?.category ?? rec.record_kind),
            geography: String(firstInc?.geography ?? 'IN'),
            unit: String(firstInc?.factor_unit ?? firstLin?.factor_unit ?? ''),
            year: numOrNull(firstInc?.factor_year),
            value: String(factorVal),
            ghg_basis: String(firstInc?.ghg_basis ?? 'CO2e'),
            version_tag: String(firstInc?.factor_version_tag ?? firstLin?.factor_version_tag ?? rec.factor_version_tag ?? ''),
            is_illustrative: Boolean(firstInc?.is_illustrative ?? firstLin?.is_illustrative),
            review_status: 'reference',
            source_citation: strOrNull(firstInc?.source_citation),
          }
        : null,
    formula: strOrNull(firstInc?.formula ?? firstLin?.formula),
    co2e_kg: (firstInc?.emissions_kg ?? firstLin?.emissions_kg ?? rec.calculated_co2e_kg ?? null) as number | string | null,
    co2e_tonnes: (firstInc?.emissions_tco2e ?? firstLin?.emissions_tco2e ?? rec.calculated_co2e_tonnes ?? null) as number | string | null,
    linked_reports: Array.isArray(o.linked_reports)
      ? o.linked_reports.map((rp) => {
          const rpo = asObj(rp)
          return {
            report_id: String(rpo.report_id ?? rpo.id ?? ''),
            title: String(rpo.title ?? ''),
            status: (rpo.status as ReportStatus) ?? 'draft',
            revision: numOrZero(rpo.revision ?? rpo.current_revision) || 1,
          }
        })
      : [],
    revisions: Array.isArray(o.revisions) ? o.revisions.map(normalizeRevision) : [],
  }
}

export async function previewCsvImport(
  file: File,
  mode: 'csv_ledger' | 'csv_stage',
  facilityId: string,
  periodId: string,
  opts?: RequestOptions
): Promise<CsvImportPreview> {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('mode', mode)
  formData.append('facility_id', facilityId)
  formData.append('period_id', periodId)
  const data = await request<unknown>('/ledger/import/csv/preview', {
    method: 'POST',
    body: formData,
    isFormData: true,
    ...opts,
  })
  const o = asObj(data)
  if (Array.isArray(o.rows) && typeof o.total_rows === 'number') {
    return data as CsvImportPreview
  }
  const rawRows = Array.isArray(o.rows) ? o.rows : []
  const dupCheck = asObj(o.duplicate_check)
  const dupResults = Array.isArray(dupCheck.results) ? dupCheck.results : []
  const globalErrors = Array.isArray(o.errors) ? o.errors : []
  const globalWarnings = Array.isArray(o.warnings) ? (o.warnings as string[]) : []
  const summary = asObj(o.summary)

  const rows: CsvImportRowPreview[] = rawRows.map((row, idx) => {
    const ro = asObj(row)
    const dr = asObj(dupResults[idx])
    const rowErrs = Array.isArray(ro.errors) ? (ro.errors as string[]) : []
    const dupStatus = String(dr.duplicate_status ?? 'unique')
    const status =
      rowErrs.length > 0
        ? 'error'
        : ro.quantity === null || ro.quantity === undefined || ro.quantity === ''
          ? ro.amount_inr !== null && ro.amount_inr !== undefined
            ? 'needs_physical_quantity'
            : 'ready'
          : dupStatus === 'exact_duplicate'
            ? 'duplicate'
            : dupStatus === 'conflict'
              ? 'conflict'
              : 'ready'
    const rawMap: Record<string, string> = {}
    for (const [k, v] of Object.entries(ro)) {
      rawMap[k] = v === null || v === undefined ? '' : String(v)
    }
    return {
      row_number: numOrZero(ro.row_number) || idx + 1,
      status,
      raw: rawMap,
      parsed: ro,
      duplicate_of_record_id: strOrNull(dr.matched_record_id),
      errors: rowErrs,
      warnings: Array.isArray(ro.warnings) ? (ro.warnings as string[]) : globalWarnings.length > 0 && idx === 0 ? globalWarnings : [],
    }
  })

  return {
    mode: (String(o.format_type ?? mode) as 'csv_ledger' | 'csv_stage'),
    total_rows: numOrZero(summary.total_rows) || rows.length,
    ready_count: rows.filter((r) => r.status === 'ready').length,
    duplicate_count: numOrZero(dupCheck.exact_duplicate_count) || rows.filter((r) => r.status === 'duplicate').length,
    conflict_count: numOrZero(dupCheck.conflict_count) || rows.filter((r) => r.status === 'conflict').length,
    error_count: numOrZero(summary.error_rows) || globalErrors.length || rows.filter((r) => r.status === 'error').length,
    missing_quantity_count: rows.filter((r) => r.status === 'needs_physical_quantity').length,
    rows,
  }
}

export function commitCsvImport(
  payload: {
    mode: 'csv_ledger' | 'csv_stage'
    facility_id: string
    period_id: string
    filename?: string
    rows: Array<Record<string, unknown>>
  },
  opts?: RequestOptions
): Promise<{ imported_count: number; skipped_count: number; duplicate_count: number; conflict_count?: number }> {
  return request('/ledger/import/csv/commit', { method: 'POST', body: payload, ...opts })
}

export async function fetchLedgerCsvExport(
  params: { facility_id?: string; period_id?: string },
  opts?: RequestOptions
): Promise<Blob> {
  const response = await fetch(`${API_BASE_URL}/ledger/export/csv${buildQuery(params)}`, {
    method: 'GET',
    credentials: 'include',
    signal: opts?.signal,
    headers: opts?.headers,
  })
  if (!response.ok) throw await parseErrorResponse(response)
  return response.blob()
}

export async function previewTallyImport(
  file: File,
  params: {
    facility_id: string
    period_id: string
    mapping_json?: Record<string, string>
  },
  opts?: RequestOptions
): Promise<TallyPreview> {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('facility_id', params.facility_id)
  formData.append('period_id', params.period_id)
  if (params.mapping_json) {
    formData.append('mapping_json', JSON.stringify(params.mapping_json))
  }
  const data = await request<unknown>('/ledger/import/tally/preview', {
    method: 'POST',
    body: formData,
    isFormData: true,
    ...opts,
  })
  const o = asObj(data)
  const summary = asObj(o.summary)
  const rawRows = Array.isArray(o.rows) ? o.rows : []
  const rows: TallyVoucherRow[] = rawRows.map((row, idx) => {
    const ro = asObj(row)
    const msgs = Array.isArray(ro.messages) ? (ro.messages as string[]) : []
    const rowStatus = String(ro.row_status ?? ro.status ?? 'ready')
    return {
      row_number: numOrZero(ro.row_number) || idx + 1,
      voucher_number: strOrNull(ro.voucher_number ?? ro.document_number),
      voucher_type: String(ro.voucher_type ?? 'normal'),
      date: strOrNull(ro.date ?? ro.voucher_date),
      period_label: strOrNull(ro.period_label ?? ro.period),
      issuer: strOrNull(ro.issuer),
      line_number: numOrNull(ro.line_number),
      item_name: String(ro.item_name ?? ro.description ?? 'Line item'),
      record_kind: (strOrNull(ro.record_kind ?? ro.activity_kind) as TallyVoucherRow['record_kind']) ?? null,
      physical_quantity: numOrNull(ro.physical_quantity ?? ro.normalised_quantity ?? ro.quantity_raw),
      physical_unit: strOrNull(ro.physical_unit ?? ro.normalised_unit ?? ro.unit_raw),
      amount_inr: numOrNull(ro.amount_inr),
      status: rowStatus,
      warnings: Array.isArray(ro.warnings) ? (ro.warnings as string[]) : rowStatus === 'error' ? [] : msgs,
      errors: Array.isArray(ro.errors) ? (ro.errors as string[]) : rowStatus === 'error' ? msgs : [],
      ...(ro as Record<string, unknown>),
    } as TallyVoucherRow
  })

  return {
    source_format: String(o.source_format ?? 'tallyprime_xml'),
    total_rows: numOrZero(o.total_rows ?? summary.total_rows) || rows.length,
    ready: numOrZero(o.ready ?? summary.ready),
    duplicates: numOrZero(o.duplicates ?? summary.duplicates),
    conflicts: numOrZero(o.conflicts ?? summary.conflicts),
    missing_quantity: numOrZero(o.missing_quantity ?? summary.missing_quantity),
    credit_notes: numOrZero(o.credit_notes ?? summary.credit_notes),
    errors: numOrZero(o.errors ?? summary.errors),
    detected_columns: Array.isArray(o.detected_columns) ? (o.detected_columns as string[]) : undefined,
    suggested_mapping: (o.suggested_mapping ?? o.mapping_used ?? undefined) as Record<string, string> | undefined,
    rows,
  }
}

export function commitTallyImport(
  payload: {
    facility_id: string
    period_id: string
    filename?: string
    source_format?: 'tallyprime_xml' | 'csv'
    rows: Array<Record<string, unknown>>
  },
  opts?: RequestOptions
): Promise<{ imported_count: number; skipped_count: number; duplicate_count: number; conflict_count?: number }> {
  const normalizedRows = payload.rows.map((r) => ({
    ...r,
    description: r.description ?? r.item_name ?? 'Accounting Line',
    quantity_raw: r.quantity_raw ?? r.physical_quantity ?? null,
    unit_raw: r.unit_raw ?? r.physical_unit ?? null,
    document_number: r.document_number ?? r.voucher_number ?? null,
    voucher_date: r.voucher_date ?? r.date ?? null,
    activity_kind: r.activity_kind ?? r.record_kind ?? 'material_purchase',
  }))
  return request('/ledger/import/tally/commit', {
    method: 'POST',
    body: { ...payload, rows: normalizedRows },
    ...opts,
  })
}

export async function listTallyMappings(opts?: RequestOptions): Promise<TallyMapping[]> {
  const data = await request<unknown[]>('/ledger/tally/mappings', opts)
  return Array.isArray(data)
    ? data.map((raw) => {
        const o = asObj(raw)
        return {
          id: String(o.id ?? ''),
          org_id: String(o.org_id ?? ''),
          name: String(o.name ?? ''),
          package_type: String(o.package_type ?? 'tallyprime'),
          mapping_json: asObj(o.mapping_json ?? o.mapping) as Record<string, string>,
          created_at: strOrNull(o.created_at) ?? undefined,
        }
      })
    : []
}

export async function saveTallyMapping(
  payload: { name: string; package_type: string; mapping_json: Record<string, string> },
  opts?: RequestOptions
): Promise<TallyMapping> {
  const data = await request<unknown>('/ledger/tally/mappings', {
    method: 'POST',
    body: { ...payload, mapping: payload.mapping_json },
    ...opts,
  })
  const o = asObj(data)
  return {
    id: String(o.id ?? ''),
    org_id: String(o.org_id ?? ''),
    name: String(o.name ?? payload.name),
    package_type: String(o.package_type ?? payload.package_type),
    mapping_json: asObj(o.mapping_json ?? o.mapping ?? payload.mapping_json) as Record<string, string>,
    created_at: strOrNull(o.created_at) ?? undefined,
  }
}

// ============================================================
// Documents (/api/documents/*)
// ============================================================

export async function listDocuments(
  params?: { facility_id?: string; period_id?: string },
  opts?: RequestOptions
): Promise<DocumentItem[]> {
  const data = await request<unknown[]>(`/documents${buildQuery(params || {})}`, opts)
  return Array.isArray(data) ? data.map(normalizeDocumentItem) : []
}

export async function uploadDocument(
  file: File,
  params: { facility_id: string; period_id?: string },
  opts?: RequestOptions
): Promise<DocumentItem> {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('facility_id', params.facility_id)
  if (params.period_id) formData.append('period_id', params.period_id)
  const data = await request<unknown>('/documents/upload', {
    method: 'POST',
    body: formData,
    isFormData: true,
    ...opts,
  })
  return normalizeDocumentItem(data)
}

export async function getDocument(documentId: string, opts?: RequestOptions): Promise<DocumentItem> {
  const data = await request<unknown>(`/documents/${encodeURIComponent(documentId)}`, opts)
  return normalizeDocumentItem(data)
}

export async function extractDocument(
  documentId: string,
  payload: { consent_mode: ConsentMode; language?: Language },
  opts?: RequestOptions
): Promise<DocumentItem> {
  const data = await request<unknown>(`/documents/${encodeURIComponent(documentId)}/extract`, {
    method: 'POST',
    body: payload,
    ...opts,
  })
  return normalizeDocumentItem(data)
}

export async function confirmDocument(
  documentId: string,
  payload: {
    facility_id: string
    period_id: string
    records: Array<Record<string, unknown>>
  },
  opts?: RequestOptions
): Promise<{ created_records: ActivityRecord[]; duplicate_count: number; conflict_count: number }> {
  const items = payload.records.map(serializeRecordPayload)
  const data = await request<unknown>(`/documents/${encodeURIComponent(documentId)}/confirm`, {
    method: 'POST',
    body: {
      facility_id: payload.facility_id,
      period_id: payload.period_id,
      items,
      records: items,
    },
    ...opts,
  })
  if (Array.isArray(data)) {
    const created = data.map(normalizeActivityRecord)
    return {
      created_records: created,
      duplicate_count: created.filter((r) => r.duplicate_status === 'exact_duplicate').length,
      conflict_count: created.filter((r) => r.duplicate_status === 'conflict').length,
    }
  }
  const o = asObj(data)
  const created = Array.isArray(o.created_records) ? o.created_records.map(normalizeActivityRecord) : []
  return {
    created_records: created,
    duplicate_count: numOrZero(o.duplicate_count),
    conflict_count: numOrZero(o.conflict_count),
  }
}

export function getDocumentFileUrl(documentId: string): string {
  return `${API_BASE_URL}/documents/${encodeURIComponent(documentId)}/file`
}

export async function fetchDocumentFile(
  documentId: string,
  opts?: RequestOptions
): Promise<Blob> {
  const response = await fetch(getDocumentFileUrl(documentId), {
    method: 'GET',
    credentials: 'include',
    signal: opts?.signal,
    headers: opts?.headers,
  })
  if (!response.ok) throw await parseErrorResponse(response)
  return response.blob()
}

export function deleteDocument(documentId: string, opts?: RequestOptions): Promise<void> {
  return request<void>(`/documents/${encodeURIComponent(documentId)}`, {
    method: 'DELETE',
    ...opts,
  })
}

// ============================================================
// Factors (/api/factors/*)
// ============================================================

export function listFactors(
  params?: {
    scope?: number
    category?: string
    geography?: string
    review_status?: string
    is_illustrative?: boolean
  },
  opts?: RequestOptions
): Promise<FactorVersion[]> {
  return request<FactorVersion[]>(`/factors${buildQuery(params || {})}`, opts)
}

export function createFactor(
  payload: Omit<FactorVersion, 'id' | 'org_id'>,
  opts?: RequestOptions
): Promise<FactorVersion> {
  return request<FactorVersion>('/factors', { method: 'POST', body: payload, ...opts })
}

export function importFactors(
  payload: { factors: Array<Omit<FactorVersion, 'id' | 'org_id'>> },
  opts?: RequestOptions
): Promise<{ imported_count: number; errors?: string[] }> {
  return request('/factors/import', { method: 'POST', body: payload, ...opts })
}

export function reviewFactor(
  factorId: string,
  payload: { review_status: string; notes?: string },
  opts?: RequestOptions
): Promise<FactorVersion> {
  return request<FactorVersion>(`/factors/${encodeURIComponent(factorId)}/review`, {
    method: 'PATCH',
    body: payload,
    ...opts,
  })
}

// ============================================================
// Planning, Scenarios, Implementations & Forecasts (/api/planning/*)
// ============================================================

export async function listUpgradeOptions(
  facilityId?: string,
  opts?: RequestOptions
): Promise<UpgradeOption[]> {
  const data = await request<unknown[]>(`/planning/options${buildQuery({ facility_id: facilityId })}`, opts)
  return Array.isArray(data) ? data.map(normalizeUpgradeOption) : []
}

export async function createUpgradeOption(
  payload: Omit<UpgradeOption, 'id' | 'org_id' | 'is_demo' | 'created_at'>,
  opts?: RequestOptions
): Promise<UpgradeOption> {
  const body = {
    facility_id: payload.facility_id ?? null,
    name: payload.title,
    category: payload.category ?? 'efficiency',
    description: payload.description ?? null,
    upfront_cost_inr: Number(payload.upfront_cost_inr) || 0,
    annual_extra_cost_inr: Number(payload.extra_annual_cost_inr) || 0,
    monthly_kwh_saved: Number(payload.monthly_kwh_saved) || 0,
    lifetime_years: payload.lifetime_years || 10,
    evidence_source: payload.evidence_source ?? null,
    depends_on: payload.depends_on_id ? [payload.depends_on_id] : [],
    mutually_exclusive_group: payload.mutually_exclusive_group ?? null,
    overlap_group: payload.overlap_group ?? null,
  }
  const data = await request<unknown>('/planning/options', { method: 'POST', body, ...opts })
  return normalizeUpgradeOption(data)
}

export async function updateUpgradeOption(
  optionId: string,
  payload: Partial<UpgradeOption> & { version?: number },
  opts?: RequestOptions
): Promise<UpgradeOption> {
  const body: Record<string, unknown> = { version: payload.version ?? 1 }
  if (payload.title !== undefined) body.name = payload.title
  if (payload.facility_id !== undefined) body.facility_id = payload.facility_id
  if (payload.category !== undefined) body.category = payload.category
  if (payload.description !== undefined) body.description = payload.description
  if (payload.upfront_cost_inr !== undefined) body.upfront_cost_inr = Number(payload.upfront_cost_inr)
  if (payload.extra_annual_cost_inr !== undefined) body.annual_extra_cost_inr = Number(payload.extra_annual_cost_inr)
  if (payload.monthly_kwh_saved !== undefined) body.monthly_kwh_saved = Number(payload.monthly_kwh_saved)
  if (payload.lifetime_years !== undefined) body.lifetime_years = payload.lifetime_years
  if (payload.evidence_source !== undefined) body.evidence_source = payload.evidence_source
  if (payload.depends_on_id !== undefined) body.depends_on = payload.depends_on_id ? [payload.depends_on_id] : []
  if (payload.mutually_exclusive_group !== undefined) body.mutually_exclusive_group = payload.mutually_exclusive_group
  if (payload.overlap_group !== undefined) body.overlap_group = payload.overlap_group
  const data = await request<unknown>(`/planning/options/${encodeURIComponent(optionId)}`, {
    method: 'PATCH',
    body,
    ...opts,
  })
  return normalizeUpgradeOption(data)
}

export function deleteUpgradeOption(optionId: string, opts?: RequestOptions): Promise<void> {
  return request<void>(`/planning/options/${encodeURIComponent(optionId)}`, {
    method: 'DELETE',
    ...opts,
  })
}

export async function optimizeUpgrades(
  payload: BudgetOptimizationRequest,
  opts?: RequestOptions
): Promise<BudgetOptimizationResult> {
  if (payload.electricity_factor_kg_per_kwh === undefined || payload.electricity_factor_kg_per_kwh === null || payload.electricity_factor_kg_per_kwh <= 0) {
    throw new ApiError({
      status: 422,
      code: 'missing_electricity_factor',
      message: 'An explicit electricity emission factor (kg CO₂e/kWh) is required before running upgrade optimization.',
    })
  }
  const discountRateFraction =
    payload.discount_rate_pct !== undefined && payload.discount_rate_pct !== null
      ? payload.discount_rate_pct > 1
        ? payload.discount_rate_pct / 100
        : payload.discount_rate_pct
      : 0.1
  const body = {
    facility_id: payload.facility_id ?? null,
    budget_inr: payload.budget_inr,
    electricity_tariff_inr_per_kwh: payload.tariff_inr_per_kwh,
    electricity_factor_kg_per_kwh: payload.electricity_factor_kg_per_kwh,
    objective: payload.objective,
    lifetime_years: payload.lifetime_years ?? 10,
    discount_rate: discountRateFraction,
    baseline_annual_kwh: payload.baseline_annual_kwh ?? null,
    override_option_tariff: true,
    language: payload.language ?? 'en',
  }
  const data = await request<unknown>('/planning/optimize', { method: 'POST', body, ...opts })
  const o = asObj(data)
  const eligible = Array.isArray(o.eligible_options) ? o.eligible_options.map(normalizeEvaluatedOption) : []
  const ineligible = Array.isArray(o.ineligible_options) ? o.ineligible_options.map(normalizeEvaluatedOption) : []
  const recSingle = o.recommended_option ? normalizeEvaluatedOption(o.recommended_option) : null
  const p = asObj(o.portfolio)
  const selectedIds = Array.isArray(p.selected_option_ids)
    ? (p.selected_option_ids as string[])
    : Array.isArray(o.selected_option_ids)
      ? (o.selected_option_ids as string[])
      : []
  const byId = new Map<string, EvaluatedUpgradeOption>()
  for (const item of [...eligible, ...ineligible]) byId.set(item.option.id, item)
  const selectedTitles = Array.isArray(p.selected_titles)
    ? (p.selected_titles as string[])
    : selectedIds.map((id) => byId.get(id)?.option.title || id)

  return {
    objective: (o.objective as BudgetOptimizationResult['objective']) ?? payload.objective,
    budget_inr: numOrZero(o.budget_inr ?? payload.budget_inr),
    tariff_inr_per_kwh: numOrZero(o.tariff_inr_per_kwh ?? payload.tariff_inr_per_kwh),
    discount_rate_pct: (numOrNull(o.discount_rate) ?? discountRateFraction) * 100,
    lifetime_years: numOrZero(o.lifetime_years) || (payload.lifetime_years ?? 10),
    electricity_factor_kg_per_kwh: numOrZero(
      o.electricity_factor_kg_per_kwh ?? payload.electricity_factor_kg_per_kwh
    ),
    baseline_annual_kwh: numOrNull(o.baseline_annual_kwh ?? payload.baseline_annual_kwh),
    eligible_options: eligible,
    ineligible_options: ineligible,
    recommended_single: recSingle,
    portfolio: {
      method: String(p.method ?? o.selection_method ?? 'heuristic'),
      is_globally_optimal: false,
      selected_option_ids: selectedIds,
      selected_titles: selectedTitles,
      total_upfront_inr: numOrZero(p.total_upfront_inr ?? p.total_upfront_cost_inr),
      remaining_budget_inr: numOrZero(p.remaining_budget_inr ?? Math.max(0, payload.budget_inr - numOrZero(p.total_upfront_cost_inr))),
      total_annual_net_savings_inr: numOrZero(p.total_annual_net_savings_inr),
      total_annual_avoided_tco2e: numOrZero(p.total_annual_avoided_tco2e),
      combined_payback_months: numOrNull(p.combined_payback_months ?? p.simple_payback_months),
      explanation_en: strOrNull(p.explanation_en ?? o.summary_en),
      explanation_hi: strOrNull(p.explanation_hi ?? o.summary_hi),
    },
    is_demo: Boolean(o.is_demo),
    assumptions: Array.isArray(o.assumptions)
      ? (o.assumptions as string[])
      : o.assumptions && typeof o.assumptions === 'object'
        ? Object.entries(o.assumptions as Record<string, unknown>).map(([k, v]) => `${k.replace(/_/g, ' ')}: ${String(v)}`)
        : undefined,
    warnings: Array.isArray(o.warnings) ? (o.warnings as string[]) : undefined,
  }
}

export async function listScenarios(facilityId?: string, opts?: RequestOptions): Promise<SavedScenario[]> {
  const data = await request<unknown[]>(`/planning/scenarios${buildQuery({ facility_id: facilityId })}`, opts)
  return Array.isArray(data) ? data.map(normalizeScenario) : []
}

export async function createScenario(
  payload: {
    facility_id?: string | null
    name: string
    description?: string | null
    parameters_json: Record<string, unknown>
    results_json?: Record<string, unknown> | null
  },
  opts?: RequestOptions
): Promise<SavedScenario> {
  const p = payload.parameters_json || {}
  const body = {
    facility_id: payload.facility_id ?? null,
    name: payload.name,
    description: payload.description ?? null,
    budget_inr: numOrZero(p.budget_inr) || 0,
    tariff_inr_per_kwh: numOrZero(p.tariff_inr_per_kwh ?? p.tariff_inr) || 8,
    objective: String(p.objective ?? 'shortest_payback'),
    selected_option_ids: Array.isArray(p.selected_option_ids) ? p.selected_option_ids : [],
    parameters_json: payload.parameters_json,
    params: payload.parameters_json,
    results_json: payload.results_json ?? null,
    result_summary: payload.results_json ?? null,
  }
  const data = await request<unknown>('/planning/scenarios', { method: 'POST', body, ...opts })
  return normalizeScenario(data)
}

export async function updateScenario(
  scenarioId: string,
  payload: Partial<Pick<SavedScenario, 'name' | 'description' | 'parameters_json' | 'results_json'>> & {
    version: number
  },
  opts?: RequestOptions
): Promise<SavedScenario> {
  const data = await request<unknown>(`/planning/scenarios/${encodeURIComponent(scenarioId)}`, {
    method: 'PATCH',
    body: {
      ...payload,
      params: payload.parameters_json,
      result_summary: payload.results_json,
    },
    ...opts,
  })
  return normalizeScenario(data)
}

export function deleteScenario(scenarioId: string, opts?: RequestOptions): Promise<void> {
  return request<void>(`/planning/scenarios/${encodeURIComponent(scenarioId)}`, {
    method: 'DELETE',
    ...opts,
  })
}

export async function listImplementations(
  facilityId?: string,
  opts?: RequestOptions
): Promise<ImplementationItem[]> {
  const data = await request<unknown[]>(
    `/planning/implementations${buildQuery({ facility_id: facilityId })}`,
    opts
  )
  return Array.isArray(data) ? data.map(normalizeImplementation) : []
}

export async function createImplementation(
  payload: {
    facility_id?: string | null
    upgrade_option_id?: string | null
    title: string
    status?: string
    start_date?: string | null
    target_completion_date?: string | null
    projected_annual_savings_inr?: number | null
    projected_annual_avoided_tco2e?: number | null
    notes?: string | null
  },
  opts?: RequestOptions
): Promise<ImplementationItem> {
  const data = await request<unknown>('/planning/implementations', {
    method: 'POST',
    body: {
      ...payload,
      expected_annual_savings_inr: payload.projected_annual_savings_inr ?? null,
    },
    ...opts,
  })
  return normalizeImplementation(data)
}

export async function updateImplementation(
  implId: string,
  payload: Partial<ImplementationItem> & { version: number },
  opts?: RequestOptions
): Promise<ImplementationItem> {
  const data = await request<unknown>(`/planning/implementations/${encodeURIComponent(implId)}`, {
    method: 'PATCH',
    body: {
      ...payload,
      expected_annual_savings_inr: payload.projected_annual_savings_inr,
    },
    ...opts,
  })
  return normalizeImplementation(data)
}

export async function addImplementationReading(
  implId: string,
  payload: {
    period_label: string
    measured_kwh_saved?: number | null
    measured_cost_savings_inr?: number | null
    measured_tco2e_avoided?: number | null
    notes?: string | null
  },
  opts?: RequestOptions
): Promise<ImplementationReading> {
  const data = await request<unknown>(
    `/planning/implementations/${encodeURIComponent(implId)}/readings`,
    {
      method: 'POST',
      body: {
        ...payload,
        measured_savings_inr: payload.measured_cost_savings_inr ?? null,
        measured_tco2e_saved: payload.measured_tco2e_avoided ?? null,
      },
      ...opts,
    }
  )
  const o = asObj(data)
  if (Array.isArray(o.actual_readings) && o.actual_readings.length > 0) {
    const last = o.actual_readings[o.actual_readings.length - 1]
    return normalizeImplementationReading(last, `${implId}-r${o.actual_readings.length - 1}`)
  }
  return normalizeImplementationReading(data, `${implId}-r0`)
}

export async function getForecasts(
  params: { facility_id: string; horizon_months?: number },
  opts?: RequestOptions
): Promise<ForecastResult> {
  const data = await request<unknown>(`/planning/forecasts${buildQuery(params)}`, opts)
  return normalizeForecastResult(data)
}

// ============================================================
// Reports, Approval Lifecycle, Buyer Workspace (/api/reports/*)
// ============================================================

export async function listReports(
  params?: { facility_id?: string; period_id?: string; report_type?: string },
  opts?: RequestOptions
): Promise<Report[]> {
  const data = await request<unknown[]>(`/reports${buildQuery(params || {})}`, opts)
  return Array.isArray(data) ? data.map(normalizeReport) : []
}

export async function createReport(
  payload: {
    facility_id: string
    period_id: string
    title: string
    report_type: 'buyer_report' | 'internal_report'
    boundary_note?: string | null
  },
  opts?: RequestOptions
): Promise<Report> {
  const data = await request<unknown>('/reports', { method: 'POST', body: payload, ...opts })
  return normalizeReport(data)
}

export async function getReport(reportId: string, opts?: RequestOptions): Promise<Report> {
  const data = await request<unknown>(`/reports/${encodeURIComponent(reportId)}`, opts)
  return normalizeReport(data)
}

export async function getBuyerPreview(reportId: string, opts?: RequestOptions): Promise<BuyerReportPayload> {
  const data = await request<unknown>(
    `/reports/${encodeURIComponent(reportId)}/buyer-preview`,
    opts
  )
  const normalized = normalizeBuyerPayload(data)
  if (!normalized) {
    throw new ApiError({ status: 500, code: 'invalid_payload', message: 'Buyer preview payload is missing.' })
  }
  return normalized
}

export async function transitionReport(
  reportId: string,
  payload: {
    target_status: ReportStatus
    reason?: string | null
    version: number
  },
  opts?: RequestOptions
): Promise<Report> {
  const data = await request<unknown>(`/reports/${encodeURIComponent(reportId)}/transition`, {
    method: 'POST',
    body: payload,
    ...opts,
  })
  return normalizeReport(data)
}

export async function getReportRevisions(reportId: string, opts?: RequestOptions): Promise<ReportRevision[]> {
  const data = await request<unknown[]>(`/reports/${encodeURIComponent(reportId)}/revisions`, opts)
  if (!Array.isArray(data)) return []
  return data.map((raw) => {
    const o = asObj(raw)
    const allowlisted = normalizeBuyerPayload(o.allowlisted_payload_json ?? o.buyer_preview ?? o.payload)
    return {
      id: String(o.id ?? `${reportId}-r${String(o.revision ?? 1)}`),
      report_id: String(o.report_id ?? reportId),
      revision: numOrZero(o.revision) || 1,
      status_at_snapshot: (o.status_at_snapshot as ReportStatus) ?? 'draft',
      allowlisted_payload_json: allowlisted as BuyerReportPayload,
      internal_payload_json: (o.internal_payload_json ?? o.internal_payload ?? null) as Record<string, unknown> | null,
      calculation_snapshot_id: strOrNull(o.calculation_snapshot_id),
      factor_versions_json: normalizeFactorLabels(o.factor_versions_json ?? allowlisted?.factor_versions),
      approval_date: strOrNull(o.approval_date),
      approved_by_user_id: strOrNull(o.approved_by_user_id),
      invalidated_reason: strOrNull(o.invalidated_reason),
      created_at: String(o.created_at ?? o.approval_date ?? ''),
    }
  })
}

export function listReportGrants(reportId: string, opts?: RequestOptions): Promise<AccessGrant[]> {
  return request<AccessGrant[]>(`/reports/${encodeURIComponent(reportId)}/grants`, opts)
}

export function createReportGrant(
  reportId: string,
  payload: {
    buyer_relationship_id?: string | null
    buyer_user_id?: string | null
    expires_at?: string | null
  },
  opts?: RequestOptions
): Promise<AccessGrant> {
  return request<AccessGrant>(`/reports/${encodeURIComponent(reportId)}/grants`, {
    method: 'POST',
    body: payload,
    ...opts,
  })
}

export function revokeReportGrant(
  reportId: string,
  grantId: string,
  opts?: RequestOptions
): Promise<void> {
  return request<void>(
    `/reports/${encodeURIComponent(reportId)}/grants/${encodeURIComponent(grantId)}`,
    { method: 'DELETE', ...opts }
  )
}

export async function fetchReportExport(
  reportId: string,
  fmt: 'json' | 'csv',
  opts?: RequestOptions
): Promise<Blob> {
  const response = await fetch(
    `${API_BASE_URL}/reports/${encodeURIComponent(reportId)}/export/${fmt}`,
    {
      method: 'GET',
      credentials: 'include',
      signal: opts?.signal,
      headers: opts?.headers,
    }
  )
  if (!response.ok) throw await parseErrorResponse(response)
  return response.blob()
}

export async function getBuyerFeed(
  params?: { period_label?: string; facility_label?: string },
  opts?: RequestOptions
): Promise<Report[]> {
  const qs = buildQuery({
    period: params?.period_label,
    facility: params?.facility_label,
  })
  const data = await request<unknown[]>(`/reports/buyer/feed${qs}`, opts)
  return Array.isArray(data) ? data.map(normalizeReport) : []
}

export async function getBuyerRollup(
  params?: { period_label?: string; expected_facilities?: string },
  opts?: RequestOptions
): Promise<BuyerRollup> {
  const qs = buildQuery({ expected_facilities: params?.expected_facilities })
  const data = await request<unknown>(`/reports/buyer/rollup${qs}`, opts)
  const o = asObj(data)
  const rawList = Array.isArray(o.facilities)
    ? o.facilities
    : Array.isArray(o.reports)
      ? o.reports
      : []
  return {
    reports_included: numOrZero(o.reports_included ?? o.included_report_count ?? rawList.length),
    total_tco2e: numOrNull(o.total_tco2e),
    unit_warning: strOrNull(o.unit_warning ?? o.unit_compatibility_warning),
    missing_sites: Array.isArray(o.missing_sites)
      ? (o.missing_sites as string[])
      : Array.isArray(o.missing_facilities)
        ? (o.missing_facilities as string[])
        : [],
    overlapping_boundaries: Array.isArray(o.overlapping_boundaries)
      ? (o.overlapping_boundaries as string[])
      : [],
    facilities: rawList.map((item) => {
      const f = asObj(item)
      const p = f.payload ? asObj(f.payload) : f
      return {
        facility_label: String(p.facility_label ?? ''),
        period_label: String(p.period_label ?? ''),
        report_revision: numOrZero(p.report_revision) || 1,
        coverage_status: String(p.coverage_status ?? 'partial'),
        is_partial: Boolean(p.is_partial),
        total_tco2e: numOrZero(p.total_tco2e),
        boundary_note: strOrNull(p.boundary_note),
        is_demo: Boolean(p.is_demo),
      }
    }),
    disclaimer: String(
      o.disclaimer ?? 'Illustrative/supplier-reported estimate; not regulatory compliance or external assurance.'
    ),
  }
}

export async function listClarifications(
  reportId: string,
  opts?: RequestOptions
): Promise<ClarificationThread[]> {
  const data = await request<unknown[]>(
    `/reports/${encodeURIComponent(reportId)}/clarifications`,
    opts
  )
  if (!Array.isArray(data)) return []
  return data.map((raw) => {
    const o = asObj(raw)
    const tid = String(o.id ?? '')
    return {
      id: tid,
      report_id: String(o.report_id ?? reportId),
      supplier_org_id: String(o.supplier_org_id ?? ''),
      buyer_org_id: strOrNull(o.buyer_org_id),
      subject: String(o.subject ?? ''),
      status: String(o.status ?? 'open'),
      messages: Array.isArray(o.messages)
        ? o.messages.map((m) => {
            const mo = asObj(m)
            return {
              id: String(mo.id ?? ''),
              thread_id: String(mo.thread_id ?? tid),
              sender_user_id: String(mo.sender_user_id ?? ''),
              sender_name: strOrNull(mo.sender_name),
              sender_role: String(mo.sender_role ?? 'buyer_reviewer'),
              body: String(mo.body ?? ''),
              created_at: String(mo.created_at ?? ''),
            }
          })
        : [],
      created_at: String(o.created_at ?? ''),
      updated_at: strOrNull(o.updated_at) ?? undefined,
    }
  })
}

export async function createClarification(
  reportId: string,
  payload: { subject: string; body: string },
  opts?: RequestOptions
): Promise<ClarificationThread> {
  const data = await request<unknown>(
    `/reports/${encodeURIComponent(reportId)}/clarifications`,
    { method: 'POST', body: payload, ...opts }
  )
  const o = asObj(data)
  const tid = String(o.id ?? '')
  return {
    id: tid,
    report_id: String(o.report_id ?? reportId),
    supplier_org_id: String(o.supplier_org_id ?? ''),
    buyer_org_id: strOrNull(o.buyer_org_id),
    subject: String(o.subject ?? payload.subject),
    status: String(o.status ?? 'open'),
    messages: Array.isArray(o.messages)
      ? o.messages.map((m) => {
          const mo = asObj(m)
          return {
            id: String(mo.id ?? ''),
            thread_id: String(mo.thread_id ?? tid),
            sender_user_id: String(mo.sender_user_id ?? ''),
            sender_name: strOrNull(mo.sender_name),
            sender_role: String(mo.sender_role ?? 'buyer_reviewer'),
            body: String(mo.body ?? ''),
            created_at: String(mo.created_at ?? ''),
          }
        })
      : [],
    created_at: String(o.created_at ?? ''),
    updated_at: strOrNull(o.updated_at) ?? undefined,
  }
}

export async function postClarificationMessage(
  threadId: string,
  payload: { body: string },
  opts?: RequestOptions
): Promise<ClarificationMessage> {
  const data = await request<unknown>(
    `/reports/clarifications/${encodeURIComponent(threadId)}/messages`,
    { method: 'POST', body: payload, ...opts }
  )
  const mo = asObj(data)
  return {
    id: String(mo.id ?? ''),
    thread_id: String(mo.thread_id ?? threadId),
    sender_user_id: String(mo.sender_user_id ?? ''),
    sender_name: strOrNull(mo.sender_name),
    sender_role: String(mo.sender_role ?? 'buyer_reviewer'),
    body: String(mo.body ?? payload.body),
    created_at: String(mo.created_at ?? ''),
  }
}

// ============================================================
// AI Assistant & Provider Diagnostics (/api/chat/*)
// ============================================================

export function sendChatMessage(
  payload: ChatRequest,
  opts?: RequestOptions
): Promise<ChatResponse> {
  return request<ChatResponse>('/chat', { method: 'POST', body: payload, ...opts })
}

export async function getAIStatus(opts?: RequestOptions): Promise<AIStatusResponse> {
  const data = await request<unknown>('/chat/status', opts)
  return normalizeAIStatus(data)
}

export async function diagnoseAIProviders(
  payload?: { allow_fallback?: boolean },
  opts?: RequestOptions
): Promise<AIDiagnosticResult> {
  const data = await request<unknown>('/chat/diagnose', {
    method: 'POST',
    body: payload ?? { allow_fallback: true },
    ...opts,
  })
  const o = asObj(data)
  const results = asObj(o.results)
  const statusObj = normalizeAIStatus(o.status)
  const mapOne = (name: 'amd_tokenlab' | 'gemini') => {
    const r = asObj(results[name] ?? o[name])
    if (Object.keys(r).length === 0) return undefined
    const st = statusObj.providers?.[name]?.state ?? (r.ok ? 'connected_last_request' : r.configured ? 'temporarily_unavailable' : 'not_configured')
    return {
      configured: Boolean(r.configured),
      reachable: Boolean(r.reachable ?? r.ok),
      state: String(r.state ?? st),
      model: strOrNull(r.model),
      error_code: strOrNull(r.error_code),
      latency_ms: numOrNull(r.latency_ms),
    }
  }
  return {
    checked_at: String(o.checked_at ?? new Date().toISOString()),
    amd_tokenlab: mapOne('amd_tokenlab'),
    gemini: mapOne('gemini'),
    notes: Array.isArray(o.notes) ? (o.notes as string[]) : undefined,
  }
}

// ============================================================
// Preserved Legacy Audit / Recommend / Simulate Endpoints
// (Zero silent client-side fallbacks — errors surface honestly!)
// ============================================================

export function calculateAudit(
  auditInput: AuditInput,
  opts?: RequestOptions
): Promise<AuditResult> {
  return request<AuditResult>('/audit/calculate', { method: 'POST', body: auditInput, ...opts })
}

export function generateRecommendations(
  auditInput: AuditInput,
  opts?: RequestOptions
): Promise<CircularIntervention[]> {
  return request<CircularIntervention[]>('/recommend/generate', {
    method: 'POST',
    body: auditInput,
    ...opts,
  })
}

export function simulateScenario(
  payload: SimulationRequest,
  opts?: RequestOptions
): Promise<SimulationResult> {
  return request<SimulationResult>('/simulate/scenario', {
    method: 'POST',
    body: payload,
    ...opts,
  })
}

export function parseUtilityBill(file: File, opts?: RequestOptions): Promise<ParsedBillResponse> {
  const formData = new FormData()
  formData.append('file', file)
  return request<ParsedBillResponse>('/audit/parse-bill', {
    method: 'POST',
    body: formData,
    isFormData: true,
    ...opts,
  })
}

export function getTariffSchedule(
  category = 'HTP-I',
  opts?: RequestOptions
): Promise<TariffSchedule> {
  return request<TariffSchedule>(
    `/audit/tariffs${buildQuery({ category })}`,
    opts
  )
}

export function generateQuickEstimate(
  params: QuickEstimateRequest,
  opts?: RequestOptions
): Promise<AuditInput> {
  return request<AuditInput>('/audit/quick-estimate', {
    method: 'POST',
    body: params,
    ...opts,
  })
}
