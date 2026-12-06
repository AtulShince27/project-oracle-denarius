import { Link } from 'react-router-dom'
import type { Quote } from '@ft/types'
import { ASSET_KIND_LABEL, MF_PREFIX } from '@ft/constants'
import { useWatchlist, useWatchlistMutations } from '../../api/hooks'
import { MARKET_STATE_NAV, PATHS } from '../../constants/app'
import { COPY } from '../../constants/copy'
import { money, shortDate, timeAgo } from '../../lib/format'
import { Change } from '../common/Change'
import { Skeleton } from '../common/Panel'

const A = COPY.asset
const NOT_WATCHABLE = new Set(['INDEX', 'CURRENCY'])
const PRICE_SKELETON_LINES = 2

const idText = (q: Quote) => (q.kind === 'MUTUALFUND' ? A.scheme(q.symbol.slice(MF_PREFIX.length)) : q.symbol)

function WatchButton({ quote }: { quote: Quote }) {
  const watchlist = useWatchlist()
  const { add, remove } = useWatchlistMutations()
  const watching = watchlist.data?.some((w) => w.symbol === quote.symbol)
  return (
    <button
      className={`btn ${watching ? 'ghost' : ''}`}
      disabled={add.isPending || remove.isPending || watchlist.isLoading}
      onClick={() => (watching ? remove.mutate(quote.symbol) : add.mutate({ symbol: quote.symbol, name: quote.name }))}
    >
      {watching ? A.remove : A.add}
    </button>
  )
}

function PriceBlock({ q }: { q: Quote }) {
  const when = q.marketState === MARKET_STATE_NAV ? A.navAsOf(shortDate(q.asOf)) : A.updated(timeAgo(q.asOf))
  return (
    <>
      <span className="price">{money(q.price, q.currency)}</span>
      <span className="price-chg">
        <Change value={q.changePercent} />
        <span className="muted">{when}</span>
      </span>
      {!NOT_WATCHABLE.has(q.kind) && <WatchButton quote={q} />}
    </>
  )
}

export function AssetHeader({ symbol, quote }: { symbol: string; quote?: Quote }) {
  return (
    <header className="asset-head">
      <div>
        <p className="crumb">
          <Link to={PATHS.home}>{A.crumb}</Link>
        </p>
        <h1>{quote?.name ?? symbol}</h1>
        <p className="asset-meta">
          {quote ? A.meta(ASSET_KIND_LABEL[quote.kind], idText(quote), quote.exchange) : symbol}
        </p>
      </div>
      <div className="asset-price">{quote ? <PriceBlock q={quote} /> : <Skeleton lines={PRICE_SKELETON_LINES} />}</div>
    </header>
  )
}
