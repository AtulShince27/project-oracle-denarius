// Stand-in for infrastructure/providers/yahoo in route tests. Special symbols
// trigger each failure mode so every error path can be exercised.
import type { HistoryRange, NewsItem, PricePoint, Quote, SearchResult } from '@ft/types'
import { AppError } from '../../shared/errors'
import { makeSeries } from '../../features/analysis/testSeries'

export const FAKE = {
  broken: 'BROKEN',
  timeout: 'TIMEOUT',
  unknown: 'NOPE',
  short: 'SHORT',
} as const

const FULL_HISTORY = 1300
const SHORT_HISTORY = 30

function fail(symbol: string): void {
  if (symbol === FAKE.broken) throw new AppError('UPSTREAM_BAD_RESPONSE', 'Yahoo Finance: boom')
  if (symbol === FAKE.timeout) throw new AppError('UPSTREAM_TIMEOUT', 'Yahoo Finance timed out')
  if (symbol === FAKE.unknown) throw new AppError('SYMBOL_NOT_FOUND', `No market data for ${symbol}`)
}

export async function yahooQuote(symbol: string): Promise<Quote> {
  fail(symbol)
  return {
    symbol,
    name: `${symbol} Inc`,
    currency: 'USD',
    exchange: 'NASDAQ',
    kind: 'EQUITY',
    region: 'US',
    price: 123,
    previousClose: 120,
    change: 3,
    changePercent: 2.5,
    dayHigh: null,
    dayLow: null,
    fiftyTwoWeekHigh: null,
    fiftyTwoWeekLow: null,
    marketCap: null,
    trailingPE: null,
    volume: null,
    marketState: 'REGULAR',
    asOf: new Date().toISOString(),
  }
}

export async function yahooHistory(symbol: string, _range: HistoryRange): Promise<PricePoint[]> {
  fail(symbol)
  if (symbol === FAKE.short) return makeSeries(SHORT_HISTORY, 0)
  return makeSeries(FULL_HISTORY, symbol === '^GSPC' ? 0.0003 : 0.0008, 0.015)
}

export async function yahooSearch(_q: string): Promise<SearchResult[]> {
  return [{ symbol: 'AAPL', name: 'Apple', exchange: 'NASDAQ', kind: 'EQUITY', region: 'US' }]
}

export async function yahooNews(_q: string): Promise<NewsItem[]> {
  return []
}
