import { Line } from 'recharts'
import { LOCALE } from '../../constants/app'
import { COPY } from '../../constants/copy'
import { DATE_FORMAT } from '../../constants/format'
import { money } from '../../lib/format'
import { CHART, TRAILING_DECIMALS } from './constants'

const SERIES_NAME: Record<string, string> = {
  close: COPY.chart.close,
  sma50: COPY.chart.sma50,
  sma200: COPY.chart.sma200,
}

const tick = { fill: 'var(--muted)', fontSize: CHART.tickFontSize }
const quietAxis = { tick, axisLine: false, tickLine: false } as const

export const xAxisProps = (tickFormat: Intl.DateTimeFormatOptions) => ({
  ...quietAxis,
  dataKey: 'date',
  minTickGap: CHART.minTickGap,
  tickFormatter: (d: string) => new Date(d).toLocaleDateString(LOCALE.IN, tickFormat),
})

export const yAxisProps = (currency: string) => ({
  ...quietAxis,
  domain: ['auto', 'auto'] as [string, string],
  orientation: 'right' as const,
  width: CHART.axisWidth,
  tickFormatter: (v: number) => money(v, currency).replace(TRAILING_DECIMALS, ''),
})

export const tooltipProps = (currency: string) => ({
  contentStyle: {
    background: 'var(--surface)',
    border: '1px solid var(--rule-strong)',
    borderRadius: CHART.tooltipRadius,
    fontSize: CHART.tooltipFontSize,
  },
  labelFormatter: (d: unknown) => new Date(String(d)).toLocaleDateString(LOCALE.IN, DATE_FORMAT),
  formatter: (v: unknown, name: unknown): [string, string] => [
    money(Number(v), currency),
    SERIES_NAME[String(name)] ?? String(name),
  ],
})

const averageLine = {
  type: 'monotone',
  strokeWidth: CHART.averageWidth,
  dot: false,
  isAnimationActive: false,
  connectNulls: true,
} as const

/** The 50- and 200-day moving-average lines; returned as elements so Recharts sees them as direct children. */
export const averageLines = () => [
  <Line key="sma50" {...averageLine} dataKey="sma50" stroke="var(--bronze)" />,
  <Line key="sma200" {...averageLine} dataKey="sma200" stroke="var(--ink)" strokeDasharray={CHART.dash} />,
]
