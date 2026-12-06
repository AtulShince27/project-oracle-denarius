import type { IndicatorSnapshot } from '@ft/types'
import { RSI_LEVELS } from '@ft/constants'
import { clamp, pctText } from '../../../../shared/utils/math'
import { ENTRY } from '../constants'
import { component, reasons, type ComponentFn } from './types'

function rsiReason(rsi: number): string {
  const v = rsi.toFixed(0)
  if (rsi < RSI_LEVELS.oversold) return `RSI ${v}, oversold`
  if (rsi > RSI_LEVELS.overbought) return `RSI ${v}, overbought: the entry is stretched`
  return `RSI ${v}, neutral zone`
}

/** Bonus for a healthy pullback in an uptrend; penalty for a falling knife in a downtrend. */
function drawdownAdjustment(s: IndicatorSnapshot): { delta: number; reason?: string } {
  const dd = s.drawdownFrom52wHigh
  if (dd == null) return { delta: 0 }
  const upTrend = s.sma200 != null && s.close > s.sma200
  if (upTrend && dd <= ENTRY.pullbackShallow && dd >= ENTRY.pullbackDeep) {
    return {
      delta: ENTRY.pullbackBonus,
      reason: `Healthy pullback: ${pctText(dd)} below the 52-week high while the long-term trend is up`,
    }
  }
  if (!upTrend && dd < ENTRY.fallingKnife) {
    return {
      delta: -ENTRY.fallingKnifePenalty,
      reason: `Down ${pctText(dd)} from the 52-week high in a downtrend: beware catching a falling knife`,
    }
  }
  return { delta: 0 }
}

/** Rewards buying weakness inside strength; penalises chasing overextension. */
export const entry: ComponentFn = ({ s, explain }) => {
  if (s.rsi14 == null || s.percentB == null) return null
  const r = reasons(explain)
  const rsi = s.rsi14
  const pb = s.percentB
  let score = clamp((RSI_LEVELS.neutral - rsi) / ENTRY.rsiScale) * ENTRY.rsiWeight
  r.add(() => rsiReason(rsi))
  score += clamp((ENTRY.percentBCentre - pb) / ENTRY.percentBScale) * ENTRY.percentBWeight
  if (pb < ENTRY.nearLowerBand) r.add(() => 'Trading near the lower Bollinger band')
  else if (pb > ENTRY.nearUpperBand) r.add(() => 'Trading near the upper Bollinger band')
  const adj = drawdownAdjustment(s)
  score += adj.delta
  if (adj.reason) r.add(() => adj.reason as string)
  return component('entry', clamp(score), r.list)
}
