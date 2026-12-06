import type { IndicatorSnapshot, Quote } from '@ft/types'
import { COPY } from '../../constants/copy'
import { DASH } from '../../constants/format'
import { compact, money, percent, plain } from '../../lib/format'

const F = COPY.facts

const range = (lo: number | null, hi: number | null, cur: string) =>
  lo == null ? DASH : `${money(lo, cur)} – ${money(hi, cur)}`

const tone = (v: number | null | undefined) => {
  if (v == null) return ''
  return v >= 0 ? 'up' : 'down'
}

/** Price facts on the left, trailing returns on the right. */
export function KeyFacts({ quote, ind }: { quote: Quote; ind: IndicatorSnapshot | undefined }) {
  const cur = quote.currency
  const facts: [string, string][] = [
    [F.previousClose, money(quote.previousClose, cur)],
    [F.dayRange, range(quote.dayLow, quote.dayHigh, cur)],
    [F.yearRange, range(quote.fiftyTwoWeekLow, quote.fiftyTwoWeekHigh, cur)],
    [F.marketCap, compact(quote.marketCap, cur)],
    [F.pe, plain(quote.trailingPE, 1)],
    [F.belowHigh, percent(ind?.drawdownFrom52wHigh)],
  ]
  const returns: [string, number | null | undefined][] = [
    [F.returns.m1, ind?.return1m],
    [F.returns.m3, ind?.return3m],
    [F.returns.m6, ind?.return6m],
    [F.returns.y1, ind?.return1y],
  ]
  return (
    <div className="facts">
      <dl>
        {facts.map(([k, v]) => (
          <div key={k}>
            <dt>{k}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>
      <dl className="returns">
        {returns.map(([k, v]) => (
          <div key={k}>
            <dt>{k}</dt>
            <dd className={tone(v)}>{percent(v)}</dd>
          </div>
        ))}
      </dl>
    </div>
  )
}
