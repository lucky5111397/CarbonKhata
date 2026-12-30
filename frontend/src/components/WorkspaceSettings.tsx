import React, { useState, useEffect, useCallback, useRef } from 'react'
import {
  Check,
  ChevronDown,
  Copy,
  Loader2,
  Lock,
  Pencil,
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
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Badge } from '@/components/ui/badge'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from '@/components/ui/collapsible'
import { PageHeader } from '@/components/ui/page-header'
import { StatusBadge } from '@/components/ui/status-badge'
import { ErrorState } from '@/components/ui/error-state'
import { EmptyState } from '@/components/ui/empty-state'
import { toast } from '@/components/ui/sonner'
import { useI18n } from '@/lib/i18n'
import { aiProviderErrorKey, aiProviderNameKey } from '@/lib/ai-copy'
import { formatDateIN, formatNumberIN, parseNumberIN } from '@/lib/utils'
import {
  ApiError,
  adoptReferenceFactor,
  createBuyerRelationship,
  createFacility,
  createFactor,
  createInvitation,
  createPeriod,
  createPilotMetric,
  deleteInvitation,
  diagnoseAIProviders,
  getAIStatus,
  getFactorAuditGuidance,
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
  updatePeriod,
} from '@/services/api'
import type {
  AuditEvent,
  BuyerRelationship,
  Facility,
  FactorAuditGuidanceResponse,
  FactorVerificationState,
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
  const [periodRevenue, setPeriodRevenue] = useState('')
  const [periodBoundary, setPeriodBoundary] = useState('')
  const [periodMix, setPeriodMix] = useState('')

  // Edit period dialog
  const [editingPeriod, setEditingPeriod] = useState<ReportingPeriod | null>(null)
  const [editPerLabel, setEditPerLabel] = useState('')
  const [editPerStart, setEditPerStart] = useState('')
  const [editPerEnd, setEditPerEnd] = useState('')
  const [editPerQty, setEditPerQty] = useState('')
  const [editPerUnit, setEditPerUnit] = useState('kg')
  const [editPerRevenue, setEditPerRevenue] = useState('')
  const [editPerBoundary, setEditPerBoundary] = useState('')
  const [editPerMix, setEditPerMix] = useState('')
  const [savingPeriod, setSavingPeriod] = useState(false)

  // Lazy-loaded tab data
  const [members, setMembers] = useState<Member[]>([])
  const [invitations, setInvitations] = useState<Invitation[]>([])
  const [buyers, setBuyers] = useState<BuyerRelationship[]>([])
  const [factors, setFactors] = useState<FactorVersion[]>([])
  const [factorGuidance, setFactorGuidance] = useState<FactorAuditGuidanceResponse | null>(null)
  const [guidanceOpen, setGuidanceOpen] = useState(false)
  const [adoptingKey, setAdoptingKey] = useState<string | null>(null)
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
  const [invBuyerRelId, setInvBuyerRelId] = useState<string>('__none__')
  const [invHours, setInvHours] = useState('72')
  const [newlyCreatedToken, setNewlyCreatedToken] = useState<string | null>(null)
  const [copiedToken, setCopiedToken] = useState(false)
  const [copiedLink, setCopiedLink] = useState(false)
  const [revokeInviteTarget, setRevokeInviteTarget] = useState<Invitation | null>(null)

  // Buyer form
  const [buyerName, setBuyerName] = useState('')
  const [buyerEmail, setBuyerEmail] = useState('')

  // Factor create form & collapsible JSON import
  const [factorCode, setFactorCode] = useState('')
  const [factorActivity, setFactorActivity] = useState('')
  const [factorScope, setFactorScope] = useState<'1' | '2' | '3'>('2')
  const [factorCategory, setFactorCategory] = useState('electricity')
  const [factorGeo, setFactorGeo] = useState('India')
  const [factorUnit, setFactorUnit] = useState('kWh')
  const [factorYear, setFactorYear] = useState(String(new Date().getFullYear()))
  const [factorValue, setFactorValue] = useState('')
  const [factorGhgBasis, setFactorGhgBasis] = useState('CO2e')
  const [factorPub, setFactorPub] = useState('')
  const [factorCitation, setFactorCitation] = useState('')
  const [factorUrl, setFactorUrl] = useState('')
  const [factorEffFrom, setFactorEffFrom] = useState(`${new Date().getFullYear()}-01-01`)
  const [factorEffTo, setFactorEffTo] = useState('')
  const [factorVerTag, setFactorVerTag] = useState('Org v1')
  const [factorPageOrTable, setFactorPageOrTable] = useState('')
  const [factorOrigUnit, setFactorOrigUnit] = useState('')
  const [factorConvFactor, setFactorConvFactor] = useState('')
  const [factorConvNote, setFactorConvNote] = useState('')
  const [factorMethodology, setFactorMethodology] = useState('')
  const [factorVerState, setFactorVerState] = useState<FactorVerificationState>('org_custom')
  const [factorBiogenicMemo, setFactorBiogenicMemo] = useState('')
  const [factorIllustrative, setFactorIllustrative] = useState(false)
  const [creatingFactor, setCreatingFactor] = useState(false)
  const [factorJsonOpen, setFactorJsonOpen] = useState(false)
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
          const [m, inv, b] = await Promise.all([
            listMembers({ signal: controller.signal }),
            listInvitations({ signal: controller.signal }),
            listBuyerRelationships({ signal: controller.signal }),
          ])
          setMembers(m)
          setInvitations(inv)
          setBuyers(b)
        } else if (tab === 'buyers' && isOwner) {
          const [b, inv] = await Promise.all([
            listBuyerRelationships({ signal: controller.signal }),
            listInvitations({ signal: controller.signal }),
          ])
          setBuyers(b)
          setInvitations(inv)
        } else if (tab === 'factors') {
          const [f, g] = await Promise.all([
            listFactors(undefined, { signal: controller.signal }),
            getFactorAuditGuidance({ signal: controller.signal }).catch(() => null),
          ])
          setFactors(f)
          if (g) setFactorGuidance(g)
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
    setTabError(null)
    const revParsed = periodRevenue.trim() === '' ? null : parseNumberIN(periodRevenue)
    if (periodRevenue.trim() !== '' && (revParsed === null || revParsed < 0)) {
      setTabError(
        lang === 'hi'
          ? 'अवधि राजस्व शून्य या धनात्मक संख्या होनी चाहिए।'
          : 'Period revenue must be zero or a positive number.'
      )
      return
    }
    try {
      await createPeriod({
        facility_id: periodFacId,
        label: periodLabel.trim(),
        start_date: periodStart,
        end_date: periodEnd,
        production_quantity: periodProdQty.trim() === '' ? null : parseNumberIN(periodProdQty),
        production_unit: periodProdQty.trim() === '' ? null : periodProdUnit.trim() || 'kg',
        revenue_inr: revParsed,
        boundary_note: periodBoundary.trim() || null,
        product_mix_note: periodMix.trim() || null,
      })
      setPeriodLabel('')
      setPeriodProdQty('')
      setPeriodRevenue('')
      setPeriodBoundary('')
      setPeriodMix('')
      await onRefreshContext()
      toast.success(lang === 'hi' ? 'रिपोर्टिंग अवधि जोड़ी गई।' : 'Reporting period created.')
    } catch (err) {
      setTabError(err instanceof ApiError ? err.message : t('errors.network'))
    }
  }

  const openEditPeriod = (p: ReportingPeriod) => {
    setEditingPeriod(p)
    setEditPerLabel(p.label)
    setEditPerStart(p.start_date)
    setEditPerEnd(p.end_date)
    setEditPerQty(p.production_quantity !== null && p.production_quantity !== undefined ? String(p.production_quantity) : '')
    setEditPerUnit(p.production_unit || 'kg')
    setEditPerRevenue(p.revenue_inr !== null && p.revenue_inr !== undefined ? String(p.revenue_inr) : '')
    setEditPerBoundary(p.boundary_note || '')
    setEditPerMix(p.product_mix_note || '')
  }

  const handleSavePeriodEdit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!editingPeriod) return
    setTabError(null)
    const revVal = editPerRevenue.trim() === '' ? null : parseNumberIN(editPerRevenue)
    if (editPerRevenue.trim() !== '' && (revVal === null || revVal < 0)) {
      setTabError(
        lang === 'hi'
          ? 'अवधि राजस्व शून्य या धनात्मक संख्या होनी चाहिए।'
          : 'Period revenue must be zero or a positive number.'
      )
      return
    }
    const qtyVal = editPerQty.trim() === '' ? null : parseNumberIN(editPerQty)
    setSavingPeriod(true)
    try {
      await updatePeriod(editingPeriod.id, {
        label: editPerLabel.trim(),
        start_date: editPerStart,
        end_date: editPerEnd,
        production_quantity: qtyVal,
        production_unit: qtyVal !== null ? editPerUnit.trim() || 'kg' : null,
        revenue_inr: revVal,
        boundary_note: editPerBoundary.trim() || null,
        product_mix_note: editPerMix.trim() || null,
        version: editingPeriod.version,
      })
      setEditingPeriod(null)
      await onRefreshContext()
      toast.success(lang === 'hi' ? 'रिपोर्टिंग अवधि अपडेट।' : 'Reporting period updated.')
    } catch (err) {
      setTabError(err instanceof ApiError ? err.message : t('errors.network'))
    } finally {
      setSavingPeriod(false)
    }
  }

  const handleAdoptReference = async (f: FactorVersion) => {
    const key = `${f.code}:${f.version_tag}`
    setAdoptingKey(key)
    setTabError(null)
    try {
      await adoptReferenceFactor({ code: f.code, version_tag: f.version_tag })
      await loadTabData('factors')
      await onRefreshContext()
      toast.success(t('settings.adoptReferenceSuccess'))
    } catch (err) {
      setTabError(err instanceof ApiError ? err.message : t('errors.network'))
    } finally {
      setAdoptingKey(null)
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
        buyer_relationship_id:
          invRole === 'buyer_reviewer' && invBuyerRelId !== '__none__' ? invBuyerRelId : null,
        expires_in_hours: Number(invHours) || 72,
      })
      setInvEmail('')
      setInvBuyerRelId('__none__')
      if (created.token_once) {
        setNewlyCreatedToken(created.token_once)
      }
      await loadTabData(activeTab)
      toast.success(lang === 'hi' ? 'निमंत्रण टोकन बनाया गया।' : 'Invitation created.')
    } catch (err) {
      setTabError(err instanceof ApiError ? err.message : t('errors.network'))
    }
  }

  const inviteLinkUrl =
    newlyCreatedToken && typeof window !== 'undefined'
      ? `${window.location.origin}${window.location.pathname}?invite=${encodeURIComponent(newlyCreatedToken)}`
      : null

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

  const handleCopyLink = async () => {
    if (!inviteLinkUrl) return
    try {
      await navigator.clipboard.writeText(inviteLinkUrl)
      setCopiedLink(true)
      setTimeout(() => setCopiedLink(false), 2000)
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

  const handleCreateFactor = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!isOwner) return
    setTabError(null)
    const numVal = parseNumberIN(factorValue)
    const numYear = Number(factorYear)
    if (
      !factorCode.trim() ||
      !factorActivity.trim() ||
      !factorUnit.trim() ||
      numVal === null ||
      numVal < 0 ||
      !Number.isFinite(numYear)
    ) {
      setTabError(t('errors.validation'))
      return
    }
    setCreatingFactor(true)
    try {
      await createFactor({
        code: factorCode.trim(),
        activity: factorActivity.trim(),
        scope: Number(factorScope) as 1 | 2 | 3,
        category: factorCategory.trim() || 'custom',
        geography: factorGeo.trim() || 'India',
        unit: factorUnit.trim(),
        year: Math.round(numYear),
        value: numVal,
        ghg_basis: factorGhgBasis.trim() || 'CO2e',
        publication: factorPub.trim() || 'Organisation Custom Factor',
        source_citation: factorCitation.trim() || 'User-provided factor source citation',
        source_url: factorUrl.trim() || null,
        effective_from: factorEffFrom || `${Math.round(numYear)}-01-01`,
        effective_to: factorEffTo || null,
        version_tag: factorVerTag.trim() || 'Org v1',
        page_or_table: factorPageOrTable.trim() || null,
        original_unit: factorOrigUnit.trim() || null,
        conversion_factor: factorConvFactor.trim() === '' ? null : parseNumberIN(factorConvFactor),
        conversion_note: factorConvNote.trim() || null,
        methodology: factorMethodology.trim() || null,
        verification_state: factorVerState,
        biogenic_co2_memo_per_unit:
          factorBiogenicMemo.trim() === '' ? null : parseNumberIN(factorBiogenicMemo),
        is_illustrative: factorIllustrative,
      })
      setFactorCode('')
      setFactorActivity('')
      setFactorValue('')
      setFactorPub('')
      setFactorCitation('')
      setFactorUrl('')
      setFactorEffTo('')
      setFactorPageOrTable('')
      setFactorOrigUnit('')
      setFactorConvFactor('')
      setFactorConvNote('')
      setFactorMethodology('')
      setFactorVerState('org_custom')
      setFactorBiogenicMemo('')
      setFactorIllustrative(false)
      await loadTabData('factors')
      await onRefreshContext()
      toast.success(
        lang === 'hi'
          ? 'ड्राफ्ट गुणक जोड़ा गया। गणना हेतु स्वीकृत करें।'
          : 'Draft emission factor created. Approve it to use in calculations.'
      )
    } catch (err) {
      setTabError(err instanceof ApiError ? err.message : t('errors.network'))
    } finally {
      setCreatingFactor(false)
    }
  }

  const handleImportFactors = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!isOwner || !factorJson.trim()) return
    try {
      const parsed = JSON.parse(factorJson)
      const list = Array.isArray(parsed) ? parsed : [parsed]
      const res = await importFactors({ factors: list })
      const count = res.created_count ?? res.imported_count ?? 0
      const skippedCount = res.skipped?.length ?? 0
      setFactorJson('')
      await loadTabData('factors')
      await onRefreshContext()
      toast.success(
        lang === 'hi'
          ? `${count} गुणक आयात किए गए${skippedCount ? `, ${skippedCount} छोड़े गए` : ''}।`
          : `Imported ${count} factor(s)${skippedCount ? `, skipped ${skippedCount} duplicate(s)` : ''}.`
      )
    } catch (err) {
      setTabError(
        err instanceof ApiError
          ? err.message
          : t('settings.factorImportInvalid')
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
    setAiDiag(null)
    setTabError(null)
    try {
      const result = await diagnoseAIProviders({ allow_fallback: true })
      setAiDiag(result)
      setAiStatus(result.status)
    } catch (err) {
      setTabError(err instanceof DOMException && err.name === 'TimeoutError'
        ? t('assistant.errors.requestTimeout')
        : t('errors.network'))
    } finally {
      setDiagnosing(false)
    }
  }

  const providerNames = ['amd_tokenlab', 'gemini'] as const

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
                      <TableCell>{f.state || '—'}</TableCell>
                      <TableCell className="text-xs">{f.grid_region || 'INDIA_NATIONAL'}</TableCell>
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
                      <TableHead className="hidden lg:table-cell text-right">
                        {t('settings.periodRevenueInr')}
                      </TableHead>
                      <TableHead className="hidden xl:table-cell">
                        {t('settings.periodBoundaryNote')}
                      </TableHead>
                      <TableHead>{t('common.status')}</TableHead>
                      <TableHead className="text-right">{t('common.actions')}</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {periods.map((p) => {
                      const fac = facilities.find((f) => f.id === p.facility_id)
                      return (
                        <TableRow key={p.id}>
                          <TableCell className="font-medium">
                            <div>{p.label}</div>
                            {p.product_mix_note ? (
                              <div className="text-[11px] text-muted-foreground">
                                {p.product_mix_note}
                              </div>
                            ) : null}
                          </TableCell>
                          <TableCell>{fac?.name || '—'}</TableCell>
                          <TableCell className="text-xs text-muted-foreground tabular-nums">
                            {p.start_date} → {p.end_date}
                          </TableCell>
                          <TableCell className="text-right tabular-nums">
                            {p.production_quantity !== null
                              ? `${formatNumberIN(p.production_quantity, 2)} ${p.production_unit || ''}`
                              : '—'}
                          </TableCell>
                          <TableCell className="hidden lg:table-cell text-right tabular-nums text-xs">
                            {p.revenue_inr !== null && p.revenue_inr !== undefined ? (
                              <span title={t('settings.periodRevenuePrivate')}>
                                ₹{formatNumberIN(p.revenue_inr, 0)}
                              </span>
                            ) : (
                              '—'
                            )}
                          </TableCell>
                          <TableCell className="hidden xl:table-cell text-xs text-muted-foreground max-w-[200px] truncate">
                            {p.boundary_note || '—'}
                          </TableCell>
                          <TableCell>
                            <StatusBadge status={p.status} />
                          </TableCell>
                          <TableCell className="text-right">
                            <Button
                              type="button"
                              variant="ghost"
                              size="icon"
                              className="h-7 w-7"
                              onClick={() => openEditPeriod(p)}
                              aria-label={`${t('common.edit')} ${p.label}`}
                            >
                              <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                            </Button>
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
                <div className="space-y-1.5 sm:col-span-3">
                  <Label htmlFor="per-rev" className="flex items-center gap-1.5">
                    <Lock className="h-3 w-3 text-muted-foreground" aria-hidden="true" />
                    <span>{t('settings.periodRevenueInr')}</span>
                  </Label>
                  <Input
                    id="per-rev"
                    inputMode="decimal"
                    className="tabular-nums"
                    value={periodRevenue}
                    onChange={(e) => setPeriodRevenue(e.target.value)}
                    placeholder={t('settings.periodRevenuePrivate')}
                  />
                </div>
                <div className="space-y-1.5 sm:col-span-3">
                  <Label htmlFor="per-boundary">{t('settings.periodBoundaryNote')}</Label>
                  <Input
                    id="per-boundary"
                    value={periodBoundary}
                    onChange={(e) => setPeriodBoundary(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5 sm:col-span-3">
                  <Label htmlFor="per-mix">{t('settings.periodProductMixNote')}</Label>
                  <Input
                    id="per-mix"
                    value={periodMix}
                    onChange={(e) => setPeriodMix(e.target.value)}
                  />
                </div>
                <div className="sm:col-span-6 flex justify-end">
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
                    <form onSubmit={handleCreateInvitation} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 items-end">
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
                      {invRole === 'buyer_reviewer' ? (
                        <div className="space-y-1.5">
                          <Label htmlFor="inv-buyer-rel">{t('settings.buyerRelationshipLabel')}</Label>
                          <Select value={invBuyerRelId} onValueChange={setInvBuyerRelId}>
                            <SelectTrigger id="inv-buyer-rel">
                              <SelectValue placeholder={t('common.optional')} />
                            </SelectTrigger>
                            <SelectContent>
                              <SelectItem value="__none__">{t('common.none')}</SelectItem>
                              {buyers
                                .filter((b) => b.status === 'approved' || b.status === 'active' || b.status === 'pending')
                                .map((b) => (
                                  <SelectItem key={b.id} value={b.id}>
                                    {b.buyer_name} ({b.status})
                                  </SelectItem>
                                ))}
                            </SelectContent>
                          </Select>
                        </div>
                      ) : null}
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
                      <div className="rounded-lg border border-primary/40 bg-accent/40 p-3.5 space-y-2.5">
                        <p className="text-xs font-medium text-foreground">
                          {t('settings.inviteCopyWarning')}
                        </p>
                        <div className="flex flex-wrap items-center gap-2">
                          <code className="flex-1 min-w-[200px] rounded-md border border-border bg-card px-2.5 py-1.5 text-xs font-mono break-all">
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
                          {inviteLinkUrl ? (
                            <Button type="button" variant="outline" size="sm" onClick={handleCopyLink}>
                              {copiedLink ? (
                                <Check className="h-3.5 w-3.5" aria-hidden="true" />
                              ) : (
                                <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                              )}
                              {copiedLink ? t('common.copied') : t('settings.copyInviteLink')}
                            </Button>
                          ) : null}
                        </div>
                        {inviteLinkUrl ? (
                          <p className="text-[11px] font-mono text-muted-foreground break-all">
                            {inviteLinkUrl}
                          </p>
                        ) : null}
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
                            <div className="inline-flex flex-wrap items-center justify-end gap-1.5">
                              {b.status === 'pending' ? (
                                <>
                                  <Button
                                    type="button"
                                    size="sm"
                                    className="h-7 text-xs"
                                    onClick={async () => {
                                      try {
                                        await updateBuyerRelationship(b.id, { status: 'approved' })
                                        await loadTabData('buyers')
                                        toast.success(t('statuses.approved'))
                                      } catch (err) {
                                        setTabError(err instanceof ApiError ? err.message : t('errors.network'))
                                      }
                                    }}
                                  >
                                    {t('settings.approveRelationship')}
                                  </Button>
                                  <Button
                                    type="button"
                                    variant="outline"
                                    size="sm"
                                    className="h-7 text-xs text-destructive"
                                    onClick={async () => {
                                      try {
                                        await updateBuyerRelationship(b.id, { status: 'rejected' })
                                        await loadTabData('buyers')
                                        toast.success(t('statuses.rejected'))
                                      } catch (err) {
                                        setTabError(err instanceof ApiError ? err.message : t('errors.network'))
                                      }
                                    }}
                                  >
                                    {t('settings.rejectRelationship')}
                                  </Button>
                                </>
                              ) : null}
                              {b.status === 'approved' || b.status === 'active' ? (
                                <Button
                                  type="button"
                                  variant="outline"
                                  size="sm"
                                  className="h-7 text-xs text-destructive"
                                  onClick={async () => {
                                    try {
                                      await updateBuyerRelationship(b.id, { status: 'revoked' })
                                      await loadTabData('buyers')
                                      toast.success(t('statuses.revoked'))
                                    } catch (err) {
                                      setTabError(err instanceof ApiError ? err.message : t('errors.network'))
                                    }
                                  }}
                                >
                                  {t('reports.revokeAccess')}
                                </Button>
                              ) : null}
                            </div>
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
                    {factors.map((f, idx) => {
                      const safeUrl =
                        f.source_url && /^https?:\/\//i.test(f.source_url.trim())
                          ? f.source_url.trim()
                          : null
                      return (
                        <TableRow key={f.id ?? `${f.code}-${f.version_tag}-${idx}`}>
                          <TableCell>
                            <div className="font-medium">{f.activity}</div>
                            <div className="text-[11px] text-muted-foreground font-mono">
                              {f.code}
                              {f.immutable ? ' · locked' : ''}
                            </div>
                            {f.source_citation ? (
                              <div className="text-[11px] text-muted-foreground max-w-xs truncate" title={f.source_citation}>
                                {safeUrl ? (
                                  <a
                                    href={safeUrl}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="text-primary hover:underline"
                                  >
                                    {f.publication || f.source_citation}
                                  </a>
                                ) : (
                                  f.publication || f.source_citation
                                )}
                              </div>
                            ) : null}
                            {(f.page_or_table || f.methodology || f.conversion_note || f.applicability_status) ? (
                              <div className="flex flex-wrap gap-1 pt-0.5 text-[10px] text-muted-foreground">
                                {f.applicability_status ? (
                                  <Badge variant="outline" className="text-[10px] font-mono">
                                    {f.applicability_status}
                                  </Badge>
                                ) : null}
                                {f.page_or_table ? <span>{f.page_or_table}</span> : null}
                                {f.methodology ? <span>· {f.methodology}</span> : null}
                                {f.conversion_note ? <span title={f.conversion_note}>· conv</span> : null}
                              </div>
                            ) : null}
                            {f.biogenic_co2_memo_per_unit !== null &&
                            f.biogenic_co2_memo_per_unit !== undefined ? (
                              <div className="text-[10px] text-muted-foreground pt-0.5">
                                {t('settings.factorBiogenicMemo')}:{' '}
                                <span className="font-mono tabular-nums">
                                  {String(f.biogenic_co2_memo_per_unit)} kg CO₂/{f.unit}
                                </span>
                              </div>
                            ) : null}
                          </TableCell>
                          <TableCell className="tabular-nums text-xs">S{f.scope}</TableCell>
                          <TableCell className="text-right font-mono tabular-nums">
                            {String(f.value)}
                          </TableCell>
                          <TableCell className="text-xs">
                            <div>{f.unit}</div>
                            {f.original_unit && f.original_unit !== f.unit ? (
                              <div className="text-[10px] text-muted-foreground">
                                orig: {f.original_unit}
                                {f.conversion_factor ? ` (×${f.conversion_factor})` : ''}
                              </div>
                            ) : null}
                          </TableCell>
                          <TableCell className="text-xs">{f.version_tag}</TableCell>
                          <TableCell>
                            <StatusBadge
                              status={
                                f.verification_state ||
                                (f.is_illustrative
                                  ? 'illustrative'
                                  : f.review_status === 'reference_unverified'
                                    ? 'reference_unverified'
                                    : f.tier === 'org'
                                      ? 'org_custom'
                                      : 'reference_unverified')
                              }
                            />
                          </TableCell>
                          <TableCell>
                            <StatusBadge status={f.review_status} />
                          </TableCell>
                          {isOwner ? (
                            <TableCell className="text-right">
                              <div className="inline-flex items-center gap-1.5">
                                {!f.org_id &&
                                f.tier !== 'demo' &&
                                (f.tier === 'published_reference' || f.tier === 'reference') ? (
                                  <Button
                                    type="button"
                                    variant="outline"
                                    size="sm"
                                    className="h-7 text-xs"
                                    disabled={adoptingKey === `${f.code}:${f.version_tag}`}
                                    onClick={() => handleAdoptReference(f)}
                                  >
                                    {adoptingKey === `${f.code}:${f.version_tag}` ? (
                                      <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
                                    ) : null}
                                    {adoptingKey === `${f.code}:${f.version_tag}`
                                      ? t('settings.adoptingReference')
                                      : t('settings.adoptReference')}
                                  </Button>
                                ) : null}
                                {f.id && f.org_id && f.review_status !== 'approved' && f.review_status !== 'retired' && !f.immutable ? (
                                  <Button
                                    type="button"
                                    variant="outline"
                                    size="sm"
                                    className="h-7 text-xs"
                                    onClick={async () => {
                                      try {
                                        await reviewFactor(f.id!, { review_status: 'approved' })
                                        await loadTabData('factors')
                                        await onRefreshContext()
                                        toast.success(t('statuses.approved'))
                                      } catch (err) {
                                        setTabError(err instanceof ApiError ? err.message : t('errors.network'))
                                      }
                                    }}
                                  >
                                    {t('settings.approveFactor')}
                                  </Button>
                                ) : null}
                                {f.id && f.org_id && f.review_status !== 'retired' ? (
                                  <Button
                                    type="button"
                                    variant="ghost"
                                    size="sm"
                                    className="h-7 text-xs text-muted-foreground"
                                    onClick={async () => {
                                      try {
                                        await reviewFactor(f.id!, { review_status: 'retired' })
                                        await loadTabData('factors')
                                        await onRefreshContext()
                                        toast.success(t('statuses.retired'))
                                      } catch (err) {
                                        setTabError(err instanceof ApiError ? err.message : t('errors.network'))
                                      }
                                    }}
                                  >
                                    {t('settings.retireFactor')}
                                  </Button>
                                ) : null}
                              </div>
                            </TableCell>
                          ) : null}
                        </TableRow>
                      )
                    })}
                  </TableBody>
                </Table>
              )}

              {isOwner ? (
                <div className="space-y-4 pt-4 border-t border-border">
                  <form onSubmit={handleCreateFactor} className="space-y-3">
                    <div className="space-y-0.5">
                      <h3 className="text-sm font-semibold text-foreground">
                        {t('settings.createFactorTitle')}
                      </h3>
                      <p className="text-xs text-muted-foreground">
                        {t('settings.createFactorDesc')}
                      </p>
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                      <div className="space-y-1">
                        <Label htmlFor="fac-code" className="text-xs">{t('settings.factorCode')} *</Label>
                        <Input
                          id="fac-code"
                          value={factorCode}
                          onChange={(e) => setFactorCode(e.target.value)}
                          placeholder="grid_india_2025"
                          required
                        />
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor="fac-activity" className="text-xs">{t('ledger.activityName')} *</Label>
                        <Input
                          id="fac-activity"
                          value={factorActivity}
                          onChange={(e) => setFactorActivity(e.target.value)}
                          placeholder="Grid electricity"
                          required
                        />
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor="fac-scope" className="text-xs">Scope *</Label>
                        <Select value={factorScope} onValueChange={(v) => setFactorScope(v as '1' | '2' | '3')}>
                          <SelectTrigger id="fac-scope">
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent>
                            <SelectItem value="1">Scope 1</SelectItem>
                            <SelectItem value="2">Scope 2</SelectItem>
                            <SelectItem value="3">Scope 3</SelectItem>
                          </SelectContent>
                        </Select>
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor="fac-cat" className="text-xs">{t('settings.factorCategory')} *</Label>
                        <Input
                          id="fac-cat"
                          value={factorCategory}
                          onChange={(e) => setFactorCategory(e.target.value)}
                          placeholder="electricity / fuel / material"
                          required
                        />
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor="fac-geo" className="text-xs">{t('settings.factorGeography')} *</Label>
                        <Input
                          id="fac-geo"
                          value={factorGeo}
                          onChange={(e) => setFactorGeo(e.target.value)}
                          placeholder="India"
                          required
                        />
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor="fac-val" className="text-xs">{t('common.value')} *</Label>
                        <Input
                          id="fac-val"
                          inputMode="decimal"
                          className="tabular-nums"
                          value={factorValue}
                          onChange={(e) => setFactorValue(e.target.value)}
                          placeholder="0.72"
                          required
                        />
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor="fac-unit" className="text-xs">{t('common.unit')} *</Label>
                        <Input
                          id="fac-unit"
                          value={factorUnit}
                          onChange={(e) => setFactorUnit(e.target.value)}
                          placeholder="kWh"
                          required
                        />
                        <p className="text-[11px] text-muted-foreground">
                          {lang === 'hi'
                            ? 'इकाई: kWh, MWh, L, kg, m3, tonne (या kg CO2e/kWh)'
                            : 'Activity unit: kWh, MWh, L, kg, m3, tonne (or kg CO2e/kWh)'}
                        </p>
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor="fac-year" className="text-xs">{t('settings.factorYear')} *</Label>
                        <Input
                          id="fac-year"
                          type="number"
                          min={1990}
                          max={2100}
                          className="tabular-nums"
                          value={factorYear}
                          onChange={(e) => setFactorYear(e.target.value)}
                          required
                        />
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor="fac-ghg" className="text-xs">{t('settings.factorGhgBasis')}</Label>
                        <Input
                          id="fac-ghg"
                          value={factorGhgBasis}
                          onChange={(e) => setFactorGhgBasis(e.target.value)}
                          placeholder="CO2e"
                        />
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor="fac-ver" className="text-xs">{t('settings.factorVersionTag')}</Label>
                        <Input
                          id="fac-ver"
                          value={factorVerTag}
                          onChange={(e) => setFactorVerTag(e.target.value)}
                          placeholder="CEA v20"
                        />
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor="fac-from" className="text-xs">{t('settings.factorEffectiveFrom')}</Label>
                        <Input
                          id="fac-from"
                          type="date"
                          value={factorEffFrom}
                          onChange={(e) => setFactorEffFrom(e.target.value)}
                        />
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor="fac-to" className="text-xs">{t('settings.factorEffectiveTo')}</Label>
                        <Input
                          id="fac-to"
                          type="date"
                          value={factorEffTo}
                          onChange={(e) => setFactorEffTo(e.target.value)}
                        />
                      </div>
                      <div className="space-y-1 sm:col-span-2">
                        <Label htmlFor="fac-pub" className="text-xs">{t('settings.factorPublication')}</Label>
                        <Input
                          id="fac-pub"
                          value={factorPub}
                          onChange={(e) => setFactorPub(e.target.value)}
                          placeholder="Publication name"
                        />
                      </div>
                      <div className="space-y-1 sm:col-span-2">
                        <Label htmlFor="fac-url" className="text-xs">{t('settings.factorUrl')} ({t('common.optional')})</Label>
                        <Input
                          id="fac-url"
                          type="url"
                          value={factorUrl}
                          onChange={(e) => setFactorUrl(e.target.value)}
                          placeholder="https://..."
                        />
                      </div>
                      <div className="space-y-1 sm:col-span-4">
                        <Label htmlFor="fac-citation" className="text-xs">{t('settings.factorCitation')}</Label>
                        <Input
                          id="fac-citation"
                          value={factorCitation}
                          onChange={(e) => setFactorCitation(e.target.value)}
                          placeholder="Exact document, table, or EPD citation"
                        />
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor="fac-page" className="text-xs">{t('settings.factorPageOrTable')}</Label>
                        <Input
                          id="fac-page"
                          value={factorPageOrTable}
                          onChange={(e) => setFactorPageOrTable(e.target.value)}
                          placeholder="Table 1.2 / p.14"
                        />
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor="fac-orig-unit" className="text-xs">{t('settings.factorOriginalUnit')}</Label>
                        <Input
                          id="fac-orig-unit"
                          value={factorOrigUnit}
                          onChange={(e) => setFactorOrigUnit(e.target.value)}
                          placeholder="MWh / tonne"
                        />
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor="fac-conv-val" className="text-xs">{t('settings.factorConversionFactor')}</Label>
                        <Input
                          id="fac-conv-val"
                          inputMode="decimal"
                          className="tabular-nums"
                          value={factorConvFactor}
                          onChange={(e) => setFactorConvFactor(e.target.value)}
                          placeholder="Optional"
                        />
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor="fac-ver-state" className="text-xs">{t('settings.factorVerificationState')}</Label>
                        <Select
                          value={factorVerState}
                          onValueChange={(v) => setFactorVerState(v as FactorVerificationState)}
                        >
                          <SelectTrigger id="fac-ver-state">
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent>
                            <SelectItem value="org_custom">{t('settings.verOrgCustom')}</SelectItem>
                            <SelectItem value="supplier_epd">{t('settings.verSupplierEpd')}</SelectItem>
                            <SelectItem value="verified_primary">{t('settings.verVerifiedPrimary')}</SelectItem>
                            <SelectItem value="reference_unverified">{t('settings.verReferenceUnverified')}</SelectItem>
                            <SelectItem value="illustrative">{t('settings.verIllustrative')}</SelectItem>
                            <SelectItem value="unverified">{t('settings.verUnverified')}</SelectItem>
                          </SelectContent>
                        </Select>
                      </div>
                      <div className="space-y-1 sm:col-span-2">
                        <Label htmlFor="fac-method" className="text-xs">{t('settings.factorMethodology')}</Label>
                        <Input
                          id="fac-method"
                          value={factorMethodology}
                          onChange={(e) => setFactorMethodology(e.target.value)}
                          placeholder="GHG Protocol / IPCC 2006"
                        />
                      </div>
                      <div className="space-y-1 sm:col-span-2">
                        <Label htmlFor="fac-biogenic" className="text-xs">{t('settings.factorBiogenicMemo')}</Label>
                        <Input
                          id="fac-biogenic"
                          inputMode="decimal"
                          className="tabular-nums"
                          value={factorBiogenicMemo}
                          onChange={(e) => setFactorBiogenicMemo(e.target.value)}
                          placeholder="kg CO₂/unit (optional)"
                        />
                      </div>
                      <div className="space-y-1 sm:col-span-4">
                        <Label htmlFor="fac-conv-note" className="text-xs">{t('settings.factorConversionNote')}</Label>
                        <Input
                          id="fac-conv-note"
                          value={factorConvNote}
                          onChange={(e) => setFactorConvNote(e.target.value)}
                        />
                      </div>
                    </div>
                    <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                      <label className="flex items-center gap-2 text-xs text-muted-foreground cursor-pointer">
                        <Checkbox
                          checked={factorIllustrative}
                          onCheckedChange={(c) => setFactorIllustrative(c === true)}
                        />
                        <span>{t('settings.factorIllustrativeToggle')}</span>
                      </label>
                      <Button type="submit" size="sm" disabled={creatingFactor}>
                        {creatingFactor ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                        ) : (
                          <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                        )}
                        {t('settings.createFactorButton')}
                      </Button>
                    </div>
                  </form>

                  <Collapsible open={guidanceOpen} onOpenChange={setGuidanceOpen}>
                    <CollapsibleTrigger asChild>
                      <Button type="button" variant="ghost" size="sm" className="px-2 text-xs gap-1.5">
                        <ChevronDown
                          className={`h-3.5 w-3.5 transition-transform ${guidanceOpen ? 'rotate-180' : ''}`}
                          aria-hidden="true"
                        />
                        {t('settings.auditGuidanceTitle')}
                        {factorGuidance?.guidance?.length ? ` (${factorGuidance.guidance.length})` : ''}
                      </Button>
                    </CollapsibleTrigger>
                    <CollapsibleContent className="pt-2 space-y-2">
                      <p className="text-xs text-muted-foreground">
                        {factorGuidance?.note || t('settings.auditGuidanceNote')}
                      </p>
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                        {(factorGuidance?.guidance || []).map((g, gi) => (
                          <div key={gi} className="rounded-md border border-border bg-muted/20 p-2.5 text-xs space-y-1">
                            <div className="flex flex-wrap items-center justify-between gap-1">
                              <span className="font-medium text-foreground">
                                {String(g.title || g.topic || g.code || g.category || `Item ${gi + 1}`)}
                              </span>
                              {g.status ? (
                                <Badge variant="outline" className="text-[10px] font-mono">
                                  {String(g.status)}
                                </Badge>
                              ) : null}
                            </div>
                            <p className="text-[11px] text-muted-foreground leading-relaxed">
                              {String(g.summary || g.guidance || '')}
                            </p>
                            {g.range_note ? (
                              <p className="text-[10px] font-mono text-foreground">{String(g.range_note)}</p>
                            ) : null}
                          </div>
                        ))}
                      </div>
                    </CollapsibleContent>
                  </Collapsible>

                  <Collapsible open={factorJsonOpen} onOpenChange={setFactorJsonOpen}>
                    <CollapsibleTrigger asChild>
                      <Button type="button" variant="ghost" size="sm" className="px-2 text-xs gap-1.5">
                        <ChevronDown
                          className={`h-3.5 w-3.5 transition-transform ${factorJsonOpen ? 'rotate-180' : ''}`}
                          aria-hidden="true"
                        />
                        {t('settings.advancedJsonImport')}
                      </Button>
                    </CollapsibleTrigger>
                    <CollapsibleContent className="pt-2">
                      <form onSubmit={handleImportFactors} className="space-y-2 rounded-lg border border-border bg-muted/30 p-3">
                        <Label htmlFor="factor-import-json" className="text-xs">
                          {t('settings.factorImportEntries')}
                        </Label>
                        <p id="factor-import-help" className="text-xs text-muted-foreground">{t('settings.factorImportHelp')}</p>
                        <Textarea
                          id="factor-import-json"
                          aria-describedby="factor-import-help"
                          value={factorJson}
                          onChange={(e) => setFactorJson(e.target.value)}
                          placeholder='[{"code":"custom_fuel","activity":"Custom fuel","scope":1,"category":"fuel","geography":"India","unit":"kg","year":2026,"value":2.1,"ghg_basis":"CO2e","version_tag":"Org v1","is_illustrative":false}]'
                          className="font-mono text-xs min-h-[84px]"
                        />
                        <div className="flex justify-end">
                          <Button type="submit" variant="outline" size="sm" disabled={!factorJson.trim()}>
                            {t('common.import')}
                          </Button>
                        </div>
                      </form>
                    </CollapsibleContent>
                  </Collapsible>
                </div>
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
                  {providerNames.map((name) => {
                    const provider = aiStatus?.providers?.[name]
                    const error = provider?.last_error_code
                    return (
                      <div key={name} className="space-y-3 rounded-lg border border-border p-4">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-sm font-semibold">{t(aiProviderNameKey(name))}</span>
                          {provider ? <StatusBadge status={provider.state} /> : null}
                        </div>
                        <dl className="space-y-1 text-xs text-muted-foreground">
                          <div className="flex flex-wrap justify-between gap-1">
                            <dt>{t('settings.aiModel')}</dt>
                            <dd className="break-all text-foreground">{provider?.model || '—'}</dd>
                          </div>
                          <div className="flex flex-wrap justify-between gap-1">
                            <dt>{t('settings.aiLastSuccess')}</dt>
                            <dd className="tabular-nums">
                              {provider?.last_success_at ? formatDateIN(provider.last_success_at, lang, true) : '—'}
                            </dd>
                          </div>
                        </dl>
                        {error ? (
                          <p className="text-xs text-destructive">{t(aiProviderErrorKey(error))}</p>
                        ) : provider?.state === 'manual_mode' ? (
                          <p className="text-xs text-muted-foreground">{t('assistant.errors.manualHelp')}</p>
                        ) : null}
                      </div>
                    )
                  })}
                </div>
              )}

              {aiDiag ? (
                <div className="rounded-lg border border-border bg-muted/40 p-3.5 space-y-1.5 text-xs">
                  <div className="font-medium text-foreground">
                    {t('settings.aiCheckedAt', { date: formatDateIN(aiDiag.checked_at, lang, true) })}
                  </div>
                  <div className="grid grid-cols-1 gap-2 text-muted-foreground sm:grid-cols-2" role="status">
                    {providerNames.map((name) => {
                      const outcome = aiDiag[name]
                      if (!outcome) return null
                      return (
                        <div key={name}>
                          <span className="font-medium text-foreground">{t(aiProviderNameKey(name))}</span>
                          <p>{outcome.reachable
                            ? t('settings.aiCheckPassed')
                            : t(aiProviderErrorKey(outcome.error_code ?? 'provider_unavailable'))}</p>
                        </div>
                      )
                    })}
                  </div>
                </div>
              ) : null}
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>

      {/* Edit Reporting Period Dialog */}
      <Dialog open={Boolean(editingPeriod)} onOpenChange={(o) => !o && setEditingPeriod(null)}>
        <DialogContent className="max-w-lg">
          <DialogHeader>
            <DialogTitle>{t('common.edit')} — {editingPeriod?.label}</DialogTitle>
            <DialogDescription className="text-xs">
              {t('settings.periodRevenuePrivate')}
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleSavePeriodEdit} className="space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1 sm:col-span-2">
                <Label htmlFor="edit-per-label" className="text-xs">{lang === 'hi' ? 'लेबल' : 'Label'}</Label>
                <Input
                  id="edit-per-label"
                  value={editPerLabel}
                  onChange={(e) => setEditPerLabel(e.target.value)}
                  required
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="edit-per-start" className="text-xs">{lang === 'hi' ? 'प्रारंभ' : 'Start'}</Label>
                <Input
                  id="edit-per-start"
                  type="date"
                  value={editPerStart}
                  onChange={(e) => setEditPerStart(e.target.value)}
                  required
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="edit-per-end" className="text-xs">{lang === 'hi' ? 'समाप्ति' : 'End'}</Label>
                <Input
                  id="edit-per-end"
                  type="date"
                  value={editPerEnd}
                  onChange={(e) => setEditPerEnd(e.target.value)}
                  required
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="edit-per-qty" className="text-xs">{t('onboarding.productionQty')}</Label>
                <Input
                  id="edit-per-qty"
                  inputMode="decimal"
                  className="tabular-nums"
                  value={editPerQty}
                  onChange={(e) => setEditPerQty(e.target.value)}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="edit-per-unit" className="text-xs">{t('common.unit')}</Label>
                <Input
                  id="edit-per-unit"
                  value={editPerUnit}
                  onChange={(e) => setEditPerUnit(e.target.value)}
                />
              </div>
              <div className="space-y-1 sm:col-span-2">
                <Label htmlFor="edit-per-rev" className="text-xs flex items-center gap-1.5">
                  <Lock className="h-3 w-3 text-muted-foreground" aria-hidden="true" />
                  <span>{t('settings.periodRevenueInr')}</span>
                </Label>
                <Input
                  id="edit-per-rev"
                  inputMode="decimal"
                  className="tabular-nums"
                  value={editPerRevenue}
                  onChange={(e) => setEditPerRevenue(e.target.value)}
                  placeholder={t('settings.periodRevenuePrivate')}
                />
              </div>
              <div className="space-y-1 sm:col-span-2">
                <Label htmlFor="edit-per-boundary" className="text-xs">{t('settings.periodBoundaryNote')}</Label>
                <Textarea
                  id="edit-per-boundary"
                  rows={2}
                  value={editPerBoundary}
                  onChange={(e) => setEditPerBoundary(e.target.value)}
                />
              </div>
              <div className="space-y-1 sm:col-span-2">
                <Label htmlFor="edit-per-mix" className="text-xs">{t('settings.periodProductMixNote')}</Label>
                <Input
                  id="edit-per-mix"
                  value={editPerMix}
                  onChange={(e) => setEditPerMix(e.target.value)}
                />
              </div>
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" size="sm" onClick={() => setEditingPeriod(null)}>
                {t('common.cancel')}
              </Button>
              <Button type="submit" size="sm" disabled={savingPeriod}>
                {savingPeriod ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" /> : null}
                {t('common.save')}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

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
