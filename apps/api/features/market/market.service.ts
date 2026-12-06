import type { HistoryRange, MarketOverviewItem, PricePoint, Quote, SearchResult } from '@ft/types'
import { HISTORY_RANGE_DAYS, MARKET_OVERVIEW, MS_PER_DAY } from '@ft/constants'
import { CACHE_TTL_MS, cacheKey } from '../../constants/cache'
import { MFAPI, MIN_SEARCH_LENGTH } from '../../constants/providers'
import { cache } from '../../infrastructure/cache/memoryCache'
import { mfQuote } from '../../infrastructure/providers/mfapi'
import { isMutualFund, mfCode, toIsoDate } from '../../shared/utils/symbols'
import { providers } from './providers'

const fundScheme = (symbol: string) =>
  cache.wrap(cacheKey('mfScheme', symbol), CACHE_TTL_MS.mfHistory, () => providers.fundScheme(mfCode(symbol)))

export function getQuote(symbol: string): Promise<Quote> {
  if (isMutualFund(symbol) && !providers.isDemo) return fundScheme(symbol).then(mfQuote)
  return cache.wrap(cacheKey('quote', symbol), CACHE_TTL_MS.quote, () => providers.quote(symbol))
}

export async function getHistory(symbol: string, range: HistoryRange): Promise<PricePoint[]> {
  if (isMutualFund(symbol) && !providers.isDemo) {
    const { history } = await fundScheme(symbol)
    const from = toIsoDate(new Date(Date.now() - HISTORY_RANGE_DAYS[range] * MS_PER_DAY))
    return history.filter((p) => p.date >= from)
  }
  return cache.wrap(cacheKey('history', symbol, range), CACHE_TTL_MS.history, () => providers.history(symbol, range))
}

/** Searches stocks and funds together; one source failing doesn't blank the results. */
export async function search(query: string): Promise<SearchResult[]> {
  const q = query.trim()
  if (q.length < MIN_SEARCH_LENGTH) return []
  return cache.wrap(cacheKey('search', q.toLowerCase()), CACHE_TTL_MS.search, async () => {
    const [stocks, funds] = await Promise.allSettled([providers.searchStocks(q), providers.searchFunds(q)])
    if (stocks.status === 'rejected' && funds.status === 'rejected') throw stocks.reason
    const a = stocks.status === 'fulfilled' ? stocks.value : []
    const b = funds.status === 'fulfilled' ? funds.value.slice(0, MFAPI.searchResultsInMixedSearch) : []
    return [...a, ...b]
  })
}

/** Index and currency strip; a failed quote shows as an empty cell, not an error. */
export async function overview(): Promise<MarketOverviewItem[]> {
  const results = await Promise.allSettled(MARKET_OVERVIEW.map((o) => getQuote(o.symbol)))
  return results.map((r, i) => {
    const base = MARKET_OVERVIEW[i]
    if (r.status === 'rejected') return { ...base, price: null, changePercent: null, currency: '' }
    return { ...base, price: r.value.price, changePercent: r.value.changePercent, currency: r.value.currency }
  })
}
