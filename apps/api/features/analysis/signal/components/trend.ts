import { clamp, pctText } from '../../../../shared/utils/math'
import { TREND } from '../constants'
import { component, reasons, type ComponentFn } from './types'

const side = (d: number) => (d >= 0 ? 'above' : 'below')

/** Price against its 50- and 200-day averages, and the averages against each other. */
export const trend: ComponentFn = ({ s, explain }) => {
  if (s.sma50 == null) return null
  const r = reasons(explain)
  let score = 0
  let weight = 0
  if (s.sma200 != null) {
    const d200 = s.close / s.sma200 - 1
    score += clamp(d200 / TREND.vs200Scale) * TREND.vs200Weight
    weight += TREND.vs200Weight
    r.add(() => `Price is ${pctText(d200)} ${side(d200)} its 200-day average`)
    const cross = s.sma50 / s.sma200 - 1
    score += clamp(cross / TREND.crossScale) * TREND.crossWeight
    weight += TREND.crossWeight
    r.add(() =>
      cross >= 0
        ? '50-day average is above the 200-day (long-term uptrend)'
        : '50-day average is below the 200-day (long-term downtrend)',
    )
  }
  const d50 = s.close / s.sma50 - 1
  score += clamp(d50 / TREND.vs50Scale) * TREND.vs50Weight
  weight += TREND.vs50Weight
  r.add(() => `Price is ${pctText(d50)} ${side(d50)} its 50-day average`)
  return component('trend', clamp(score / weight), r.list)
}
