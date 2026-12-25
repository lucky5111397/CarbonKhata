import React, { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App'
import { ThemeProvider } from '@/lib/theme'
import { I18nProvider, useI18n } from '@/lib/i18n'
import { TooltipProvider } from '@/components/ui/tooltip'
import { Toaster } from '@/components/ui/sonner'
import { Button } from '@/components/ui/button'
import { AlertTriangle, RotateCcw } from 'lucide-react'

interface ErrorBoundaryState {
  hasError: boolean
  errorMessage: string | null
}

function ErrorFallback({
  message,
  onReload,
}: {
  message: string | null
  onReload: () => void
}) {
  const { t } = useI18n()
  return (
    <div className="min-h-screen bg-background text-foreground flex items-center justify-center p-6">
      <div
        role="alert"
        className="w-full max-w-md rounded-xl border border-border bg-card p-6 space-y-4 shadow-sm"
      >
        <div className="flex items-start gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-destructive/25 bg-destructive/10 text-destructive">
            <AlertTriangle className="h-4 w-4" aria-hidden="true" />
          </div>
          <div className="space-y-1">
            <h1 className="text-base font-semibold text-foreground">
              {t('errors.errorBoundaryTitle')}
            </h1>
            <p className="text-sm text-muted-foreground leading-relaxed">
              {t('errors.errorBoundaryBody')}
            </p>
            {message ? (
              <p className="mt-2 rounded-md border border-border bg-muted px-2.5 py-1.5 font-mono text-xs text-muted-foreground break-words">
                {message}
              </p>
            ) : null}
          </div>
        </div>
        <div className="flex items-center justify-end gap-2">
          <Button variant="outline" size="sm" onClick={onReload}>
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            {t('common.retry')}
          </Button>
          <Button size="sm" onClick={() => window.location.reload()}>
            {t('nav.overview')}
          </Button>
        </div>
      </div>
    </div>
  )
}

class RootErrorBoundary extends React.Component<
  { children: React.ReactNode },
  ErrorBoundaryState
> {
  constructor(props: { children: React.ReactNode }) {
    super(props)
    this.state = { hasError: false, errorMessage: null }
  }

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return {
      hasError: true,
      errorMessage: error?.message || null,
    }
  }

  override componentDidCatch(_error: Error, _errorInfo: React.ErrorInfo): void {
    // Error details are surfaced cleanly via fallback UI without logging secrets.
  }

  handleReset = () => {
    this.setState({ hasError: false, errorMessage: null })
  }

  override render() {
    if (this.state.hasError) {
      return (
        <ErrorFallback
          message={this.state.errorMessage}
          onReload={this.handleReset}
        />
      )
    }
    return this.props.children
  }
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ThemeProvider>
      <I18nProvider>
        <TooltipProvider delayDuration={150}>
          <RootErrorBoundary>
            <App />
          </RootErrorBoundary>
          <Toaster />
        </TooltipProvider>
      </I18nProvider>
    </ThemeProvider>
  </StrictMode>,
)
