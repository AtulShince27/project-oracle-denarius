import type { Quote } from '@ft/types'
import { CURRENCY } from '@ft/constants'
import { PROVIDER_NAME } from '../../constants/providers'
import { AppError } from '../../shared/errors'
import { kindFromYahoo, regionOf } from '../../shared/utils/symbols'

const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null)

/** Maps yahoo-finance2's loosely typed quote into our Quote. */
export function toQuote(symbol: string, q: Record<string, unknown> | undefined): Quote {
  const price = num(q?.regularMarketPrice)
  if (!q || price == null) {
    throw new AppError('SYMBOL_NOT_FOUND', `${PROVIDER_NAME.yahoo} has no quote for ${symbol}`)
  }
  const exchange = String(q.exchange ?? q.fullExchangeName ?? '')
  const time = q.regularMarketTime instanceof Date ? q.regularMarketTime : new Date()
  return {
    symbol,
    name: String(q.longName ?? q.shortName ?? symbol),
    currency: String(q.currency ?? CURRENCY.USD),
    exchange: String(q.fullExchangeName ?? exchange),
    kind: kindFromYahoo(q.quoteType as string),
    region: regionOf(symbol, exchange),
    price,
    previousClose: num(q.regularMarketPreviousClose),
    change: num(q.regularMarketChange),
    changePercent: num(q.regularMarketChangePercent),
    dayHigh: num(q.regularMarketDayHigh),
    dayLow: num(q.regularMarketDayLow),
    fiftyTwoWeekHigh: num(q.fiftyTwoWeekHigh),
    fiftyTwoWeekLow: num(q.fiftyTwoWeekLow),
    marketCap: num(q.marketCap),
    trailingPE: num(q.trailingPE),
    volume: num(q.regularMarketVolume),
    marketState: (q.marketState as string) ?? null,
    asOf: time.toISOString(),
  }
}
