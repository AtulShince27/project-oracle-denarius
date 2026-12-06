/** Geometry of the signal coin, in SVG units of a 240×240 viewBox. */
export const COIN = {
  viewBox: 240,
  centre: 120,
  displaySize: 240,
  reedCount: 96,
  radius: {
    rim: 118,
    reedInner: 112,
    face: 106,
    inner: 100,
    arc: 86,
    tickInner: 80,
    tickOuter: 92,
    needle: 72,
    hub: 6,
  },
  arcWidth: 9,
  /** The scale sweeps from 200° (score −100) clockwise to −20° (score +100). */
  startDeg: 200,
  sweepDeg: 220,
  scoreOffsetY: 46,
  captionOffsetY: 68,
} as const

export const DEGREES_PER_HALF_TURN = 180
