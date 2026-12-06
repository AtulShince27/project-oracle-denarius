// Adapter over the unofficial Yahoo Finance API (yahoo-finance2). Free and fine
// for personal use; NOT licensed for a commercial product.
import YahooFinance from 'yahoo-finance2'
import type { HistoryRange, NewsItem, PricePoint, Quote, SearchResult } from '@ft/types'
import { HISTORY_RANGE_DAYS, MS_PER_DAY, WEEKLY_BAR_RANGES } from '@ft/constants'
import { PROVIDER_NAME, YAHOO } from '../../constants/providers'
import { AppError, isAppError } from '../../shared/errors'
import { kindFromYahoo, regionOf, toIsoDate } from '../../shared/utils/symbols'
import { toQuote } from './yahooQuote'

const yf = new YahooFinance({ suppressNotices: [...YAHOO.suppressNotices] })

/** Maps any yahoo-finance2 failure to a catalogue error. */
export function toProviderError(err: unknown, symbol: string): AppError {
  if (isAppError(err)) return err
  const msg = (err as Error)?.message ?? String(err)
  if (YAHOO.notFoundPattern.test(msg)) {
    return new AppError('SYMBOL_NOT_FOUND', `${PROVIDER_NAME.yahoo} has no data for ${symbol}`, { cause: err })
  }
  return new AppError('UPSTREAM_BAD_RESPONSE', `${PROVIDER_NAME.yahoo}: ${msg}`, { cause: err })
}

export async function yahooQuote(symbol: string): Promise<Quote> {
  try {
    const raw = (await yf.quote(symbol)) as Record<string, unknown> | undefined
    return toQuote(symbol, raw)
  } catch (err) {
    throw toProviderError(err, symbol)
  }
}

export async function yahooHistory(symbol: string, range: HistoryRange): Promise<PricePoint[]> {
  const period1 = new Date(Date.now() - HISTORY_RANGE_DAYS[range] * MS_PER_DAY)
  const interval = WEEKLY_BAR_RANGES.includes(range) ? '1wk' : '1d'
  try {
    const res = await yf.chart(symbol, { period1, interval })
    return res.quotes
      .filter((q) => q.close != null)
      .map((q) => ({
        date: toIsoDate(q.date),
        open: q.open,
        high: q.high,
        low: q.low,
        // Adjusted close keeps indicators intact across splits and dividends.
        close: (q.adjclose ?? q.close) as number,
        volume: q.volume,
      }))
  } catch (err) {
    throw toProviderError(err, symbol)
  }
}

export async function yahooSearch(query: string): Promise<SearchResult[]> {
  try {
    const res = await yf.search(query, { quotesCount: YAHOO.searchResults, newsCount: 0 })
    return res.quotes
      .map((q) => q as Record<string, unknown>)
      .filter((r) => Boolean(r.isYahooFinance && r.symbol))
      .map((r) => {
        const symbol = String(r.symbol)
        return {
          symbol,
          name: String(r.longname ?? r.shortname ?? symbol),
          exchange: String(r.exchDisp ?? r.exchange ?? ''),
          kind: kindFromYahoo(r.quoteType as string),
          region: regionOf(symbol, String(r.exchange ?? '')),
        }
      })
      .filter((r) => r.kind !== 'OTHER')
  } catch (err) {
    throw toProviderError(err, query)
  }
}

export async function yahooNews(query: string, count = YAHOO.newsResults): Promise<NewsItem[]> {
  try {
    const res = await yf.search(query, { quotesCount: 0, newsCount: count })
    return res.news.map((n) => ({
      title: n.title,
      publisher: n.publisher,
      url: n.link,
      publishedAt: n.providerPublishTime instanceof Date ? n.providerPublishTime.toISOString() : null,
    }))
  } catch (err) {
    throw toProviderError(err, query)
  }
}
