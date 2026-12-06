// Pure technical-indicator functions. Every series function returns an array
// aligned with its input; positions without enough history are `null`.
import { INDICATOR_PERIODS as P, RSI_LEVELS, SESSIONS_PER_YEAR } from '@ft/constants'

const RSI_MAX = 100

export type Series = (number | null)[]

export function sma(values: number[], period: number): Series {
  const out: Series = new Array(values.length).fill(null)
  let sum = 0
  for (let i = 0; i < values.length; i++) {
    sum += values[i]
    if (i >= period) sum -= values[i - period]
    if (i >= period - 1) out[i] = sum / period
  }
  return out
}

export function ema(values: number[], period: number): Series {
  const out: Series = new Array(values.length).fill(null)
  if (values.length < period) return out
  const k = 2 / (period + 1)
  // Seed with the SMA of the first `period` values.
  let prev = values.slice(0, period).reduce((a, b) => a + b, 0) / period
  out[period - 1] = prev
  for (let i = period; i < values.length; i++) {
    prev = values[i] * k + prev * (1 - k)
    out[i] = prev
  }
  return out
}

/** Wilder's RSI. */
export function rsi(values: number[], period: number = P.rsi): Series {
  const out: Series = new Array(values.length).fill(null)
  if (values.length <= period) return out
  let gain = 0
  let loss = 0
  for (let i = 1; i <= period; i++) {
    const d = values[i] - values[i - 1]
    if (d >= 0) gain += d
    else loss -= d
  }
  let avgGain = gain / period
  let avgLoss = loss / period
  out[period] = rsiFrom(avgGain, avgLoss)
  for (let i = period + 1; i < values.length; i++) {
    const d = values[i] - values[i - 1]
    avgGain = (avgGain * (period - 1) + Math.max(d, 0)) / period
    avgLoss = (avgLoss * (period - 1) + Math.max(-d, 0)) / period
    out[i] = rsiFrom(avgGain, avgLoss)
  }
  return out
}

function rsiFrom(avgGain: number, avgLoss: number): number {
  if (avgLoss === 0) return avgGain === 0 ? RSI_LEVELS.neutral : RSI_MAX
  const rs = avgGain / avgLoss
  return RSI_MAX - RSI_MAX / (1 + rs)
}

export interface MacdSeries {
  macd: Series
  signal: Series
  histogram: Series
}

export function macd(
  values: number[],
  fast: number = P.emaFast,
  slow: number = P.emaSlow,
  signalPeriod: number = P.macdSignal,
): MacdSeries {
  const fastE = ema(values, fast)
  const slowE = ema(values, slow)
  const macdLine: Series = values.map((_, i) =>
    fastE[i] != null && slowE[i] != null ? (fastE[i] as number) - (slowE[i] as number) : null,
  )
  const firstIdx = macdLine.findIndex((v) => v != null)
  const signal: Series = new Array(values.length).fill(null)
  if (firstIdx >= 0) {
    const compact = macdLine.slice(firstIdx) as number[]
    const sig = ema(compact, signalPeriod)
    sig.forEach((v, j) => (signal[firstIdx + j] = v))
  }
  const histogram: Series = macdLine.map((m, i) => (m != null && signal[i] != null ? m - (signal[i] as number) : null))
  return { macd: macdLine, signal, histogram }
}

export function stdev(values: number[]): number {
  if (values.length < 2) return 0
  const mean = values.reduce((a, b) => a + b, 0) / values.length
  const v = values.reduce((a, b) => a + (b - mean) ** 2, 0) / (values.length - 1)
  return Math.sqrt(v)
}

export interface Bollinger {
  middle: Series
  upper: Series
  lower: Series
}

export function bollinger(values: number[], period: number = P.bollinger, mult: number = P.bollingerWidth): Bollinger {
  const middle = sma(values, period)
  const upper: Series = new Array(values.length).fill(null)
  const lower: Series = new Array(values.length).fill(null)
  for (let i = period - 1; i < values.length; i++) {
    const window = values.slice(i - period + 1, i + 1)
    // Bollinger uses population standard deviation.
    const m = middle[i] as number
    const sd = Math.sqrt(window.reduce((a, b) => a + (b - m) ** 2, 0) / period)
    upper[i] = m + mult * sd
    lower[i] = m - mult * sd
  }
  return { middle, upper, lower }
}

export function dailyReturns(values: number[]): number[] {
  const out: number[] = []
  for (let i = 1; i < values.length; i++) out.push(values[i] / values[i - 1] - 1)
  return out
}

/** Annualised volatility of the last `window` daily returns ending at index `end` (inclusive). */
export function annualisedVol(values: number[], window: number, end = values.length - 1): number | null {
  if (end - window < 0) return null
  const slice = values.slice(end - window, end + 1)
  return stdev(dailyReturns(slice)) * Math.sqrt(SESSIONS_PER_YEAR)
}

export function median(values: number[]): number | null {
  if (!values.length) return null
  const s = [...values].sort((a, b) => a - b)
  const mid = Math.floor(s.length / 2)
  return s.length % 2 ? s[mid] : (s[mid - 1] + s[mid]) / 2
}

/** Return over `lookback` sessions ending at `end`. */
export function trailingReturn(values: number[], lookback: number, end = values.length - 1): number | null {
  if (end - lookback < 0) return null
  return values[end] / values[end - lookback] - 1
}

export function drawdownFromHigh(values: number[], window: number, end = values.length - 1): number | null {
  if (end < 0) return null
  const start = Math.max(0, end - window + 1)
  let hi = -Infinity
  for (let i = start; i <= end; i++) hi = Math.max(hi, values[i])
  return values[end] / hi - 1
}

export const last = <T>(arr: T[]): T | undefined => arr[arr.length - 1]
