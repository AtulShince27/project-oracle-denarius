import { CURRENCY, MS_PER_SECOND, PERCENT } from '@ft/constants'
import { LOCALE } from '../constants/app'
import { CRORE, DASH, DATE_FORMAT, FLAT_EPSILON, LAKH_CRORE, LARGE_AMOUNT, TIME_AGO } from '../constants/format'

const formatters = new Map<string, Intl.NumberFormat>()
const nf = (key: string, make: () => Intl.NumberFormat) => {
  const cached = formatters.get(key)
  if (cached) return cached
  const made = make()
  formatters.set(key, made)
  return made
}

const localeFor = (currency?: string) => (currency === CURRENCY.INR ? LOCALE.IN : LOCALE.US)
const missing = (v: number | null | undefined): v is null | undefined => v == null || !Number.isFinite(v)

/** Indian grouping for INR (₹1,23,457), Western for everything else. */
export function money(v: number | null | undefined, currency: string = CURRENCY.USD): string {
  if (missing(v)) return DASH
  const locale = localeFor(currency)
  const digits = Math.abs(v) >= LARGE_AMOUNT ? 0 : 2
  return nf(
    `m:${locale}:${currency}:${digits}`,
    () =>
      new Intl.NumberFormat(locale, {
        style: 'currency',
        currency,
        minimumFractionDigits: digits,
        maximumFractionDigits: digits,
      }),
  ).format(v)
}

export function plain(v: number | null | undefined, digits = 2, currency?: string): string {
  if (missing(v)) return DASH
  const locale = localeFor(currency)
  return nf(
    `p:${locale}:${digits}`,
    () => new Intl.NumberFormat(locale, { minimumFractionDigits: digits, maximumFractionDigits: digits }),
  ).format(v)
}

/** `fraction: true` means 0.12 → 12%; otherwise the value is already a percent. */
export function percent(v: number | null | undefined, { fraction = true, signed = true, digits = 1 } = {}): string {
  if (missing(v)) return DASH
  const p = fraction ? v * PERCENT : v
  const text = p.toFixed(digits)
  if (Number(text) === 0) return `${(0).toFixed(digits)}%`
  return `${signed && p > 0 ? '+' : ''}${text}%`
}

/** Market caps: lakh crore / crore for rupees, compact notation otherwise. */
export function compact(v: number | null | undefined, currency: string = CURRENCY.USD): string {
  if (missing(v)) return DASH
  if (currency === CURRENCY.INR && v >= LAKH_CRORE) return `₹${(v / LAKH_CRORE).toFixed(2)} L Cr`
  if (currency === CURRENCY.INR && v >= CRORE) return `₹${(v / CRORE).toFixed(0)} Cr`
  return nf(
    `c:${currency}`,
    () =>
      new Intl.NumberFormat(LOCALE.US, { notation: 'compact', maximumFractionDigits: 2, style: 'currency', currency }),
  ).format(v)
}

export type Direction = 'up' | 'down' | 'flat'

/** Tone of a change in percent; anything that rounds to 0.0% reads as flat. */
export function direction(v: number | null | undefined): Direction {
  if (v == null || Math.abs(v) < FLAT_EPSILON) return 'flat'
  return v > 0 ? 'up' : 'down'
}

export const shortDate = (iso: string) => new Date(iso).toLocaleDateString(LOCALE.IN)

export function timeAgo(iso: string | null): string {
  if (!iso) return ''
  const s = (Date.now() - new Date(iso).getTime()) / MS_PER_SECOND
  if (s < TIME_AGO.hour) return `${Math.max(1, Math.round(s / TIME_AGO.minute))} min ago`
  if (s < TIME_AGO.day) return `${Math.round(s / TIME_AGO.hour)} h ago`
  if (s < TIME_AGO.week) return `${Math.round(s / TIME_AGO.day)} d ago`
  return new Date(iso).toLocaleDateString(LOCALE.IN, DATE_FORMAT)
}
