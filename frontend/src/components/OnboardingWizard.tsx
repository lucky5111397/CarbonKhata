import React, { useState, useEffect } from 'react'
import { Building2, CheckCircle2, Factory, Loader2, Plus, ShieldCheck } from 'lucide-react'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { PageHeader } from '@/components/ui/page-header'
import { ErrorState } from '@/components/ui/error-state'
import { StatusBadge } from '@/components/ui/status-badge'
import { toast } from '@/components/ui/sonner'
import { useI18n } from '@/lib/i18n'
import { parseNumberIN } from '@/lib/utils'
import {
  createFacility,
  createPeriod,
  updateCurrentOrg,
  updateFacility,
  ApiError,
} from '@/services/api'
import type { Facility, Organisation, ReportingPeriod, Role } from '@/types/platform'

export interface OnboardingWizardProps {
  org: Organisation
  facilities: Facility[]
  periods: ReportingPeriod[]
  role: Role | null
  onUpdated: () => Promise<void> | void
  onComplete: () => void
}

function defaultMonthBounds(): { label: string; start: string; end: string } {
  const now = new Date()
  const year = now.getFullYear()
  const monthIdx = now.getMonth()
  const monthNum = String(monthIdx + 1).padStart(2, '0')
  const lastDay = new Date(year, monthIdx + 1, 0).getDate()
  const monthName = new Intl.DateTimeFormat('en-IN', { month: 'long', year: 'numeric' }).format(
    now
  )
  return {
    label: monthName,
    start: `${year}-${monthNum}-01`,
    end: `${year}-${monthNum}-${String(lastDay).padStart(2, '0')}`,
  }
}

export const OnboardingWizard: React.FC<OnboardingWizardProps> = ({
  org,
  facilities,
  periods,
  role,
  onUpdated,
  onComplete,
}) => {
  const { t, lang } = useI18n()
  const isOwner = role === 'owner'
  const primaryFacility = facilities[0] ?? null
  const monthDefaults = defaultMonthBounds()

  const [orgName, setOrgName] = useState(org.name || '')
  const [industry, setIndustry] = useState(org.industry || '')
  const [stateName, setStateName] = useState(org.state || '')
  const [currency, setCurrency] = useState(org.currency || 'INR')
  const [tariff, setTariff] = useState(
    org.electricity_tariff_inr !== null && org.electricity_tariff_inr !== undefined
      ? String(org.electricity_tariff_inr)
      : ''
  )
  const [budget, setBudget] = useState(
    org.available_budget_inr !== null && org.available_budget_inr !== undefined
      ? String(org.available_budget_inr)
      : ''
  )

  const [facilityName, setFacilityName] = useState(primaryFacility?.name ?? '')
  const [facilityCode, setFacilityCode] = useState(primaryFacility?.code ?? '')
  const [facilityState, setFacilityState] = useState(primaryFacility?.state ?? org.state ?? '')
  const [facilityGrid, setFacilityGrid] = useState(primaryFacility?.grid_region ?? 'INDIA_NATIONAL')

  const [periodLabel, setPeriodLabel] = useState(monthDefaults.label)
  const [startDate, setStartDate] = useState(monthDefaults.start)
  const [endDate, setEndDate] = useState(monthDefaults.end)
  const [productionQty, setProductionQty] = useState('')
  const [productionUnit, setProductionUnit] = useState('kg')

  // Additional facility quick add
  const [extraFacName, setExtraFacName] = useState('')
  const [extraFacCode, setExtraFacCode] = useState('')
  const [extraFacState, setExtraFacState] = useState('')
  const [addingFacility, setAddingFacility] = useState(false)

  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setOrgName(org.name ?? '')
    setIndustry(org.industry ?? '')
    setStateName(org.state ?? '')
    setCurrency(org.currency ?? 'INR')
    setTariff(
      org.electricity_tariff_inr !== null && org.electricity_tariff_inr !== undefined
        ? String(org.electricity_tariff_inr)
        : ''
    )
    setBudget(
      org.available_budget_inr !== null && org.available_budget_inr !== undefined
        ? String(org.available_budget_inr)
        : ''
    )
  }, [org])

  useEffect(() => {
    if (primaryFacility) {
      setFacilityName(primaryFacility.name ?? '')
      setFacilityCode(primaryFacility.code ?? '')
      setFacilityState(primaryFacility.state ?? org.state ?? '')
      setFacilityGrid(primaryFacility.grid_region ?? 'INDIA_NATIONAL')
    }
  }, [primaryFacility, org.state])

  const handleSave = async (markCompleted: boolean) => {
    if (!isOwner) return
    setError(null)
    const safeOrgName = (orgName ?? '').trim()
    const safeFacName = (facilityName ?? '').trim()
    const safeFacCode = (facilityCode ?? '').trim()
    const safeFacState = (facilityState ?? '').trim()
    const safeState = (stateName ?? '').trim()
    const safeIndustry = (industry ?? '').trim()
    const safeGrid = (facilityGrid ?? '').trim()
    const safeCurrency = (currency ?? '').trim()
    const safePeriodLabel = (periodLabel ?? '').trim()
    const safeProdUnit = (productionUnit ?? '').trim()
    if (!safeOrgName || !safeFacName) {
      setError(t('errors.validation'))
      return
    }
    const parsedTariff = tariff.trim() === '' ? null : parseNumberIN(tariff)
    const parsedBudget = budget.trim() === '' ? null : parseNumberIN(budget)
    if ((tariff.trim() !== '' && (parsedTariff === null || parsedTariff < 0)) ||
        (budget.trim() !== '' && (parsedBudget === null || parsedBudget < 0))) {
      setError(
        lang === 'hi'
          ? 'बिजली दर और बजट शून्य या धनात्मक संख्या होनी चाहिए।'
          : 'Electricity tariff and budget must be zero or positive numbers.'
      )
      return
    }
    const parsedProdQty = productionQty.trim() === '' ? null : parseNumberIN(productionQty)
    if (productionQty.trim() !== '' && (parsedProdQty === null || parsedProdQty < 0)) {
      setError(
        lang === 'hi'
          ? 'उत्पादन मात्रा शून्य या धनात्मक होनी चाहिए।'
          : 'Production quantity must be zero or positive.'
      )
      return
    }

    setSaving(true)
    try {
      await updateCurrentOrg({
        name: safeOrgName,
        industry: safeIndustry || 'manufacturing',
        state: safeState,
        currency: safeCurrency || 'INR',
        electricity_tariff_inr: parsedTariff,
        available_budget_inr: parsedBudget,
        onboarding_completed: markCompleted ? true : org.onboarding_completed,
        version: org.version,
      })

      let targetFacilityId = primaryFacility?.id
      if (primaryFacility) {
        await updateFacility(primaryFacility.id, {
          name: safeFacName,
          code: safeFacCode || primaryFacility.code || undefined,
          state: safeFacState || safeState,
          industry: safeIndustry || primaryFacility.industry || 'manufacturing',
          grid_region: safeGrid || 'INDIA_NATIONAL',
          version: primaryFacility.version,
        })
      } else {
        const created = await createFacility({
          name: safeFacName,
          code: safeFacCode || undefined,
          state: safeFacState || safeState || 'India',
          industry: safeIndustry || 'manufacturing',
          grid_region: safeGrid || 'INDIA_NATIONAL',
        })
        targetFacilityId = created.id
      }

      const periodExists =
        targetFacilityId &&
        periods.some(
          (p) =>
            p.facility_id === targetFacilityId &&
            p.label.trim().toLowerCase() === safePeriodLabel.toLowerCase()
        )
      if (targetFacilityId && safePeriodLabel && startDate && endDate && !periodExists) {
        await createPeriod({
          facility_id: targetFacilityId,
          label: safePeriodLabel,
          start_date: startDate,
          end_date: endDate,
          production_quantity: parsedProdQty,
          production_unit: parsedProdQty !== null ? safeProdUnit || 'kg' : null,
        })
      }

      await onUpdated()
      toast.success(
        markCompleted
          ? lang === 'hi'
            ? 'सेटअप सहेजा गया।'
            : 'Onboarding saved.'
          : lang === 'hi'
            ? 'ड्राफ्ट सहेजा गया।'
            : 'Draft saved.'
      )
      if (markCompleted) {
        onComplete()
      }
    } catch (err) {
      if (err instanceof ApiError && err.isConflict) {
        setError(t('errors.conflict'))
      } else if (err instanceof ApiError) {
        setError(err.message)
      } else {
        setError(t('errors.network'))
      }
    } finally {
      setSaving(false)
    }
  }

  const handleAddFacility = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!isOwner || !extraFacName.trim()) return
    setAddingFacility(true)
    setError(null)
    try {
      await createFacility({
        name: extraFacName.trim(),
        code: extraFacCode.trim() || undefined,
        state: extraFacState.trim() || stateName.trim() || 'India',
        industry: industry.trim() || 'manufacturing',
        grid_region: 'INDIA_NATIONAL',
      })
      setExtraFacName('')
      setExtraFacCode('')
      setExtraFacState('')
      await onUpdated()
      toast.success(lang === 'hi' ? 'सुविधा जोड़ी गई।' : 'Facility added.')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.network'))
    } finally {
      setAddingFacility(false)
    }
  }

  if (!isOwner) {
    return (
      <div className="space-y-6">
        <PageHeader title={t('onboarding.title')} description={t('onboarding.subtitle')} />
        <ErrorState kind="permission" />
      </div>
    )
  }

  return (
    <div className="space-y-6 max-w-4xl">
      <PageHeader
        title={t('onboarding.title')}
        description={t('onboarding.subtitle')}
        badge={
          org.onboarding_completed ? (
            <StatusBadge status="complete" />
          ) : (
            <StatusBadge status="draft" />
          )
        }
      />

      <div className="flex items-start gap-2.5 rounded-lg border border-border bg-muted/40 px-4 py-3 text-xs text-muted-foreground">
        <ShieldCheck className="h-4 w-4 text-primary shrink-0 mt-0.5" aria-hidden="true" />
        <span>{t('onboarding.noTaxIdNotice')}</span>
      </div>

      {error ? <ErrorState message={error} /> : null}

      <Card>
        <CardHeader>
          <CardTitle className="text-base flex items-center gap-2">
            <Building2 className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
            {t('common.organisation')}
          </CardTitle>
          <CardDescription className="text-xs">
            {lang === 'hi'
              ? 'बुनियादी व्यवसाय और योजना पैरामीटर। बाद में किसी भी समय बदला जा सकता है।'
              : 'Core business and planning defaults. Editable anytime in Workspace Settings.'}
          </CardDescription>
        </CardHeader>
        <CardContent className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="space-y-1.5 sm:col-span-2">
            <Label htmlFor="ob-org-name">{t('onboarding.businessName')}</Label>
            <Input
              id="ob-org-name"
              value={orgName}
              onChange={(e) => setOrgName(e.target.value)}
              required
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="ob-industry">{t('onboarding.industry')}</Label>
            <Input
              id="ob-industry"
              value={industry}
              onChange={(e) => setIndustry(e.target.value)}
              placeholder="metal_works / textile / foundry"
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="ob-state">{t('onboarding.state')}</Label>
            <Input
              id="ob-state"
              value={stateName}
              onChange={(e) => setStateName(e.target.value)}
              placeholder="Uttar Pradesh"
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="ob-tariff">{t('onboarding.electricityTariff')}</Label>
            <Input
              id="ob-tariff"
              inputMode="decimal"
              value={tariff}
              onChange={(e) => setTariff(e.target.value)}
              placeholder="8.00"
              className="tabular-nums"
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="ob-budget">{t('onboarding.availableBudget')}</Label>
            <Input
              id="ob-budget"
              inputMode="decimal"
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
              placeholder="100000"
              className="tabular-nums"
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="ob-currency">{t('onboarding.currency')}</Label>
            <Input
              id="ob-currency"
              value={currency}
              onChange={(e) => setCurrency(e.target.value.toUpperCase())}
              maxLength={8}
            />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base flex items-center gap-2">
            <Factory className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
            {t('onboarding.primaryFacility')} &amp; {t('onboarding.reportingMonth')}
          </CardTitle>
        </CardHeader>
        <CardContent className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="space-y-1.5">
            <Label htmlFor="ob-fac-name">{t('onboarding.primaryFacility')}</Label>
            <Input
              id="ob-fac-name"
              value={facilityName}
              onChange={(e) => setFacilityName(e.target.value)}
              required
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="ob-fac-code">
              {t('onboarding.facilityCode')} ({t('common.optional')})
            </Label>
            <Input
              id="ob-fac-code"
              value={facilityCode}
              onChange={(e) => setFacilityCode(e.target.value)}
              placeholder="PLANT-01"
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="ob-fac-state">{t('onboarding.state')}</Label>
            <Input
              id="ob-fac-state"
              value={facilityState}
              onChange={(e) => setFacilityState(e.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="ob-fac-grid">
              {lang === 'hi' ? 'ग्रिड क्षेत्र' : 'Grid region'}
            </Label>
            <Input
              id="ob-fac-grid"
              value={facilityGrid}
              onChange={(e) => setFacilityGrid(e.target.value)}
              placeholder="INDIA_NATIONAL"
            />
          </div>
          <div className="space-y-1.5 sm:col-span-2">
            <Label htmlFor="ob-period-label">{t('onboarding.reportingMonth')}</Label>
            <Input
              id="ob-period-label"
              value={periodLabel}
              onChange={(e) => setPeriodLabel(e.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="ob-start">{lang === 'hi' ? 'प्रारंभ तिथि' : 'Start date'}</Label>
            <Input
              id="ob-start"
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="ob-end">{lang === 'hi' ? 'समाप्ति तिथि' : 'End date'}</Label>
            <Input
              id="ob-end"
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="ob-prod-qty">
              {t('onboarding.productionQty')} ({t('common.optional')})
            </Label>
            <Input
              id="ob-prod-qty"
              inputMode="decimal"
              value={productionQty}
              onChange={(e) => setProductionQty(e.target.value)}
              placeholder=""
              className="tabular-nums"
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="ob-prod-unit">
              {t('onboarding.productionUnit')} ({t('common.optional')})
            </Label>
            <Input
              id="ob-prod-unit"
              value={productionUnit}
              onChange={(e) => setProductionUnit(e.target.value)}
              placeholder="kg / units / tonne"
            />
          </div>
        </CardContent>
      </Card>

      <div className="flex flex-wrap items-center justify-end gap-3">
        <Button
          type="button"
          variant="outline"
          onClick={() => handleSave(false)}
          disabled={saving}
        >
          {saving ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
          {t('onboarding.saveDraft')}
        </Button>
        <Button type="button" onClick={() => handleSave(true)} disabled={saving}>
          {saving ? (
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
          ) : (
            <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
          )}
          {t('onboarding.completeSetup')}
        </Button>
      </div>

      {/* Multi-facility management */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">
            {lang === 'hi' ? 'अतिरिक्त सुविधाएँ (मल्टी-प्लांट)' : 'Additional facilities'}
          </CardTitle>
          <CardDescription className="text-xs">
            {lang === 'hi'
              ? `वर्तमान में ${facilities.length} सुविधाएँ पंजीकृत।`
              : `${facilities.length} ${facilities.length === 1 ? 'facility' : 'facilities'} configured in this organisation.`}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {facilities.length > 0 ? (
            <ul className="divide-y divide-border rounded-lg border border-border">
              {facilities.map((fac) => (
                <li key={fac.id} className="flex items-center justify-between px-3.5 py-2.5 text-sm">
                  <div>
                    <div className="font-medium text-foreground">{fac.name}</div>
                    <div className="text-xs text-muted-foreground">
                      {[fac.code, fac.state, fac.grid_region].filter(Boolean).join(' · ') || '—'}
                    </div>
                  </div>
                  <StatusBadge status={fac.active ? 'active' : 'closed'} />
                </li>
              ))}
            </ul>
          ) : null}

          <form onSubmit={handleAddFacility} className="grid grid-cols-1 sm:grid-cols-4 gap-3 items-end">
            <div className="space-y-1.5 sm:col-span-2">
              <Label htmlFor="extra-fac-name">{lang === 'hi' ? 'नई सुविधा का नाम' : 'New facility name'}</Label>
              <Input
                id="extra-fac-name"
                value={extraFacName}
                onChange={(e) => setExtraFacName(e.target.value)}
                placeholder="Unit 2 — Packaging"
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="extra-fac-code">{lang === 'hi' ? 'कोड' : 'Code'}</Label>
              <Input
                id="extra-fac-code"
                value={extraFacCode}
                onChange={(e) => setExtraFacCode(e.target.value)}
                placeholder="PLT-02"
              />
            </div>
            <Button type="submit" variant="outline" disabled={addingFacility || !extraFacName.trim()}>
              {addingFacility ? (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              ) : (
                <Plus className="h-4 w-4" aria-hidden="true" />
              )}
              {t('common.add')}
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  )
}
