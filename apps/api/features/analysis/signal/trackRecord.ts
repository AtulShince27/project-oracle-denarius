import type { SignalLabel, TrackRecord, TrackRecordBucket } from '@ft/types'
import { INDICATOR_PERIODS, SIGNAL_LABELS, TRACK_RECORD_HORIZON } from '@ft/constants'
import { mean } from '../../../shared/utils/math'
import type { Prepared } from './prepare'
import { scoreAt } from './score'

const stats = (xs: number[]) => ({
  avg: mean(xs),
  hit: xs.length ? xs.filter((x) => x > 0).length / xs.length : null,
})

/**
 * How did each label play out on this asset's own history? Forward windows
 * overlap and the rules were applied to the same data, so this is a sanity
 * check, not proof.
 */
export function trackRecord(
  p: Prepared,
  horizonDays = TRACK_RECORD_HORIZON,
  warmup: number = INDICATOR_PERIODS.smaLong,
): TrackRecord {
  const byLabel = new Map<SignalLabel, number[]>(SIGNAL_LABELS.map((l) => [l, []]))
  const all: number[] = []
  let from: string | null = null
  let to: string | null = null
  for (let i = warmup; i + horizonDays < p.closes.length; i++) {
    const fwd = p.closes[i + horizonDays] / p.closes[i] - 1
    byLabel.get(scoreAt(p, i, false).label)?.push(fwd)
    all.push(fwd)
    from ??= p.dates[i]
    to = p.dates[i]
  }
  const base = stats(all)
  const buckets: TrackRecordBucket[] = SIGNAL_LABELS.map((label) => {
    const xs = byLabel.get(label) ?? []
    const st = stats(xs)
    return { label, samples: xs.length, avgForwardReturn: st.avg, hitRate: st.hit }
  })
  return { horizonDays, baselineAvgReturn: base.avg, baselineHitRate: base.hit, buckets, from, to }
}
