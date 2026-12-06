import { Link } from 'react-router-dom'
import type { MarketOverviewItem } from '@ft/types'
import { useOverview } from '../../api/hooks'
import { PATHS, STRIP_PLACEHOLDERS } from '../../constants/app'
import { COPY } from '../../constants/copy'
import { plain } from '../../lib/format'
import { Change } from '../common/Change'

function StripItem({ m }: { m: MarketOverviewItem }) {
  return (
    <li>
      <Link to={PATHS.assetOf(m.symbol)}>
        <span className="strip-name">{m.name}</span>
        <span className="strip-price">{plain(m.price, 2, m.currency)}</span>
        <Change value={m.changePercent} />
      </Link>
    </li>
  )
}

/** Indices and USD/INR across the top; hidden entirely if the API can't be reached. */
export function MarketStrip() {
  const { data, isError } = useOverview()
  if (isError) return null
  return (
    <nav className="strip" aria-label={COPY.marketOverview}>
      <ul>
        {data
          ? data.map((m) => <StripItem key={m.symbol} m={m} />)
          : Array.from({ length: STRIP_PLACEHOLDERS }, (_, i) => <li key={i} className="strip-loading" aria-hidden />)}
      </ul>
    </nav>
  )
}
