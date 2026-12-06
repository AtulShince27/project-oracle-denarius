import type { SignalComponent, SignalLabel } from '@ft/types'

export type ComponentKey = SignalComponent['key']
export type Tone = 'up' | 'down' | 'flat'

/** Composite weights; they sum to 1 and are renormalised over available components. */
export const SIGNAL_WEIGHTS: Record<ComponentKey, number> = {
  trend: 0.3,
  momentum: 0.2,
  entry: 0.2,
  risk: 0.15,
  relative: 0.15,
}

export const SIGNAL_COMPONENT_NAME: Record<ComponentKey, string> = {
  trend: 'Trend',
  momentum: 'Momentum',
  entry: 'Entry timing',
  risk: 'Risk regime',
  relative: 'Relative strength',
}

/** Lower bound (inclusive) of each label's score band, except HOLD which sits between. */
export const SIGNAL_THRESHOLDS = {
  strongAccumulate: 45,
  accumulate: 15,
  caution: -15,
  avoid: -45,
} as const

/** The score's range: −100 to +100. */
export const SIGNAL_SCORE_MAX = 100

export const SIGNAL_LABELS: readonly SignalLabel[] = ['STRONG_ACCUMULATE', 'ACCUMULATE', 'HOLD', 'CAUTION', 'AVOID']

export const SIGNAL_LABEL_TEXT: Record<SignalLabel, string> = {
  STRONG_ACCUMULATE: 'Strong accumulate',
  ACCUMULATE: 'Accumulate',
  HOLD: 'Hold / wait',
  CAUTION: 'Caution',
  AVOID: 'Avoid new entry',
}

export const SIGNAL_APPROACH_TEXT: Record<SignalLabel, string> = {
  STRONG_ACCUMULATE:
    'Conditions line up well. Consider deploying a larger tranche now and keep the rest for dips; still size positions to your plan.',
  ACCUMULATE: 'Reasonable entry. A staggered approach (2–3 tranches over a few weeks) balances timing risk.',
  HOLD: 'Mixed picture. Keep regular SIPs running; avoid large lump-sum entries until the signal improves.',
  CAUTION: 'Several signals are weak. Hold off on fresh lump sums; if you must buy, use small tranches.',
  AVOID: 'Trend, momentum and risk are against a new entry right now. Wait for the trend to stabilise.',
}

export function labelForScore(score: number): SignalLabel {
  const t = SIGNAL_THRESHOLDS
  if (score >= t.strongAccumulate) return 'STRONG_ACCUMULATE'
  if (score >= t.accumulate) return 'ACCUMULATE'
  if (score > t.caution) return 'HOLD'
  if (score > t.avoid) return 'CAUTION'
  return 'AVOID'
}

/** Colour tone for a composite score: matches the HOLD band. */
export function toneForScore(score: number): Tone {
  if (score >= SIGNAL_THRESHOLDS.accumulate) return 'up'
  if (score <= SIGNAL_THRESHOLDS.caution) return 'down'
  return 'flat'
}

/** Component scores live in [−1, 1]; this is the band treated as neutral. */
export const COMPONENT_NEUTRAL_BAND = 0.15

/** Forward horizon for the track record, in sessions (about 3 months). */
export const TRACK_RECORD_HORIZON = 63

/** Buckets with fewer samples than this are shown as thin evidence. */
export const TRACK_RECORD_MIN_SAMPLES = 30
