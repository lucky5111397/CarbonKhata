import React, { useState, useEffect } from 'react'
import { Download, CheckCircle2, Wifi, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>
}

export const PWAInstallPrompt: React.FC = () => {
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
    <div className="bg-emerald-50/90 border border-emerald-200/80 backdrop-blur-sm rounded-2xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 shadow-sm transition-all">
      <div className="flex items-center gap-3">
        <img
          src="/carbonkhata-logo.png"
          alt="CarbonKhata Logo"
          className="w-9 h-9 object-contain rounded-xl shadow-xs shrink-0"
        />
        <div>
          <div className="flex items-center gap-2">
            <span className="text-xs font-bold text-slate-900">Install CarbonKhata App</span>
            <Badge variant="success" className="text-[10px] px-1.5 py-0">
              <Wifi className="w-3 h-3 mr-1" />
              Offline Ready PWA
            </Badge>
          </div>
          <p className="text-[11px] text-slate-500 mt-0.5">
            Install on your phone or desktop for instant zero-latency industrial audits without an app store.
          </p>
        </div>
      </div>

      <div className="flex items-center gap-2 self-end sm:self-auto">
        <Button
          variant="ghost"
          size="sm"
          className="h-8 text-[11px] text-slate-500 hover:text-slate-700"
          onClick={() => setIsDismissed(true)}
        >
          <X className="w-3.5 h-3.5 mr-1" />
          Dismiss
        </Button>
        {deferredPrompt ? (
          <Button
            size="sm"
            className="h-8 bg-emerald-600 hover:bg-emerald-700 text-white text-[11px] font-semibold rounded-xl"
            onClick={handleInstallClick}
          >
            <Download className="w-3.5 h-3.5 mr-1" />
            Install App
          </Button>
        ) : (
          <div className="flex items-center text-[11px] text-emerald-700 font-medium bg-emerald-100/60 px-2.5 py-1 rounded-lg">
            <CheckCircle2 className="w-3.5 h-3.5 mr-1" />
            PWA Standalone Enabled
          </div>
        )}
      </div>
    </div>
  )
}
