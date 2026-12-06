/** Sparkline box in px, and the padding kept clear at top and bottom. */
export const SPARKLINE = { width: 112, height: 32, padding: 2, decimals: 1 } as const

/** Skeleton bars: first bar width, and how much narrower each next bar gets (in %). */
export const SKELETON = { defaultLines: 3, firstWidthPct: 90, stepPct: 12 } as const
