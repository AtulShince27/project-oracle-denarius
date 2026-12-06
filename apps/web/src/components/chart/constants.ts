import type { HistoryRange } from '@ft/types'

export const CHART = {
  margin: { top: 8, right: 4, bottom: 0, left: 0 },
  axisWidth: 72,
  tickFontSize: 12,
  minTickGap: 48,
  lineWidth: 1.75,
  averageWidth: 1.25,
  dash: '4 3',
  fillTopOpacity: 0.16,
  tooltipRadius: 6,
  tooltipFontSize: 13,
} as const

/** Short ranges label ticks by day; longer ones by month. */
export const DAY_TICK_RANGES: readonly HistoryRange[] = ['1mo', '3mo']

export const TICK_FORMAT = {
  day: { day: 'numeric', month: 'short' },
  month: { month: 'short', year: '2-digit' },
} as const satisfies Record<string, Intl.DateTimeFormatOptions>

/** Drops decimals from axis labels: "₹2,900.50" → "₹2,900". */
export const TRAILING_DECIMALS = /\.\d+$/
