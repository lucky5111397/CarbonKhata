import React, { useState, useEffect } from 'react'
import {
  KeyRound,
  UserPlus,
  MailCheck,
  Loader2,
  Sun,
  Moon,
  Monitor,
  Languages,
  ArrowRight,
  AlertCircle,
  ShieldCheck,
} from 'lucide-react'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Separator } from '@/components/ui/separator'
import { Badge } from '@/components/ui/badge'
import { toast } from '@/components/ui/sonner'
import { useI18n } from '@/lib/i18n'
import { useTheme } from '@/lib/theme'
import {
  login,
  signup,
  acceptInvitation,
  enterDemoWorkspace,
  ApiError,
} from '@/services/api'
import type { AuthContext } from '@/types/platform'

export interface AuthScreenProps {
  onAuthenticated: (ctx: AuthContext, opts?: { inviteConsumed?: boolean }) => void
  initialInviteToken?: string | null
  backendError?: string | null
}

function readInviteFromUrl(): string {
  if (typeof window === 'undefined') return ''
  try {
    const params = new URLSearchParams(window.location.search)
    return params.get('invite') || ''
  } catch {
    return ''
  }
}

export const AuthScreen: React.FC<AuthScreenProps> = ({
  onAuthenticated,
  initialInviteToken,
  backendError,
}) => {
  const { t, lang, setLang } = useI18n()
  const { theme, setTheme } = useTheme()

  const detectedInvite = initialInviteToken ?? readInviteFromUrl()
  const [activeTab, setActiveTab] = useState<'signin' | 'signup' | 'invite'>(
    detectedInvite ? 'invite' : 'signin'
  )

  // Sign-in form
  const [signInEmail, setSignInEmail] = useState('')
  const [signInPassword, setSignInPassword] = useState('')

  // Sign-up form
  const [signUpName, setSignUpName] = useState('')
  const [signUpEmail, setSignUpEmail] = useState('')
  const [signUpPassword, setSignUpPassword] = useState('')
  const [orgName, setOrgName] = useState('')
  const [industry, setIndustry] = useState('manufacturing')
  const [stateName, setStateName] = useState('')
  const [facilityName, setFacilityName] = useState('')

  // Invitation form
  const [inviteToken, setInviteToken] = useState(detectedInvite)

  const [submitting, setSubmitting] = useState<string | null>(null)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})

  useEffect(() => {
    if (detectedInvite) {
      setInviteToken(detectedInvite)
      setActiveTab('invite')
    }
  }, [detectedInvite])

  const clearFieldError = (field: string) => {
    setFieldErrors((prev) => {
      if (!(field in prev)) return prev
      const next = { ...prev }
      delete next[field]
      return next
    })
  }

  const clearErrors = () => {
    setErrorMessage(null)
    setFieldErrors({})
  }

  const handleError = (err: unknown) => {
    if (err instanceof ApiError) {
      setErrorMessage(err.message)
      if (err.fieldErrors) setFieldErrors(err.fieldErrors)
    } else {
      setErrorMessage(t('errors.network'))
    }
  }

  const handleSignIn = async (e: React.FormEvent) => {
    e.preventDefault()
    clearErrors()
    if (!signInEmail.trim() || !signInPassword) {
      setErrorMessage(t('errors.validation'))
      return
    }
    setSubmitting('signin')
    try {
      const ctx = await login({ email: signInEmail.trim(), password: signInPassword })
      const pendingToken = inviteToken.trim()
      if (pendingToken) {
        try {
          const acceptedCtx = await acceptInvitation({ token: pendingToken })
          toast.success(t('auth.inviteAutoAccepted'))
          onAuthenticated(acceptedCtx, { inviteConsumed: true })
          return
        } catch (invErr) {
          toast.error(
            invErr instanceof ApiError
              ? invErr.message
              : t('auth.inviteAcceptFailed')
          )
        }
      }
      onAuthenticated(ctx)
    } catch (err) {
      handleError(err)
    } finally {
      setSubmitting(null)
    }
  }

  const handleSignUp = async (e: React.FormEvent) => {
    e.preventDefault()
    clearErrors()
    if (!signUpName.trim() || !signUpEmail.trim() || !signUpPassword || !orgName.trim()) {
      setErrorMessage(t('errors.validation'))
      return
    }
    setSubmitting('signup')
    try {
      const ctx = await signup({
        full_name: signUpName.trim(),
        email: signUpEmail.trim(),
        password: signUpPassword,
        org_name: orgName.trim(),
        industry: industry.trim() || 'manufacturing',
        state: stateName.trim() || undefined,
        facility_name: facilityName.trim() || undefined,
        preferred_language: lang,
      })
      const pendingToken = inviteToken.trim()
      if (pendingToken) {
        try {
          const acceptedCtx = await acceptInvitation({ token: pendingToken })
          toast.success(t('auth.inviteAutoAccepted'))
          onAuthenticated(acceptedCtx, { inviteConsumed: true })
          return
        } catch (invErr) {
          toast.error(
            invErr instanceof ApiError
              ? invErr.message
              : t('auth.inviteAcceptFailed')
          )
        }
      }
      onAuthenticated(ctx)
    } catch (err) {
      handleError(err)
    } finally {
      setSubmitting(null)
    }
  }

  const handleAcceptInvite = async (e: React.FormEvent) => {
    e.preventDefault()
    clearErrors()
    const token = inviteToken.trim()
    if (!token) {
      setErrorMessage(t('errors.validation'))
      return
    }
    setSubmitting('invite')
    try {
      const ctx = await acceptInvitation({ token })
      onAuthenticated(ctx, { inviteConsumed: true })
    } catch (err) {
      if (err instanceof ApiError && err.isUnauthorized) {
        setErrorMessage(
          lang === 'hi'
            ? 'निमंत्रण स्वीकार करने से पहले कृपया अपने खाते में साइन इन करें या नया खाता बनाएं।'
            : 'Please sign in to your invited account before accepting this invitation token.'
        )
      } else {
        handleError(err)
      }
    } finally {
      setSubmitting(null)
    }
  }

  const handleEnterDemo = async () => {
    clearErrors()
    setSubmitting('demo')
    try {
      const ctx = await enterDemoWorkspace()
      onAuthenticated(ctx)
    } catch (err) {
      handleError(err)
    } finally {
      setSubmitting(null)
    }
  }

  const cycleTheme = () => {
    const next = theme === 'light' ? 'dark' : theme === 'dark' ? 'system' : 'light'
    setTheme(next)
  }

  return (
    <div className="min-h-screen bg-background text-foreground flex flex-col">
      {/* Minimal top controls */}
      <header className="w-full max-w-5xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <img
            src="/carbonkhata-logo.svg"
            alt="CarbonKhata"
            className="h-8 w-8 rounded-lg shrink-0"
          />
          <span className="font-semibold text-base tracking-tight text-foreground">
            {t('app.name')}
          </span>
        </div>

        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => setLang(lang === 'en' ? 'hi' : 'en')}
            aria-label={t('auth.languageNote')}
          >
            <Languages className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{lang === 'en' ? 'हिन्दी' : 'EN'}</span>
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            onClick={cycleTheme}
            aria-label={
              theme === 'light'
                ? t('app.themeLight')
                : theme === 'dark'
                  ? t('app.themeDark')
                  : t('app.themeSystem')
            }
          >
            {theme === 'light' ? (
              <Sun className="h-4 w-4" aria-hidden="true" />
            ) : theme === 'dark' ? (
              <Moon className="h-4 w-4" aria-hidden="true" />
            ) : (
              <Monitor className="h-4 w-4" aria-hidden="true" />
            )}
          </Button>
        </div>
      </header>

      <main className="flex-1 flex items-center justify-center px-4 py-8 sm:py-12">
        <div className="w-full max-w-[460px] space-y-5">
          {/* Headline */}
          <div className="space-y-1.5 text-center">
            <h1 className="text-2xl sm:text-[28px] font-semibold tracking-tight text-foreground">
              {t('auth.title')}
            </h1>
            <p className="text-sm text-muted-foreground leading-relaxed">
              {t('auth.subtitle')}
            </p>
          </div>

          {backendError ? (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-lg border border-warning/40 bg-card px-3.5 py-2.5 text-xs text-foreground"
            >
              <AlertCircle className="h-4 w-4 text-warning shrink-0 mt-0.5" aria-hidden="true" />
              <span>{backendError}</span>
            </div>
          ) : null}

          {/* Sample Workspace Card (primary frictionless walkthrough) */}
          <Card className="border-primary/30 bg-card">
            <CardContent className="p-4 space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div className="space-y-0.5">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-semibold text-foreground">
                      {t('demoBanner.badge')}
                    </span>
                    <Badge variant="warning" className="text-[11px]">
                      Demo v1 · {t('statuses.illustrative')}
                    </Badge>
                  </div>
                  <p className="text-xs text-muted-foreground leading-relaxed">
                    {t('auth.demoNote')}
                  </p>
                </div>
              </div>
              <Button
                type="button"
                className="w-full justify-between"
                onClick={handleEnterDemo}
                disabled={submitting !== null}
              >
                <span className="flex items-center gap-2">
                  {submitting === 'demo' ? (
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  ) : null}
                  {t('auth.enterDemo')}
                </span>
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Button>
            </CardContent>
          </Card>

          <div className="flex items-center gap-3 text-xs text-muted-foreground">
            <Separator className="flex-1" />
            <span>{lang === 'hi' ? 'या अपने खाते से प्रवेश करें' : 'or use your account'}</span>
            <Separator className="flex-1" />
          </div>

          {/* Auth Card */}
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="text-base">{t('app.tagline')}</CardTitle>
              <CardDescription className="text-xs">
                {t('auth.sessionProtected')}
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {errorMessage ? (
                <div
                  role="alert"
                  className="flex items-start gap-2 rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2.5 text-xs text-destructive"
                >
                  <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
                  <span>{errorMessage}</span>
                </div>
              ) : null}

              {inviteToken.trim() && activeTab !== 'invite' ? (
                <div
                  role="status"
                  className="flex items-start gap-2 rounded-lg border border-primary/35 bg-accent/40 px-3 py-2 text-xs text-foreground"
                >
                  <MailCheck className="h-4 w-4 text-primary shrink-0 mt-0.5" aria-hidden="true" />
                  <span>{t('auth.pendingInviteBanner')}</span>
                </div>
              ) : null}

              <Tabs
                value={activeTab}
                onValueChange={(v) => {
                  clearErrors()
                  setActiveTab(v as 'signin' | 'signup' | 'invite')
                }}
              >
                <TabsList className="grid w-full grid-cols-3">
                  <TabsTrigger value="signin" className="text-xs gap-1">
                    <KeyRound className="h-3.5 w-3.5 hidden sm:inline" aria-hidden="true" />
                    {t('auth.tabSignIn')}
                  </TabsTrigger>
                  <TabsTrigger value="signup" className="text-xs gap-1">
                    <UserPlus className="h-3.5 w-3.5 hidden sm:inline" aria-hidden="true" />
                    {lang === 'hi' ? 'नया खाता' : 'Sign Up'}
                  </TabsTrigger>
                  <TabsTrigger value="invite" className="text-xs gap-1">
                    <MailCheck className="h-3.5 w-3.5 hidden sm:inline" aria-hidden="true" />
                    {lang === 'hi' ? 'निमंत्रण' : 'Invite'}
                  </TabsTrigger>
                </TabsList>

                <TabsContent value="signin" className="mt-4">
                  <form onSubmit={handleSignIn} className="space-y-3.5" noValidate>
                    <div className="space-y-1.5">
                      <Label htmlFor="signin-email">{t('auth.email')}</Label>
                      <Input
                        id="signin-email"
                        type="email"
                        autoComplete="email"
                        value={signInEmail}
                        onChange={(e) => {
                          setSignInEmail(e.target.value)
                          clearFieldError('email')
                        }}
                        placeholder="owner@company.in"
                        required
                      />
                      {fieldErrors.email ? (
                        <p className="text-xs text-destructive">{fieldErrors.email}</p>
                      ) : null}
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="signin-password">{t('auth.password')}</Label>
                      <Input
                        id="signin-password"
                        type="password"
                        autoComplete="current-password"
                        value={signInPassword}
                        onChange={(e) => {
                          setSignInPassword(e.target.value)
                          clearFieldError('password')
                        }}
                        required
                      />
                      {fieldErrors.password ? (
                        <p className="text-xs text-destructive">{fieldErrors.password}</p>
                      ) : null}
                    </div>
                    <Button
                      type="submit"
                      className="w-full"
                      disabled={submitting !== null}
                    >
                      {submitting === 'signin' ? (
                        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      ) : null}
                      {t('auth.signInButton')}
                    </Button>
                  </form>
                </TabsContent>

                <TabsContent value="signup" className="mt-4">
                  <form onSubmit={handleSignUp} className="space-y-3" noValidate>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <div className="space-y-1.5">
                        <Label htmlFor="signup-name">{t('auth.fullName')}</Label>
                        <Input
                          id="signup-name"
                          value={signUpName}
                          onChange={(e) => {
                            setSignUpName(e.target.value)
                            clearFieldError('full_name')
                          }}
                          autoComplete="name"
                          required
                        />
                        {fieldErrors.full_name ? (
                          <p className="text-xs text-destructive">{fieldErrors.full_name}</p>
                        ) : null}
                      </div>
                      <div className="space-y-1.5">
                        <Label htmlFor="signup-org">{t('auth.orgName')}</Label>
                        <Input
                          id="signup-org"
                          value={orgName}
                          onChange={(e) => {
                            setOrgName(e.target.value)
                            clearFieldError('org_name')
                          }}
                          required
                        />
                        {fieldErrors.org_name ? (
                          <p className="text-xs text-destructive">{fieldErrors.org_name}</p>
                        ) : null}
                      </div>
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="signup-email">{t('auth.email')}</Label>
                      <Input
                        id="signup-email"
                        type="email"
                        autoComplete="email"
                        value={signUpEmail}
                        onChange={(e) => {
                          setSignUpEmail(e.target.value)
                          clearFieldError('email')
                        }}
                        required
                      />
                      {fieldErrors.email ? (
                        <p className="text-xs text-destructive">{fieldErrors.email}</p>
                      ) : null}
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="signup-password">{t('auth.password')}</Label>
                      <Input
                        id="signup-password"
                        type="password"
                        autoComplete="new-password"
                        value={signUpPassword}
                        onChange={(e) => {
                          setSignUpPassword(e.target.value)
                          clearFieldError('password')
                        }}
                        required
                      />
                      {fieldErrors.password ? (
                        <p className="text-xs text-destructive">{fieldErrors.password}</p>
                      ) : null}
                      <p className="text-[11px] text-muted-foreground">
                        {lang === 'hi'
                          ? 'कम से कम 10 अक्षर अनुशंसित। कोई डिफ़ॉल्ट पासवर्ड नहीं है।'
                          : 'Use a strong password (10+ characters recommended). No default password is set.'}
                      </p>
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <div className="space-y-1.5">
                        <Label htmlFor="signup-industry">{t('auth.industry')}</Label>
                        <Input
                          id="signup-industry"
                          value={industry}
                          onChange={(e) => {
                            setIndustry(e.target.value)
                            clearFieldError('industry')
                          }}
                          placeholder="metal_works / textile"
                        />
                        {fieldErrors.industry ? (
                          <p className="text-xs text-destructive">{fieldErrors.industry}</p>
                        ) : null}
                      </div>
                      <div className="space-y-1.5">
                        <Label htmlFor="signup-state">{t('auth.state')}</Label>
                        <Input
                          id="signup-state"
                          value={stateName}
                          onChange={(e) => {
                            setStateName(e.target.value)
                            clearFieldError('state')
                          }}
                          placeholder="Uttar Pradesh"
                        />
                        {fieldErrors.state ? (
                          <p className="text-xs text-destructive">{fieldErrors.state}</p>
                        ) : null}
                      </div>
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="signup-facility">
                        {t('auth.facilityName')} ({t('common.optional')})
                      </Label>
                      <Input
                        id="signup-facility"
                        value={facilityName}
                        onChange={(e) => {
                          setFacilityName(e.target.value)
                          clearFieldError('facility_name')
                        }}
                        placeholder={lang === 'hi' ? 'मुख्य संयंत्र' : 'Main Plant'}
                      />
                      {fieldErrors.facility_name ? (
                        <p className="text-xs text-destructive">{fieldErrors.facility_name}</p>
                      ) : null}
                    </div>
                    <Button
                      type="submit"
                      className="w-full"
                      disabled={submitting !== null}
                    >
                      {submitting === 'signup' ? (
                        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      ) : null}
                      {t('auth.signUpButton')}
                    </Button>
                  </form>
                </TabsContent>

                <TabsContent value="invite" className="mt-4">
                  <form onSubmit={handleAcceptInvite} className="space-y-3.5" noValidate>
                    <p className="text-xs text-muted-foreground leading-relaxed">
                      {t('auth.inviteHint')}
                    </p>
                    <div className="space-y-1.5">
                      <Label htmlFor="invite-token">{t('auth.inviteToken')}</Label>
                      <Input
                        id="invite-token"
                        value={inviteToken}
                        onChange={(e) => {
                          setInviteToken(e.target.value)
                          clearFieldError('token')
                        }}
                        placeholder="ck_inv_..."
                        className="font-mono text-xs"
                        required
                      />
                      {fieldErrors.token ? (
                        <p className="text-xs text-destructive">{fieldErrors.token}</p>
                      ) : null}
                    </div>
                    <Button
                      type="submit"
                      className="w-full"
                      disabled={submitting !== null}
                    >
                      {submitting === 'invite' ? (
                        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      ) : null}
                      {t('auth.acceptInviteButton')}
                    </Button>
                  </form>
                </TabsContent>
              </Tabs>
            </CardContent>
          </Card>

          <p className="flex items-center justify-center gap-1.5 text-[11px] text-muted-foreground text-center">
            <ShieldCheck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>{t('onboarding.noTaxIdNotice')}</span>
          </p>
        </div>
      </main>
    </div>
  )
}
