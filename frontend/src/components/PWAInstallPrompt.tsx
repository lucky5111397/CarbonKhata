import React, { useState, useEffect } from 'react'
import { Download, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { useI18n } from '@/lib/i18n'

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>
}

export const PWAInstallPrompt: React.FC = () => {
  const { lang } = useI18n()
  const [deferredPrompt, setDeferredPrompt] = useState<BeforeInstallPromptEvent | null>(null)
  const [isInstalled, setIsInstalled] = useState<boolean>(false)
  const [isDismissed, setIsDismissed] = useState<boolean>(false)

  useEffect(() => {
    const handleBeforeInstallPrompt = (e: Event) => {
      e.preventDefault()
      setDeferredPrompt(e as BeforeInstallPromptEvent)
    }

    const handleAppInstalled = () => {
      setIsInstalled(true)
      setDeferredPrompt(null)
    }

    window.addEventListener('beforeinstallprompt', handleBeforeInstallPrompt)
    window.addEventListener('appinstalled', handleAppInstalled)

    if (window.matchMedia('(display-mode: standalone)').matches) {
      setIsInstalled(true)
    }

    return () => {
      window.removeEventListener('beforeinstallprompt', handleBeforeInstallPrompt)
      window.removeEventListener('appinstalled', handleAppInstalled)
    }
  }, [])

  const handleInstallClick = async () => {
    if (!deferredPrompt) return
    await deferredPrompt.prompt()
    const choice = await deferredPrompt.userChoice
    if (choice.outcome === 'accepted') {
      setIsInstalled(true)
    }
    setDeferredPrompt(null)
  }

  if (isInstalled || isDismissed || !deferredPrompt) {
    return null
  }

  return (
    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-lg border border-border bg-card px-4 py-3 print:hidden">
      <div className="flex items-center gap-3 min-w-0">
        <img
          src="/carbonkhata-logo.svg"
          alt="CarbonKhata"
          className="h-8 w-8 rounded-md shrink-0"
        />
        <div className="min-w-0">
          <p className="text-sm font-medium text-foreground">
            {lang === 'hi' ? 'CarbonKhata डेस्कटॉप/फ़ोन पर इंस्टॉल करें' : 'Install CarbonKhata app'}
          </p>
          <p className="text-xs text-muted-foreground">
            {lang === 'hi'
              ? 'ऐप शेल त्वरित खुलता है। निजी बिल, दस्तावेज़ और API डेटा कैश नहीं होते।'
              : 'Quick access app shell. Private documents, API data, and reports are never cached offline.'}
          </p>
        </div>
      </div>

      <div className="flex items-center gap-2 self-end sm:self-auto shrink-0">
        <Button
          variant="ghost"
          size="sm"
          onClick={() => setIsDismissed(true)}
          aria-label={lang === 'hi' ? 'बंद करें' : 'Dismiss'}
        >
          <X className="h-3.5 w-3.5" aria-hidden="true" />
          {lang === 'hi' ? 'हटाएं' : 'Dismiss'}
        </Button>
        <Button size="sm" onClick={handleInstallClick}>
          <Download className="h-3.5 w-3.5" aria-hidden="true" />
          {lang === 'hi' ? 'इंस्टॉल करें' : 'Install'}
        </Button>
      </div>
    </div>
  )
}
