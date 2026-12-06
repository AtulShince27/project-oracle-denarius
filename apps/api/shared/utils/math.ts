import { PERCENT } from '@ft/constants'

/** Limits `x` to [lo, hi]; defaults to the component-score range [−1, 1]. */
export const clamp = (x: number, lo = -1, hi = 1): number => Math.min(hi, Math.max(lo, x))

/** 0.123 → "12.3%" (absolute value; callers add direction words). */
export const pctText = (fraction: number): string => `${(Math.abs(fraction) * PERCENT).toFixed(1)}%`

export const signedPctText = (fraction: number): string => `${fraction >= 0 ? '+' : '−'}${pctText(fraction)}`

export const mean = (xs: number[]): number | null => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null)
