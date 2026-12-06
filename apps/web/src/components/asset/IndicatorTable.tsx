import type { IndicatorSnapshot } from '@ft/types'
import { PERCENT, RSI_LEVELS } from '@ft/constants'
import { COPY } from '../../constants/copy'
import { DASH } from '../../constants/format'
import { money, percent, plain } from '../../lib/format'

const I = COPY.indicators

function rsiNote(rsi: number | null): string {
  if (rsi == null) return ''
  if (rsi < RSI_LEVELS.oversold) return I.oversold
  if (rsi > RSI_LEVELS.overbought) return I.overbought
  return I.neutral
}

const vsAverage = (close: number, avg: number | null) => {
  if (!avg) return ''
  return close >= avg ? I.priceAbove : I.priceBelow
}

const macdNote = (h: number | null) => {
  if (h == null) return ''
  return h >= 0 ? I.momentumUp : I.momentumDown
}

/** Indicator name, value and a plain-English reading. */
export function IndicatorTable({ ind, currency }: { ind: IndicatorSnapshot; currency: string }) {
  const rows: [string, string, string][] = [
    [I.sma50, money(ind.sma50, currency), vsAverage(ind.close, ind.sma50)],
    [I.sma200, money(ind.sma200, currency), vsAverage(ind.close, ind.sma200)],
    [I.rsi, plain(ind.rsi14, 0), rsiNote(ind.rsi14)],
    [I.macd, plain(ind.macdHistogram, 2), macdNote(ind.macdHistogram)],
    [I.bollinger, ind.percentB == null ? DASH : `${Math.round(ind.percentB * PERCENT)}%`, I.bandScale],
    [
      I.volatility,
      percent(ind.volatility3m, { signed: false }),
      I.typical(percent(ind.volatilityBaseline, { signed: false })),
    ],
  ]
  return (
    <table className="ledger">
      <tbody>
        {rows.map(([k, v, n]) => (
          <tr key={k}>
            <th scope="row">{k}</th>
            <td className="num">{v}</td>
            <td className="muted">{n}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
