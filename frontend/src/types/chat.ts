import type { AuditInput, AuditResult } from './audit'

export type AIProviderName = 'amd_tokenlab' | 'gemini' | 'manual' | 'deterministic'

export type AIProviderHealthState =
  | 'configured'
  | 'connected_last_request'
  | 'temporarily_unavailable'
  | 'manual_mode'
  | 'not_configured'

export interface ChatCitation {
  source_type: string
  source_id?: string | null
  label: string
  excerpt?: string | null
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  timestamp: string
  suggested_actions?: string[]
  provider_used?: string | null
  fallback_used?: boolean
  mode?: string | null
  engine?: string
  model_name?: string
  citations?: ChatCitation[]
  language?: 'en' | 'hi'
}

export interface ChatRequest {
  messages: Array<{ role: 'user' | 'assistant'; content: string }>
  audit_input?: AuditInput | null
  audit_result?: AuditResult | null
  active_interventions?: string[]
  language?: 'en' | 'hi'
  allow_fallback?: boolean
  facility_id?: string | null
  period_id?: string | null
}

export interface ChatResponse {
  reply: string
  suggested_actions?: string[]
  provider_used?: string | null
  provider_status?: AIProviderHealthState | string
  fallback_used?: boolean
  mode?: string
  engine?: string
  model_name?: string
  citations?: ChatCitation[]
  language?: 'en' | 'hi'
}

export interface ProviderDetailStatus {
  name: string
  model: string | null
  base_url?: string | null
  configured: boolean
  state: AIProviderHealthState
  supports_vision?: boolean
  last_success_at?: string | null
  last_error_code?: string | null
  cooldown_until?: string | null
}

export interface AIStatusResponse {
  status: AIProviderHealthState | string
  mode?: 'live' | 'manual_mode' | 'configured' | string
  last_provider_used?: string | null
  last_success_at?: string | null
  last_error_code?: string | null
  amd_tokenlab?: ProviderDetailStatus
  gemini?: ProviderDetailStatus
  providers?: {
    amd_tokenlab?: ProviderDetailStatus
    gemini?: ProviderDetailStatus
  }
  chat_model?: string | null
  pareto_ai?: string | null
  circular_ai?: string | null
  supports_vision?: boolean
  zero_model_calls?: boolean
}

export interface AIDiagnosticResult {
  checked_at: string
  amd_tokenlab?: {
    configured: boolean
    reachable: boolean
    state: AIProviderHealthState | string
    model?: string | null
    error_code?: string | null
    latency_ms?: number | null
  }
  gemini?: {
    configured: boolean
    reachable: boolean
    state: AIProviderHealthState | string
    model?: string | null
    error_code?: string | null
    latency_ms?: number | null
  }
  notes?: string[]
}
