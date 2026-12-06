import { Link } from 'react-router-dom'
import type { WatchlistRow } from '@ft/types'
import { MF_PREFIX } from '@ft/constants'
import { PATHS } from '../../constants/app'
import { COPY } from '../../constants/copy'
import { DASH } from '../../constants/format'
import { money } from '../../lib/format'
import { Change } from '../common/Change'
import { SignalPill } from '../common/SignalPill'
import { Sparkline } from '../common/Sparkline'

const W = COPY.watchlist

interface RowProps {
  row: WatchlistRow
  onRemove: () => void
  removing: boolean
}

function Row({ row, onRemove, removing }: RowProps) {
  const q = row.quote
  const name = q?.name ?? row.name
  return (
    <tr>
      <th scope="row">
        <Link to={PATHS.assetOf(row.symbol)} className="asset-link">
          <span className="asset-name">{name}</span>
          <span className="asset-sym">{row.symbol.startsWith(MF_PREFIX) ? W.mutualFund : row.symbol}</span>
        </Link>
      </th>
      <td className="num">{q ? money(q.price, q.currency) : DASH}</td>
      <td className="num">{q ? <Change value={q.changePercent} /> : DASH}</td>
      <td className="hide-sm">
        <Sparkline values={row.sparkline} />
      </td>
      <td>
        {row.signal ? (
          <SignalPill score={row.signal.score} label={row.signal.label} />
        ) : (
          <span className="muted" title={row.error}>
            {row.error ? W.unavailable : DASH}
          </span>
        )}
      </td>
      <td className="num">
        <button className="btn ghost small" onClick={onRemove} disabled={removing} aria-label={W.removeLabel(name)}>
          {W.remove}
        </button>
      </td>
    </tr>
  )
}

/** Watchlist rows as a ledger table; `removing` is the symbol being removed, if any. */
export function WatchlistTable({
  rows,
  onRemove,
  removing,
}: {
  rows: WatchlistRow[]
  onRemove: (symbol: string) => void
  removing?: string
}) {
  return (
    <div className="table-scroll">
      <table className="ledger watch">
        <thead>
          <tr>
            <th scope="col">{W.columns.asset}</th>
            <th scope="col" className="num">
              {W.columns.price}
            </th>
            <th scope="col" className="num">
              {W.columns.today}
            </th>
            <th scope="col" className="hide-sm">
              {W.columns.trend}
            </th>
            <th scope="col">{W.columns.signal}</th>
            <th scope="col">
              <span className="sr-only">{W.columns.actions}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <Row key={r.symbol} row={r} onRemove={() => onRemove(r.symbol)} removing={removing === r.symbol} />
          ))}
        </tbody>
      </table>
    </div>
  )
}
