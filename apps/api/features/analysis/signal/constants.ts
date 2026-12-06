/**
 * Tuning parameters for the rule-based timing signal. Each "scale" is the
 * move that maps to a full ±1 component score; each "weight" is that part's
 * share within its component. Change these only with matching test updates.
 */
export const TREND = {
  vs200Scale: 0.15,
  vs200Weight: 0.4,
  crossScale: 0.05,
  crossWeight: 0.35,
  vs50Scale: 0.08,
  vs50Weight: 0.25,
} as const

export const MOMENTUM = {
  /** MACD histogram as a fraction of price that counts as full momentum. */
  macdScale: 0.01,
  macdWeight: 0.5,
  return3mScale: 0.15,
  return3mWeight: 0.5,
} as const

export const ENTRY = {
  rsiScale: 25,
  rsiWeight: 0.6,
  percentBCentre: 0.5,
  percentBScale: 0.6,
  percentBWeight: 0.4,
  nearLowerBand: 0.2,
  nearUpperBand: 0.8,
  /** A 5–20% dip from the 52-week high inside an uptrend is a healthy pullback. */
  pullbackShallow: -0.05,
  pullbackDeep: -0.2,
  pullbackBonus: 0.2,
  /** More than 25% down in a downtrend is a falling knife. */
  fallingKnife: -0.25,
  fallingKnifePenalty: 0.2,
} as const

export const RISK = {
  volRatioScale: 0.5,
  highVolatility: 0.6,
  highVolatilityPenalty: 0.3,
  minBaselineSamples: 20,
} as const

export const RELATIVE = {
  excessScale: 0.1,
} as const

/** A component counts as clearly supportive or weak beyond this score. */
export const HEADLINE_STRENGTH = 0.25
