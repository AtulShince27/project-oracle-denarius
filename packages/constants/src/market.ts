import type { AssetKind, HistoryRange, MarketRegion } from '@ft/types'

/** Mutual funds use the synthetic symbol `MF:<AMFI scheme code>`. */
export const MF_PREFIX = 'MF:'

/** Calendar days each history range covers. Ordered shortest to longest. */
export const HISTORY_RANGE_DAYS: Record<HistoryRange, number> = {
  '1mo': 31,
  '3mo': 92,
  '6mo': 183,
  '1y': 366,
  '2y': 731,
  '5y': 1827,
  '10y': 3653,
  max: 14_610,
}

export const HISTORY_RANGES = Object.keys(HISTORY_RANGE_DAYS) as HistoryRange[]

/** Ranges at or above this length are fetched as weekly bars. */
export const WEEKLY_BAR_RANGES: readonly HistoryRange[] = ['10y', 'max']

/** History used for analysis: enough for a 200-day average plus a track record. */
export const ANALYSIS_RANGE: HistoryRange = '5y'

export const DEFAULT_CHART_RANGE: HistoryRange = '1y'

export const CHART_RANGES: readonly { key: HistoryRange; label: string }[] = [
  { key: '1mo', label: '1M' },
  { key: '3mo', label: '3M' },
  { key: '6mo', label: '6M' },
  { key: '1y', label: '1Y' },
  { key: '2y', label: '2Y' },
  { key: '5y', label: '5Y' },
]

export const ASSET_KIND_LABEL: Record<AssetKind, string> = {
  EQUITY: 'Stock',
  ETF: 'ETF',
  INDEX: 'Index',
  MUTUALFUND: 'Mutual fund',
  CURRENCY: 'Currency',
  OTHER: 'Asset',
}

export const REGION_LABEL: Record<MarketRegion, string> = { IN: 'India', US: 'US', OTHER: 'Other' }

export const CURRENCY = { INR: 'INR', USD: 'USD' } as const

/** Benchmarks used for relative strength. */
export const BENCHMARK_SYMBOL = { IN: '^NSEI', US: '^GSPC' } as const

export const BENCHMARK_NAME: Record<string, string> = {
  '^NSEI': 'the Nifty 50',
  '^GSPC': 'the S&P 500',
}

/** The market overview strip, in display order. */
export const MARKET_OVERVIEW: readonly { symbol: string; name: string; region: MarketRegion }[] = [
  { symbol: '^NSEI', name: 'Nifty 50', region: 'IN' },
  { symbol: '^BSESN', name: 'Sensex', region: 'IN' },
  { symbol: '^NSEBANK', name: 'Nifty Bank', region: 'IN' },
  { symbol: '^INDIAVIX', name: 'India VIX', region: 'IN' },
  { symbol: '^GSPC', name: 'S&P 500', region: 'US' },
  { symbol: '^IXIC', name: 'Nasdaq', region: 'US' },
  { symbol: '^VIX', name: 'CBOE VIX', region: 'US' },
  { symbol: 'INR=X', name: 'USD / INR', region: 'IN' },
]

/** Indian index symbols that carry no exchange suffix. */
export const INDIAN_INDEX_SYMBOLS: readonly string[] = [
  '^NSEI',
  '^BSESN',
  '^NSEBANK',
  '^INDIAVIX',
  '^CNXIT',
  '^NSMIDCP',
]
