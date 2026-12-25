import React, { useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import {
  AlertCircle,
  Loader2,
  RotateCcw,
  Send,
  StopCircle,
} from 'lucide-react'
import { getAIStatus, sendChatMessage } from '@/services/api'
import type { AuditInput, AuditResult, CircularIntervention } from '@/types/audit'
import type { AIStatusResponse, ChatMessage } from '@/types/chat'
import type { Role } from '@/types/platform'
import { useI18n } from '@/lib/i18n'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Input } from '@/components/ui/input'
import { Checkbox } from '@/components/ui/checkbox'
import { Label } from '@/components/ui/label'
import { StatusBadge } from '@/components/ui/status-badge'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'

export interface ChatAssistantProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  role?: Role
  orgId?: string
  facilityId?: string
  periodId?: string
  auditInput?: AuditInput | null
  auditResult?: AuditResult | null
  recommendations?: CircularIntervention[]
  activeInterventionIds?: string[]
  onSelectTab?: (route: string) => void
  onOpenReport?: () => void
  onToggleIntervention?: (id: string) => void
}

function isSafeUrl(href?: string): boolean {
  if (!href) return false
  const trimmed = href.trim()
  if (trimmed.startsWith('#') || trimmed.startsWith('/')) return true
  try {
    const parsed = new URL(trimmed)
    return parsed.protocol === 'https:' || parsed.protocol === 'http:' || parsed.protocol === 'mailto:'
  } catch {
    return false
  }
}

export const ChatAssistant: React.FC<ChatAssistantProps> = ({
  open,
  onOpenChange,
  role,
  facilityId,
  periodId,
  auditInput,
  auditResult,
  activeInterventionIds = [],
}) => {
  const { t, lang } = useI18n()
  const isBuyer = role === 'buyer_reviewer'

  const [isMobile, setIsMobile] = useState<boolean>(() =>
    typeof window !== 'undefined' ? window.matchMedia('(max-width: 767px)').matches : false
  )
  const [aiStatus, setAiStatus] = useState<AIStatusResponse | null>(null)
  const [allowFallback, setAllowFallback] = useState<boolean>(false)
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [inputText, setInputText] = useState('')
  const [loading, setLoading] = useState(false)
  const [lastError, setLastError] = useState<{ query: string; message: string } | null>(null)

  const abortRef = useRef<AbortController | null>(null)
  const endRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const mq = window.matchMedia('(max-width: 767px)')
    const listener = (e: MediaQueryListEvent) => setIsMobile(e.matches)
    setIsMobile(mq.matches)
    mq.addEventListener('change', listener)
    return () => mq.removeEventListener('change', listener)
  }, [])

  useEffect(() => {
    if (!open) return
    const controller = new AbortController()
    getAIStatus({ signal: controller.signal })
      .then((res) => setAiStatus(res))
      .catch(() => {
        if (!controller.signal.aborted) {
          setAiStatus({ status: 'temporarily_unavailable' })
        }
      })
    return () => controller.abort()
  }, [open])

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, loading])

  useEffect(() => {
    return () => {
      abortRef.current?.abort()
    }
  }, [])

  const suggestedPrompts = isBuyer
    ? lang === 'hi'
      ? [
          'साझा रिपोर्ट की सीमा (boundary) और कवरेज समझाइए।',
          'कौन-से एमिशन फैक्टर वर्जन उपयोग किए गए हैं?',
          'आंशिक (partial) रिपोर्ट का क्या अर्थ है?',
        ]
      : [
          'Explain the boundary and coverage of the shared report.',
          'Which emission factor versions were used?',
          'What does partial coverage mean for comparison?',
        ]
    : lang === 'hi'
      ? [
          'सबसे बड़ा उत्सर्जन स्रोत कौन-सा है और क्यों?',
          'डुप्लिकेट रिकॉर्ड हटाने का कुल पर क्या असर पड़ा?',
          'मौजूदा बजट में कौन-सा अपग्रेड पहले चुनना चाहिए?',
        ]
      : [
          'What is the largest emission source and how is it calculated?',
          'How did duplicate exclusions affect the reported total?',
          'Which upgrade fits best within the current budget?',
        ]

  const geminiAvailable = Boolean(
    aiStatus?.providers?.gemini?.configured || aiStatus?.gemini?.configured
  )
  const providerStatusKey = String(aiStatus?.status || 'manual_mode')

  const handleCancel = () => {
    abortRef.current?.abort()
    abortRef.current = null
    setLoading(false)
  }

  const handleSend = async (overrideQuery?: string) => {
    const query = (overrideQuery ?? inputText).trim()
    if (!query || loading) return

    const userMsg: ChatMessage = {
      id: `usr-${Date.now()}`,
      role: 'user',
      content: query,
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      language: lang,
    }
    const nextHistory = [...messages, userMsg]
    setMessages(nextHistory)
    setInputText('')
    setLastError(null)
    setLoading(true)

    const controller = new AbortController()
    abortRef.current = controller

    try {
      const response = await sendChatMessage(
        {
          messages: nextHistory.map((m) => ({ role: m.role, content: m.content })),
          // Never pass supplier audit objects when in buyer_reviewer mode.
          audit_input: isBuyer ? null : auditInput ?? null,
          audit_result: isBuyer ? null : auditResult ?? null,
          active_interventions: isBuyer ? [] : activeInterventionIds,
          language: lang,
          allow_fallback: allowFallback,
          facility_id: isBuyer ? null : facilityId ?? null,
          period_id: isBuyer ? null : periodId ?? null,
        },
        { signal: controller.signal }
      )

      const assistantMsg: ChatMessage = {
        id: `asst-${Date.now()}`,
        role: 'assistant',
        content: response.reply,
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        suggested_actions: response.suggested_actions,
        provider_used: response.provider_used || response.engine || null,
        fallback_used: Boolean(response.fallback_used),
        mode: response.mode || null,
        citations: response.citations,
        language: response.language || lang,
      }
      setMessages((prev) => [...prev, assistantMsg])
      if (response.provider_status) {
        setAiStatus((prev) =>
          prev
            ? { ...prev, status: response.provider_status!, last_provider_used: response.provider_used }
            : { status: response.provider_status!, last_provider_used: response.provider_used }
        )
      }
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') return
      setLastError({
        query,
        message: err instanceof Error ? err.message : t('errors.network'),
      })
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null
        setLoading(false)
      }
    }
  }

  const innerContent = (
    <div className="flex h-full flex-col gap-3 min-h-0">
      {/* Honest Provider Status Bar (zero model calls) */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-muted/40 px-3 py-2 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge status={providerStatusKey} />
          {aiStatus?.last_provider_used ? (
            <span className="text-muted-foreground">
              {t('assistant.providerUsed')}: <strong className="text-foreground">{aiStatus.last_provider_used}</strong>
            </span>
          ) : null}
        </div>
        <Button
          type="button"
          size="sm"
          variant="ghost"
          className="h-7 px-2 text-xs"
          onClick={() => {
            setMessages([])
            setLastError(null)
          }}
        >
          <RotateCcw className="h-3 w-3" aria-hidden="true" />
          {t('common.clear')}
        </Button>
      </div>

      {/* Explicit Scope & Capability Guardrails */}
      <div className="text-[11px] text-muted-foreground leading-relaxed space-y-1">
        <p>{t('disclaimers.assistantLimits')}</p>
        {isBuyer ? <p className="font-medium text-foreground">{t('assistant.buyerScopeNote')}</p> : null}
      </div>

      {/* Optional Gemini Fallback Consent Toggle */}
      {geminiAvailable ? (
        <div className="flex items-center gap-2 rounded-lg border border-border px-3 py-2">
          <Checkbox
            id="assistant-allow-fallback"
            checked={allowFallback}
            onCheckedChange={(checked) => setAllowFallback(checked === true)}
          />
          <Label htmlFor="assistant-allow-fallback" className="text-xs cursor-pointer">
            {t('assistant.allowFallback')}
          </Label>
        </div>
      ) : null}

      {/* Message History */}
      <div className="flex-1 overflow-y-auto space-y-3 rounded-lg border border-border bg-background p-3 min-h-[220px]">
        {messages.length === 0 ? (
          <div className="space-y-3 py-2">
            <p className="text-xs font-medium text-muted-foreground">
              {t('assistant.suggestedTitle')}
            </p>
            <div className="flex flex-col gap-2">
              {suggestedPrompts.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => handleSend(prompt)}
                  className="rounded-lg border border-border bg-card px-3 py-2 text-left text-xs text-foreground hover:bg-muted/60 transition-colors"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg) => {
            const isUser = msg.role === 'user'
            return (
              <div
                key={msg.id}
                className={`flex flex-col gap-1 ${isUser ? 'items-end' : 'items-start'}`}
              >
                <div className="flex flex-wrap items-center gap-1.5 text-[10px] text-muted-foreground">
                  <span>{isUser ? 'You' : t('assistant.title')}</span>
                  {!isUser && msg.provider_used ? (
                    <Badge variant="muted" className="text-[10px] py-0">
                      {msg.provider_used}
                    </Badge>
                  ) : null}
                  {!isUser && msg.fallback_used ? (
                    <Badge variant="warning" className="text-[10px] py-0">
                      {t('assistant.fallbackBadge')}
                    </Badge>
                  ) : null}
                  <span className="tabular-nums">{msg.timestamp}</span>
                </div>

                <div
                  className={`max-w-[92%] rounded-xl px-3.5 py-2.5 text-sm leading-relaxed border ${
                    isUser
                      ? 'bg-accent text-accent-foreground border-primary/20'
                      : 'bg-card text-card-foreground border-border'
                  }`}
                >
                  {isUser ? (
                    <p className="whitespace-pre-wrap">{msg.content}</p>
                  ) : (
                    <div className="prose prose-sm max-w-none break-words text-sm [&_p]:mb-2 [&_p:last-child]:mb-0 [&_ul]:list-disc [&_ul]:pl-4 [&_ol]:list-decimal [&_ol]:pl-4 [&_code]:rounded [&_code]:bg-muted [&_code]:px-1 [&_code]:text-xs">
                      <ReactMarkdown
                        skipHtml
                        components={{
                          a: ({ href, children }) =>
                            isSafeUrl(href) ? (
                              <a
                                href={href}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="text-primary underline"
                              >
                                {children}
                              </a>
                            ) : (
                              <span>{children}</span>
                            ),
                        }}
                      >
                        {msg.content}
                      </ReactMarkdown>
                    </div>
                  )}
                </div>

                {!isUser && msg.citations && msg.citations.length > 0 ? (
                  <div className="max-w-[92%] rounded-lg border border-border bg-muted/30 px-2.5 py-1.5 text-[11px] text-muted-foreground space-y-0.5">
                    <span className="font-semibold text-foreground">{t('assistant.citations')}:</span>
                    {msg.citations.map((c, idx) => (
                      <div key={idx}>• {c.label}</div>
                    ))}
                  </div>
                ) : null}
              </div>
            )
          })
        )}

        {loading ? (
          <div className="flex items-center justify-between gap-2 rounded-lg border border-border bg-card px-3 py-2 text-xs text-muted-foreground">
            <span className="inline-flex items-center gap-2">
              <Loader2 className="h-3.5 w-3.5 animate-spin text-primary" aria-hidden="true" />
              Waiting for assistant response…
            </span>
            <Button type="button" size="sm" variant="outline" className="h-7 px-2" onClick={handleCancel}>
              <StopCircle className="h-3.5 w-3.5" aria-hidden="true" />
              {t('assistant.cancel')}
            </Button>
          </div>
        ) : null}

        {lastError ? (
          <div className="flex items-start justify-between gap-2 rounded-lg border border-destructive/40 bg-card px-3 py-2 text-xs text-destructive">
            <div className="flex items-start gap-1.5">
              <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>{lastError.message}</span>
            </div>
            <Button
              type="button"
              size="sm"
              variant="outline"
              className="h-7 shrink-0"
              onClick={() => handleSend(lastError.query)}
            >
              {t('common.retry')}
            </Button>
          </div>
        ) : null}

        <div ref={endRef} />
      </div>

      {/* Input Composer */}
      <form
        onSubmit={(e) => {
          e.preventDefault()
          handleSend()
        }}
        className="flex items-center gap-2 pt-1"
      >
        <Input
          value={inputText}
          onChange={(e) => setInputText(e.target.value)}
          placeholder={t('assistant.placeholder')}
          disabled={loading}
          aria-label={t('assistant.placeholder')}
        />
        <Button type="submit" size="sm" disabled={loading || !inputText.trim()}>
          <Send className="h-3.5 w-3.5" aria-hidden="true" />
          <span className="sr-only sm:not-sr-only">{t('assistant.send')}</span>
        </Button>
      </form>
    </div>
  )

  if (isMobile) {
    return (
      <Dialog open={open} onOpenChange={onOpenChange}>
        <DialogContent className="h-[100dvh] w-screen max-w-none rounded-none border-0 p-4 flex flex-col">
          <DialogHeader className="pb-2">
            <DialogTitle>{t('assistant.title')}</DialogTitle>
            <DialogDescription>{t('assistant.subtitle')}</DialogDescription>
          </DialogHeader>
          <div className="flex-1 min-h-0">{innerContent}</div>
        </DialogContent>
      </Dialog>
    )
  }

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="right" className="w-full sm:max-w-lg flex flex-col p-5">
        <SheetHeader className="pb-2">
          <SheetTitle>{t('assistant.title')}</SheetTitle>
          <SheetDescription>{t('assistant.subtitle')}</SheetDescription>
        </SheetHeader>
        <div className="flex-1 min-h-0">{innerContent}</div>
      </SheetContent>
    </Sheet>
  )
}
