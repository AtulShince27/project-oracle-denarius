import type { SignalComponent, TimingSignal } from '@ft/types'
import { COMPONENT_NEUTRAL_BAND, PERCENT } from '@ft/constants'

const HALF_BAR_PCT = PERCENT / 2

const toneOf = (score: number) => {
  if (score >= COMPONENT_NEUTRAL_BAND) return 'up'
  if (score <= -COMPONENT_NEUTRAL_BAND) return 'down'
  return 'flat'
}

/** Centre-zero bar: left of centre is negative, right is positive. */
function barStyle(score: number) {
  const width = `${Math.abs(score) * HALF_BAR_PCT}%`
  return score >= 0 ? { left: '50%', width } : { right: '50%', width }
}

function ComponentRow({ c }: { c: SignalComponent }) {
  const tone = toneOf(c.score)
  return (
    <li>
      <div className="comp-row">
        <span className="comp-name">{c.name}</span>
        <span className="comp-weight">{Math.round(c.weight * PERCENT)}% weight</span>
        <span className={`comp-score ${tone}`}>
          {c.score > 0 ? '+' : ''}
          {(c.score * PERCENT).toFixed(0)}
        </span>
      </div>
      <div className="comp-bar" aria-hidden>
        <span className={tone} style={barStyle(c.score)} />
      </div>
      <ul className="reasons">
        {c.reasons.map((r) => (
          <li key={r}>{r}</li>
        ))}
      </ul>
    </li>
  )
}

/** Each signal component with its weight, score bar and reasons, then the suggested approach. */
export function SignalBreakdown({ signal }: { signal: TimingSignal }) {
  return (
    <div className="breakdown">
      <ul className="components">
        {signal.components.map((c) => (
          <ComponentRow key={c.key} c={c} />
        ))}
      </ul>
      <p className="approach">{signal.approach}</p>
    </div>
  )
}
