import type { NewsItem } from '@ft/types'
import { CACHE_TTL_MS, cacheKey } from '../../constants/cache'
import { cache } from '../../infrastructure/cache/memoryCache'
import { isMutualFund } from '../../shared/utils/symbols'
import { getQuote } from '../market/market.service'
import { providers } from '../market/providers'

/** Fund names read "<Fund house> <Scheme> - Direct Plan - Growth"; news search uses the part before the dash. */
const FUND_NAME_SEPARATOR = '-'

export function getNews(symbol: string): Promise<NewsItem[]> {
  return cache.wrap(cacheKey('news', symbol), CACHE_TTL_MS.news, async () => {
    // Yahoo news search works on tickers; for funds, search by the fund's name instead.
    const query = isMutualFund(symbol) ? (await getQuote(symbol)).name.split(FUND_NAME_SEPARATOR)[0].trim() : symbol
    const items = await providers.news(query, symbol)
    return [...items].sort((a, b) => (b.publishedAt ?? '').localeCompare(a.publishedAt ?? ''))
  })
}
