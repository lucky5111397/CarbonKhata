import { Badge, type BadgeProps } from '@/components/ui/badge'
import { useI18n } from '@/lib/i18n'

const STATUS_VARIANT_MAP: Record<string, BadgeProps['variant']> = {
  approved: 'success',
  shared: 'success',
  verified: 'success',
  complete: 'success',
  unique: 'success',
  ready: 'success',
  eligible: 'success',
  connected_last_request: 'success',
  measured: 'success',
  answered: 'success',
  active: 'success',
  completed: 'success',

  ready_for_approval: 'info',
  configured: 'info',
  projected: 'info',
  linked_to_consumption: 'info',
  in_progress: 'info',
  open: 'info',
  illustrative: 'warning',
  demo: 'warning',

  review_required: 'warning',
  needs_review: 'warning',
  needs_physical_quantity: 'warning',
  near_duplicate: 'warning',
  exact_duplicate: 'warning',
  partial: 'warning',
  pending: 'warning',
  reference_unverified: 'warning',
  illustrative_demo: 'warning',
  temporarily_unavailable: 'warning',
  missing_factor: 'warning',
  paused: 'warning',

  conflict: 'destructive',
  withdrawn: 'destructive',
  error: 'destructive',
  failed: 'destructive',
  revoked: 'destructive',
  rejected: 'destructive',
  ineligible: 'destructive',
  cancelled: 'destructive',

  draft: 'muted',
  excluded: 'muted',
  superseded: 'muted',
  retired: 'muted',
  closed: 'muted',
  reference: 'info',
  credit_note: 'info',
  return: 'info',
  manual_mode: 'secondary',
  not_configured: 'muted',
}

export interface StatusBadgeProps extends Omit<BadgeProps, 'variant'> {
  status: string
  label?: string
}

export function StatusBadge({ status, label, className, ...props }: StatusBadgeProps) {
  const { t } = useI18n()
  const key = (status || 'draft').toLowerCase().replace(/\s+/g, '_')
  const variant = STATUS_VARIANT_MAP[key] ?? 'outline'
  const fallback = status ? status.replace(/_/g, ' ') : '—'
  const text = label ?? t(`statuses.${key}`, undefined, t(`assistant.status.${key}`, undefined, fallback))

  return (
    <Badge variant={variant} className={className} {...props}>
      {text}
    </Badge>
  )
}
