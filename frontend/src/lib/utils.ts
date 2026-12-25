import { type ClassValue, clsx } from 'clsx'
import { twMerge } from 'tailwind-merge'

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

function toFiniteNumber(val: number | string | null | undefined): number | null {
  if (val === null || val === undefined || val === '') return null
  const num = typeof val === 'number' ? val : Number(String(val).replace(/,/g, '').trim())
  return Number.isFinite(num) ? num : null
}

/**
 * Format numeric values using Indian numbering grouping (e.g., 1,23,456.78).
 * Returns "—" for null/undefined/NaN so missing values are never mistaken for 0.
 */
export function formatNumberIN(
  val: number | string | null | undefined,
  decimals = 0
): string {
  const num = toFiniteNumber(val)
  if (num === null) return '—'
  return new Intl.NumberFormat('en-IN', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(num)
}

/**
 * Format currency in Indian Rupees using en-IN grouping (e.g., ₹1,00,000).
 * Returns "—" for missing values rather than silently rendering ₹0.
 */
export function formatINR(
  val: number | string | null | undefined,
  decimals = 0
): string {
  const num = toFiniteNumber(val)
  if (num === null) return '—'
  const sign = num < 0 ? '-' : ''
  const formatted = formatNumberIN(Math.abs(num), decimals)
  return `${sign}₹${formatted}`
}

/**
 * Format emissions in tonnes of CO₂e (e.g., 10.10 tCO₂e).
 */
export function formatTCO2e(
  val: number | string | null | undefined,
  decimals = 2,
  withUnit = true
): string {
  const num = toFiniteNumber(val)
  if (num === null) return '—'
  const formatted = formatNumberIN(num, decimals)
  return withUnit ? `${formatted} tCO₂e` : formatted
}

/**
 * Format percentage values (e.g., 42.5%).
 */
export function formatPercent(
  val: number | string | null | undefined,
  decimals = 1
): string {
  const num = toFiniteNumber(val)
  if (num === null) return '—'
  return `${formatNumberIN(num, decimals)}%`
}

/**
 * Format ISO date strings in readable Indian English or Hindi locale.
 */
export function formatDateIN(
  iso: string | Date | null | undefined,
  lang: 'en' | 'hi' = 'en',
  includeTime = false
): string {
  if (!iso) return '—'
  const date = iso instanceof Date ? iso : new Date(iso)
  if (Number.isNaN(date.getTime())) return String(iso)
  const locale = lang === 'hi' ? 'hi-IN' : 'en-IN'
  return new Intl.DateTimeFormat(locale, {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    ...(includeTime ? { hour: '2-digit', minute: '2-digit' } : {}),
  }).format(date)
}

/**
 * Neutralize CSV cells against spreadsheet formula injection (CWE-1236)
 * and escape RFC-4180 quotes/commas/newlines.
 */
export function sanitizeCsvCell(val: unknown): string {
  if (val === null || val === undefined) return ''
  let str = String(val)
  // Block formula evaluation when opened in Excel, Sheets, or LibreOffice Calc.
  if (/^[=+\-@\t\r]/.test(str) || /^\s+[=+\-@]/.test(str)) {
    str = `'${str}`
  }
  if (/[",\r\n]/.test(str)) {
    return `"${str.replace(/"/g, '""')}"`
  }
  return str
}

/**
 * Parse numeric inputs allowing Indian comma grouping (e.g., "1,00,000.50")
 * while keeping blank values distinct from explicit zero.
 */
export function parseNumberIN(raw: string | number | null | undefined): number | null {
  if (raw === null || raw === undefined) return null
  if (typeof raw === 'number') return Number.isFinite(raw) ? raw : null
  const cleaned = raw.trim().replace(/[₹\s]/g, '').replace(/,/g, '')
  if (cleaned === '') return null
  if (!/^-?\d+(\.\d+)?$/.test(cleaned)) return null
  const parsed = Number(cleaned)
  return Number.isFinite(parsed) ? parsed : null
}
