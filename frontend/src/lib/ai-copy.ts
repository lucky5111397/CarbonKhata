const providerErrors: Record<string, string> = {
  auth_error: 'invalidKey',
  invalid_key_format: 'invalidKey',
  forbidden: 'accessDenied',
  invalid_model: 'modelUnavailable',
  model_not_found: 'modelUnavailable',
  invalid_config: 'setupIncomplete',
  timeout: 'providerTimeout',
  network_error: 'providerNetwork',
  rate_limited: 'providerBusy',
  not_configured: 'manualHelp',
  policy_refusal: 'requestDeclined',
}

export function aiProviderErrorKey(code: string): string {
  return `assistant.errors.${providerErrors[code] ?? 'providerUnavailable'}`
}

export function aiProviderNameKey(provider: string): string {
  if (provider === 'amd_tokenlab') return 'assistant.amdName'
  if (provider === 'gemini') return 'assistant.geminiName'
  return 'assistant.workspaceAnswer'
}
