// Offline demo data (MARKET_DATA=demo): deterministic synthetic series so the
// app can be developed without network access. Never use for decisions.
import type { HistoryRange, NewsItem, PricePoint, Quote, SearchResult } from '@ft/types'
import { HALF, HISTORY_RANGE_DAYS, MS_PER_DAY, MS_PER_HOUR, PERCENT, SESSIONS_PER_YEAR } from '@ft/constants'
import { AppError } from '../../shared/errors'
import { hashString, seededRandom } from '../../shared/utils/random'
import { regionOf, toIsoDate } from '../../shared/utils/symbols'
import { DEMO, DEMO_ASSETS } from './demoAssets'

function asset(symbol: string) {
  const a = DEMO_ASSETS[symbol]
  if (!a) throw new AppError('SYMBOL_NOT_FOUND', `No demo data for ${symbol}`)
  return a
}

function series(symbol: string): PricePoint[] {
  const a = asset(symbol)
  const rand = seededRandom(hashString(symbol))
  const phase = hashString(symbol) % DEMO.wavePhases
  const today = Date.now()
  const out: PricePoint[] = []
  let p = a.start
  for (let d = DEMO.historyDays; d >= 0; d--) {
    const date = new Date(today - d * MS_PER_DAY)
    if (DEMO.weekend.includes(date.getUTCDay())) continue
    const wave = Math.sin((d / DEMO.historyDays) * Math.PI * DEMO.waveCycles + phase) * DEMO.waveAmplitude
    p *= 1 + a.drift + wave + (rand() - HALF) * 2 * a.vol
    const range = p * DEMO.intradayRange
    out.push({ date: toIsoDate(date), open: p, high: p + range, low: p - range, close: p, volume: DEMO.volume })
  }
  return out
}

export function demoHistory(symbol: string, range: HistoryRange): PricePoint[] {
  const from = toIsoDate(new Date(Date.now() - HISTORY_RANGE_DAYS[range] * MS_PER_DAY))
  return series(symbol).filter((p) => p.date >= from)
}

export function demoQuote(symbol: string): Quote {
  const a = asset(symbol)
  const s = series(symbol)
  const last = s[s.length - 1].close
  const prev = s[s.length - 2].close
  const year = s.slice(-SESSIONS_PER_YEAR).map((p) => p.close)
  const isFund = a.kind === 'MUTUALFUND'
  const isEquity = a.kind === 'EQUITY'
  return {
    symbol,
    name: a.name,
    currency: a.currency,
    exchange: isFund ? DEMO.fundHouse : DEMO.exchange[a.currency as keyof typeof DEMO.exchange],
    kind: a.kind,
    region: regionOf(symbol),
    price: last,
    previousClose: prev,
    change: last - prev,
    changePercent: ((last - prev) / prev) * PERCENT,
    dayHigh: isFund ? null : last * (1 + DEMO.intradayRange),
    dayLow: isFund ? null : last * (1 - DEMO.intradayRange),
    fiftyTwoWeekHigh: Math.max(...year),
    fiftyTwoWeekLow: Math.min(...year),
    marketCap: isEquity ? last * DEMO.marketCapMultiple : null,
    trailingPE: isEquity ? DEMO.trailingPE : null,
    volume: DEMO.volume,
    marketState: DEMO.marketState,
    asOf: new Date().toISOString(),
  }
}

export function demoSearch(q: string): SearchResult[] {
  const needle = q.toLowerCase()
  return Object.entries(DEMO_ASSETS)
    .filter(([sym, a]) => sym.toLowerCase().includes(needle) || a.name.toLowerCase().includes(needle))
    .map(([sym, a]) => ({
      symbol: sym,
      name: a.name,
      exchange: DEMO.exchange[a.currency as keyof typeof DEMO.exchange],
      kind: a.kind,
      region: regionOf(sym),
    }))
}

export function demoNews(symbol: string): NewsItem[] {
  const name = DEMO_ASSETS[symbol]?.name ?? symbol
  const [recent, older] = DEMO.newsAgesHours
  const ago = (h: number) => new Date(Date.now() - h * MS_PER_HOUR).toISOString()
  return [
    {
      title: `Demo headline: analysts weigh ${name} after quarterly update`,
      publisher: 'Demo Wire',
      url: 'https://example.com/1',
      publishedAt: ago(recent),
    },
    {
      title: 'Demo headline: sector flows shift as rates outlook changes',
      publisher: 'Demo Markets',
      url: 'https://example.com/2',
      publishedAt: ago(older),
    },
  ]
}
