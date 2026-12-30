import React from 'react'
import {
  Building2,
  Calendar,
  ChevronDown,
  Factory,
  Languages,
  LogOut,
  Menu,
  MessageSquareText,
  Monitor,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Sun,
  UserCircle2,
  Wand2,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from '@/components/ui/tooltip'
import { cn } from '@/lib/utils'
import { useTheme } from '@/lib/theme'
import { useI18n } from '@/lib/i18n'
import { getNavGroupsForRole, type AppRoute } from '@/components/BottomNav'
import type {
  AuthContext,
  Facility,
  ReportingPeriod,
  Role,
} from '@/types/platform'

export interface DesktopSidebarProps {
  activeRoute: AppRoute
  onSelectRoute: (route: AppRoute) => void
  collapsed: boolean
  onToggleCollapsed: () => void
  role?: Role | null
  orgName?: string | null
  onOpenWizard?: () => void
}

export const DesktopSidebar: React.FC<DesktopSidebarProps> = ({
  activeRoute,
  onSelectRoute,
  collapsed,
  onToggleCollapsed,
  role,
  orgName,
  onOpenWizard,
}) => {
  const { t } = useI18n()
  const groups = getNavGroupsForRole(role)

  return (
    <aside
        aria-label={t('app.name')}
      className={cn(
        'hidden lg:sticky lg:top-0 lg:flex lg:h-screen flex-col shrink-0 border-r border-sidebar-border bg-sidebar text-sidebar-foreground transition-[width] duration-150 print:hidden',
        collapsed ? 'w-[64px]' : 'w-[244px]'
      )}
    >
      {/* Brand header */}
      <div
        className={cn(
          'flex shrink-0 items-center border-b border-sidebar-border px-3',
          collapsed ? 'flex-col gap-2 py-2' : 'h-14 justify-between'
        )}
      >
        <button
          type="button"
          onClick={collapsed ? onToggleCollapsed : () => onSelectRoute(role === 'buyer_reviewer' ? 'buyer_reports' : 'overview')}
          aria-label={collapsed ? t('common.expand') : t('app.name')}
          aria-expanded={collapsed ? false : undefined}
          aria-controls={collapsed ? 'desktop-sidebar-navigation' : undefined}
          className="flex items-center gap-2.5 min-w-0 rounded-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <img
            src="/carbonkhata-logo.svg"
            alt="CarbonKhata"
            className="h-7 w-7 rounded-md shrink-0"
          />
          {!collapsed ? (
            <div className="min-w-0 text-left">
              <div className="text-sm font-semibold tracking-tight text-foreground truncate">
                {t('app.name')}
              </div>
              {orgName ? (
                <div className="text-[11px] text-muted-foreground truncate">{orgName}</div>
              ) : null}
            </div>
          ) : null}
        </button>

        <Tooltip>
          <TooltipTrigger asChild>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              className="h-8 w-8 shrink-0 text-muted-foreground"
              onClick={onToggleCollapsed}
              aria-label={t(collapsed ? 'common.expand' : 'common.collapse')}
              aria-expanded={!collapsed}
              aria-controls="desktop-sidebar-navigation"
            >
              {collapsed ? (
                <PanelLeftOpen className="h-4 w-4" aria-hidden="true" />
              ) : (
                <PanelLeftClose className="h-4 w-4" aria-hidden="true" />
              )}
            </Button>
          </TooltipTrigger>
          <TooltipContent side="right">{t(collapsed ? 'common.expand' : 'common.collapse')}</TooltipContent>
        </Tooltip>
      </div>

      {/* Grouped Navigation */}
      <nav id="desktop-sidebar-navigation" className="min-h-0 flex-1 overflow-y-auto px-2 py-3 space-y-4">
        {groups.map((group) => (
          <div key={group.id} className="space-y-0.5">
            {!collapsed ? (
              <div className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
                {t(group.labelKey)}
              </div>
            ) : null}
            {group.items.map((item) => {
              const Icon = item.icon
              const isActive = activeRoute === item.id
              const btn = (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onSelectRoute(item.id)}
                  aria-label={collapsed ? t(item.labelKey) : undefined}
                  aria-current={isActive ? 'page' : undefined}
                  className={cn(
                    'flex w-full items-center gap-2.5 rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                    collapsed ? 'justify-center px-0 py-2' : 'px-2.5 py-1.5',
                    isActive
                      ? 'bg-sidebar-accent text-sidebar-accent-foreground'
                      : 'text-muted-foreground hover:bg-muted/70 hover:text-foreground'
                  )}
                >
                  <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                  {!collapsed ? <span className="truncate">{t(item.labelKey)}</span> : null}
                </button>
              )

              if (collapsed) {
                return (
                  <Tooltip key={item.id}>
                    <TooltipTrigger asChild>{btn}</TooltipTrigger>
                    <TooltipContent side="right">{t(item.labelKey)}</TooltipContent>
                  </Tooltip>
                )
              }
              return btn
            })}

            {group.showWizardButton && onOpenWizard ? (
              collapsed ? (
                <Tooltip>
                  <TooltipTrigger asChild>
                    <button
                      type="button"
                      onClick={onOpenWizard}
                      className="flex w-full items-center justify-center rounded-md py-2 text-muted-foreground hover:bg-muted/70 hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                      aria-label={t('nav.wizard')}
                    >
                      <Wand2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                    </button>
                  </TooltipTrigger>
                  <TooltipContent side="right">{t('nav.wizard')}</TooltipContent>
                </Tooltip>
              ) : (
                <button
                  type="button"
                  onClick={onOpenWizard}
                  className="flex w-full items-center gap-2.5 rounded-md px-2.5 py-1.5 text-sm font-medium text-muted-foreground hover:bg-muted/70 hover:text-foreground transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <Wand2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span className="truncate">{t('nav.wizard')}</span>
                </button>
              )
            ) : null}
          </div>
        ))}
      </nav>

    </aside>
  )
}

export interface NavbarProps {
  auth: AuthContext
  periods: ReportingPeriod[]
  activePeriodId: string | null
  onSwitchOrg: (orgId: string) => void
  onSwitchFacility: (facilityId: string) => void
  onSwitchPeriod: (periodId: string) => void
  onOpenMobileMenu: () => void
  onOpenAssistant: () => void
  onSignOut: () => void
  primaryAction?: {
    label: string
    onClick: () => void
    icon?: React.ReactNode
  } | null
}

export const Navbar: React.FC<NavbarProps> = ({
  auth,
  periods,
  activePeriodId,
  onSwitchOrg,
  onSwitchFacility,
  onSwitchPeriod,
  onOpenMobileMenu,
  onOpenAssistant,
  onSignOut,
  primaryAction,
}) => {
  const { t, lang, setLang } = useI18n()
  const { theme, setTheme } = useTheme()

  const activeOrg = auth.active_org
  const activeFacility: Facility | null = auth.active_facility
  const activePeriod = periods.find((p) => p.id === activePeriodId) || null
  const isBuyer = auth.role === 'buyer_reviewer'

  return (
    <header className="sticky top-0 z-30 h-14 border-b border-border bg-card print:hidden">
      <div className="flex h-full items-center justify-between gap-2 px-3 sm:px-5">
        {/* Left: mobile menu + context switchers */}
        <div className="flex items-center gap-2 min-w-0">
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="lg:hidden h-9 w-9 shrink-0"
            onClick={onOpenMobileMenu}
            aria-label={t('nav.openMenu')}
          >
            <Menu className="h-5 w-5" aria-hidden="true" />
          </Button>

          <img
            src="/carbonkhata-logo.svg"
            alt="CarbonKhata"
            className="h-7 w-7 rounded-md lg:hidden shrink-0"
          />

          {/* Org switcher */}
          {auth.orgs.length > 0 ? (
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  className="hidden sm:inline-flex h-8 max-w-[180px] gap-1.5 text-xs font-medium"
                >
                  <Building2 className="h-3.5 w-3.5 text-muted-foreground shrink-0" aria-hidden="true" />
                  <span className="truncate">{activeOrg?.name || t('common.organisation')}</span>
                  <ChevronDown className="h-3 w-3 text-muted-foreground shrink-0" aria-hidden="true" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="start" className="w-60">
                <DropdownMenuLabel>{t('common.organisation')}</DropdownMenuLabel>
                <DropdownMenuSeparator />
                {auth.orgs.map((org) => (
                  <DropdownMenuItem
                    key={org.id}
                    onClick={() => onSwitchOrg(org.id)}
                    className={cn(
                      'flex flex-col items-start gap-0.5',
                      org.id === activeOrg?.id && 'bg-accent text-accent-foreground'
                    )}
                  >
                    <span className="font-medium truncate w-full">{org.name}</span>
                    <span className="text-[11px] text-muted-foreground">
                      {t(`settings.role${org.role === 'owner' ? 'Owner' : org.role === 'operator' ? 'Operator' : 'Buyer'}`)}
                      {org.is_demo_sandbox ? ` · ${t('demoBanner.badge')}` : ''}
                    </span>
                  </DropdownMenuItem>
                ))}
              </DropdownMenuContent>
            </DropdownMenu>
          ) : null}

          {/* Facility switcher (supplier workspace) */}
          {!isBuyer && auth.facilities.length > 0 ? (
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  className="h-8 max-w-[170px] gap-1.5 text-xs font-medium"
                >
                  <Factory className="h-3.5 w-3.5 text-muted-foreground shrink-0" aria-hidden="true" />
                  <span className="truncate">{activeFacility?.name || t('common.facility')}</span>
                  <ChevronDown className="h-3 w-3 text-muted-foreground shrink-0" aria-hidden="true" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="start" className="w-56">
                <DropdownMenuLabel>{t('common.facility')}</DropdownMenuLabel>
                <DropdownMenuSeparator />
                {auth.facilities.map((fac) => (
                  <DropdownMenuItem
                    key={fac.id}
                    onClick={() => onSwitchFacility(fac.id)}
                    className={cn(fac.id === activeFacility?.id && 'bg-accent text-accent-foreground')}
                  >
                    <div className="min-w-0">
                      <div className="truncate font-medium">{fac.name}</div>
                      <div className="text-[11px] text-muted-foreground truncate">
                        {fac.code} · {fac.state}
                      </div>
                    </div>
                  </DropdownMenuItem>
                ))}
              </DropdownMenuContent>
            </DropdownMenu>
          ) : null}

          {/* Reporting period switcher */}
          {!isBuyer && periods.length > 0 ? (
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  className="hidden md:inline-flex h-8 max-w-[165px] gap-1.5 text-xs font-medium"
                >
                  <Calendar className="h-3.5 w-3.5 text-muted-foreground shrink-0" aria-hidden="true" />
                  <span className="truncate">{activePeriod?.label || t('common.period')}</span>
                  <ChevronDown className="h-3 w-3 text-muted-foreground shrink-0" aria-hidden="true" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="start" className="w-52">
                <DropdownMenuLabel>{t('common.period')}</DropdownMenuLabel>
                <DropdownMenuSeparator />
                {periods.map((p) => (
                  <DropdownMenuItem
                    key={p.id}
                    onClick={() => onSwitchPeriod(p.id)}
                    className={cn(p.id === activePeriodId && 'bg-accent text-accent-foreground')}
                  >
                    <span className="truncate">{p.label}</span>
                  </DropdownMenuItem>
                ))}
              </DropdownMenuContent>
            </DropdownMenu>
          ) : null}
        </div>

        {/* Right: contextual action, assistant, lang, theme, account */}
        <div className="flex items-center gap-1.5 shrink-0">
          {primaryAction ? (
            <Button
              type="button"
              size="sm"
              className="hidden sm:inline-flex h-8 text-xs"
              onClick={primaryAction.onClick}
            >
              {primaryAction.icon}
              <span>{primaryAction.label}</span>
            </Button>
          ) : null}

          <Button
            type="button"
            variant="outline"
            size="sm"
            className="h-8 gap-1.5 text-xs"
            onClick={onOpenAssistant}
            aria-label={t('nav.assistant')}
          >
            <MessageSquareText className="h-3.5 w-3.5" aria-hidden="true" />
            <span className="hidden md:inline">{t('nav.assistant')}</span>
          </Button>

          {/* Language toggle */}
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="h-8 px-2 text-xs font-medium"
            onClick={() => setLang(lang === 'en' ? 'hi' : 'en')}
            aria-label={t('auth.languageNote')}
          >
            <Languages className="h-3.5 w-3.5 sm:mr-1" aria-hidden="true" />
            <span className="hidden sm:inline">{lang === 'en' ? 'हिन्दी' : 'EN'}</span>
          </Button>

          {/* Theme dropdown */}
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className="h-8 w-8"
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
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuItem onClick={() => setTheme('light')}>
                <Sun className="h-4 w-4" aria-hidden="true" />
                {t('app.themeLight')}
              </DropdownMenuItem>
              <DropdownMenuItem onClick={() => setTheme('dark')}>
                <Moon className="h-4 w-4" aria-hidden="true" />
                {t('app.themeDark')}
              </DropdownMenuItem>
              <DropdownMenuItem onClick={() => setTheme('system')}>
                <Monitor className="h-4 w-4" aria-hidden="true" />
                {t('app.themeSystem')}
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>

          {/* Account menu */}
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className="h-8 w-8"
                aria-label={auth.user.full_name || auth.user.email}
              >
                <UserCircle2 className="h-4 w-4" aria-hidden="true" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-56">
              <DropdownMenuLabel className="font-normal">
                <div className="space-y-0.5">
                  <p className="text-sm font-medium text-foreground truncate">
                    {auth.user.full_name}
                  </p>
                  <p className="text-xs text-muted-foreground truncate">{auth.user.email}</p>
                  {auth.role ? (
                    <p className="text-[11px] text-primary font-medium pt-0.5">
                      {t(
                        `settings.role${
                          auth.role === 'owner'
                            ? 'Owner'
                            : auth.role === 'operator'
                              ? 'Operator'
                              : 'Buyer'
                        }`
                      )}
                    </p>
                  ) : null}
                </div>
              </DropdownMenuLabel>
              <DropdownMenuSeparator />
              <DropdownMenuItem onClick={onSignOut} className="text-destructive focus:text-destructive">
                <LogOut className="h-4 w-4" aria-hidden="true" />
                {t('nav.signOut')}
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </div>
    </header>
  )
}
