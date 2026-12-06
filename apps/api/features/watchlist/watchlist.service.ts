import type { WatchlistItem, WatchlistRow } from '@ft/types'
import { WATCHLIST_CONCURRENCY } from '../../constants/http'
import { LOG_EVENTS } from '../../constants/logEvents'
import { getLog } from '../../shared/logging/context'
import { mapLimit } from '../../shared/utils/mapLimit'
import { getSignalSummary } from '../analysis/analysis.service'
import { getQuote } from '../market/market.service'
import { listItems } from './watchlist.store'

const UNAVAILABLE = 'Data unavailable'

/** One watchlist row with live quote, signal and sparkline. A failure blanks that row only. */
async function enrich(item: WatchlistItem): Promise<WatchlistRow> {
  const [quote, summary] = await Promise.allSettled([getQuote(item.symbol), getSignalSummary(item.symbol)])
  const row: WatchlistRow = {
    ...item,
    quote: quote.status === 'fulfilled' ? quote.value : null,
    signal: summary.status === 'fulfilled' ? summary.value.signal : null,
    sparkline: summary.status === 'fulfilled' ? summary.value.sparkline : [],
  }
  const failed = [quote, summary].find((r): r is PromiseRejectedResult => r.status === 'rejected')
  if (failed) {
    row.error = (failed.reason as Error)?.message ?? UNAVAILABLE
    getLog().warn({ event: LOG_EVENTS.watchlist.rowDegraded, symbol: item.symbol, reason: row.error })
  }
  return row
}

export async function watchlistRows(): Promise<WatchlistRow[]> {
  return mapLimit(await listItems(), WATCHLIST_CONCURRENCY, enrich)
}
