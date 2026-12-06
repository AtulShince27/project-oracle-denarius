import { SIGNAL_SCORE_MAX, SIGNAL_THRESHOLDS as T } from '@ft/constants'
import { COIN, DEGREES_PER_HALF_TURN } from './constants'

const c = COIN.centre
const FULL_SCALE = SIGNAL_SCORE_MAX * 2

/** Angle in radians for a score on the coin's arc. */
export const angleFor = (score: number) =>
  ((COIN.startDeg - ((score + SIGNAL_SCORE_MAX) / FULL_SCALE) * COIN.sweepDeg) * Math.PI) / DEGREES_PER_HALF_TURN

/** Point at radius `r` and angle `a` (SVG y grows downward). */
export const pointAt = (r: number, a: number) => [c + r * Math.cos(a), c - r * Math.sin(a)] as const

/** SVG arc path between two scores at radius `r`. */
export function arcPath(from: number, to: number, r: number): string {
  const [x1, y1] = pointAt(r, angleFor(from))
  const [x2, y2] = pointAt(r, angleFor(to))
  return `M ${x1} ${y1} A ${r} ${r} 0 0 1 ${x2} ${y2}`
}

/** Coloured bands along the arc, matching the label thresholds. */
export const BANDS: readonly [number, number, string][] = [
  [-SIGNAL_SCORE_MAX, T.avoid, 'var(--down)'],
  [T.avoid, T.caution, 'var(--down-soft)'],
  [T.caution, T.accumulate, 'var(--rule-strong)'],
  [T.accumulate, T.strongAccumulate, 'var(--up-soft)'],
  [T.strongAccumulate, SIGNAL_SCORE_MAX, 'var(--up)'],
]

export const TICKS = [-SIGNAL_SCORE_MAX, T.avoid, T.caution, T.accumulate, T.strongAccumulate, SIGNAL_SCORE_MAX]

export const REED_ANGLES = Array.from({ length: COIN.reedCount }, (_, i) => (i / COIN.reedCount) * Math.PI * 2)
