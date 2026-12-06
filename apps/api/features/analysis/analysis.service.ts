import type { Analysis, PricePoint } from '@ft/types'
import { ANALYSIS_RANGE, INDICATOR_PERIODS, MIN_SESSIONS_FOR_SIGNAL } from '@ft/constants'
import { CACHE_TTL_MS, cacheKey } from '../../constants/cache'
import { LOG_EVENTS } from '../../constants/logEvents'
import { cache } from '../../infrastructure/cache/memoryCache'
import { AppError } from '../../shared/errors'
import { timed } from '../../shared/logging/timed'
import { benchmarkFor, regionOf } from '../../shared/utils/symbols'
import { getHistory } from '../market/market.service'
import { prepare, scoreAt, snapshotAt, trackRecord } from './signal'

/** Pure analysis of a price history; throws INSUFFICIENT_HISTORY below the minimum. */
export function analyse(
  symbol: string,
  history: PricePoint[],
  benchmark: PricePoint[] | null,
  benchmarkSymbol: string | null,
): Analysis {
  if (history.length < MIN_SESSIONS_FOR_SIGNAL) {
    throw new AppError(
      'INSUFFICIENT_HISTORY',
      `${symbol} has ${history.length} sessions of history; at least ${MIN_SESSIONS_FOR_SIGNAL} are needed`,
    )
  }
  const p = prepare(history, benchmark)
  const i = p.closes.length - 1
  return {
    symbol,
    benchmark: benchmark ? benchmarkSymbol : null,
    asOf: p.dates[i],
    indicators: snapshotAt(p, i),
    signal: scoreAt(p, i),
    trackRecord: trackRecord(p),
  }
}

export function getAnalysis(symbol: string): Promise<Analysis> {
  return cache.wrap(cacheKey('analysis', symbol), CACHE_TTL_MS.analysis, async () => {
    const benchmarkSymbol = benchmarkFor(symbol, regionOf(symbol))
    const [history, benchmark] = await Promise.all([
      getHistory(symbol, ANALYSIS_RANGE),
      // A missing benchmark only removes the relative-strength component.
      benchmarkSymbol ? getHistory(benchmarkSymbol, ANALYSIS_RANGE).catch(() => null) : Promise.resolve(null),
    ])
    return timed(LOG_EVENTS.analysis, { symbol, sessions: history.length }, async () =>
      analyse(symbol, history, benchmark, benchmarkSymbol),
    )
  })
}

/** Signal and 3-month sparkline for a watchlist row (reuses the cached history). */
export async function getSignalSummary(symbol: string) {
  const a = await getAnalysis(symbol)
  const history = await getHistory(symbol, ANALYSIS_RANGE)
  return {
    signal: { score: a.signal.score, label: a.signal.label, headline: a.signal.headline },
    sparkline: history.slice(-INDICATOR_PERIODS.sparkline).map((p) => p.close),
  }
}
