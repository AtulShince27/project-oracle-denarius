import { SESSIONS_PER_QUARTER } from '@ft/constants'
import { clamp, pctText } from '../../../../shared/utils/math'
import { RELATIVE } from '../constants'
import type { Prepared } from '../prepare'
import { component, reasons, type ComponentFn } from './types'

function benchmarkReturn(p: Prepared, i: number, lookback: number): number | null {
  if (!p.bench || i - lookback < 0) return null
  const now = p.bench[i]
  const then = p.bench[i - lookback]
  if (now == null || then == null || then === 0) return null
  return now / then - 1
}

/** 3-month return against the benchmark index (Nifty 50 or S&P 500). */
export const relative: ComponentFn = ({ s, p, i, explain }) => {
  const bench = benchmarkReturn(p, i, SESSIONS_PER_QUARTER)
  if (bench == null || s.return3m == null) return null
  const r = reasons(explain)
  const excess = s.return3m - bench
  r.add(() => `${excess >= 0 ? 'Outperformed' : 'Underperformed'} the benchmark by ${pctText(excess)} over 3 months`)
  return component('relative', clamp(excess / RELATIVE.excessScale), r.list)
}
