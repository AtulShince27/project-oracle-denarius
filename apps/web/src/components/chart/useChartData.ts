import { useMemo } from 'react'
import type { HistoryRange, PricePoint } from '@ft/types'
import { HISTORY_RANGE_DAYS, INDICATOR_PERIODS, MS_PER_DAY } from '@ft/constants'

export interface ChartPoint {
  date: string
  close: number
  sma50: number | null
  sma200: number | null
}

const ISO_DATE_LENGTH = 10

/** Simple moving average over `n` points; null until there are `n` points. */
export function movingAverage(values: number[], n: number): (number | null)[] {
  let sum = 0
  return values.map((v, i) => {
    sum += v
    if (i >= n) sum -= values[i - n]
    return i >= n - 1 ? sum / n : null
  })
}

/**
 * Chart rows for the chosen range. Averages are computed over the full
 * history first, so the 200-day line is correct at the window's left edge.
 * The window ends at the last bar, not the clock, so weekends don't shift it.
 */
export function chartRows(history: PricePoint[], range: HistoryRange): ChartPoint[] {
  if (!history.length) return []
  const closes = history.map((p) => p.close)
  const s50 = movingAverage(closes, INDICATOR_PERIODS.smaMedium)
  const s200 = movingAverage(closes, INDICATOR_PERIODS.smaLong)
  const lastTime = new Date(history[history.length - 1].date).getTime()
  const from = new Date(lastTime - HISTORY_RANGE_DAYS[range] * MS_PER_DAY).toISOString().slice(0, ISO_DATE_LENGTH)
  return history
    .map((p, i) => ({ date: p.date, close: p.close, sma50: s50[i], sma200: s200[i] }))
    .filter((d) => d.date >= from)
}

export const useChartData = (history: PricePoint[], range: HistoryRange) =>
  useMemo(() => chartRows(history, range), [history, range])
