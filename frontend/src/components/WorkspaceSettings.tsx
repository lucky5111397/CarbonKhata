import React, { useState, useEffect, useCallback, useRef } from 'react'
import {
  Check,
  Copy,
  Loader2,
  Plus,
  RefreshCw,
  ShieldCheck,
  Stethoscope,
  Trash2,
} from 'lucide-react'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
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
import { ErrorState } from '@/components/ui/error-state'
import { EmptyState } from '@/components/ui/empty-state'
import { toast } from '@/components/ui/sonner'
import { useI18n } from '@/lib/i18n'
import { formatDateIN, formatNumberIN, parseNumberIN } from '@/lib/utils'
import {
  ApiError,
  createBuyerRelationship,
  createFacility,
  createInvitation,
  createPeriod,
  createPilotMetric,
  deleteInvitation,
  diagnoseAIProviders,
  getAIStatus,
  importFactors,
  listAuditEvents,
  listBuyerRelationships,
  listFactors,
  listInvitations,
  listMembers,
  listPilotMetrics,
  reviewFactor,
  updateBuyerRelationship,
  updateCurrentOrg,
  updateMember,
} from '@/services/api'
import type {
  AuditEvent,
  BuyerRelationship,
  Facility,
  FactorVersion,
  Invitation,
  Member,
  Organisation,
  PilotMetric,
  ReportingPeriod,
  Role,
} from '@/types/platform'
import type { AIDiagnosticResult, AIStatusResponse } from '@/types/chat'

export interface WorkspaceSettingsProps {
  org: Organisation
  facilities: Facility[]
  periods: ReportingPeriod[]
  role: Role | null
  onRefreshContext: () => Promise<void> | void
}

export const WorkspaceSettings: React.FC<WorkspaceSettingsProps> = ({
  org,
  facilities,
  periods,
  role,
  onRefreshContext,
}) => {
  const { t, lang } = useI18n()
  const isOwner = role === 'owner'

  const [activeTab, setActiveTab] = useState('org')

  // Org form
  const [orgName, setOrgName] = useState(org.name)
  const [orgIndustry, setOrgIndustry] = useState(org.industry)
  const [orgState, setOrgState] = useState(org.state)
  const [orgTariff, setOrgTariff] = useState(
    org.electricity_tariff_inr !== null ? String(org.electricity_tariff_inr) : ''
  )
  const [orgBudget, setOrgBudget] = useState(
    org.available_budget_inr !== null ? String(org.available_budget_inr) : ''
  )
  const [savingOrg, setSavingOrg] = useState(false)

  // New facility
  const [facName, setFacName] = useState('')
  const [facCode, setFacCode] = useState('')
  const [facState, setFacState] = useState(org.state || '')
  const [facGrid, setFacGrid] = useState('INDIA_NATIONAL')

  // New period
  const [periodFacId, setPeriodFacId] = useState(facilities[0]?.id || '')
  const [periodLabel, setPeriodLabel] = useState('')
  const [periodStart, setPeriodStart] = useState('')
  const [periodEnd, setPeriodEnd] = useState('')
  const [periodProdQty, setPeriodProdQty] = useState('')
  const [periodProdUnit, setPeriodProdUnit] = useState('kg')

  // Lazy-loaded tab data
  const [members, setMembers] = useState<Member[]>([])
  const [invitations, setInvitations] = useState<Invitation[]>([])
  const [buyers, setBuyers] = useState<BuyerRelationship[]>([])
  const [factors, setFactors] = useState<FactorVersion[]>([])
  const [pilotMetrics, setPilotMetrics] = useState<PilotMetric[]>([])
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([])
  const [aiStatus, setAiStatus] = useState<AIStatusResponse | null>(null)
  const [aiDiag, setAiDiag] = useState<AIDiagnosticResult | null>(null)
  const [diagnosing, setDiagnosing] = useState(false)

  const [tabLoading, setTabLoading] = useState(false)
  const [tabError, setTabError] = useState<string | null>(null)
  const abortRef = useRef<AbortController | null>(null)

  // Invitation form
  const [invEmail, setInvEmail] = useState('')
  const [invRole, setInvRole] = useState<Role>('buyer_reviewer')
  const [invHours, setInvHours] = useState('72')
  const [newlyCreatedToken, setNewlyCreatedToken] = useState<string | null>(null)
  const [copiedToken, setCopiedToken] = useState(false)
  const [revokeInviteTarget, setRevokeInviteTarget] = useState<Invitation | null>(null)

  // Buyer form
  const [buyerName, setBuyerName] = useState('')
  const [buyerEmail, setBuyerEmail] = useState('')

  // Factor import
  const [factorJson, setFactorJson] = useState('')

  // Pilot metric form
  const [pilotMinutes, setPilotMinutes] = useState('')
  const [pilotUnresolved, setPilotUnresolved] = useState('')
  const [pilotFollowups, setPilotFollowups] = useState('')
  const [pilotNotes, setPilotNotes] = useState('')
  const [pilotPeriodId, setPilotPeriodId] = useState(periods[0]?.id || '')

  useEffect(() => {
    setOrgName(org.name)
    setOrgIndustry(org.industry)
    setOrgState(org.state)
    setOrgTariff(org.electricity_tariff_inr !== null ? String(org.electricity_tariff_inr) : '')
    setOrgBudget(org.available_budget_inr !== null ? String(org.available_budget_inr) : '')
  }, [org])

  useEffect(() => {
    if (!periodFacId && facilities[0]?.id) setPeriodFacId(facilities[0].id)
  }, [facilities, periodFacId])

  useEffect(() => {
    if (!pilotPeriodId && periods[0]?.id) setPilotPeriodId(periods[0].id)
  }, [periods, pilotPeriodId])

  const loadTabData = useCallback(
    async (tab: string) => {
      abortRef.current?.abort()
      const controller = new AbortController()
      abortRef.current = controller
      setTabError(null)

      if (tab === 'org' || tab === 'periods') {
        setTabLoading(false)
        return
      }

      setTabLoading(true)
      try {
        if (tab === 'team' && isOwner) {
          const [m, inv] = await Promise.all([
            listMembers({ signal: controller.signal }),
            listInvitations({ signal: controller.signal }),
          ])
          setMembers(m)
          setInvitations(inv)
        } else if (tab === 'buyers' && isOwner) {
          const [b, inv] = await Promise.all([
            listBuyerRelationships({ signal: controller.signal }),
            listInvitations({ signal: controller.signal }),
          ])
          setBuyers(b)
          setInvitations(inv)
        } else if (tab === 'factors') {
          const f = await listFactors(undefined, { signal: controller.signal })
          setFactors(f)
        } else if (tab === 'pilot') {
          const p = await listPilotMetrics(undefined, { signal: controller.signal })
          setPilotMetrics(p)
        } else if (tab === 'audit' && isOwner) {
          const ev = await listAuditEvents({ limit: 100 }, { signal: controller.signal })
          setAuditEvents(ev)
        } else if (tab === 'ai') {
          // Status endpoint NEVER calls models automatically.
          const st = await getAIStatus({ signal: controller.signal })
          setAiStatus(st)
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setTabError(err instanceof ApiError ? err.message : t('errors.network'))
      } finally {
        if (!controller.signal.aborted) setTabLoading(false)
      }
    },
    [isOwner, t]
  )

  useEffect(() => {
    loadTabData(activeTab)
    return () => abortRef.current?.abort()
  }, [activeTab, loadTabData])

  const handleSaveOrg = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!isOwner) return
    setSavingOrg(true)
    setTabError(null)
    try {
      await updateCurrentOrg({
        name: orgName.trim(),
        industry: orgIndustry.trim(),
        state: orgState.trim(),
        electricity_tariff_inr: orgTariff.trim() === '' ? null : parseNumberIN(orgTariff),
        available_budget_inr: orgBudget.trim() === '' ? null : parseNumberIN(orgBudget),
        version: org.version,
      })
      await onRefreshContext()
      toast.success(lang === 'hi' ? 'संगठन सहेजा गया।' : 'Organisation updated.')
    } catch (err) {
      setTabError(err instanceof ApiError ? err.message : t('errors.network'))
    } finally {
      setSavingOrg(false)
    }
  }

  const handleCreateFacility = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!isOwner || !facName.trim()) return
    try {
      await createFacility({
        name: facName.trim(),
        code: facCode.trim() || undefined,
        state: facState.trim() || org.state || 'India',
        industry: org.industry || 'manufacturing',
        grid_region: facGrid.trim() || 'INDIA_NATIONAL',
      })
      setFacName('')
      setFacCode('')
      setFacState('')
      await onRefreshContext()
      toast.success(lang === 'hi' ? 'सुविधा जोड़ी गई।' : 'Facility added.')
    } catch (err) {
      setTabError(err instanceof ApiError ? err.message : t('errors.network'))
    }
  }

  const handleCreatePeriod = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!periodFacId || !periodLabel.trim() || !periodStart || !periodEnd) return
    try {
      await createPeriod({
        facility_id: periodFacId,
        label: periodLabel.trim(),
        start_date: periodStart,
        end_date: periodEnd,
        production_quantity: periodProdQty.trim() === '' ? null : parseNumberIN(periodProdQty),
        production_unit: periodProdQty.trim() === '' ? null : periodProdUnit.trim() || 'kg',
      })
      setPeriodLabel('')
      setPeriodProdQty('')
      await onRefreshContext()
      toast.success(lang === 'hi' ? 'रिपोर्टिंग अवधि जोड़ी गई।' : 'Reporting period created.')
    } catch (err) {
      setTabError(err instanceof ApiError ? err.message : t('errors.network'))
    }
  }

  const handleCreateInvitation = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!isOwner) return
    setNewlyCreatedToken(null)
    try {
      const created = await createInvitation({
        email: invEmail.trim() || null,
        role: invRole,
        expires_in_hours: Number(invHours) || 72,
      })
      setInvEmail('')
      if (created.token_once) {
        setNewlyCreatedToken(created.token_once)
      }
      await loadTabData(activeTab)
      toast.success(lang === 'hi' ? 'निमंत्रण टोकन बनाया गया।' : 'Invitation created.')
    } catch (err) {
      setTabError(err instanceof ApiError ? err.message : t('errors.network'))
    }
  }

  const handleCopyToken = async () => {
    if (!newlyCreatedToken) return
    try {
      await navigator.clipboard.writeText(newlyCreatedToken)
      setCopiedToken(true)
      setTimeout(() => setCopiedToken(false), 2000)
    } catch {
      toast.error(lang === 'hi' ? 'क्लिपबोर्ड कॉपी विफल।' : 'Copy failed — select and copy manually.')
    }
  }

  const handleRevokeInvite = async () => {
    if (!revokeInviteTarget) return
    try {
      await deleteInvitation(revokeInviteTarget.id)
      setRevokeInviteTarget(null)
      await loadTabData(activeTab)
      toast.success(lang === 'hi' ? 'निमंत्रण निरस्त।' : 'Invitation revoked.')
    } catch (err) {
      setTabError(err instanceof ApiError ? err.message : t('errors.network'))
    }
  }

  const handleCreateBuyer = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!isOwner || !buyerName.trim()) return
    try {
      await createBuyerRelationship({
        buyer_name: buyerName.trim(),
        buyer_email: buyerEmail.trim() || null,
      })
      setBuyerName('')
      setBuyerEmail('')
      await loadTabData('buyers')
      toast.success(lang === 'hi' ? 'खरीदार संबंध जोड़ा गया।' : 'Buyer relationship added.')
    } catch (err) {
      setTabError(err instanceof ApiError ? err.message : t('errors.network'))
    }
  }

  const handleImportFactors = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!isOwner || !factorJson.trim()) return
    try {
      const parsed = JSON.parse(factorJson)
      const list = Array.isArray(parsed) ? parsed : [parsed]
      const res = await importFactors({ factors: list })
      setFactorJson('')
      await loadTabData('factors')
      toast.success(
        lang === 'hi'
          ? `${res.imported_count} गुणक आयात किए गए।`
          : `Imported ${res.imported_count} factor(s).`
      )
    } catch (err) {
      setTabError(
        err instanceof ApiError
          ? err.message
          : lang === 'hi'
            ? 'अमान्य JSON फ़ॉर्मेट।'
            : 'Invalid JSON payload for factor import.'
      )
    }
  }

  const handleRecordPilot = async (e: React.FormEvent) => {
    e.preventDefault()
    try {
      await createPilotMetric({
        period_id: pilotPeriodId || null,
        preparation_minutes: pilotMinutes.trim() === '' ? null : parseNumberIN(pilotMinutes),
        unresolved_differences_count:
          pilotUnresolved.trim() === '' ? null : Number(pilotUnresolved),
        buyer_followup_questions_count:
          pilotFollowups.trim() === '' ? null : Number(pilotFollowups),
        notes: pilotNotes.trim() || null,
      })
      setPilotMinutes('')
      setPilotUnresolved('')
      setPilotFollowups('')
      setPilotNotes('')
      await loadTabData('pilot')
      toast.success(lang === 'hi' ? 'पायलट माप सहेजा गया।' : 'Pilot measurement saved.')
    } catch (err) {
      setTabError(err instanceof ApiError ? err.message : t('errors.network'))
    }
  }

  const handleDiagnoseAI = async () => {
    setDiagnosing(true)
    setTabError(null)
    try {
      const result = await diagnoseAIProviders({ allow_fallback: true })
      setAiDiag(result)
      const status = await getAIStatus()
      setAiStatus(status)
    } catch (err) {
      setTabError(err instanceof ApiError ? err.message : t('errors.network'))
    } finally {
      setDiagnosing(false)
    }
  }

  const amdStatus = aiStatus?.providers?.amd_tokenlab ?? aiStatus?.amd_tokenlab
  const geminiStatus = aiStatus?.providers?.gemini ?? aiStatus?.gemini

  return (
    <div className="space-y-6">
      <PageHeader
        title={t('settings.title')}
        description={t('settings.subtitle')}
        badge={
          org.is_demo_sandbox ? (
            <StatusBadge status="illustrative" label={t('demoBanner.badge')} />
          ) : null
        }
      />

      {tabError ? <ErrorState message={tabError} /> : null}

      <Tabs value={activeTab} onValueChange={setActiveTab} className="space-y-4">
        <TabsList className="flex flex-wrap h-auto justify-start gap-1">
          <TabsTrigger value="org" className="text-xs">{t('settings.tabs.org')}</TabsTrigger>
          <TabsTrigger value="periods" className="text-xs">{t('settings.tabs.periods')}</TabsTrigger>
          {isOwner ? (
            <TabsTrigger value="team" className="text-xs">{t('settings.tabs.team')}</TabsTrigger>
          ) : null}
          {isOwner ? (
            <TabsTrigger value="buyers" className="text-xs">{t('settings.tabs.buyers')}</TabsTrigger>
          ) : null}
          <TabsTrigger value="factors" className="text-xs">{t('settings.tabs.factors')}</TabsTrigger>
          <TabsTrigger value="pilot" className="text-xs">{t('settings.tabs.pilot')}</TabsTrigger>
          {isOwner ? (
            <TabsTrigger value="audit" className="text-xs">{t('settings.tabs.audit')}</TabsTrigger>
          ) : null}
          <TabsTrigger value="ai" className="text-xs">{t('settings.tabs.ai')}</TabsTrigger>
        </TabsList>

        {/* Organisation & Facilities */}
        <TabsContent value="org" className="space-y-5">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">{t('common.organisation')}</CardTitle>
              <CardDescription className="text-xs">{t('onboarding.noTaxIdNotice')}</CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleSaveOrg} className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div className="space-y-1.5 sm:col-span-2">
                  <Label htmlFor="set-org-name">{t('onboarding.businessName')}</Label>
                  <Input
                    id="set-org-name"
                    value={orgName}
                    onChange={(e) => setOrgName(e.target.value)}
                    disabled={!isOwner}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="set-org-ind">{t('onboarding.industry')}</Label>
                  <Input
                    id="set-org-ind"
                    value={orgIndustry}
                    onChange={(e) => setOrgIndustry(e.target.value)}
                    disabled={!isOwner}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="set-org-state">{t('onboarding.state')}</Label>
                  <Input
                    id="set-org-state"
                    value={orgState}
                    onChange={(e) => setOrgState(e.target.value)}
                    disabled={!isOwner}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="set-org-tariff">{t('onboarding.electricityTariff')}</Label>
                  <Input
                    id="set-org-tariff"
                    inputMode="decimal"
                    className="tabular-nums"
                    value={orgTariff}
                    onChange={(e) => setOrgTariff(e.target.value)}
                    disabled={!isOwner}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="set-org-budget">{t('onboarding.availableBudget')}</Label>
                  <Input
                    id="set-org-budget"
                    inputMode="decimal"
                    className="tabular-nums"
                    value={orgBudget}
                    onChange={(e) => setOrgBudget(e.target.value)}
                    disabled={!isOwner}
                  />
                </div>
                {isOwner ? (
                  <div className="sm:col-span-2 flex justify-end">
                    <Button type="submit" size="sm" disabled={savingOrg}>
                      {savingOrg ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
                      {t('common.save')}
                    </Button>
                  </div>
                ) : null}
              </form>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">{t('common.facility')}</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>{t('common.facility')}</TableHead>
                    <TableHead>Code</TableHead>
                    <TableHead>{t('onboarding.state')}</TableHead>
                    <TableHead>Grid</TableHead>
                    <TableHead>{t('common.status')}</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {facilities.map((f) => (
                    <TableRow key={f.id}>
                      <TableCell className="font-medium">{f.name}</TableCell>
                      <TableCell className="font-mono text-xs">{f.code}</TableCell>
                      <TableCell>{f.state}</TableCell>
                      <TableCell className="text-xs">{f.grid_region}</TableCell>
                      <TableCell>
                        <StatusBadge status={f.active ? 'active' : 'closed'} />
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>

              {isOwner ? (
                <form
                  onSubmit={handleCreateFacility}
                  className="grid grid-cols-1 sm:grid-cols-6 gap-3 pt-3 border-t border-border items-end"
                >
                  <div className="space-y-1.5 sm:col-span-2">
                    <Label htmlFor="set-fac-name">{lang === 'hi' ? 'सुविधा नाम' : 'Facility name'}</Label>
                    <Input
                      id="set-fac-name"
                      value={facName}
                      onChange={(e) => setFacName(e.target.value)}
                      required
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="set-fac-code">Code</Label>
                    <Input
                      id="set-fac-code"
                      value={facCode}
                      onChange={(e) => setFacCode(e.target.value)}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="set-fac-state">{t('onboarding.state')}</Label>
                    <Input
                      id="set-fac-state"
                      value={facState}
                      onChange={(e) => setFacState(e.target.value)}
                      placeholder={org.state || 'India'}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="set-fac-grid">Grid</Label>
                    <Input
                      id="set-fac-grid"
                      value={facGrid}
                      onChange={(e) => setFacGrid(e.target.value)}
                    />
                  </div>
                  <Button type="submit" size="sm">
                    <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                    {t('common.add')}
                  </Button>
                </form>
              ) : null}
            </CardContent>
          </Card>
        </TabsContent>

        {/* Reporting Periods */}
        <TabsContent value="periods" className="space-y-5">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">{t('settings.tabs.periods')}</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              {periods.length === 0 ? (
                <EmptyState title={t('common.noData')} />
              ) : (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>{t('common.period')}</TableHead>
                      <TableHead>{t('common.facility')}</TableHead>
                      <TableHead>{t('common.date')}</TableHead>
                      <TableHead className="text-right">{t('onboarding.productionQty')}</TableHead>
                      <TableHead>{t('common.status')}</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {periods.map((p) => {
                      const fac = facilities.find((f) => f.id === p.facility_id)
                      return (
                        <TableRow key={p.id}>
                          <TableCell className="font-medium">{p.label}</TableCell>
                          <TableCell>{fac?.name || '—'}</TableCell>
                          <TableCell className="text-xs text-muted-foreground tabular-nums">
                            {p.start_date} → {p.end_date}
                          </TableCell>
                          <TableCell className="text-right tabular-nums">
                            {p.production_quantity !== null
                              ? `${formatNumberIN(p.production_quantity, 2)} ${p.production_unit || ''}`
                              : '—'}
                          </TableCell>
                          <TableCell>
                            <StatusBadge status={p.status} />
                          </TableCell>
                        </TableRow>
                      )
                    })}
                  </TableBody>
                </Table>
              )}

              <form
                onSubmit={handleCreatePeriod}
                className="grid grid-cols-1 sm:grid-cols-6 gap-3 pt-4 border-t border-border items-end"
              >
                <div className="space-y-1.5 sm:col-span-2">
                  <Label htmlFor="per-fac">{t('common.facility')}</Label>
                  <Select value={periodFacId} onValueChange={setPeriodFacId}>
                    <SelectTrigger id="per-fac">
                      <SelectValue placeholder={t('common.facility')} />
                    </SelectTrigger>
                    <SelectContent>
                      {facilities.map((f) => (
                        <SelectItem key={f.id} value={f.id}>
                          {f.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-1.5 sm:col-span-2">
                  <Label htmlFor="per-label">{lang === 'hi' ? 'लेबल' : 'Label'}</Label>
                  <Input
                    id="per-label"
                    value={periodLabel}
                    onChange={(e) => setPeriodLabel(e.target.value)}
                    placeholder="December 2026"
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="per-start">{lang === 'hi' ? 'प्रारंभ' : 'Start'}</Label>
                  <Input
                    id="per-start"
                    type="date"
                    value={periodStart}
                    onChange={(e) => setPeriodStart(e.target.value)}
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="per-end">{lang === 'hi' ? 'समाप्ति' : 'End'}</Label>
                  <Input
                    id="per-end"
                    type="date"
                    value={periodEnd}
                    onChange={(e) => setPeriodEnd(e.target.value)}
                    required
                  />
                </div>
                <div className="space-y-1.5 sm:col-span-2">
                  <Label htmlFor="per-qty">{t('onboarding.productionQty')}</Label>
                  <Input
                    id="per-qty"
                    inputMode="decimal"
                    className="tabular-nums"
                    value={periodProdQty}
                    onChange={(e) => setPeriodProdQty(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="per-unit">{t('common.unit')}</Label>
                  <Input
                    id="per-unit"
                    value={periodProdUnit}
                    onChange={(e) => setPeriodProdUnit(e.target.value)}
                  />
                </div>
                <div className="sm:col-span-3 flex justify-end">
                  <Button type="submit" size="sm">
                    <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                    {t('common.create')}
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>
        </TabsContent>

        {/* Team & Roles */}
        {isOwner ? (
          <TabsContent value="team" className="space-y-5">
            {tabLoading ? (
              <div className="py-8 flex items-center gap-2 text-sm text-muted-foreground">
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                {t('common.loadingSection')}
              </div>
            ) : (
              <>
                <Card>
                  <CardHeader>
                    <CardTitle className="text-base">{t('settings.tabs.team')}</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>{t('auth.fullName')}</TableHead>
                          <TableHead>{t('auth.email')}</TableHead>
                          <TableHead>{lang === 'hi' ? 'भूमिका' : 'Role'}</TableHead>
                          <TableHead>{t('common.status')}</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {members.map((m) => (
                          <TableRow key={m.id}>
                            <TableCell className="font-medium">{m.full_name}</TableCell>
                            <TableCell className="text-xs text-muted-foreground">{m.email}</TableCell>
                            <TableCell>
                              <Select
                                value={m.role}
                                onValueChange={async (nextRole) => {
                                  try {
                                    await updateMember(m.id, { role: nextRole as Role })
                                    await loadTabData('team')
                                    toast.success(lang === 'hi' ? 'भूमिका अपडेट।' : 'Role updated.')
                                  } catch (err) {
                                    setTabError(err instanceof ApiError ? err.message : t('errors.network'))
                                  }
                                }}
                              >
                                <SelectTrigger className="h-8 w-40 text-xs">
                                  <SelectValue />
                                </SelectTrigger>
                                <SelectContent>
                                  <SelectItem value="owner">{t('settings.roleOwner')}</SelectItem>
                                  <SelectItem value="operator">{t('settings.roleOperator')}</SelectItem>
                                  <SelectItem value="buyer_reviewer">{t('settings.roleBuyer')}</SelectItem>
                                </SelectContent>
                              </Select>
                            </TableCell>
                            <TableCell>
                              <StatusBadge status={m.status} />
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle className="text-base">
                      {lang === 'hi' ? 'एकल-उपयोग निमंत्रण बनाएं' : 'Create single-use invitation'}
                    </CardTitle>
                    <CardDescription className="text-xs">
                      {t('settings.inviteCopyWarning')}
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <form onSubmit={handleCreateInvitation} className="grid grid-cols-1 sm:grid-cols-4 gap-3 items-end">
                      <div className="space-y-1.5">
                        <Label htmlFor="inv-email">{t('auth.email')} ({t('common.optional')})</Label>
                        <Input
                          id="inv-email"
                          type="email"
                          value={invEmail}
                          onChange={(e) => setInvEmail(e.target.value)}
                        />
                      </div>
                      <div className="space-y-1.5">
                        <Label htmlFor="inv-role">{lang === 'hi' ? 'भूमिका' : 'Role'}</Label>
                        <Select value={invRole} onValueChange={(v) => setInvRole(v as Role)}>
                          <SelectTrigger id="inv-role">
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent>
                            <SelectItem value="operator">{t('settings.roleOperator')}</SelectItem>
                            <SelectItem value="buyer_reviewer">{t('settings.roleBuyer')}</SelectItem>
                          </SelectContent>
                        </Select>
                      </div>
                      <div className="space-y-1.5">
                        <Label htmlFor="inv-hours">{lang === 'hi' ? 'वैधता (घंटे)' : 'Expires (hours)'}</Label>
                        <Input
                          id="inv-hours"
                          type="number"
                          min={1}
                          max={720}
                          value={invHours}
                          onChange={(e) => setInvHours(e.target.value)}
                          className="tabular-nums"
                        />
                      </div>
                      <Button type="submit" size="sm">
                        <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                        {t('common.create')}
                      </Button>
                    </form>

                    {newlyCreatedToken ? (
                      <div className="rounded-lg border border-primary/40 bg-accent/40 p-3.5 space-y-2">
                        <p className="text-xs font-medium text-foreground">
                          {t('settings.inviteCopyWarning')}
                        </p>
                        <div className="flex items-center gap-2">
                          <code className="flex-1 rounded-md border border-border bg-card px-2.5 py-1.5 text-xs font-mono break-all">
                            {newlyCreatedToken}
                          </code>
                          <Button type="button" variant="outline" size="sm" onClick={handleCopyToken}>
                            {copiedToken ? (
                              <Check className="h-3.5 w-3.5" aria-hidden="true" />
                            ) : (
                              <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                            )}
                            {copiedToken ? t('common.copied') : t('common.copy')}
                          </Button>
                        </div>
                      </div>
                    ) : null}

                    {invitations.length > 0 ? (
                      <Table>
                        <TableHeader>
                          <TableRow>
                            <TableHead>{t('auth.email')}</TableHead>
                            <TableHead>{lang === 'hi' ? 'भूमिका' : 'Role'}</TableHead>
                            <TableHead>{lang === 'hi' ? 'समाप्ति' : 'Expires'}</TableHead>
                            <TableHead>{t('common.status')}</TableHead>
                            <TableHead className="text-right">{t('common.actions')}</TableHead>
                          </TableRow>
                        </TableHeader>
                        <TableBody>
                          {invitations.map((inv) => (
                            <TableRow key={inv.id}>
                              <TableCell className="text-xs">{inv.email || '—'}</TableCell>
                              <TableCell className="text-xs">{inv.role}</TableCell>
                              <TableCell className="text-xs tabular-nums">
                                {formatDateIN(inv.expires_at, lang, true)}
                              </TableCell>
                              <TableCell>
                                <StatusBadge
                                  status={
                                    inv.revoked_at
                                      ? 'revoked'
                                      : inv.accepted_at
                                        ? 'active'
                                        : 'pending'
                                  }
                                />
                              </TableCell>
                              <TableCell className="text-right">
                                {!inv.revoked_at && !inv.accepted_at ? (
                                  <Button
                                    type="button"
                                    variant="ghost"
                                    size="icon"
                                    className="h-7 w-7 text-destructive"
                                    onClick={() => setRevokeInviteTarget(inv)}
                                    aria-label={t('common.delete')}
                                  >
                                    <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                                  </Button>
                                ) : null}
                              </TableCell>
                            </TableRow>
                          ))}
                        </TableBody>
                      </Table>
                    ) : null}
                  </CardContent>
                </Card>
              </>
            )}
          </TabsContent>
        ) : null}

        {/* Buyer Relationships */}
        {isOwner ? (
          <TabsContent value="buyers" className="space-y-5">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">{t('settings.tabs.buyers')}</CardTitle>
                <CardDescription className="text-xs">
                  {t('reports.buyerAllowlistNote')}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <form onSubmit={handleCreateBuyer} className="grid grid-cols-1 sm:grid-cols-3 gap-3 items-end">
                  <div className="space-y-1.5">
                    <Label htmlFor="buyer-name">{lang === 'hi' ? 'खरीदार संगठन' : 'Buyer name'}</Label>
                    <Input
                      id="buyer-name"
                      value={buyerName}
                      onChange={(e) => setBuyerName(e.target.value)}
                      required
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="buyer-email">{t('auth.email')} ({t('common.optional')})</Label>
                    <Input
                      id="buyer-email"
                      type="email"
                      value={buyerEmail}
                      onChange={(e) => setBuyerEmail(e.target.value)}
                    />
                  </div>
                  <Button type="submit" size="sm">
                    <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                    {t('common.add')}
                  </Button>
                </form>

                {buyers.length === 0 ? (
                  <EmptyState title={t('common.noData')} />
                ) : (
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>{lang === 'hi' ? 'खरीदार' : 'Buyer'}</TableHead>
                        <TableHead>{t('auth.email')}</TableHead>
                        <TableHead>{t('common.status')}</TableHead>
                        <TableHead className="text-right">{t('common.actions')}</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {buyers.map((b) => (
                        <TableRow key={b.id}>
                          <TableCell className="font-medium">{b.buyer_name}</TableCell>
                          <TableCell className="text-xs text-muted-foreground">
                            {b.buyer_email || '—'}
                          </TableCell>
                          <TableCell>
                            <StatusBadge status={b.status} />
                          </TableCell>
                          <TableCell className="text-right">
                            {b.status !== 'revoked' ? (
                              <Button
                                type="button"
                                variant="outline"
                                size="sm"
                                className="h-7 text-xs"
                                onClick={async () => {
                                  try {
                                    await updateBuyerRelationship(b.id, { status: 'revoked' })
                                    await loadTabData('buyers')
                                  } catch (err) {
                                    setTabError(err instanceof ApiError ? err.message : t('errors.network'))
                                  }
                                }}
                              >
                                {t('reports.revokeAccess')}
                              </Button>
                            ) : null}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                )}
              </CardContent>
            </Card>
          </TabsContent>
        ) : null}

        {/* Factor Registry */}
        <TabsContent value="factors" className="space-y-5">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">{t('settings.tabs.factors')}</CardTitle>
              <CardDescription className="text-xs">{t('settings.noFactorFallback')}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {tabLoading ? (
                <div className="py-6 flex items-center gap-2 text-sm text-muted-foreground">
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  {t('common.loadingSection')}
                </div>
              ) : factors.length === 0 ? (
                <EmptyState title={t('common.noData')} />
              ) : (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Activity</TableHead>
                      <TableHead>Scope</TableHead>
                      <TableHead className="text-right">Value</TableHead>
                      <TableHead>Unit</TableHead>
                      <TableHead>Version</TableHead>
                      <TableHead>Type</TableHead>
                      <TableHead>{t('common.status')}</TableHead>
                      {isOwner ? <TableHead className="text-right">{t('common.actions')}</TableHead> : null}
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {factors.map((f, idx) => (
                      <TableRow key={f.id ?? `${f.code}-${f.version_tag}-${idx}`}>
                        <TableCell>
                          <div className="font-medium">{f.activity}</div>
                          <div className="text-[11px] text-muted-foreground font-mono">{f.code}</div>
                        </TableCell>
                        <TableCell className="tabular-nums text-xs">S{f.scope}</TableCell>
                        <TableCell className="text-right font-mono tabular-nums">
                          {String(f.value)}
                        </TableCell>
                        <TableCell className="text-xs">{f.unit}</TableCell>
                        <TableCell className="text-xs">{f.version_tag}</TableCell>
                        <TableCell>
                          <StatusBadge status={f.is_illustrative ? 'illustrative' : 'verified'} label={f.is_illustrative ? 'Illustrative' : 'Reference'} />
                        </TableCell>
                        <TableCell>
                          <StatusBadge status={f.review_status} />
                        </TableCell>
                        {isOwner ? (
                          <TableCell className="text-right">
                            {f.id && f.org_id && f.review_status !== 'approved' ? (
                              <Button
                                type="button"
                                variant="outline"
                                size="sm"
                                className="h-7 text-xs"
                                onClick={async () => {
                                  try {
                                    await reviewFactor(f.id!, { review_status: 'approved' })
                                    await loadTabData('factors')
                                  } catch (err) {
                                    setTabError(err instanceof ApiError ? err.message : t('errors.network'))
                                  }
                                }}
                              >
                                {t('common.confirm')}
                              </Button>
                            ) : null}
                          </TableCell>
                        ) : null}
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )}

              {isOwner ? (
                <form onSubmit={handleImportFactors} className="space-y-2 pt-4 border-t border-border">
                  <Label htmlFor="factor-import-json">
                    {lang === 'hi' ? 'संगठन गुणक JSON आयात' : 'Import custom factor JSON'}
                  </Label>
                  <Textarea
                    id="factor-import-json"
                    value={factorJson}
                    onChange={(e) => setFactorJson(e.target.value)}
                    placeholder='[{"code":"custom_fuel","activity":"Custom fuel","scope":1,"category":"fuel","geography":"India","unit":"kg CO2e/kg","year":2026,"value":2.1,"ghg_basis":"CO2e","version_tag":"Org v1","is_illustrative":false}]'
                    className="font-mono text-xs min-h-[84px]"
                  />
                  <div className="flex justify-end">
                    <Button type="submit" variant="outline" size="sm" disabled={!factorJson.trim()}>
                      {t('common.import')}
                    </Button>
                  </div>
                </form>
              ) : null}
            </CardContent>
          </Card>
        </TabsContent>

        {/* Pilot Measurements */}
        <TabsContent value="pilot" className="space-y-5">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">{t('settings.tabs.pilot')}</CardTitle>
              <CardDescription className="text-xs">{t('settings.pilotNote')}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <form onSubmit={handleRecordPilot} className="grid grid-cols-1 sm:grid-cols-4 gap-3 items-end">
                <div className="space-y-1.5">
                  <Label htmlFor="pm-period">{t('common.period')}</Label>
                  <Select value={pilotPeriodId} onValueChange={setPilotPeriodId}>
                    <SelectTrigger id="pm-period">
                      <SelectValue placeholder={t('common.period')} />
                    </SelectTrigger>
                    <SelectContent>
                      {periods.map((p) => (
                        <SelectItem key={p.id} value={p.id}>
                          {p.label}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="pm-min">{lang === 'hi' ? 'तैयारी समय (मिनट)' : 'Prep minutes'}</Label>
                  <Input
                    id="pm-min"
                    inputMode="decimal"
                    className="tabular-nums"
                    value={pilotMinutes}
                    onChange={(e) => setPilotMinutes(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="pm-diff">{lang === 'hi' ? 'अनसुलझे अंतर' : 'Unresolved diffs'}</Label>
                  <Input
                    id="pm-diff"
                    type="number"
                    min={0}
                    className="tabular-nums"
                    value={pilotUnresolved}
                    onChange={(e) => setPilotUnresolved(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="pm-q">{lang === 'hi' ? 'खरीदार अनुवर्ती प्रश्न' : 'Buyer follow-ups'}</Label>
                  <Input
                    id="pm-q"
                    type="number"
                    min={0}
                    className="tabular-nums"
                    value={pilotFollowups}
                    onChange={(e) => setPilotFollowups(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5 sm:col-span-3">
                  <Label htmlFor="pm-notes">{t('common.notes')}</Label>
                  <Input
                    id="pm-notes"
                    value={pilotNotes}
                    onChange={(e) => setPilotNotes(e.target.value)}
                  />
                </div>
                <Button type="submit" size="sm">
                  {t('common.save')}
                </Button>
              </form>

              {pilotMetrics.length === 0 ? (
                <EmptyState title={t('common.noData')} />
              ) : (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>{t('common.date')}</TableHead>
                      <TableHead className="text-right">Prep min</TableHead>
                      <TableHead className="text-right">Unresolved diffs</TableHead>
                      <TableHead className="text-right">Buyer follow-ups</TableHead>
                      <TableHead>{t('common.notes')}</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {pilotMetrics.map((pm) => (
                      <TableRow key={pm.id}>
                        <TableCell className="text-xs tabular-nums">
                          {formatDateIN(pm.created_at, lang)}
                        </TableCell>
                        <TableCell className="text-right tabular-nums">
                          {pm.preparation_minutes !== null ? formatNumberIN(pm.preparation_minutes, 1) : '—'}
                        </TableCell>
                        <TableCell className="text-right tabular-nums">
                          {pm.unresolved_differences_count ?? '—'}
                        </TableCell>
                        <TableCell className="text-right tabular-nums">
                          {pm.buyer_followup_questions_count ?? '—'}
                        </TableCell>
                        <TableCell className="text-xs text-muted-foreground">{pm.notes || '—'}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        {/* Audit Log */}
        {isOwner ? (
          <TabsContent value="audit" className="space-y-4">
            <Card>
              <CardHeader className="flex flex-row items-center justify-between">
                <div>
                  <CardTitle className="text-base">{t('settings.tabs.audit')}</CardTitle>
                  <CardDescription className="text-xs flex items-center gap-1.5 mt-0.5">
                    <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                    {lang === 'hi'
                      ? 'सभी गुप्त कुंजियाँ, टोकन और कच्चे दस्तावेज़ ऑडिट लॉग से बाहर रहते हैं।'
                      : 'Secrets, tokens, and raw documents are excluded from audit logs.'}
                  </CardDescription>
                </div>
                <Button variant="outline" size="sm" onClick={() => loadTabData('audit')}>
                  <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                  {t('common.refresh')}
                </Button>
              </CardHeader>
              <CardContent>
                {auditEvents.length === 0 ? (
                  <EmptyState title={t('common.noData')} />
                ) : (
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>{t('common.date')}</TableHead>
                        <TableHead>Action</TableHead>
                        <TableHead>Entity</TableHead>
                        <TableHead>Summary</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {auditEvents.map((ev) => (
                        <TableRow key={ev.id}>
                          <TableCell className="text-xs tabular-nums whitespace-nowrap">
                            {formatDateIN(ev.created_at, lang, true)}
                          </TableCell>
                          <TableCell className="font-mono text-xs">{ev.action}</TableCell>
                          <TableCell className="text-xs">{ev.entity_type}</TableCell>
                          <TableCell className="text-xs text-muted-foreground">{ev.summary_safe}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                )}
              </CardContent>
            </Card>
          </TabsContent>
        ) : null}

        {/* AI Provider Status */}
        <TabsContent value="ai" className="space-y-4">
          <Card>
            <CardHeader className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
              <div>
                <CardTitle className="text-base">{t('settings.tabs.ai')}</CardTitle>
                <CardDescription className="text-xs">{t('settings.diagnoseAiNote')}</CardDescription>
              </div>
              {isOwner ? (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={handleDiagnoseAI}
                  disabled={diagnosing}
                >
                  {diagnosing ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  ) : (
                    <Stethoscope className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  {t('settings.diagnoseAi')}
                </Button>
              ) : null}
            </CardHeader>
            <CardContent className="space-y-4">
              {tabLoading ? (
                <div className="py-6 flex items-center gap-2 text-sm text-muted-foreground">
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  {t('common.loadingSection')}
                </div>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div className="rounded-lg border border-border p-4 space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-semibold text-foreground">
                        AMD Token Lab (Primary)
                      </span>
                      <StatusBadge status={amdStatus?.state ?? 'manual_mode'} />
                    </div>
                    <dl className="text-xs space-y-1 text-muted-foreground">
                      <div className="flex justify-between">
                        <dt>Model</dt>
                        <dd className="font-mono text-foreground">{amdStatus?.model || '—'}</dd>
                      </div>
                      <div className="flex justify-between">
                        <dt>Configured</dt>
                        <dd>{amdStatus?.configured ? t('common.yes') : t('common.no')}</dd>
                      </div>
                      <div className="flex justify-between">
                        <dt>Last success</dt>
                        <dd className="tabular-nums">
                          {amdStatus?.last_success_at
                            ? formatDateIN(amdStatus.last_success_at, lang, true)
                            : '—'}
                        </dd>
                      </div>
                      {amdStatus?.last_error_code ? (
                        <div className="flex justify-between">
                          <dt>Last error</dt>
                          <dd className="font-mono text-destructive">{amdStatus.last_error_code}</dd>
                        </div>
                      ) : null}
                    </dl>
                  </div>

                  <div className="rounded-lg border border-border p-4 space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-semibold text-foreground">
                        Google Gemini (Optional fallback)
                      </span>
                      <StatusBadge status={geminiStatus?.state ?? 'manual_mode'} />
                    </div>
                    <dl className="text-xs space-y-1 text-muted-foreground">
                      <div className="flex justify-between">
                        <dt>Model</dt>
                        <dd className="font-mono text-foreground">{geminiStatus?.model || '—'}</dd>
                      </div>
                      <div className="flex justify-between">
                        <dt>Configured</dt>
                        <dd>{geminiStatus?.configured ? t('common.yes') : t('common.no')}</dd>
                      </div>
                      <div className="flex justify-between">
                        <dt>Last success</dt>
                        <dd className="tabular-nums">
                          {geminiStatus?.last_success_at
                            ? formatDateIN(geminiStatus.last_success_at, lang, true)
                            : '—'}
                        </dd>
                      </div>
                      {geminiStatus?.last_error_code ? (
                        <div className="flex justify-between">
                          <dt>Last error</dt>
                          <dd className="font-mono text-destructive">{geminiStatus.last_error_code}</dd>
                        </div>
                      ) : null}
                    </dl>
                  </div>
                </div>
              )}

              {aiDiag ? (
                <div className="rounded-lg border border-border bg-muted/40 p-3.5 space-y-1.5 text-xs">
                  <div className="font-medium text-foreground">
                    Manual diagnostic checked: {formatDateIN(aiDiag.checked_at, lang, true)}
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-muted-foreground">
                    <div>
                      AMD Token Lab:{' '}
                      <span className="text-foreground font-medium">
                        {aiDiag.amd_tokenlab?.reachable ? 'Reachable' : aiDiag.amd_tokenlab?.state || 'Not reachable'}
                      </span>
                      {aiDiag.amd_tokenlab?.latency_ms != null
                        ? ` (${aiDiag.amd_tokenlab.latency_ms} ms)`
                        : ''}
                    </div>
                    <div>
                      Gemini:{' '}
                      <span className="text-foreground font-medium">
                        {aiDiag.gemini?.reachable ? 'Reachable' : aiDiag.gemini?.state || 'Not reachable'}
                      </span>
                      {aiDiag.gemini?.latency_ms != null
                        ? ` (${aiDiag.gemini.latency_ms} ms)`
                        : ''}
                    </div>
                  </div>
                </div>
              ) : null}
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>

      <AlertDialog
        open={Boolean(revokeInviteTarget)}
        onOpenChange={(open) => !open && setRevokeInviteTarget(null)}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              {lang === 'hi' ? 'निमंत्रण निरस्त करें?' : 'Revoke invitation?'}
            </AlertDialogTitle>
            <AlertDialogDescription>
              {lang === 'hi'
                ? 'निरस्त किया गया टोकन अब उपयोग नहीं किया जा सकता।'
                : 'This single-use invitation token will no longer be accepted.'}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>{t('common.cancel')}</AlertDialogCancel>
            <AlertDialogAction onClick={handleRevokeInvite}>{t('common.confirm')}</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}
