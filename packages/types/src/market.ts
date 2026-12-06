// Shared market / analysis contracts between apps/api and apps/web.

export type AssetKind = 'EQUITY' | 'ETF' | 'INDEX' | 'MUTUALFUND' | 'CURRENCY' | 'OTHER'
export type MarketRegion = 'IN' | 'US' | 'OTHER'

export interface SearchResult {
  symbol: string
  name: string
  exchange: string
  kind: AssetKind
  region: MarketRegion
}

export interface Quote {
  symbol: string
  name: string
  currency: string
  exchange: string
  kind: AssetKind
  region: MarketRegion
  price: number
  previousClose: number | null
  change: number | null
  changePercent: number | null
  dayHigh: number | null
  dayLow: number | null
  fiftyTwoWeekHigh: number | null
  fiftyTwoWeekLow: number | null
  marketCap: number | null
  trailingPE: number | null
  volume: number | null
  marketState: string | null
  /** ISO timestamp of the price. */
  asOf: string
}

export interface PricePoint {
  /** ISO date (YYYY-MM-DD). */
  date: string
  open: number | null
  high: number | null
  low: number | null
  close: number
  volume: number | null
}

export type HistoryRange = '1mo' | '3mo' | '6mo' | '1y' | '2y' | '5y' | '10y' | 'max'

export interface IndicatorSnapshot {
  close: number
  sma20: number | null
  sma50: number | null
  sma200: number | null
  ema12: number | null
  ema26: number | null
  rsi14: number | null
  macd: number | null
  macdSignal: number | null
  macdHistogram: number | null
  bollingerUpper: number | null
  bollingerLower: number | null
  /** Position inside Bollinger band: 0 = lower, 1 = upper. */
  percentB: number | null
  /** Annualised volatility of daily returns over the last 63 sessions (0.25 = 25%). */
  volatility3m: number | null
  /** Median of the rolling 63-day volatility over the last year. */
  volatilityBaseline: number | null
  /** Fractional drawdown from the 252-session high (−0.12 = 12% below). */
  drawdownFrom52wHigh: number | null
  return1m: number | null
  return3m: number | null
  return6m: number | null
  return1y: number | null
}

export type SignalLabel = 'STRONG_ACCUMULATE' | 'ACCUMULATE' | 'HOLD' | 'CAUTION' | 'AVOID'

export interface SignalComponent {
  key: 'trend' | 'momentum' | 'entry' | 'risk' | 'relative'
  name: string
  /** Component score in [-1, 1]. */
  score: number
  /** Weight in the composite (weights sum to 1). */
  weight: number
  reasons: string[]
}

export interface TimingSignal {
  /** Composite score in [-100, 100]. */
  score: number
  label: SignalLabel
  headline: string
  components: SignalComponent[]
  /** Suggested way to act on the signal (e.g. staggered entry). */
  approach: string
}

export interface TrackRecordBucket {
  label: SignalLabel
  /** Number of historical sessions that fell in this bucket. */
  samples: number
  /** Mean forward return over `horizonDays` sessions. */
  avgForwardReturn: number | null
  /** Share of samples with a positive forward return. */
  hitRate: number | null
}

export interface TrackRecord {
  horizonDays: number
  /** Unconditional mean forward return over the same period, for comparison. */
  baselineAvgReturn: number | null
  baselineHitRate: number | null
  buckets: TrackRecordBucket[]
  from: string | null
  to: string | null
}

export interface Analysis {
  symbol: string
  benchmark: string | null
  asOf: string
  indicators: IndicatorSnapshot
  signal: TimingSignal
  trackRecord: TrackRecord
}

export interface NewsItem {
  title: string
  publisher: string
  url: string
  publishedAt: string | null
}

export interface MarketOverviewItem {
  symbol: string
  name: string
  region: MarketRegion
  price: number | null
  changePercent: number | null
  currency: string
}

export interface WatchlistItem {
  symbol: string
  name: string
  addedAt: string
  note?: string
}

export interface WatchlistRow extends WatchlistItem {
  quote: Quote | null
  signal: Pick<TimingSignal, 'score' | 'label' | 'headline'> | null
  sparkline: number[]
  error?: string
}

export interface InsightResponse {
  symbol: string
  model: string
  generatedAt: string
  /** Markdown body. */
  text: string
}

/** RFC 9457 Problem Details, returned with `Content-Type: application/problem+json`. */
export interface ProblemDetails {
  type: string
  title: string
  status: number
  detail?: string
  instance?: string
  /** Stable machine-readable code from the API's error catalogue. */
  code: string
  requestId?: string
  /** Field-level validation issues, when `code` is VALIDATION_FAILED. */
  errors?: unknown
}
