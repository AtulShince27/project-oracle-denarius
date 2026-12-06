import type { PricePoint, Quote } from '@ft/types'
import { CURRENCY, DAYS_PER_YEAR, MF_PREFIX, MS_PER_DAY, PERCENT } from '@ft/constants'
import { MFAPI, PROVIDER_NAME } from '../../constants/providers'
import { AppError } from '../../shared/errors'
import { toIsoDate } from '../../shared/utils/symbols'

export interface MfSchemeResponse {
  meta?: { fund_house?: string; scheme_category?: string; scheme_name?: string }
  data?: { date: string; nav: string }[]
}

export interface MfScheme {
  code: string
  name: string
  fundHouse: string
  category: string
  /** Ascending by date. */
  history: PricePoint[]
}

/** dd-mm-yyyy → yyyy-mm-dd */
export const isoFromDmy = (d: string) => {
  const [dd, mm, yyyy] = d.split('-')
  return `${yyyy}-${mm}-${dd}`
}

export function toScheme(code: string, res: MfSchemeResponse): MfScheme {
  if (!res.meta?.scheme_name || !res.data?.length) {
    throw new AppError('SYMBOL_NOT_FOUND', `${PROVIDER_NAME.mfapi} has no scheme ${code}`)
  }
  const history = res.data
    .map((r) => ({ date: isoFromDmy(r.date), nav: Number(r.nav) }))
    .filter((r) => Number.isFinite(r.nav) && r.nav > 0)
    .map<PricePoint>((r) => ({ date: r.date, open: null, high: null, low: null, close: r.nav, volume: null }))
    .sort((a, b) => a.date.localeCompare(b.date))
  return {
    code,
    name: res.meta.scheme_name,
    fundHouse: res.meta.fund_house ?? '',
    category: res.meta.scheme_category ?? '',
    history,
  }
}

export function mfQuote(s: MfScheme): Quote {
  const h = s.history
  const last = h[h.length - 1]
  const prev = h.length > 1 ? h[h.length - 2] : null
  const yearAgo = toIsoDate(new Date(new Date(last.date).getTime() - DAYS_PER_YEAR * MS_PER_DAY))
  const lastYear = h.filter((p) => p.date >= yearAgo).map((p) => p.close)
  const change = prev ? last.close - prev.close : null
  return {
    symbol: MF_PREFIX + s.code,
    name: s.name,
    currency: CURRENCY.INR,
    exchange: s.fundHouse || MFAPI.fundHouse,
    kind: 'MUTUALFUND',
    region: 'IN',
    price: last.close,
    previousClose: prev?.close ?? null,
    change,
    changePercent: prev && change != null ? (change / prev.close) * PERCENT : null,
    dayHigh: null,
    dayLow: null,
    fiftyTwoWeekHigh: Math.max(...lastYear),
    fiftyTwoWeekLow: Math.min(...lastYear),
    marketCap: null,
    trailingPE: null,
    volume: null,
    marketState: MFAPI.marketState,
    asOf: new Date(`${last.date}${MFAPI.navPublishTimeIst}`).toISOString(),
  }
}
