import type { HistoryRange, NewsItem, PricePoint, Quote, SearchResult } from '@ft/types'
import { env } from '../../config/env'
import { LOG_EVENTS } from '../../constants/logEvents'
import { SOURCE } from '../../constants/providers'
import { demoHistory, demoNews, demoQuote, demoSearch } from '../../infrastructure/providers/demo'
import { mfScheme, mfSearch, type MfScheme } from '../../infrastructure/providers/mfapi'
import { yahooHistory, yahooNews, yahooQuote, yahooSearch } from '../../infrastructure/providers/yahoo'
import { timed } from '../../shared/logging/timed'

/**
 * The one gateway from features to data providers. Every call is timed and
 * logged as `provider.request.*` with its source and operation, and demo mode
 * swaps the live sources for synthetic data.
 */
const demo = env.MARKET_DATA === 'demo'
const call = <T>(source: string, operation: string, symbol: string, fn: () => Promise<T>) =>
  timed(LOG_EVENTS.provider, { source, operation, symbol }, fn)
const sync =
  <T>(fn: () => T) =>
  async () =>
    fn()

export const providers = {
  quote: (symbol: string): Promise<Quote> =>
    demo
      ? call(
          SOURCE.demo,
          'quote',
          symbol,
          sync(() => demoQuote(symbol)),
        )
      : call(SOURCE.yahoo, 'quote', symbol, () => yahooQuote(symbol)),

  history: (symbol: string, range: HistoryRange): Promise<PricePoint[]> =>
    demo
      ? call(
          SOURCE.demo,
          'history',
          symbol,
          sync(() => demoHistory(symbol, range)),
        )
      : call(SOURCE.yahoo, 'history', symbol, () => yahooHistory(symbol, range)),

  searchStocks: (q: string): Promise<SearchResult[]> =>
    demo
      ? call(
          SOURCE.demo,
          'search',
          q,
          sync(() => demoSearch(q)),
        )
      : call(SOURCE.yahoo, 'search', q, () => yahooSearch(q)),

  searchFunds: (q: string): Promise<SearchResult[]> =>
    demo ? Promise.resolve([]) : call(SOURCE.mfapi, 'search', q, () => mfSearch(q)),

  fundScheme: (code: string): Promise<MfScheme> => call(SOURCE.mfapi, 'scheme', code, () => mfScheme(code)),

  news: (query: string, symbol: string): Promise<NewsItem[]> =>
    demo
      ? call(
          SOURCE.demo,
          'news',
          symbol,
          sync(() => demoNews(symbol)),
        )
      : call(SOURCE.yahoo, 'news', symbol, () => yahooNews(query)),

  isDemo: demo,
}
