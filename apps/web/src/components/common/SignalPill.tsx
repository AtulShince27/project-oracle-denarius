import type { SignalLabel } from '@ft/types'
import { SIGNAL_LABEL_TEXT, toneForScore } from '@ft/constants'

export const signedScore = (score: number) => (score > 0 ? `+${score}` : String(score))

/** Compact score badge plus its label, for tables. */
export function SignalPill({ score, label }: { score: number; label: SignalLabel }) {
  return (
    <span className={`pill ${toneForScore(score)}`} title={`Timing score ${score}`}>
      <span className="pill-score">{signedScore(score)}</span>
      {SIGNAL_LABEL_TEXT[label]}
    </span>
  )
}
