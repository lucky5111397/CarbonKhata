import { AlertTriangle, Lock, RefreshCw, WifiOff } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { useI18n } from '@/lib/i18n'

export type ErrorStateKind = 'generic' | 'permission' | 'unavailable' | 'conflict'

export interface ErrorStateProps {
  kind?: ErrorStateKind
  title?: string
  message?: string
  onRetry?: () => void
  retryLabel?: string
  className?: string
}

export function ErrorState({
  kind = 'generic',
  title,
  message,
  onRetry,
  retryLabel,
  className,
}: ErrorStateProps) {
  const { t } = useI18n()

  const Icon =
    kind === 'permission'
      ? Lock
      : kind === 'unavailable'
        ? WifiOff
        : AlertTriangle

  const resolvedTitle =
    title ??
    (kind === 'permission'
      ? t('errors.forbidden')
      : kind === 'unavailable'
        ? t('errors.unavailable')
        : kind === 'conflict'
          ? t('errors.conflict')
          : t('errors.generic'))

  const resolvedMessage =
    message ??
    (kind === 'unavailable' ? t('errors.network') : undefined)

  return (
    <div
      role="alert"
      className={cn(
        'flex flex-col items-start gap-3 rounded-xl border border-destructive/30 bg-card p-5 sm:flex-row sm:items-center sm:justify-between',
        className
      )}
    >
      <div className="flex items-start gap-3">
        <div className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-destructive/25 bg-destructive/10 text-destructive">
          <Icon className="h-4 w-4" aria-hidden="true" />
        </div>
        <div className="space-y-1">
          <h3 className="text-sm font-semibold text-foreground">{resolvedTitle}</h3>
          {resolvedMessage ? (
            <p className="text-xs text-muted-foreground leading-relaxed max-w-2xl">
              {resolvedMessage}
            </p>
          ) : null}
        </div>
      </div>
      {onRetry && kind !== 'permission' ? (
        <Button variant="outline" size="sm" onClick={onRetry} className="shrink-0">
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          {retryLabel ?? t('common.retry')}
        </Button>
      ) : null}
    </div>
  )
}
