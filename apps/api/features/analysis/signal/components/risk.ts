import { clamp, pctText } from '../../../../shared/utils/math'
import { RISK } from '../constants'
import { component, reasons, type ComponentFn } from './types'

/** Calmer than usual scores up; more turbulent than usual scores down. */
export const risk: ComponentFn = ({ s, explain }) => {
  const vol = s.volatility3m
  const base = s.volatilityBaseline
  if (vol == null || base == null || base <= 0) return null
  const r = reasons(explain)
  const ratio = vol / base
  let score = clamp((1 - ratio) / RISK.volRatioScale)
  r.add(
    () =>
      `Volatility ${pctText(vol)} annualised vs a typical ${pctText(base)} (${ratio >= 1 ? 'more' : 'less'} turbulent than usual)`,
  )
  if (vol > RISK.highVolatility) {
    score -= RISK.highVolatilityPenalty
    r.add(() => 'Very high absolute volatility: size positions small')
  }
  return component('risk', clamp(score), r.list)
}
