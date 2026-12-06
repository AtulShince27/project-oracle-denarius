import type { AssetKind, MarketRegion } from '@ft/types'
import { BENCHMARK_SYMBOL, INDIAN_INDEX_SYMBOLS, MF_PREFIX } from '@ft/constants'

const INDIAN_SUFFIX = /\.(NS|BO)$/i
const INDIAN_EXCHANGE = /^(NSI|BSE|NSE|BOM)$/i
const US_EXCHANGE = /^(NMS|NYQ|NGM|NCM|ASE|PCX|BTS|NAS|NYSE|NASDAQ)$/i
const INDEX_PREFIX = '^'
const CURRENCY_SUFFIX = '=X'
const MF_PREFIX_PATTERN = /^mf:/i
const ISO_DATE_LENGTH = 10

const KNOWN_KINDS: readonly AssetKind[] = ['EQUITY', 'ETF', 'INDEX', 'MUTUALFUND', 'CURRENCY']

export const isMutualFund = (symbol: string) => symbol.startsWith(MF_PREFIX)
export const mfCode = (symbol: string) => symbol.slice(MF_PREFIX.length)

export function regionOf(symbol: string, exchange?: string): MarketRegion {
  if (isMutualFund(symbol)) return 'IN'
  if (INDIAN_SUFFIX.test(symbol) || INDIAN_INDEX_SYMBOLS.includes(symbol.toUpperCase())) return 'IN'
  if (exchange && INDIAN_EXCHANGE.test(exchange)) return 'IN'
  if (!symbol.includes('.') || US_EXCHANGE.test(exchange ?? '')) return 'US'
  return 'OTHER'
}

/** Benchmark index used for relative strength; none for indices and currencies. */
export function benchmarkFor(symbol: string, region: MarketRegion): string | null {
  if (symbol.startsWith(INDEX_PREFIX) || symbol.endsWith(CURRENCY_SUFFIX)) return null
  if (region === 'IN') return BENCHMARK_SYMBOL.IN
  if (region === 'US') return BENCHMARK_SYMBOL.US
  return null
}

export function kindFromYahoo(quoteType?: string): AssetKind {
  const kind = (quoteType ?? '').toUpperCase() as AssetKind
  return KNOWN_KINDS.includes(kind) ? kind : 'OTHER'
}

/** Normalise user input: upper-case tickers; keep the MF: prefix case-insensitive. */
export function normaliseSymbol(raw: string | string[]): string {
  const s = decodeURIComponent(Array.isArray(raw) ? (raw[0] ?? '') : raw).trim()
  if (MF_PREFIX_PATTERN.test(s)) return MF_PREFIX + s.slice(MF_PREFIX.length).trim()
  return s.toUpperCase()
}

export const toIsoDate = (d: Date) => d.toISOString().slice(0, ISO_DATE_LENGTH)
