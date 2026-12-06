import { clamp, signedPctText } from '../../../../shared/utils/math'
import { MOMENTUM } from '../constants'
import { component, reasons, type ComponentFn } from './types'

/** MACD direction plus the 3-month return. */
export const momentum: ComponentFn = ({ s, explain }) => {
  if (s.macdHistogram == null || s.return3m == null) return null
  const r = reasons(explain)
  const hist = s.macdHistogram
  const ret = s.return3m
  const macdPart = clamp(hist / (s.close * MOMENTUM.macdScale)) * MOMENTUM.macdWeight
  r.add(() =>
    hist >= 0 ? 'MACD is above its signal line (momentum building)' : 'MACD is below its signal line (momentum fading)',
  )
  const returnPart = clamp(ret / MOMENTUM.return3mScale) * MOMENTUM.return3mWeight
  r.add(() => `3-month return ${signedPctText(ret)}`)
  return component('momentum', clamp(macdPart + returnPart), r.list)
}
