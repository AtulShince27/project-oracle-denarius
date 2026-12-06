import type { TimingSignal } from '@ft/types'
import { SIGNAL_LABEL_TEXT, toneForScore } from '@ft/constants'
import { COPY } from '../../constants/copy'
import { signedScore } from '../common/SignalPill'
import { BANDS, REED_ANGLES, TICKS, angleFor, arcPath, pointAt } from './coinGeometry'
import { COIN } from './constants'

const { centre: c, radius: R } = COIN

function CoinFace() {
  return (
    <>
      <circle cx={c} cy={c} r={R.rim} className="coin-rim" />
      {REED_ANGLES.map((t) => {
        const [x1, y1] = pointAt(R.reedInner, t)
        const [x2, y2] = pointAt(R.rim, t)
        return <line key={t} x1={x1} y1={y1} x2={x2} y2={y2} className="coin-reed" />
      })}
      <circle cx={c} cy={c} r={R.face} className="coin-face" />
      <circle cx={c} cy={c} r={R.inner} className="coin-inner" />
      {BANDS.map(([from, to, color]) => (
        <path key={from} d={arcPath(from, to, R.arc)} stroke={color} strokeWidth={COIN.arcWidth} fill="none" />
      ))}
      {TICKS.map((s) => {
        const [x1, y1] = pointAt(R.tickInner, angleFor(s))
        const [x2, y2] = pointAt(R.tickOuter, angleFor(s))
        return <line key={s} x1={x1} y1={y1} x2={x2} y2={y2} className="coin-tick" />
      })}
    </>
  )
}

/** The timing signal as a minted coin: reeded edge, an arc from −100 to +100, a struck needle. */
export function SignalCoin({ signal, size = COIN.displaySize }: { signal: TimingSignal; size?: number }) {
  const [nx, ny] = pointAt(R.needle, angleFor(signal.score))
  const tone = toneForScore(signal.score)
  const label = SIGNAL_LABEL_TEXT[signal.label]
  return (
    <figure className="coin" style={{ width: size }}>
      <svg
        viewBox={`0 0 ${COIN.viewBox} ${COIN.viewBox}`}
        role="img"
        aria-label={COPY.coin.ariaLabel(signal.score, label)}
      >
        <CoinFace />
        <line x1={c} y1={c} x2={nx} y2={ny} className="coin-needle" />
        <circle cx={c} cy={c} r={R.hub} className="coin-hub" />
        <text x={c} y={c + COIN.scoreOffsetY} textAnchor="middle" className={`coin-score ${tone}`}>
          {signedScore(signal.score)}
        </text>
        <text x={c} y={c + COIN.captionOffsetY} textAnchor="middle" className="coin-caption">
          {COPY.coin.caption}
        </text>
      </svg>
      <figcaption className={`coin-label ${tone}`}>{label}</figcaption>
    </figure>
  )
}
