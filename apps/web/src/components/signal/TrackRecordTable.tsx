import type { TrackRecord, TrackRecordBucket } from '@ft/types'
import { SESSIONS_PER_MONTH, SIGNAL_LABEL_TEXT, TRACK_RECORD_MIN_SAMPLES } from '@ft/constants'
import { COPY } from '../../constants/copy'
import { percent } from '../../lib/format'

const C = COPY.trackRecord

const years = (tr: TrackRecord) =>
  tr.from && tr.to ? `, ${new Date(tr.from).getFullYear()}–${new Date(tr.to).getFullYear()}` : ''

const returnTone = (v: number | null) => {
  if (v == null) return ''
  return v >= 0 ? 'up' : 'down'
}

function BucketRow({ b }: { b: TrackRecordBucket }) {
  return (
    <tr className={b.samples < TRACK_RECORD_MIN_SAMPLES ? 'thin' : ''}>
      <th scope="row">{SIGNAL_LABEL_TEXT[b.label]}</th>
      <td className="num">{b.samples}</td>
      <td className={`num ${returnTone(b.avgForwardReturn)}`}>{percent(b.avgForwardReturn)}</td>
      <td className="num">{percent(b.hitRate, { signed: false, digits: 0 })}</td>
    </tr>
  )
}

/** Forward returns after each label on this asset's own history, against any day. */
export function TrackRecordTable({ tr }: { tr: TrackRecord }) {
  const total = tr.buckets.reduce((a, b) => a + b.samples, 0)
  return (
    <>
      <p className="fine">{C.intro(Math.round(tr.horizonDays / SESSIONS_PER_MONTH), years(tr))}</p>
      <table className="ledger compact">
        <thead>
          <tr>
            <th scope="col">{C.columns.label}</th>
            <th scope="col" className="num">
              {C.columns.days}
            </th>
            <th scope="col" className="num">
              {C.columns.avg}
            </th>
            <th scope="col" className="num">
              {C.columns.rose}
            </th>
          </tr>
        </thead>
        <tbody>
          {tr.buckets.map((b) => (
            <BucketRow key={b.label} b={b} />
          ))}
        </tbody>
        <tfoot>
          <tr>
            <th scope="row">{C.anyDay}</th>
            <td className="num">{total}</td>
            <td className="num">{percent(tr.baselineAvgReturn)}</td>
            <td className="num">{percent(tr.baselineHitRate, { signed: false, digits: 0 })}</td>
          </tr>
        </tfoot>
      </table>
    </>
  )
}
