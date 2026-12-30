import type { AuditInput, AuditResult } from './audit'

export type AIProviderName = 'amd_tokenlab' | 'gemini' | 'manual' | 'deterministic' | 'local_carbon_cfo'

export type AIProviderHealthState =
  | 'configured'
  | 'connected_last_request'
  | 'temporarily_unavailable'
  | 'manual_mode'
  | 'not_configured'

export interface ChatCitation {
  source_type?: string
  source_id?: string | null
  label?: string
  title?: string
  excerpt?: string | null
  reference?: string | null
  [key: string]: unknown
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  timestamp: string
  suggested_actions?: string[]
  next_actions?: string[]
  provider_used?: string | null
  provider_status?: AIProviderHealthState | string
  fallback_used?: boolean
  mode?: 'local_deterministic' | 'ai' | 'manual' | string | null
  intent?: string | null
  external_api_called?: boolean
  provider_error_code?: string | null
  engine?: string
  model_name?: string
  citations?: ChatCitation[]
  source_references?: ChatCitation[]
  assumptions?: string[]
  reporting_period?: string | null
  missing_inputs?: string[]
  detected_language?: 'en' | 'hi' | 'hinglish' | string
  data?: Record<string, unknown> | null
  untrusted_data_notice?: string | null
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
  // Phase 2 optional Carbon CFO selectors (ignored/stripped server-side for buyer_reviewer)
  baseline_period_id?: string | null
  current_period_id?: string | null
  target_id?: string | null
  implementation_id?: string | null
  report_id?: string | null
  budget_inr?: number | null
  electricity_tariff_inr_per_kwh?: number | null
  electricity_factor_kg_per_kwh?: number | null
  scheme_inputs?: Record<string, unknown> | null
  financing_inputs?: Record<string, unknown> | null
  prefer_local?: boolean
}

export interface ChatResponse {
  reply: string
  answer?: string
  intent?: string
  suggested_actions?: string[]
  next_actions?: string[]
  provider_used?: string | null
  provider_status?: AIProviderHealthState | string
  provider_error_code?: string | null
  fallback_used?: boolean
  external_api_called?: boolean
  mode?: 'local_deterministic' | 'ai' | 'manual' | string
  engine?: string
  model_name?: string
  citations?: ChatCitation[]
  source_references?: ChatCitation[]
  assumptions?: string[]
  reporting_period?: string | null
  missing_inputs?: string[]
  detected_language?: 'en' | 'hi' | 'hinglish' | string
  data?: Record<string, unknown> | null
  untrusted_data_notice?: string | null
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
  status: AIStatusResponse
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
