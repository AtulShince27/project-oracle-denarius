import type { IndicatorSnapshot, SignalComponent } from '@ft/types'
import { SIGNAL_COMPONENT_NAME, SIGNAL_WEIGHTS, type ComponentKey } from '@ft/constants'
import type { Prepared } from '../prepare'

export interface ComponentInput {
  s: IndicatorSnapshot
  p: Prepared
  i: number
  /** When false (backtests), skip building reason strings. */
  explain: boolean
}

/** A component returns null when it lacks the data to score. */
export type ComponentFn = (input: ComponentInput) => SignalComponent | null

/** Collects reasons only when explaining, so backtests stay fast. */
export function reasons(explain: boolean) {
  const list: string[] = []
  return { list, add: (msg: () => string) => explain && list.push(msg()) }
}

export const component = (key: ComponentKey, score: number, list: string[]): SignalComponent => ({
  key,
  name: SIGNAL_COMPONENT_NAME[key],
  score,
  weight: SIGNAL_WEIGHTS[key],
  reasons: list,
})
