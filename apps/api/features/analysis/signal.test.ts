import { describe, expect, it } from 'vitest'
import { alignBenchmark, prepare, scoreAt, trackRecord } from './signal'
import { analyse } from './analysis.service'
import { makeSeries } from './testSeries'

describe('scoreAt', () => {
  it('grades a steady uptrend positively on trend and a downtrend negatively', () => {
    const up = prepare(makeSeries(400, 0.002))
    const down = prepare(makeSeries(400, -0.002))
    const su = scoreAt(up, 399)
    const sd = scoreAt(down, 399)
    const trend = (s: typeof su) => s.components.find((c) => c.key === 'trend')!.score
    expect(trend(su)).toBeGreaterThan(0.5)
    expect(trend(sd)).toBeLessThan(-0.5)
    expect(su.score).toBeGreaterThan(sd.score)
    expect(['CAUTION', 'AVOID']).toContain(sd.label)
  })

  it('keeps score in range and weights normalised', () => {
    const p = prepare(makeSeries(300, 0.0005, 0.03))
    for (const i of [60, 150, 299]) {
      const s = scoreAt(p, i)
      expect(s.score).toBeGreaterThanOrEqual(-100)
      expect(s.score).toBeLessThanOrEqual(100)
      expect(s.components.reduce((a, c) => a + c.weight, 0)).toBeCloseTo(1)
      s.components.forEach((c) => expect(Math.abs(c.score)).toBeLessThanOrEqual(1))
    }
  })

  it('adds relative strength only when a benchmark is supplied', () => {
    const asset = makeSeries(300, 0.002)
    const bench = makeSeries(300, 0.0, 0.01, 7)
    const without = scoreAt(prepare(asset), 299)
    const withB = scoreAt(prepare(asset, bench), 299)
    expect(without.components.some((c) => c.key === 'relative')).toBe(false)
    const rel = withB.components.find((c) => c.key === 'relative')!
    expect(rel.score).toBeGreaterThan(0) // asset outran a flat benchmark
  })

  it('degrades gracefully on short history (no SMA200)', () => {
    const s = scoreAt(prepare(makeSeries(80, 0.001)), 79)
    expect(s.components.length).toBeGreaterThan(0)
    expect(s.components.find((c) => c.key === 'trend')!.reasons.join(' ')).not.toMatch(/200-day/)
  })
})

describe('trackRecord', () => {
  it('accounts for every evaluated session exactly once', () => {
    const p = prepare(makeSeries(600, 0.0005, 0.02))
    const tr = trackRecord(p, 63, 200)
    const total = tr.buckets.reduce((a, b) => a + b.samples, 0)
    expect(total).toBe(600 - 200 - 63)
    expect(tr.baselineHitRate).not.toBeNull()
  })
})

describe('alignBenchmark', () => {
  it('carries the last benchmark close over dates the benchmark did not trade', () => {
    const bench = [
      { date: '2026-01-01', open: null, high: null, low: null, close: 10, volume: null },
      { date: '2026-01-03', open: null, high: null, low: null, close: 12, volume: null },
    ]
    expect(alignBenchmark(['2025-12-31', '2026-01-01', '2026-01-02', '2026-01-03'], bench)).toEqual([null, 10, 10, 12])
  })
})

describe('analyse', () => {
  it('rejects too-short history as INSUFFICIENT_HISTORY', () => {
    expect(() => analyse('X', makeSeries(30, 0), null, null)).toThrow(/30 sessions/)
  })

  it('records the benchmark only when one was supplied', () => {
    expect(analyse('X', makeSeries(300, 0.001), null, '^GSPC').benchmark).toBeNull()
    expect(analyse('X', makeSeries(300, 0.001), makeSeries(300, 0), '^GSPC').benchmark).toBe('^GSPC')
  })
})
