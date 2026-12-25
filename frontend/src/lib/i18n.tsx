import * as React from 'react'
import en from '@/locales/en.json'
import hi from '@/locales/hi.json'

export type Language = 'en' | 'hi'

const LANG_STORAGE_KEY = 'ck_lang'

type Dictionary = typeof en

const DICTIONARIES: Record<Language, Dictionary> = {
  en,
  hi: hi as Dictionary,
}

export type TranslationVars = Record<string, string | number | boolean | null | undefined>

interface I18nContextValue {
  lang: Language
  setLang: (next: Language) => void
  t: (key: string, vars?: TranslationVars, fallback?: string) => string
}

const I18nContext = React.createContext<I18nContextValue | null>(null)

function readStoredLang(): Language {
  try {
    const raw = window.localStorage.getItem(LANG_STORAGE_KEY)
    if (raw === 'hi' || raw === 'en') return raw
  } catch {
    // Ignore storage access errors in restricted browsers.
  }
  return 'en'
}

function getNestedValue(obj: unknown, path: string): string | undefined {
  if (!obj || typeof obj !== 'object') return undefined
  const parts = path.split('.')
  let current: unknown = obj
  for (const part of parts) {
    if (current && typeof current === 'object' && part in (current as Record<string, unknown>)) {
      current = (current as Record<string, unknown>)[part]
    } else {
      return undefined
    }
  }
  return typeof current === 'string' ? current : undefined
}

function interpolate(template: string, vars?: TranslationVars): string {
  if (!vars) return template
  return template.replace(/\{\{(\w+)\}\}/g, (match, key: string) => {
    const val = vars[key]
    if (val === null || val === undefined) return match
    return String(val)
  })
}

export function translate(
  lang: Language,
  key: string,
  vars?: TranslationVars,
  fallback?: string
): string {
  const localized = getNestedValue(DICTIONARIES[lang], key)
  const defaultEn = lang !== 'en' ? getNestedValue(DICTIONARIES.en, key) : undefined
  const raw = localized ?? defaultEn ?? fallback ?? key
  return interpolate(raw, vars)
}

export function I18nProvider({ children }: { children: React.ReactNode }) {
  const [lang, setLangState] = React.useState<Language>(() =>
    typeof window === 'undefined' ? 'en' : readStoredLang()
  )

  React.useEffect(() => {
    document.documentElement.lang = lang
  }, [lang])

  const setLang = React.useCallback((next: Language) => {
    setLangState(next)
    try {
      window.localStorage.setItem(LANG_STORAGE_KEY, next)
    } catch {
      // Only language preference is persisted locally.
    }
  }, [])

  const t = React.useCallback(
    (key: string, vars?: TranslationVars, fallback?: string) =>
      translate(lang, key, vars, fallback),
    [lang]
  )

  const value = React.useMemo<I18nContextValue>(
    () => ({ lang, setLang, t }),
    [lang, setLang, t]
  )

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>
}

export function useI18n(): I18nContextValue {
  const ctx = React.useContext(I18nContext)
  if (!ctx) {
    throw new Error('useI18n must be used within I18nProvider')
  }
  return ctx
}
