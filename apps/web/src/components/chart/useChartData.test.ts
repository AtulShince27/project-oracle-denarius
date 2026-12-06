import { describe, expect, it } from 'vitest'
import type { PricePoint } from '@ft/types'
import { chartRows, movingAverage } from './useChartData'

const bars = (n: number): PricePoint[] =>
  Array.from({ length: n }, (_, i) => ({
    date: new Date(Date.UTC(2025, 0, 1) + i * 86_400_000).toISOString().slice(0, 10),
    open: null,
    high: null,
    low: null,
    close: i + 1,
    volume: null,
  }))

describe('chart data', () => {
  it('moving average starts once the window is full', () => {
    expect(movingAverage([1, 2, 3, 4], 2)).toEqual([null, 1.5, 2.5, 3.5])
  })

  it('keeps only the chosen range, counted back from the last bar', () => {
    const rows = chartRows(bars(400), '1mo')
    expect(rows).toHaveLength(32)
    expect(rows.at(-1)?.date).toBe(bars(400).at(-1)?.date)
  })

  it('computes the 200-day average from history before the window', () => {
    const rows = chartRows(bars(400), '1mo')
    expect(rows[0].sma200).not.toBeNull()
  })

  it('handles an empty history', () => {
    expect(chartRows([], '1y')).toEqual([])
  })
})
