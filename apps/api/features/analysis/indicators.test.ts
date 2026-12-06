import { describe, expect, it } from 'vitest'
import { bollinger, drawdownFromHigh, ema, macd, median, rsi, sma, trailingReturn } from './indicators'

describe('sma', () => {
  it('averages a sliding window and nulls the warm-up', () => {
    expect(sma([1, 2, 3, 4, 5], 3)).toEqual([null, null, 2, 3, 4])
  })
})

describe('ema', () => {
  it('seeds with the SMA and then smooths', () => {
    const out = ema([1, 2, 3, 4, 5], 3)
    expect(out.slice(0, 2)).toEqual([null, null])
    expect(out[2]).toBeCloseTo(2) // seed = SMA(1,2,3)
    expect(out[3]).toBeCloseTo(3) // 4*0.5 + 2*0.5
    expect(out[4]).toBeCloseTo(4)
  })
})

describe('rsi', () => {
  it('is 100 for a strictly rising series and 0 for a strictly falling one', () => {
    const up = Array.from({ length: 30 }, (_, i) => 100 + i)
    const down = [...up].reverse()
    expect(rsi(up).at(-1)).toBe(100)
    expect(rsi(down).at(-1)).toBeCloseTo(0)
  })

  it('matches the classic Wilder worked example', () => {
    // Values from Wilder (1978) / StockCharts RSI tutorial; first RSI ≈ 70.53.
    const closes = [
      44.3389, 44.0902, 44.1497, 43.6124, 44.3278, 44.8264, 45.0955, 45.4245, 45.8433, 46.0826, 45.8931, 46.0328,
      45.614, 46.282, 46.282,
    ]
    expect(rsi(closes, 14)[14]).toBeCloseTo(70.53, 1)
  })
})

describe('macd', () => {
  it('is positive in a steady uptrend', () => {
    const up = Array.from({ length: 80 }, (_, i) => 100 * 1.01 ** i)
    const m = macd(up)
    expect(m.macd.at(-1)!).toBeGreaterThan(0)
    expect(m.signal.at(-1)).not.toBeNull()
  })
})

describe('bollinger', () => {
  it('collapses to the mean for a flat series', () => {
    const flat = new Array(25).fill(10)
    const b = bollinger(flat)
    expect(b.upper.at(-1)).toBe(10)
    expect(b.lower.at(-1)).toBe(10)
  })
})

describe('helpers', () => {
  it('median handles odd and even lengths', () => {
    expect(median([3, 1, 2])).toBe(2)
    expect(median([4, 1, 3, 2])).toBe(2.5)
    expect(median([])).toBeNull()
  })

  it('trailingReturn and drawdown', () => {
    const v = [100, 120, 90]
    expect(trailingReturn(v, 2)).toBeCloseTo(-0.1)
    expect(drawdownFromHigh(v, 3)).toBeCloseTo(-0.25)
  })
})
