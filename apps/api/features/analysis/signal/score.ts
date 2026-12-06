import type { SignalComponent, SignalLabel, TimingSignal } from '@ft/types'
import { SIGNAL_APPROACH_TEXT, SIGNAL_LABEL_TEXT, SIGNAL_SCORE_MAX, labelForScore } from '@ft/constants'
import { entry } from './components/entry'
import { momentum } from './components/momentum'
import { relative } from './components/relative'
import { risk } from './components/risk'
import { trend } from './components/trend'
import type { ComponentFn } from './components/types'
import { HEADLINE_STRENGTH } from './constants'
import type { Prepared } from './prepare'
import { snapshotAt } from './snapshot'

const COMPONENTS: ComponentFn[] = [trend, momentum, entry, risk, relative]

const NO_DATA_HEADLINE = 'Not enough history to grade this asset yet'

function headlineFor(label: SignalLabel, components: SignalComponent[]): string {
  if (!components.length) return NO_DATA_HEADLINE
  const byImpact = [...components].sort((a, b) => b.score * b.weight - a.score * a.weight)
  const best = byImpact[0]
  const worst = byImpact[byImpact.length - 1]
  const parts = [SIGNAL_LABEL_TEXT[label]]
  if (best.score > HEADLINE_STRENGTH) parts.push(`${best.name.toLowerCase()} supportive`)
  if (worst.score < -HEADLINE_STRENGTH) parts.push(`${worst.name.toLowerCase()} weak`)
  return parts.join(': ')
}

/** Renormalises weights over the components that could be computed. */
function normaliseWeights(components: SignalComponent[]): SignalComponent[] {
  const total = components.reduce((a, c) => a + c.weight, 0)
  return components.map((c) => ({ ...c, weight: total ? c.weight / total : 0 }))
}

/** Scores session `i`. Pass `explain: false` in backtests to skip building reasons. */
export function scoreAt(p: Prepared, i: number, explain = true): TimingSignal {
  const s = snapshotAt(p, i)
  const components = normaliseWeights(
    COMPONENTS.map((fn) => fn({ s, p, i, explain })).filter((c): c is SignalComponent => c !== null),
  )
  const raw = components.reduce((a, c) => a + c.score * c.weight, 0)
  const score = Math.round(raw * SIGNAL_SCORE_MAX)
  const label = labelForScore(score)
  return {
    score,
    label,
    headline: explain ? headlineFor(label, components) : SIGNAL_LABEL_TEXT[label],
    components,
    approach: SIGNAL_APPROACH_TEXT[label],
  }
}
