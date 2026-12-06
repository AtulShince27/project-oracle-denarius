/** Look-back periods, in trading sessions, shared by the analysis engine and the chart. */
export const INDICATOR_PERIODS = {
  smaShort: 20,
  smaMedium: 50,
  smaLong: 200,
  emaFast: 12,
  emaSlow: 26,
  macdSignal: 9,
  rsi: 14,
  bollinger: 20,
  bollingerWidth: 2,
  volatilityWindow: 63,
  highLowWindow: 252,
  sparkline: 63,
} as const

/** RSI levels conventionally read as oversold / overbought. */
export const RSI_LEVELS = { oversold: 30, neutral: 50, overbought: 70 } as const

/** Minimum sessions before an asset can be graded. */
export const MIN_SESSIONS_FOR_SIGNAL = 60
