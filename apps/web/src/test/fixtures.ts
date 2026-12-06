import { labelForScore } from '@ft/constants'
import type { Analysis, MarketOverviewItem, Quote, SearchResult, WatchlistRow } from '@ft/types'

export const quote = (over: Partial<Quote> = {}): Quote => ({
  symbol: 'RELIANCE.NS',
  name: 'Reliance Industries Limited',
  currency: 'INR',
  exchange: 'NSE',
  kind: 'EQUITY',
  region: 'IN',
  price: 2900.5,
  previousClose: 2880,
  change: 20.5,
  changePercent: 0.71,
  dayHigh: 2910,
  dayLow: 2870,
  fiftyTwoWeekHigh: 3200,
  fiftyTwoWeekLow: 2200,
  marketCap: 19_600_000_000_000,
  trailingPE: 24.6,
  volume: 1_000_000,
  marketState: 'CLOSED',
  asOf: '2026-12-04T10:00:00.000Z',
  ...over,
})

export const row = (symbol: string, score: number, over: Partial<WatchlistRow> = {}): WatchlistRow => ({
  symbol,
  name: `${symbol} name`,
  addedAt: '2026-01-01T00:00:00.000Z',
  quote: quote({ symbol, name: `${symbol} name`, region: symbol.endsWith('.NS') ? 'IN' : 'US' }),
  signal: { score, label: labelForScore(score), headline: 'x' },
  sparkline: [1, 2, 3, 2, 4],
  ...over,
})

export const analysis = (over: Partial<Analysis> = {}): Analysis => ({
  symbol: 'RELIANCE.NS',
  benchmark: '^NSEI',
  asOf: '2026-12-04',
  indicators: {
    close: 2900,
    sma20: 2850,
    sma50: 2800,
    sma200: 2600,
    ema12: 2870,
    ema26: 2840,
    rsi14: 58,
    macd: 12,
    macdSignal: 8,
    macdHistogram: 4,
    bollingerUpper: 3000,
    bollingerLower: 2700,
    percentB: 0.67,
    volatility3m: 0.22,
    volatilityBaseline: 0.25,
    drawdownFrom52wHigh: -0.09,
    return1m: 0.03,
    return3m: 0.08,
    return6m: 0.12,
    return1y: 0.2,
  },
  signal: {
    score: 34,
    label: 'ACCUMULATE',
    headline: 'Accumulate: trend supportive',
    approach: 'Reasonable entry.',
    components: [
      { key: 'trend', name: 'Trend', score: 0.7, weight: 0.3, reasons: ['Price is 11.5% above its 200-day average'] },
      { key: 'risk', name: 'Risk regime', score: -0.3, weight: 0.15, reasons: ['Volatility higher than usual'] },
    ],
  },
  trackRecord: {
    horizonDays: 63,
    baselineAvgReturn: 0.03,
    baselineHitRate: 0.6,
    from: '2022-01-03',
    to: '2026-09-01',
    buckets: [
      { label: 'STRONG_ACCUMULATE', samples: 12, avgForwardReturn: 0.05, hitRate: 0.7 },
      { label: 'ACCUMULATE', samples: 300, avgForwardReturn: 0.04, hitRate: 0.65 },
      { label: 'HOLD', samples: 400, avgForwardReturn: 0.02, hitRate: 0.58 },
      { label: 'CAUTION', samples: 150, avgForwardReturn: 0.01, hitRate: 0.5 },
      { label: 'AVOID', samples: 0, avgForwardReturn: null, hitRate: null },
    ],
  },
  ...over,
})

export const searchResults: SearchResult[] = [
  { symbol: 'RELIANCE.NS', name: 'Reliance Industries', exchange: 'NSE', kind: 'EQUITY', region: 'IN' },
  { symbol: 'MF:122639', name: 'Parag Parikh Flexi Cap', exchange: 'AMFI', kind: 'MUTUALFUND', region: 'IN' },
]

export const overview: MarketOverviewItem[] = [
  { symbol: '^NSEI', name: 'Nifty 50', region: 'IN', price: 24500, changePercent: 0.4, currency: 'INR' },
]
