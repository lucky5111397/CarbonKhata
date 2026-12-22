import React, { useState, useRef, useEffect } from 'react'
import ReactMarkdown from 'react-markdown'
import type { AuditInput, AuditResult, CircularIntervention } from '@/types/audit'
import type { ChatMessage, AIStatusResponse } from '@/types/chat'
import { sendChatMessage, getAIStatus } from '@/services/api'
import {
  X,
  Send,
  Sparkles,
  RotateCcw,
  ArrowRight,
  Bot,
  User,
  Cpu,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'

interface ChatAssistantProps {
  auditInput: AuditInput
  auditResult: AuditResult | null
  recommendations: CircularIntervention[]
  activeInterventionIds: string[]
  onSelectTab?: (tab: 'overview' | 'pareto' | 'flow' | 'recommendations' | 'simulator') => void
  onOpenReport?: () => void
  onToggleIntervention?: (id: string) => void
}

const PROMPT_CHIPS = [
  {
    label: 'Plant Leaks & Waste',
    query: 'Where is our factory losing heat, power, and money?',
  },
  {
    label: 'Biggest Pollution Spot',
    query: 'What is our biggest pollution source and how do we fix it?',
  },
  {
    label: 'Fastest Payback Upgrades',
    query: 'Which clean energy upgrades pay for themselves fastest?',
  },
  {
    label: 'Govt Green Compliance',
    query: 'How do our factory numbers look for government green reporting?',
  },
]

const createWelcomeMessage = (result: AuditResult | null): ChatMessage => {
  const facName = result?.facility_name || 'your facility'
  const emissions = result ? `${result.total_emissions_co2e_tonnes.toFixed(1)} tonnes CO2/month` : 'Active'
  const hotspot = result?.hotspots[0]?.stage_name || 'Analyzing'
  const hotspotPct = result?.hotspots[0]?.percentage_of_total
    ? ` (${result.hotspots[0].percentage_of_total.toFixed(0)}%)`
    : ''
  const circ = result ? `${result.circularity_index}/100` : '--'

  return {
    id: 'welcome',
    role: 'assistant',
    content:
      `Hello! I am your **CarbonKhata AI Assistant**.\n\n` +
      `Current factory telemetry for **${facName}**:\n` +
      `- **Monthly Smoke & CO2**: ${emissions}\n` +
      `- **Biggest Pollution Spot**: ${hotspot}${hotspotPct}\n` +
      `- **Recycling Score**: ${circ}\n\n` +
      `Ask me anything in plain English about saving fuel, cutting electric bills, or upgrading equipment!`,
    timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    engine: 'expert_heuristics',
    model_name: 'Industrial Expert Policy Engine',
  }
}

export const ChatAssistant: React.FC<ChatAssistantProps> = ({
  auditInput,
  auditResult,
  recommendations,
  activeInterventionIds,
  onSelectTab,
  onOpenReport,
  onToggleIntervention,
}) => {
  const [isOpen, setIsOpen] = useState(false)
  const [inputMessage, setInputMessage] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [aiStatus, setAiStatus] = useState<AIStatusResponse | null>(null)
  const [messages, setMessages] = useState<ChatMessage[]>([createWelcomeMessage(auditResult)])

  const messagesEndRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  useEffect(() => {
    getAIStatus().then(setAiStatus)
  }, [])

  useEffect(() => {
    if (auditResult) {
      setMessages((prev) => {
        if (prev.length === 1 && prev[0].id === 'welcome') {
          return [createWelcomeMessage(auditResult)]
        }
        return prev
      })
    }
  }, [auditResult])

  useEffect(() => {
    if (isOpen) {
      scrollToBottom()
      setTimeout(() => inputRef.current?.focus(), 150)
    }
  }, [isOpen, messages])

  const handleSendMessage = async (textToSend?: string) => {
    const query = (textToSend || inputMessage).trim()
    if (!query || isLoading) return

    const userMsg: ChatMessage = {
      id: `usr-${Date.now()}`,
      role: 'user',
      content: query,
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    }

    const updatedHistory = [...messages, userMsg]
    setMessages(updatedHistory)
    setInputMessage('')
    setIsLoading(true)

    try {
      const response = await sendChatMessage({
        messages: updatedHistory.map((m) => ({ role: m.role, content: m.content })),
        audit_input: auditInput,
        audit_result: auditResult,
        active_interventions: activeInterventionIds,
      })

      const botMsg: ChatMessage = {
        id: `bot-${Date.now()}`,
        role: 'assistant',
        content: response.reply,
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        suggested_actions: response.suggested_actions || [],
        engine: response.engine || (aiStatus?.live_ollama ? 'ollama_qwen3' : aiStatus?.live_gemini ? 'gemini_2_5_flash' : 'expert_heuristics'),
        model_name: response.model_name || (aiStatus?.live_ollama ? 'Ollama qwen3:8b' : aiStatus?.live_gemini ? 'Gemini 2.5 Flash' : 'Industrial Expert Policy Engine'),
      }

      setMessages((prev) => [...prev, botMsg])
    } catch {
      const errorMsg: ChatMessage = {
        id: `err-${Date.now()}`,
        role: 'assistant',
        content: 'I encountered an error connecting to the advisory service. Please check your network connection and try again.',
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      }
      setMessages((prev) => [...prev, errorMsg])
    } finally {
      setIsLoading(false)
    }
  }

  const handleResetChat = () => {
    setMessages([createWelcomeMessage(auditResult)])
  }

  const handleActionClick = (action: string) => {
    const act = action.toLowerCase()
    if (act.includes('report') || act.includes('brsr') || act.includes('compliance')) {
      if (onOpenReport) onOpenReport()
    } else if (act.includes('pareto') || act.includes('hotspot')) {
      if (onSelectTab) onSelectTab('pareto')
    } else if (act.includes('simulator') || act.includes('simulate')) {
      if (onSelectTab) onSelectTab('simulator')
    } else if (
      act.includes('solar') ||
      act.includes('dual-burner') ||
      act.includes('biomass') ||
      act.includes('economizer') ||
      act.includes('vfd') ||
      act.includes('membrane') ||
      act.includes('scrap')
    ) {
      const match = recommendations.find((r) =>
        r.title.toLowerCase().includes(act) ||
        r.id.toLowerCase().includes(act) ||
        act.includes(r.title.toLowerCase().slice(0, 8))
      )
      if (match && onToggleIntervention) {
        onToggleIntervention(match.id)
      }
      if (onSelectTab) onSelectTab('simulator')
    } else if (act.includes('solution') || act.includes('recommendation') || act.includes('intervention')) {
      if (onSelectTab) onSelectTab('recommendations')
    } else if (act.includes('flow') || act.includes('diagram') || act.includes('sankey')) {
      if (onSelectTab) onSelectTab('flow')
    }
    handleSendMessage(action)
  }

  const renderFormattedContent = (content: string) => {
    return (
      <div className="text-xs leading-relaxed text-slate-800 break-words space-y-2">
        <ReactMarkdown
          components={{
            h1: ({ children }) => (
              <h3 className="font-bold text-slate-900 text-sm mt-3 mb-1.5 border-b border-slate-100 pb-1">
                {children}
              </h3>
            ),
            h2: ({ children }) => (
              <h4 className="font-bold text-slate-900 text-xs sm:text-sm mt-2.5 mb-1">
                {children}
              </h4>
            ),
            h3: ({ children }) => (
              <h4 className="font-bold text-slate-900 text-xs sm:text-sm mt-2 mb-1">
                {children}
              </h4>
            ),
            h4: ({ children }) => (
              <h5 className="font-bold text-slate-900 text-xs mt-1.5 mb-0.5">
                {children}
              </h5>
            ),
            p: ({ children }) => <p className="leading-relaxed mb-1.5 last:mb-0">{children}</p>,
            strong: ({ children }) => (
              <strong className="font-semibold text-slate-950">{children}</strong>
            ),
            em: ({ children }) => <em className="italic text-slate-700">{children}</em>,
            ul: ({ children }) => (
              <ul className="my-1.5 pl-4 space-y-1 list-disc marker:text-emerald-600">{children}</ul>
            ),
            ol: ({ children }) => (
              <ol className="my-1.5 pl-4 space-y-1 list-decimal marker:text-emerald-700 font-medium">
                {children}
              </ol>
            ),
            li: ({ children }) => <li className="pl-0.5 leading-relaxed font-normal">{children}</li>,
            code: ({ children }) => (
              <code className="bg-slate-100 text-emerald-800 font-mono text-[11px] px-1 py-0.5 rounded border border-slate-200/80">
                {children}
              </code>
            ),
            blockquote: ({ children }) => (
              <blockquote className="border-l-2 border-emerald-500 pl-2.5 my-2 italic text-slate-600">
                {children}
              </blockquote>
            ),
            table: ({ children }) => (
              <div className="overflow-x-auto my-2 rounded-lg border border-slate-200">
                <table className="w-full border-collapse text-left text-[11px] font-sans">
                  {children}
                </table>
              </div>
            ),
            thead: ({ children }) => (
              <thead className="bg-slate-100/80 text-slate-900 font-semibold border-b border-slate-200">
                {children}
              </thead>
            ),
            tbody: ({ children }) => (
              <tbody className="divide-y divide-slate-200/80 bg-white">
                {children}
              </tbody>
            ),
            tr: ({ children }) => <tr className="hover:bg-slate-50/50">{children}</tr>,
            th: ({ children }) => <th className="p-2 font-semibold text-slate-800">{children}</th>,
            td: ({ children }) => <td className="p-2 text-slate-700">{children}</td>,
            hr: () => <hr className="my-2 border-slate-200" />,
            a: ({ href, children }) => (
              <a
                href={href}
                target="_blank"
                rel="noreferrer"
                className="text-emerald-600 hover:text-emerald-700 underline font-medium"
              >
                {children}
              </a>
            ),
          }}
        >
          {content}
        </ReactMarkdown>
      </div>
    )
  }

  return (
    <>
      {/* Floating Trigger Button */}
      {!isOpen && (
        <div className="fixed bottom-20 sm:bottom-6 right-4 sm:right-8 z-40">
          <button
            onClick={() => setIsOpen(true)}
            className="group flex items-center gap-2 bg-white hover:bg-emerald-50/50 text-slate-900 px-3.5 py-2 rounded-full shadow-lg hover:shadow-xl border border-slate-200/90 hover:border-emerald-300 transition-all hover:scale-105 active:scale-95"
            title="Ask CarbonKhata AI Adviser"
          >
            <div className="relative">
              <img
                src="/carbonkhata-logo.png"
                alt="CarbonKhata AI"
                className="w-6 h-6 object-contain rounded-md"
              />
              <span className="absolute -top-0.5 -right-0.5 w-2 h-2 bg-emerald-500 rounded-full ring-2 ring-white animate-pulse" />
            </div>
            <div className="flex items-center gap-1 text-xs font-semibold text-slate-800">
              <span>Adviser</span>
              <Sparkles className="w-3.5 h-3.5 text-emerald-600" />
            </div>
          </button>
        </div>
      )}

      {/* Floating Chat Window */}
      {isOpen && (
        <div className="fixed bottom-0 sm:bottom-6 right-0 sm:right-8 z-50 w-full sm:w-[460px] h-[85vh] sm:h-[640px] max-h-[92vh] bg-white border border-slate-200 sm:rounded-3xl shadow-2xl flex flex-col overflow-hidden animate-in fade-in slide-in-from-bottom-5">
          {/* Header */}
          <div className="p-4 bg-white text-slate-900 flex items-center justify-between border-b border-slate-200 shrink-0">
            <div className="flex items-center gap-2.5">
              <img
                src="/carbonkhata-logo.png"
                alt="CarbonKhata Logo"
                className="w-8 h-8 object-contain rounded-lg shrink-0"
              />
              <div>
                <div className="flex items-center gap-1.5">
                  <span className="font-bold text-sm tracking-tight text-slate-900">CarbonKhata AI Adviser</span>
                  {aiStatus?.live_ollama ? (
                    <Badge variant="outline" className="text-[9px] px-1.5 py-0 font-mono bg-emerald-50 text-emerald-800 border-emerald-300 flex items-center gap-1 font-semibold shadow-2xs">
                      <Sparkles className="w-2.5 h-2.5 text-emerald-600" />
                      {aiStatus.chat_model || 'Ollama qwen3:8b'}
                    </Badge>
                  ) : aiStatus?.live_gemini ? (
                    <Badge variant="outline" className="text-[9px] px-1.5 py-0 font-mono bg-purple-50 text-purple-700 border-purple-200 flex items-center gap-1 font-semibold shadow-2xs">
                      <Sparkles className="w-2.5 h-2.5 text-purple-600" />
                      Gemini 2.5 Live
                    </Badge>
                  ) : (
                    <Badge variant="outline" className="text-[9px] px-1.5 py-0 font-mono bg-slate-50 text-slate-700 border-slate-200 flex items-center gap-1 font-semibold">
                      <Cpu className="w-2.5 h-2.5 text-slate-500" />
                      Expert System Active
                    </Badge>
                  )}
                </div>
                <p className="text-[10px] text-slate-500 truncate max-w-[220px]">
                  {auditResult?.facility_name || 'Industrial Telemetry Active'}
                </p>
              </div>
            </div>

            <div className="flex items-center gap-1">
              <Button
                variant="ghost"
                size="icon"
                onClick={handleResetChat}
                className="h-8 w-8 text-slate-500 hover:text-slate-900 hover:bg-slate-100 rounded-xl"
                title="Reset Conversation"
              >
                <RotateCcw className="w-3.5 h-3.5" />
              </Button>
              <Button
                variant="ghost"
                size="icon"
                onClick={() => setIsOpen(false)}
                className="h-8 w-8 text-slate-500 hover:text-slate-900 hover:bg-slate-100 rounded-xl"
                title="Close Chat"
              >
                <X className="w-4 h-4" />
              </Button>
            </div>
          </div>

          {/* Quick Starter Suggestions Strip */}
          <div className="bg-slate-50/80 border-b border-slate-200/80 px-3 py-2 flex items-center gap-1.5 overflow-x-auto shrink-0 scrollbar-none">
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 flex items-center gap-1 shrink-0 pr-1">
              <Sparkles className="w-3 h-3 text-emerald-600" /> Prompts:
            </span>
            {PROMPT_CHIPS.map((chip, i) => (
              <button
                key={i}
                onClick={() => handleSendMessage(chip.query)}
                className="text-[11px] bg-white hover:bg-emerald-50 text-slate-700 hover:text-emerald-800 border border-slate-200/90 hover:border-emerald-300 px-2.5 py-1 rounded-full whitespace-nowrap transition-all shrink-0 shadow-2xs font-medium"
              >
                {chip.label}
              </button>
            ))}
          </div>

          {/* Message Thread */}
          <div className="flex-1 p-4 overflow-y-auto space-y-4 bg-slate-50/50">
            {messages.map((msg) => {
              const isUser = msg.role === 'user'

              return (
                <div
                  key={msg.id}
                  className={`flex flex-col ${isUser ? 'items-end' : 'items-start'} space-y-1.5`}
                >
                  <div className="flex items-center gap-1.5 text-[10px] text-slate-400 px-1">
                    {isUser ? (
                      <>
                        <span>You</span>
                        <User className="w-3 h-3" />
                      </>
                    ) : (
                      <>
                        <Bot className="w-3 h-3 text-emerald-600" />
                        <span className="font-semibold text-slate-700">CarbonKhata AI</span>
                        {msg.engine === 'ollama_qwen3' || msg.model_name?.toLowerCase().includes('qwen') ? (
                          <span className="text-[9px] font-mono px-1.5 py-0.2 rounded-md bg-emerald-50 text-emerald-800 border border-emerald-300 inline-flex items-center gap-1 font-semibold">
                            <Sparkles className="w-2.5 h-2.5 text-emerald-600" /> qwen3:8b
                          </span>
                        ) : msg.engine === 'gemini_2_5_flash' ? (
                          <span className="text-[9px] font-mono px-1.5 py-0.2 rounded-md bg-purple-50 text-purple-700 border border-purple-200 inline-flex items-center gap-1 font-semibold">
                            <Sparkles className="w-2.5 h-2.5 text-purple-600" /> Gemini 2.5
                          </span>
                        ) : (
                          <span className="text-[9px] font-mono px-1.5 py-0.2 rounded-md bg-slate-100 text-slate-600 border border-slate-200 inline-flex items-center gap-1 font-medium">
                            <Cpu className="w-2.5 h-2.5 text-slate-500" /> Policy Engine
                          </span>
                        )}
                      </>
                    )}
                    <span>•</span>
                    <span className="font-mono">{msg.timestamp}</span>
                  </div>

                  <div
                    className={`p-3.5 sm:p-4 rounded-2xl shadow-xs ${
                      isUser
                        ? 'bg-emerald-50 border border-emerald-200/80 text-emerald-950 rounded-tr-xs max-w-[85%]'
                        : 'bg-white border border-slate-200/90 text-slate-900 rounded-tl-xs max-w-[92%]'
                    }`}
                  >
                    {isUser ? (
                      <p className="text-xs font-medium leading-relaxed">{msg.content}</p>
                    ) : (
                      renderFormattedContent(msg.content)
                    )}
                  </div>

                  {/* Suggested Follow-Up Actions */}
                  {!isUser && msg.suggested_actions && msg.suggested_actions.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 pt-1 pl-1">
                      {msg.suggested_actions.map((act, idx) => (
                        <button
                          key={idx}
                          onClick={() => handleActionClick(act)}
                          className="inline-flex items-center gap-1 text-[10px] font-medium bg-emerald-50 hover:bg-emerald-100 text-emerald-800 border border-emerald-200/80 px-2.5 py-0.5 rounded-full transition-colors"
                        >
                          <span>{act}</span>
                          <ArrowRight className="w-2.5 h-2.5" />
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              )
            })}

            {/* Typing Indicator */}
            {isLoading && (
              <div className="flex items-center gap-2 p-3 bg-white border border-slate-200 rounded-2xl w-fit shadow-xs">
                <Bot className="w-3.5 h-3.5 text-emerald-600 animate-spin" />
                <span className="text-xs text-slate-500 font-medium">
                  CarbonKhata AI is reasoning over plant telemetry...
                </span>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          {/* Bottom Input Box */}
          <div className="p-3 bg-white border-t border-slate-200/90 shrink-0">
            <form
              onSubmit={(e) => {
                e.preventDefault()
                handleSendMessage()
              }}
              className="flex items-center gap-2"
            >
              <input
                ref={inputRef}
                type="text"
                value={inputMessage}
                onChange={(e) => setInputMessage(e.target.value)}
                placeholder="Ask about emissions, ROI, solar, or BRSR..."
                disabled={isLoading}
                className="flex-1 bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2 text-xs text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-emerald-500/20 focus:border-emerald-600 focus:bg-white transition-all disabled:opacity-50"
              />
              <Button
                type="submit"
                disabled={!inputMessage.trim() || isLoading}
                size="icon"
                className="h-9 w-9 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white shrink-0 disabled:opacity-40 shadow-xs"
              >
                <Send className="w-4 h-4" />
              </Button>
            </form>
            <div className="flex items-center justify-between text-[10px] text-slate-400 mt-1.5 px-1 font-mono">
              <span>Grounded in GHG Scope 1-3 math</span>
              <span>Central Electricity Authority (West)</span>
            </div>
          </div>
        </div>
      )}
    </>
  )
}
