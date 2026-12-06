import type { IndicatorSnapshot } from '@ft/types'
import {
  INDICATOR_PERIODS,
  SESSIONS_PER_HALF_YEAR,
  SESSIONS_PER_MONTH,
  SESSIONS_PER_QUARTER,
  SESSIONS_PER_YEAR,
} from '@ft/constants'
import { drawdownFromHigh, median, trailingReturn } from '../indicators'
import { RISK } from './constants'
import type { Prepared } from './prepare'

function percentB(close: number, up: number | null, lo: number | null): number | null {
  return up != null && lo != null && up !== lo ? (close - lo) / (up - lo) : null
}

/** Typical volatility: the median rolling volatility over the past year. */
function volatilityBaseline(p: Prepared, i: number): number | null {
  const window = p.vol63.slice(Math.max(0, i - SESSIONS_PER_YEAR + 1), i + 1).filter((v): v is number => v != null)
  return window.length >= RISK.minBaselineSamples ? median(window) : null
}

/** All indicator values at session `i`. */
export function snapshotAt(p: Prepared, i: number): IndicatorSnapshot {
  const c = p.closes
  return {
    close: c[i],
    sma20: p.sma20[i],
    sma50: p.sma50[i],
    sma200: p.sma200[i],
    ema12: p.ema12[i],
    ema26: p.ema26[i],
    rsi14: p.rsi14[i],
    macd: p.macd[i],
    macdSignal: p.macdSignal[i],
    macdHistogram: p.macdHist[i],
    bollingerUpper: p.bbUpper[i],
    bollingerLower: p.bbLower[i],
    percentB: percentB(c[i], p.bbUpper[i], p.bbLower[i]),
    volatility3m: p.vol63[i],
    volatilityBaseline: volatilityBaseline(p, i),
    drawdownFrom52wHigh: drawdownFromHigh(c, INDICATOR_PERIODS.highLowWindow, i),
    return1m: trailingReturn(c, SESSIONS_PER_MONTH, i),
    return3m: trailingReturn(c, SESSIONS_PER_QUARTER, i),
    return6m: trailingReturn(c, SESSIONS_PER_HALF_YEAR, i),
    return1y: trailingReturn(c, SESSIONS_PER_YEAR, i),
  }
}
