import type { PricePoint } from '@ft/types'
import { INDICATOR_PERIODS as P } from '@ft/constants'
import { annualisedVol, bollinger, ema, macd, rsi, sma, type Series } from '../indicators'

/** Every series the signal needs, computed once so any index can be scored cheaply. */
export interface Prepared {
  dates: string[]
  closes: number[]
  sma20: Series
  sma50: Series
  sma200: Series
  ema12: Series
  ema26: Series
  rsi14: Series
  macd: Series
  macdSignal: Series
  macdHist: Series
  bbUpper: Series
  bbLower: Series
  vol63: Series
  /** Benchmark close aligned to `dates` (carried forward over holidays), if any. */
  bench: Series | null
}

/** Aligns benchmark closes to the asset's dates, carrying the last close forward. */
export function alignBenchmark(dates: string[], benchmark: PricePoint[]): Series {
  const sorted = [...benchmark].sort((a, b) => a.date.localeCompare(b.date))
  let lastSeen: number | null = null
  let j = 0
  return dates.map((d) => {
    while (j < sorted.length && sorted[j].date <= d) lastSeen = sorted[j++].close
    return lastSeen
  })
}

export function prepare(history: PricePoint[], benchmark?: PricePoint[] | null): Prepared {
  const closes = history.map((p) => p.close)
  const dates = history.map((p) => p.date)
  const m = macd(closes)
  const bb = bollinger(closes)
  return {
    dates,
    closes,
    sma20: sma(closes, P.smaShort),
    sma50: sma(closes, P.smaMedium),
    sma200: sma(closes, P.smaLong),
    ema12: ema(closes, P.emaFast),
    ema26: ema(closes, P.emaSlow),
    rsi14: rsi(closes, P.rsi),
    macd: m.macd,
    macdSignal: m.signal,
    macdHist: m.histogram,
    bbUpper: bb.upper,
    bbLower: bb.lower,
    vol63: closes.map((_, i) => annualisedVol(closes, P.volatilityWindow, i)),
    bench: benchmark?.length ? alignBenchmark(dates, benchmark) : null,
  }
}
