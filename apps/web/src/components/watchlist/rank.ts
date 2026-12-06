import type { MarketRegion, WatchlistRow } from '@ft/types'
import { MF_PREFIX } from '@ft/constants'
import type { RegionFilter } from '../../store/prefs'

const INDIAN_SUFFIX = /\.(NS|BO)$/

/** Region from the quote, or guessed from the symbol when the quote failed. */
export const rowRegion = (r: WatchlistRow): MarketRegion =>
  r.quote?.region ?? (INDIAN_SUFFIX.test(r.symbol) || r.symbol.startsWith(MF_PREFIX) ? 'IN' : 'US')

/** Rows unscored because of an error sort last. */
const scoreOf = (r: WatchlistRow) => r.signal?.score ?? Number.NEGATIVE_INFINITY

/** Filters by market and ranks by timing score, strongest first. */
export const rankRows = (rows: WatchlistRow[], region: RegionFilter): WatchlistRow[] =>
  rows.filter((r) => region === 'ALL' || rowRegion(r) === region).sort((a, b) => scoreOf(b) - scoreOf(a))
