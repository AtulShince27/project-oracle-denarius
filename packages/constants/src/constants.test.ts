import { describe, expect, it } from 'vitest'
import {
  ASSET_KIND_LABEL,
  CHART_RANGES,
  HISTORY_RANGE_DAYS,
  INDICATOR_PERIODS,
  MF_PREFIX,
  MS_PER_DAY,
  SIGNAL_LABELS,
  SIGNAL_LABEL_TEXT,
  SIGNAL_THRESHOLDS,
  SIGNAL_WEIGHTS,
  labelForScore,
  toneForScore,
} from './index'

describe('time', () => {
  it('a day is 86.4 million milliseconds', () => {
    expect(MS_PER_DAY).toBe(86_400_000)
  })
})

describe('history ranges', () => {
  it('grow strictly longer', () => {
    const days = Object.values(HISTORY_RANGE_DAYS)
    days.slice(1).forEach((d, i) => expect(d).toBeGreaterThan(days[i]))
  })

  it('chart ranges are a subset of history ranges with labels', () => {
    CHART_RANGES.forEach((r) => {
      expect(HISTORY_RANGE_DAYS[r.key]).toBeGreaterThan(0)
      expect(r.label.length).toBeGreaterThan(0)
    })
  })
})

describe('signal', () => {
  it('weights sum to 1', () => {
    const sum = Object.values(SIGNAL_WEIGHTS).reduce((a, b) => a + b, 0)
    expect(sum).toBeCloseTo(1)
  })

  it('thresholds are ordered from best to worst', () => {
    const t = SIGNAL_THRESHOLDS
    expect(t.strongAccumulate).toBeGreaterThan(t.accumulate)
    expect(t.accumulate).toBeGreaterThan(t.caution)
    expect(t.caution).toBeGreaterThan(t.avoid)
  })

  it('every label has display text', () => {
    SIGNAL_LABELS.forEach((l) => expect(SIGNAL_LABEL_TEXT[l]).toBeTruthy())
  })

  it.each([
    [60, 'STRONG_ACCUMULATE'],
    [45, 'STRONG_ACCUMULATE'],
    [20, 'ACCUMULATE'],
    [15, 'ACCUMULATE'],
    [0, 'HOLD'],
    [-15, 'CAUTION'],
    [-30, 'CAUTION'],
    [-45, 'AVOID'],
    [-80, 'AVOID'],
  ] as const)('score %d maps to %s', (score, label) => {
    expect(labelForScore(score)).toBe(label)
  })

  it.each([
    [15, 'up'],
    [14, 'flat'],
    [-14, 'flat'],
    [-15, 'down'],
  ] as const)('score %d has tone %s', (score, tone) => {
    expect(toneForScore(score)).toBe(tone)
  })
})

describe('assets', () => {
  it('labels every asset kind and keeps the mutual-fund prefix', () => {
    expect(Object.keys(ASSET_KIND_LABEL)).toHaveLength(6)
    expect(MF_PREFIX).toBe('MF:')
  })

  it('long moving average is longer than the short one', () => {
    expect(INDICATOR_PERIODS.smaLong).toBeGreaterThan(INDICATOR_PERIODS.smaMedium)
  })
})
