import React, { useEffect, useRef, useState } from 'react'
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  Info,
  Loader2,
  ShieldAlert,
  ShieldCheck,
  ShieldX,
} from 'lucide-react'
import { ApiError, verifyCarbonPassport } from '@/services/api'
import type { PassportVerifyResponse } from '@/types/platform'
import { useI18n } from '@/lib/i18n'
import { formatDateIN, formatNumberIN, formatTCO2e } from '@/lib/utils'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { StatusBadge } from '@/components/ui/status-badge'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'

export interface PassportVerifyViewProps {
  referenceCode: string
  onBack?: () => void
}

const RECHECK_INTERVAL_MS = 15_000
const REQUEST_TIMEOUT_MS = 8_000

type Verification =
  | { kind: 'loading' }
  | { kind: 'verified'; result: PassportVerifyResponse }
  | { kind: 'failed'; status?: number }

const SUMMARY_KEY_LABELS: Record<string, [string, string]> = {
  total_included_lines: ['Included lines', 'शामिल पंक्तियाँ'],
  included_lines_count: ['Included lines', 'शामिल पंक्तियाँ'],
  total_excluded_lines: ['Excluded lines', 'बहिष्कृत पंक्तियाँ'],
  excluded_lines_count: ['Excluded lines', 'बहिष्कृत पंक्तियाँ'],
  by_activity: ['By activity', 'गतिविधि अनुसार'],
  by_scope: ['By scope', 'स्कोप अनुसार'],
  by_reason: ['By reason', 'कारण अनुसार'],
  duplicate_exclusions: ['Duplicates excluded', 'डुप्लिकेट हटाए गए'],
  duplicate_count: ['Duplicates excluded', 'डुप्लिकेट हटाए गए'],
  factor_versions_count: ['Factor versions', 'गुणक संस्करण'],
  unresolved_count: ['Unresolved', 'अनसुलझे'],
  conflict_count: ['Conflicts', 'टकराव'],
  coverage_status: ['Coverage', 'कवरेज'],
  is_partial: ['Partial', 'आंशिक'],
}

function summaryKeyLabel(key: string, lang?: string): string {
  const labels = SUMMARY_KEY_LABELS[key]
  if (labels) return lang === 'hi' ? labels[1] : labels[0]
  return key.replace(/_/g, ' ')
}

const DEFAULT_METHODOLOGY =
  'Emissions calculated from recorded activity and applicable emission factors'

function renderSafeExtraSummary(value: unknown, lang?: string): React.ReactNode {
  if (value === null || value === undefined) return <span>—</span>
  if (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean') {
    return <span className="break-words">{String(value)}</span>
  }
  if (Array.isArray(value)) {
    if (value.length === 0) return <span>—</span>
    return (
      <ul className="list-disc pl-4 space-y-0.5 text-xs">
        {value.map((item, idx) => (
          <li key={idx}>{renderSafeExtraSummary(item, lang)}</li>
        ))}
      </ul>
    )
  }
  if (typeof value === 'object') {
    const entries = Object.entries(value as Record<string, unknown>)
    if (entries.length === 0) return <span>—</span>
    return (
      <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-1.5 text-xs">
        {entries.map(([k, v]) => (
          <div key={k} className="min-w-0">
            <dt className="text-muted-foreground capitalize">{summaryKeyLabel(k, lang)}</dt>
            <dd className="font-medium text-foreground break-words">
              {renderSafeExtraSummary(v, lang)}
            </dd>
          </div>
        ))}
      </dl>
    )
  }
  return <span>{String(value)}</span>
}

export const PassportVerifyView: React.FC<PassportVerifyViewProps> = ({
  referenceCode,
  onBack,
}) => {
  const { t, lang } = useI18n()
  const [verification, setVerification] = useState<Verification>({ kind: 'loading' })
  const refresh = useRef<(() => void) | null>(null)

  useEffect(() => {
    let activeRequest: AbortController | undefined
    let foregroundRequest = false
    let recheckTimer: number | undefined

    const cancel = () => {
      window.clearTimeout(recheckTimer)
      activeRequest?.abort()
      activeRequest = undefined
    }

    async function check(background: boolean) {
      cancel()
      if (document.visibilityState !== 'visible') return
      if (!navigator.onLine) {
        setVerification({ kind: 'failed', status: 0 })
        return
      }

      const controller = new AbortController()
      activeRequest = controller
      foregroundRequest = !background
      if (!background) setVerification({ kind: 'loading' })
      const requestTimer = window.setTimeout(() => {
        if (activeRequest !== controller) return
        cancel()
        setVerification({ kind: 'failed', status: 0 })
      }, REQUEST_TIMEOUT_MS)

      try {
        const result = await verifyCarbonPassport(referenceCode, { signal: controller.signal })
        if (activeRequest !== controller) return
        setVerification({ kind: 'verified', result })
        if (result.state === 'active' && result.is_valid === true && result.report_payload) {
          recheckTimer = window.setTimeout(() => void check(true), RECHECK_INTERVAL_MS)
        }
      } catch (error) {
        if (activeRequest === controller) {
          setVerification({ kind: 'failed', status: error instanceof ApiError ? error.status : undefined })
        }
      } finally {
        window.clearTimeout(requestTimer)
        if (activeRequest === controller) activeRequest = undefined
      }
    }

    const reverify = () => {
      // Focus and visibility events may both fire on the same return to this tab.
      if (activeRequest && foregroundRequest) return
      void check(false)
    }
    const suspend = () => {
      cancel()
      setVerification({ kind: 'loading' })
    }
    const onVisibilityChange = () => {
      if (document.visibilityState === 'visible') reverify()
      else suspend()
    }
    const onPageShow = (event: PageTransitionEvent) => {
      if (event.persisted) reverify()
    }
    const onOffline = () => {
      cancel()
      setVerification({ kind: 'failed', status: 0 })
    }

    refresh.current = reverify
    document.addEventListener('visibilitychange', onVisibilityChange)
    window.addEventListener('focus', reverify)
    window.addEventListener('online', reverify)
    window.addEventListener('offline', onOffline)
    window.addEventListener('pageshow', onPageShow)
    window.addEventListener('pagehide', suspend)
    reverify()

    return () => {
      cancel()
      refresh.current = null
      document.removeEventListener('visibilitychange', onVisibilityChange)
      window.removeEventListener('focus', reverify)
      window.removeEventListener('online', reverify)
      window.removeEventListener('offline', onOffline)
      window.removeEventListener('pageshow', onPageShow)
      window.removeEventListener('pagehide', suspend)
    }
  }, [referenceCode])

  const loading = verification.kind === 'loading'
  const result = verification.kind === 'verified' ? verification.result : undefined
  const httpStatus = verification.kind === 'failed' ? verification.status : undefined
  const state =
    result?.state ??
    (httpStatus === 403 ? 'unauthorized' : httpStatus === 404 ? 'not_found' : null)

  const isActive = state === 'active' && result?.is_valid === true && Boolean(result.report_payload)
  const payload = isActive ? result?.report_payload : undefined

  const renderStatusBanner = () => {
    if (isActive) {
      return (
        <div
          role="status"
          className="flex items-start gap-3 rounded-lg border border-primary/40 bg-accent/40 p-4"
        >
          <CheckCircle2 className="h-5 w-5 text-primary shrink-0 mt-0.5" aria-hidden="true" />
          <div className="space-y-1 min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-semibold text-foreground">
                {t('passport.statusActive')}
              </h2>
              {result?.verification_role === 'supplier' || result?.verification_role === 'buyer' ? (
                <Badge variant="outline" className="text-xs">
                  {t(`passport.role_${result.verification_role}`)}
                </Badge>
              ) : null}
            </div>
            <p className="text-xs text-muted-foreground">
              {t('passport.certificationNotice')}
            </p>
          </div>
        </div>
      )
    }

    if (state === 'unauthorized' || httpStatus === 403) {
      return (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-lg border border-destructive/40 bg-destructive/10 p-4"
        >
          <ShieldX className="h-5 w-5 text-destructive shrink-0 mt-0.5" aria-hidden="true" />
          <div className="space-y-1">
            <h2 className="text-base font-semibold text-foreground">
              {t('passport.statusUnauthorized')}
            </h2>
            <p className="text-xs text-muted-foreground">
              {t('passport.unauthorizedDesc')}
            </p>
          </div>
        </div>
      )
    }

    if (state === 'not_found' || httpStatus === 404) {
      return (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-lg border border-border bg-muted/40 p-4"
        >
          <ShieldAlert className="h-5 w-5 text-muted-foreground shrink-0 mt-0.5" aria-hidden="true" />
          <div className="space-y-1">
            <h2 className="text-base font-semibold text-foreground">
              {t('passport.statusNotFound')}
            </h2>
            <p className="text-xs text-muted-foreground">
              {t('passport.notFoundDesc')}
            </p>
          </div>
        </div>
      )
    }

    if (state === 'expired') {
      return (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-lg border border-warning/40 bg-warning-surface p-4"
        >
          <Clock className="h-5 w-5 text-warning shrink-0 mt-0.5" aria-hidden="true" />
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-semibold text-foreground">
                {t('passport.statusExpired')}
              </h2>
            </div>
            <p className="text-xs text-muted-foreground">
              {t('passport.expiredDesc')}
            </p>
          </div>
        </div>
      )
    }

    const inactiveStates: Record<string, [string, string]> = {
      revoked: ['statusRevoked', 'revocationNotice'],
      superseded: ['statusSuperseded', 'supersededDesc'],
      withdrawn: ['statusWithdrawn', 'withdrawnDesc'],
      invalidated: ['statusInvalidated', 'invalidatedDesc'],
    }
    const [heading, description] = (state && inactiveStates[state]) || [
      'verificationFailed',
      httpStatus === 401 ? 'sessionEnded' : httpStatus === 0 ? 'connectionError' : 'retryVerification',
    ]

    return (
      <div
        role="alert"
        className="flex items-start gap-3 rounded-lg border border-destructive/40 bg-destructive/10 p-4"
      >
        <AlertTriangle className="h-5 w-5 text-destructive shrink-0 mt-0.5" aria-hidden="true" />
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-base font-semibold text-foreground">
              {t(`passport.${heading}`)}
            </h2>
          </div>
          <p className="text-xs text-muted-foreground">
            {t(`passport.${description}`)}
          </p>
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-5 max-w-4xl mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1 min-w-0">
          <h1 className="text-xl font-bold text-foreground flex items-center gap-2">
            <ShieldCheck className="h-5 w-5 text-primary shrink-0" aria-hidden="true" />
            <span>{t('passport.verifyTitle')}</span>
          </h1>
          <p className="text-xs text-muted-foreground">{t('passport.verifySubtitle')}</p>
        </div>
        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => refresh.current?.()}
            disabled={loading}
          >
            {t('common.refresh')}
          </Button>
          {onBack ? (
            <Button type="button" variant="ghost" size="sm" onClick={onBack}>
              <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
              {t('common.back')}
            </Button>
          ) : null}
        </div>
      </div>

      {loading ? (
        <Card>
          <CardContent className="py-12 flex items-center justify-center gap-2.5 text-sm text-muted-foreground">
            <Loader2 className="h-5 w-5 animate-spin text-primary" aria-hidden="true" />
            <span>{t('passport.verifying')}</span>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-4">
          {renderStatusBanner()}

          {/* Always show mandatory notices */}
          <div className="rounded-lg border border-warning/35 bg-warning-surface p-3.5 text-xs text-foreground space-y-1.5">
            <p className="font-semibold">
              {t('passport.disclaimer')}
            </p>
            {result?.is_localhost_url === true ? (
              <p className="text-muted-foreground flex items-start gap-1.5">
                <Info className="h-3.5 w-3.5 shrink-0 mt-0.5" aria-hidden="true" />
                <span>{t('passport.localhostNote')}</span>
              </p>
            ) : null}
            <p className="text-muted-foreground">{t('passport.noPrivateData')}</p>
          </div>

          {/* Strictly render approved payload ONLY when active & authorised */}
          {isActive && payload ? (
            <>
              <Card>
                <CardHeader className="pb-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <CardTitle className="text-base">{payload.facility_label}</CardTitle>
                      <CardDescription className="text-xs">
                        {payload.period_label} · {t('passport.revision')} {result?.report_revision ?? payload.report_revision}
                      </CardDescription>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      <StatusBadge status={payload.is_partial ? 'partial' : 'complete'} />
                      {payload.is_demo ? <StatusBadge status="illustrative" /> : null}
                    </div>
                  </div>
                </CardHeader>
                <CardContent className="space-y-5">
                  <dl className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs rounded-lg border border-border bg-muted/30 p-3.5">
                    <div className="min-w-0">
                      <dt className="text-muted-foreground">{t('passport.reportId')}</dt>
                      <dd className="font-mono text-[11px] font-medium text-foreground break-all">
                        {result?.report_id || '—'}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-muted-foreground">{t('passport.revision')}</dt>
                      <dd className="font-semibold tabular-nums text-foreground">
                        {result?.report_revision ?? payload.report_revision}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-muted-foreground">{t('passport.approvedDate')}</dt>
                      <dd className="font-semibold text-foreground">
                        {result?.approved_at || payload.approval_date
                          ? formatDateIN((result?.approved_at || payload.approval_date)!, lang)
                          : '—'}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-muted-foreground">{t('passport.expiryDate')}</dt>
                      <dd className="font-semibold text-foreground">
                        {result?.expires_at ? formatDateIN(result.expires_at, lang) : t('common.none')}
                      </dd>
                    </div>
                  </dl>

                  <div className="overflow-x-auto">
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>{t('reports.allowlistedFieldHeader')}</TableHead>
                          <TableHead className="text-right">{t('common.value')}</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        <TableRow>
                          <TableCell>{t('overview.scope1')}</TableCell>
                          <TableCell className="text-right tabular-nums">
                            {formatTCO2e(payload.scope1_tco2e, 2)}
                          </TableCell>
                        </TableRow>
                        <TableRow>
                          <TableCell>{t('overview.scope2')}</TableCell>
                          <TableCell className="text-right tabular-nums">
                            {formatTCO2e(payload.scope2_tco2e, 2)}
                          </TableCell>
                        </TableRow>
                        <TableRow>
                          <TableCell>{t('overview.scope3')}</TableCell>
                          <TableCell className="text-right tabular-nums">
                            {formatTCO2e(payload.scope3_tco2e, 2)}
                          </TableCell>
                        </TableRow>
                        <TableRow className="font-semibold">
                          <TableCell>{t('overview.totalEmissions')}</TableCell>
                          <TableCell className="text-right tabular-nums">
                            {formatTCO2e(payload.total_tco2e, 2)}
                          </TableCell>
                        </TableRow>
                        <TableRow>
                          <TableCell>{t('overview.intensity')}</TableCell>
                          <TableCell className="text-right tabular-nums">
                            {payload.intensity_per_unit !== null && payload.production_unit
                              ? `${formatNumberIN(payload.intensity_per_unit, 4)} tCO₂e / ${payload.production_unit}`
                              : '—'}
                          </TableCell>
                        </TableRow>
                        <TableRow>
                          <TableCell>{t('reports.methodologyLabel')}</TableCell>
                          <TableCell className="text-right text-xs">
                            {payload.methodology === DEFAULT_METHODOLOGY && lang === 'hi'
                              ? 'दर्ज गतिविधि और लागू उत्सर्जन गुणकों से गणना किए गए उत्सर्जन'
                              : payload.methodology || '—'}
                          </TableCell>
                        </TableRow>
                        <TableRow>
                          <TableCell>{t('ledger.factorVersion')}</TableCell>
                          <TableCell className="text-right text-xs">
                            {Array.isArray(payload.factor_versions) && payload.factor_versions.length > 0
                              ? payload.factor_versions
                                  .map((fv) => {
                                    if (typeof fv === 'string') return fv
                                    if (fv && typeof fv === 'object') {
                                      const o = fv as Record<string, unknown>
                                      return String(o.version_tag || o.code || o.activity || JSON.stringify(o))
                                    }
                                    return String(fv)
                                  })
                                  .join(', ')
                              : '—'}
                          </TableCell>
                        </TableRow>
                        <TableRow>
                          <TableCell>{t('reports.inclusionsSummaryLabel')}</TableCell>
                          <TableCell className="text-right text-xs text-muted-foreground">
                            {renderSafeExtraSummary(payload.inclusions_summary, lang)}
                          </TableCell>
                        </TableRow>
                        <TableRow>
                          <TableCell>{t('reports.exclusionsSummaryLabel')}</TableCell>
                          <TableCell className="text-right text-xs text-muted-foreground">
                            {renderSafeExtraSummary(payload.exclusions_summary, lang)}
                          </TableCell>
                        </TableRow>
                      </TableBody>
                    </Table>
                  </div>

                  {payload.boundary_note ? (
                    <div className="text-xs text-muted-foreground border-t border-border pt-3">
                      <strong className="text-foreground">
                        {t('passport.extra_boundary_note')}:
                      </strong>{' '}
                      {payload.boundary_note}
                    </div>
                  ) : null}
                </CardContent>
              </Card>

              {result?.extra_fields && Object.keys(result.extra_fields).length > 0 ? (
                <Card>
                  <CardHeader className="pb-2">
                    <CardTitle className="text-sm">{t('passport.consentedExtras')}</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    {Object.entries(result.extra_fields).map(([key, val]) => (
                      <div
                        key={key}
                        className="rounded-lg border border-border bg-muted/25 p-3 space-y-1.5"
                      >
                        <h3 className="text-xs font-semibold text-foreground">
                          {t(`passport.extra_${key}`, undefined, key.replace(/_/g, ' '))}
                        </h3>
                        <div className="text-xs text-muted-foreground">
                          {renderSafeExtraSummary(val, lang)}
                        </div>
                      </div>
                    ))}
                  </CardContent>
                </Card>
              ) : null}
            </>
          ) : null}
        </div>
      )}
    </div>
  )
}

export default PassportVerifyView
