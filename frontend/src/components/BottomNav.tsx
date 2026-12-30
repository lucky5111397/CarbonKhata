import React from 'react'
import {
  LayoutDashboard,
  BookOpen,
  FileUp,
  FileSpreadsheet,
  BarChart3,
  GitFork,
  TrendingUp,
  Wallet,
  SlidersHorizontal,
  FileCheck2,
  Wand2,
  Building2,
  Settings,
  MessageSquare,
  Layers,
  ShieldCheck,
  Landmark,
  Target,
  Activity,
  X,
} from 'lucide-react'
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
} from '@/components/ui/sheet'
import { cn } from '@/lib/utils'
import { useI18n } from '@/lib/i18n'
import type { Role } from '@/types/platform'

export type AppRoute =
  | 'overview'
  | 'ledger'
  | 'documents'
  | 'evidence'
  | 'tally'
  | 'hotspots'
  | 'flow'
  | 'trends'
  | 'upgrades'
  | 'simulator'
  | 'financing'
  | 'impact'
  | 'reports'
  | 'onboarding'
  | 'settings'
  | 'buyer_reports'
  | 'buyer_targets'
  | 'buyer_rollup'
  | 'buyer_clarifications'

export interface NavItemDef {
  id: AppRoute
  labelKey: string
  icon: React.ComponentType<{ className?: string }>
  action?: 'wizard'
}

export interface NavGroupDef {
  id: string
  labelKey: string
  items: NavItemDef[]
  showWizardButton?: boolean
}

export function getNavGroupsForRole(role: Role | null | undefined): NavGroupDef[] {
  if (role === 'buyer_reviewer') {
    return [
      {
        id: 'buyer',
        labelKey: 'nav.groups.buyer',
        items: [
          { id: 'buyer_reports', labelKey: 'nav.buyerReports', icon: FileCheck2 },
          { id: 'buyer_targets', labelKey: 'nav.buyerTargets', icon: Target },
          { id: 'buyer_rollup', labelKey: 'nav.buyerRollup', icon: Layers },
          { id: 'buyer_clarifications', labelKey: 'nav.buyerClarifications', icon: MessageSquare },
        ],
      },
    ]
  }

  return [
    {
      id: 'overview',
      labelKey: 'nav.groups.supplier',
      items: [{ id: 'overview', labelKey: 'nav.overview', icon: LayoutDashboard }],
    },
    {
      id: 'records',
      labelKey: 'nav.groups.records',
      items: [
        { id: 'ledger', labelKey: 'nav.ledger', icon: BookOpen },
        { id: 'documents', labelKey: 'nav.documents', icon: FileUp },
        { id: 'evidence', labelKey: 'nav.evidence', icon: ShieldCheck },
        { id: 'tally', labelKey: 'nav.tally', icon: FileSpreadsheet },
      ],
    },
    {
      id: 'emissions',
      labelKey: 'nav.groups.emissions',
      items: [
        { id: 'hotspots', labelKey: 'nav.hotspots', icon: BarChart3 },
        { id: 'flow', labelKey: 'nav.flow', icon: GitFork },
        { id: 'trends', labelKey: 'nav.trends', icon: TrendingUp },
      ],
    },
    {
      id: 'planning',
      labelKey: 'nav.groups.planning',
      items: [
        { id: 'upgrades', labelKey: 'nav.upgrades', icon: Wallet },
        { id: 'simulator', labelKey: 'nav.simulator', icon: SlidersHorizontal },
      ],
    },
    {
      id: 'financing',
      labelKey: 'nav.groups.financing',
      items: [{ id: 'financing', labelKey: 'nav.financing', icon: Landmark }],
    },
    {
      id: 'impact',
      labelKey: 'nav.groups.impact',
      items: [{ id: 'impact', labelKey: 'nav.impact', icon: Activity }],
    },
    {
      id: 'reporting',
      labelKey: 'nav.groups.reporting',
      items: [{ id: 'reports', labelKey: 'nav.reports', icon: FileCheck2 }],
      showWizardButton: true,
    },
    {
      id: 'workspace',
      labelKey: 'nav.groups.workspace',
      items: [
        { id: 'onboarding', labelKey: 'nav.onboarding', icon: Building2 },
        { id: 'settings', labelKey: 'nav.settings', icon: Settings },
      ],
    },
  ]
}

export interface BottomNavProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  activeRoute: AppRoute
  onSelectRoute: (route: AppRoute) => void
  role?: Role | null
  orgName?: string | null
  facilityName?: string | null
  onOpenWizard?: () => void
}

/**
 * Single accessible mobile navigation drawer (replaces overlapping bottom tab bars).
 */
export const BottomNav: React.FC<BottomNavProps> = ({
  open,
  onOpenChange,
  activeRoute,
  onSelectRoute,
  role,
  orgName,
  facilityName,
  onOpenWizard,
}) => {
  const { t } = useI18n()
  const groups = getNavGroupsForRole(role)

  const handleNavigate = (route: AppRoute) => {
    onSelectRoute(route)
    onOpenChange(false)
  }

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent
        side="left"
        className="w-[290px] max-w-[85vw] p-0 bg-sidebar text-sidebar-foreground border-sidebar-border"
      >
        <SheetHeader className="px-4 py-4 border-b border-sidebar-border pr-12">
          <div className="flex items-center gap-2.5">
            <img
              src="/carbonkhata-logo.svg"
              alt="CarbonKhata"
              className="h-7 w-7 rounded-md shrink-0"
            />
            <div className="min-w-0">
              <SheetTitle className="text-sm font-semibold text-foreground truncate">
                {t('app.name')}
              </SheetTitle>
              <SheetDescription className="text-[11px] truncate">
                {orgName || t('app.tagline')}
                {facilityName ? ` · ${facilityName}` : ''}
              </SheetDescription>
            </div>
          </div>
          <button
            type="button"
            className="sr-only"
            onClick={() => onOpenChange(false)}
          >
            <X className="h-4 w-4" aria-hidden="true" />
            {t('nav.closeMenu')}
          </button>
        </SheetHeader>

        <nav
          aria-label={t('nav.openMenu')}
          className="flex-1 overflow-y-auto px-3 py-3 space-y-5"
        >
          {groups.map((group) => (
            <div key={group.id} className="space-y-1">
              <div className="px-2.5 pb-1 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                {t(group.labelKey)}
              </div>
              {group.items.map((item) => {
                const Icon = item.icon
                const isActive = activeRoute === item.id
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => handleNavigate(item.id)}
                    aria-current={isActive ? 'page' : undefined}
                    className={cn(
                      'flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                      isActive
                        ? 'bg-sidebar-accent text-sidebar-accent-foreground'
                        : 'text-muted-foreground hover:bg-muted/70 hover:text-foreground'
                    )}
                  >
                    <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                    <span className="truncate">{t(item.labelKey)}</span>
                  </button>
                )
              })}
              {group.showWizardButton && onOpenWizard ? (
                <button
                  type="button"
                  onClick={() => {
                    onOpenChange(false)
                    onOpenWizard()
                  }}
                  className="flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-sm font-medium text-muted-foreground hover:bg-muted/70 hover:text-foreground transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <Wand2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span className="truncate">{t('nav.wizard')}</span>
                </button>
              ) : null}
            </div>
          ))}
        </nav>
      </SheetContent>
    </Sheet>
  )
}
