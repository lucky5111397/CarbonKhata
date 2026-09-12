import type { AuditInput, AuditResult } from './audit'

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  timestamp: string
  suggested_actions?: string[]
}

export interface ChatRequest {
  messages: Array<{ role: string; content: string }>
  audit_input?: AuditInput | null
  audit_result?: AuditResult | null
  active_interventions?: string[]
}

export interface ChatResponse {
  reply: string
  suggested_actions?: string[]
}
